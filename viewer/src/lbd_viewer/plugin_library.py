"""The Library's columns from plugins (plan 30e, step 3d.9; the plugin's kind: extractors, choice A17).

A plugin's **extractor** fills Library columns from what the Library already knows of each file:
its header as the index keeps it (title, description, date, id, metadata, axes and values with
their names, labels, units and sizes). Nothing is read from the file itself, so a long list stays
quick and a cloud file isn't downloaded.

- **Declared:** `[[contributions.extractors]]` with its `columns` (name, title, unit). The user
  chooses them like LBD's own columns (right-click the column titles): kept in their own setting,
  `library.plugin_columns` (config.py), checked on its own; LBD's own columns are untouched.
- **Run only while a column of it is shown,** in the plugin's own process (plugin_host.py), in
  batches of `BATCH` files: `extract(files, ctx)` gets a list of headers (`header_of`) and returns
  one dict {column: value} (or None) per file, in the same order. A value is a number, a text or
  None (no value).
- **Kept per file version and plugin version** in the Library's index (library.py's
  `plugin_meta` / `plugin_done`): made again when the file changes or the plugin is updated, never
  otherwise. The index stays a cache: rebuilt, the values are made again.
- **Search:** `plugins.<plugin-id>.<column>:` finds by a column as `meta.` does (search.py).
- **Failures are said:** a call that fails marks its files with the plugin's words (the cell shows
  ⚠ with them; the plugin's log has the details, Show in Output); its files are tried again when
  they or the plugin change. Not the files' fault (the plugin busy, its process not started): tried
  again in the next round; a crash or a time limit: smaller calls, down to one file, so only the
  file that causes it is marked. A column of a plugin that is off, missing or no longer has it is not
  shown, with a note naming it (the choice is kept: back when the plugin is).
- Files being measured (`.lbd.writing`) are left out: their header changes while measuring.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict, List, Optional, Tuple

from .config import PLUGIN_COLUMN_ID

BATCH = 50               # files per call (the call's time limit, plugin_host.LIMITS: 10 s)
LOOK_EVERY = 2.0         # seconds between looks for files whose values are to be made
_log = logging.getLogger("lbd_viewer.plugins")


def header_of(path: str, summary: Dict[str, Any]) -> Dict[str, Any]:
    """What an extractor gets of one file: its header as the Library's index keeps it (a plain
    dict of JSON values; a metadata array too large for the index is left out)."""
    from .library import is_array_summary

    def plain(meta: Any) -> Any:
        if isinstance(meta, dict):
            return {k: plain(v) for k, v in meta.items() if not is_array_summary(v)}
        return meta

    return {
        "path": path, "name": summary.get("name") or "", "title": summary.get("title") or "",
        "description": summary.get("description") or "", "created": summary.get("created"),
        "id": summary.get("id"), "meta": plain(summary.get("meta") or {}),
        "axes": [{"name": a["name"], "label": a.get("label") or "", "unit": a.get("unit") or "",
                  "length": a.get("length")} for a in summary.get("axes") or []],
        "values": [{"name": v["name"], "label": v.get("label") or "", "unit": v.get("unit") or "",
                    "axes": list(v.get("axes") or []), "shape": list(v.get("shape") or []),
                    "complex": bool(v.get("complex"))} for v in summary.get("values") or []],
    }


def cell_of(value: Any, unit: str) -> Optional[Tuple[str, Optional[float], str]]:
    """A value an extractor returned as the index keeps it: (text, number, unit), None for no
    value; ValueError (in words) for anything else."""
    from .search import parse_number

    if value is None:
        return None
    if isinstance(value, bool):
        return ("yes" if value else "no"), float(value), ""
    if isinstance(value, (int, float)):
        return str(value), float(value), unit or ""
    if isinstance(value, str):
        n = parse_number(value)
        return value, (n[0] if n else None), (n[1] if n else "")
    raise ValueError(f"a {type(value).__name__} isn't a column's value: give a number, a text or None")


class Columns:
    """The extractors of the plugins that are on, the columns chosen, and the background thread
    that makes their values (one per viewer; `for_state`)."""

    def __init__(self, state: Any):
        self.state = state
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._stop = False
        self.rounds = 0                       # rounds done (tests wait for one)
        self._sizes: Dict[str, int] = {}      # extractor -> files per call now (smaller after a crash or time limit)

    # -- what there is, and what is shown

    def available(self) -> List[Dict[str, Any]]:
        """Every column the plugins that are on offer, in their order:
        [{id, plugin, plugin_name, version, extractor, name, title, unit, help}]."""
        plugins = self.state.plugins
        if not plugins.enabled:
            return []
        out = []
        for p in plugins.listing()["plugins"]:
            if not p["on"] or not p["manifest"]:
                continue
            for x in p["manifest"]["contributions"].get("extractors") or []:
                for c in x["columns"]:
                    cid = f"plugins.{p['id']}.{c['name']}"
                    if any(o["id"] == cid for o in out):
                        continue                  # (two extractors filling one column: the first)
                    out.append({"id": cid, "plugin": p["id"], "plugin_name": p["name"], "version": p["version"],
                                "extractor": x["name"], "name": c["name"], "title": c["title"],
                                "unit": c.get("unit") or "", "help": x.get("help")})
        return out

    def shown(self) -> Tuple[List[Dict[str, Any]], List[str]]:
        """(the chosen columns that are shown: each its `available` entry with its width; a note
        per chosen column that isn't, saying why). Looks for plugins only when columns are chosen."""
        chosen = self.state.config.plugin_columns()
        if not chosen:
            return [], []
        plugins = self.state.plugins
        if not plugins.enabled:
            return [], [f"{len(chosen)} Library column{'s' if len(chosen) != 1 else ''} from plugins "
                        f"{'aren' if len(chosen) != 1 else 'isn'}'t shown: plugins are off in this viewer "
                        "(Start without plugins, or --no-plugins)"]
        by_id = {a["id"]: a for a in self.available()}
        listing = {p["id"]: p for p in plugins.listing()["plugins"]}
        shown, notes = [], []
        for c in chosen:
            a = by_id.get(c["id"])
            if a is not None:
                shown.append({**a, "width": c["width"]})
                continue
            pid, name = PLUGIN_COLUMN_ID.match(c["id"]).groups()
            p = listing.get(pid)
            if p is None:
                why = f"there is no plugin {pid} in this viewer"
            elif not p["on"]:
                why = f"{p['name']} is off (Settings → Plugins)"
            else:
                why = f"{p['name']} {p['version']} has no column '{name}'"
            title = next((x.get("title") for x in ((p or {}).get("manifest") or {}).get("contributions", {}).get("library_columns", [])
                          if x.get("name") == name), None)
            called = f"{title} ({p['name']})" if title else c["id"]
            notes.append(f"The Library column {called} isn't shown: {why}. It comes back when the plugin offers it again.")
        return shown, notes

    def shown_ids(self) -> Dict[str, str]:
        """The shown columns and their extractors, {id: "<plugin-id>/<name>"} (the list's
        `plugin_columns`); starts the thread when there are any."""
        ids = {c["id"]: f"{c['plugin']}/{c['extractor']}" for c in self.shown()[0]}
        if ids:
            self.start()
        return ids

    def choose(self, columns: Any) -> List[Dict[str, Any]]:
        """Save the chosen columns (the page's list, in order); chosen columns that aren't shown now
        (their plugin off or missing) are kept after them, so turning a plugin off and on again
        loses no choice."""
        if not isinstance(columns, list):
            raise ValueError("columns must be a list of {id, width}")
        offered = {a["id"] for a in self.available()}
        given = {c.get("id") for c in columns if isinstance(c, dict)}
        unknown = [c for c in given if c not in offered]
        if unknown:
            raise ValueError(f"no plugin that is on offers the column {unknown[0]!r}: choose one the column menu lists")
        kept = [c for c in self.state.config.plugin_columns() if c["id"] not in offered and c["id"] not in given]
        saved = self.state.config.set_plugin_columns(list(columns) + kept)
        self.wake()
        return saved

    # -- making the values

    def start(self) -> None:
        with self._lock:
            if self._thread is None and not self._stop:
                self._thread = threading.Thread(target=self._run, name="lbd-plugin-columns", daemon=True)
                self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        with self._lock:
            self._stop = True
            thread, self._thread = self._thread, None
        self._wake.set()
        if thread is not None:
            thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop:
            try:
                self.run_once()
            except Exception:                         # noqa: BLE001 - said in the log; the next round tries again
                _log.exception("the Library's columns from plugins")
            self._wake.wait(LOOK_EVERY)
            self._wake.clear()

    def run_once(self) -> int:
        """Make the values still missing for the shown columns (every batch until none is left);
        returns how many files got values."""
        shown, _ = self.shown()
        n = 0
        extractors: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for c in shown:
            extractors.setdefault((c["plugin"], c["extractor"]), c)
        for (pid, name), c in extractors.items():
            while not self._stop:
                done = self._batch(pid, name, c["version"])
                if done is None:
                    break
                n += done
        self.rounds += 1
        return n

    def _batch(self, plugin_id: str, name: str, version: str) -> Optional[int]:
        """One batch of one extractor: None when nothing is left to do (or the plugin can't be
        called now: turned off meanwhile; tried again in the next round)."""
        from .plugin_host import PluginBusy, PluginCrashed, PluginFailure, PluginStartFailed, PluginStopped, PluginTimeout

        library, plugins = self.state.library, self.state.plugins
        extractor = f"{plugin_id}/{name}"
        size = self._sizes.get(extractor, BATCH)
        todo = library.plugin_pending(extractor, version, size)
        if not todo:
            return None
        try:
            found = plugins.get_on(plugin_id)
            x = found.manifest.contribution("extractors", name)
        except Exception:                             # noqa: BLE001 - off or gone since: not shown any more
            return None
        columns = {c.name: c for c in x.columns}
        keys = [f"{plugin_id}.{c}" for c in columns]
        where = f"{len(todo)} file{'s' if len(todo) != 1 else ''} in the Library, the first {todo[0][0]}"
        try:
            result = plugins.host.call(plugin_id, f"extractors/{name}",
                                       {"parameters": {"files": [header_of(p, s) for p, _, s in todo]},
                                        "settings": plugins.settings.for_call(found.manifest, "extractors")},
                                       where=where)
        except (PluginStopped, PluginBusy, PluginStartFailed):
            return None                               # off, stopping, busy, or its process didn't start: not the
            #                                           files' fault; tried again in the next round
        except (PluginTimeout, PluginCrashed) as e:
            if len(todo) > 1:                         # one file may be the cause: smaller calls, down to one file
                self._sizes[extractor] = max(1, len(todo) // 2)
                return 0
            library.put_plugin_values(extractor, version, keys, [(p, v, {}, str(e)) for p, v, _ in todo])
            return len(todo)
        except PluginFailure as e:
            library.put_plugin_values(extractor, version, keys, [(p, v, {}, str(e)) for p, v, _ in todo])
            return len(todo)
        except Exception as e:                        # noqa: BLE001 - refused (off since): said, tried again later
            _log.warning("Library columns of %s weren't made: %s", plugin_id, e)
            return None
        if size < BATCH:
            self._sizes[extractor] = min(BATCH, size * 2)     # it worked: back towards whole batches
        done = []
        value = result.value
        if not isinstance(value, list) or len(value) != len(todo):
            got = f"a list of {len(value)}" if isinstance(value, list) else f"a {type(value).__name__}"
            from lbd.plugins.calling import who
            why = (f"{who(found.name, found.version, x.title)} returned {got}, not one value per file "
                   f"({len(todo)}): its author can fix it")
            self._said(found, result.call_id, why)
            library.put_plugin_values(extractor, version, keys, [(p, v, {}, why) for p, v, _ in todo])
            return len(todo)
        for (path, file_version, _), row in zip(todo, value):
            values, error = {}, None
            try:
                if row is not None and not isinstance(row, dict):
                    raise ValueError(f"a {type(row).__name__} instead of {{column: value}}")
                for column, v in (row or {}).items():
                    if column not in columns:
                        raise ValueError(f"'{column}' isn't one of its columns ({', '.join(columns)})")
                    cell = cell_of(v, columns[column].unit or "")
                    if cell is not None:
                        values[f"{plugin_id}.{column}"] = cell
            except ValueError as e:
                from lbd.plugins.calling import who
                values, error = {}, f"{who(found.name, found.version, x.title)} gave {path}: {e}; its author can fix it"
                self._said(found, result.call_id, error)
            done.append((path, file_version, values, error))
        library.put_plugin_values(extractor, version, keys, done)
        return len(todo)

    def _said(self, found: Any, call_id: Optional[int], text: str) -> None:
        """A result LBD couldn't take: in the plugin's log, with the call."""
        try:
            self.state.plugins.logs.lbd_line(found.id, found.version, call_id, "Warning", text)
        except Exception:                             # noqa: BLE001 - a log that fails mustn't stop the column
            _log.warning("%s", text)


def for_state(state: Any) -> Columns:
    """The viewer's one `Columns` (made on first use; stopped by `AppState.close`)."""
    c = getattr(state, "_plugin_columns", None)
    if c is None:
        c = Columns(state)
        state._plugin_columns = c
    return c


def answer(state: Any) -> Dict[str, Any]:
    """`GET /api/library/plugin-columns`: the columns offered, those shown, and the notes."""
    cols = for_state(state)
    shown, notes = cols.shown()
    return {"available": cols.available(), "shown": shown, "notes": notes}
