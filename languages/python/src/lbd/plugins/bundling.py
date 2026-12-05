"""`lbd plugin bundle`: a plugin as one `.lbdplugin` file, to pass around.

    lbd plugin bundle FOLDER [--out FILE] [--include-deps]

A bundle is the file LBD Viewer adds (Settings → Plugins → Add a plugin…): a zip of wheels side by
side, the plugin's own wheel and, with `--include-deps`, the wheels of the packages it lists that
LBD doesn't have, so it adds without the internet. Nothing is published anywhere: the file is
yours to pass on.

1. The plugin's project is read as LBD reads it (`lbd plugin check` says more about a problem).
2. **Its wheel is built** with `uv build --wheel` (or `python -m build --wheel` without uv), in a
   build environment of its own, and checked: it must hold the manifest its entry point names, with
   the project's id and version.
3. With `--include-deps`, **the packages it lists are downloaded** as wheels for this computer's
   system and Python (`pip download --only-binary=:all:`, run by this Python's pip or by
   `uv tool run`), leaving out the packages LBD itself has (`lbd`'s and, when installed,
   `lbd-viewer`'s, with every package they need): LBD never replaces its own. Downloading needs the
   internet (pip's settings in the environment apply: `PIP_INDEX_URL`, `PIP_FIND_LINKS`, …).
4. The wheels are written into `dist/<id>-<version>.lbdplugin` in the project (or `--out`),
   replacing an older bundle of that name.

`lbd` never imports LBD Viewer: the format is the one `lbd_viewer.plugin_install` reads, and its
tests add a bundle made here.
"""

from __future__ import annotations

import importlib.metadata as md
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import List, Optional, Sequence, Set

from lbd.io import A_PLUGIN

BUNDLE = ".lbdplugin"
GROUP = "lbd.plugins"
LBD_ITSELF = ("lbd", "lbd-viewer")       # LBD's own packages: what they need is never bundled


class BundleFailed(Exception):
    """A bundle that couldn't be made: the message says why and what to do."""
    cause = A_PLUGIN


def canonical(name: str) -> str:
    """A package name as Python compares them: lowercase, runs of -_. as one '-'."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(text: str) -> str:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", text)
    return canonical(m.group(1)) if m else ""


def lbd_packages() -> Set[str]:
    """The packages LBD itself has here: `lbd` and `lbd-viewer` (those installed in this Python) and
    every package they need, by canonical name."""
    seen: Set[str] = set()
    todo = [n for n in LBD_ITSELF]
    while todo:
        name = canonical(todo.pop())
        if name in seen:
            continue
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        seen.add(name)
        todo += [_requirement_name(r) for r in dist.requires or []]
    return seen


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
    r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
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
    if f"[{GROUP}]" not in entry_points or found.id not in entry_points:
        raise BundleFailed(f"{wheel.name} has no '{GROUP}' entry point named {found.id}: check "
                           f"[project.entry-points.\"{GROUP}\"] in pyproject.toml")
    manifest = found.where.relative_to(found.path_entry).as_posix()
    if manifest not in names:
        raise BundleFailed(f"{wheel.name} doesn't hold its manifest {manifest}: the build left it out. Make the "
                           f"build include the package's folder (with hatchling: [tool.hatch.build.targets.wheel] "
                           f"packages = [\"src/{manifest.split('/')[0]}\"])")
    version = re.search(r"^Version:\s*(\S+)", meta, re.MULTILINE)
    if version is None or version.group(1) != found.version:
        raise BundleFailed(f"{wheel.name}'s version ({version.group(1) if version else 'none'}) isn't the project's "
                           f"({found.version})")
    return [line.split(":", 1)[1].strip() for line in meta.splitlines() if line.startswith("Requires-Dist:")]


def pip_command() -> List[str]:
    """pip: this Python's, else run by uv (`uv tool run --from pip pip`)."""
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip"]
    uv = find_uv()
    if uv is not None:
        return [uv, "tool", "run", "--from", "pip", "pip"]
    raise BundleFailed("--include-deps downloads the packages with pip, and neither pip nor uv is here. Install one "
                       "(python -m ensurepip, or uv), then bundle again.")


def download_wheels(requires: Sequence[str], out: Path, leave_out: Set[str]) -> List[Path]:
    """The wheels of `requires` and every package they need, for this system and Python, without
    the packages in `leave_out` (LBD's own)."""
    out.mkdir(parents=True, exist_ok=True)
    python = f"{sys.version_info[0]}.{sys.version_info[1]}"
    command = pip_command() + ["download", "--only-binary=:all:", "--python-version", python, "--dest", str(out),
                               "--disable-pip-version-check", *requires]
    _run(command, "downloading the packages it lists")
    kept = []
    for wheel in sorted(out.glob("*.whl")):
        if canonical(wheel.name.split("-")[0]) in leave_out:
            wheel.unlink()
        else:
            kept.append(wheel)
    return kept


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


def bundle(project: Path, out: Optional[Path] = None, include_deps: bool = False,
           say=lambda text: None) -> Path:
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
    if target.suffix != BUNDLE:
        raise BundleFailed(f"--out {target}: a bundle's name ends in {BUNDLE}")
    scratch = Path(tempfile.mkdtemp(prefix="lbd-plugin-bundle-"))
    try:
        say(f"Building the wheel of {found.id} {found.version} …")
        wheel = build_wheel(project, scratch / "wheel")
        requires = check_wheel(wheel, found)
        wheels = [wheel]
        if include_deps and requires:
            say(f"Downloading the packages it lists ({', '.join(requires)}) for Python "
                f"{sys.version_info[0]}.{sys.version_info[1]} on this system …")
            wheels += download_wheels(requires, scratch / "deps", lbd_packages())
        write_bundle(target, wheels)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    lines = [f"Made {target} ({_size(target.stat().st_size)}):"] + [f"  {w.name}" for w in wheels]
    if requires and not include_deps:
        lines.append(f"It lists packages ({', '.join(requires)}): LBD Viewer downloads those it doesn't have when the "
                     f"plugin is added. With --include-deps they are in the bundle, for adding without the internet.")
    elif include_deps and not requires:
        lines.append("It lists no packages: the bundle holds its wheel alone.")
    lines.append("Add it in LBD Viewer: Settings → Plugins → Add a plugin… → Choose file…")
    say("\n".join(lines))
    return target


def main_bundle(folder: Path, out: Optional[Path], include_deps: bool) -> int:
    """`lbd plugin bundle`: 0 when the bundle was made, else 1 with the reason."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        bundle(folder, out, include_deps, say=lambda text: print(text, flush=True))
    except BundleFailed as e:
        print(f"lbd plugin bundle: {e}", file=sys.stderr)
        return 1
    return 0

