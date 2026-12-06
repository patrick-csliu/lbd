"""`lbd plugin bundle`: a plugin as one `.lbdplugin` file, to pass around.

    lbd plugin bundle FOLDER [--out FILE] [--include-deps [--platform TAG]...]

A bundle is the file LBD Viewer adds (Settings → Plugins → Add a plugin…): a zip of wheels side by
side, the plugin's own wheel and, with `--include-deps`, the wheels of the packages it lists that
LBD doesn't have, so it adds without the internet. Nothing is published anywhere: the file is
yours to pass on.

1. The plugin's project is read as LBD reads it (`lbd plugin check` says more about a problem).
2. **Its wheel is built** with `uv build --wheel` (or `python -m build --wheel` without uv), in a
   build environment of its own, and checked: it must hold the manifest its entry point names, with
   the project's id and version.
3. With `--include-deps`, **the packages it lists are downloaded** as wheels for the Python LBD
   Viewer's app runs (`APP_PYTHON`, 3.12) on this computer's system, and on each system given with
   `--platform` (a wheel platform tag, e.g. `macosx_11_0_arm64`, `manylinux2014_x86_64`). LBD's own
   packages are never fetched: `lbd`, `lbd-viewer` and every package LBD has are taken out of the
   list first (after checking that the plugin accepts LBD's versions, as LBD Viewer's Add does,
   `lbd.plugins.packages`), and the rest is resolved against LBD's versions (as pip constraints).
   What LBD has is read from the installed app's list (its `_pins.txt`), never from this Python
   (a developer's Python holds more than the app): without an installed app every listed package
   but `lbd` is bundled, resolved against this Python's versions, and the report says so. `pip install --dry-run
   --report` chooses the versions, then only the packages LBD doesn't have are downloaded, one by
   one (`pip download --no-deps --only-binary=:all:`, run by this Python's pip or by `uv tool
   run`). Downloading needs the internet (pip's settings in the environment apply:
   `PIP_INDEX_URL`, `PIP_FIND_LINKS`, …).
4. The wheels are written into `dist/<id>-<version>.lbdplugin` in the project (or `--out`),
   replacing an older bundle of that name.

`lbd` never imports LBD Viewer: the format is the one `lbd_viewer.plugin_install` reads, and its
tests add a bundle made here.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from lbd.io import A_PLUGIN

BUNDLE = ".lbdplugin"
GROUP = "lbd.plugins"
LBD_ITSELF = ("lbd", "lbd-viewer")       # LBD's own packages: what they need is never bundled
APP_PYTHON = "3.12"                      # the Python LBD Viewer's app runs (.python-version; release.yml)
RUN_LIMIT = 30 * 60                      # seconds a build or a download may take (a large package, a slow connection)


class BundleFailed(Exception):
    """A bundle that couldn't be made: the message says why and what to do."""
    cause = A_PLUGIN


def canonical(name: str) -> str:
    """A package name as Python compares them: lowercase, runs of -_. as one '-'."""
    from .packages import canonical as canonical_name

    return canonical_name(name)


UNKNOWN_HOLDS = ("Which packages LBD Viewer's app holds isn't known here: the app isn't installed on this computer "
                 "(or is older than 3.2, without a list of its packages), and this Python's packages aren't the "
                 "app's. So every package it lists, and what those need, goes in the bundle (but lbd itself); LBD "
                 "Viewer leaves out those it holds when the plugin is added. With LBD Viewer installed here, the "
                 "bundle leaves them out and is smaller.")


def itself() -> Set[str]:
    """`lbd` and `lbd-viewer`, by canonical name: LBD Viewer's app always holds them."""
    return {canonical(n) for n in LBD_ITSELF}


def find_uv() -> Optional[str]:
    """The `uv` program: on the PATH, or the one the `uv` package of this Python holds."""
    exe = shutil.which("uv")
    if exe:
        return exe
    if importlib.util.find_spec("uv") is not None:
        try:
            import uv  # type: ignore[import-not-found]

            return uv.find_uv_bin()
        except Exception:                                # noqa: BLE001 - no usable uv in it
            return None
    return None


def _run(command: List[str], what: str) -> None:
    try:
        r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=RUN_LIMIT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise BundleFailed(f"{what} took longer than {RUN_LIMIT // 60} minutes and was stopped; check the "
                           f"connection (or pip's settings), then bundle again") from None
    if r.returncode != 0:
        said = (r.stderr.strip() or r.stdout.strip())[-2000:]
        raise BundleFailed(f"{what} failed ({' '.join(command[:3])} …, exit code {r.returncode}):\n{said}")


def build_wheel(project: Path, out: Path) -> Path:
    """The plugin's wheel, built from `project` into `out`."""
    uv = find_uv()
    if uv is not None:
        command = [uv, "build", "--wheel", "--out-dir", str(out), str(project)]
    elif importlib.util.find_spec("build") is not None:
        command = [sys.executable, "-m", "build", "--wheel", "--outdir", str(out), str(project)]
    else:
        raise BundleFailed("building the plugin's wheel needs uv (https://docs.astral.sh/uv/) or Python's build "
                           "package (pip install build); neither is here. Install one, then bundle again.")
    _run(command, "building the plugin's wheel")
    wheels = sorted(out.glob("*.whl"))
    if len(wheels) != 1:
        raise BundleFailed(f"building the plugin's wheel left {len(wheels)} wheels in {out}, not one")
    return wheels[0]


def check_wheel(wheel: Path, found) -> List[str]:
    """The wheel holds the plugin as LBD will read it: its entry point and the manifest it names;
    returns its listed packages (`Requires-Dist`)."""
    with zipfile.ZipFile(wheel) as zf:
        names = set(zf.namelist())
        info = next((n.split("/")[0] for n in names if n.split("/")[0].endswith(".dist-info")), None)
        if info is None:
            raise BundleFailed(f"{wheel.name} has no .dist-info: it isn't a wheel LBD can add")
        entry_points = zf.read(f"{info}/entry_points.txt").decode("utf-8") if f"{info}/entry_points.txt" in names else ""
        meta = zf.read(f"{info}/METADATA").decode("utf-8")
    if found.id not in _entry_point_names(entry_points):
        raise BundleFailed(f"{wheel.name} has no '{GROUP}' entry point named {found.id}: check "
                           f"[project.entry-points.\"{GROUP}\"] in pyproject.toml")
    manifest = found.where.relative_to(found.path_entry).as_posix()
    if manifest not in names:
        raise BundleFailed(f"{wheel.name} doesn't hold its manifest {manifest}: the build left it out. Make the "
                           f"build include the package's folder (with hatchling: [tool.hatch.build.targets.wheel] "
                           f"packages = [\"src/{manifest.split('/')[0]}\"])")
    version = re.search(r"^Version:\s*(\S+)", meta, re.MULTILINE)
    if version is None or not _same_version(version.group(1), found.version):
        raise BundleFailed(f"{wheel.name}'s version ({version.group(1) if version else 'none'}) isn't the project's "
                           f"({found.version})")
    return [line.split(":", 1)[1].strip() for line in meta.splitlines() if line.startswith("Requires-Dist:")]


def _entry_point_names(text: str) -> List[str]:
    """The names of the `lbd.plugins` entry points of an entry_points.txt: its `[lbd.plugins]`
    section's keys, read as an INI file (as importlib.metadata reads it), never a part of a name."""
    return [name.strip() for name, _ in _section_items(text, GROUP)]


def _section_items(text: str, section: str) -> List[Tuple[str, str]]:
    import configparser

    parser = configparser.ConfigParser(delimiters=("=",), interpolation=None, strict=False)
    parser.optionxform = str                             # names as written
    try:
        parser.read_string(text)
    except configparser.Error:
        return []
    return list(parser.items(section)) if parser.has_section(section) else []


def _same_version(a: str, b: str) -> bool:
    """The same version, as Python compares them ("1.0-beta" and "1.0b0")."""
    from packaging.version import InvalidVersion, Version

    try:
        return Version(a) == Version(b)
    except InvalidVersion:
        return a == b


def pip_command() -> List[str]:
    """pip: this Python's, else run by uv (`uv tool run --from pip pip`)."""
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip"]
    uv = find_uv()
    if uv is not None:
        return [uv, "tool", "run", "--from", "pip", "pip"]
    raise BundleFailed("--include-deps downloads the packages with pip, and neither pip nor uv is here. Install one "
                       "(python -m ensurepip, or uv), then bundle again.")


def lbds_versions() -> Tuple[Optional[Dict[str, str]], str]:
    """({package: version} LBD Viewer's app holds, whose): the installed app's (its pins file), or
    (None, …) when no app with a pins file is installed here. Never this Python's packages: the
    Python running the command (a developer's, with more packages) isn't the app (review p35-install #2)."""
    from .packages import app_pins

    pins, where = app_pins()
    if pins is not None:
        return pins, f"the installed LBD Viewer's ({where})"
    return None, "not known: LBD Viewer's app isn't installed here"


def leave_out_lbds_own(requires: Sequence[str], pins: Dict[str, str], who: str) -> Tuple[List[str], List[str]]:
    """(the listed packages to download, those LBD has: left out). A package LBD has in a version the
    plugin doesn't accept can't be added (BundleFailed, as LBD Viewer's Add refuses it); one given by
    its address or that can't be read neither."""
    from packaging.requirements import Requirement

    from .packages import PackageRefused, canonical as canonical_name, clash, requirements

    try:
        requirements(requires)                           # each readable, by name (LBD Viewer's rule)
    except PackageRefused as e:
        raise BundleFailed(f"{e}; LBD Viewer won't add it. Change [project] dependencies in pyproject.toml") from None
    own = set(pins) | itself()
    keep, left = [], []
    clashes = []
    for text in requires:
        req = Requirement(text)
        if canonical_name(req.name) in own:
            said = clash(req, pins, who)
            if said:
                clashes.append(said)
            left.append(text)
        else:
            keep.append(text)
    if clashes:
        raise BundleFailed("; ".join(clashes) + ". LBD's own packages are never replaced, so LBD Viewer won't add it: "
                           "accept LBD's version in [project] dependencies")
    return keep, left


def _target_args(platform: Optional[str]) -> List[str]:
    return ["--only-binary=:all:", "--python-version", APP_PYTHON] + (["--platform", platform] if platform else [])


def resolve(requires: Sequence[str], pins: Dict[str, str], scratch: Path, platform: Optional[str]) -> List[Tuple[str, str]]:
    """[(name, version)] of the packages to install for `requires`, resolved against LBD's
    versions (`pins` as constraints), for APP_PYTHON on this system (or `platform`): pip's
    `install --dry-run --report`, which reads the packages' metadata and installs nothing."""
    import json

    scratch.mkdir(parents=True, exist_ok=True)
    constraints = scratch / "lbd-constraints.txt"
    constraints.write_text("".join(f"{n}=={v}\n" for n, v in sorted(pins.items())), encoding="utf-8")
    report = scratch / "report.json"
    _run(pip_command() + ["install", "--dry-run", "--ignore-installed", "--quiet", "--report", str(report),
                          "--target", str(scratch / "nothing"), "-c", str(constraints), "--disable-pip-version-check",
                          *_target_args(platform), *requires],
         f"choosing the versions of the packages it lists{f' for {platform}' if platform else ''}")
    data = json.loads(report.read_text(encoding="utf-8"))
    return [(item["metadata"]["name"], item["metadata"]["version"]) for item in data.get("install", [])]


def download_wheels(requires: Sequence[str], out: Path, leave_out: Set[str], pins: Optional[Dict[str, str]] = None,
                    platforms: Sequence[Optional[str]] = (None,)) -> List[Path]:
    """The wheels of `requires` and every package they need that LBD doesn't have (`leave_out`),
    resolved against LBD's versions (`pins`), for APP_PYTHON on this system and on each of
    `platforms` (None: this system). LBD's own packages are never downloaded."""
    out.mkdir(parents=True, exist_ok=True)
    wanted: Dict[Optional[str], List[str]] = {}
    for k, platform in enumerate(platforms):
        chosen = resolve(requires, pins or {}, out.parent / f"resolve-{k}", platform)
        wanted[platform] = [f"{n}=={v}" for n, v in chosen if canonical(n) not in leave_out]
    for platform, pinned in wanted.items():
        if pinned:
            _run(pip_command() + ["download", "--no-deps", "--dest", str(out), "--disable-pip-version-check",
                                  *_target_args(platform), *pinned],
                 f"downloading the packages it lists{f' for {platform}' if platform else ''}")
    return sorted(w for w in out.glob("*.whl") if canonical(w.name.split("-")[0]) not in leave_out)


def write_bundle(path: Path, wheels: Sequence[Path]) -> Path:
    """The wheels side by side in a zip (stored: wheels are compressed already), written under a
    temporary name and then put in place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_STORED) as zf:
            for w in wheels:
                zf.write(w, w.name)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path


def _size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1 << 20 else f"{n / (1 << 20):.1f} MB"


def this_system() -> str:
    """This computer's wheel platform, in words for the report (e.g. win_amd64)."""
    import sysconfig

    return sysconfig.get_platform().replace("-", "_").replace(".", "_")


def bundle(project: Path, out: Optional[Path] = None, include_deps: bool = False,
           say=lambda text: None, platforms: Sequence[str] = ()) -> Path:
    """Make the plugin's bundle from its project folder; returns its path. Raises BundleFailed."""
    from .discovery import in_development_folder

    project = Path(project).resolve()
    if not (project / "pyproject.toml").is_file():
        raise BundleFailed(f"{project} isn't a plugin's project folder (no pyproject.toml there)")
    found = in_development_folder(project)
    if len(found) != 1:
        raise BundleFailed(f"{project} holds {len(found)} plugins; a bundle is made from a project with one")
    found = found[0]
    if found.error is not None:
        raise BundleFailed(f"{found.error}\nFix it first (lbd plugin check {project} says more).")
    target = Path(out) if out is not None else project / "dist" / f"{found.id}-{found.version}{BUNDLE}"
    if target.suffix.lower() != BUNDLE:
        raise BundleFailed(f"--out {target}: a bundle's name ends in {BUNDLE}")
    scratch = Path(tempfile.mkdtemp(prefix="lbd-plugin-bundle-"))
    try:
        say(f"Building the wheel of {found.id} {found.version} …")
        wheel = build_wheel(project, scratch / "wheel")
        requires = check_wheel(wheel, found)
        wheels = [wheel]
        left: List[str] = []
        if include_deps and requires:
            from .packages import lbd_versions

            pins, whose = lbds_versions()
            fetch, left = leave_out_lbds_own(requires, pins or {}, f"{found.id} {found.version}")
            systems = [f"this system ({this_system()})"] + list(platforms)
            if pins is None:
                say(UNKNOWN_HOLDS)
                versions, whose = lbd_versions(), "this Python's, the closest known to the app's"
            else:
                versions = pins
            if left:
                say(f"Left out, LBD has them: {', '.join(left)} (LBD's versions: {whose})")
            if fetch:
                say(f"Downloading the packages it lists ({', '.join(fetch)}) for Python {APP_PYTHON} (LBD Viewer's) "
                    f"on {' and '.join(systems)}, with the versions of LBD's own packages ({whose}) …")
                wheels += download_wheels(fetch, scratch / "deps", itself() | set(pins or {}), versions,
                                          [None, *platforms])
        write_bundle(target, wheels)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    lines = [f"Made {target} ({_size(target.stat().st_size)}):"] + [f"  {w.name}" for w in wheels]
    if requires and not include_deps:
        lines.append(f"It lists packages ({', '.join(requires)}): LBD Viewer downloads those it doesn't have when the "
                     f"plugin is added. With --include-deps they are in the bundle, for adding without the internet.")
    elif include_deps and not requires:
        lines.append("It lists no packages: the bundle holds its wheel alone.")
    elif include_deps and len(wheels) == 1:
        lines.append(f"It lists only packages LBD has ({', '.join(left)}): the bundle holds its wheel alone.")
    if include_deps and len(wheels) > 1:
        lines.append(f"The packages' wheels are for Python {APP_PYTHON}, which LBD Viewer's app runs"
                     + (f" (not this Python, {sys.version_info[0]}.{sys.version_info[1]})"
                        if f"{sys.version_info[0]}.{sys.version_info[1]}" != APP_PYTHON else "")
                     + f", on this system ({this_system()})" + "".join(f" and {p}" for p in platforms)
                     + ": on another system, LBD Viewer downloads what is missing when the plugin is added.")
    lines.append("Add it in LBD Viewer: Settings → Plugins → Add a plugin… → Choose file…")
    say("\n".join(lines))
    return target


def main_bundle(folder: Path, out: Optional[Path], include_deps: bool, platforms: Sequence[str] = ()) -> int:
    """`lbd plugin bundle`: 0 when the bundle was made, else 1 with the reason."""
    if platforms and not include_deps:
        print("lbd plugin bundle: --platform chooses the systems of the packages --include-deps downloads; give "
              "--include-deps too", file=sys.stderr)
        return 2
    try:
        bundle(folder, out, include_deps, say=lambda text: print(text, flush=True), platforms=platforms)
    except BundleFailed as e:
        print(f"lbd plugin bundle: {e}", file=sys.stderr)
        return 1
    return 0

