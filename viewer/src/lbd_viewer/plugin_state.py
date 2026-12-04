"""The viewer's plugins: which are added, which are on, their settings, and the calls the page makes.

Plan 30 (30c, step 1c). What lives where (per computer, never synced):

- `<local data>/plugins/state.json` (`StateFile`): per plugin id whether it is **on** (every plugin
  is **off until turned on**), where it comes from, the sha256 of its files when it was turned on
  (a changed file turns it off, with the list of changed files), its crash count and whether its
  crash question is muted; and the development folders added with `POST /api/plugins/add`.
- `<config>/plugins/<id>.json` (`PluginSettings`): the plugin's settings, checked against its
  manifest's `[settings]`. Operations and analyses never get settings: anything that changes a
  result is a parameter, recorded with the result.
- `Plugins`: what the routes use. It finds plugins with `lbd.plugins.discover` (entry points, LBD's
  plugin folder, development folders; **never data folders**), lists them with their manifests and
  states, turns them on and off, and hands a page's call to the plugin host (`plugin_host.py`, which
  runs plugin code in the plugin's own process; plugin code never runs in the viewer's server).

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
# a call's time limit by kind (seconds; None: no limit, long work reports progress instead)
DEFAULT_LIMITS = {"operations": 10.0, "analyses": 30.0, "plot_types": 60.0}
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


def plugin_files(found: Any) -> Optional[Dict[str, Path]]:
    """The files of an installed plugin by their names (with `/`), or None for a development
    plugin (its files change while it is written: never checked).

    - LBD's plugin folder: everything in `<id>/<version>/`;
    - the Python environment: the files its package lists (RECORD).
    Python's own cache files (`__pycache__`, `.pyc`) are left out: they change when it runs.
    """
    if found.source == "folder" and found.path_entry is not None:
        root = Path(found.path_entry)
        out = {}
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root).as_posix()
            if p.is_file() and not _skipped(rel):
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


def checksums(found: Any) -> Optional[Dict[str, str]]:
    """sha256 of each of the plugin's files (`plugin_files`); None for a development plugin."""
    files = plugin_files(found)
    if files is None:
        return None
    out = {}
    for rel, p in files.items():
        try:
            out[rel] = _sha256(p)
        except OSError:
            out[rel] = "unreadable"
    return out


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
    return {"on": False, "source": None, "version": None, "sha256": None, "changed": None,
            "crashes": 0, "muted": False}


class StateFile:
    """`<local data>/plugins/state.json`: per plugin id `on`, `source`, `version`, `sha256` (of
    its files when turned on), `changed` (the files that turned it off), `crashes`, `muted`; and
    `added_folders`, the development folders added in the viewer.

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
        for entry in data["plugins"].values():
            for k, v in _empty_entry().items():
                entry.setdefault(k, v)
        data.setdefault("added_folders", [])
        return data

    @staticmethod
    def _valid(data: Any) -> bool:
        return (isinstance(data, dict) and data.get("lbd_plugin_state") == STATE_VERSION
                and isinstance(data.get("plugins"), dict)
                and all(isinstance(v, dict) for v in data["plugins"].values())
                and isinstance(data.get("added_folders", []), list))

    def _save(self) -> None:
        if self._data.pop("_broken", False) and self.path.exists():
            with contextlib.suppress(OSError):
                os.replace(self.path, self.path.with_name("state.broken.json"))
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

    def turn_on(self, found: Any) -> Dict[str, Any]:
        """On, with where it comes from and the checksums of its files now."""
        return self.update(found.id, on=True, source=found.source, version=found.version,
                           sha256=checksums(found), changed=None)

    def turn_off(self, plugin_id: str) -> Dict[str, Any]:
        return self.update(plugin_id, on=False)

    def check_files(self, found: Any) -> List[str]:
        """For a plugin that is on: its files compared with those it was turned on with. Any
        change (another version, an edited, added or removed file) turns it off; the changed
        files are kept in `changed` and returned. Empty: nothing changed (or it is off, or a
        development plugin)."""
        with self._lock:
            entry = self.entry(found.id)
            if not entry["on"]:
                return []
            recorded = entry["sha256"]
            now = checksums(found)
            if recorded is None or now is None:
                return []
            changed = changed_files(recorded, now)
            if entry["version"] not in (None, found.version):
                changed.insert(0, f"version {entry['version']} → {found.version}")
            if changed:
                self.update(found.id, on=False, changed=changed)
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
        with self._lock:
            now = self.read(manifest)["values"]
            now.update(values)
            _write_json(self.path(manifest.id), now)
        return self.read(manifest)

    def for_call(self, manifest: Any, kind: str) -> Dict[str, Any]:
        """The settings a call of `kind` gets: none for operations and analyses (05-A5)."""
        if kind in NO_SETTINGS_KINDS:
            return {}
        return self.read(manifest)["values"]
