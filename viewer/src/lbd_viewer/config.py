"""Viewer settings (folders, default preset) and access to the shared style presets.

Storage (platformdirs user config dir, override with LBD_CONFIG_DIR):
    settings.json              folder list, default preset name
    styles/<name>.lbd.json     style presets, shared with Python (lbd.plot)
Styles themselves (schema, presets, resolution) live in lbd.plot.
"""

from __future__ import annotations

import contextlib
import copy
import json
import math
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import lbd.io
from lbd import LBDFileError, _durable
from lbd.plot.presets import BUILTIN_PRESETS, PresetStore, config_dir
from lbd.plot.style import QuantityStyle, Style, StyleError, deep_merge, from_dict, validate

__all__ = ["Config", "ConfigError", "Style", "QuantityStyle", "StyleError", "deep_merge", "BUILTIN_PRESETS",
           "from_dict", "validate", "config_dir"]


# Where files opened from Explorer / Finder (double-click) appear: in the viewer page that is
# already open, or each in a new browser tab.
OPEN_FILES_IN = ("viewer", "browser-tab")
# The workspace a data file opens in when it comes from Explorer / Finder.
OPEN_DATA_IN = ("explore", "figure")
THEMES = ("system", "light", "dark")      # the viewer's colours; "system" follows the OS setting; default light
# The Library (library.py): read each data file's header for the list (off: names, sizes and
# file dates only; for cloud storage, where opening a file downloads it), whether the notice
# about that was seen, and the list's columns. Previews (plan 8c, previews.py): drawn for every
# file in the background ("all"), for the selected file and the rows near it ("nearby"), or only
# when asked ("off"); "all" needs read_headers (it reads every file). The list shows rows
# ("list") or pictures ("pictures").
LIBRARY_COLUMNS = ("name", "date", "sweep", "values", "folder", "size", "file", "modified",
                   "star", "project", "users", "tags", "comment", "copies")
FOLDER_KINDS = ("local", "synced", "online")   # where an open folder is kept (folders.py)
PREVIEW_MODES = ("all", "nearby", "off")
DATA_FILE_EDITS = ("in_place", "copy_and_swap")   # how finished data files are changed (files.edit_data_file)
LIST_VIEWS = ("list", "pictures")
# The Files sidebar of Explore and Figure: which lists it offers. "library": the Library's list
# with the browser tab's filters (always offered); "folders": the folder tree (in Figure with
# images and style files); "starred": the starred files; "recent": the files opened lately.
SIDEBAR_SCOPES = ("library", "folders", "starred", "recent")
# How the sidebar shows a file: one line (the main field and a small one on the right), two lines
# (the second one with the chosen fields), or columns (a small Library list that can be sorted).
# The main field is the title or the file name; the fields are Library columns other than Name.
SIDEBAR_LAYOUTS = ("one", "two", "columns")
SIDEBAR_MAIN = ("title", "file")
SIDEBAR_FIELDS = tuple(c for c in LIBRARY_COLUMNS if c != "name")
# `file_beside`: the list shows a row's file name in grey after its title where the two differ
# (and the File name column is off), plan 28 item 9.
LIBRARY_DEFAULTS: Dict[str, Any] = {"read_headers": True, "notice_seen": False, "columns": ["name", "date", "sweep"],
                                    "column_widths": {}, "file_beside": True,
                                    "previews": "all", "list_view": "list", "sidebar_scopes": ["library"],
                                    "sidebar_layout": "two", "sidebar_main": "title",
                                    "sidebar_fields": ["date", "sweep", "project", "tags"],
                                    "date_zone": "local", "card_main": "title", "card_fields": ["date"],
                                    "data_file_edits": "in_place"}
# Memory for data (plan 6d, memory.py): what to leave free for the rest of the computer (None:
# none), and the most LBD may use (None: no maximum). In GB. (Summaries of large data are no
# longer kept, 20.19: a "summary_cache_gb" from an older LBD is ignored.)
MEMORY_DEFAULTS: Dict[str, Any] = {"reserve_gb": None, "maximum_gb": None}
# Files being measured (plan 9, live.py): show the progress at all, and each of its parts; a
# browser notification when a measurement finishes or stops while the page is in the background.
MEASUREMENTS_DEFAULTS: Dict[str, Any] = {"progress": True, "time": True, "percent": True, "points": True,
                                         "axes": True, "notify": False}
# Explore (plan 13): a vertical or horizontal cursor marks every trace at its line for at most
# this many visible traces (more makes each cursor move slow, and the plot unreadable).
# `new_panels`: how many panels a file opened for the first time gets, one per value (1: the first
# value only; 6, the most: every value up to six), 16.45.
# `keep`: the parts of a file's Explore view brought back when it is opened again (16.44; the page's
# keep.ts); cursor positions always start afresh.
KEEP_DEFAULTS: Dict[str, bool] = {"panels": True, "plot": True, "traces": True, "colours": True, "limits": True,
                                  "sliders": True, "operations": False, "zoom": False, "sync": False,
                                  "cursor_options": False}
# `looks`: the look options a new Explore plot starts with on, per plot type that has them (18.2).
# On: on. Off: as the style says (Grid) or off (Show points). Explore only: the Figure page keeps the
# style's look. A plot type gets a line here when it gets such an option.
LOOKS_DEFAULTS: Dict[str, Dict[str, bool]] = {"curve": {"grid": False, "points": False}, "scatter": {"grid": False}}
# `when_data_changes`: what a new panel's view does when its data changes (an operation, a slider,
# other traces, a new version of the file): "follow" shows all the new data, "keep" keeps the view
# (plan 19, 19.13). Each panel has its own switch; zooming turns it off, Reset view on.
WHEN_DATA_CHANGES = ("follow", "keep")
# `point_size`: the side of a Show points dot in Explore, in screen (CSS) pixels (plan 19, 3c); the
# Figure page draws the style's markers. Where a curve is dense, dots shrink to the line either way.
POINT_SIZES: Dict[str, int] = {"small": 3, "large": 4}
EXPLORE_DEFAULTS: Dict[str, Any] = {"line_traces": 20, "new_panels": 1, "keep": dict(KEEP_DEFAULTS),
                                    "looks": {k: dict(v) for k, v in LOOKS_DEFAULTS.items()},
                                    "when_data_changes": "follow", "point_size": "small"}
MOST_PANELS = 6                                   # (ExploreTab.tsx MAX_PANELS)
# The check for a new version (plan 16.25, updates.py), kept by the viewer, not set by the user:
# when it last asked GitHub (local time, ISO), the newest release then and its page, and the
# reminder's choice: {"later": "YYYY-MM-DD"} (not again that day) or {"never": "X.Y.Z"} (not for
# that version).
UPDATES_DEFAULTS: Dict[str, Any] = {"last_check": None, "latest": None, "url": None, "remind": None}
# "100% (print size)" (plan 22.11, the page's printScale.ts): each calibrated screen's PHYSICAL
# pixels per mm, under the screen's key ("1920x1080", its size as the browser reports it). Kept
# here, not in a browser, so every browser on this computer shares it. A screen seen without a
# calibration gets an automatic one marked "approximate": 96 dpi at the pixel ratio of that moment
# (28.19), so the browser's zoom and the display scaling cancel out there too.
# `tab_names` (28.27): what the Explore and Figure pages' file tabs show, the file's title (the
# file name when it has none, or beside it when two open files have the same title) or its file name.
# `files_view` (plan 30d, 2c): where the work pages' Files view sits in a wide window, beside the
# page (the page makes room, as before) or over it (as in a narrow window); its pin sets it too.
TAB_NAMES = ("title", "file_name")
FILES_VIEWS = ("beside", "over")
DISPLAY_DEFAULTS: Dict[str, Any] = {"screens": {}, "tab_names": "title", "files_view": "beside"}
SCREEN_KEY = re.compile(r"^\d{1,6}x\d{1,6}$")
PHYSICAL_PX_PER_MM = (0.5, 100.0)            # from a projector to a dense phone (printScale.ts the same)
# ---- the settings group `plugins` (plan 30c, 1d) ----
# `debug`: the plugins whose Write Debug is on (their Debug and Trace lines written into their log,
# plugin_log.py). Its own group, checked alone: a bad `plugins` group is replaced by its defaults
# with a one-line note (`Config.problems`), and never makes settings.json refused (decided for
# plan 30, 2026-12-04: plugin-only settings must not stop LBD from starting).
PLUGINS_DEFAULTS: Dict[str, Any] = {"debug": []}
PLUGIN_ID = re.compile(r"^lbd-[a-z][a-z0-9]*(-[a-z0-9]+)*$")   # as lbd.plugins.manifest.ID_PATTERN
# A plugin's colour theme (plan 30, 3c): `display.plugin_theme`, "<plugin id>/<theme name>" or none,
# checked on its own: a wrong value means LBD's own colours, with a note, never a refused settings.json
PLUGIN_THEME = re.compile(r"^lbd-[a-z][a-z0-9]*(-[a-z0-9]+)*/[a-z][a-z0-9_]*$")
# ---- end of the settings group `plugins`
# ---- the Library's columns from plugins (plan 30e, 3d) ----
# `library.plugin_columns`: the columns a plugin's extractor fills, shown after LBD's own, in the
# order chosen: [{"id": "plugins.<plugin-id>.<column>", "width": px or null}]. Kept in its own key
# and checked on its own: a bad value is set aside with a one-line note (`Config.problems`) and
# never makes settings.json refused; LBD's own column checks (LIBRARY_COLUMNS) stay as they are.
PLUGIN_COLUMN_ID = re.compile(r"^plugins\.(lbd-[a-z][a-z0-9]*(?:-[a-z0-9]+)*)\.([a-z][a-z0-9_]{0,39})$")
PLUGIN_COLUMNS_MAX = 40
# ---- end of the Library's columns from plugins

# The sections of the Settings dialog (SettingsDialog.tsx) and the settings in each, as
# "key" (top level) or "group.key"; "Reset this section" puts these back to their defaults.
GENERAL_DEFAULTS: Dict[str, Any] = {"theme": "light", "open_files_in": "viewer", "open_data_in": "explore"}
SETTINGS_SECTIONS: Dict[str, List[str]] = {
    "general": ["theme", "open_files_in", "open_data_in"],
    "library": ["library.read_headers", "library.previews", "library.date_zone", "library.data_file_edits"],
    "sidebar": ["library.sidebar_scopes"],
    "memory": [f"memory.{k}" for k in MEMORY_DEFAULTS],
    "measurements": [f"measurements.{k}" for k in MEASUREMENTS_DEFAULTS],
    "explore": [f"explore.{k}" for k in EXPLORE_DEFAULTS],
    "display": ["display.screens", "display.tab_names", "display.files_view"],
}


def setting_default(key: str) -> Any:
    """The default of a setting named as in SETTINGS_SECTIONS."""
    group, _, name = key.rpartition(".")
    table = {"": GENERAL_DEFAULTS, "library": LIBRARY_DEFAULTS, "memory": MEMORY_DEFAULTS,
             "measurements": MEASUREMENTS_DEFAULTS, "explore": EXPLORE_DEFAULTS, "display": DISPLAY_DEFAULTS}[group]
    value = table[name]
    return list(value) if isinstance(value, list) else dict(value) if isinstance(value, dict) else value


def section_defaults() -> Dict[str, Dict[str, Any]]:
    """{section: {key: default}}: what the Settings dialog compares with, to mark changed sections."""
    return {section: {k: setting_default(k) for k in keys} for section, keys in SETTINGS_SECTIONS.items()}


EVERY_FILE_NEEDS_HEADERS = ("Previews of every file can't be drawn while \"Read each data file's details\" is "
                            "off: drawing them would read every file. Turn that on first, or choose \"The "
                            "selected file and nearby rows\".")


def previews_mode(library: Dict[str, Any]) -> str:
    """The previews mode in effect: "all" counts as "nearby" while headers aren't read."""
    mode = library.get("previews", "all")
    return "nearby" if mode == "all" and not library.get("read_headers") else mode


# A settings file changed less than this many seconds ago is read each time (Config._file): some
# file systems keep times only to 2 s.
SETTLED_AFTER = 2.5


class ConfigError(ValueError):
    """The viewer's settings are invalid (e.g. a broken settings.json, an unknown style)."""

    cause = lbd.io.YOUR_ACTION      # plan 30 §3d.2


class Config:
    """Viewer settings and style presets on disk. Thread-safe for the viewer's use."""

    def __init__(self, directory: Optional[Path] = None):
        self.dir = Path(directory) if directory else config_dir()
        self.styles_dir = self.dir / "styles"
        self.store = PresetStore(self.styles_dir)
        self._lock = threading.RLock()
        # settings.json as last read, until the file changes (plan 41, A4): (its time, size and id,
        # what it holds, why it can't be read); and the same checked (`_stored`)
        self._read: Optional[Tuple[Any, Any, Optional[ConfigError]]] = None
        self._checked: Optional[Dict[str, Any]] = None
        self.styles_dir.mkdir(parents=True, exist_ok=True)

    # settings

    @property
    def settings_path(self) -> Path:
        return self.dir / "settings.json"

    def _file(self) -> Any:
        """What settings.json holds (None: there is none), read again only when the file changed
        (another LBD or program wrote it, a save here). ConfigError when it isn't valid JSON. Not a
        copy: callers don't change it (`_stored`, `_part` give copies). Called with the lock held."""
        try:
            st = os.stat(self.settings_path)
            key: Any = (st.st_mtime_ns, st.st_size, st.st_ino)
            # written a moment ago: another write in the same tick of the file system's clock would
            # look the same, so it isn't kept yet
            settled = time.time() - st.st_mtime > SETTLED_AFTER
        except FileNotFoundError:
            key, settled = "missing", True
        if self._read is None or self._read[0] != key:
            self._read = self._checked = None
            data, error = None, None
            try:
                data = _read_json(self.settings_path)
            except ConfigError as e:
                error = e
            if not settled:
                if error is not None:
                    raise error
                return data
            self._read = (key, data, error)
        _, data, error = self._read
        if error is not None:
            raise ConfigError(str(error)) from error.__cause__       # a new one: each raise adds its traceback
        return data

    def _part(self, group: str, name: Optional[str] = None) -> Any:
        """A copy of one group of settings.json as stored, not checked (with `name`: that setting in
        it); None when it isn't there, or the file can't be read (it is refused elsewhere, and said there)."""
        with self._lock:
            try:
                data = self._file()
            except ConfigError:
                return None
            for key in (group,) if name is None else (group, name):
                data = data.get(key) if isinstance(data, dict) else None
            return copy.deepcopy(data)

    def _stored(self) -> Dict[str, Any]:
        """settings.json as stored, checked (a copy, the caller's to change):
        {"roots": [...], "default_style": str or None, "open_files_in": one of OPEN_FILES_IN,
         "open_data_in": one of OPEN_DATA_IN, "theme": one of THEMES}."""
        with self._lock:
            data = self._file()                   # (forgets `_checked` when the file changed)
            checked = self._checked or self._check(data)
            if self._read is not None:
                self._checked = checked
            return copy.deepcopy(checked)

    def _check(self, data: Any) -> Dict[str, Any]:
        """What settings.json holds (None: no file), checked and with its defaults filled in."""
        if data is None:
            return {"roots": [], "folder_kinds": [], "default_style": None, "open_files_in": "viewer", "open_data_in": "explore",
                    "theme": "light", "library": dict(LIBRARY_DEFAULTS), "memory": dict(MEMORY_DEFAULTS),
                    "measurements": dict(MEASUREMENTS_DEFAULTS), "explore": dict(EXPLORE_DEFAULTS),
                    "last_version": None, "updates": dict(UPDATES_DEFAULTS),
                    "first_start_done": False, "check_updates": None,
                    "display": {"screens": {}, "tab_names": DISPLAY_DEFAULTS["tab_names"],
                                "files_view": DISPLAY_DEFAULTS["files_view"]}}
        if not isinstance(data, dict):
            raise ConfigError(f"{self.settings_path} must contain a JSON object; fix or delete the file")
        roots = data.get("roots", [])
        if not isinstance(roots, list) or not all(isinstance(r, str) for r in roots):
            raise ConfigError(f"{self.settings_path}: 'roots' must be a list of folder paths; fix or delete the file")
        default = data.get("default_style")
        if default is not None and not isinstance(default, str):
            raise ConfigError(f"{self.settings_path}: 'default_style' must be text; fix or delete the file")
        open_in = data.get("open_files_in", "viewer")
        if open_in not in OPEN_FILES_IN:
            raise ConfigError(f"{self.settings_path}: 'open_files_in' must be one of {', '.join(OPEN_FILES_IN)}, "
                              f"not {open_in!r}; fix or delete the file")
        open_data = data.get("open_data_in", "explore")
        if open_data not in OPEN_DATA_IN:
            raise ConfigError(f"{self.settings_path}: 'open_data_in' must be one of {', '.join(OPEN_DATA_IN)}, "
                              f"not {open_data!r}; fix or delete the file")
        theme = data.get("theme", "light")      # a file without it: the default (light, plan 32 item 10)
        if theme not in THEMES:
            raise ConfigError(f"{self.settings_path}: 'theme' must be one of {', '.join(THEMES)}, "
                              f"not {theme!r}; fix or delete the file")
        def section(name: str) -> Dict[str, Any]:
            """A section of settings: an object, or absent (F-403: a list or text there is said)."""
            value = data.get(name)
            if value is None:
                return {}
            if not isinstance(value, dict):
                raise ConfigError(f"{self.settings_path}: '{name}' must be an object ({{...}}), not "
                                  f"{type(value).__name__ if not isinstance(value, str) else 'text'}; "
                                  "fix or delete the file")
            return value

        library = {**LIBRARY_DEFAULTS, **section("library")}
        try:
            library = _check_library(library)
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        try:
            memory = _check_memory({**MEMORY_DEFAULTS, **section("memory")})
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        try:
            measurements = _check_measurements({**MEASUREMENTS_DEFAULTS, **section("measurements")})
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        try:
            explore = _check_explore({**EXPLORE_DEFAULTS, **section("explore")})
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        try:
            updates = _check_updates({**UPDATES_DEFAULTS, **section("updates")})
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        try:
            display = _check_display({**DISPLAY_DEFAULTS, **section("display")})
        except ConfigError as e:
            raise ConfigError(f"{self.settings_path}: {e}; fix or delete the file") from None
        # where each folder is kept (folders.py); a list, so that a folder removed takes its answer with it
        kinds = data.get("folder_kinds", [])
        if not isinstance(kinds, list):
            raise ConfigError(f"{self.settings_path}: 'folder_kinds' must be a list; fix or delete the file")
        kinds = [{"folder": k["folder"], "kind": k["kind"]} for k in kinds if isinstance(k, dict) and isinstance(k.get("folder"), str)
                 and k.get("kind") in FOLDER_KINDS]
        # The first start's questions (18.8): asked until answered. Settings from before them with
        # folders in them are past their first start; the version-check question is still asked.
        done = data.get("first_start_done", bool(roots))
        if not isinstance(done, bool):
            raise ConfigError(f"{self.settings_path}: 'first_start_done' must be true or false; fix or delete the file")
        check_updates = data.get("check_updates")
        if check_updates is not None and not isinstance(check_updates, bool):
            raise ConfigError(f"{self.settings_path}: 'check_updates' must be true, false or empty; fix or delete the file")
        last_version = data.get("last_version")     # the viewer that used these settings last
        if last_version is not None and not isinstance(last_version, str):
            raise ConfigError(f"{self.settings_path}: 'last_version' must be text; fix or delete the file")
        return {"roots": list(roots), "default_style": default or None, "open_files_in": open_in,
                "open_data_in": open_data, "theme": theme, "library": library, "memory": memory,
                "measurements": measurements, "explore": explore, "last_version": last_version,
                "updates": updates, "first_start_done": done, "check_updates": check_updates,
                "display": display, "folder_kinds": kinds}

    def settings(self) -> Dict[str, Any]:
        """{"roots": [...], "default_style": name, "open_files_in": ..., "open_data_in": ...,
        "theme": ...}; a default style that doesn't exist (now) is 'default'. For showing and using
        them: a setter changes `_stored()`, so what is only missing for now is never written away."""
        stored = self._stored()
        default = stored["default_style"] or "default"
        if default not in self.style_names():
            default = "default"
        return {"roots": stored["roots"], "folder_kinds": stored["folder_kinds"], "default_style": default, "open_files_in": stored["open_files_in"],
                "open_data_in": stored["open_data_in"], "theme": stored["theme"], "library": stored["library"],
                "memory": stored["memory"], "measurements": stored["measurements"], "explore": stored["explore"],
                "last_version": stored["last_version"], "updates": stored["updates"],
                "first_start_done": stored["first_start_done"], "check_updates": stored["check_updates"],
                "display": stored["display"]}

    # -- the settings group `plugins` (plan 30c, 1d): checked alone, never refusing settings.json

    def _plugins_group(self) -> tuple:
        """(the group `plugins`, checked; a note when it was set aside for its defaults, else None)."""
        value = self._part("plugins")
        if value is None:
            return dict(PLUGINS_DEFAULTS, debug=[]), None
        try:
            return _check_plugins(value), None
        except ConfigError as e:
            # a group that isn't an object has no automations either (_plugin_automations): said too (30h, finding 10)
            off = "Write Debug off for every plugin" + ("" if isinstance(value, dict) else
                                                         ", and no background automation runs")
            return dict(PLUGINS_DEFAULTS, debug=[]), (f"{self.settings_path}: {e}; the plugin settings' defaults are "
                                                      f"used ({off}) until they are saved again")

    def plugin_settings(self) -> Dict[str, Any]:
        """The settings group `plugins`: {"debug": [plugin ids with Write Debug on]}; its defaults
        when the group is wrong (said once in `problems`)."""
        return self._plugins_group()[0]

    def set_plugin_debug(self, plugin_id: str, on: bool) -> List[str]:
        """Write Debug on or off for a plugin; the plugins with it on."""
        if not isinstance(plugin_id, str) or not PLUGIN_ID.match(plugin_id):
            raise ConfigError(f"{plugin_id!r} is no plugin id")
        if not isinstance(on, bool):
            raise ConfigError(f"Write Debug must be true or false, not {on!r}")
        with self._lock:
            debug = sorted({p for p in self.plugin_settings()["debug"] if p != plugin_id} | ({plugin_id} if on else set()))
            self._save_settings({"plugins": {"debug": debug}})      # the rest of the file stays as it is
            return debug

    # -- background automation (plan 30e, lane 3e): `plugins.automations`, checked alone too

    def _plugin_automations(self) -> tuple:
        """(the automations turned on, checked; a note when they were set aside, else None)."""
        value = self._part("plugins", "automations")
        if value is None:
            return [], None
        try:
            return _check_automations(value), None
        except ConfigError as e:
            return [], (f"{self.settings_path}: {e}; no background automation runs until one is turned on again "
                        "(Settings → Plugins)")

    def plugin_automations(self) -> List[Dict[str, Any]]:
        """The plugins' automations turned on: [{"plugin", "name", "folder", "output",
        "parameters"}]; none when the setting is wrong (said once in `problems`)."""
        return self._plugin_automations()[0]

    def set_plugin_automations(self, rules: List[Dict[str, Any]]) -> None:
        """Store the automations turned on (plugin_automation.py checks each before)."""
        with self._lock:
            self._save_settings({"plugins": {"automations": _check_automations(rules)}})

    # -- keys the user gives to plugins' functions (plan 35 §1): `plugins.keys`, checked alone too

    def _plugin_keys(self) -> tuple:
        """(the keys given to plugins' functions, checked; a note when they were set aside, else None)."""
        value = self._part("plugins", "keys")
        if value is None:
            return [], None
        try:
            return _check_plugin_keys(value), None
        except ConfigError as e:
            return [], (f"{self.settings_path}: {e}; no plugin function has a key until one is set again "
                        "(☰ → Keyboard shortcuts…)")

    def plugin_keys(self) -> List[Dict[str, str]]:
        """The keys given to plugins' functions: [{"plugin", "function" ("<kind>/<name>"), "key"}];
        none when the setting is wrong (said once in `problems`)."""
        return self._plugin_keys()[0]

    def set_plugin_keys(self, keys: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """Store the keys given to plugins' functions (the whole list; plugin_keys.py checks each
        change first); returns them."""
        checked = _check_plugin_keys(keys)
        with self._lock:
            self._save_settings({"plugins": {"keys": checked}})     # the rest of the group stays
        return checked

    # -- the Library's columns from plugins (plan 30e, 3d): checked alone, never refusing settings.json

    def _plugin_columns(self) -> tuple:
        """(the chosen plugin columns, checked; a note when they were set aside, else None)."""
        value = self._part("library", "plugin_columns")
        if value is None:
            return [], None
        try:
            return _check_plugin_columns(value), None
        except ConfigError as e:
            return [], (f"{self.settings_path}: {e}; no plugin columns are shown until they are chosen again "
                        "(right-click the Library's column titles)")

    def plugin_columns(self) -> List[Dict[str, Any]]:
        """The Library's columns from plugins, as chosen: [{"id", "width"}]; none when the setting
        is wrong (said once in `problems`)."""
        return self._plugin_columns()[0]

    def set_plugin_columns(self, columns: Any) -> List[Dict[str, Any]]:
        """Choose the Library's columns from plugins (the whole list, in order); returns them."""
        checked = _check_plugin_columns(columns)
        with self._lock:
            self._save_settings({"library": {"plugin_columns": checked}})   # the rest stays as it is
        return checked

    def problems(self) -> List[str]:
        """Things the user should know about the settings (shown as warnings in the viewer)."""
        out = []
        stored = self._stored()
        note = self._plugins_group()[1]
        if note:
            out.append(note)
        note = self._plugin_automations()[1]
        if note:
            out.append(note)
        note = self._plugin_keys()[1]
        if note:
            out.append(note)
        note = self._plugin_columns()[1]
        if note:
            out.append(note)
        if stored["default_style"] and stored["default_style"] not in self.style_names():
            out.append(f"The default style {stored['default_style']!r} no longer exists; 'default' is used.")
        from .library import REACHABLE            # (only here: the library's modules aren't needed for settings)

        for r, look in REACHABLE.look(stored["roots"]).items():      # never waits for a share that doesn't answer
            if not look.exists:
                out.append(f"The folder {r} no longer exists (or isn't reachable); remove it from the list "
                           "or reconnect the drive.")
        return out

    def _save_settings(self, settings: Dict[str, Any]) -> None:
        """Write the settings. Settings this version doesn't know (a newer viewer's, used on this
        computer before) are kept as they are, so going back to the newer one finds them."""
        with self._lock:
            try:
                on_disk = _read_json(self.settings_path)
            except ConfigError:
                on_disk = None                    # unreadable: replaced (the viewer said so)
            if isinstance(on_disk, dict):
                merged = dict(on_disk)
                for key, new in settings.items():
                    old = on_disk.get(key)
                    # a group (library, memory, ...): its unknown keys stay too
                    merged[key] = {**old, **new} if isinstance(old, dict) and isinstance(new, dict) else new
                settings = merged
            try:
                _write_json(self.settings_path, settings)
            finally:
                self._read = self._checked = None        # read again at the next look

    def note_version(self, version: str) -> Optional[str]:
        """Record `version` as the viewer that used these settings last (at each real start);
        returns the version recorded before (None the first time)."""
        with self._lock:
            s = self._stored()
            before = s["last_version"]
            if before != version:
                s["last_version"] = version
                self._save_settings(s)
            return before

    @staticmethod
    def folder_of(path: str) -> str:
        """A folder's path as typed or pasted (Windows' "Copy as path" puts it in quotes), whole; a
        ConfigError if there is no such folder."""
        text = path.strip()
        if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
            text = text[1:-1].strip()
        p = Path(text).expanduser()
        if not text or not p.is_dir():
            raise ConfigError(f"not a folder: {text or path}")
        return str(p.resolve())

    def add_root(self, path: str, kind: Optional[str] = None) -> List[str]:
        """Open a folder; `kind`: where it is kept (folders.KINDS), None: not said."""
        resolved = self.folder_of(path)
        with self._lock:
            s = self._stored()
            new = not any(_same_path(resolved, r) for r in s["roots"])
            if new:
                s["roots"].append(resolved)
                self._save_settings(s)
            if kind is not None:
                self.set_folder_kind(resolved, kind)
            return s["roots"]

    def set_folder_kind(self, path: str, kind: Optional[str]) -> None:
        """Say where an open folder is kept (None: not said). KeyError if it isn't open."""
        if kind is not None and kind not in FOLDER_KINDS:
            raise ConfigError(f"a folder is kept {', '.join(FOLDER_KINDS[:-1])} or {FOLDER_KINDS[-1]}, not {kind!r}")
        with self._lock:
            s = self._stored()
            root = next((r for r in s["roots"] if _same_path(r, path)), None)
            if root is None:
                raise KeyError(f"{path} is not one of your folders")
            s["folder_kinds"] = [k for k in s["folder_kinds"] if not _same_path(k["folder"], root)] + (
                [{"folder": root, "kind": kind}] if kind is not None else [])
            self._save_settings(s)

    def folder_kinds(self) -> Dict[str, str]:
        """Where each open folder is kept, of those that were said."""
        s = self.settings()
        return {r: k["kind"] for r in s["roots"] for k in s["folder_kinds"] if _same_path(k["folder"], r)}

    def online_folders(self) -> List[str]:
        """The open folders whose files are in the cloud: LBD doesn't open files there by itself."""
        return [r for r, kind in self.folder_kinds().items() if kind == "online"]

    def move_root(self, old: str, new: str) -> List[str]:
        """An open folder is at `new` now: in its place in the list, kept where it was said to be.
        One save: the settings never lack both. KeyError if `old` isn't listed."""
        resolved = self.folder_of(new)
        with self._lock:
            s = self._stored()
            if not any(_same_path(r, old) for r in s["roots"]):
                raise KeyError(f"{old} is not one of your folders")
            s["roots"] = [resolved if _same_path(r, old) else r for r in s["roots"]]
            s["folder_kinds"] = [{**k, "folder": resolved} if _same_path(k["folder"], old) else k for k in s["folder_kinds"]]
            self._save_settings(s)
            return s["roots"]

    def remove_root(self, path: str) -> List[str]:
        """Remove a folder from the list (no files are touched). KeyError if it isn't listed."""
        with self._lock:
            s = self._stored()
            kept = [r for r in s["roots"] if not _same_path(r, path)]
            if len(kept) == len(s["roots"]):
                raise KeyError(f"{path} is not one of your folders")
            s["roots"] = kept
            s["folder_kinds"] = [k for k in s["folder_kinds"] if not _same_path(k["folder"], path)]
            self._save_settings(s)
            return s["roots"]

    def set_default_style(self, name: str) -> None:
        if name not in self.style_names():
            raise ConfigError(f"no style named {name!r}")
        with self._lock:
            s = self._stored()
            s["default_style"] = name
            self._save_settings(s)

    def take_settings(self, values: Dict[str, Any], write: bool = True) -> None:
        """Several settings at once, named as in SETTINGS_SECTIONS ("theme", "library.previews" …), all checked before any is
        written (settings_file.py). `write` False: only checked."""
        checks = {"library": _check_library, "memory": _check_memory, "measurements": _check_measurements, "explore": _check_explore,
                  "display": _check_display}
        with self._lock:
            s = self._stored()
            for key, value in values.items():
                group, _, name = key.rpartition(".")
                allowed = {"theme": THEMES, "open_files_in": OPEN_FILES_IN, "open_data_in": OPEN_DATA_IN}.get(key)
                if allowed is not None and value not in allowed:
                    raise ConfigError(f"{key} must be one of {', '.join(allowed)}, not {value!r}")
                (s[group] if group else s)[name] = value
            for group in {k.rpartition(".")[0] for k in values} - {""}:
                s[group] = checks[group](s[group])
            if write:
                self._save_settings(s)

    def set_open_data_in(self, where: str) -> None:
        """The workspace data files from Explorer / Finder open in: "explore" or "figure"."""
        if where not in OPEN_DATA_IN:
            raise ConfigError(f"open_data_in must be one of {', '.join(OPEN_DATA_IN)}, not {where!r}")
        with self._lock:
            s = self._stored()
            s["open_data_in"] = where
            self._save_settings(s)

    def set_open_files_in(self, where: str) -> None:
        """Where double-clicked files open: "viewer" (the open viewer page) or "browser-tab"."""
        if where not in OPEN_FILES_IN:
            raise ConfigError(f"open_files_in must be one of {', '.join(OPEN_FILES_IN)}, not {where!r}")
        with self._lock:
            s = self._stored()
            s["open_files_in"] = where
            self._save_settings(s)

    # settings of this computer only (plan 40): in LBD's local data folder, never in settings.json,
    # which a sync program may copy to a computer with other browsers

    @property
    def local_path(self) -> Path:
        from .catalog import catalog_dir

        return catalog_dir(self.dir) / "this-computer.json"

    def _local(self) -> Dict[str, Any]:
        data = _read_json(self.local_path)
        return data if isinstance(data, dict) else {}

    def open_in(self) -> str:
        """How LBD Viewer's pages open on this computer (opening.WAYS)."""
        from . import opening

        way = self._local().get("open_in", opening.DEFAULT)
        if way not in opening.WAYS:
            raise ConfigError(f"{self.local_path}: 'open_in' must be one of {', '.join(opening.WAYS)}, not {way!r}")
        return way

    def set_open_in(self, way: str) -> None:
        from . import opening

        if way not in opening.WAYS:
            raise ConfigError(f"open_in must be one of {', '.join(opening.WAYS)}, not {way!r}")
        with self._lock:
            try:
                data = self._local()
            except ConfigError:
                data = {}                     # the only setting in it is being set now
            data["open_in"] = way
            _write_json(self.local_path, data)

    def set_library(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change Library settings (read_headers, notice_seen, columns, previews, list_view,
        sidebar_scopes); returns them all."""
        unknown = sorted(set(changes) - set(LIBRARY_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown Library setting(s) {unknown}; known: {sorted(LIBRARY_DEFAULTS)}")
        with self._lock:
            s = self._stored()
            new = _check_library({**s["library"], **changes})
            if changes.get("previews") == "all" and not new["read_headers"]:
                raise ConfigError(EVERY_FILE_NEEDS_HEADERS)
            s["library"] = new
            self._save_settings(s)
            return s["library"]

    def set_memory(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change the memory settings (reserve_gb, maximum_gb: a number or None); returns them all."""
        unknown = sorted(set(changes) - set(MEMORY_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown memory setting(s) {unknown}; known: {sorted(MEMORY_DEFAULTS)}")
        with self._lock:
            s = self._stored()
            s["memory"] = _check_memory({**s["memory"], **changes})
            self._save_settings(s)
            return s["memory"]

    def set_explore(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change the Explore settings (EXPLORE_DEFAULTS); returns them all."""
        unknown = sorted(set(changes) - set(EXPLORE_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown Explore setting(s) {unknown}; known: {sorted(EXPLORE_DEFAULTS)}")
        with self._lock:
            s = self._stored()
            s["explore"] = _check_explore({**s["explore"], **changes})
            self._save_settings(s)
            return s["explore"]

    def set_measurements(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change what the status of a file being measured shows (MEASUREMENTS_DEFAULTS, each
        true or false); returns them all."""
        unknown = sorted(set(changes) - set(MEASUREMENTS_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown measurement setting(s) {unknown}; known: {sorted(MEASUREMENTS_DEFAULTS)}")
        with self._lock:
            s = self._stored()
            s["measurements"] = _check_measurements({**s["measurements"], **changes})
            self._save_settings(s)
            return s["measurements"]

    def set_display(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change the screens' calibrations for "100% (print size)": `{"screens": {key: physical px
        per mm, or None to forget that screen}}`, merged into those kept (other screens stay);
        and/or `{"tab_names": one of TAB_NAMES}`, `{"files_view": one of FILES_VIEWS}`; returns the display settings."""
        unknown = sorted(set(changes) - set(DISPLAY_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown display setting(s) {unknown}; known: {sorted(DISPLAY_DEFAULTS)}")
        screens_changed = changes.get("screens", {})
        if not isinstance(screens_changed, dict):
            raise ConfigError(f"display setting 'screens' must be {{screen: pixels per mm}}, not {screens_changed!r}")
        with self._lock:
            s = self._stored()
            screens = dict(s["display"]["screens"])
            for key, value in screens_changed.items():
                if value is None:
                    screens.pop(key, None)
                else:
                    screens[key] = value
            s["display"] = _check_display({**s["display"], **changes, "screens": screens})
            self._save_settings(s)
            return s["display"]

    def set_updates(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Change what the check for a new version keeps (UPDATES_DEFAULTS); returns it all."""
        unknown = sorted(set(changes) - set(UPDATES_DEFAULTS))
        if unknown:
            raise ConfigError(f"unknown update setting(s) {unknown}; known: {sorted(UPDATES_DEFAULTS)}")
        with self._lock:
            s = self._stored()
            s["updates"] = _check_updates({**s["updates"], **changes})
            self._save_settings(s)
            return s["updates"]

    def reset_section(self, section: str) -> None:
        """Put the settings of one Settings section back to their defaults."""
        if section not in SETTINGS_SECTIONS:
            raise ConfigError(f"no settings section {section!r}; known: {', '.join(SETTINGS_SECTIONS)}")
        groups: Dict[str, Dict[str, Any]] = {}
        for key in SETTINGS_SECTIONS[section]:
            group, _, name = key.rpartition(".")
            groups.setdefault(group, {})[name] = setting_default(key)
        for name, value in groups.pop("", {}).items():
            {"theme": self.set_theme, "open_files_in": self.set_open_files_in, "open_data_in": self.set_open_data_in}[name](value)
        if "library" in groups:
            self.set_library(groups["library"])
        if "memory" in groups:
            self.set_memory(groups["memory"])
        if "measurements" in groups:
            self.set_measurements(groups["measurements"])
        if "explore" in groups:
            self.set_explore(groups["explore"])
        if "display" in groups:                       # every screen's calibration is forgotten
            with self._lock:
                s = self._stored()
                s["display"] = _check_display(groups["display"])
                self._save_settings(s)
        if section == "general":                      # the theme's colours: LBD's own again (plan 30, 3c)
            self.set_plugin_theme(None)

    def set_first_start_done(self, done: bool) -> None:
        """The first start's questions were answered (18.8): they aren't asked again."""
        if not isinstance(done, bool):
            raise ConfigError(f"first_start_done must be true or false, not {done!r}")
        with self._lock:
            s = self._stored()
            s["first_start_done"] = done
            self._save_settings(s)

    def set_check_updates(self, on: bool) -> None:
        """Whether the viewer asks GitHub for a newer version, once a day at a real start (16.25;
        asked at the first start, 18.8). Until answered (None) it doesn't."""
        if not isinstance(on, bool):
            raise ConfigError(f"check_updates must be true or false, not {on!r}")
        with self._lock:
            s = self._stored()
            s["check_updates"] = on
            self._save_settings(s)

    # -- a plugin's colour theme (plan 30, 3c): its own setting, checked on its own

    def plugin_theme(self) -> Tuple[Optional[str], Optional[str]]:
        """(`display.plugin_theme`: "<plugin id>/<theme name>" or None; a note when the stored value
        is wrong and LBD's own colours are used instead, else None)."""
        value = self._part("display", "plugin_theme")
        if value is None or (isinstance(value, str) and PLUGIN_THEME.match(value)):
            return value, None
        return None, (f"{self.settings_path}: display setting 'plugin_theme' must be \"<plugin id>/<theme name>\" "
                      f"or null, not {value!r}; LBD's own colours are used until a theme is chosen again")

    def set_plugin_theme(self, value: Optional[str]) -> Optional[str]:
        """Choose a plugin's colour theme ("<plugin id>/<theme name>"), or None for LBD's own colours."""
        if value is not None and not (isinstance(value, str) and PLUGIN_THEME.match(value)):
            raise ConfigError(f"plugin_theme must be \"<plugin id>/<theme name>\" or null, not {value!r}")
        with self._lock:
            self._save_settings({"display": {"plugin_theme": value}})    # the rest of the file stays as it is
        return value

    def set_theme(self, theme: str) -> None:
        """The viewer's colours: "system" (follow the operating system), "light" or "dark"."""
        if theme not in THEMES:
            raise ConfigError(f"theme must be one of {', '.join(THEMES)}, not {theme!r}")
        with self._lock:
            s = self._stored()
            s["theme"] = theme
            self._save_settings(s)

    # style presets (delegated to the shared store)

    def style_names(self) -> List[str]:
        return self.store.names()

    def is_builtin(self, name: str) -> bool:
        return self.store.is_builtin(name)

    def is_customized(self, name: str) -> bool:
        return self.store.is_customized(name)

    def preset(self, name: str) -> Dict[str, Any]:
        """The preset's own (partial) settings. Raises KeyError if it doesn't exist."""
        return self.store.preset(name)

    def save_preset(self, name: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.store.save(name, data)

    def import_preset(self, name: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.store.import_file(name, data)

    def delete_preset(self, name: str) -> None:
        """Delete a user preset, or reset a customized built-in one."""
        self.store.delete(name)
        with self._lock:
            stored = self._stored()
            if stored["default_style"] and stored["default_style"] not in self.style_names():
                self._save_settings({**stored, "default_style": "default"})

    # resolution

    def resolve(
        self,
        preset: Optional[str] = None,
        file_style_name: Optional[str] = None,
        file_style: Optional[Dict[str, Any]] = None,
        ui_override: Optional[Dict[str, Any]] = None,
    ) -> Style:
        """Built-in defaults <- one preset <- file's style override <- UI override."""
        return self.store.resolve(self.preset_for(preset, file_style_name), file_style, ui_override)

    def preset_for(self, preset: Optional[str], file_style_name: Optional[str],
                   warnings: Optional[List[str]] = None) -> str:
        """Which preset applies: the one picked in the UI, else the file's, else the app default.

        An unknown preset picked in the UI is an error. A file may name a preset that only
        exists on another computer; then the default is used and a message is added to
        `warnings`.
        """
        names = self.style_names()
        if preset:
            if preset not in names:
                raise ConfigError(f"no style named {preset!r}; available: {', '.join(names)}")
            return preset
        default = self.settings()["default_style"]
        if file_style_name:
            if file_style_name in names:
                return file_style_name
            if warnings is not None and file_style_name in self.store.older_names():
                warnings.append(f"This file asks for the style {file_style_name!r}, which here was made by an older "
                                f"LBD and is not read (older styles are not converted); {default!r} is used. Make "
                                "it again on the Styles page.")
            elif warnings is not None:
                warnings.append(f"This file asks for the style {file_style_name!r}, which doesn't exist here; "
                                f"{default!r} is used.")
        return default


def _check_library(library: Dict[str, Any]) -> Dict[str, Any]:
    for key in ("read_headers", "notice_seen", "file_beside"):
        if not isinstance(library.get(key), bool):
            raise ConfigError(f"Library setting '{key}' must be true or false, not {library.get(key)!r}")
    cols = library.get("columns")
    if not isinstance(cols, list) or not cols or any(c not in LIBRARY_COLUMNS for c in cols):
        raise ConfigError(f"Library 'columns' must be a list of {', '.join(LIBRARY_COLUMNS)}, not {cols!r}")
    library = {**library, "columns": list(dict.fromkeys(cols))}                    # once each, in the order chosen
    widths = library.get("column_widths")
    if (not isinstance(widths, dict) or any(k not in LIBRARY_COLUMNS for k in widths)
            or any(isinstance(w, bool) or not isinstance(w, int) or not 1 <= w <= 10000 for w in widths.values())):
        raise ConfigError(f"Library 'column_widths' must map columns to widths of 1 to 10000 pixels, not {widths!r}")
    scopes = library.get("sidebar_scopes")
    if not isinstance(scopes, list) or "library" not in scopes or any(x not in SIDEBAR_SCOPES for x in scopes):
        raise ConfigError(f"Library 'sidebar_scopes' must be a list of {', '.join(SIDEBAR_SCOPES)} with library in it, "
                          f"not {scopes!r}")
    library = {**library, "sidebar_scopes": [x for x in SIDEBAR_SCOPES if x in scopes]}   # in this order, once each
    fields = library.get("sidebar_fields")
    if not isinstance(fields, list) or any(f not in SIDEBAR_FIELDS for f in fields):
        raise ConfigError(f"Library 'sidebar_fields' must be a list of {', '.join(SIDEBAR_FIELDS)}, not {fields!r}")
    library = {**library, "sidebar_fields": list(dict.fromkeys(fields))}             # once each, in the order chosen
    fields = library.get("card_fields")
    if not isinstance(fields, list) or any(f not in SIDEBAR_FIELDS for f in fields):
        raise ConfigError(f"Library 'card_fields' must be a list of {', '.join(SIDEBAR_FIELDS)}, not {fields!r}")
    library = {**library, "card_fields": list(dict.fromkeys(fields))}                # once each, in the order chosen
    for key, allowed in (("previews", PREVIEW_MODES), ("list_view", LIST_VIEWS), ("sidebar_layout", SIDEBAR_LAYOUTS),
                         ("sidebar_main", SIDEBAR_MAIN), ("card_main", SIDEBAR_MAIN),
                         ("data_file_edits", DATA_FILE_EDITS)):
        if library.get(key) not in allowed:
            raise ConfigError(f"Library setting '{key}' must be one of {', '.join(allowed)}, not {library.get(key)!r}")
    zone = library.get("date_zone")     # "local", "file" or a zone's name: the page knows the names
    if not isinstance(zone, str) or not 1 <= len(zone) <= 64:
        raise ConfigError(f"Library setting 'date_zone' must be local, file or a time zone's name, not {zone!r}")
    return {k: library[k] for k in LIBRARY_DEFAULTS}


def _check_memory(memory: Dict[str, Any]) -> Dict[str, Any]:
    for key in ("reserve_gb", "maximum_gb"):
        x = memory.get(key)
        if x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)) or x < 0):
            raise ConfigError(f"memory setting '{key}' must be a number of GB (≥ 0) or empty (automatic), not {x!r}")
    return {k: (None if memory[k] is None else float(memory[k])) for k in MEMORY_DEFAULTS}


def _check_explore(e: Dict[str, Any]) -> Dict[str, Any]:
    x = e.get("line_traces")
    if isinstance(x, bool) or not isinstance(x, int) or x < 0:
        raise ConfigError(f"Explore setting 'line_traces' must be a whole number of traces (≥ 0), not {x!r}")
    n = e.get("new_panels")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MOST_PANELS:
        raise ConfigError(f"Explore setting 'new_panels' must be a whole number from 1 to {MOST_PANELS}, not {n!r}")
    keep = e.get("keep")
    if not isinstance(keep, dict) or set(keep) - set(KEEP_DEFAULTS) or not all(isinstance(v, bool) for v in keep.values()):
        raise ConfigError(f"Explore setting 'keep' must say true or false for some of {sorted(KEEP_DEFAULTS)}, not {keep!r}")
    looks = e.get("looks")
    good = isinstance(looks, dict) and all(
        kind in LOOKS_DEFAULTS and isinstance(opts, dict) and all(k in LOOKS_DEFAULTS[kind] and isinstance(v, bool)
                                                                  for k, v in opts.items())
        for kind, opts in looks.items())
    if not good:
        raise ConfigError(f"Explore setting 'looks' must say true or false for these options: {LOOKS_DEFAULTS}, "
                          f"not {looks!r}")
    looks = {kind: {**opts, **looks.get(kind, {})} for kind, opts in LOOKS_DEFAULTS.items()}
    w = e.get("when_data_changes")
    if w not in WHEN_DATA_CHANGES:
        raise ConfigError(f"Explore setting 'when_data_changes' must be one of {', '.join(WHEN_DATA_CHANGES)}, not {w!r}")
    if e.get("point_size") not in POINT_SIZES:
        raise ConfigError(f"Explore setting 'point_size' must be one of {', '.join(POINT_SIZES)}, not {e.get('point_size')!r}")
    return {**{k: e[k] for k in EXPLORE_DEFAULTS if k not in ("keep", "looks")}, "keep": {**KEEP_DEFAULTS, **keep},
            "looks": looks}


def _check_updates(u: Dict[str, Any]) -> Dict[str, Any]:
    for key in ("last_check", "latest", "url"):
        if u.get(key) is not None and not isinstance(u.get(key), str):
            raise ConfigError(f"update setting '{key}' must be text or empty, not {u.get(key)!r}")
    remind = u.get("remind")
    if remind is not None and not (isinstance(remind, dict) and len(remind) == 1
                                   and next(iter(remind)) in ("later", "never")
                                   and isinstance(next(iter(remind.values())), str)):
        raise ConfigError(f"update setting 'remind' must be {{\"later\": date}}, {{\"never\": version}} or empty, "
                          f"not {remind!r}")
    return {k: u[k] for k in UPDATES_DEFAULTS}


def _check_display(d: Dict[str, Any]) -> Dict[str, Any]:
    screens = d.get("screens")
    if not isinstance(screens, dict):
        raise ConfigError(f"display setting 'screens' must be {{screen: pixels per mm}}, not {screens!r}")
    low, high = PHYSICAL_PX_PER_MM
    out: Dict[str, Any] = {}
    for key, value in screens.items():
        if not (isinstance(key, str) and SCREEN_KEY.match(key)):
            raise ConfigError(f"display setting 'screens': {key!r} is no screen size (width x height, e.g. 1920x1080)")
        # since plan 23 (F-705): {"px_per_mm", "physical": the screen's size in physical pixels when
        # it was calibrated}, found again after a display-scaling change; a plain number (before) still works
        # since plan 28 (28.19) also "approximate": true, the automatic 96 dpi kept when the page first
        # saw the screen without a calibration (printScale.ts); a calibration replaces it
        physical = None
        approximate = False
        if isinstance(value, dict):
            if set(value) not in ({"px_per_mm", "physical"}, {"px_per_mm", "physical", "approximate"}):
                raise ConfigError(f"display setting 'screens': the screen {key} must be {{px_per_mm, physical}} "
                                  f"(and approximate: true) or a number, not {value!r}; calibrate it again")
            approximate = value.get("approximate", False)
            if not isinstance(approximate, bool):
                raise ConfigError(f"display setting 'screens': the screen {key}'s 'approximate' must be true or "
                                  f"false, not {approximate!r}; reset it in Settings → Display")
            physical, value = value["physical"], value["px_per_mm"]
            if not (isinstance(physical, str) and SCREEN_KEY.match(physical)):
                raise ConfigError(f"display setting 'screens': the screen {key}'s physical size {physical!r} is no "
                                  "screen size (width x height); calibrate it again")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                or not low <= value <= high:
            raise ConfigError(f"display setting 'screens': the screen {key} must have {low:g} to {high:g} "
                              f"pixels per mm, not {value!r}; calibrate it again")
        if physical is None:
            out[key] = float(value)
        else:
            out[key] = {"px_per_mm": float(value), "physical": physical, **({"approximate": True} if approximate else {})}
    tab_names = d.get("tab_names", DISPLAY_DEFAULTS["tab_names"])
    if tab_names not in TAB_NAMES:
        raise ConfigError(f"display setting 'tab_names' must be one of {', '.join(TAB_NAMES)}, not {tab_names!r}")
    files_view = d.get("files_view", DISPLAY_DEFAULTS["files_view"])
    if files_view not in FILES_VIEWS:
        raise ConfigError(f"display setting 'files_view' must be one of {', '.join(FILES_VIEWS)}, not {files_view!r}")
    return {"screens": out, "tab_names": tab_names, "files_view": files_view}


def _check_plugins(p: Any) -> Dict[str, Any]:
    """The settings group `plugins` (PLUGINS_DEFAULTS), or ConfigError saying what is wrong. Keys
    this version doesn't know (a newer LBD's) are left out, and kept in the file."""
    if not isinstance(p, dict):
        raise ConfigError(f"'plugins' must be an object ({{...}}), not {type(p).__name__ if not isinstance(p, str) else 'text'}")
    debug = p.get("debug", [])
    if not isinstance(debug, list) or not all(isinstance(x, str) and PLUGIN_ID.match(x) for x in debug):
        raise ConfigError(f"plugin setting 'debug' must be a list of plugin ids, not {debug!r}")
    return {"debug": sorted(set(debug))}


def _check_automations(value: Any) -> List[Dict[str, Any]]:
    """The setting `plugins.automations` (plan 30e, lane 3e), or ConfigError saying what is wrong:
    a list of {"plugin", "name", "folder", "output" (texts), "parameters" (an object)}."""
    if not isinstance(value, list):
        raise ConfigError(f"plugin setting 'automations' must be a list, not {type(value).__name__}")
    out = []
    for i, r in enumerate(value):
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r.get(k)
                                              for k in ("plugin", "name", "folder", "output")) \
                or not isinstance(r.get("parameters", {}), dict) or not PLUGIN_ID.match(r["plugin"]):
            raise ConfigError(f"plugin setting 'automations', item {i + 1}, needs a plugin id, a name, a folder and an "
                              f"output folder (texts) and parameters (an object)")
        out.append({"plugin": r["plugin"], "name": r["name"], "folder": r["folder"], "output": r["output"],
                    "parameters": dict(r.get("parameters", {}))})
    return out


# A key given to a plugin's function (plan 35 §1), as "Ctrl+Alt+Shift+Meta+<key>" in that order,
# with Ctrl, Alt or Meta (⌘): typing in a field never runs a plugin. The key's name is the key's
# place on the keyboard (KeyboardShortcuts.tsx keyName): a letter, a digit, F1–F24, a named key, a
# sign, or a number-pad key ("Num 5").
PLUGIN_KEY = re.compile(r"^(?:Ctrl\+)?(?:Alt\+)?(?:Shift\+)?(?:Meta\+)?"
                        r"(?:[A-Z0-9]|F(?:[1-9]|1[0-9]|2[0-4])|Arrow(?:Up|Down|Left|Right)|Home|End|PageUp|PageDown"
                        r"|Insert|Delete|Backspace|Enter|Space|Tab|Escape|[,./;'\[\]\\`=-]|Num [0-9*+./-])$")
PLUGIN_KEY_KINDS = ("actions", "file_actions")       # the kinds that may have a key (`shortcut = true`)
PLUGIN_FUNCTION = re.compile(r"^(actions|file_actions)/[a-z][a-z0-9_]*$")
PLUGIN_KEYS_MAX = 500


def plugin_key_ok(key: Any) -> bool:
    """Whether `key` is a key a plugin's function may have: PLUGIN_KEY's form, with Ctrl, Alt or ⌘."""
    return isinstance(key, str) and bool(PLUGIN_KEY.match(key)) and any(
        key.startswith(m + "+") or f"+{m}+" in key for m in ("Ctrl", "Alt", "Meta"))


def _check_plugin_keys(value: Any) -> List[Dict[str, str]]:
    """`plugins.keys` checked: [{"plugin", "function": "<kind>/<name>", "key"}], one key per
    function and each key once; or ConfigError saying what is wrong."""
    if not isinstance(value, list) or len(value) > PLUGIN_KEYS_MAX:
        raise ConfigError(f"plugin setting 'keys' must be a list of at most {PLUGIN_KEYS_MAX} keys, not {value!r}")
    out: List[Dict[str, str]] = []
    for i, k in enumerate(value):
        if not isinstance(k, dict) or set(k) - {"plugin", "function", "key"} or not isinstance(k.get("plugin"), str) \
                or not PLUGIN_ID.match(k["plugin"]) or not isinstance(k.get("function"), str) \
                or not PLUGIN_FUNCTION.match(k["function"]):
            raise ConfigError(f"plugin setting 'keys', item {i + 1}, needs a plugin id, a function "
                              f"(\"actions/<name>\" or \"file_actions/<name>\") and a key, not {k!r}")
        key = k.get("key")
        if not plugin_key_ok(key):
            raise ConfigError(f"plugin setting 'keys', item {i + 1}: {key!r} isn't a key with Ctrl, Alt or ⌘ "
                              "(as \"Ctrl+Shift+K\")")
        for o in out:
            if (o["plugin"], o["function"]) == (k["plugin"], k["function"]):
                raise ConfigError(f"plugin setting 'keys': {k['plugin']} {k['function']} has two keys")
            if o["key"] == key:
                raise ConfigError(f"plugin setting 'keys': {key} is given twice")
        out.append({"plugin": k["plugin"], "function": k["function"], "key": key})
    return out


def _check_plugin_columns(value: Any) -> List[Dict[str, Any]]:
    """`library.plugin_columns` checked: [{"id": "plugins.<plugin-id>.<column>", "width": px or
    null}], each id once; or ConfigError saying what is wrong."""
    if not isinstance(value, list) or len(value) > PLUGIN_COLUMNS_MAX:
        raise ConfigError(f"Library setting 'plugin_columns' must be a list of at most {PLUGIN_COLUMNS_MAX} "
                          f"columns, not {value!r}")
    out: List[Dict[str, Any]] = []
    for c in value:
        if not isinstance(c, dict) or set(c) - {"id", "width"} or not isinstance(c.get("id"), str) \
                or not PLUGIN_COLUMN_ID.match(c["id"]):
            raise ConfigError(f"Library setting 'plugin_columns': {c!r} isn't a column from a plugin "
                              "({\"id\": \"plugins.<plugin-id>.<column>\", \"width\": pixels or null})")
        w = c.get("width")
        if w is not None and (isinstance(w, bool) or not isinstance(w, int) or not 1 <= w <= 10000):
            raise ConfigError(f"Library setting 'plugin_columns': the width of {c['id']} must be 1 to 10000 "
                              f"pixels or null, not {w!r}")
        if all(o["id"] != c["id"] for o in out):
            out.append({"id": c["id"], "width": w})
    return out


def _check_measurements(m: Dict[str, Any]) -> Dict[str, Any]:
    for k in MEASUREMENTS_DEFAULTS:
        if not isinstance(m.get(k), bool):
            raise ConfigError(f"measurement setting '{k}' must be true or false, not {m.get(k)!r}")
    return {k: m[k] for k in MEASUREMENTS_DEFAULTS}


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))     # a BOM, as some editors write, is fine
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path} is not valid JSON ({e}); fix or delete the file") from e


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        _durable.replace(tmp, path)          # forced to the disk, renamed, the folder forced (plan 24)
    except LBDFileError as e:                # read-only, or held by another program: lbd's words
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise ConfigError(f"{e} The settings weren't saved; make {path} writable (or close the other program) "
                          "and try again.") from None
    except OSError as e:
        # F-404: a read-only or locked file: said as a save, and the temporary copy removed
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise ConfigError(f"couldn't save {path.name} ({e.strerror or e}): it may be read-only or open in "
                          f"another program. Nothing was changed; make {path} writable and try again.") from None
