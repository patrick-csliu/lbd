"""Finding plugins, without importing them.

A plugin is a Python package with an entry point in the group `lbd.plugins` that names its
manifest: `lbd-demo = "lbd_demo:lbd-plugin.toml"` (the plugin's id = the package's
`module:file`). LBD looks in three places, and nowhere else (never in data folders):

- **environment**: packages installed in this Python (`pip install lbd-fit`), found through their
  entry points;
- **folder**: LBD's plugin folder, `<local data>/plugins/<id>/<version>/`, one folder per added
  version (the app installs plugins there); such a folder is put on `sys.path` only inside that
  plugin's own process;
- **development**: a plugin's project folder (with `pyproject.toml`), given with
  `lbd-view --plugin-dev <folder>`.

Nothing here imports a plugin. The manifest is found through the package's file list (`RECORD`);
for an editable install whose list doesn't name it, through the package's folder (found without
running its `__init__`). `Found.found_by` says which way. Each plugin is checked as far as LBD
can without running it: the manifest, its id, the plugin API, `requires_lbd`, `Requires-Python`.
A plugin that fails is still listed, with the reason in `Found.error`; it is never loaded.

Python 3.9: `importlib.metadata` has no `entry_points(group=)` there, so the entry points are read
from each distribution (`Distribution.entry_points`), which works the same on every version.
"""

from __future__ import annotations

import importlib.metadata as md
import importlib.util
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from .manifest import MANIFEST_NAME, Manifest, ManifestError, read
from .version import is_plugin_version, python_fits, requires_lbd_problem

GROUP = "lbd.plugins"
SOURCES = ("development", "folder", "environment")      # the first wins when an id is in two


@dataclass
class Found:
    """One plugin found. `error` is None when it can be used; otherwise why not (it is listed, never
    loaded). `manifest` is set whenever the manifest could be read, even when `error` is set (e.g.
    a plugin for another LBD), so it can still be shown."""
    id: str
    version: str
    source: str                         # "environment", "folder" or "development"
    where: Path                         # the manifest file, or where the plugin was looked for
    path_entry: Optional[Path]          # put on sys.path in the plugin's process; None: already importable
    distribution: str                   # the package's name
    found_by: str                       # "RECORD", "package folder" or "pyproject.toml"
    manifest: Optional[Manifest] = None
    error: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)   # summary, requires_python, license, author, homepage, issues
    requires: List[str] = field(default_factory=list)   # a project folder's [project] dependencies, as written
    packages: Optional[Path] = None     # a project folder added in LBD Viewer: where its packages are (after path_entry)

    @property
    def usable(self) -> bool:
        return self.error is None and self.manifest is not None

    @property
    def name(self) -> str:
        """The name shown: the manifest's, else the id."""
        return self.manifest.name if self.manifest is not None else self.id

    def __str__(self) -> str:
        return f"{self.id} {self.version}"


def normalize(name: str) -> str:
    """A package name as Python compares them (PEP 503): lowercase, runs of -_. as one '-'."""
    return re.sub(r"[-_.]+", "-", name).lower()


def default_plugin_folder() -> Path:
    r"""LBD's plugin folder: `<local data>/plugins` (`%LOCALAPPDATA%\lbd\plugins`,
    `~/.local/share/lbd/plugins`, `~/Library/Application Support/lbd/plugins`); next to the
    settings when they were moved on purpose (`LBD_CONFIG_DIR`), as LBD's Library database is."""
    env = os.environ.get("LBD_CONFIG_DIR")
    if env:
        return Path(env) / "plugins"
    import platformdirs

    return Path(platformdirs.user_data_dir("lbd", appauthor=False, roaming=False)) / "plugins"


# ---- reading one package


def _metadata_of(meta) -> Dict[str, str]:
    out = {"summary": meta.get("Summary") or "", "requires_python": meta.get("Requires-Python") or "",
           "license": meta.get("License-Expression") or meta.get("License") or "",
           "author": meta.get("Author") or meta.get("Author-email") or meta.get("Maintainer") or ""}
    for line in meta.get_all("Project-URL") or []:
        label, _, url = line.partition(",")
        if label.strip().lower() in ("homepage", "issues"):
            out[label.strip().lower()] = url.strip()
    return {k: v for k, v in out.items() if v}


def _project_metadata(project: Dict[str, Any]) -> Dict[str, str]:
    """A development folder's metadata, from its `pyproject.toml` `[project]` table, as an installed
    package's is read (`_metadata_of`): the summary, Python it needs, and its homepage and issues
    from `[project.urls]` (a homepage names where to get the plugin, plan 35 §19a)."""
    out = {"summary": project.get("description") or "", "requires_python": project.get("requires-python") or ""}
    urls = project.get("urls") if isinstance(project.get("urls"), dict) else {}
    for label, url in urls.items():
        if str(label).strip().lower() in ("homepage", "issues") and isinstance(url, str):
            out[str(label).strip().lower()] = url.strip()
    return {k: v for k, v in out.items() if v}


def _split_value(value: str) -> Tuple[str, str]:
    """("lbd_demo", "lbd-plugin.toml") of an entry point's value "lbd_demo:lbd-plugin.toml"."""
    package, _, file = value.partition(":")
    return package.strip(), file.strip() or MANIFEST_NAME


def _package_dir(package: str, search: Optional[Sequence[Path]]) -> Optional[Path]:
    """The folder of `package` without importing it: in `search` (a plugin folder), else where this
    Python finds it (`find_spec` of the top-level name runs no code)."""
    parts = package.split(".")
    if search is not None:
        for base in search:
            d = Path(base).joinpath(*parts)
            if d.is_dir():
                return d
        return None
    try:
        spec = importlib.util.find_spec(parts[0])
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.submodule_search_locations:
        return None
    for loc in spec.submodule_search_locations:
        d = Path(loc).joinpath(*parts[1:])
        if d.is_dir():
            return d
    return None


def _manifest_path(dist, package: str, file: str, search: Optional[Sequence[Path]]) -> Tuple[Optional[Path], str]:
    """(the manifest file, how it was found) for an installed package: RECORD first, then the
    package's folder."""
    wanted = "/".join(package.split(".") + [file])
    for pp in dist.files or ():
        if pp.as_posix() == wanted:
            path = Path(dist.locate_file(pp))
            if path.is_file():
                return path, "RECORD"
    d = _package_dir(package, search)
    if d is not None and (d / file).is_file():
        return d / file, "package folder"
    return None, "RECORD"


def _check(found: Found, ep_name: str, requires_python: str) -> Found:
    """The checks after reading: id, version, LBD and Python versions. Sets `found.error`."""
    m = found.manifest
    problems = []
    if m is not None:
        if m.id != ep_name:
            problems.append(f"its entry point is named {ep_name!r} but its manifest's id is {m.id!r}; they must be the same")
        if normalize(found.distribution) != m.id:
            problems.append(f"its package is named {found.distribution!r} but its id is {m.id!r}; the id is the package's name")
    if not is_plugin_version(found.version):
        problems.append(f"its version {found.version!r} is not a version by Python's rules (e.g. 1.0.0)")
    if m is not None and not problems:
        why = requires_lbd_problem(f"{m.id} {found.version}", m.requires_lbd)
        if why:
            problems.append(why)
    if requires_python and not problems:
        try:
            if not python_fits(requires_python, tuple(sys.version_info[:3])):
                problems.append(f"it needs Python {requires_python}; this is Python {sys.version.split()[0]}")
        except ValueError:
            pass        # a Requires-Python this reader doesn't know: pip checked it when installing
    if problems:
        found.error = f"{found.id} {found.version} can't be used: " + "; ".join(problems)
    return found


def _read_manifest(found: Found, path: Optional[Path]) -> Found:
    if path is None:
        found.error = (f"{found.id} {found.version}: its manifest wasn't found (looked for {found.where}); "
                       f"the package should contain the file its entry point names")
        return found
    found.where = path
    try:
        found.manifest = read(path)
    except ManifestError as e:
        found.error = f"{found.id} {found.version}: {e}"
    except OSError as e:
        found.error = f"{found.id} {found.version}: its manifest {path} can't be read: {e.strerror or e}"
    return found


def _from_distribution(dist, source: str, search: Optional[Sequence[Path]], path_entry: Optional[Path]) -> List[Found]:
    out = []
    for ep in dist.entry_points:
        if ep.group != GROUP:
            continue
        name = dist.metadata["Name"] or ep.name
        package, file = _split_value(ep.value)
        found = Found(id=ep.name, version=dist.version or "", source=source,
                      where=Path(str(dist.locate_file(""))) / package.replace(".", "/") / file,
                      path_entry=path_entry, distribution=name, found_by="RECORD",
                      metadata=_metadata_of(dist.metadata))
        path, found.found_by = _manifest_path(dist, package, file, search)
        _read_manifest(found, path)
        if found.manifest is not None:
            _check(found, ep.name, found.metadata.get("requires_python", ""))
        out.append(found)
    return out


def _inside(path: Path, folders: Iterable[Path]) -> bool:
    try:
        p = path.resolve()
    except OSError:
        return False
    for f in folders:
        try:
            f = Path(f).resolve()
        except OSError:
            continue
        if p == f or f in p.parents:
            return True
    return False


# ---- the three places


def in_environment(data_folders: Iterable[Path] = ()) -> List[Found]:
    """Plugins installed in this Python. The current folder and data folders are never searched
    (a data folder can't bring a plugin), even when they are on `sys.path`."""
    data_folders = list(data_folders)
    try:
        here = Path.cwd().resolve()
    except OSError:
        here = None
    search = []
    for entry in sys.path:
        if not entry:
            continue
        p = Path(entry)
        try:
            if here is not None and p.resolve() == here:
                continue
        except OSError:
            continue
        if data_folders and _inside(p, data_folders):
            continue
        search.append(entry)
    out, seen = [], set()
    for dist in md.distributions(path=search):
        key = (normalize(dist.metadata["Name"] or ""), dist.version, str(dist.locate_file("")))
        if key in seen or not any(ep.group == GROUP for ep in dist.entry_points):
            continue
        seen.add(key)
        out += _from_distribution(dist, "environment", None, None)
    return out


def in_plugin_folder(folder: Union[str, Path]) -> List[Found]:
    """Plugins in LBD's plugin folder: `<folder>/<id>/<version>/`, each an installed copy (a
    package and its `.dist-info`). Every version there is listed; which one is used is LBD's
    choice (its state), not this list's. A version folder holding two plugin packages is refused
    (each listed with the reason); folders whose name starts with a dot (`.removing`: being
    deleted) are LBD's own, not plugins."""
    folder = Path(folder)
    out: List[Found] = []
    if not folder.is_dir():
        return out
    for id_dir in sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")):
        for vdir in sorted(p for p in id_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
            dists = [d for d in md.distributions(path=[str(vdir)]) if any(ep.group == GROUP for ep in d.entry_points)]
            if not dists:
                out.append(Found(id=id_dir.name, version=vdir.name, source="folder", where=vdir, path_entry=vdir,
                                 distribution=id_dir.name, found_by="RECORD",
                                 error=f"{id_dir.name} {vdir.name}: no plugin package in {vdir} "
                                       f"(a .dist-info with an '{GROUP}' entry point); remove the folder or add the plugin again"))
                continue
            here = [f for d in dists for f in _from_distribution(d, "folder", [vdir], vdir)]
            for f in here:
                if f.error is None and len(dists) > 1:
                    # one folder, one plugin: a second package with an entry point there (another
                    # package's metadata) would decide which plugin is used by the order of a listing
                    others = ", ".join(f"{o.id} ({o.distribution}, {o.where})" for o in here if o is not f)
                    f.error = (f"{f.id} {f.version}: its folder {vdir} holds more than one plugin package ({others} "
                               f"too); remove the plugin and add it again")
                elif f.error is None and (f.id != id_dir.name or f.version != vdir.name):
                    f.error = (f"{f.id} {f.version} is in the folder {id_dir.name}/{vdir.name}; "
                               f"a plugin's folder is <id>/<version>: add it again")
                out.append(f)
    return out


def _toml(path: Path) -> dict:
    if sys.version_info >= (3, 11):
        import tomllib
    else:  # pragma: no cover
        import tomli as tomllib
    with open(path, "rb") as f:
        return tomllib.load(f)


def in_development_folder(folder: Union[str, Path]) -> List[Found]:
    """The plugin in a project folder (`pyproject.toml` with an `lbd.plugins` entry point), as
    `lbd-view --plugin-dev <folder>` loads it: from its source, not installed."""
    folder = Path(folder)
    project_file = folder / "pyproject.toml"
    bad = Found(id=folder.name, version="", source="development", where=project_file, path_entry=None,
                distribution=folder.name, found_by="pyproject.toml")
    if not project_file.is_file():
        bad.error = f"{folder}: not a plugin project (no pyproject.toml there)"
        return [bad]
    try:
        project = _toml(project_file).get("project", {})
    except (OSError, ValueError) as e:
        bad.error = f"{project_file} can't be read: {e}"
        return [bad]
    eps = (project.get("entry-points") or {}).get(GROUP) or {}
    if not eps:
        bad.error = f"{project_file} has no [project.entry-points.\"{GROUP}\"]: it isn't an LBD plugin"
        return [bad]
    out = []
    version = project.get("version")
    for ep_name, value in eps.items():
        package, file = _split_value(str(value))
        found = Found(id=ep_name, version=str(version or ""), source="development", where=project_file,
                      path_entry=None, distribution=str(project.get("name") or folder.name),
                      found_by="pyproject.toml",
                      metadata=_project_metadata(project),
                      requires=[str(r) for r in project.get("dependencies") or []])
        if not version:
            found.error = f"{ep_name}: write the version in {project_file} ([project] version = \"…\") to use it as a development plugin"
            out.append(found)
            continue
        for base in (folder / "src", folder):
            if (base.joinpath(*package.split(".")) / file).is_file():
                found.path_entry = base
                break
        path = found.path_entry.joinpath(*package.split("."), file) if found.path_entry else None
        if path is None:
            found.where = folder / "src" / Path(*package.split(".")) / file
        _read_manifest(found, path)
        if found.manifest is not None:
            _check(found, ep_name, found.metadata.get("requires_python", ""))
        out.append(found)
    return out


def stale_copy(found: Found, path: Optional[Sequence[str]] = None) -> Optional[str]:
    """For a plugin loaded from its project folder (`lbd-view --plugin-dev`, `lbd plugin check`):
    what to say when its package can also be imported from somewhere else (an installed copy, say
    an earlier `pip install .`). The plugin's process puts the project's folder after the installed
    packages on `sys.path` (LBD's own packages first), so it would import that copy, not the source
    being worked on. None when there is no other copy (an editable install of this project is the
    project itself). `path`: where to look (default `sys.path`); runs no code of the plugin."""
    import importlib.machinery

    if found.source != "development" or found.path_entry is None:
        return None
    entry = Path(found.path_entry).resolve()
    project = entry.parent if entry.name == "src" else entry
    try:
        top = Path(found.where).resolve().relative_to(entry).parts[0]
    except (ValueError, IndexError, OSError):
        return None

    def same(a: Path, b: Path) -> bool:
        return os.path.normcase(str(a)) == os.path.normcase(str(b))

    look = []
    for p in (sys.path if path is None else path):
        if p in ("", "."):
            continue                                       # the working folder: never the plugin's process's
        try:
            if same(Path(p).resolve(), entry):
                continue
        except OSError:
            continue
        look.append(p)
    try:
        spec = importlib.machinery.PathFinder.find_spec(top, look)
    except (ImportError, ValueError):
        return None
    if spec is None:
        return None
    places = list(spec.submodule_search_locations or []) or ([os.path.dirname(spec.origin)] if spec.origin else [])
    if not places:
        return None
    other = Path(places[0]).resolve()
    if other == project or project in other.parents:
        return None                                        # this project itself
    return (f"its package {top} can also be imported from {other}, an installed copy that LBD's process imports "
            f"instead of the source in {entry} (the project's folder comes after the installed packages). Remove "
            f"it: \"{sys.executable}\" -m pip uninstall {found.distribution} (or uv pip uninstall "
            f"{found.distribution}), or install the project editable: pip install -e \"{project}\"")


def discover(*, environment: bool = True, plugin_folder: Optional[Union[str, Path]] = None,
             dev_folders: Sequence[Union[str, Path]] = (), data_folders: Iterable[Path] = ()) -> List[Found]:
    """Every plugin LBD can see, usable or not, sorted by id. Never imports a plugin.

    - `environment`: look at the packages installed in this Python;
    - `plugin_folder`: LBD's plugin folder (`default_plugin_folder()` in the viewer);
    - `dev_folders`: development project folders (`--plugin-dev`);
    - `data_folders`: never searched, even if on `sys.path`.

    The same id from two places: a development folder is used before the plugin folder, the plugin
    folder before the environment; the others are listed with the reason. Two different packages
    with one id in the same place: both refused, each naming the other.
    """
    found: List[Found] = []
    for d in dev_folders:
        found += in_development_folder(d)
    if plugin_folder is not None:
        found += in_plugin_folder(plugin_folder)
    if environment:
        found += in_environment(data_folders)

    by_id: Dict[str, List[Found]] = {}
    for f in found:
        by_id.setdefault(f.id, []).append(f)
    for fid, group in by_id.items():
        for source in SOURCES:
            here = [f for f in group if f.source == source]
            # one place, two packages (in the plugin folder: two of the same package are versions)
            names = {(f.distribution if source != "folder" else normalize(f.distribution)) for f in here}
            if len(here) > 1 and (source != "folder" or len(names) > 1):
                for f in here:
                    others = ", ".join(str(o.where) for o in here if o is not f)
                    f.error = f.error or (f"{fid} is installed twice ({f.where} and {others}); "
                                          f"remove one so LBD knows which to use")
        used = next((s for s in SOURCES if any(f.source == s for f in group)), None)
        for f in group:
            if f.source != used and f.error is None:
                first = next(g for g in group if g.source == used)
                how = {"development": "a development folder", "folder": "a plugin in LBD's plugin folder",
                       "environment": "a package installed in this Python"}[used]
                f.error = (f"{fid} {f.version} ({f.source}) is not used: {fid} is also added as {how} "
                           f"({first.where}), which is used")
    return sorted(found, key=lambda f: (f.id, SOURCES.index(f.source), f.version))
