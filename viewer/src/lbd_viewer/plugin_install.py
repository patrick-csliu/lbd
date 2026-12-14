"""Adding a plugin from a file: a wheel (`.whl`) or a bundle (`.lbdplugin`), or a folder holding an
unpacked bundle (plan 30f, §0.6 and §0.7).

**What is added where.** Each plugin goes into its own folder, `<local data>/plugins/<id>/<version>/`
(`lbd.plugins.discovery.in_plugin_folder` finds it there). The processes that run the plugin's
code put that folder on `sys.path`, after LBD's own packages: its own process, and a drawing
process of a figure using its drawing parts, which holds the folders of every plugin of that
figure (plugins whose folders hold different versions of one package aren't drawn together:
plugin_draw.py). The packages it lists (`Requires-Dist`) that LBD doesn't have go into the same
folder (LBD writes nowhere else; what a package does when the plugin runs is the plugin's):

1. **The plugin's wheel is unpacked** into a staging folder (`<local data>/plugin-staging/`, outside
   the plugin folder) and read there as LBD reads any installed plugin: its manifest, id, version,
   plugin API, `requires_lbd`, Python. Nothing of it is imported or run.
2. **Its packages are worked out** (`Resolution`): each listed package that LBD has must fit LBD's
   version (**LBD's own packages are never replaced; a clash is refused with the names and the
   versions**); one the plugin includes in its bundle is taken from there (offline); one still
   missing is resolved by `uv` (`uv pip compile`, wheels only, with LBD's versions as constraints)
   and later downloaded. The list, with sizes, is shown before anything is added (`preview`).
3. **Added** (`add`): the included wheels are unpacked into the staging folder too, the missing
   packages installed there by `uv pip install --target … --no-deps` (each at the version and
   checksum the page was shown: the preview gives each download's sha256, Add is given them back
   and refuses a package whose file differs now), then LBD looks at the folder as it will find it
   (`in_plugin_folder`): exactly the plugin shown (same id, version and manifest) and the packages
   shown, nothing else. Only when every plugin of the file passed this is each folder moved to
   `<id>/<version>/` in one step (a pack adds all its plugins that could be added, or none).

What is added is what was shown: preview and add each read a copy of the file made once
(`snapshot`), and add is refused when that copy's checksum isn't the one the page was shown. A
plugin's id and version must be plain (they name its folder); a package may not write over a file
of the plugin or of another package, nor bring a module LBD holds itself (LBD's would be used).
What one preview or add unpacks, across every zip of the file, is limited (`Work`); the dialog's
Stop ends that preview (its `uv` too), never another page's.

A wheel is unpacked by LBD itself (that is what `pip install --target --no-deps` does with a
wheel): it works offline and in the installed app, which has no Python program `uv` could use.
Every entry of a zip is checked first: a name that would land outside the target (`..`, an absolute
path, a drive), two names that are one on a disk ignoring case (or Unicode's two spellings of an
accent), too many files or bytes, refuse the whole file; each file must match its checksum (sha256
or stronger) in the wheel's `RECORD`, which finds a damaged file, not a changed wheel. A wheel is
read as LBD will find it installed (its entry points by `importlib.metadata`'s own rules), and its
file name, its `.dist-info` and its METADATA must name the same package and version. A wheel made
for another Python or system is refused with the reason (a bundle may hold one plugin as wheels for
several systems: the one for this system is used).

**A bundle** (`.lbdplugin`) is a zip of wheels, side by side at its top: one or more plugins (a
wheel with an `lbd.plugins` entry point; several make a **pack**, each added on its own and each
turned on on its own) and the wheels of the packages they need (used offline). A folder with such
wheels in it (and no `pyproject.toml`: that is a plugin's project, added for development) is read
as an unpacked bundle; its wheels are copied, the folder stays as it is.

**A project folder** is used where it is (its author changes it), and nothing is written into it.
The packages it lists that neither LBD nor the Python LBD runs with has are worked out, shown and
installed as a file's are, into a folder of their own, `<local data>/plugin-packages/<id>/`
(`preview_projects`, `add_projects`), which follows the project's folder on the plugin's
`sys.path`. `missing_packages` says which are missing when it is turned on or started (a package
added to its `pyproject.toml` since).

**`uv`**: in the installed app it is bundled (`<app>/_internal/uv/`); otherwise the `uv` package
LBD Viewer depends on, or `uv` on the PATH. With a Python program (`pip install lbd-viewer`) it uses
LBD's own Python; the installed app has none, so `uv` uses a Python of the app's version it keeps in
`<local data>/plugin-tools/python` (downloaded once, the first time a plugin needs a package that
isn't in its file); what `uv` downloads is kept in `<local data>/plugin-tools/uv-cache`. `uv`'s
own settings in the environment (`UV_INDEX_URL`, `UV_OFFLINE`, `UV_FIND_LINKS`, …) apply, except
those that would loosen LBD's pins or checks (`UV_OVERRIDE`, `UV_CONSTRAINT`, `UV_EXCLUDE`, …:
`UV_LEFT_OUT`); its settings files don't (`--no-config`). A package by its address (a URL), at any
depth, is refused.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib.metadata as md
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from email.parser import BytesHeaderParser
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import lbd.io

from .plugin_state import PluginRefused, _is_link

WHEEL = ".whl"
BUNDLE = ".lbdplugin"
GROUP = "lbd.plugins"
PINS_FILE = "_pins.txt"            # the installed app's packages and versions (written by lbd-view.spec)
MODULES_FILE = "_modules.txt"      # the installed app's top-level modules (written by lbd-view.spec)
EXTRAS_FILE = "_extras.json"       # the installed app's packages' extras (written by lbd-view.spec)
IN_PART_FILE = "_in_part.json"     # the installed app's packages held only in part, with their modules it holds
UV_TIMEOUT = 30 * 60               # seconds: a large package over a slow connection
# What LBD unpacks from one file (a wheel, a bundle): a zip that would take more is refused with the
# reason. Large enough for the largest packages a plugin may include (a GPU build of a machine
# learning library unpacks to a few GB), small enough that a "zip bomb" is caught before it is written.
MAX_UNPACKED = 16 << 30            # bytes, unpacked
MAX_ENTRIES = 200_000              # files in one zip
MAX_META = 16 << 20                # METADATA (with its long description), RECORD
MAX_ENTRY_POINTS = 1 << 20         # entry_points.txt
ROOM_LEFT = 200 << 20              # bytes left free on the disk after unpacking
CHUNK = 1 << 20                    # bytes copied at a time
# uv's settings from the environment that would loosen LBD's pins or its checks: never passed on
UV_LEFT_OUT = ("UV_OVERRIDE", "UV_CONSTRAINT", "UV_BUILD_CONSTRAINT", "UV_EXCLUDE", "UV_NO_VERIFY_HASHES")
ASIDE = ".removing"                # <plugins>/.removing: a folder being deleted (discovery skips it)
WINDOWS_PATH_LIMIT = 260


def _refused(text: str, status: int = 400, cause: Optional[str] = None) -> PluginRefused:
    return PluginRefused(text, status=status, cause=cause)


class Stopped(PluginRefused):
    """A preview stopped by the dialog's Stop: the preview ends there (never caught per plugin)."""


class Work:
    """One preview or one add: what it may still unpack across every zip of the file given (a
    bundle, its plugins' wheels, the wheels they include: `MAX_UNPACKED` bytes and `MAX_ENTRIES`
    files in all, not per zip), and its Stop (`stop`: a flag checked between steps, and the `uv`
    it runs ended)."""

    def __init__(self) -> None:
        self.left = MAX_UNPACKED
        self.entries = MAX_ENTRIES
        self.stopped = threading.Event()
        self.processes: set = set()
        self.lock = threading.Lock()

    def check(self) -> None:
        if self.stopped.is_set():
            raise Stopped("Stopped as asked: nothing was added.", status=409, cause=lbd.io.YOUR_ACTION)

    def take(self, zf: zipfile.ZipFile, what: str) -> None:
        """The zip's files counted against what this preview or add may still unpack."""
        infos = zf.infolist()
        size = sum(i.file_size for i in infos)
        if size > self.left or len(infos) > self.entries:
            raise _refused(f"{what} wasn't used: with what LBD unpacked of the same file before it, it would take more "
                           f"than the {size_words(MAX_UNPACKED)} or {MAX_ENTRIES} files LBD unpacks from one file. "
                           "Nothing was added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)
        self.left -= size
        self.entries -= len(infos)

    def stop(self) -> int:
        """Stop this preview: its flag set, its `uv` ended; 1."""
        self.stopped.set()
        with self.lock:
            processes = list(self.processes)
        for p in processes:
            with contextlib.suppress(OSError):
                p.kill()
        return 1


_DAMAGED = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError)


@contextlib.contextmanager
def _reading(path: Path):
    """A zip whose data can't be read (a wrong CRC, a broken stream, a compression Python doesn't
    know) is the file's damage, said as such, never "a bug"."""
    try:
        yield
    except _DAMAGED as e:
        raise _refused(f"{path.name} is damaged ({e or type(e).__name__}); nothing was added. Ask for the file again "
                       "(it may not have been copied or downloaded whole).", cause=lbd.io.YOUR_FILE) from None


def _too_long(e: OSError, path: Path) -> bool:
    """The path is longer than this system allows (Windows: 260 characters unless long paths are on)."""
    import errno

    return (e.errno == errno.ENAMETOOLONG or getattr(e, "winerror", None) == 206
            or (getattr(e, "winerror", None) == 3 and len(str(path)) >= WINDOWS_PATH_LIMIT))


def _long_path_refused(what: str, path: Path) -> PluginRefused:
    return _refused(f"{what} wasn't used: it would be written at {path}, a path longer than this computer allows "
                    f"({WINDOWS_PATH_LIMIT} characters on Windows); its names or its version are too long. Nothing was "
                    "added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)


def canonical(name: str) -> str:
    """A package name as Python compares them (lbd.plugins.packages' rule)."""
    from lbd.plugins.packages import canonical as canonical_name

    return canonical_name(name)


def size_words(n: Optional[int]) -> str:
    if n is None:
        return "size not known"
    for unit, step in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= step:
            return f"{n / step:.1f} {unit}"
    return f"{n} bytes"


# ---- a zip's entries, checked before anything is written


def safe_member(name: str) -> Optional[PurePosixPath]:
    """The entry's path inside the target, or None if it would land anywhere else (an absolute
    path, a drive, `..`, a backslash: a "zip slip")."""
    if not name or "\\" in name or ":" in name or name.startswith("/"):
        return None
    path = PurePosixPath(name)
    if any(part in ("..", "") for part in path.parts if part != ".") or path.is_absolute():
        return None
    return path


def _windows_name_problem(name: str) -> Optional[str]:
    """Why Windows can't hold `name` as it is (a device name such as CON or aux.py, a part ending
    in a dot or a space: Windows drops them, so two names become one; one of `<>:"|?*` or a
    control character), or None."""
    for part in PurePosixPath(name).parts:
        bad = sorted({c for c in part if c in _WINDOWS_CHARS or ord(c) < 32})
        if bad:
            shown = " ".join(repr(c) for c in bad)
            return f"{name!r} (Windows doesn't allow {shown} in a name)"
        if part.rstrip(". ") != part:
            return f"{name} (a name ending in a dot or a space)"
        if part.split(".")[0].casefold() in _WINDOWS_DEVICES:
            return f"{name} ({part.split('.')[0]} is a device name on Windows)"
    return None


_WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_WINDOWS_CHARS = set('<>:"|?*')


def same_file_key(name: str) -> str:
    """The name as a disk that ignores case and Unicode's spellings sees it: two names with the same
    key are one file on Windows or macOS (`é` written as one character or as e and an accent too)."""
    return unicodedata.normalize("NFD", name).casefold()


def _check_members(zf: zipfile.ZipFile, what: str) -> None:
    """Every entry of the zip checked before anything of it is written: no name outside its
    folder, no two names that are one on a disk that ignores case (Windows, macOS), no name Windows
    can't hold (on Windows), and not more entries or bytes than LBD unpacks."""
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise _refused(f"{what} wasn't used: it holds {len(infos)} files, more than the {MAX_ENTRIES} LBD unpacks from "
                       "one file. Nothing was added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)
    bad = [i.filename for i in infos if safe_member(i.filename) is None]
    if bad:
        raise _refused(f"{what} wasn't used: it holds {', '.join(bad[:3])}{' …' if len(bad) > 3 else ''}, "
                       "a name that would be written outside its folder. Nothing was added; ask the plugin's "
                       "author for a proper file.", cause=lbd.io.A_PLUGIN)
    seen: Dict[str, str] = {}
    for info in infos:
        key = same_file_key(info.filename.rstrip("/"))
        if key in seen:
            same = "twice" if seen[key] == info.filename else f"as {seen[key]} and {info.filename}"
            raise _refused(f"{what} wasn't used: it holds {info.filename} {same}, which would be one file on this "
                           "computer (the last one would win without a word). Nothing was added; ask the plugin's "
                           "author for a proper file.", cause=lbd.io.A_PLUGIN)
        seen[key] = info.filename
        if os.name == "nt":
            problem = _windows_name_problem(info.filename.rstrip("/"))
            if problem:
                raise _refused(f"{what} wasn't used: it holds {problem}, which Windows can't hold. Nothing was added; "
                               "ask the plugin's author for a proper file.", cause=lbd.io.A_PLUGIN)
    total = sum(i.file_size for i in infos)
    if total > MAX_UNPACKED:
        raise _refused(f"{what} wasn't used: unpacked it would take {size_words(total)}, more than the "
                       f"{size_words(MAX_UNPACKED)} LBD unpacks from one file. Nothing was added; ask the plugin's "
                       "author.", cause=lbd.io.A_PLUGIN)


def _room_for(zf: zipfile.ZipFile, target: Path, what: str) -> None:
    """Refused when the disk of `target` hasn't room for the zip's files unpacked."""
    need = sum(i.file_size for i in zf.infolist()) + ROOM_LEFT
    folder = target
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return                                         # not known: the write itself says so if it runs out
    if free < need:
        raise _refused(f"{what} wasn't added: unpacked it needs {size_words(need)} on {folder}, and only "
                       f"{size_words(free)} is free. Make room and try again.", status=507, cause=lbd.io.THE_COMPUTER)


def _copy_entry(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path, algo: str = "sha256",
                work: Optional[Work] = None) -> bytes:
    """Write the entry to `dest` piece by piece (never whole in memory) and return its digest. A
    damaged entry is refused as the file's damage; `work`'s Stop is looked at between pieces."""
    h = hashlib.new(algo)
    name = Path(zf.filename or "the file")
    with _reading(name), zf.open(info) as src, _opened_for_writing(dest, name) as out:
        while True:
            if work is not None:
                work.check()
            chunk = src.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
            out.write(chunk)
    return h.digest()


@contextlib.contextmanager
def _opened_for_writing(dest: Path, what: Path):
    """`dest` opened to write; a path too long for this computer, or a name it can't hold, is said
    as the file's problem (its names), not the computer's."""
    try:
        f = open(dest, "wb")
    except OSError as e:
        if _too_long(e, dest):
            raise _long_path_refused(what.name, dest) from None
        if os.name == "nt" and e.errno == 22:          # EINVAL: a name Windows can't hold
            raise _refused(f"{what.name} wasn't used: it holds {dest.name!r}, a name Windows can't hold. Nothing was "
                           "added; ask the plugin's author for a proper file.", cause=lbd.io.A_PLUGIN) from None
        raise
    with f:
        yield f


def _read_small(zf: zipfile.ZipFile, name: str, what: str, limit: int) -> bytes:
    """An entry LBD reads (METADATA, entry_points.txt, RECORD), refused when it is larger than `limit`."""
    size = zf.getinfo(name).file_size
    if size > limit:
        raise _refused(f"{what} wasn't used: its {name} is {size_words(size)}, more than the {size_words(limit)} LBD "
                       "reads. Nothing was added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)
    with _reading(Path(zf.filename or what)):
        return zf.read(name)


def _open_zip(path: Path, what: str) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise _refused(f"{path.name} can't be read as {what} ({e}). Nothing was added; check that the file "
                       "was copied whole.", cause=lbd.io.YOUR_FILE) from None


# ---- a wheel


@dataclass
class Wheel:
    """A wheel file: its name, version and tags read from the file name (PEP 427), and from
    inside it its requirements and whether it is a plugin (an `lbd.plugins` entry point)."""
    path: Path
    name: str                      # canonical
    version: str
    tags: frozenset
    requires: List[str] = field(default_factory=list)
    plugin_ids: List[str] = field(default_factory=list)
    metadata_version: str = ""     # the version as METADATA writes it (the folder's name)

    @property
    def size(self) -> int:
        return self.path.stat().st_size

    def fits(self) -> bool:
        from packaging.tags import sys_tags

        return not self.tags.isdisjoint(set(sys_tags()))

    def why_not_fit(self) -> str:
        tags = sorted(str(t) for t in self.tags)
        return (f"{self.path.name} is made for {', '.join(tags[:3])}{' …' if len(tags) > 3 else ''}, which this LBD "
                f"can't use (Python {sys.version.split()[0]} on {_platform_words()})")


def _platform_words() -> str:
    import sysconfig

    return sysconfig.get_platform()


def is_wheel_name(name: str) -> bool:
    """A wheel's file name: `.whl`, in any capitals (on every system alike)."""
    return name.lower().endswith(WHEEL)


def wheels_in(folder: Path) -> List[Path]:
    """The wheels right in `folder`, by name (`.whl` in any capitals, on every system alike)."""
    return sorted((p for p in folder.iterdir() if p.is_file() and is_wheel_name(p.name)), key=lambda p: p.name)


class _WheelDistribution(md.Distribution):
    """A wheel's `.dist-info` read from the zip as `importlib.metadata` reads an installed one, so
    that LBD reads its entry points by the same rules as when it finds the plugin installed
    (`lbd.plugins.discovery`): two readers that disagree on a file would let a wheel look like no
    plugin here and be one there."""

    def __init__(self, texts: Dict[str, str]):
        self._texts = texts

    def read_text(self, filename: str) -> Optional[str]:
        return self._texts.get(filename)

    def locate_file(self, path: Any) -> Any:
        return PurePosixPath(str(path))


def _data_dist_infos(names: Sequence[str]) -> List[str]:
    """`.dist-info` folders a wheel would install from its `.data/purelib|platlib`: a second
    package's metadata (perhaps a second plugin) hidden in this one."""
    out = set()
    for n in names:
        parts = PurePosixPath(n).parts
        if (len(parts) > 3 and parts[0].endswith(".data") and parts[1] in ("purelib", "platlib")
                and parts[2].endswith(".dist-info")):
            out.add(f"{parts[0]}/{parts[1]}/{parts[2]}")
    return sorted(out)


def _same_version(a: str, b: str) -> bool:
    from packaging.utils import canonicalize_version
    from packaging.version import InvalidVersion, Version

    try:
        return canonicalize_version(Version(a)) == canonicalize_version(Version(b))
    except InvalidVersion:
        return a == b


def read_wheel(path: Path) -> Wheel:
    """A wheel's name, version, tags, requirements and plugin entry points, read without
    unpacking it (its data read once: a damaged wheel is refused here). Refused with the reason
    when it isn't a wheel, when its file name, `.dist-info` and METADATA name different packages
    or versions, or when it hides another package's `.dist-info` in its `.data`."""
    from packaging.utils import InvalidWheelFilename, parse_wheel_filename

    try:
        name, version, _build, tags = parse_wheel_filename(path.name[: -len(WHEEL)] + WHEEL)
    except InvalidWheelFilename as e:
        raise _refused(f"{path.name} isn't a wheel's name ({e}); a wheel is named like "
                       "lbd_hello-0.1.0-py3-none-any.whl", cause=lbd.io.YOUR_FILE) from None
    with _open_zip(path, "a wheel") as zf, _reading(path):
        _check_members(zf, path.name)
        bad = zf.testzip()
        if bad is not None:
            raise _refused(f"{path.name} is damaged ({bad} doesn't match its checksum in the zip); nothing was added. "
                           "Ask for the file again (it may not have been copied or downloaded whole).",
                           cause=lbd.io.YOUR_FILE)
        names = zf.namelist()
        info = [n for n in names if n.count("/") == 1 and n.split("/")[0].endswith(".dist-info")
                and n.endswith("/METADATA")]
        if len(info) != 1:
            raise _refused(f"{path.name} isn't a wheel LBD can read: it should hold one .dist-info/METADATA",
                           cause=lbd.io.YOUR_FILE)
        hidden = _data_dist_infos(names)
        if hidden:
            raise _refused(f"{path.name} wasn't used: it would install {', '.join(hidden)}, the metadata of another "
                           "package, from its .data folder. Nothing was added; ask the plugin's author for a proper "
                           "file.", cause=lbd.io.A_PLUGIN)
        dist_info = info[0].split("/")[0]
        meta = BytesHeaderParser().parsebytes(_read_small(zf, info[0], path.name, MAX_META))
        wheel = Wheel(path=path, name=str(name), version=str(version), tags=frozenset(tags),
                      requires=list(meta.get_all("Requires-Dist") or []),
                      metadata_version=str(meta.get("Version") or version))
        ep = f"{dist_info}/entry_points.txt"
        if ep in names:
            try:
                text = _read_small(zf, ep, path.name, MAX_ENTRY_POINTS).decode("utf-8")
                points = _WheelDistribution({"entry_points.txt": text}).entry_points
            except (ValueError, UnicodeDecodeError):
                raise _refused(f"{path.name}: its entry_points.txt can't be read", cause=lbd.io.YOUR_FILE) from None
            wheel.plugin_ids = [p.name for p in points if p.group == GROUP]
    if wheel.plugin_ids:
        _check_plugin_names(wheel)
    _check_same_package(wheel, dist_info, str(meta.get("Name") or ""))
    return wheel


def _check_same_package(wheel: Wheel, dist_info: str, meta_name: str) -> None:
    """The wheel's file name, its `.dist-info` folder and its METADATA name one package and one
    version (pip refuses a wheel where they differ): what LBD shows is the package LBD will find."""
    info_name, _, info_version = dist_info[: -len(".dist-info")].partition("-")
    names = {canonical(n) for n in (wheel.name, info_name, meta_name or "?")}
    versions_agree = _same_version(wheel.version, info_version) and _same_version(wheel.version, wheel.metadata_version)
    if len(names) != 1 or not versions_agree:
        raise _refused(f"{wheel.path.name} wasn't used: its file name says {wheel.name} {wheel.version}, its "
                       f"{dist_info} and METADATA say {meta_name or '(no name)'} {wheel.metadata_version}: they should "
                       "name the same package and version. Nothing was added; ask the plugin's author for a proper "
                       "file.", cause=lbd.io.A_PLUGIN)


_VERSION_CHARS = re.compile(r"[A-Za-z0-9.+!_-]+")


def _check_plugin_names(wheel: Wheel) -> None:
    """A plugin wheel's id (its entry point's name) and its version (METADATA's `Version`) become
    the folder `<id>/<version>/` it is unpacked into: each must be a plain name, so that no
    absolute path, drive or `..` in them can lead anywhere else. Refused with the reason."""
    from lbd.plugins.manifest import ID_PATTERN
    from packaging.utils import canonicalize_version
    from packaging.version import InvalidVersion, Version

    name = wheel.path.name
    for pid in wheel.plugin_ids:
        if not ID_PATTERN.fullmatch(pid):
            raise _refused(f"{name} wasn't used: its plugin id {pid!r} isn't an LBD plugin id (lbd-<name>: lowercase "
                           "letters, digits and dashes). Nothing was added; ask the plugin's author for a proper file.",
                           cause=lbd.io.A_PLUGIN)
    version = wheel.metadata_version
    try:
        parsed = Version(version)
    except InvalidVersion:
        parsed = None
    plain = (_VERSION_CHARS.fullmatch(version) is not None
             and not any(part in ("", ".", "..") for part in version.split(".")))
    if parsed is None or not plain or canonicalize_version(parsed) != canonicalize_version(wheel.version):
        raise _refused(f"{name} wasn't used: its version {version!r} (in its METADATA) isn't a plain version number "
                       f"matching the {wheel.version} in its file name. Nothing was added; ask the plugin's author for "
                       "a proper file.", cause=lbd.io.A_PLUGIN)


def _b64(digest: bytes) -> str:
    """A checksum as a wheel's RECORD writes it: URL-safe base64 without padding."""
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _record_hashes(zf: zipfile.ZipFile, dist_info: str) -> Dict[str, Tuple[str, str]]:
    """{file: (algorithm, urlsafe base64 digest)} from the wheel's RECORD."""
    import csv
    import io

    name = f"{dist_info}/RECORD"
    if name not in zf.namelist():
        return {}
    try:
        text = _read_small(zf, name, "the wheel", MAX_META).decode("utf-8")
    except UnicodeDecodeError:
        return {}
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 2 and row[1]:
            algo, _, digest = row[1].partition("=")
            out[row[0]] = (algo, digest)
    return out


def install_wheel(path: Path, target: Path, work: Optional[Work] = None) -> None:
    """Unpack the wheel into `target`, as `pip install --target <target> --no-deps` does: its
    packages and `.dist-info` at the top, the `.data/purelib` and `.data/platlib` parts too (its
    scripts, headers and data files are left out: a plugin's process never runs them; a
    `.dist-info` there is refused). Every file is checked against the wheel's RECORD (sha256 or
    stronger); nothing outside `target` is ever written, and nothing already there is written
    over: a file another package (or the plugin) put there is refused, unless it is the same file
    byte for byte. RECORD finds a damaged file, not a changed wheel (whoever changes a wheel can
    write its RECORD too). `work`: what the preview or add may still unpack, and its Stop."""
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        if _too_long(e, target):
            raise _long_path_refused(path.name, target) from None
        raise
    root = target.resolve()
    with _open_zip(path, "a wheel") as zf:
        _check_members(zf, path.name)
        hidden = _data_dist_infos(zf.namelist())
        if hidden:
            raise _refused(f"{path.name} wasn't installed: it would install {', '.join(hidden)}, the metadata of "
                           "another package, from its .data folder. Nothing was added.", cause=lbd.io.A_PLUGIN)
        if work is not None:
            work.take(zf, path.name)
        _room_for(zf, target, path.name)
        infos = [i for i in zf.infolist() if not i.is_dir()]
        dist_infos = {i.filename.split("/")[0] for i in infos if i.filename.split("/")[0].endswith(".dist-info")}
        if len(dist_infos) != 1:
            raise _refused(f"{path.name} isn't a wheel LBD can install: it should hold one .dist-info folder",
                           cause=lbd.io.YOUR_FILE)
        dist_info = dist_infos.pop()
        hashes = _record_hashes(zf, dist_info)
        if not hashes:
            raise _refused(f"{path.name} has no RECORD with its files' checksums; LBD installs only wheels whose "
                           "files can be checked", cause=lbd.io.YOUR_FILE)
        data = dist_info[: -len(".dist-info")] + ".data"
        for info in infos:
            name = info.filename
            parts = PurePosixPath(name).parts
            if parts[0] == data:
                if len(parts) < 3 or parts[1] not in ("purelib", "platlib"):
                    continue                                   # scripts, headers, data: not for a plugin
                rel = PurePosixPath(*parts[2:])
            else:
                rel = PurePosixPath(name)
            if name in hashes:
                algo, digest = hashes[name]
                if algo not in RECORD_HASHES:
                    raise _refused(f"{path.name}: {name} has a checksum of a kind LBD doesn't accept ({algo}; "
                                   f"accepted: {', '.join(sorted(RECORD_HASHES))})", cause=lbd.io.YOUR_FILE)
            elif name in {f"{dist_info}/{n}" for n in RECORD_FILES}:
                algo, digest = "sha256", None
            else:
                raise _refused(f"{path.name}: {name} isn't listed in the wheel's RECORD, so it can't be checked. "
                               "Nothing was added.", cause=lbd.io.YOUR_FILE)
            dest = (root / Path(*rel.parts)).resolve()
            if root not in dest.parents:
                raise _refused(f"{path.name}: {name} would be written outside its folder; nothing was added",
                               cause=lbd.io.A_PLUGIN)
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                if _too_long(e, dest.parent):
                    raise _long_path_refused(path.name, dest.parent) from None
                raise
            new = dest.with_name(dest.name + ".lbd-unpacking")
            try:
                h = _copy_entry(zf, info, new, algo, work)
                if digest is not None and _b64(h) != digest:
                    raise _refused(f"{path.name}: {name} doesn't match its checksum in the wheel's RECORD (the file "
                                   "was changed or damaged). Nothing was added.", cause=lbd.io.YOUR_FILE)
                if dest.exists():
                    if _file_digest(dest) != _file_digest(new):
                        raise _refused(f"{path.name} wasn't installed: its {rel} is there already from another package "
                                       "of the plugin (or the plugin itself), and a package never writes over another's "
                                       "files. Nothing was added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)
                    continue                                   # the same file byte for byte: nothing changes
                os.replace(new, dest)
            finally:
                with contextlib.suppress(OSError):
                    new.unlink(missing_ok=True)
        (root / dist_info / "INSTALLER").write_text("lbd\n", encoding="utf-8")


RECORD_HASHES = {"sha256", "sha384", "sha512"}    # a RECORD's checksums LBD accepts (not md5, sha1)
RECORD_FILES = ("RECORD", "RECORD.jws", "RECORD.p7s")   # the RECORD and its signatures: not listed in it


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- what the user gave: a wheel, a bundle, or a folder of wheels


@dataclass
class Source:
    """The wheels of a file or folder given to add: `plugins` (the wheels with an `lbd.plugins`
    entry point) and `included` (the others: packages the plugins may need). `scratch`: a
    folder to delete afterwards (a bundle unpacked)."""
    path: Path
    kind: str                       # "wheel", "bundle", "unpacked bundle"
    plugins: List[Wheel]
    included: List[Wheel]
    scratch: Optional[Path] = None

    @property
    def wheel_folders(self) -> List[Path]:
        return sorted({w.path.parent for w in self.plugins + self.included})

    def close(self) -> None:
        if self.scratch is not None:
            shutil.rmtree(self.scratch, ignore_errors=True)


def is_install_source(path: Path) -> bool:
    """A file or folder this module adds (a wheel, a bundle, a folder of wheels without a
    `pyproject.toml`); a project folder is added for development instead (plugin_state.py)."""
    if path.is_file():
        return path.suffix.lower() in (WHEEL, BUNDLE)
    return path.is_dir() and not (path / "pyproject.toml").exists() and bool(wheels_in(path))


def _copy_file(src: Path, dest: Path, work: Optional[Work] = None) -> str:
    """Copy `src` to `dest` piece by piece; the sha256 of what was copied."""
    h = hashlib.sha256()
    with open(src, "rb") as f, open(dest, "xb") as out:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            if work is not None:
                work.check()
            h.update(chunk)
            out.write(chunk)
    return h.hexdigest()


def snapshot(path: Path, scratch: Path, work: Optional[Work] = None) -> Tuple[Path, str]:
    """A copy of what the user gave (a file, or a folder's wheels) in `scratch`, and its checksum
    (a folder's: of each wheel's name and checksum). Looking at it and adding it read only this
    copy, never the user's file again, so what is added is what was shown: Add is refused when the
    checksum differs from the one the page was shown. The copy's folder holds nothing else, so
    `uv` never takes a package from beside the user's file (their Downloads, say)."""
    given = scratch / "given"
    given.mkdir(parents=True)
    dest = given / (path.name or "folder")
    try:
        if path.is_file():
            return dest, _copy_file(path, dest, work)
        folder = dest
        folder.mkdir()
        lines, seen = [], set()
        for wheel in wheels_in(path):
            dest = folder / wheel.name
            if same_file_key(wheel.name) in seen:
                raise _refused(f"{path} wasn't used: it holds {wheel.name} twice (names that differ only in capitals or "
                               "in how an accent is written); a bundle holds each wheel once", cause=lbd.io.YOUR_FILE)
            seen.add(same_file_key(wheel.name))
            lines.append(f"{wheel.name}\0{_copy_file(wheel, dest, work)}\n")
        return folder, hashlib.sha256("".join(lines).encode()).hexdigest()
    except OSError as e:
        if _too_long(e, dest):
            raise _refused(f"{path.name} wasn't read: LBD's copy of it would be at {dest}, a path longer than this "
                           f"computer allows ({WINDOWS_PATH_LIMIT} characters on Windows); its name is too long. Nothing "
                           "was added; give the file a shorter name (or ask the plugin's author).",
                           cause=lbd.io.YOUR_FILE) from None
        raise _refused(f"{path} couldn't be read ({e.strerror or e}); nothing was added. Check that it isn't open in "
                       "another program and try again.", status=500, cause=lbd.io.THE_COMPUTER) from None


def open_source(path: Path, scratch: Path, work: Optional[Work] = None) -> Source:
    """Read what `path` holds. A bundle is unpacked into a new folder in `scratch` (its entries
    checked first: only wheels, side by side, nothing outside)."""
    if path.is_file() and path.suffix.lower() == WHEEL:
        wheels, kind, tmp = [read_wheel(path)], "wheel", None
    elif path.is_file() and path.suffix.lower() == BUNDLE:
        tmp = scratch / f"bundle-{secrets.token_hex(6)}"
        with _open_zip(path, "a plugin bundle (.lbdplugin)") as zf:
            _check_members(zf, path.name)
            files = [i for i in zf.infolist() if not i.is_dir()]
            other = [i.filename for i in files if "/" in i.filename or not is_wheel_name(i.filename)]
            if other:
                raise _refused(f"{path.name} isn't a plugin bundle LBD can read: a bundle holds only wheels (.whl), "
                               f"side by side, and it holds {', '.join(other[:3])}. Nothing was added.",
                               cause=lbd.io.YOUR_FILE)
            if work is not None:
                work.take(zf, path.name)
            _room_for(zf, scratch, path.name)
            tmp.mkdir(parents=True)
            try:
                for info in files:
                    _copy_entry(zf, info, tmp / info.filename, work=work)
            except Exception:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
        try:
            wheels = []
            for p in wheels_in(tmp):
                if work is not None:
                    work.check()
                wheels.append(read_wheel(p))
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        kind = "bundle"
    elif path.is_dir():
        wheels, kind, tmp = [read_wheel(p) for p in wheels_in(path)], "unpacked bundle", None
    else:
        raise _refused(f"{path.name} isn't a plugin: add a wheel (.whl), a plugin bundle (.lbdplugin) or a plugin's "
                       "folder")
    plugins = [w for w in wheels if w.plugin_ids]
    if not plugins:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
        raise _refused(f"{path.name} holds no LBD plugin (no wheel with an '{GROUP}' entry point); it may be a "
                       "package a plugin needs, not the plugin itself", cause=lbd.io.YOUR_FILE)
    return Source(path=path, kind=kind, plugins=plugins, included=[w for w in wheels if not w.plugin_ids],
                  scratch=tmp)


# ---- LBD's own packages


def lbd_pins() -> Dict[str, str]:
    """{package: version} of every package LBD itself has: a plugin never replaces one. The
    installed app lists those it was built with (`_pins.txt`, beside this module); otherwise the
    packages of LBD's Python."""
    if getattr(sys, "frozen", False):
        path = Path(__file__).with_name(PINS_FILE)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            raise _refused(f"this LBD can't add a plugin that lists packages: the list of its own packages ({path}) "
                           "is missing. Install LBD again.", status=500, cause=lbd.io.THE_COMPUTER) from None
        from lbd.plugins.packages import read_pins

        return read_pins(text)
    out = {}
    for dist in md.distributions():
        name = dist.metadata["Name"]
        if name and canonical(name) not in out:
            out[canonical(name)] = dist.version
    return out


def _extra_names(requirement: str) -> List[str]:
    """The extras a requirement's marker names (`extra == "socks"` gives ["socks"])."""
    return re.findall(r"""extra\s*==\s*['"]([^'"]+)['"]""", requirement)


def lbd_extras() -> Dict[str, List[str]]:
    """{package: its listed packages that need one of its extras} for LBD's own packages, so that
    a plugin listing `pkg[extra]` of a package LBD has gets the extra's packages. The installed app
    lists them (`_extras.json`, beside this module); otherwise LBD's Python's packages."""
    import json

    if getattr(sys, "frozen", False):
        path = Path(__file__).with_name(EXTRAS_FILE)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise _refused(f"this LBD can't add a plugin that lists packages: the list of its own packages' extras "
                           f"({path}) is missing or damaged. Install LBD again.", status=500,
                           cause=lbd.io.THE_COMPUTER) from None
        return {canonical(k): list(v) for k, v in data.items()}
    out: Dict[str, List[str]] = {}
    for dist in md.distributions():
        name = dist.metadata["Name"]
        lines = [r for r in (dist.requires or []) if _extra_names(r)]
        if name and lines and canonical(name) not in out:
            out[canonical(name)] = lines
    return out


def lbd_in_part() -> Dict[str, List[str]]:
    """{package: its top-level modules LBD holds} for the packages the installed app holds only in
    part (pyyaml's `yaml` without its `_yaml`): not pinned, so a plugin listing one would download
    it, and it would bring modules LBD holds. Known before it is downloaded, so the preview says so
    (review p35-install #4). The installed app lists them (`_in_part.json`, beside this module);
    LBD's Python holds every package whole (`lbd_pins` has them all): none."""
    import json

    if not getattr(sys, "frozen", False):
        return {}
    path = Path(__file__).with_name(IN_PART_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise _refused(f"this LBD can't add a plugin that lists packages: the list of the packages it holds in part "
                       f"({path}) is missing or damaged. Install LBD again.", status=500,
                       cause=lbd.io.THE_COMPUTER) from None
    return {canonical(k): [str(m) for m in v] for k, v in data.items()}


def lbd_modules() -> frozenset:
    """The top-level modules LBD itself holds (its packages', the standard library's): these come
    first on a plugin's import path, so a package a plugin installs must not bring one of the same
    name (it would never be imported; LBD's would). The installed app lists those it was built
    with (`_modules.txt`, beside this module); otherwise those of LBD's Python."""
    names = set(sys.stdlib_module_names) | set(sys.builtin_module_names)
    if getattr(sys, "frozen", False):
        path = Path(__file__).with_name(MODULES_FILE)
        try:
            names |= {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
        except OSError:
            raise _refused(f"this LBD can't add a plugin: the list of its own modules ({path}) is missing. Install LBD "
                           "again.", status=500, cause=lbd.io.THE_COMPUTER) from None
    else:
        for name in set(md.packages_distributions()) | {"lbd", "lbd_viewer"}:   # LBD itself (perhaps an editable install)
            names |= set(_namespace_parts(name))
    return frozenset(n for n in names if not n.startswith("__"))


def _namespace_parts(name: str) -> List[str]:
    """`name`, or for a namespace package (a folder without `__init__.py`, which Python joins
    across the folders of the import path: `mpl_toolkits`) the parts LBD's Python holds in it
    (`mpl_toolkits.mplot3d`): a plugin may add other parts to a namespace package, not these."""
    import importlib.util
    import pkgutil

    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return [name]
    if spec is None or spec.submodule_search_locations is None or spec.origin not in (None, "namespace"):
        return [name]
    out = []
    for child in pkgutil.iter_modules(list(spec.submodule_search_locations)):
        out += _namespace_parts(f"{name}.{child.name}")
    return out or [name]


MODULE_SUFFIXES = (".py", ".pyc", ".pyd", ".so")


def module_names(files: Sequence[str]) -> List[str]:
    """The modules a package's files bring, as LBD compares them with its own (as its RECORD, a zip
    or a folder lists them, with `/`): `pkg/...` (a package: `pkg/__init__.py`) gives `pkg`,
    `mod.py` / `mod.cp312-win_amd64.pyd` give `mod`, and in a namespace package (a folder without
    `__init__.py`) each part: `mpl_toolkits/basemap/__init__.py` gives `mpl_toolkits.basemap`. A
    wheel's `.data/purelib` and `.data/platlib` count as the top (they are installed there); its
    `.dist-info`, other `.data` and `__pycache__` aren't modules."""
    paths = []
    for f in files:
        f = f.replace("\\", "/")
        if not f or f.endswith("/"):
            continue                                       # a folder's own entry (a zip's)
        parts = f.split("/")
        if len(parts) > 2 and parts[0].endswith(".data") and parts[1] in ("purelib", "platlib"):
            parts = parts[2:]
        if parts[0].endswith((".dist-info", ".data")) or parts[0] in ("", "..", ".") or "__pycache__" in parts:
            continue
        paths.append(parts)
    packages = {tuple(p[:-1]) for p in paths if p[-1].split(".")[0] == "__init__" and p[-1].endswith(MODULE_SUFFIXES)}
    out = set()
    for parts in paths:
        for i in range(1, len(parts)):
            if tuple(parts[:i]) in packages:               # the first regular package on the way down
                out.add(".".join(parts[:i]))
                break
        else:
            if parts[-1].endswith(MODULE_SUFFIXES):        # a module on its own (perhaps in a namespace package)
                out.add(".".join(parts[:-1] + [parts[-1].split(".")[0]]))
    return sorted(out)


def held_by(names: Sequence[str], held: Sequence[str]) -> List[str]:
    """The `names` (module_names) that are, contain or lie inside one of `held`: `yaml` and
    `yaml`, `mpl_toolkits` (a package) and `mpl_toolkits.mplot3d`; not `mpl_toolkits.basemap` and
    `mpl_toolkits.mplot3d` (two parts of one namespace package)."""
    out = set()
    for n in names:
        for h in held:
            if n == h or n.startswith(h + ".") or h.startswith(n + "."):
                out.add(n)
                break
    return sorted(out)


# ---- uv


def find_uv() -> Optional[str]:
    """The `uv` program: bundled in the installed app, else the `uv` package's, else on the PATH."""
    exe = "uv.exe" if os.name == "nt" else "uv"
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "uv" / exe
        return str(bundled) if bundled.is_file() else None
    with contextlib.suppress(Exception):
        import uv  # the package LBD Viewer depends on: only its program's path is used

        return uv.find_uv_bin()
    return shutil.which("uv")


@dataclass
class Uv:
    """How `uv` is run: its program, the Python it resolves and installs for, and its environment."""
    program: Optional[str]
    tools: Path                     # <local data>/plugin-tools: the installed app's Python for uv

    def python_args(self) -> List[str]:
        if getattr(sys, "frozen", False):
            own = self.own_python()
            if own is not None:
                return ["--python", str(own)]
            return ["--python", f"{sys.version_info.major}.{sys.version_info.minor}", "--managed-python"]
        return ["--python", sys.executable]

    def own_python(self) -> Optional[Path]:
        """Windows: the newest Python of the app's version that `uv` downloaded for LBD, in its own
        folder (`cpython-3.12.13-…`). By version alone `uv` goes through a link it makes to it
        (`cpython-3.12-…`, a junction), which Windows refuses a program started by some installers
        ("untrusted mount point", error 448). None: none there yet, or another system."""
        if os.name != "nt":
            return None
        folder = Path(self.env()["UV_PYTHON_INSTALL_DIR"])
        pattern = re.compile(rf"cpython-({sys.version_info.major}\.{sys.version_info.minor}\.\d+)-")
        there = []
        try:
            for entry in os.scandir(folder):
                named = pattern.match(entry.name)
                if named and not _is_link(entry):
                    python = Path(entry.path) / "python.exe"
                    if python.is_file():
                        there.append((_version(named[1]), python))
        except OSError:
            return None
        return max(there)[1] if there else None

    def env(self) -> Dict[str, str]:
        env = dict(os.environ)
        env.setdefault("UV_CACHE_DIR", str(self.tools / "uv-cache"))     # LBD's own, beside its plugins
        if getattr(sys, "frozen", False):
            env.setdefault("UV_PYTHON_INSTALL_DIR", str(self.tools / "python"))
        env.pop("VIRTUAL_ENV", None)                  # never the environment a terminal had active
        for name in UV_LEFT_OUT:                      # LBD's pins and checksums are never loosened
            env.pop(name, None)
        env.setdefault("UV_NO_PROGRESS", "1")
        return env

    def run(self, args: Sequence[str], why: str, work: Optional[Work] = None) -> str:
        """Run `uv <args>`; its output, or refused with what `uv` said. `work`: the preview or add
        it is part of (its Stop ends this `uv` too)."""
        before = self.python_args()
        try:
            return self._run(args, why, work)
        except UvFailed:
            # the first time `uv` downloads the Python, then may be refused its link to it (`own_python`)
            if self.python_args() == before:
                raise
            return self._run(args, why, work)

    def _run(self, args: Sequence[str], why: str, work: Optional[Work] = None) -> str:
        if work is not None:
            work.check()
        if self.program is None:
            raise _refused(f"LBD can't {why}: its tool for packages (uv) wasn't found. Install LBD again (or "
                           "`pip install uv` beside LBD).", status=500, cause=lbd.io.THE_COMPUTER)
        cmd = [self.program, *args, "--no-config", *self.python_args()]
        kw: Dict[str, Any] = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            # in LBD's own folder: where LBD was started may hold a `.venv`, which uv would look at
            self.tools.mkdir(parents=True, exist_ok=True)
            process = subprocess.Popen(cmd, cwd=self.tools, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                       errors="replace", env=self.env(), stdin=subprocess.DEVNULL, **kw)
        except OSError as e:
            raise _refused(f"LBD couldn't {why}: its tool for packages (uv) didn't start ({e}).", status=500,
                           cause=lbd.io.THE_COMPUTER) from None
        if work is not None:
            with work.lock:
                work.processes.add(process)
            if work.stopped.is_set():                  # stopped while it started
                with contextlib.suppress(OSError):
                    process.kill()
        try:
            out, err = process.communicate(timeout=UV_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise _refused(f"LBD couldn't {why}: it took longer than {UV_TIMEOUT // 60} minutes. Nothing was added; "
                           "try again with a faster connection.", status=500, cause=lbd.io.THE_COMPUTER) from None
        finally:
            if work is not None:
                with work.lock:
                    work.processes.discard(process)
        if work is not None and work.stopped.is_set():
            raise Stopped(f"LBD stopped to {why}, as asked; nothing was added.", status=409, cause=lbd.io.YOUR_ACTION)
        if process.returncode != 0:
            said = "\n".join(line for line in (err or "").strip().splitlines() if line.strip())[-2000:]
            raise UvFailed(said or f"uv ended with code {process.returncode}")
        return out


def _find_links(folders: Sequence[Path]) -> List[str]:
    """`--find-links` for each folder, and for those of `UV_FIND_LINKS` (given on the command
    line, uv would use only these)."""
    out = []
    for f in [str(f) for f in folders] + [f for f in os.environ.get("UV_FIND_LINKS", "").split(",") if f.strip()]:
        f = f.strip()
        out += ["--find-links", os.path.abspath(f) if os.path.exists(f) else f]      # uv runs in another folder
    return out


class UvFailed(Exception):
    """`uv` refused or failed: its own words (always turned into a PluginRefused with LBD's)."""

    cause = lbd.io.A_PLUGIN


# ---- a plugin's packages


@dataclass
class Package:
    """A package a plugin needs that LBD doesn't have: installed into the plugin's folder."""
    name: str
    version: str
    source: str                     # "included" (in the plugin's file) or "download"
    size: Optional[int] = None
    wheel: Optional[Wheel] = None   # included
    sha256: Optional[str] = None    # download

    def page(self) -> Dict[str, Any]:
        return {"name": self.name, "version": self.version, "source": self.source, "size": self.size,
                "sha256": self.sha256}

    def shown(self) -> str:
        """The package as the page is shown it and gives it back to Add: `name==version`, and a
        download's checksum (`name==version --hash=sha256:…`): Add installs that file or nothing."""
        return f"{self.name}=={self.version}" + (f" --hash=sha256:{self.sha256}" if self.sha256 else "")


def _requirements(texts: Sequence[str], extras: Sequence[str] = ()):
    """The requirements of `texts` that apply here (their markers, with each of `extras`): the rule
    of lbd.plugins.packages, which `lbd plugin check` and `lbd plugin bundle` apply too."""
    from lbd.plugins.packages import PackageRefused, requirements

    try:
        return requirements(texts, extras)
    except PackageRefused as e:
        if e.kind == "address":
            raise _refused(f"{e}. Ask the plugin's author.", status=409, cause=lbd.io.A_PLUGIN) from None
        raise _refused(str(e), cause=lbd.io.A_PLUGIN) from None


def _fits(req, version: str) -> bool:
    from lbd.plugins.packages import fits

    return fits(req, version)


def resolve(plugin: Wheel, included: Sequence[Wheel], pins: Dict[str, str], uv: Uv,
            find_links: Sequence[Path], work: Optional[Work] = None,
            extras: Optional[Dict[str, List[str]]] = None) -> List[Package]:
    """The packages to install into the plugin's folder, in name order. Refused with the reason
    for a clash with LBD's own packages, a package that can't be found, or one that only exists
    for another Python or system."""
    from lbd.plugins.packages import clash

    by_name: Dict[str, List[Wheel]] = {}
    for w in included:
        by_name.setdefault(w.name, []).append(w)
    chosen: Dict[str, Wheel] = {}
    missing: List[str] = []
    clashes: List[str] = []
    queue = [(r, plugin.name) for r in _requirements(plugin.requires)]
    while queue:
        req, who = queue.pop(0)
        name = canonical(req.name)
        if name in pins:
            said = clash(req, pins, who)
            if said:
                clashes.append(said)
            elif req.extras:
                missing.append(str(req))               # LBD's own, but its extras' packages may be missing: uv
            continue
        if name in chosen:
            if not _fits(req, chosen[name].version):
                missing.append(str(req))               # two included wheels disagree: uv works it out
            continue
        fitting = sorted((w for w in by_name.get(name, []) if w.fits() and _fits(req, w.version)),
                         key=lambda w: _version(w.version), reverse=True)
        if fitting:
            chosen[name] = fitting[0]
            queue += [(r, f"{name} {fitting[0].version}") for r in _requirements(fitting[0].requires, sorted(req.extras))]
        else:
            missing.append(str(req))
    if clashes:
        raise _refused(f"{plugin.name} {plugin.version} can't be added: " + "; ".join(clashes) + ". LBD's own packages "
                       "are never replaced; ask the plugin's author for a version that works with these.",
                       status=409, cause=lbd.io.A_PLUGIN)
    packages = {n: Package(n, w.version, "included", w.size, wheel=w) for n, w in chosen.items()}
    if missing:
        packages.update(_resolve_with_uv(plugin, chosen, pins, uv, find_links, work, extras or {}))
    return [packages[n] for n in sorted(packages)]


def _version(text: str):
    from packaging.version import InvalidVersion, Version

    try:
        return Version(text)
    except InvalidVersion:
        return Version("0")


def _local_size(wheel: Dict[str, Any]) -> Optional[int]:
    """The size of a wheel `uv` found in a folder (`UV_FIND_LINKS`): its lock names it by path."""
    where = wheel.get("path") or wheel.get("url") or ""
    if where.startswith("file:"):
        from urllib.parse import urlparse
        from urllib.request import url2pathname

        where = url2pathname(urlparse(where).path)
    try:
        return Path(where).stat().st_size if where else None
    except OSError:
        return None


def _stand_ins(pins: Dict[str, str], folder: Path, extras: Optional[Dict[str, List[str]]] = None) -> None:
    """A wheel for each of LBD's own packages that holds only its name and version, so that `uv`
    knows them without asking an index (offline, and for LBD's own development versions, which no
    index has). Held at LBD's versions by the constraints and left out of the answer, they are
    never installed. They list only the packages of their extras (`extras`, from `lbd_extras`):
    everything else they need is LBD's already, but `pkg[extra]` may need a package LBD hasn't."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, version in pins.items():
        dist = name.replace("-", "_")
        info = f"{dist}-{version}.dist-info"
        lines = (extras or {}).get(name, [])
        provides = sorted({x for line in lines for x in _extra_names(line)})
        meta = (f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
                + "".join(f"Provides-Extra: {x}\n" for x in provides) + "".join(f"Requires-Dist: {r}\n" for r in lines))
        files = {f"{info}/METADATA": meta.encode(),
                 f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: lbd\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
        record = "".join(f"{p},sha256={_b64(hashlib.sha256(d).digest())},{len(d)}\n" for p, d in files.items())
        files[f"{info}/RECORD"] = (record + f"{info}/RECORD,,\n").encode()
        with zipfile.ZipFile(folder / f"{dist}-{version}-py3-none-any.whl", "w") as zf:
            for p, d in files.items():
                zf.writestr(p, d)


def _resolve_with_uv(plugin: Wheel, chosen: Dict[str, Wheel], pins: Dict[str, str], uv: Uv,
                     find_links: Sequence[Path], work: Optional[Work] = None,
                     extras: Optional[Dict[str, List[str]]] = None) -> Dict[str, Package]:
    """What `uv` resolves for the plugin's requirements, LBD's packages and the included wheels
    chosen held at their versions (constraints). LBD's own are left out of the answer."""
    import tempfile

    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover
        import tomli as tomllib

    with tempfile.TemporaryDirectory(prefix="lbd-plugin-") as tmp:
        req = Path(tmp) / "requirements.in"
        req.write_text("".join(r + "\n" for r in plugin.requires), encoding="utf-8")
        constraints = Path(tmp) / "constraints.txt"
        constraints.write_text("".join(f"{n}=={v}\n" for n, v in sorted({**pins, **{n: w.version for n, w in chosen.items()}}.items())),
                               encoding="utf-8")
        own = Path(tmp) / "lbd-own"
        _stand_ins(pins, own, extras)
        args = ["pip", "compile", str(req), "--constraint", str(constraints), "--format", "pylock.toml",
                "--no-header", "--only-binary", ":all:", "--quiet", "--find-links", str(own)]
        args += _find_links(find_links)
        try:
            text = uv.run(args, f"work out the packages {plugin.name} needs", work)
        except UvFailed as e:
            raise _refused(f"{plugin.name} {plugin.version} can't be added: the packages it needs can't be installed "
                           f"next to LBD's own. uv said: {e}", status=409, cause=lbd.io.A_PLUGIN) from None
    try:
        lock = tomllib.loads(text)
    except ValueError as e:
        raise _refused(f"LBD couldn't read uv's list of packages ({e})", status=500, cause=lbd.io.THE_COMPUTER) from None
    out = {}
    for p in lock.get("packages", []):
        name = canonical(p["name"])
        if name in pins:
            continue                                   # LBD's own, at LBD's version (a constraint)
        if name in chosen:
            w = chosen[name]
            out[name] = Package(name, w.version, "included", w.size, wheel=w)
            continue
        by_address = next((k for k in ("archive", "vcs", "directory") if p.get(k)), None)
        if by_address is not None:
            where = p[by_address].get("url") or p[by_address].get("path") or ""
            raise _refused(f"{plugin.name} {plugin.version} can't be added: a package it needs lists {p['name']} by its "
                           f"address ({where}); LBD installs packages by name and version only (from an index, or "
                           "included in the plugin's file). Ask the plugin's author.", status=409, cause=lbd.io.A_PLUGIN)
        wheels = p.get("wheels") or []
        if not wheels:
            raise _refused(f"{plugin.name} needs {p['name']} {p.get('version', '')}, which has no wheel for this Python "
                           f"({sys.version.split()[0]} on {_platform_words()}); LBD installs only wheels",
                           status=409, cause=lbd.io.A_PLUGIN)
        w = wheels[0]
        sha256 = (w.get("hashes") or {}).get("sha256")
        if not sha256:
            raise _refused(f"{plugin.name} needs {p['name']} {p.get('version', '')}, and the package source gives no "
                           "checksum for it; LBD installs only packages it can check against the list it showed. Use "
                           "an index that publishes checksums, or include the package in the plugin's file.",
                           status=409, cause=lbd.io.A_PLUGIN)
        out[name] = Package(name, str(p.get("version", "")), "download", w.get("size") or _local_size(w),
                            sha256=sha256)
    return out


def install_packages(packages: Sequence[Package], target: Path, uv: Uv, find_links: Sequence[Path],
                     plugin: str, work: Optional[Work] = None) -> None:
    """Install the packages into `target`: the included wheels unpacked, the others by `uv`
    (`--target`, `--no-deps`, each at the version and checksum shown)."""
    for p in packages:
        if p.source == "included":
            install_wheel(p.wheel.path, target, work)
    downloads = [p for p in packages if p.source == "download"]
    if not downloads:
        return
    import tempfile

    with tempfile.TemporaryDirectory(prefix="lbd-plugin-") as tmp:
        req = Path(tmp) / "requirements.txt"
        unchecked = [p.name for p in downloads if not p.sha256]
        if unchecked:                                   # resolve() refuses these: never installed unchecked
            raise _refused(f"the packages {plugin} needs couldn't be installed: no checksum for {', '.join(unchecked)}; "
                           "nothing was added.", status=409, cause=lbd.io.A_PLUGIN)
        req.write_text("".join(f"{p.name}=={p.version} --hash=sha256:{p.sha256}\n" for p in downloads),
                       encoding="utf-8")
        args = ["pip", "install", "--target", str(target), "--no-deps", "--only-binary", ":all:", "-r", str(req),
                "--quiet", "--require-hashes"]
        args += _find_links(find_links)
        try:
            uv.run(args, f"install the packages {plugin} needs", work)
        except UvFailed as e:
            raise _refused(f"the packages {plugin} needs couldn't be installed; nothing was added. uv said: {e}",
                           status=500, cause=lbd.io.THE_COMPUTER) from None


# ---- the packages of a project folder


def packages_folder(plugin_folder: Path) -> Path:
    """Where the packages of the project folders added are, one folder per plugin id: beside the
    plugin folder, never in it (LBD looks for plugins there)."""
    return plugin_folder.parent / "plugin-packages"


def _version_here(name: str, folder: Optional[Path] = None) -> Optional[str]:
    """The version of a package installed in `folder` (default: the Python LBD runs with)."""
    try:
        if folder is None:
            return md.version(name)
        return next((d.version for d in md.distributions(path=[str(folder)])
                     if canonical(d.metadata["Name"] or "") == canonical(name)), None)
    except md.PackageNotFoundError:
        return None


def _not_here(requires: Sequence[str], folder: Optional[Path] = None) -> List[str]:
    """Those of the listed packages that apply here and that neither the Python LBD runs with nor
    `folder` has at a version that fits, as written. One that can't be read counts as missing:
    `resolve` says what is wrong with it. (An address, `pkg @ file:…`, is fine once it is installed.)"""
    from packaging.requirements import InvalidRequirement, Requirement

    out = []
    for text in requires:
        try:
            req = Requirement(text)
        except InvalidRequirement:
            out.append(text)
            continue
        if req.marker is not None and not req.marker.evaluate({"extra": ""}):
            continue
        have = [_version_here(req.name)] + ([_version_here(req.name, folder)] if folder is not None else [])
        if not any(v is not None and _fits(req, v) for v in have):
            out.append(text)
    return out


def missing_packages(found: Any, pins: Callable[[], Dict[str, str]]) -> List[str]:
    """The packages an added project folder lists that its process wouldn't find, as written.
    `pins`: LBD's own packages, asked only when one isn't found otherwise (reading them is slow)."""
    missing = _not_here(found.requires, found.packages)
    if not missing:
        return []
    own, out = pins(), []
    for text in missing:
        try:
            out += [text for req in _requirements([text]) if canonical(req.name) not in own
                    or not _fits(req, own[canonical(req.name)])]
        except PluginRefused:
            out.append(text)
    return out


# ---- the plugin folder


def staging_folder(plugin_folder: Path) -> Path:
    """Where a plugin is put together before it is moved into the plugin folder: beside it (the
    same disk, so the move is one step), never inside it (LBD would find a half-added plugin)."""
    return plugin_folder.parent / "plugin-staging"


def aside_folder(plugin_folder: Path) -> Path:
    """Where a folder taken out of the plugin folder waits to be deleted: `<plugins>/.removing`,
    inside the plugin folder (so on its own disk: the move is one step even when the plugin folder
    is on another disk than LBD's other data); `lbd.plugins.discovery` skips it."""
    return plugin_folder / ASIDE


def new_scratch(plugin_folder: Path) -> Path:
    path = staging_folder(plugin_folder) / secrets.token_hex(8)
    path.mkdir(parents=True)
    return path


def clear_staging(plugin_folder: Path) -> List[str]:
    """What an add cut short (the viewer stopped) or a delete that failed (a module still loaded)
    left behind: what the staging and the aside folders hold when this is called, deleted (at the
    viewer's start; a preview starting meanwhile makes a new folder there, which is left alone).
    What still can't be deleted stays until the next start; returned."""
    left = []
    for folder in (staging_folder(plugin_folder), aside_folder(plugin_folder)):
        try:
            children = list(folder.iterdir())
        except OSError:
            continue
        for child in children:
            try:
                shutil.rmtree(child) if child.is_dir() else child.unlink()
            except OSError:
                left.append(str(child))
    return left


def installed_versions(plugin_folder: Path, plugin_id: str) -> List[str]:
    folder = plugin_folder / plugin_id
    if not folder.is_dir():
        return []
    return sorted((p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")), key=_version)


def newer(a: str, b: str) -> bool:
    """`a` is a newer version than `b` (Python's version rules)."""
    return _version(a) > _version(b)


REMOVE_WAIT = 10.0      # seconds a plugin's folder still in use is waited for (its processes ending)


def move_aside(path: Path, aside: Path) -> Optional[Path]:
    """Take `path` out of the plugin folder in one step: moved into `aside` (`aside_folder`, on the
    same disk). On Windows the move is tried again for up to `REMOVE_WAIT` s while Windows refuses
    it (a file of it open without sharing: an antivirus scan, a process of the plugin ending); a
    compiled module a process has loaded doesn't stop the move (its delete fails instead, in
    `delete_aside`). Where it went; None when `path` isn't there."""
    from .files import _while_in_use

    if not path.exists():
        return None
    aside.mkdir(parents=True, exist_ok=True)
    gone = aside / f"removed-{secrets.token_hex(6)}"
    _while_in_use(lambda: os.replace(path, gone), wait=REMOVE_WAIT)
    return gone


def delete_aside(gone: Optional[Path], what: Path) -> bool:
    """Delete a folder `move_aside` moved (`what`: where it was). What can't be deleted (a module a
    process still has loaded) is said in LBD's log and deleted at LBD's next start
    (`clear_staging`); it is out of the plugin folder already, so it is never used. True when gone."""
    from .files import _while_in_use

    if gone is None:
        return True
    try:
        _while_in_use(lambda: shutil.rmtree(gone) if gone.exists() else None)
        return True
    except OSError as e:
        from . import log

        log.write("Warning", f"{what} was taken out of LBD's plugin folder, but deleting it from {gone} failed "
                  f"({e.strerror or e}); LBD deletes it at its next start.", cause=lbd.io.THE_COMPUTER)
        return False


def remove_tree(path: Path, aside: Optional[Path] = None) -> None:
    """Delete a folder; on Windows a file open elsewhere for a moment (an antivirus scan, the
    plugin's process ending) is waited for, as files.py does. With `aside` (`aside_folder`) it is
    first moved there in one step (`move_aside`), then deleted (`delete_aside`): a plugin is
    removed whole or left whole, never half."""
    from .files import _while_in_use

    if aside is None:
        _while_in_use(lambda: shutil.rmtree(path) if path.exists() else None)
        return
    delete_aside(move_aside(path, aside), path)


def _inside_or_refused(path: Path, folder: Path, what: str) -> None:
    """`path` lies inside `folder` (resolved: no `..`, link or drive leads elsewhere), else refused."""
    root = folder.resolve()
    if root not in path.resolve().parents:
        raise _refused(f"{what} wasn't used: it would be put at {path}, outside {folder}. Nothing was added; ask the "
                       "plugin's author for a proper file.", cause=lbd.io.A_PLUGIN)


def _os_words(e: OSError) -> str:
    where = f" ({e.filename})" if getattr(e, "filename", None) else ""
    return f"{e.strerror or e}{where}"


# ---- adding: what the dialog shows first, then the plugins added


@dataclass
class Prepared:
    """One plugin of the file, unpacked in the staging folder and read: `found` as LBD will see it
    (`lbd.plugins.Found`), the packages to install, the version it replaces (an update), or why
    it can't be added (`error`)."""
    wheel: Any                      # a Wheel; for a project folder its name, version and listed packages
    staged: Path                    # <scratch>/<n>/<id>/<version>
    found: Any = None
    packages: List[Package] = field(default_factory=list)
    update_from: Optional[str] = None
    error: Optional[str] = None

    @property
    def id(self) -> str:
        return self.found.id if self.found is not None else self.wheel.name

    def page(self) -> Dict[str, Any]:
        f = self.found
        return {"id": self.id, "name": f.name if f is not None else self.wheel.name,
                "version": f.version if f is not None else self.wheel.version,
                "usable": self.error is None, "error": self.error,
                "metadata": dict(f.metadata) if f is not None else {},
                "manifest": _manifest_of(f),
                "packages": [p.page() for p in self.packages],
                "download": sum(p.size or 0 for p in self.packages if p.source == "download"),
                "update_from": self.update_from}

    def expected(self) -> List[str]:
        """The packages as the page was shown them (`Package.shown`)."""
        return [p.shown() for p in self.packages]


def _manifest_of(found: Any) -> Optional[Dict[str, Any]]:
    return found.manifest.model_dump(mode="json") if found is not None and found.manifest is not None else None


# The version an added plugin updates, per plugin id (None: it isn't added yet): the viewer's
# plugins give the version that is on (plugin_state.Plugins), never merely the newest folder.
UpdateBase = Callable[[str], Optional[str]]


class Adding:
    """Adding plugins from a file or a folder of wheels into LBD's plugin folder. `preview` reads
    and works out everything and adds nothing; `add` does it again and adds the plugins that can
    be added (each off until turned on), refusing when the packages differ from those shown."""

    def __init__(self, plugin_folder: Path, uv: Optional[Uv] = None, pins: Optional[Dict[str, str]] = None):
        self.folder = Path(plugin_folder)
        self.uv = uv or Uv(find_uv(), self.folder.parent / "plugin-tools")
        self._pins = pins
        self._modules: Optional[frozenset] = None
        self._extras: Optional[Dict[str, List[str]]] = None
        self._in_part: Optional[Dict[str, List[str]]] = None
        self._previews: Dict[str, Work] = {}         # by the page's token: its Stop ends that one only
        self._previews_lock = threading.Lock()

    @property
    def pins(self) -> Dict[str, str]:
        if self._pins is None:
            self._pins = lbd_pins()
        return self._pins

    @property
    def extras(self) -> Dict[str, List[str]]:
        if self._extras is None:
            self._extras = lbd_extras()
        return self._extras

    @property
    def in_part(self) -> Dict[str, List[str]]:
        if self._in_part is None:
            self._in_part = lbd_in_part()
        return self._in_part

    @property
    def modules(self) -> frozenset:
        if self._modules is None:
            self._modules = lbd_modules()
        return self._modules

    def _newest(self, plugin_id: str) -> Optional[str]:
        have = installed_versions(self.folder, plugin_id)
        return max(have, key=_version) if have else None

    @staticmethod
    def _for_this_system(source: Source) -> List[Tuple[Wheel, Optional[str]]]:
        """The plugin wheels to read, each with why it can't be added (or None). A bundle may hold
        one plugin as wheels for several systems: the one for this system is used, the others left
        out; two for this system, or none, are refused, naming them."""
        groups: Dict[str, List[Wheel]] = {}
        out: List[Tuple[Wheel, Optional[str]]] = []
        for w in source.plugins:
            if len(w.plugin_ids) != 1:
                out.append((w, f"{w.path.name} names {len(w.plugin_ids)} plugins ({', '.join(w.plugin_ids)}); "
                               "a plugin's package names one, its own id"))
            else:
                groups.setdefault(w.plugin_ids[0], []).append(w)
        for pid, group in groups.items():
            fitting = [w for w in group if w.fits()]
            if len(group) == 1:
                out.append((group[0], None if fitting else group[0].why_not_fit()))
            elif len(fitting) == 1:
                out.append((fitting[0], None))
            elif fitting:
                out.append((fitting[0], f"{pid} is in {source.path.name} more than once for this system "
                                        f"({', '.join(w.path.name for w in fitting)}); a bundle holds each plugin once "
                                        "per system"))
            else:
                systems = sorted({t.platform for w in group for t in w.tags})
                out.append((group[0], f"{pid} is in {source.path.name} only for other systems ({', '.join(systems)}), "
                                      f"not for this LBD (Python {sys.version.split()[0]} on {_platform_words()})"))
        return out

    def _prepare(self, source: Source, scratch: Path, work: Work, base: Optional[UpdateBase]) -> List[Prepared]:
        from lbd.plugins.discovery import in_plugin_folder

        out = []
        for n, (wheel, why) in enumerate(self._for_this_system(source)):
            work.check()
            pid = wheel.plugin_ids[0]
            staged = scratch / f"p{n}" / pid / wheel.metadata_version
            _inside_or_refused(staged, scratch, wheel.path.name)      # read_wheel checked the names: a last guard
            item = Prepared(wheel=wheel, staged=staged)
            out.append(item)
            if why is not None:
                item.error = why
                continue
            install_wheel(wheel.path, staged, work)
            found = [f for f in in_plugin_folder(scratch / f"p{n}") if f.id == pid]
            item.found = found[0] if found else None
            if item.found is None:
                item.error = f"{wheel.path.name}: its plugin {pid} can't be read"
                continue
            if item.found.error:
                item.error = item.found.error
                continue
            current = base(item.id) if base is not None else self._newest(item.id)
            if current is not None:
                if _version(item.found.version) == _version(current):
                    item.error = f"{item.found.name} {item.found.version} is already added."
                    continue
                if not newer(item.found.version, current):
                    item.error = (f"{item.found.name} {current} is added already; {item.found.version} is an older "
                                  f"version, so it isn't added (plugins update only to a newer version). To go back "
                                  f"to {item.found.version}, remove {item.found.name} first.")
                    continue
                item.update_from = current
            try:
                item.packages = resolve(wheel, source.included, self.pins, self.uv, source.wheel_folders, work,
                                        self.extras)
                names = list(self._files_of(staged))
                for package in item.packages:
                    if package.wheel is not None:
                        with _open_zip(package.wheel.path, "a wheel") as zf:
                            names += zf.namelist()
                # a download's files are known once installed (Add checks them), but one of a
                # package the app holds in part is known now: its modules LBD holds
                known = [m for package in item.packages if package.source == "download"
                         for m in (self.in_part.get(package.name) or [])]
                self._refuse_shadowed(item, names, known)
            except Stopped:
                raise
            except PluginRefused as e:
                item.error = str(e)
        return out

    def _refuse_shadowed(self, item: Prepared, files: Sequence[str], modules: Sequence[str] = ()) -> None:
        """Refused when the plugin or a package it installs brings a module LBD holds too (by name;
        in a namespace package, by its parts): LBD's own comes first on the plugin's import path,
        so the plugin would run against a copy it wasn't made for (or not find a part LBD left
        out), without a word. `modules`: more modules it would bring (a download of a package the app
        holds in part, `lbd_in_part`)."""
        held = held_by(sorted(set(module_names(files)) | set(modules)), sorted(self.modules))
        if held:
            raise _refused(f"{item.found.name} {item.found.version} can't be added: it would install "
                           f"{', '.join(held)}, which LBD holds itself, so LBD's own copy would be used instead of the "
                           "one the plugin was made for. LBD's own packages are never replaced; ask the plugin's "
                           "author for a version that works with LBD's.", status=409, cause=lbd.io.A_PLUGIN)

    @staticmethod
    def _files_of(folder: Path) -> Dict[str, str]:
        return {p.relative_to(folder).as_posix(): _file_digest(p) for p in folder.rglob("*") if p.is_file()}

    # -- the dialog's reading, and its Stop

    def _begin(self, token: Optional[str]) -> Work:
        if token is None:
            return Work()
        with self._previews_lock:
            work = self._previews.get(token)          # stopped before it began: stays stopped
            if work is None:
                work = self._previews[token] = Work()
            return work

    def _end(self, token: Optional[str]) -> None:
        if token is not None:
            with self._previews_lock:
                self._previews.pop(token, None)

    def stop_preview(self, token: str) -> int:
        """The dialog's Stop: the preview of `token` (that page's reading) ends at its next step,
        its `uv` at once; other pages' previews go on. 1 if it was running, else 0 (it is
        remembered as stopped, in case its request hasn't arrived yet)."""
        with self._previews_lock:
            work = self._previews.get(token)
            if work is None:
                while len(self._previews) >= 64:          # stops of previews that never came: the oldest go
                    self._previews.pop(next(iter(self._previews)))
                self._previews[token] = work = Work()
                work.stopped.set()
                return 0
        return work.stop()

    def preview(self, path: Path, token: Optional[str] = None, base: Optional[UpdateBase] = None) -> Dict[str, Any]:
        """What adding `path` would add: each plugin with its manifest, the packages it needs (with
        sizes and, for a download, its checksum; "download" ones are fetched when it is added), the
        version it updates (`base`: per id the version it would update, see `UpdateBase`), or why it
        can't be added; `sha256`, the checksum of what was read (Add is given it back). Nothing is
        added, nothing of the plugins runs. `token`: the page's name for this reading (its Stop)."""
        work = self._begin(token)
        scratch = new_scratch(self.folder)
        try:
            copy, digest = snapshot(path, scratch, work)
            source = open_source(copy, scratch, work)
            try:
                items = self._prepare(source, scratch, work, base)
            finally:
                source.close()
            work.check()
            return {"kind": source.kind, "sha256": digest, "plugins": [p.page() for p in items]}
        finally:
            self._end(token)
            shutil.rmtree(scratch, ignore_errors=True)

    # -- adding

    def add(self, path: Path, expected: Dict[str, List[str]], sha256: str, base: Optional[UpdateBase] = None,
            commit: Optional[Callable[[List[Prepared]], None]] = None) -> Tuple[List[Prepared], List[Prepared]]:
        """Add the plugins of `path` that can be added: (added, refused). `sha256`: the checksum
        the page was shown (`preview`); a file that changed since is refused whole. `expected`:
        per plugin id the packages the page showed (`Package.shown`); a plugin whose packages
        differ now, or that wasn't shown, isn't added (refused with the reason), as one shown as
        not usable isn't. The others are put together in the staging folder and checked, each
        alone (its own reason when it fails); only when all of them passed are they moved in
        (`commit`, default `move_in_all`): a file's plugins are added all together or none."""
        work = Work()
        scratch = new_scratch(self.folder)
        try:
            copy, digest = snapshot(path, scratch, work)
            if digest != sha256:
                raise _refused(f"{path.name} changed since it was shown; nothing was added. Read it again before adding "
                               "it.", status=409, cause=lbd.io.YOUR_ACTION)
            source = open_source(copy, scratch, work)
            try:
                items = self._prepare(source, scratch, work, base)
                ready, refused = [], []
                for item in items:
                    if item.error is None and item.id not in expected:
                        item.error = (f"{item.found.name} {item.found.version} wasn't shown before Add; nothing of it "
                                      "was added. Read the file again before adding it.")
                    elif item.error is None and sorted(expected[item.id]) != sorted(item.expected()):
                        now = ", ".join(f"{p.name}=={p.version}" for p in item.packages) or "none"
                        item.error = (f"the packages {item.found.name} needs changed since they were shown (now: {now}; "
                                      "a package's file may differ from the one shown); look at the file again before "
                                      "adding it")
                    (refused if item.error is not None else ready).append(item)
                failed: List[Tuple[Prepared, BaseException]] = []
                for item in ready:
                    try:
                        self._stage(item, source, work)
                    except Exception as e:      # noqa: BLE001 - each plugin's own reason; nothing is added then
                        why = str(e) if isinstance(e, PluginRefused) else (
                            _os_words(e) if isinstance(e, OSError) else f"{type(e).__name__}: {e}")
                        item.error = f"{item.found.name} {item.found.version} wasn't added: {why}"
                        failed.append((item, e))
                if failed:
                    together = " (a file's plugins are added all together or not at all)" if len(ready) > 1 else ""
                    raise _refused("Nothing was added" + together + ": " + "; ".join(i.error for i, _ in failed),
                                   status=409, cause=lbd.io.cause_of(failed[0][1]))
                if ready:
                    (commit or self.move_in_all)(ready)
            finally:
                source.close()
            return ready, refused
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    # -- the packages of a project folder

    def _prepare_projects(self, found: Sequence[Any], scratch: Path, work: Work) -> List[Prepared]:
        """The packages each plugin of a project folder needs installed, or why it can't have them."""
        out = []
        for f in found:
            work.check()
            project = SimpleNamespace(name=f.distribution, version=f.version, requires=_not_here(f.requires))
            item = Prepared(wheel=project, staged=scratch / "packages" / f.id, found=f, error=f.error)
            out.append(item)
            if item.error is not None or not project.requires:
                continue
            try:
                _inside_or_refused(item.staged, scratch, f.name)
                item.packages = resolve(project, [], self.pins, self.uv, [], work, self.extras)
                self._refuse_shadowed(item, [], [m for p in item.packages for m in (self.in_part.get(p.name) or [])])
            except Stopped:
                raise
            except PluginRefused as e:
                item.error = str(e)
        return out

    def preview_projects(self, found: Sequence[Any], token: Optional[str] = None) -> List[Dict[str, Any]]:
        """What adding a project folder's plugins (`found`) would add: as `preview`'s "plugins"."""
        work = self._begin(token)
        scratch = new_scratch(self.folder)
        try:
            items = self._prepare_projects(found, scratch, work)
            work.check()
            return [i.page() for i in items]
        finally:
            self._end(token)
            shutil.rmtree(scratch, ignore_errors=True)

    def add_projects(self, found: Sequence[Any], expected: Optional[Dict[str, List[str]]]) -> Dict[str, List[Package]]:
        """Install the packages of a project folder's plugins, each into `packages_folder`/<id>, as
        they were shown (`expected`, as in `add`): per plugin id what was installed. Refused whole,
        with nothing left installed, when one can't be."""
        work = Work()
        scratch = new_scratch(self.folder)
        try:
            items = self._prepare_projects(found, scratch, work)
            for item in items:
                if item.error is not None and item.found.error is None:
                    raise _refused(item.error, status=409, cause=lbd.io.A_PLUGIN)
                if sorted((expected or {}).get(item.id, [])) != sorted(item.expected()):
                    now = ", ".join(f"{p.name}=={p.version}" for p in item.packages) or "none"
                    raise _refused(f"the packages {item.found.name} needs aren't the ones that were shown (now: {now}). "
                                   "Nothing was added. Read the folder again (Add a plugin → Read it), then Add.",
                                   status=409, cause=lbd.io.YOUR_ACTION)
            for item in items:
                if item.packages:
                    item.staged.mkdir(parents=True)
                    install_packages(item.packages, item.staged, self.uv, [], item.found.name, work)
                    self._refuse_shadowed(item, list(self._files_of(item.staged)))
            moved: List[Path] = []
            try:
                for item in items:
                    dest = packages_folder(self.folder) / item.id
                    remove_tree(dest, aside_folder(self.folder))        # left by one added before
                    if item.packages:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(item.staged, dest)
                        moved.append(dest)
            except OSError as e:
                for dest in moved:
                    with contextlib.suppress(OSError):
                        remove_tree(dest, aside_folder(self.folder))
                raise _refused(f"Nothing was added: the packages couldn't be put into {packages_folder(self.folder)} "
                               f"({_os_words(e)}). Make room, or close the program that holds them, and add the folder "
                               "again.", status=500, cause=lbd.io.THE_COMPUTER) from None
            return {i.id: i.packages for i in items}
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def _stage(self, item: Prepared, source: Source, work: Work) -> None:
        """The plugin's packages installed beside it in the staging folder, and checked: no file of
        the plugin changed by a package, no module LBD holds, and the folder found as LBD will find
        it in the plugin folder holds the plugin shown and the packages shown, nothing else."""
        own = self._files_of(item.staged)
        install_packages(item.packages, item.staged, self.uv, source.wheel_folders, item.found.name, work)
        now = self._files_of(item.staged)
        changed = sorted(f for f, d in own.items() if now.get(f) != d)
        if changed:
            raise _refused(f"a package it installs would change its own files ({', '.join(changed[:3])}"
                           f"{' …' if len(changed) > 3 else ''}), which LBD showed you as they were. Ask the plugin's "
                           "author.", status=409, cause=lbd.io.A_PLUGIN)
        self._refuse_shadowed(item, list(now))
        self._check_as_found(item)

    @staticmethod
    def _check_as_found(item: Prepared) -> None:
        """The staged folder as `lbd.plugins.discovery` will find it in the plugin folder: exactly
        one plugin, the one shown (id, version, manifest), and the `.dist-info` of the plugin and of
        the packages shown, no other (a package bringing a second plugin, or another package's
        metadata, would change which plugin LBD uses)."""
        from lbd.plugins.discovery import in_plugin_folder

        found = in_plugin_folder(item.staged.parent.parent)
        plugin = found[0] if len(found) == 1 else None
        same = (plugin is not None and plugin.error is None and plugin.id == item.id
                and plugin.version == item.found.version and _manifest_of(plugin) == _manifest_of(item.found))
        wanted = {canonical(item.wheel.name)} | {p.name for p in item.packages}
        infos = sorted(p.name for p in item.staged.iterdir() if p.is_dir() and p.name.endswith(".dist-info"))
        names = [canonical(n[: -len(".dist-info")].partition("-")[0]) for n in infos]
        other = [i for i, n in zip(infos, names) if n not in wanted or names.count(n) > 1]
        if not same or other:
            seen = ", ".join(f"{f.id} {f.version} ({Path(f.where).relative_to(item.staged).as_posix()})"
                             if item.staged in Path(f.where).parents else f"{f.id} {f.version}" for f in found)
            raise _refused(f"with its packages installed, LBD would find {seen or 'no plugin'} in its folder"
                           + (f", and the package metadata {', '.join(other)}" if other else "")
                           + f", not only {item.found.name} {item.found.version} as it was shown: a package it installs "
                           "would change which plugin LBD uses. Ask the plugin's author.", status=409,
                           cause=lbd.io.A_PLUGIN)

    def dest_of(self, item: Prepared) -> Path:
        return self.folder / item.id / item.found.version

    def move_in_all(self, items: Sequence[Prepared]) -> None:
        """Each staged plugin moved into the plugin folder; when one can't be, those moved in before
        it are taken out again and the add is refused: all or none."""
        moved: List[Prepared] = []
        for item in items:
            try:
                self._move_in(item)
            except (PluginRefused, OSError) as e:
                for m in [*moved, item]:
                    with contextlib.suppress(OSError):
                        if m is not item:
                            remove_tree(self.dest_of(m), aside_folder(self.folder))
                        self.dest_of(m).parent.rmdir()  # its plugin's folder, when this left it empty
                if isinstance(e, PluginRefused):
                    raise
                raise _refused(f"Nothing was added: {item.found.name} {item.found.version} couldn't be put into "
                               f"{self.folder} ({_os_words(e)}). Make room, or close the program that holds it, and "
                               "add the file again.", status=500, cause=lbd.io.THE_COMPUTER) from None
            moved.append(item)

    def _move_in(self, item: Prepared) -> None:
        dest = self.dest_of(item)
        _inside_or_refused(dest, self.folder, item.wheel.path.name)
        if dest.exists():                               # left by an add cut short, or a leftover: never a plugin in use
            remove_tree(dest, aside_folder(self.folder))
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(item.staged, dest)
        except OSError:
            try:
                shutil.copytree(item.staged, dest)       # another disk (a moved settings folder)
            except OSError:
                with contextlib.suppress(OSError):
                    remove_tree(dest)                   # never half a plugin in the plugin folder
                raise

    def remove_versions(self, plugin_id: str, keep: Sequence[str]) -> List[str]:
        """Every version's folder of the plugin but those in `keep` removed (its log stays); the
        versions whose folder couldn't be taken out (a file of it still open): a leftover, never
        used, removed again at LBD's next start."""
        left = []
        for version in installed_versions(self.folder, plugin_id):
            if version not in keep:
                try:
                    remove_tree(self.folder / plugin_id / version, aside_folder(self.folder))
                except OSError:
                    left.append(version)
        return left


# ---- Save as file (plan 35 §19a.3): the plugin as it is installed, as a bundle to add elsewhere

# a `.dist-info`'s files that say how it was installed, not what was installed: never in a saved wheel
_INSTALL_RECORDS = {"RECORD", "RECORD.jws", "RECORD.p7s", "INSTALLER", "REQUESTED", "direct_url.json"}


def _tag_text(wheel_file: Path) -> str:
    """A wheel's tags for its file name (`py3-none-any`), from its `.dist-info/WHEEL`'s `Tag:` lines."""
    py, abi, plat = [], [], []
    try:
        lines = wheel_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        key, _, value = line.partition(":")
        if key.strip() == "Tag" and value.strip().count("-") == 2:
            for part, seen in zip(value.strip().split("-"), (py, abi, plat)):
                if part not in seen:
                    seen.append(part)
    if not py:
        return "py3-none-any"
    return "-".join(".".join(sorted(x)) for x in (py, abi, plat))


def _installed_files(folder: Path, dist_info: str) -> List[Tuple[str, Path, Optional[Tuple[str, str]]]]:
    """[(name in the wheel, file on disk, its RECORD checksum)] of one package installed in
    `folder`, read from its RECORD: what `install_wheel` (or `uv`) put there, at the name it had
    in its wheel (a `.data/purelib` or `platlib` file at the top). Files it didn't install (its
    scripts, compiled `.pyc` files the plugin's process wrote) and the install's own records are
    left out."""
    import csv
    import io

    record = folder / dist_info / "RECORD"
    try:
        text = record.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise _refused(f"{record} can't be read ({e}); the package's files can't be listed. Remove the plugin and "
                       "add it again.", status=409, cause=lbd.io.THE_COMPUTER) from None
    data = dist_info[: -len(".dist-info")] + ".data"
    out, seen = [], set()
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0]:
            continue
        parts = PurePosixPath(row[0].replace("\\", "/")).parts
        if not parts or ".." in parts or parts[0].endswith(":") or row[0].startswith("/"):
            continue                                        # outside the folder (a script): never installed here
        if parts[0] == data:
            if len(parts) < 3 or parts[1] not in ("purelib", "platlib"):
                continue
            parts = parts[2:]
        if parts[0] == dist_info and parts[-1] in _INSTALL_RECORDS:
            continue
        algo, _, digest = (row[1] if len(row) > 1 else "").partition("=")
        if not digest and parts[0] != dist_info:
            continue                                        # a compiled file listed without a checksum
        name = "/".join(parts)
        if name not in seen:
            seen.add(name)
            out.append((name, folder.joinpath(*parts), (algo, digest) if digest else None))
    return out


def _wheel_from_installed(folder: Path, dist_info: str, out: Path) -> Path:
    """A wheel of one package installed in `folder`, made from its files as they are there, in
    `out`; refused when a file is missing or differs from its checksum (changed since it was added)."""
    stem = dist_info[: -len(".dist-info")]
    path = out / f"{stem}-{_tag_text(folder / dist_info / 'WHEEL')}{WHEEL}"
    rows = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, disk, recorded in _installed_files(folder, dist_info):
            if not disk.is_file():
                raise _refused(f"{stem}'s file {name} is missing from {folder}; nothing was saved. Remove the plugin and "
                               "add it again.", status=409, cause=lbd.io.THE_COMPUTER)
            data = disk.read_bytes()
            if recorded is not None:
                algo, digest = recorded
                if algo not in RECORD_HASHES or _b64(hashlib.new(algo, data).digest()) != digest:
                    raise _refused(f"{stem}'s file {name} in {folder} isn't the file that was added (it was changed); "
                                   "nothing was saved. Add the plugin again from its original file to share it.",
                                   status=409, cause=lbd.io.THE_COMPUTER)
            zf.writestr(name, data)
            rows.append(f"{name},sha256={_b64(hashlib.sha256(data).digest())},{len(data)}")
        rows.append(f"{dist_info}/RECORD,,")
        zf.writestr(f"{dist_info}/RECORD", "\n".join(rows) + "\n")
    return path


def _is_plugin_package(dist_info: Path) -> bool:
    """A `.dist-info` with an `lbd.plugins` entry point (a plugin's package, not one it needs)."""
    try:
        text = (dist_info / "entry_points.txt").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return any(p.group == GROUP for p in _WheelDistribution({"entry_points.txt": text}).entry_points)


def write_bundle(folder: Path, target: Path) -> List[str]:
    """Save the plugin installed in `folder` (`<plugins>/<id>/<version>/`) as a bundle at `target`
    (`.lbdplugin`): its wheel and a wheel of each package installed with it, each made from the
    installed files (checked against its RECORD), so Add a plugin… elsewhere adds exactly this
    (offline, as any bundle). Written beside `target` first and put in its place whole. The names
    of the wheels, the plugin's first."""
    import tempfile

    infos = [p for p in folder.iterdir() if p.is_dir() and p.name.endswith(".dist-info")]
    infos.sort(key=lambda p: (not _is_plugin_package(p), p.name.lower()))
    if not infos or not _is_plugin_package(infos[0]):
        raise _refused(f"{folder} holds no plugin package; nothing was saved. Remove the plugin and add it again.",
                       status=409, cause=lbd.io.THE_COMPUTER)
    temp = target.with_name(f"{target.name}.lbd-saving-{secrets.token_hex(4)}")
    with tempfile.TemporaryDirectory(prefix="lbd-saving-") as scratch:
        try:
            wheels = [_wheel_from_installed(folder, info.name, Path(scratch)) for info in infos]
            with zipfile.ZipFile(temp, "w", zipfile.ZIP_STORED) as zf:   # wheels are compressed already
                for w in wheels:
                    zf.write(w, w.name)
            os.replace(temp, target)
        finally:
            with contextlib.suppress(OSError):
                temp.unlink(missing_ok=True)
    return [w.name for w in wheels]
