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
   packages installed there by `uv pip install --target … --no-deps` (hash-pinned to the list that
   was shown), then the folder is moved to `<id>/<version>/` in one step.

What is added is what was shown: preview and add each read a copy of the file made once
(`snapshot`), and add is refused when that copy's checksum isn't the one the page was shown. A
plugin's id and version must be plain (they name its folder); a package may not write over a file
of the plugin or of another package, nor bring a module LBD holds itself (LBD's would be used).

A wheel is unpacked by LBD itself (that is what `pip install --target --no-deps` does with a
wheel): it works offline and in the installed app, which has no Python program `uv` could use.
Every entry of a zip is checked first: a name that would land outside the target (`..`, an absolute
path, a drive), two names that are one on a disk ignoring case, too many files or bytes, refuse
the whole file; each file must match its checksum (sha256 or stronger) in the wheel's `RECORD`,
which finds a damaged file, not a changed wheel. A wheel made for another Python or system is
refused with the reason.

**A bundle** (`.lbdplugin`) is a zip of wheels, side by side at its top: one or more plugins (a
wheel with an `lbd.plugins` entry point; several make a **pack**, each added on its own and each
turned on on its own) and the wheels of the packages they need (used offline). A folder with such
wheels in it (and no `pyproject.toml`: that is a plugin's project, added for development) is read
as an unpacked bundle; its wheels are copied, the folder stays as it is.

**`uv`**: in the installed app it is bundled (`<app>/_internal/uv/`); otherwise the `uv` package
LBD Viewer depends on, or `uv` on the PATH. With a Python program (`pip install lbd-viewer`) it uses
LBD's own Python; the installed app has none, so `uv` uses a Python of the app's version it keeps in
`<local data>/plugin-tools/python` (downloaded once, the first time a plugin needs a package that
isn't in its file); what `uv` downloads is kept in `<local data>/plugin-tools/uv-cache`. `uv`'s
own settings in the environment (`UV_INDEX_URL`, `UV_OFFLINE`, `UV_FIND_LINKS`, …) apply; its
settings files don't (`--no-config`).
"""

from __future__ import annotations

import base64
import configparser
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
import zipfile
from dataclasses import dataclass, field
from email.parser import BytesHeaderParser
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Tuple

import lbd.io

from .plugin_state import PluginRefused

WHEEL = ".whl"
BUNDLE = ".lbdplugin"
GROUP = "lbd.plugins"
PINS_FILE = "_pins.txt"            # the installed app's packages and versions (written by lbd-view.spec)
MODULES_FILE = "_modules.txt"      # the installed app's top-level modules (written by lbd-view.spec)
EXTRAS_FILE = "_extras.json"       # the installed app's packages' extras (written by lbd-view.spec)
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


def _refused(text: str, status: int = 400, cause: Optional[str] = None) -> PluginRefused:
    return PluginRefused(text, status=status, cause=cause)


def canonical(name: str) -> str:
    from packaging.utils import canonicalize_name

    return str(canonicalize_name(name))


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
    in a dot or a space: Windows drops them, so two names become one), or None."""
    for part in PurePosixPath(name).parts:
        if part.rstrip(". ") != part:
            return f"{name} (a name ending in a dot or a space)"
        if part.split(".")[0].casefold() in _WINDOWS_DEVICES:
            return f"{name} ({part.split('.')[0]} is a device name on Windows)"
    return None


_WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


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
        key = info.filename.rstrip("/").casefold()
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


def _copy_entry(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path, algo: str = "sha256") -> bytes:
    """Write the entry to `dest` piece by piece (never whole in memory) and return its digest."""
    h = hashlib.new(algo)
    with zf.open(info) as src, open(dest, "wb") as out:
        while True:
            chunk = src.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
            out.write(chunk)
    return h.digest()


def _read_small(zf: zipfile.ZipFile, name: str, what: str, limit: int) -> bytes:
    """An entry LBD reads (METADATA, entry_points.txt, RECORD), refused when it is larger than `limit`."""
    size = zf.getinfo(name).file_size
    if size > limit:
        raise _refused(f"{what} wasn't used: its {name} is {size_words(size)}, more than the {size_words(limit)} LBD "
                       "reads. Nothing was added; ask the plugin's author.", cause=lbd.io.A_PLUGIN)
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


def read_wheel(path: Path) -> Wheel:
    """A wheel's name, version, tags, requirements and plugin entry points, read without
    unpacking it. Refused with the reason when it isn't a wheel."""
    from packaging.utils import InvalidWheelFilename, parse_wheel_filename

    try:
        name, version, _build, tags = parse_wheel_filename(path.name)
    except InvalidWheelFilename as e:
        raise _refused(f"{path.name} isn't a wheel's name ({e}); a wheel is named like "
                       "lbd_hello-0.1.0-py3-none-any.whl", cause=lbd.io.YOUR_FILE) from None
    with _open_zip(path, "a wheel") as zf:
        _check_members(zf, path.name)
        names = zf.namelist()
        info = [n for n in names if n.count("/") == 1 and n.split("/")[0].endswith(".dist-info")
                and n.endswith("/METADATA")]
        if len(info) != 1:
            raise _refused(f"{path.name} isn't a wheel LBD can read: it should hold one .dist-info/METADATA",
                           cause=lbd.io.YOUR_FILE)
        dist_info = info[0].split("/")[0]
        meta = BytesHeaderParser().parsebytes(_read_small(zf, info[0], path.name, MAX_META))
        wheel = Wheel(path=path, name=str(name), version=str(version), tags=frozenset(tags),
                      requires=list(meta.get_all("Requires-Dist") or []),
                      metadata_version=str(meta.get("Version") or version))
        ep = f"{dist_info}/entry_points.txt"
        if ep in names:
            parser = configparser.ConfigParser(delimiters=("=",), interpolation=None)
            parser.optionxform = str
            try:
                parser.read_string(_read_small(zf, ep, path.name, MAX_ENTRY_POINTS).decode("utf-8"))
            except (configparser.Error, UnicodeDecodeError):
                raise _refused(f"{path.name}: its entry_points.txt can't be read", cause=lbd.io.YOUR_FILE) from None
            if parser.has_section(GROUP):
                wheel.plugin_ids = list(parser[GROUP])
    if wheel.plugin_ids:
        _check_plugin_names(wheel)
    return wheel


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


def install_wheel(path: Path, target: Path) -> None:
    """Unpack the wheel into `target`, as `pip install --target <target> --no-deps` does: its
    packages and `.dist-info` at the top, the `.data/purelib` and `.data/platlib` parts too (its
    scripts, headers and data files are left out: a plugin's process never runs them). Every file
    is checked against the wheel's RECORD (sha256 or stronger); nothing outside `target` is ever
    written, and nothing already there is written over: a file another package (or the plugin)
    put there is refused, unless it is the same file byte for byte. RECORD finds a damaged file,
    not a changed wheel (whoever changes a wheel can write its RECORD too)."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with _open_zip(path, "a wheel") as zf:
        _check_members(zf, path.name)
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
            dest.parent.mkdir(parents=True, exist_ok=True)
            new = dest.with_name(dest.name + ".lbd-unpacking")
            try:
                h = _copy_entry(zf, info, new, algo)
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
    return path.is_dir() and not (path / "pyproject.toml").exists() and any(path.glob("*" + WHEEL))


def _copy_file(src: Path, dest: Path) -> str:
    """Copy `src` to `dest` piece by piece; the sha256 of what was copied."""
    h = hashlib.sha256()
    with open(src, "rb") as f, open(dest, "xb") as out:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
            out.write(chunk)
    return h.hexdigest()


def snapshot(path: Path, scratch: Path) -> Tuple[Path, str]:
    """A copy of what the user gave (a file, or a folder's wheels) in `scratch`, and its checksum
    (a folder's: of each wheel's name and checksum). Looking at it and adding it read only this
    copy, never the user's file again, so what is added is what was shown: Add is refused when the
    checksum differs from the one the page was shown. The copy's folder holds nothing else, so
    `uv` never takes a package from beside the user's file (their Downloads, say)."""
    given = scratch / "given"
    given.mkdir(parents=True)
    try:
        if path.is_file():
            dest = given / path.name
            return dest, _copy_file(path, dest)
        folder = given / (path.name or "folder")
        folder.mkdir()
        lines, seen = [], set()
        for wheel in sorted(path.glob("*" + WHEEL), key=lambda p: p.name):
            dest = folder / wheel.name
            if wheel.name.casefold() in seen:
                raise _refused(f"{path} wasn't used: it holds {wheel.name} twice (names that differ only in capitals); "
                               "a bundle holds each wheel once", cause=lbd.io.YOUR_FILE)
            seen.add(wheel.name.casefold())
            lines.append(f"{wheel.name}\0{_copy_file(wheel, dest)}\n")
        return folder, hashlib.sha256("".join(lines).encode()).hexdigest()
    except OSError as e:
        raise _refused(f"{path} couldn't be read ({e.strerror or e}); nothing was added. Check that it isn't open in "
                       "another program and try again.", status=500, cause=lbd.io.THE_COMPUTER) from None


def open_source(path: Path, scratch: Path) -> Source:
    """Read what `path` holds. A bundle is unpacked into a new folder in `scratch` (its entries
    checked first: only wheels, side by side, nothing outside)."""
    if path.is_file() and path.suffix.lower() == WHEEL:
        wheels, kind, tmp = [read_wheel(path)], "wheel", None
    elif path.is_file() and path.suffix.lower() == BUNDLE:
        tmp = scratch / f"bundle-{secrets.token_hex(6)}"
        with _open_zip(path, "a plugin bundle (.lbdplugin)") as zf:
            _check_members(zf, path.name)
            files = [i for i in zf.infolist() if not i.is_dir()]
            other = [i.filename for i in files if "/" in i.filename or not i.filename.lower().endswith(WHEEL)]
            if other:
                raise _refused(f"{path.name} isn't a plugin bundle LBD can read: a bundle holds only wheels (.whl), "
                               f"side by side, and it holds {', '.join(other[:3])}. Nothing was added.",
                               cause=lbd.io.YOUR_FILE)
            _room_for(zf, scratch, path.name)
            tmp.mkdir(parents=True)
            for info in files:
                _copy_entry(zf, info, tmp / info.filename)
        try:
            wheels = [read_wheel(p) for p in sorted(tmp.glob("*" + WHEEL))]
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        kind = "bundle"
    elif path.is_dir():
        wheels, kind, tmp = [read_wheel(p) for p in sorted(path.glob("*" + WHEEL))], "unpacked bundle", None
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
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            raise _refused(f"this LBD can't add a plugin that lists packages: the list of its own packages ({path}) "
                           "is missing. Install LBD again.", status=500, cause=lbd.io.THE_COMPUTER) from None
        out = {}
        for line in lines:
            name, sep, version = line.strip().partition("==")
            if sep:
                out[canonical(name)] = version.strip()
        return out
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
        names |= set(md.packages_distributions()) | {"lbd", "lbd_viewer"}     # LBD itself (perhaps an editable install)
    return frozenset(n for n in names if not n.startswith("__"))


def top_level_names(files: Sequence[str]) -> List[str]:
    """The top-level modules of an installed package's files (as its RECORD or a folder lists them):
    `pkg/...` gives `pkg`, `mod.py` / `mod.cp312-win_amd64.pyd` give `mod`; its `.dist-info`, `.data`
    and `__pycache__` aren't modules."""
    out = set()
    for f in files:
        first = f.replace("\\", "/").split("/")[0]
        if not first or first.endswith((".dist-info", ".data")) or first in ("__pycache__", "..", "."):
            continue
        if "/" in f.replace("\\", "/"):
            out.add(first)
        elif first.endswith((".py", ".pyd", ".so", ".pyc")):
            out.add(first.split(".")[0])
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
            return ["--python", f"{sys.version_info.major}.{sys.version_info.minor}", "--managed-python"]
        return ["--python", sys.executable]

    running: Dict[Any, str] = field(default_factory=dict)      # {process: "preview" or "add"}
    stopped: set = field(default_factory=set)                   # processes ended by `stop`
    lock: Any = field(default_factory=threading.Lock)

    def env(self) -> Dict[str, str]:
        env = dict(os.environ)
        env.setdefault("UV_CACHE_DIR", str(self.tools / "uv-cache"))     # LBD's own, beside its plugins
        if getattr(sys, "frozen", False):
            env.setdefault("UV_PYTHON_INSTALL_DIR", str(self.tools / "python"))
        env.pop("VIRTUAL_ENV", None)                  # never the environment a terminal had active
        env.pop("UV_NO_VERIFY_HASHES", None)          # LBD installs only packages checked against the list shown
        env.setdefault("UV_NO_PROGRESS", "1")
        return env

    def run(self, args: Sequence[str], why: str, purpose: str = "add") -> str:
        """Run `uv <args>`; its output, or refused with what `uv` said. `purpose` ("preview",
        "add"): what `stop` ends."""
        if self.program is None:
            raise _refused(f"LBD can't {why}: its tool for packages (uv) wasn't found. Install LBD again (or "
                           "`pip install uv` beside LBD).", status=500, cause=lbd.io.THE_COMPUTER)
        cmd = [self.program, *args, "--no-config", *self.python_args()]
        kw: Dict[str, Any] = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                       errors="replace", env=self.env(), stdin=subprocess.DEVNULL, **kw)
        except OSError as e:
            raise _refused(f"LBD couldn't {why}: its tool for packages (uv) didn't start ({e}).", status=500,
                           cause=lbd.io.THE_COMPUTER) from None
        with self.lock:
            self.running[process] = purpose
        try:
            out, err = process.communicate(timeout=UV_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise _refused(f"LBD couldn't {why}: it took longer than {UV_TIMEOUT // 60} minutes. Nothing was added; "
                           "try again with a faster connection.", status=500, cause=lbd.io.THE_COMPUTER) from None
        finally:
            with self.lock:
                self.running.pop(process, None)
                was_stopped = process in self.stopped
                self.stopped.discard(process)
        if was_stopped:
            raise _refused(f"LBD stopped to {why}, as asked; nothing was added.", status=409, cause=lbd.io.YOUR_ACTION)
        if process.returncode != 0:
            said = "\n".join(line for line in (err or "").strip().splitlines() if line.strip())[-2000:]
            raise UvFailed(said or f"uv ended with code {process.returncode}")
        return out

    def stop(self, purpose: str) -> int:
        """End every `uv` running for `purpose` (the dialog's Stop while a file is read); how many."""
        with self.lock:
            processes = [p for p, why in self.running.items() if why == purpose]
            self.stopped.update(processes)
        for p in processes:
            with contextlib.suppress(OSError):
                p.kill()
        return len(processes)


def _find_links(folders: Sequence[Path]) -> List[str]:
    """`--find-links` for each folder, and for those of `UV_FIND_LINKS` (given on the command
    line, uv would use only these)."""
    out = []
    for f in [str(f) for f in folders] + [f for f in os.environ.get("UV_FIND_LINKS", "").split(",") if f.strip()]:
        out += ["--find-links", f.strip()]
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
        return {"name": self.name, "version": self.version, "source": self.source, "size": self.size}


def _requirements(texts: Sequence[str], extras: Sequence[str] = ()):
    """The requirements of `texts` that apply here (their markers, with each of `extras`)."""
    from packaging.requirements import InvalidRequirement, Requirement

    out = []
    for text in texts:
        try:
            req = Requirement(text)
        except InvalidRequirement as e:
            raise _refused(f"a listed package {text!r} can't be read ({e})", cause=lbd.io.A_PLUGIN) from None
        if req.url:
            raise _refused(f"it lists {text!r}, a package by its address; LBD installs packages by name and version "
                           "only (from an index, or included in the plugin's file). Ask the plugin's author.",
                           status=409, cause=lbd.io.A_PLUGIN)
        if req.marker is None or any(req.marker.evaluate({"extra": x}) for x in (list(extras) or [""])):
            out.append(req)
    return out


def _fits(req, version: str) -> bool:
    return req.specifier.contains(version, prereleases=True)


def resolve(plugin: Wheel, included: Sequence[Wheel], pins: Dict[str, str], uv: Uv,
            find_links: Sequence[Path], purpose: str = "add",
            extras: Optional[Dict[str, List[str]]] = None) -> List[Package]:
    """The packages to install into the plugin's folder, in name order. Refused with the reason
    for a clash with LBD's own packages, a package that can't be found, or one that only exists
    for another Python or system."""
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
            if not _fits(req, pins[name]):
                clashes.append(f"{who} needs {req.name}{req.specifier}, and LBD has {req.name} {pins[name]}")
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
        packages.update(_resolve_with_uv(plugin, chosen, pins, uv, find_links, purpose, extras or {}))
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
                     find_links: Sequence[Path], purpose: str = "add",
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
            text = uv.run(args, f"work out the packages {plugin.name} needs", purpose)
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
                     plugin: str) -> None:
    """Install the packages into `target`: the included wheels unpacked, the others by `uv`
    (`--target`, `--no-deps`, each at the version and checksum shown)."""
    for p in packages:
        if p.source == "included":
            install_wheel(p.wheel.path, target)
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
            uv.run(args, f"install the packages {plugin} needs")
        except UvFailed as e:
            raise _refused(f"the packages {plugin} needs couldn't be installed; nothing was added. uv said: {e}",
                           status=500, cause=lbd.io.THE_COMPUTER) from None


# ---- the plugin folder


def staging_folder(plugin_folder: Path) -> Path:
    """Where a plugin is put together before it is moved into the plugin folder: beside it (the
    same disk, so the move is one step), never inside it (LBD would find a half-added plugin)."""
    return plugin_folder.parent / "plugin-staging"


def new_scratch(plugin_folder: Path) -> Path:
    path = staging_folder(plugin_folder) / secrets.token_hex(8)
    path.mkdir(parents=True)
    return path


def clear_staging(plugin_folder: Path) -> None:
    """What an add that was cut short (the viewer stopped) left behind."""
    shutil.rmtree(staging_folder(plugin_folder), ignore_errors=True)


def installed_versions(plugin_folder: Path, plugin_id: str) -> List[str]:
    folder = plugin_folder / plugin_id
    if not folder.is_dir():
        return []
    return sorted((p.name for p in folder.iterdir() if p.is_dir()), key=_version)


def newer(a: str, b: str) -> bool:
    """`a` is a newer version than `b` (Python's version rules)."""
    return _version(a) > _version(b)


REMOVE_WAIT = 10.0      # seconds a plugin's folder still in use is waited for (its processes ending)


def remove_tree(path: Path, aside: Optional[Path] = None) -> None:
    """Delete a folder; on Windows a file open elsewhere for a moment (an antivirus scan, the
    plugin's process ending) is waited for, as files.py does.

    With `aside` (a folder on the same disk, outside LBD's plugin folder: the staging folder),
    the folder is first moved there in one step, waited for up to `REMOVE_WAIT` s while a file
    of it is still open (Windows refuses to move a folder whose file a process holds, e.g. a
    plugin's compiled module), and only then deleted: a plugin is removed whole or left whole,
    never half. What can't be deleted there is said in LBD's log and cleared at LBD's next start
    (`clear_staging`)."""
    from .files import _while_in_use

    if aside is None:
        _while_in_use(lambda: shutil.rmtree(path) if path.exists() else None)
        return
    if not path.exists():
        return
    aside.mkdir(parents=True, exist_ok=True)
    gone = aside / f"removed-{secrets.token_hex(6)}"
    _while_in_use(lambda: os.replace(path, gone), wait=REMOVE_WAIT)
    try:
        _while_in_use(lambda: shutil.rmtree(gone) if gone.exists() else None)
    except OSError as e:
        from . import log

        log.write("Warning", f"{path} was taken out of LBD's plugin folder, but deleting it from {gone} failed "
                  f"({e.strerror or e}); LBD deletes it at its next start.", cause=lbd.io.THE_COMPUTER)


def _inside_or_refused(path: Path, folder: Path, what: str) -> None:
    """`path` lies inside `folder` (resolved: no `..`, link or drive leads elsewhere), else refused."""
    root = folder.resolve()
    if root not in path.resolve().parents:
        raise _refused(f"{what} wasn't used: it would be put at {path}, outside {folder}. Nothing was added; ask the "
                       "plugin's author for a proper file.", cause=lbd.io.A_PLUGIN)


# ---- adding: what the dialog shows first, then the plugins added


@dataclass
class Prepared:
    """One plugin of the file, unpacked in the staging folder and read: `found` as LBD will see it
    (`lbd.plugins.Found`), the packages to install, the version it replaces (an update), or why
    it can't be added (`error`)."""
    wheel: Wheel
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
                "manifest": f.manifest.model_dump(mode="json") if f is not None and f.manifest is not None else None,
                "packages": [p.page() for p in self.packages],
                "download": sum(p.size or 0 for p in self.packages if p.source == "download"),
                "update_from": self.update_from}

    def expected(self) -> List[str]:
        """The packages as the page was shown them: `name==version`."""
        return [f"{p.name}=={p.version}" for p in self.packages]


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
    def modules(self) -> frozenset:
        if self._modules is None:
            self._modules = lbd_modules()
        return self._modules

    def _prepare(self, source: Source, scratch: Path, purpose: str) -> List[Prepared]:
        from lbd.plugins.discovery import in_plugin_folder

        out = []
        for n, wheel in enumerate(source.plugins):
            pid = wheel.plugin_ids[0]
            staged = scratch / f"p{n}" / pid / wheel.metadata_version
            _inside_or_refused(staged, scratch, wheel.path.name)      # read_wheel checked the names: a last guard
            item = Prepared(wheel=wheel, staged=staged)
            out.append(item)
            if len(wheel.plugin_ids) != 1:
                item.error = (f"{wheel.path.name} names {len(wheel.plugin_ids)} plugins ({', '.join(wheel.plugin_ids)}); "
                              "a plugin's package names one, its own id")
                continue
            if not wheel.fits():
                item.error = wheel.why_not_fit()
                continue
            install_wheel(wheel.path, staged)
            found = [f for f in in_plugin_folder(scratch / f"p{n}") if f.id == pid]
            item.found = found[0] if found else None
            if item.found is None:
                item.error = f"{wheel.path.name}: its plugin {pid} can't be read"
                continue
            if item.found.error:
                item.error = item.found.error
                continue
            have = installed_versions(self.folder, item.id)
            if have:
                newest = max(have, key=_version)
                if not newer(item.found.version, newest):
                    same = "the same version" if _version(item.found.version) == _version(newest) else "an older version"
                    item.error = (f"{item.found.name} {newest} is added already; {item.found.version} is {same}, so it "
                                  f"isn't added (plugins update only to a newer version). To go back to "
                                  f"{item.found.version}, remove {item.found.name} first.")
                    continue
                item.update_from = newest
            try:
                item.packages = resolve(wheel, source.included, self.pins, self.uv, source.wheel_folders, purpose,
                                        self.extras)
                names = [p.name + ("/" if p.is_dir() else "") for p in staged.iterdir()]
                for package in item.packages:
                    if package.wheel is not None:
                        with _open_zip(package.wheel.path, "a wheel") as zf:
                            names += zf.namelist()
                self._refuse_shadowed(item, names)
            except PluginRefused as e:
                item.error = str(e)
        ids = [p.id for p in out]
        for p in out:
            if ids.count(p.id) > 1 and p.error is None:
                p.error = f"{p.id} is in {source.path.name} more than once; a bundle holds each plugin once"
        return out

    def _refuse_shadowed(self, item: Prepared, files: Sequence[str]) -> None:
        """Refused when the plugin or a package it installs brings a top-level module LBD holds
        too: LBD's own comes first on the plugin's import path, so the plugin would run against a
        copy it wasn't made for (or not find a part LBD left out), without a word."""
        held = sorted(set(top_level_names(files)) & self.modules)
        if held:
            raise _refused(f"{item.found.name} {item.found.version} can't be added: it would install "
                           f"{', '.join(held)}, which LBD holds itself, so LBD's own copy would be used instead of the "
                           "one the plugin was made for. LBD's own packages are never replaced; ask the plugin's "
                           "author for a version that works with LBD's.", status=409, cause=lbd.io.A_PLUGIN)

    @staticmethod
    def _files_of(folder: Path) -> Dict[str, str]:
        return {p.relative_to(folder).as_posix(): _file_digest(p) for p in folder.rglob("*") if p.is_file()}

    def preview(self, path: Path) -> Dict[str, Any]:
        """What adding `path` would add: each plugin with its manifest, the packages it needs (with
        sizes; "download" ones are fetched when it is added), the version it updates, or why it
        can't be added; `sha256`, the checksum of what was read (Add is given it back). Nothing is
        added, nothing of the plugins runs."""
        scratch = new_scratch(self.folder)
        try:
            copy, digest = snapshot(path, scratch)
            source = open_source(copy, scratch)
            try:
                items = self._prepare(source, scratch, "preview")
            finally:
                source.close()
            return {"kind": source.kind, "sha256": digest, "plugins": [p.page() for p in items]}
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def stop_preview(self) -> int:
        """Stop the `uv` runs of a preview (the dialog's Stop); how many were running."""
        return self.uv.stop("preview")

    def add(self, path: Path, expected: Dict[str, List[str]], sha256: str) -> Tuple[List[Prepared], List[Prepared]]:
        """Add the plugins of `path` that can be added: (added, refused). `sha256`: the checksum
        the page was shown (`preview`); a file that changed since is refused whole. `expected`:
        per plugin id the packages the page showed (`name==version`); a plugin whose packages
        differ now, or that wasn't shown, isn't added (refused with the reason). A plugin that
        fails while it is added is refused with the reason; the others are added all the same."""
        scratch = new_scratch(self.folder)
        try:
            copy, digest = snapshot(path, scratch)
            if digest != sha256:
                raise _refused(f"{path.name} changed since it was shown; nothing was added. Read it again before adding "
                               "it.", status=409, cause=lbd.io.YOUR_ACTION)
            source = open_source(copy, scratch)
            try:
                items = self._prepare(source, scratch, "add")
                added, refused = [], []
                for item in items:
                    if item.error is None and item.id not in expected:
                        item.error = (f"{item.found.name} {item.found.version} wasn't shown before Add; nothing of it "
                                      "was added. Read the file again before adding it.")
                    elif item.error is None and sorted(expected[item.id]) != sorted(item.expected()):
                        item.error = (f"the packages {item.found.name} needs changed since they were shown "
                                      f"(now: {', '.join(item.expected()) or 'none'}); look at the file again before "
                                      "adding it")
                    if item.error is not None:
                        refused.append(item)
                        continue
                    try:
                        self._install(item, source)
                    except (PluginRefused, OSError) as e:
                        why = str(e) if isinstance(e, PluginRefused) else f"{e.strerror or e} ({getattr(e, 'filename', '')})"
                        item.error = f"{item.found.name} {item.found.version} wasn't added: {why}"
                        refused.append(item)
                        continue
                    added.append(item)
            finally:
                source.close()
            return added, refused
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def _install(self, item: Prepared, source: Source) -> None:
        """The plugin's packages installed beside it in the staging folder, checked (no file of the
        plugin changed by a package, no module LBD holds), then moved into the plugin folder."""
        own = self._files_of(item.staged)
        install_packages(item.packages, item.staged, self.uv, source.wheel_folders, item.found.name)
        now = self._files_of(item.staged)
        changed = sorted(f for f, d in own.items() if now.get(f) != d)
        if changed:
            raise _refused(f"a package it installs would change its own files ({', '.join(changed[:3])}"
                           f"{' …' if len(changed) > 3 else ''}), which LBD showed you as they were. Ask the plugin's "
                           "author.", status=409, cause=lbd.io.A_PLUGIN)
        self._refuse_shadowed(item, [p.name + ("/" if p.is_dir() else "") for p in item.staged.iterdir()])
        self._move_in(item)

    def _move_in(self, item: Prepared) -> None:
        dest = self.folder / item.id / item.found.version
        _inside_or_refused(dest, self.folder, item.wheel.path.name)
        if dest.exists():                               # left by an add cut short: never a plugin in use
            remove_tree(dest, staging_folder(self.folder))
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

    def remove_other_versions(self, plugin_id: str, keep: str) -> List[str]:
        """After an update: the older versions' folders removed (the plugin's log stays)."""
        gone = []
        for version in installed_versions(self.folder, plugin_id):
            if version != keep:
                remove_tree(self.folder / plugin_id / version, staging_folder(self.folder))
                gone.append(version)
        return gone
