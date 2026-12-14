"""The viewer's plugins: which are added, which are on, their settings, and the calls the page makes.

Plan 30 (30c, step 1c). What lives where (per computer, never synced):

- `<local data>/plugins/state.json` (`StateFile`): per plugin id whether it is **on** (every plugin
  is **off until turned on**), where it comes from, the sha256 (and size and time) of its files
  when it was turned on (a changed file turns it off, with the list of changed files; checked when
  the plugins are looked for and again before its process starts), its crash count and whether its
  crash question is muted; and the development folders added with `POST /api/plugins/add` (their
  files are checked too; `--plugin-dev` folders never are). A project folder in a data folder is
  never added nor loaded.

- `<config>/plugins/<id>.json` (`PluginSettings`): the plugin's settings, checked against its
  manifest's `[settings]`. Operations and analyses never get settings: anything that changes a
  result is a parameter, recorded with the result.
- `Plugins`: what the routes use. It finds plugins with `lbd.plugins.discover` (entry points, LBD's
  plugin folder, development folders; **never data folders**), lists them with their manifests and
  states, turns them on and off, and hands a page's call to the plugin host (`plugin_host.py`, which
  runs plugin code in the plugin's own process; plugin code never runs in the viewer's server).

- `Plugins.logs` (plugin_log.py, 1d): each plugin's `plugin.log`. LBD writes there (and in its own
  `viewer.log`) when a plugin is added, refused (with the reason), turned on or off, removed, or
  loaded with `--plugin-dev`; the plugin host writes each call's lines.

With `lbd-view --no-plugins` (or `LBD_NO_PLUGINS=1`) nothing here looks for a plugin: the list is
empty and every other request is refused. Nothing is looked for before the first request either,
so a viewer whose page never asks costs nothing.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Sequence, Tuple

import lbd.io

STATE_VERSION = 1
NO_PLUGINS_ENV = "LBD_NO_PLUGINS"
# kinds whose calls never get the plugin's settings (05-A5): what changes a result is a parameter
NO_SETTINGS_KINDS = ("operations", "analyses")
SKIPPED_PARTS = ("__pycache__",)            # written by Python itself when the plugin runs
SKIPPED_SUFFIXES = (".pyc", ".pyo")


class PluginRefused(ValueError):
    """A plugin request the viewer refuses, in words: what happened and what to do. `status` is
    the HTTP answer (400, 404 not found, 409 not now); `problems` the settings or parameters that
    don't fit, each naming itself."""

    cause = lbd.io.YOUR_ACTION

    def __init__(self, text: str, status: int = 400, problems: Optional[List[str]] = None,
                 cause: Optional[str] = None):
        super().__init__(text)
        self.status = status
        self.problems = list(problems or [])
        if cause is not None:
            self.cause = cause


def plugins_turned_off_by_env() -> bool:
    """`LBD_NO_PLUGINS=1`: plugins are off for LBD's processes and scripts (`--no-plugins` sets it)."""
    return os.environ.get(NO_PLUGINS_ENV) == "1"


def _write_json(path: Path, data: Any) -> None:
    """Written whole or not at all: a temporary file renamed over the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise PluginRefused(f"couldn't save {path} ({e.strerror or e}): it may be read-only or open in another "
                            f"program. Nothing was changed; make it writable and try again.",
                            status=500, cause=lbd.io.THE_COMPUTER) from None


def _read_json(path: Path) -> Tuple[Any, Optional[str]]:
    """(the file's contents or None when missing, what is wrong with it or None)."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as e:
        return None, f"{path} can't be read ({e})"


# ---- the files of a plugin, and their checksums


def _skipped(rel: str) -> bool:
    parts = rel.split("/")
    return any(p in SKIPPED_PARTS for p in parts) or rel.endswith(SKIPPED_SUFFIXES)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _is_link(entry: os.DirEntry) -> bool:
    """A symbolic link or a Windows junction (or another reparse point): never followed."""
    if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
        return True
    attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attributes & 0x400)                     # FILE_ATTRIBUTE_REPARSE_POINT


def _files_below(folder: Path) -> List[Path]:
    """Every file in `folder` and its subfolders, sorted, without following a link or a junction:
    a link in a plugin's folder to a data folder (or to itself) brings none of its files, which
    would otherwise be checked (hashed) and could be imported as the plugin's code."""
    out = []
    todo = [folder]
    while todo:
        here = todo.pop()
        try:
            entries = list(os.scandir(here))
        except OSError:
            continue
        for entry in entries:
            try:
                if _is_link(entry):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    todo.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    out.append(Path(entry.path))
            except OSError:
                continue
    return sorted(out)


def plugin_files(found: Any, project: Optional[Path] = None) -> Optional[Dict[str, Path]]:
    """The files of a plugin by their names (with `/`), or None when it is never checked.

    - LBD's plugin folder: everything in `<id>/<version>/`;
    - the Python environment: the files its package lists (RECORD);
    - a project folder added in the viewer (`project`, `POST /api/plugins/add`): its
      `pyproject.toml` and everything in the package that holds the manifest. Without `project` a
      development plugin (`--plugin-dev`) is never checked: its files change while it is written.
    Python's own cache files (`__pycache__`, `.pyc`) are left out: they change when it runs.
    """
    if found.source == "development":
        if project is None or found.manifest is None:
            return None
        project = Path(project)
        out = {"pyproject.toml": project / "pyproject.toml"}
        package = Path(found.where).parent                  # the folder of lbd-plugin.toml
        for p in _files_below(package):
            try:
                rel = p.relative_to(project).as_posix()
            except ValueError:
                rel = p.as_posix()
            if not _skipped(rel):
                out[rel] = p
        return out
    if found.source == "folder" and found.path_entry is not None:
        root = Path(found.path_entry)
        out = {}
        for p in _files_below(root):
            rel = p.relative_to(root).as_posix()
            if not _skipped(rel):
                out[rel] = p
        return out
    if found.source == "environment":
        import importlib.metadata as md

        try:
            dist = md.distribution(found.distribution)
        except md.PackageNotFoundError:
            return {}
        out = {}
        for pp in dist.files or ():
            rel = pp.as_posix()
            if _skipped(rel) or rel.endswith(".dist-info/RECORD"):
                continue
            p = Path(str(dist.locate_file(pp)))
            if p.is_file():
                out[rel] = p
        return out
    return None


def _hash(p: Path) -> str:
    try:
        return _sha256(p)
    except OSError:
        return "unreadable"


def _stat(p: Path) -> List[int]:
    """[size, modification time in ns]: a file whose stat is unchanged isn't hashed again."""
    try:
        s = p.stat()
        return [int(s.st_size), int(s.st_mtime_ns)]
    except OSError:
        return [-1, -1]


def checksums(found: Any, project: Optional[Path] = None) -> Optional[Dict[str, str]]:
    """sha256 of each of the plugin's files (`plugin_files`); None when it is never checked."""
    files = plugin_files(found, project)
    if files is None:
        return None
    return {rel: _hash(p) for rel, p in files.items()}


def stats(found: Any, project: Optional[Path] = None) -> Optional[Dict[str, List[int]]]:
    """Size and modification time of each of the plugin's files; None when it is never checked."""
    files = plugin_files(found, project)
    if files is None:
        return None
    return {rel: _stat(p) for rel, p in files.items()}


def changed_files(recorded: Dict[str, str], now: Dict[str, str]) -> List[str]:
    """The files changed, added or removed since `recorded`, sorted, each with what happened."""
    out = []
    for rel in sorted(set(recorded) | set(now)):
        if rel not in now:
            out.append(f"{rel} (removed)")
        elif rel not in recorded:
            out.append(f"{rel} (added)")
        elif recorded[rel] != now[rel]:
            out.append(f"{rel} (changed)")
    return out


# ---- state.json


def _empty_entry() -> Dict[str, Any]:
    return {"on": False, "source": None, "version": None, "sha256": None, "stat": None, "changed": None,
            "crashes": 0, "muted": False}


def _entry_problem(entry: Dict[str, Any]) -> Optional[str]:
    """What is wrong with an entry of state.json (a value of the wrong type), or None."""
    def texts(v: Any) -> bool:
        return isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())

    for key in ("on", "muted"):
        if key in entry and not isinstance(entry[key], bool):
            return f"'{key}' should be true or false, not {entry[key]!r}"
    for key in ("source", "version"):
        if entry.get(key) is not None and not isinstance(entry[key], str):
            return f"'{key}' should be text, not {entry[key]!r}"
    if entry.get("sha256") is not None and not texts(entry["sha256"]):
        return "'sha256' should be {file: checksum}"
    stat = entry.get("stat")
    if stat is not None and not (isinstance(stat, dict) and all(
            isinstance(k, str) and isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v)
            for k, v in stat.items())):
        return "'stat' should be {file: [size, time]}"
    changed = entry.get("changed")
    if changed is not None and not (isinstance(changed, list) and all(isinstance(c, str) for c in changed)):
        return "'changed' should be a list of files"
    previous = entry.get("previous")
    if previous is not None and not (isinstance(previous, dict) and isinstance(previous.get("version"), str)
                                     and isinstance(previous.get("on"), bool)
                                     and _entry_problem({k: previous.get(k) for k in ("sha256", "stat")}) is None):
        return "'previous' should be {version, on, sha256, stat}"
    leftovers = entry.get("leftovers")
    if leftovers is not None and not (isinstance(leftovers, list) and all(isinstance(v, str) for v in leftovers)):
        return "'leftovers' should be a list of versions"
    crashes = entry.get("crashes", 0)
    if type(crashes) is not int or crashes < 0:
        return f"'crashes' should be a count, not {crashes!r}"
    return None


class StateFile:
    """`<local data>/plugins/state.json`: per plugin id `on`, `source`, `version`, `sha256` (of
    its files when turned on), `changed` (the files that turned it off), `crashes`, `muted`,
    `previous` (during an update: the older version kept, `{version, on, sha256, stat}`),
    `leftovers` (versions whose folder couldn't be removed: never used, removed again at the next
    start); and `added_folders`, the development folders added in the viewer.

    A missing file: every plugin off. A broken file: every plugin off, said in `problem`; it is
    kept as `state.broken.json` before the first change is written over it."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.problem: Optional[str] = None
        self._data = self._load()

    def _load(self) -> Dict[str, Any]:
        data, problem = _read_json(self.path)
        if problem is None and data is not None and not self._valid(data):
            problem = f"{self.path} isn't a plugin state LBD knows (state {STATE_VERSION})"
        if problem is not None:
            self.problem = problem + "; every plugin is off until turned on again"
            return {"lbd_plugin_state": STATE_VERSION, "plugins": {}, "added_folders": [], "_broken": True}
        if data is None:
            return {"lbd_plugin_state": STATE_VERSION, "plugins": {}, "added_folders": []}
        problems = []
        for pid, entry in list(data["plugins"].items()):
            wrong = _entry_problem(entry)
            if wrong is not None:                  # that plugin off (its crash count and mute forgotten)
                problems.append(f"the entry of {pid} ({wrong})")
                data["plugins"][pid] = _empty_entry()
            for k, v in _empty_entry().items():
                data["plugins"][pid].setdefault(k, v)
        folders = data.setdefault("added_folders", [])
        if not all(isinstance(f, str) for f in folders):
            problems.append("'added_folders' (only text is kept)")
            data["added_folders"] = [f for f in folders if isinstance(f, str)]
        if problems:
            data["_broken"] = True                 # the file as it was kept as state.broken.json on the next save
            self.problem = (f"{self.path} has values LBD can't use: {'; '.join(problems)}; those were set aside "
                            f"(such a plugin is off until turned on again; the file as it was is kept as "
                            f"state.broken.json when LBD next saves the plugins' state)")
        return data

    @staticmethod
    def _valid(data: Any) -> bool:
        return (isinstance(data, dict) and data.get("lbd_plugin_state") == STATE_VERSION
                and isinstance(data.get("plugins"), dict)
                and all(isinstance(v, dict) for v in data["plugins"].values())
                and isinstance(data.get("added_folders", []), list))

    def _save(self) -> None:
        if self._data.get("_broken") and self.path.exists():
            kept = self.path.with_name("state.broken.json")
            try:
                os.replace(self.path, kept)
            except OSError as e:                   # never written over before it is kept
                raise PluginRefused(f"couldn't keep {self.path} as {kept.name} ({e.strerror or e}) before saving the "
                                    f"plugins' state. Nothing was changed; make the folder writable and try again.",
                                    status=500, cause=lbd.io.THE_COMPUTER) from None
        self._data.pop("_broken", None)
        _write_json(self.path, self._data)

    def entry(self, plugin_id: str) -> Dict[str, Any]:
        """A copy of the plugin's entry (the defaults for a plugin never turned on)."""
        with self._lock:
            return copy.deepcopy(self._data["plugins"].get(plugin_id) or _empty_entry())

    def update(self, plugin_id: str, **changes: Any) -> Dict[str, Any]:
        """Change the plugin's entry and save the file; returns the new entry."""
        with self._lock:
            entry = self._data["plugins"].setdefault(plugin_id, _empty_entry())
            entry.update(changes)
            self._save()
            return copy.deepcopy(entry)

    def forget(self, plugin_id: str) -> None:
        with self._lock:
            if self._data["plugins"].pop(plugin_id, None) is not None:
                self._save()

    def is_on(self, plugin_id: str) -> bool:
        return bool(self.entry(plugin_id)["on"])

    def plugin_ids(self) -> List[str]:
        with self._lock:
            return sorted(self._data["plugins"])

    def turn_on(self, found: Any, project: Optional[Path] = None) -> Dict[str, Any]:
        """On, with where it comes from and the checksums (and sizes and times) of its files now.
        `project`: an added project folder (its files are checked too, `plugin_files`)."""
        sizes = stats(found, project)
        return self.update(found.id, on=True, source=found.source, version=found.version,
                           sha256=checksums(found, project), stat=sizes, changed=None)

    def turn_off(self, plugin_id: str) -> Dict[str, Any]:
        return self.update(plugin_id, on=False)

    def check_files(self, found: Any, project: Optional[Path] = None) -> List[str]:
        """For a plugin that is on: its files compared with those it was turned on with. Any
        change (another version, an edited, added or removed file) turns it off; the changed
        files are kept in `changed` and returned. Empty: nothing changed (or it is off, or a
        `--plugin-dev` plugin). A file whose size and time are those recorded isn't read again;
        only the others are hashed, and never while the state is locked."""
        entry = self.entry(found.id)
        if not entry["on"]:
            return []
        if entry["source"] not in (None, found.source):
            changed = [f"it comes from another place now ({found.source}; it was turned on from {entry['source']})"]
            self.update(found.id, on=False, changed=changed)
            return changed
        recorded = entry["sha256"]
        files = plugin_files(found, project)
        if recorded is None or files is None:
            return []
        known = entry.get("stat") or {}
        sizes = {rel: _stat(p) for rel, p in files.items()}
        now = {rel: (recorded[rel] if rel in recorded and known.get(rel) == sizes[rel] else _hash(p))
               for rel, p in files.items()}
        changed = changed_files(recorded, now)
        if entry["version"] not in (None, found.version):
            changed.insert(0, f"version {entry['version']} → {found.version}")
        with self._lock:
            if not self.entry(found.id)["on"]:
                return []                          # turned off meanwhile
            if changed:
                self.update(found.id, on=False, changed=changed)
            elif sizes != known:
                self.update(found.id, stat=sizes)   # touched, not changed: not hashed again next time
        return changed


    def record_crash(self, plugin_id: str) -> Dict[str, Any]:
        """One more crash (the plugin host counts them; a muted plugin's crashes still count)."""
        with self._lock:
            return self.update(plugin_id, crashes=int(self.entry(plugin_id)["crashes"]) + 1)

    def set_muted(self, plugin_id: str, muted: bool) -> Dict[str, Any]:
        """Don't ask again for this plugin (its crash question), or ask again."""
        return self.update(plugin_id, muted=bool(muted))

    # development folders added in the viewer

    def added_folders(self) -> List[str]:
        with self._lock:
            return list(self._data["added_folders"])

    def add_folder(self, folder: str) -> None:
        with self._lock:
            if folder not in self._data["added_folders"]:
                self._data["added_folders"].append(folder)
                self._save()

    def remove_folder(self, folder: str) -> None:
        with self._lock:
            if folder in self._data["added_folders"]:
                self._data["added_folders"].remove(folder)
                self._save()


# ---- a plugin's settings


class PluginSettings:
    """`<config>/plugins/<id>.json`: a plugin's settings, `{name: value}`, each checked against the
    manifest's `[settings.<name>]` (a JSON Schema with a default).

    Reading never refuses: a value that no longer fits (the plugin changed its settings) or a file
    that can't be read gives the default, said in `notes`; the file stays as it is until the next
    change is saved. Saving refuses a wrong value, naming the setting."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._lock = threading.RLock()

    def path(self, plugin_id: str) -> Path:
        return self.folder / f"{plugin_id}.json"

    def _stored(self, plugin_id: str) -> Tuple[Dict[str, Any], List[str]]:
        data, problem = _read_json(self.path(plugin_id))
        if problem is not None:
            return {}, [f"{problem}; the defaults are used until the settings are saved again"]
        if data is None:
            return {}, []
        if not isinstance(data, dict):
            return {}, [f"{self.path(plugin_id)} should hold an object of settings; the defaults are used "
                        "until the settings are saved again"]
        return data, []

    def read(self, manifest: Any) -> Dict[str, Any]:
        """{"values": every setting's value (stored, else its default), "notes": what was set
        aside and why}."""
        from lbd.plugins.schema import validate

        with self._lock:
            stored, notes = self._stored(manifest.id)
        values = manifest.default_settings()
        for key, value in stored.items():
            if key not in manifest.settings:
                notes.append(f"'{key}' is no longer a setting of {manifest.name}; it is left out")
                continue
            problems = validate(value, manifest.settings[key], key)
            if problems:
                notes.append(f"{'; '.join(problems)}; the default {values[key]!r} is used")
            else:
                values[key] = value
        return {"values": values, "notes": notes}

    def check(self, manifest: Any, values: Any) -> List[str]:
        """What is wrong with `values` (some of the plugin's settings) for its manifest."""
        from lbd.plugins.schema import validate

        if not isinstance(values, dict):
            return ["the settings should be an object {name: value}"]
        problems = []
        for key, value in values.items():
            if key not in manifest.settings:
                known = ", ".join(sorted(manifest.settings)) or "it has none"
                problems.append(f"'{key}' isn't a setting of {manifest.name} (its settings: {known})")
            else:
                problems += validate(value, manifest.settings[key], key)
        return problems

    def write(self, manifest: Any, values: Dict[str, Any]) -> Dict[str, Any]:
        """Save `values` (some or all of the plugin's settings; the others keep theirs). Refuses
        with every problem, each naming its setting; nothing is saved then."""
        problems = self.check(manifest, values)
        if problems:
            raise PluginRefused(f"{manifest.name}'s settings weren't saved: " + "; ".join(problems),
                                problems=problems)
        from lbd.plugins.schema import validate

        with self._lock:
            stored, _ = self._stored(manifest.id)
            kept = {k: v for k, v in stored.items()                # what was set before and still fits
                    if k in manifest.settings and not validate(v, manifest.settings[k], k)}
            kept.update(values)
            defaults = manifest.default_settings()
            # only values that differ from their default are written: a later version's new
            # default then applies to every setting the user never changed
            kept = {k: v for k, v in kept.items() if _json(v) != _json(defaults.get(k))}
            _write_json(self.path(manifest.id), kept)
        return self.read(manifest)

    def for_call(self, manifest: Any, kind: str) -> Dict[str, Any]:
        """The settings a call of `kind` gets: none for operations and analyses (05-A5)."""
        if kind in NO_SETTINGS_KINDS:
            return {}
        return self.read(manifest)["values"]


# ---- the plugins of this viewer


class Host(Protocol):
    """What the plugin host (`plugin_host.py`) gives the routes: a call in the plugin's own
    process, call numbers and Stop, and ending a plugin's processes (turned off, removed) or all
    of them (the viewer stops)."""

    def call(self, plugin_id: str, contribution: str, args: Dict[str, Any], arrays: Dict[str, Any],
             limit: Optional[float], on_progress: Optional[Callable[..., None]], **kw: Any) -> Any: ...

    def new_call_id(self) -> int: ...

    def running(self, call_id: int) -> Optional[str]: ...

    def stop(self, call_id: Any) -> Any: ...

    def end(self, plugin_id: str) -> Any: ...

    def close(self) -> Any: ...

    def load(self, plugin_id: str) -> Any: ...       # LBD's check call: its modules imported, nothing called


def _json(value: Any) -> str:
    """A value as JSON text, to compare values as JSON does (1 and True differ)."""
    return json.dumps(value, sort_keys=True)


def _version_key(version: str) -> Tuple[int, ...]:
    import re

    return tuple(int(n) for n in re.findall(r"\d+", version or ""))


def _inside(path: Path, folder: Path) -> bool:
    try:
        p, f = Path(path).resolve(), Path(folder).resolve()
    except OSError:
        return False
    return p == f or f in p.parents


class Plugins:
    """The plugins this viewer knows: found (never imported), listed, turned on and off, their
    settings, and the page's calls handed to the plugin host.

    - `config_dir`: the viewer's settings folder (`<config>/plugins/<id>.json` for settings); the
      plugin folder and `state.json` are in LBD's local data folder (`catalog_dir`).
    - `enabled`: False with `--no-plugins` (default: not `LBD_NO_PLUGINS=1`).
    - `dev_folders`: `--plugin-dev` folders: their plugins are on (for this run) and marked so.
    - `data_folders`: gives the folders of data (never searched for plugins).
    - `host_factory`: makes the plugin host on the first call (default: `plugin_host.PluginHost`).
    - `on_change(revision)`: called after a change the page should see (on, off, added, removed,
      settings saved, turned off because its files changed); the server tells every page by the
      long poll ("plugins_changed").
    - `environment`: look at the plugins installed in this Python (tests turn it off).
    """

    def __init__(self, config_dir: Path, *, enabled: Optional[bool] = None, dev_folders: Sequence[Path] = (),
                 data_folders: Callable[[], Iterable[Path]] = lambda: (),
                 host_factory: Optional[Callable[["Plugins"], Host]] = None,
                 on_change: Optional[Callable[[int], None]] = None, environment: bool = True):
        from .catalog import catalog_dir

        self.enabled = (not plugins_turned_off_by_env()) if enabled is None else bool(enabled)
        self.config_dir = Path(config_dir)
        self.folder = catalog_dir(self.config_dir) / "plugins"     # <local data>/plugins
        self.dev_folders = [Path(f).resolve() for f in dev_folders]
        self.data_folders = data_folders
        self.host_factory = host_factory
        self.on_change = on_change
        self.environment = environment
        self.settings = PluginSettings(self.config_dir / "plugins")
        self.revision = 0
        self._lock = threading.RLock()
        self._state: Optional[StateFile] = None
        self._found: Optional[List[Any]] = None
        self._found_with: List[Path] = []   # the data folders `_found` was looked for with
        self._dev_off: set = set()          # --plugin-dev plugins turned off for this run
        self._host: Optional[Host] = None
        self._logs: Any = None
        # the logs and Write Debug have their own lock: a page reading the Output panel never
        # waits while the plugins are being looked for (which holds `_lock`)
        self._log_lock = threading.RLock()
        self._debug: Optional[set] = None   # plugins whose Write Debug is on (settings group `plugins`)
        self._said: set = set()             # (id, version, what) already written this run (refused, development)
        self.on_end: List[Callable[[str], None]] = []   # also told when a plugin's processes end (its drawing workers)
        self.on_close: List[Callable[[], None]] = []    # also told when the viewer stops
        self._adding: Any = None            # plugin_install.Adding, made on the first file added (30f)
        self._going: set = set()            # plugins being removed: refused before their processes end
        self._add_lock = threading.Lock()   # one file added at a time
        # per plugin: its check call at turn-on, its folders added, updated and removed, one at a
        # time (`_lock` is held only while the state changes, never through a move or a delete)
        self._plugin_locks: Dict[str, threading.Lock] = {}

    @contextlib.contextmanager
    def _holding(self, plugin_ids: Iterable[str]):
        """The locks of these plugins, taken in id order (two adds of a pack never wait for each other)."""
        with self._lock:
            locks = [self._plugin_locks.setdefault(pid, threading.Lock()) for pid in sorted(set(plugin_ids))]
        with contextlib.ExitStack() as stack:
            for lock in locks:
                stack.enter_context(lock)
            yield

    def use_options(self, *, no_plugins: bool = False, dev_folders: Sequence[Path] = ()) -> None:
        """`lbd-view --no-plugins` and `--plugin-dev <folder>` (cli.py), before the first request."""
        with self._lock:
            self.enabled = self.enabled and not no_plugins
            self.dev_folders = [Path(f).resolve() for f in dev_folders]
            self._found = None

    @property
    def development(self) -> bool:
        """Started with `--plugin-dev` (some plugins are loaded for development)."""
        return bool(self.dev_folders)

    def plugin_dev_id(self, plugin_id: str) -> bool:
        """The plugin used for `plugin_id` was given with `--plugin-dev`: its log also goes to the
        terminal, with Debug and Trace. Never looks for plugins (False before they are found)."""
        if not self.dev_folders:
            return False
        with self._lock:
            found = self._used().get(plugin_id) if self._found is not None else None
        return found is not None and self.plugin_dev(found)

    # -- the plugins' logs (plugin_log.py, 1d)

    @property
    def logs(self) -> Any:
        """The plugins' logs (`plugin_log.PluginLogs`): in each plugin's folder; Debug and Trace
        written for a plugin whose Write Debug is on, or that was loaded with `--plugin-dev` (whose
        lines are also printed to the terminal)."""
        with self._log_lock:
            if self._logs is None:
                from .plugin_log import PluginLogs

                self._logs = PluginLogs(self.folder, development=self.plugin_dev_id, debug=self.debug_on)
            return self._logs

    def debug_on(self, plugin_id: str) -> bool:
        """Write Debug is on for the plugin (Debug and Trace lines written into its log)."""
        with self._log_lock:
            if self._debug is None:
                from .config import Config

                self._debug = set(Config(self.config_dir).plugin_settings()["debug"])
            return plugin_id in self._debug

    def set_debug(self, plugin_id: str, on: bool) -> List[str]:
        """Turn Write Debug on or off for the plugin (kept in the settings group `plugins`)."""
        from .config import Config

        with self._log_lock:
            ids = Config(self.config_dir).set_plugin_debug(plugin_id, on)
            self._debug = set(ids)
        return ids

    def _log(self, found: Any, level: str, text: str, *, viewer: bool = True, record: bool = False) -> None:
        """A line about a plugin in its own log, and (`viewer`) in LBD's log too; `record`: there as
        LBD's record (log.RECORD), read and counted once, in the plugin's log. When the plugin's log
        can't be written, LBD's line is written as LBD's own (`viewer` or not): never lost."""
        from . import log

        try:
            self.logs.lbd_line(found.id, found.version, None, level, text)
        except Exception as e:                   # noqa: BLE001 - its log can't be written: LBD's says it
            viewer, record = True, False
            text = f"{text} (its own log couldn't be written: {e})"
        if viewer:
            log.write(level, f"{found.name} {found.version}: {text}",
                      cause=lbd.io.A_PLUGIN if level != "Info" else None, record=found.id if record else None)

    def _log_found(self) -> None:
        """Once per run: the plugins refused (with the reason) and those loaded with --plugin-dev."""
        for f in self._found or []:
            if f.error:
                key = (f.id, f.version, f.error)
                if key not in self._said:
                    self._said.add(key)
                    self._log(f, "Warning", f"can't be used: {f.error}")
            elif self.plugin_dev(f):
                key = (f.id, f.version, "development")
                if key not in self._said:
                    self._said.add(key)
                    self._log(f, "Info", f"loaded for development (--plugin-dev) from {self._dev_folder_of(f) or f.where}")
                    from lbd.plugins.discovery import stale_copy

                    stale = stale_copy(f)
                    if stale:                       # its process would import that copy, not the source
                        self._log(f, "Warning", stale)

    # -- finding

    @property
    def state(self) -> StateFile:
        with self._lock:
            if self._state is None:
                self._state = StateFile(self.folder / "state.json")
                if self._state.problem:
                    from . import log

                    log.write("Warning", self._state.problem, cause=lbd.io.THE_COMPUTER)
            return self._state

    def _refuse_when_off(self) -> None:
        if not self.enabled:
            raise PluginRefused("plugins are turned off in this viewer (Start without plugins, --no-plugins, or "
                                f"{NO_PLUGINS_ENV}=1); start it again without that to use plugins", status=409)

    def found(self) -> List[Any]:
        """Every plugin found (`lbd.plugins.Found`), usable or not; found once, again after a
        plugin is added or removed or the data folders changed (a plugin project now in a data
        folder can't be used: its processes end). A plugin that is on and whose files changed is turned off
        (its files are checked outside the lock: a plugin with many files doesn't hold up the
        other requests)."""
        self._refuse_when_off()
        data = self._data_folders()
        with self._lock:
            fresh = self._found is None or data != self._found_with
            if fresh:
                was = self._used() if self._found is not None else {}
                self._found, self._found_with = self._discover(data), data
                now = self._used()
                used = list(now.values())
                gone = [pid for pid, f in was.items() if f.usable and not (pid in now and now[pid].usable)]
                # said before another request sees the plugins found: the Output panel's first read
                # (its cursor is by time) must not pass these lines by (plan 30d, 2c)
                self._log_found()
            found = list(self._found)
        if fresh:
            for pid in gone:                       # now in a data folder (one was added): its processes end
                self._end(pid)
            changed = [f for f in used if f.usable and self._check_files(f)]
            if changed:
                self._changed()
        return found

    def _check_files(self, found: Any) -> List[str]:
        """`StateFile.check_files` for the plugin (an added project folder's files too); a change
        turned it off and ended its processes: said in LBD's log."""
        if self.plugin_dev(found):
            return []
        changed = self.state.check_files(found, self._project_of(found))
        if changed:
            self._end(found.id)                    # its processes run the old files: ended, never used again
            from . import log

            log.write("Warning", f"{found.name} {found.version} was turned off: its files changed since it was "
                                 f"turned on ({', '.join(changed)}); turn it on again if the change is yours",
                      cause=lbd.io.A_PLUGIN)
        return changed

    def check_before_start(self, found: Any) -> None:
        """The plugin host asks before it starts a plugin's process: its files are checked again
        (a change since it was turned on turns it off: refused, 409)."""
        changed = self._check_files(found)
        if changed:
            self._changed()
            raise PluginRefused(f"{found.name} {found.version} was turned off: its files changed since it was turned "
                                f"on ({', '.join(changed)}). Turn it on again in Settings → Plugins if the change "
                                "is yours.", status=409, cause=lbd.io.A_PLUGIN)

        self._refuse_missing(found)

    def _refuse_missing(self, found: Any) -> None:
        """An added project folder whose listed packages aren't all there isn't turned on or started:
        refused with their names and what to do (one added by an older LBD, or a package added to its
        `pyproject.toml` since). A `--plugin-dev` one is its author's: it fails as Python says."""
        if found.source != "development" or not found.requires or self.plugin_dev(found):
            return
        from .plugin_install import missing_packages

        missing = missing_packages(found, lambda: self.adding.pins)
        if missing:
            raise PluginRefused(f"{found.name} {found.version} can't start: it needs {', '.join(missing)}, which "
                                f"{'is' if len(missing) == 1 else 'are'}n't installed for it. Press Remove… on its card "
                                "in Settings → Plugins, then add its folder again: LBD shows the packages and installs "
                                "them. Its settings stay.", status=409, cause=lbd.io.A_PLUGIN)

    def _project_of(self, found: Any) -> Optional[Path]:
        """The project folder of a plugin added with `POST /api/plugins/add` (its files are
        checked); None for any other (a --plugin-dev one is never checked)."""
        if self.plugin_dev(found):
            return None
        return self._dev_folder_of(found)

    def _data_folders(self) -> List[Path]:
        try:
            return [Path(p) for p in self.data_folders()]
        except Exception:  # noqa: BLE001 - settings that can't be read: no data folder to leave out
            return []

    def _data_folder_holding(self, folder: Path, data: Optional[List[Path]] = None) -> Optional[Path]:
        """The data folder `folder` is in (or is), or None."""
        return next((d for d in (self._data_folders() if data is None else data) if _inside(folder, d)), None)

    def _discover(self, data: List[Path]) -> List[Any]:
        from lbd.plugins.discovery import Found, discover

        folders, refused = [], []
        for f in self.dev_folders + [Path(f) for f in self.state.added_folders()]:
            holder = self._data_folder_holding(f, data)
            if holder is None:
                folders.append(f)
            else:                                  # a data folder can't bring code: listed, never read
                refused.append(Found(id=f.name, version="", source="development", where=f / "pyproject.toml",
                                     path_entry=None, distribution=f.name, found_by="pyproject.toml",
                                     error=_in_data_folder(f, holder)))
        out = refused + discover(environment=self.environment, plugin_folder=self.folder, dev_folders=folders,
                                 data_folders=data)
        from .plugin_install import packages_folder

        for found in out:                          # an added project folder: the packages LBD installed for it
            if found.source == "development" and found.usable and not self.plugin_dev(found):
                packages = packages_folder(self.folder) / found.id
                found.packages = packages if packages.is_dir() else None
        return out

    def _dev_folder_of(self, found: Any) -> Optional[Path]:
        if found.source != "development":
            return None
        folders = self.dev_folders + [Path(f) for f in self.state.added_folders()]
        return next((f for f in folders if _inside(found.where, f)), None)

    def plugin_dev(self, found: Any) -> bool:
        """Given with `--plugin-dev` (on for this run, marked "development")."""
        folder = self._dev_folder_of(found)
        return folder is not None and any(folder == Path(d) for d in self.dev_folders)

    def _used(self) -> Dict[str, Any]:
        """Per id the one used: the first place (development, plugin folder, environment); of
        several versions in the plugin folder the one turned on, else the newest usable; never a
        leftover (a version whose folder couldn't be removed) while another is there."""
        by_id: Dict[str, List[Any]] = {}
        for f in self._found or []:
            by_id.setdefault(f.id, []).append(f)
        out = {}
        for pid, group in by_id.items():
            source = group[0].source                     # discover() sorts the used place first
            here = [f for f in group if f.source == source]
            entry = self.state.entry(pid)
            on_version = entry["version"] if entry["on"] else None
            leftovers = set(entry.get("leftovers") or ()) if source == "folder" else set()
            here.sort(key=lambda f: (f.version not in leftovers, f.version == on_version, f.usable,
                                     _version_key(f.version)), reverse=True)
            out[pid] = here[0]
        return out

    def update_base(self, plugin_id: str) -> Optional[str]:
        """The version a plugin added from a file updates (plugin_install.UpdateBase): the one in
        LBD's plugin folder that was turned on (on now or when it was last on), or during an update
        not yet started the one that was on before it; else the newest usable one there that isn't
        a leftover; None when there is none (it is added, not updated)."""
        entry = self.state.entry(plugin_id)
        here = {f.version: f for f in self.found() if f.id == plugin_id and f.source == "folder"}
        leftovers = set(entry.get("leftovers") or ())
        if entry["version"] in here and entry["version"] not in leftovers:
            return entry["version"]
        previous = entry.get("previous")
        if previous and previous["version"] in here:
            return previous["version"]
        usable = [v for v, f in here.items() if f.usable and v not in leftovers]
        return max(usable, key=_version_key) if usable else None

    def _previous_of(self, plugin_id: str, version: str) -> Dict[str, Any]:
        """What an update keeps of the version it replaces (`previous`), to put it back as it was."""
        entry = self.state.entry(plugin_id)
        if entry["version"] == version:
            return {"version": version, "on": bool(entry["on"]), "sha256": entry["sha256"], "stat": entry["stat"]}
        previous = entry.get("previous")
        if previous and previous["version"] == version:
            return previous
        return {"version": version, "on": False, "sha256": None, "stat": None}

    def get(self, plugin_id: str) -> Any:
        """The plugin used for `plugin_id`; refused (404) if there is none."""
        self.found()
        with self._lock:
            found = self._used().get(plugin_id)
        if found is None:
            raise PluginRefused(f"there is no plugin {plugin_id!r} in this viewer", status=404)
        return found

    def is_on(self, found: Any) -> bool:
        if found.id in self._going:                  # being removed: no call or figure starts it again
            return False
        if self.plugin_dev(found):
            return found.usable and found.id not in self._dev_off
        return found.usable and self.state.is_on(found.id)

    def get_on(self, plugin_id: str) -> Any:
        """The plugin used for `plugin_id` when it is on; refused (409) when it is off. The plugin
        host finds plugins this way, so no code of a plugin that is off runs."""
        found = self.get(plugin_id)
        if found.id in self._going:
            raise PluginRefused(f"{found.name} {found.version} is being removed", status=409)
        if not self.is_on(found):
            why = f": {found.error}" if found.error else "; turn it on first (Settings → Plugins)"
            raise PluginRefused(f"{found.name} {found.version} is off{why}", status=409)
        return found

    # -- the list the page reads

    def listing(self) -> Dict[str, Any]:
        """`GET /api/plugins`: {"enabled", "revision", "plugins": [one per id]}."""
        if not self.enabled:
            return {"enabled": False, "revision": self.revision, "plugins": []}
        found = self.found()
        problems = [self.state.problem] if self.state.problem else []
        with self._lock:
            used = self._used()
            plugins = []
            for pid in sorted(used):
                f = used[pid]
                entry = self.state.entry(pid)
                plugins.append({
                    "id": pid, "name": f.name, "version": f.version, "source": f.source,
                    "plugin_dev": self.plugin_dev(f), "where": str(f.where), "found_by": f.found_by,
                    "usable": f.usable, "error": f.error, "on": self.is_on(f),
                    "changed": entry["changed"], "crashes": entry["crashes"], "muted": entry["muted"],
                    "metadata": dict(f.metadata),
                    "manifest": self._manifest_shown(f.manifest) if f.manifest is not None else None,
                    "others": [{"version": o.version, "source": o.source, "where": str(o.where), "error": o.error}
                               for o in found if o.id == pid and o is not f],
                })
            return {"enabled": True, "revision": self.revision, "plugins": plugins, "problems": problems}

    def parameters_now(self, manifest: Any, parameters: Any) -> Dict[str, Any]:
        """A contribution's parameters as its form shows them now: a choice with
        `x-lbd-choices-from` offers its own choices and the items of that setting (the plugin's
        values now; settings are read only for such a choice)."""
        from lbd.plugins.schema import with_setting_choices

        parameters = dict(parameters or {})
        if not any(isinstance(s, dict) and "x-lbd-choices-from" in s for s in parameters.values()):
            return parameters
        return with_setting_choices(parameters, self.settings.read(manifest)["values"], manifest.settings)

    def _manifest_shown(self, manifest: Any) -> Dict[str, Any]:
        """The manifest as the pages read it (`GET /api/plugins`), each contribution's parameters as
        `parameters_now` gives them (a changed setting makes a new revision, so the pages read it again)."""
        out = manifest.model_dump(mode="json")
        for kind, items in (out.get("contributions") or {}).items():
            for c in items if isinstance(items, list) else []:
                if isinstance(c, dict) and isinstance(c.get("parameters"), dict):
                    c["parameters"] = self.parameters_now(manifest, c["parameters"])
        return out

    def _changed(self) -> None:
        with self._lock:
            self.revision += 1
            revision = self.revision
        if self.on_change is not None:
            self.on_change(revision)

    # -- on and off

    def turn_on(self, plugin_id: str) -> Dict[str, Any]:
        with self._holding([plugin_id]):           # not while it is added, updated or removed
            found = self.get(plugin_id)
            if not found.usable:
                raise PluginRefused(f"{found.name} {found.version} can't be turned on: {found.error}", status=409)
            self._refuse_missing(found)
            if self.plugin_dev(found):
                self._dev_off.discard(plugin_id)
            else:
                previous = self.state.entry(plugin_id).get("previous")
                self.state.turn_on(found, self._project_of(found))
                if previous and found.source == "folder" and found.version != previous["version"]:
                    self._check_update(found, previous)
            self._log(found, "Info", f"turned on ({found.source}: {found.where})")
            self._changed()
            return {"on": True, "revision": self.revision}

    def _check_update(self, found: Any, previous: Dict[str, Any]) -> None:
        """An updated plugin turned on for the first time: LBD's check call starts its process and
        imports its modules (none of its functions is called). It works: the older version's folder
        is removed. It fails in the plugin itself (its import raises, its process crashes): the
        older version is put back as it was before the update (on, if it was), the newer one's
        folder removed, and the turn-on refused with the reason. A check that says nothing about
        the plugin (the computer busy, a time limit, a stop): the older version is put back as it
        was, the newer one stays added and off (turned on again, it is checked again)."""
        old = previous["version"]
        try:
            self.host.load(found.id)
        except Exception as e:                     # noqa: BLE001 - whatever stopped it, said; the older one back
            why = str(e).rstrip(".")
            self._end(found.id)
            definite = _plugins_own_failure(e)
            self.state.update(found.id, on=previous["on"], source="folder", version=old, sha256=previous.get("sha256"),
                              stat=previous.get("stat"), changed=None,
                              **({"previous": None} if definite else {}))
            left = self._remove_versions(found.id, keep=[old]) if definite else ""
            with self._lock:
                self._found = None
            if definite:
                back = f"{found.name} {old} is back{', on as before' if previous['on'] else ''}"
                self._log(found, "Warning", f"didn't start after the update ({why}); {back}"
                                            + (f"; {left}" if left else ""))
                self._changed()
                raise PluginRefused(f"{found.name} {found.version} didn't start: {why}. {back}; tell the plugin's "
                                    "author." + (f" {left}" if left else ""), status=409, cause=lbd.io.A_PLUGIN) from None
            if previous["on"]:
                kept = (f"{found.name} {old} is on as before; {found.version} stays added: to try it again, turn "
                        f"{found.name} off and on again")
            else:
                kept = f"{found.name} {old} is back; {found.version} stays added, off: try turning it on again"
            self._log(found, "Warning", f"its check after the update didn't finish ({why}); {kept}")
            self._changed()
            raise PluginRefused(f"{found.name} {found.version} didn't start: {why}. That doesn't say it can't work: "
                                f"{kept}.", status=409, cause=lbd.io.cause_of(e)) from None
        self.state.update(found.id, previous=None)
        left = self._remove_versions(found.id, keep=[found.version])
        self._log(found, "Info", f"started after the update from {old}; the older version's folder was removed"
                  + (f" ({left})" if left else ""))
        with self._lock:
            self._found = None

    def _remove_versions(self, plugin_id: str, keep: Sequence[str]) -> str:
        """Every version's folder of the plugin but those in `keep` removed; one that couldn't be
        (still open elsewhere) is kept in the state as a leftover: never used, removed again at
        LBD's next start (`tidy`). What couldn't be removed, in words ('' if all)."""
        left = self.adding.remove_versions(plugin_id, keep)
        self.state.update(plugin_id, leftovers=left or None)
        if not left:
            return ""
        return (f"the folder of {', '.join(left)} couldn't be removed (a file of it is still open); it isn't used, and "
                f"LBD removes it at its next start.")

    def turn_off(self, plugin_id: str) -> Dict[str, Any]:
        found = self.get(plugin_id)
        if self.plugin_dev(found):
            self._dev_off.add(plugin_id)
        else:
            self.state.turn_off(plugin_id)
        self._end(plugin_id)
        self._log(found, "Info", "turned off")
        self._changed()
        return {"on": False, "revision": self.revision}

    # -- adding and removing

    def add(self, path: str, packages: Optional[Dict[str, List[str]]] = None,
            sha256: Optional[str] = None) -> Dict[str, Any]:
        """Add a plugin from a folder: a plugin project (development), used where it is, its packages
        installed beside LBD's plugin folder; or from a wheel, a bundle (`.lbdplugin`) or a folder of
        wheels (plugin_install.py, 30f), into LBD's plugin folder. It is off until turned on.
        `packages` (per plugin id the packages the page showed) and, for a file, `sha256`, as
        `preview` gave them, needed: what is added is what was shown."""
        installing = self._install_source(path)
        if installing is not None:
            if packages is None or sha256 is None:
                raise PluginRefused(f"{installing.name} is added only after it was shown: read it first (Add a plugin → "
                                    "Read it), then Add", cause=lbd.io.YOUR_ACTION)
            return self._add_from_file(installing, packages, sha256)
        p, results = self._project_folder(path)
        folder = str(p.resolve())
        with self._add_lock, self._holding([f.id for f in results]):
            if self._added_already(p):
                raise PluginRefused(f"{folder} is added already", status=409)
            installed = self.adding.add_projects(results, packages)
            with self._lock:
                self.state.add_folder(folder)
                self._found = None
        for f in results:
            names = ", ".join(f"{q.name} {q.version}" for q in installed[f.id]) or "none"
            self._log(f, "Info", f"added from {folder} (development; packages installed for it: {names}; off until "
                                 "turned on)")
        self._changed()
        return {"added": [f.id for f in results], "revision": self.revision}

    # -- adding from a file (plan 30f: plugin_install.py)

    @property
    def adding(self) -> Any:
        """Adding plugins from files into LBD's plugin folder (plugin_install.Adding)."""
        with self._lock:
            if self._adding is None:
                from .plugin_install import Adding

                self._adding = Adding(self.folder)
            return self._adding

    def tidy(self) -> None:
        """At the viewer's start (cli.py, in the background): what an add cut short or a removal
        left in the staging and aside folders is deleted (`plugin_install.clear_staging`: only what
        is there now, never a preview started meanwhile), and the leftover versions of each plugin
        (folders that couldn't be removed) are removed again. What still can't be, stays for the
        next start, said in LBD's log."""
        if not self.enabled:
            return
        from . import log
        from .plugin_install import clear_staging, installed_versions

        left = clear_staging(self.folder)
        for plugin_id in self.state.plugin_ids():
            if self.state.entry(plugin_id).get("leftovers"):
                with self._holding([plugin_id]):
                    entry = self.state.entry(plugin_id)
                    used = {entry["version"], (entry.get("previous") or {}).get("version")}
                    keep = [v for v in installed_versions(self.folder, plugin_id)
                            if v in used or v not in (entry.get("leftovers") or ())]
                    if self._remove_versions(plugin_id, keep=keep):
                        left.append(str(self.folder / plugin_id))
                    with self._lock:
                        self._found = None
        left += self._clear_caches_left()
        if left:
            log.write("Warning", f"LBD couldn't delete what was left of plugins removed or added before: "
                      f"{', '.join(left)} (a file there is still open); it tries again at its next start.",
                      cause=lbd.io.THE_COMPUTER)

    def _clear_caches_left(self) -> List[str]:
        """What removed plugins left beside the plugin folder (review p35-install #5), deleted at
        the start: the aside folder when it is empty, the cache folder (`plugin-cache/<id>`) of a
        plugin that is no more (neither in the state nor found anywhere), and the per-call
        temporary folders (`plugin-cache/.temp/<id>/<pid>-<start>`) of processes that ended (never
        one of a process that runs), with the plugin's `.temp/<id>` when it was removed, and the
        packages of a project folder that is no more (`plugin-packages/<id>`). Only
        LBD's own folders: what is in them is a plugin's cache, made again when needed. What can't
        be deleted (a file still open) is returned, tried again at the next start."""
        import shutil

        from .plugin_install import aside_folder, packages_folder
        from .plugin_worker import _owner_runs

        try:
            aside_folder(self.folder).rmdir()          # only when empty (clear_staging emptied it)
        except OSError:
            pass
        cache = self.folder.parent / "plugin-cache"
        left: List[str] = []

        def delete(path: Path) -> None:
            try:
                shutil.rmtree(path)
            except OSError:
                left.append(str(path))

        packages = packages_folder(self.folder)
        with self._add_lock:                           # not those of one being added now
            known = set(self.state.plugin_ids()) | {f.id for f in self.found()}
            for child in sorted(packages.iterdir()) if packages.is_dir() else []:
                if child.name not in known:
                    delete(child)
        for child in sorted(cache.iterdir()) if cache.is_dir() else []:
            if child.is_dir() and not child.name.startswith(".") and child.name not in known:
                delete(child)
        temp = cache / ".temp"
        for plugin_temp in sorted(temp.iterdir()) if temp.is_dir() else []:
            if not plugin_temp.is_dir():
                continue
            for run in sorted(plugin_temp.iterdir()):
                if run.is_dir() and not _owner_runs(run.name):
                    delete(run)
            if plugin_temp.name not in known:
                try:
                    plugin_temp.rmdir()                # only when empty: a process of it may still run
                except OSError:
                    pass
        return left

    def tools_space(self) -> Dict[str, Any]:
        """`GET /api/plugins/tools`: {"path", "size"}: the folder of the tools for adding plugins
        (`<local data>/plugin-tools`: the Python `uv` downloads for the installed app, and `uv`'s
        cache of downloaded packages) and the bytes its files take (0 when it isn't there). It may
        be deleted: what a plugin needs is downloaded again (review p35-install #5)."""
        folder = self.folder.parent / "plugin-tools"
        size = 0
        for root, _dirs, files in os.walk(folder):          # links aren't followed
            for name in files:
                try:
                    size += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    continue                                 # gone meanwhile
        return {"path": str(folder), "size": size}

    def tidy_in_background(self) -> None:
        threading.Thread(target=self._tidy_quietly, name="lbd-plugins-tidy", daemon=True).start()

    def _tidy_quietly(self) -> None:
        try:
            self.tidy()
        except Exception:                          # noqa: BLE001 - a tidy-up that fails is said, never stops the viewer
            from . import log

            log.write("Warning", "LBD couldn't tidy up its plugin folder at its start; it tries again at its next "
                      "start.", cause=lbd.io.THE_COMPUTER)

    def _install_source(self, path: str) -> Optional[Path]:
        """`path` when it is a wheel, a bundle or a folder of wheels (not a project folder)."""
        self._refuse_when_off()
        from .plugin_install import BUNDLE, WHEEL, is_install_source

        p = Path(path)
        if not p.exists():
            raise PluginRefused(f"{path} doesn't exist; choose a plugin's file ({WHEEL}, {BUNDLE}) or its folder",
                                status=404)
        return p if is_install_source(p) else None

    def _add_from_file(self, path: Path, packages: Dict[str, List[str]], sha256: str) -> Dict[str, Any]:
        """Add the plugins of a file: each into `<id>/<version>/`, off until turned on. An update
        (a newer version than the one that is on, `update_base`) is used from now on; the older
        one's folder stays until the newer one has started (when it is turned on, `_check_update`),
        and comes back if it doesn't. Its settings stay. The file's plugins that could be added are
        added all together or none (each plugin's lock held while they are moved in and recorded);
        refused whole when none could be added."""
        from . import log
        from .plugin_install import aside_folder, remove_tree

        done: List[Any] = []

        def commit(ready: List[Any]) -> None:
            with self._holding([i.id for i in ready]):
                for item in ready:                 # looked at again now that nothing else changes it
                    now = self.update_base(item.id)
                    if now != item.update_from:
                        raise PluginRefused(f"{item.found.name} changed while {path.name} was added (it was "
                                            f"{item.update_from or 'not added'}, now {now or 'not added'}); nothing was "
                                            "added. Read the file again before adding it.", status=409,
                                            cause=lbd.io.YOUR_ACTION)
                self.adding.move_in_all(ready)
                with self._lock:
                    self._found = None
                found = self.found()
                used, bad = {}, []
                for item in ready:
                    f = next((f for f in found if f.id == item.id and f.source == "folder"
                              and f.version == item.found.version), None)
                    if f is None or not f.usable:
                        why = f.error if f is not None and f.error else "LBD didn't find it where it was put"
                        bad.append(f"{item.found.name} {item.found.version} wasn't added: {why}")
                    used[item.id] = f
                if bad:                            # none of them stays: the older versions as they were
                    for item in ready:
                        try:
                            remove_tree(self.adding.dest_of(item), aside_folder(self.folder))
                        except OSError as e:
                            log.write("Warning", f"{self.adding.dest_of(item)} (a plugin that wasn't added) couldn't be "
                                      f"removed ({e.strerror or e}); it isn't used. Remove it by hand.",
                                      cause=lbd.io.THE_COMPUTER)
                    with self._lock:
                        self._found = None
                    raise PluginRefused("Nothing was added: " + "; ".join(bad), status=409, cause=lbd.io.A_PLUGIN)
                for item in ready:
                    entry = self.state.entry(item.id)
                    if item.update_from is not None:
                        # the older version's folder stays until the newer one has started (`_check_update`,
                        # when it is turned on); off first, so no call starts the older one meanwhile
                        previous = self._previous_of(item.id, item.update_from)
                        self.state.update(item.id, on=False, version=None, sha256=None, stat=None, changed=None,
                                          previous=previous)
                        self._end(item.id)         # its process runs the old version
                        left = self._remove_versions(item.id, keep=[previous["version"], item.found.version])
                        if left:
                            self._log(used[item.id], "Warning", f"a version never started: {left}")
                    elif item.found.version in (entry.get("leftovers") or ()):     # put back in place of a leftover
                        self.state.update(item.id, leftovers=[v for v in entry["leftovers"]
                                                              if v != item.found.version] or None)
                    installed = ", ".join(f"{p.name} {p.version}" for p in item.packages) or "none"
                    how = f"updated from {item.update_from}" if item.update_from else "added"
                    self._log(used[item.id], "Info", f"{how} from {path} (packages installed into its folder: "
                                                     f"{installed}; off until turned on)")
                    done.append(item)
                with self._lock:
                    self._found = None

        with self._add_lock:                       # one file at a time
            _added, refused = self.adding.add(path, packages, sha256, base=self.update_base, commit=commit)
        for item in refused:
            log.write("Warning", f"{item.wheel.path.name} from {path}: {item.error}", cause=lbd.io.A_PLUGIN)
        if not done:
            raise PluginRefused("; ".join(i.error for i in refused) or f"{path.name} added nothing", status=409,
                                cause=lbd.io.A_PLUGIN)
        self._changed()
        return {"added": [i.id for i in done], "updated": {i.id: i.update_from for i in done if i.update_from},
                "refused": [{"id": i.id, "error": i.error} for i in refused], "revision": self.revision}

    def remove(self, plugin_id: str, settings: bool = False) -> Dict[str, Any]:
        """Remove a plugin: an added development folder is forgotten; a plugin in LBD's plugin
        folder is deleted from it (every version, its log with it; on Windows a file still open
        for a moment is waited for). Its settings (`<config>/plugins/<id>.json`) stay unless
        `settings` (Remove its settings too)."""
        result = self._remove(plugin_id)
        if settings:
            from .plugin_install import remove_tree

            path = self.settings.path(plugin_id)
            try:
                remove_tree(path) if path.is_dir() else path.unlink(missing_ok=True)
            except OSError as e:
                raise PluginRefused(f"the plugin was removed, but its settings file {path} couldn't be deleted "
                                    f"({e.strerror or e}); delete it by hand", status=500,
                                    cause=lbd.io.THE_COMPUTER) from None
        return {**result, "settings_removed": bool(settings)}

    def _remove(self, plugin_id: str) -> Dict[str, Any]:
        """The plugin's lock is held throughout (no check call, add or update of it meanwhile);
        `_lock` only while the state changes: its folder is moved aside (one step) without it, and
        deleted from there after everything else (a plugin with thousands of files holds up no
        other request)."""
        from .plugin_install import delete_aside, packages_folder

        with self._holding([plugin_id]):
            found = self.get(plugin_id)
            if self.plugin_dev(found):
                raise PluginRefused(f"{found.name} was given with --plugin-dev; start the viewer without it", status=409)
            if found.source == "environment":
                raise PluginRefused(f"{found.name} is installed in LBD's Python ({found.distribution}); remove it there "
                                    f"(pip uninstall {found.distribution})", status=409)
            with self._lock:
                self._going.add(plugin_id)         # no call or figure starts it again from now
            gone: List[Any] = []                   # (where it went, where it was) of each folder taken out
            try:
                self._end(plugin_id)
                self.logs.close(plugin_id)         # its log goes with it (and is open no more)
                if found.source == "development":
                    folder = self._dev_folder_of(found)
                    if folder is not None:
                        packages = packages_folder(self.folder)
                        for f in self.found():     # a project may hold several plugins: all go with it
                            if self._dev_folder_of(f) == folder and (packages / f.id).exists():
                                gone.append((self._move_folder_aside(f, packages), packages / f.id))
                        with self._lock:
                            self.state.remove_folder(str(folder))
                else:
                    gone.append((self._move_folder_aside(found), self.folder / plugin_id))
                with self._lock:
                    self.state.forget(plugin_id)
                    self._found = None
            finally:
                with self._lock:
                    self._going.discard(plugin_id)
        self.logs.remove(plugin_id)
        for where, was in gone:
            delete_aside(where, was)
        from . import log

        log.write("Info", f"{found.name} {found.version}: removed ({found.source}: {found.where})")
        self._changed()
        return {"removed": plugin_id, "revision": self.revision}

    def _move_folder_aside(self, found: Any, root: Optional[Path] = None) -> Optional[Path]:
        """Take `<root>/<id>` out of `root`, LBD's plugin folder (the default) or its folder of packages
        (`plugin_install.move_aside`): only a folder right inside it (an id like `..` never reaches
        anything else). Where it went; None when it was gone already."""
        root = root or self.folder
        target = root / found.id
        try:
            inside = target.resolve().parent == root.resolve() and found.id not in ("", ".", "..")
        except OSError:
            inside = False
        if not inside:
            raise PluginRefused(f"{found.name} wasn't removed: {target} isn't a folder in LBD's plugin folder "
                                f"{root}. Nothing was deleted; remove the plugin's folder by hand.",
                                status=409, cause=lbd.io.A_PLUGIN)
        from .plugin_install import aside_folder, move_aside

        try:                                       # moved out whole first (waited for while a file is open)
            return move_aside(target, aside_folder(self.folder))
        except OSError as e:
            raise PluginRefused(f"{found.name} wasn't removed ({e.strerror or e}): a file of it is still open, in "
                                "another program or a process of the plugin that hasn't ended. Nothing of it was "
                                "deleted; close that program and try again.", status=500,
                                cause=lbd.io.THE_COMPUTER) from None

    # -- Save as file (plan 35 §19a.3)

    def save_blocked(self, found: Any) -> Optional[str]:
        """Why the plugin can't be saved as a file here (None: it can): only a plugin added into
        LBD's plugin folder is an installed package LBD can save whole."""
        if self.plugin_dev(found) or found.source == "development":
            return (f"{found.name} is used from its project folder (development); make its file there "
                    "(uv build makes its wheel)")
        if found.source == "environment":
            return f"{found.name} is installed in LBD's Python ({found.distribution}), not added to LBD; share it from where you got it"
        return None

    def save_name(self, plugin_id: str) -> str:
        """The file name Save as file… proposes: `<id>-<version>.lbdplugin`."""
        from .plugin_install import BUNDLE

        found = self.get(plugin_id)
        return f"{found.id}-{found.version}{BUNDLE}"

    def save_as_file(self, plugin_id: str, target: Path) -> Dict[str, Any]:
        """Save the plugin as it is installed into a bundle at `target` (`plugin_install.write_bundle`):
        what Add a plugin… adds elsewhere, offline. Refused (with what to do) for a plugin that
        isn't in LBD's plugin folder, a name that isn't a `.lbdplugin` file, or a file that can't
        be written. {"path", "wheels", "size"}."""
        from .plugin_install import BUNDLE, write_bundle

        target = Path(target)
        with self._holding([plugin_id]):           # not while it is updated or removed
            found = self.get(plugin_id)
            blocked = self.save_blocked(found)
            if blocked:
                raise PluginRefused(f"{found.name} can't be saved as a file: {blocked}.", status=409)
            if target.suffix.lower() != BUNDLE:
                raise PluginRefused(f"{target.name} isn't a plugin file's name: it must end in {BUNDLE}, which Add a "
                                    "plugin… reads. Nothing was saved; choose a name ending in it.")
            try:
                wheels = write_bundle(Path(found.path_entry), target)
            except OSError as e:
                raise PluginRefused(f"{found.name} wasn't saved to {target} ({e.strerror or e}); nothing was written "
                                    "there. Choose a folder you can write to, with room on its disk.", status=500,
                                    cause=lbd.io.THE_COMPUTER) from None
        self._log(found, "Info", f"saved as a file: {target} ({', '.join(wheels)})")
        return {"path": str(target), "wheels": wheels, "size": target.stat().st_size}

    # -- settings

    def get_settings(self, plugin_id: str) -> Dict[str, Any]:
        found = self.get(plugin_id)
        if found.manifest is None:
            raise PluginRefused(f"{found.name} has no settings LBD can read: {found.error}", status=409)
        return {**self.settings.read(found.manifest), "schema": found.manifest.settings}

    def put_settings(self, plugin_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
        found = self.get(plugin_id)
        if found.manifest is None:
            raise PluginRefused(f"{found.name} has no settings LBD can read: {found.error}", status=409)
        written = self.settings.write(found.manifest, values)
        self._changed()                           # every page's form and parts read them again
        return {**written, "schema": found.manifest.settings}

    # -- calls

    @property
    def host(self) -> Host:
        with self._lock:
            if self._host is None:
                if self.host_factory is not None:
                    self._host = self.host_factory(self)
                else:
                    from .plugin_host import PluginHost      # plan 30, 1b

                    self._host = PluginHost(self)
            return self._host

    def parameters(self, found: Any, contribution: Any, args: Any) -> Dict[str, Any]:
        """The call's parameters checked against the contribution's (JSON Schema): unknown ones and
        wrong values refused, naming each; a parameter not given gets its default
        (`lbd.plugins.calling.check_parameters`: the same rule `lbd.plugins.testing` applies)."""
        from lbd.plugins.calling import check_parameters, who

        if not isinstance(args, dict):
            raise PluginRefused("a call's parameters should be an object {name: value}")
        params = getattr(contribution, "parameters", None) or {}
        chosen = any(isinstance(s, dict) and "x-lbd-choices-from" in s for s in params.values())
        out, problems = check_parameters(contribution, args, *((self.settings.read(found.manifest)["values"],
                                                                 found.manifest.settings) if chosen else ()))
        if problems:
            raise PluginRefused(f"{who(found.name, found.version, contribution.title)} wasn't called: "
                                + "; ".join(problems), problems=problems)
        return out

    def call(self, plugin_id: str, kind: str, name: str, args: Any, call_id: Optional[int] = None,
             on_progress: Optional[Callable[..., None]] = None, *, given: Optional[Dict[str, Any]] = None,
             writable: Sequence[str] = (), where: Optional[str] = None, protect: Sequence[str] = (),
             summaries: bool = True) -> Any:
        """A page's call of a plugin's contribution (`POST /api/plugins/{id}/call`): checked here,
        run by the plugin host in the plugin's own process. The host gets the contribution as
        `"<kind>/<name>"` and the args `{"parameters": …, "settings": …}` (no settings for
        operations and analyses). `call_id`: a number `new_call_id` gave, so the page can Stop
        the call (`stop`); `on_progress` hears its progress (plugin_jobs.py: a job in Jobs). What the host raises (a plugin's failure, a time limit) goes on to the
        server's answer unchanged.

        LBD's own part of a call (plan 30e, 3e): `given`, what LBD hands the function besides its
        parameters (an exporter's target and data: never checked against the parameters, never
        from the page); `writable`, paths the call may write although they are in a data folder
        (an exporter's temporary file); `protect`, files and folders it may only read (review 30e #7);
        `where`, the file it is about (the plugin's log); `summaries` False, a call a plugin's screen made
        (ctx.save_summary refused, review 2 #8)."""
        from lbd.plugins.manifest import Contributions

        found = self.get_on(plugin_id)
        if kind not in Contributions.model_fields:
            raise PluginRefused(f"{kind!r} isn't a kind of contribution (the kinds: "
                                f"{', '.join(Contributions.model_fields)})")
        try:
            contribution = found.manifest.contribution(kind, name)
        except KeyError:
            raise PluginRefused(f"{found.name} has no {kind} named {name!r}", status=404) from None
        if getattr(contribution, "function", None) is None:
            raise PluginRefused(f"{found.name}'s {contribution.title} isn't a function to call")
        seed = None
        if getattr(contribution, "random", False) and isinstance(args, dict) and "seed" in args \
                and "seed" not in (getattr(contribution, "parameters", None) or {}):
            args = dict(args)                      # `random = true`: the seed asked for (plan 30e, 3e), not a parameter
            seed = args.pop("seed")
        parameters = self.parameters(found, contribution, args)
        from .plugin_host import DEFAULT, CallRefused     # the kind's time limit: plugin_host.LIMITS, or `seconds`
        try:
            extra: Dict[str, Any] = {"call_id": call_id} if call_id is not None else {}
            if writable:
                extra["writable"] = list(writable)
            from .plugin_jobs import given_files       # the files it is given: read-only for it (review 30e #7)

            protect = [*protect, *given_files(contribution, args)]
            if protect:
                extra["protect"] = list(protect)
            if where:
                extra["where"] = where
            if seed is not None:
                extra["seed"] = seed
            if not summaries:                          # a screen's call: ctx.save_summary refused (review 2 #8)
                extra["summaries"] = False
            return self.host.call(plugin_id, f"{kind}/{name}",
                                  {"parameters": parameters, "settings": self.settings.for_call(found.manifest, kind)},
                                  dict(given or {}), DEFAULT, on_progress, **extra)
        except CallRefused as e:
            raise PluginRefused(str(e), status=409) from None

    def new_call_id(self) -> int:
        """A call number for `call(..., call_id=)`, given before the call so the page can Stop it."""
        self._refuse_when_off()
        return self.host.new_call_id()

    def stop(self, plugin_id: str, call_id: int) -> Dict[str, Any]:
        """Stop the plugin's running call `call_id` (its cancel flag now; its process ended if it
        goes on for 5 s). Refused (404) when no such call of this plugin runs: it had ended."""
        found = self.get(plugin_id)
        host = self.host
        if host.running(call_id) != found.id or not host.stop(call_id):
            raise PluginRefused(f"no call {call_id} of {found.name} is running (it has ended, or never started); "
                                f"there is nothing to stop", status=404)
        return {"stopping": call_id}

    # -- Settings → Plugins (plan 30d, 2b): a folder looked at before it is added, Check, the crash
    #    question asked again, Start without plugins

    def _project_folder(self, path: str) -> Tuple[Path, List[Any]]:
        """A plugin project folder given to add (or to look at before adding): checked, and its
        plugins read from their manifests. No code of the folder runs."""
        self._refuse_when_off()
        p = Path(path)
        if not p.exists():
            raise PluginRefused(f"{path} doesn't exist; choose a plugin's project folder", status=404)
        if not p.is_dir():
            raise PluginRefused(f"{p.name} isn't a plugin: add a wheel (.whl), a plugin bundle (.lbdplugin), a "
                                "folder of them, or a plugin's project folder (the folder with its pyproject.toml)")
        holder = self._data_folder_holding(p)
        if holder is not None:
            raise PluginRefused(_in_data_folder(p, holder))
        from lbd.plugins.discovery import in_development_folder

        results = in_development_folder(p)
        if len(results) == 1 and results[0].manifest is None and results[0].error:
            raise PluginRefused(results[0].error)
        return p, results

    def _added_already(self, p: Path) -> bool:
        return (any(_inside(p, d) and _inside(d, p) for d in self.dev_folders)
                or str(p.resolve()) in self.state.added_folders())

    def preview(self, path: str, token: Optional[str] = None) -> Dict[str, Any]:
        """What adding the folder would add (`POST /api/plugins/preview`), read from its manifests
        before anything is added or run (the user's choice B1/B2): its plugins with what they add
        and declare, the packages each needs (`packages`, `download`) and why one can't be added
        (`error`). Refused as `add` refuses. A wheel, a bundle or a folder of wheels (30f): also the
        version it updates (`update_from`). `token`: the page's name for this reading (its Stop,
        `stop_preview`)."""
        installing = self._install_source(path)
        if installing is not None:
            shown = self.adding.preview(installing, token, base=self.update_base)
            return {"folder": str(installing.resolve()), **shown}
        p, results = self._project_folder(path)
        if self._added_already(p):
            raise PluginRefused(f"{p.resolve()} is added already", status=409)
        return {"folder": str(p.resolve()), "kind": "project", "plugins": self.adding.preview_projects(results, token)}

    def stop_preview(self, token: str) -> Dict[str, Any]:
        """The Add dialog's Stop while that page reads a file: that preview ends (its `uv` too) and
        answers that it was stopped; another page's preview goes on. {"stopped": 1 if it ran, else 0}."""
        self._refuse_when_off()
        return {"stopped": self.adding.stop_preview(token)}

    def check(self, plugin_id: str) -> Dict[str, Any]:
        """Check (Settings → Plugins): the plugins are looked for again, so the plugin's manifest,
        its plugin API, `requires_lbd` and its Python are read and checked afresh (a plugin that is
        on and whose files changed is turned off, as at any look). `problems`: what is wrong."""
        self._refuse_when_off()
        with self._lock:
            self._found = None
        found = self.get(plugin_id)
        self._changed()                            # every page reads the plugin as it is now
        return {"plugin": plugin_id, "name": found.name, "version": found.version, "usable": found.usable,
                "problems": [found.error] if found.error else [], "on": self.is_on(found),
                "changed": self.state.entry(plugin_id)["changed"], "revision": self.revision}

    def set_muted(self, plugin_id: str, muted: bool) -> Dict[str, Any]:
        """The crash question's Don't ask again for this plugin, set or undone (Settings → Plugins)."""
        found = self.get(plugin_id)
        self.state.set_muted(plugin_id, muted)
        self._log(found, "Info", "crashes: not asked about (Don't ask again)" if muted else "crashes: asked about again",
                  viewer=False)
        self._changed()
        return {"muted": bool(muted), "revision": self.revision}

    def start_without(self) -> Dict[str, Any]:
        """Start without plugins (Settings → Plugins, ☰ → Plugins): from now until the viewer stops,
        as `lbd-view --no-plugins`: none is looked for, listed or run, and every plugin's process
        (its drawing workers too) ends. Which plugins are on is kept: the next start loads them as
        before. (`LBD_NO_PLUGINS` isn't set here: no process the viewer starts loads a plugin but
        through these plugins, which now refuse.)"""
        with self._lock:
            if not self.enabled:
                return {"enabled": False, "revision": self.revision}
            self.enabled = False
            host, self._host = self._host, None
            self._found = None
        if host is not None:
            with contextlib.suppress(Exception):
                host.close()
        from . import log

        log.write("Info", "plugins turned off until the viewer is started again (Start without plugins)")
        self._changed()
        return {"enabled": False, "revision": self.revision}

    def _end(self, plugin_id: str) -> None:
        """End the plugin's processes (turned off, removed): the host checks no more than that."""
        with self._lock:
            host = self._host
        if host is not None:
            host.end(plugin_id)
        for end in list(self.on_end):
            end(plugin_id)

    def close(self) -> None:
        """The viewer stops: every plugin's process ends."""
        with self._lock:
            host = self._host
        if host is not None:
            with contextlib.suppress(Exception):
                host.close()
        for close in list(self.on_close):
            with contextlib.suppress(Exception):
                close()
        if self._logs is not None:
            self._logs.close()


def _plugins_own_failure(e: BaseException) -> bool:
    """LBD's check call of an update failed in the plugin itself: importing its code raised, or its
    process crashed while it ran (plugin_host: `PluginCrashed`, or `PluginFailure` for its own
    error, fault, load or answer). Not the computer being busy or slow (`PluginStartFailed`, the
    import's time limit `PluginLoadTimeout`), a stop (`PluginStopped`, `PluginBusy`) or a refusal
    of LBD's: those say nothing about the plugin."""
    from .plugin_host import PluginCrashed, PluginFailure

    if isinstance(e, PluginCrashed):
        return True
    return type(e) is PluginFailure and e.kind in ("load", "error", "fault", "result")


def _in_data_folder(folder: Path, data_folder: Path) -> str:
    """Why a plugin project in a data folder isn't loaded (data can't bring code)."""
    return (f"{folder} is in the data folder {data_folder}: LBD never loads a plugin from a data folder. Move the "
            f"plugin's project out of your data folders, then add it from there.")


def result_json(result: Any) -> Any:

    """What a call gave, as JSON values: a dataclass (the host's `Result`) as its fields, a
    mapping or list as it is (the server makes numbers and arrays JSON)."""
    import dataclasses

    if dataclasses.is_dataclass(result) and not isinstance(result, type):
        return {f.name: result_json(getattr(result, f.name)) for f in dataclasses.fields(result)}
    if isinstance(result, dict):
        return {str(k): result_json(v) for k, v in result.items()}
    if isinstance(result, (list, tuple)):
        return [result_json(v) for v in result]
    return result
