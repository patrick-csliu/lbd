"""What the installed app holds, for adding plugins (plan 30f; review 30e-install #3): written by
lbd-view.spec from what PyInstaller actually collected, beside plugin_install.py in the app.

- `_pins.txt`: `name==version` of every package the app holds whole (each of its top-level
  modules, as its RECORD lists them, collected; LBD Viewer's own requirements too when so): a
  plugin never installs another version of one (plugin_install.lbd_pins). A package collected
  only in part (`pytest`: only `_pytest`; `setuptools` without `pkg_resources`) isn't pinned, so it
  isn't taken as given: a plugin that lists it would install it, and is refused for the modules of
  it the app holds (their reason: the app's copy would be imported instead).
- `_modules.txt`: the app's modules: a package a plugin installs may not bring one of these names,
  since the app's own copy would be imported instead (plugin_install.lbd_modules). A namespace
  package (`mpl_toolkits`, `opentelemetry`: a folder without `__init__.py`, which Python joins
  across folders) is listed by its parts the app holds (`mpl_toolkits.mplot3d`): a plugin may add
  other parts.
- `_extras.json`: per pinned package, its listed packages that need one of its extras, so that a
  plugin listing `pkg[extra]` of a package the app holds gets them (plugin_install.lbd_extras).
- `_in_part.json`: per package the app holds only in part (not pinned), its top-level modules the
  app holds (as `_modules.txt` lists them): a plugin listing one would download it and bring those,
  which the Add dialog says before anything is downloaded (plugin_install.lbd_in_part; review
  p35-install #4).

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
IN_PART_FILE = "_in_part.json"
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


def held_modules(pure: Iterable[Sequence], binaries: Iterable[Sequence]) -> Set[str]:
    """The app's modules as `_modules.txt` lists them: each top-level module, except that a
    namespace package (PyInstaller lists one with the path `-`) is listed by its parts, down to the
    first that isn't one (`mpl_toolkits.mplot3d`)."""
    pure = list(pure)
    namespaces = {entry[0] for entry in pure if entry[0] and len(entry) > 1 and entry[1] == "-"}
    dotted = [entry[0] for entry in pure if entry[0]]
    for entry in binaries:
        if len(entry) > 2 and entry[2] == "EXTENSION":
            parts = re.split(r"[\\/]", entry[0])
            dotted.append(".".join(parts[:-1] + [parts[-1].split(".")[0]]))
    out = set()
    for name in dotted:
        parts = name.split(".")
        i = 1
        while ".".join(parts[:i]) in namespaces and i < len(parts):
            i += 1
        if ".".join(parts[:i]) not in namespaces:      # a namespace package itself: only its parts
            out.add(".".join(parts[:i]))
    return {n for n in out if n and not n.startswith("__")}


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _tops(dist: md.Distribution) -> Set[str]:
    """A distribution's top-level modules, as its RECORD lists them (an editable install's helper
    `__editable__…` and the like aren't modules of it)."""
    out = set()
    for f in dist.files or ():
        parts = f.as_posix().split("/")
        if len(parts) > 2 and parts[0].endswith(".data") and parts[1] in ("purelib", "platlib"):
            parts = parts[2:]
        first = parts[0]
        if first.endswith((".dist-info", ".data")) or first.startswith("__"):
            continue
        if len(parts) > 1:
            name = first                               # a package (numpy.libs, a folder of DLLs, isn't one)
        elif first.endswith((".py", ".pyc", ".pyd", ".so")):
            name = first.split(".")[0]
        else:
            continue
        if name.isidentifier():
            out.add(name)
    return out


def required_modules(required: Dict[str, str]) -> List[str]:
    """The top-level modules of LBD Viewer's requirements (`required`), for the spec's hidden
    imports: the app holds these packages whole (`pylab` of matplotlib, `_yaml` of pyyaml, which
    nothing imports at build time), so they are pinned and a plugin's packages can build on them."""
    out = set()
    for name in required:
        try:
            out |= _tops(md.distribution(name))
        except md.PackageNotFoundError:
            continue
    return sorted(out)


def lists(modules: Set[str], required: Dict[str, str],
          held: Set[str] = frozenset()) -> Tuple[Dict[str, str], List[str], Dict[str, List[str]]]:
    """(pins, modules, extras): every distribution with a module in `modules` (the top-level
    modules collected; this Python's `packages_distributions`) and every one of `required`, at the
    versions installed here, when the app holds it whole (each top-level module of its RECORD in
    `modules`); `held`: the modules as listed (`held_modules`; default `modules`)."""
    owners = md.packages_distributions()
    wanted = {_canonical(k): v for k, v in required.items()}
    candidates = set(wanted) | {_canonical(d) for m in modules for d in owners.get(m, [])}
    pins = {}
    for name in candidates:
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            if name in wanted:
                pins[name] = wanted[name]
            continue
        if not _tops(dist) <= set(modules):
            continue                                   # collected in part: never taken as given
        pins[name] = wanted.get(name) or dist.version
    extras = {}
    for name in pins:
        try:
            lines = [r for r in (md.distribution(name).requires or []) if re.search(r"extra\s*==", r)]
        except md.PackageNotFoundError:
            continue
        if lines:
            extras[name] = lines
    return dict(sorted(pins.items())), sorted(held or modules), dict(sorted(extras.items()))


def in_part(modules: Set[str], pins: Dict[str, str], held: Iterable[str]) -> Dict[str, List[str]]:
    """{package: its top-level modules in `held`} for each package with a collected module (in
    `modules`) that isn't pinned (`pins`): one the app holds in part. A namespace package isn't
    one of `held` (only its parts are), so a package adding to it isn't listed."""
    owners = md.packages_distributions()
    held = set(held)
    out = {}
    for name in sorted({_canonical(d) for m in modules for d in owners.get(m, [])} - set(pins)):
        try:
            tops = _tops(md.distribution(name))
        except md.PackageNotFoundError:
            continue
        mine = sorted(tops & held)
        if mine:
            out[name] = mine
    return out


def write(folder: Path, pure: Iterable[Sequence], binaries: Iterable[Sequence],
          required: Dict[str, str]) -> List[Tuple[str, str, str]]:
    """The four files written into `folder`; their entries for Analysis' `datas` (into
    `lbd_viewer/`, beside plugin_install.py)."""
    pure, binaries = list(pure), list(binaries)
    tops, held = top_level(pure, binaries), held_modules(pure, binaries)
    pins, modules, extras = lists(tops, required, held)
    folder.mkdir(parents=True, exist_ok=True)
    files = {PINS_FILE: "".join(f"{n}=={v}\n" for n, v in pins.items()),
             MODULES_FILE: "".join(f"{m}\n" for m in modules),
             EXTRAS_FILE: json.dumps(extras, indent=1),
             IN_PART_FILE: json.dumps(in_part(tops, pins, held), indent=1)}
    out = []
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
        out.append((f"lbd_viewer/{name}", str(folder / name), "DATA"))
    return out


def data_files(package: Path) -> List[Tuple[str, str]]:
    """Every file of the package folder `package` that isn't Python code, as PyInstaller's `datas`:
    [(the file, its folder in the app)]. The code itself is collected by its imports."""
    return [(str(f), f.relative_to(package.parent).parent.as_posix()) for f in sorted(package.rglob("*"))
            if f.is_file() and f.suffix not in (".py", ".pyc", ".pyo", ".pyi") and "__pycache__" not in f.parts]
