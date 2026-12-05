"""The packages a plugin lists, checked against LBD's own: one set of rules for LBD Viewer's Add
(`lbd_viewer.plugin_install`), `lbd plugin check` and `lbd plugin bundle` (review 30g #4, #5, #12).

- `requirements(texts)`: the listed packages (`Requires-Dist`, `[project] dependencies`) that apply
  here, read with `packaging`; one that can't be read, or one given by its address (`pkg @ https://…`),
  is refused (`PackageRefused`): LBD installs packages by name and version only.
- `clash(requirement, pins, who)`: a listed package LBD itself has, in a version the plugin doesn't
  accept: LBD's own packages are never replaced, so such a plugin can't be added.
- `lbd_names()`: LBD's own packages here (`lbd`, `lbd-viewer` and every package they need);
  `lbd_versions()` their versions in this Python; `app_pins()` the versions the installed LBD Viewer
  app holds (its `_pins.txt`), when the app is installed on this computer.
- `app_folders()`: where LBD Viewer's installers put the app on this system.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from lbd.io import A_PLUGIN

LBD_ITSELF = ("lbd", "lbd-viewer")       # LBD's own packages: they and what they need are LBD's
PINS_FILE = "_pins.txt"                  # the installed app's packages and versions (packaging/app_holds.py)


class PackageRefused(Exception):
    """A listed package LBD can't install: `kind` "unreadable" or "address"; the words say why."""

    cause = A_PLUGIN

    def __init__(self, text: str, kind: str):
        super().__init__(text)
        self.kind = kind


def canonical(name: str) -> str:
    """A package name as Python compares them: lowercase, runs of -_. as one '-'."""
    from packaging.utils import canonicalize_name

    return str(canonicalize_name(name))


def requirements(texts: Sequence[str], extras: Sequence[str] = ()) -> List[Any]:
    """The requirements of `texts` that apply here (their markers, with each of `extras`), as
    `packaging.requirements.Requirement`. Raises PackageRefused for one that can't be read or that
    names a package by its address."""
    from packaging.requirements import InvalidRequirement, Requirement

    out = []
    for text in texts:
        try:
            req = Requirement(text)
        except InvalidRequirement as e:
            raise PackageRefused(f"a listed package {text!r} can't be read ({e})", "unreadable") from None
        if req.url:
            raise PackageRefused(f"it lists {text!r}, a package by its address; LBD installs packages by name and "
                                 "version only (from an index, or included in the plugin's file)", "address")
        if req.marker is None or any(req.marker.evaluate({"extra": x}) for x in (list(extras) or [""])):
            out.append(req)
    return out


def fits(req: Any, version: str) -> bool:
    """`version` is one the requirement accepts (pre-releases too)."""
    return req.specifier.contains(version, prereleases=True)


def clash(req: Any, pins: Dict[str, str], who: str) -> Optional[str]:
    """Words for a listed package LBD has in a version the requirement doesn't accept, else None."""
    name = canonical(req.name)
    if name in pins and not fits(req, pins[name]):
        return f"{who} needs {req.name}{req.specifier}, and LBD has {req.name} {pins[name]}"
    return None


def read_pins(text: str) -> Dict[str, str]:
    """{package: version} of a pins file (`name==version` per line)."""
    out = {}
    for line in text.splitlines():
        name, sep, version = line.strip().partition("==")
        if sep:
            out[canonical(name)] = version.strip()
    return out


def lbd_names() -> Set[str]:
    """LBD's own packages here: `lbd` and `lbd-viewer` (those installed in this Python) and every
    package they need, by canonical name."""
    import importlib.metadata as md

    seen: Set[str] = set()
    todo = list(LBD_ITSELF)
    while todo:
        name = canonical(todo.pop())
        if name in seen:
            continue
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        seen.add(name)
        for text in dist.requires or []:                 # with their extras' (the app holds those too)
            from packaging.requirements import InvalidRequirement, Requirement

            try:
                todo.append(Requirement(text).name)
            except InvalidRequirement:
                continue
    return seen


def lbd_versions() -> Dict[str, str]:
    """{package: version} of LBD's own packages in this Python (`lbd_names`)."""
    import importlib.metadata as md

    out = {}
    for name in lbd_names():
        try:
            out[name] = md.version(name)
        except md.PackageNotFoundError:
            pass
    return out


def app_folders() -> List[Path]:
    """Where LBD Viewer's installers put the app here: Windows `%LOCALAPPDATA%\\Programs\\LBDViewer`,
    macOS `/Applications/LBD Viewer.app` (and `~/Applications`), Linux `~/.local/share/lbd-viewer`."""
    home = Path.home()
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return [Path(local) / "Programs" / "LBDViewer"]
    if sys.platform == "darwin":
        return [Path("/Applications/LBD Viewer.app"), home / "Applications" / "LBD Viewer.app"]
    data = os.environ.get("XDG_DATA_HOME") or str(home / ".local" / "share")
    return [Path(data) / "lbd-viewer"]


def app_program() -> Optional[Path]:
    """The installed app's `lbd-view` program, when LBD Viewer's installer put one here."""
    for folder in app_folders():
        for exe in ([folder / "lbd-view.exe"] if os.name == "nt" else
                    [folder / "Contents" / "MacOS" / "lbd-view", folder / "lbd-view"]):
            if exe.is_file():
                return exe
    return None


def app_pins() -> Tuple[Optional[Dict[str, str]], Optional[Path]]:
    """(the versions of the packages the installed LBD Viewer app holds, its pins file), or
    (None, None) when no app is installed here (or it has no pins file)."""
    for folder in app_folders():
        for pins in (folder / "_internal" / "lbd_viewer" / PINS_FILE,
                     folder / "Contents" / "Resources" / "lbd_viewer" / PINS_FILE,
                     folder / "Contents" / "Frameworks" / "lbd_viewer" / PINS_FILE):
            try:
                return read_pins(pins.read_text(encoding="utf-8")), pins
            except OSError:
                continue
    return None, None
