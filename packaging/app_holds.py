"""What the installed app holds, for adding plugins (plan 30f; review 30e-install #3): written by
lbd-view.spec from what PyInstaller actually collected, beside plugin_install.py in the app.

- `_pins.txt`: `name==version` of every package with a module in the app (and LBD Viewer's own
  requirements): a plugin never installs another version of one (plugin_install.lbd_pins).
- `_modules.txt`: the app's top-level modules: a package a plugin installs may not bring one of
  these names, since the app's own copy would be imported instead (plugin_install.lbd_modules).
- `_extras.json`: per pinned package, its listed packages that need one of its extras, so that a
  plugin listing `pkg[extra]` of a package the app holds gets them (plugin_install.lbd_extras).

PyInstaller collects modules by import, not by requirement: a package nothing imports at build
time isn't in the app even if LBD requires it, and one LBD doesn't require (jinja2, yaml, …) is if
something imports it. Only what was collected is what a plugin runs against.
"""

from __future__ import annotations

import importlib.metadata as md
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Set, Tuple

PINS_FILE = "_pins.txt"
MODULES_FILE = "_modules.txt"
EXTRAS_FILE = "_extras.json"
EXTENSION_SUFFIXES = (".pyd", ".so")


def top_level(pure: Iterable[Sequence], binaries: Iterable[Sequence]) -> Set[str]:
    """The top-level modules of Analysis' `pure` (`(name, path, "PYMODULE")`) and of its
    extension modules in `binaries` (`(dest path, source, "EXTENSION")`)."""
    out = {entry[0].split(".")[0] for entry in pure if entry[0]}
    for entry in binaries:
        if len(entry) > 2 and entry[2] == "EXTENSION":
            first = re.split(r"[\\/]", entry[0])[0]
            out.add(first.split(".")[0])
    return {n for n in out if n and not n.startswith("__")}


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def lists(modules: Set[str], required: Dict[str, str]) -> Tuple[Dict[str, str], List[str], Dict[str, List[str]]]:
    """(pins, modules, extras): every distribution with a module in `modules` (this Python's
    `packages_distributions`) and every one of `required`, at the versions installed here."""
    owners = md.packages_distributions()
    pins = {_canonical(k): v for k, v in required.items()}
    for module in modules:
        for dist in owners.get(module, []):
            try:
                pins[_canonical(dist)] = md.version(dist)
            except md.PackageNotFoundError:
                continue
    extras = {}
    for name in pins:
        try:
            lines = [r for r in (md.distribution(name).requires or []) if re.search(r"extra\s*==", r)]
        except md.PackageNotFoundError:
            continue
        if lines:
            extras[name] = lines
    return dict(sorted(pins.items())), sorted(modules), dict(sorted(extras.items()))


def write(folder: Path, pure: Iterable[Sequence], binaries: Iterable[Sequence],
          required: Dict[str, str]) -> List[Tuple[str, str, str]]:
    """The three files written into `folder`; their entries for Analysis' `datas` (into
    `lbd_viewer/`, beside plugin_install.py)."""
    pins, modules, extras = lists(top_level(pure, binaries), required)
    folder.mkdir(parents=True, exist_ok=True)
    files = {PINS_FILE: "".join(f"{n}=={v}\n" for n, v in pins.items()),
             MODULES_FILE: "".join(f"{m}\n" for m in modules),
             EXTRAS_FILE: json.dumps(extras, indent=1)}
    out = []
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
        out.append((f"lbd_viewer/{name}", str(folder / name), "DATA"))
    return out
