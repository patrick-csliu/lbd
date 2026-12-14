"""Converters and readers in LBD Viewer (plan 30e, 3b): a plugin reads a foreign file, LBD writes.

- **Which files** (`converters_on`, `readers_on`): the converters and readers of the plugins that
  are on, matched by the file's ending and the manifest's signature (lbd.plugins.converting), never
  by running the plugin. The Library's scans list the files a converter takes (library.py's
  `convertible`); without plugins nothing is listed and the Library is as before.
- **Convert to .lbd…** (`plan`, then `convert`): `plan` says, per chosen file, which converters
  take it (a converter's `probe` runs here, on the chosen files only, at most `PROBE_LIMIT` s; a
  file over its `max_source_mb` is refused before) and whether it was **converted before** (by its
  SHA-256 or its name: the Library's index of `/meta/derived_from` and the destination folder).
  `convert` runs the converter in the plugin's long-work process as a job in the status bar's
  **Jobs** (progress, **Stop**: files done stay), one item per source. The plugin hands datasets;
  LBD saves each as a new `.lbd` (a temporary name, read back, renamed; never over another file)
  with the note of where it came from (`/meta/derived_from`). A file converted before is skipped
  unless the user said to convert it again: **never re-converted silently**.
- **Reading a foreign file** (`read_foreign`): the plugin's reader runs in its process and hands
  one dataset; LBD keeps it as an `.lbd` in its own folder (`<local data>/plugin-reads`, never next
  to the file) and Explore shows that copy, read-only. Nothing is written next to the file. One
  reading per file version at a time (two requests share it); the copies are kept within
  READS_KEPT files and READS_MAX_BYTES, never removing one open in Explore. A file no reader of a
  plugin that is on takes by its ending is left to LBD, as before (`read_foreign` gives None).

Every failure names the plugin, its version and the file, and says what to do; a plugin's own
failure carries its call (Show in Output).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
import time
import warnings
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import lbd
from lbd.plugins import converting as cv

from . import log
from .plugin_host import PluginFailure, PluginStopped
from .plugin_state import PluginRefused

PROBE_LIMIT = 2.0          # seconds a converter's probe may take per file (30c-host.md's table)
READS_KEPT = 20            # copies of foreign files read for Explore, kept in LBD's own folder
READS_MAX_BYTES = 2e9      # ... together at most this much (the newest first; those open in Explore always)
READ_RECENT = 60.0         # a copy used in the last minute is kept (a page is opening it)
BIG_COPY = 200e6           # a copy this large is said in the read-only note
PART = ".part"             # a copy being written (LBD's folder only)
STALE_PART = 600.0         # a part this old is left from a reading that stopped: removed


# ---- which plugins, which files --------------------------------------------------------------------


def plugins_on(plugins: Any) -> List[Any]:
    """The plugins that are on and usable (none when plugins are turned off)."""
    if plugins is None or not plugins.enabled:
        return []
    out = []
    for pid in sorted({f.id for f in plugins.found()}):
        try:
            found = plugins.get(pid)
        except PluginRefused:
            continue
        if found.usable and plugins.is_on(found):
            out.append(found)
    return out


def converters_on(plugins: Any) -> List[cv.Match]:
    """Every converter of the plugins that are on (for the Library's scans: their endings and
    signatures)."""
    return [cv.Match(p, c, "") for p in plugins_on(plugins) for c in p.manifest.contributions.converters]


def readers_on(plugins: Any, path: Path) -> List[cv.Match]:
    """The readers of the plugins that are on that open `path` (its ending and signature)."""
    return cv.matching(plugins_on(plugins), Path(path), "readers")


def with_readers(plugins: Any, convertible: Dict[str, Any]) -> Dict[str, Any]:
    """The Library's convertible files (library.py's `convertible`), each marked `reader`: whether
    a reader of a plugin that is on takes its ending, so the list of them can open it read-only in
    Explore (plan 35 §13; by the ending only: no file is read for this)."""
    if not convertible.get("files"):
        return convertible
    on = plugins_on(plugins)
    files = [{**f, "reader": bool(cv.matching(on, Path(f["path"]), "readers", signature=False))}
             for f in convertible["files"]]
    return {**convertible, "files": files}


def _who(found: Any, part: Any) -> str:
    from lbd.plugins.calling import who

    return who(found.name, found.version, part.title)


def _settings(plugins: Any, found: Any) -> Dict[str, Any]:
    return plugins.settings.for_call(found.manifest, "converters")


# ---- Convert to .lbd…: the plan -----------------------------------------------------------------------


def _probe(plugins: Any, m: cv.Match, path: Path) -> Optional[str]:
    """Run the converter's probe on `path` (at most PROBE_LIMIT s): None when it says yes, else why not."""
    if m.part.probe is None:
        return None
    try:
        r = plugins.host.call(m.plugin.id, f"converters/{m.part.name}",
                              {"parameters": {"path": str(path)}, "settings": _settings(plugins, m.plugin)}, {},
                              PROBE_LIMIT, None, where=str(path), run="probe")
    except PluginFailure as e:
        if e.kind == "timeout":
            return (f"{m.plugin.name} can't convert it: its check of the file took longer than "
                    f"{PROBE_LIMIT:g} s")
        return f"{m.plugin.name} can't convert it: {e}"
    if r.value is not True:
        return f"it isn't a file {_who(m.plugin, m.part)} reads (its check says no)"
    return None


def _too_big(m: cv.Match, path: Path) -> Optional[str]:
    limit = m.part.max_source_mb
    if limit is None:
        return None
    size = path.stat().st_size / 1e6
    return (f"it is {size:,.0f} MB; {_who(m.plugin, m.part)} takes files of at most {limit:g} MB"
            if size > limit else None)


def before_of(library: Any, path: Path, folder: Path, record: Dict[str, Any],
              notes: Optional[cv.FolderNotes] = None) -> cv.Before:
    """Earlier outputs of the source `record` describes: in the Library's index (when it reads
    files' details) and in the destination folder (`notes`: its notes, read once per job). The
    same file (its SHA-256) counts wherever its output is; a file of the same name only in the
    source's folder or the destination folder (another folder's is another file)."""
    candidates = [(Path(p), None) for p in (library.converted_from(record["sha256"], record["file"])
                                            if library is not None else [])]
    notes = notes if notes is not None else cv.FolderNotes()
    return cv.converted_before(record, candidates + notes.of(folder), near=[Path(path).parent, folder])


def _part_info(m: cv.Match) -> Dict[str, Any]:
    return {"ref": m.ref, "plugin": m.plugin.id, "plugin_name": m.plugin.name, "version": m.plugin.version,
            "name": m.part.name, "title": m.part.title, "help": m.part.help,
            "parameters": dict(m.part.parameters)}


def plan(plugins: Any, library: Any, paths: List[Path], to: Optional[Path] = None) -> Dict[str, Any]:
    """What converting `paths` would do, per file: {path, name, folder (where its new files go),
    converters (those that take it, each with its parameters), problem (why it can't be
    converted, or None), before (the words when it was converted before, or None), before_files}.
    No file is written."""
    on = plugins_on(plugins)
    rows = []
    notes = cv.FolderNotes()                       # each destination folder read once
    for path in paths:
        path = Path(path)
        folder = Path(to) if to is not None else path.parent
        row: Dict[str, Any] = {"path": str(path), "name": path.name, "folder": str(folder), "converters": [],
                               "problem": None, "before": None, "before_files": []}
        rows.append(row)
        if not path.is_file():
            row["problem"] = "it isn't a file (gone, or a folder)"
            continue
        by_suffix = cv.matching(on, path, "converters", signature=False)
        if not by_suffix:
            row["problem"] = "no converter of a plugin that is on takes files ending like this one"
            continue
        why = []
        for m in by_suffix:
            if not cv.signature_fits(path, m.part.signature):
                why.append(f"it isn't a file {_who(m.plugin, m.part)} reads (its start doesn't fit)")
                continue
            no = _too_big(m, path) or _probe(plugins, m, path)
            if no:
                why.append(no)
                continue
            row["converters"].append(_part_info(m))
        if not row["converters"]:
            row["problem"] = "; ".join(why)
            continue
        record = cv.source_record(path)
        before = before_of(library, path, folder, record, notes)
        if before:
            row["before"] = before.words(path.name)
            row["before_files"] = [str(p) for p in before.same + before.changed]
    return {"files": rows}


# ---- Convert to .lbd…: the conversion, as a job ---------------------------------------------------------


def _scratch_datasets(value: Any, who: str) -> List[Any]:
    """The worker's answer ([{name, lbd: the file's bytes, dated}]) as datasets read back from
    LBD's own scratch copies, made new (no id: a converted file is a new measurement)."""
    if not isinstance(value, list):
        raise cv.ConvertFailed(f"{who} gave an answer LBD can't take; it is a problem in the plugin",
                               cause=lbd.io.A_PLUGIN)
    out = []
    folder = Path(tempfile.mkdtemp(prefix="lbd-convert-"))
    try:
        for k, item in enumerate(value):
            path = folder / f"output-{k + 1}.lbd"
            path.write_bytes(bytes(item["lbd"]))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")       # read again from the new file, warnings said then
                d = lbd.load(path)
            out.append((cv.fresh(d), item.get("name"), bool(item.get("dated"))))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return out


def convert(plugins: Any, jobs: Any, library: Any, paths: List[Path], ref: str, parameters: Dict[str, Any],
            to: Optional[Path] = None, again: Optional[List[str]] = None,
            on_written: Optional[Callable[[Path], None]] = None) -> Dict[str, Any]:
    """Convert `paths` with the converter `ref` ("<plugin id>:<name>") and its `parameters`, as one
    job (owner: the plugin; an item per source). New files go next to each source (or into `to`).
    A source converted before is skipped unless its path is in `again`. Waits for the job to end
    and returns {job, files: [{path, state: done/skipped/failed/stopped, written, notes, error,
    call}], text: a summary in words}."""
    pid, _, name = ref.partition(":")
    found = plugins.get_on(pid)
    try:
        part = found.manifest.contribution("converters", name)
    except KeyError:
        raise PluginRefused(f"{found.name} has no converter named {name!r}", status=404) from None
    params = plugins.parameters(found, part, parameters or {})
    again_keys = {os.path.normcase(str(Path(p))) for p in (again or [])}
    notes = cv.FolderNotes()                       # each destination folder read once per job (review 30e #17)
    sources = [Path(p) for p in paths]
    rows: List[Dict[str, Any]] = [{"path": str(p), "state": "waiting", "written": [], "notes": [], "error": None,
                                   "call": None} for p in sources]
    who = _who(found, part)
    ended = threading.Event()

    def work(job: Any) -> None:
        try:
            for k, source in enumerate(sources):
                job.step(k / len(sources), f"{source.name} ({k + 1} of {len(sources)})")
                job.item_started(k)
                row = rows[k]
                row["state"] = "running"
                try:
                    skipped = _one(plugins, library, found, part, params, source, to, row, again_keys, job, on_written,
                                   notes)
                except PluginStopped:
                    row["state"] = "stopped"
                    raise
                except (PluginFailure, cv.ConvertFailed, PluginRefused, OSError, lbd.LBDError) as e:
                    row["state"], row["error"] = "failed", str(e)
                    row["call"] = getattr(e, "call_id", None) or row["call"]
                    job.item_failed(k, str(e))
                    continue
                row["state"] = "skipped" if skipped else "done"
                job.item_done(k, {"written": row["written"], "skipped": skipped})
                if row["written"]:                         # Jobs names the new files
                    job.items[k].text = "written as " + ", ".join(Path(p).name for p in row["written"])
            job.fraction = 1.0
        except PluginStopped:
            from .jobs import Cancelled

            raise Cancelled(f"{who}: stopped") from None
        finally:
            ended.set()

    job = jobs.start(f"Convert to .lbd: {part.title}", found.id, [p.name for p in sources], work)
    ended.wait()
    while job.state == "running":                  # the job's own thread says how it ended
        time.sleep(0.01)
    for row in rows:
        if row["state"] in ("waiting", "running"):
            row["state"] = "stopped"
    return {"job": job.id, "files": rows, "text": summary(rows)}


def _one(plugins: Any, library: Any, found: Any, part: Any, params: Dict[str, Any], source: Path,
         to: Optional[Path], row: Dict[str, Any], again_keys: set, job: Any,
         on_written: Optional[Callable[[Path], None]], notes: Optional[cv.FolderNotes] = None) -> Optional[str]:
    """Convert one source (the job's item); returns why it was skipped, or None when converted."""
    who = _who(found, part)
    if not source.is_file():
        raise cv.ConvertFailed(f"{source.name} isn't there any more; nothing was converted", cause=lbd.io.YOUR_ACTION)
    suffix = cv.suffix_of(source.name, part.suffixes)
    if suffix is None or not cv.signature_fits(source, part.signature):
        row["error"] = f"it isn't a file {who} reads"
        return row["error"]
    m = cv.Match(found, part, suffix)
    no = _too_big(m, source)
    if no:
        row["error"] = no
        return no
    folder = Path(to) if to is not None else source.parent
    record = cv.source_record(source)
    before = before_of(library, source, folder, record, notes)
    if before and os.path.normcase(str(source)) not in again_keys:
        row["error"] = before.words(source.name)
        return "converted before"
    call_id = plugins.host.new_call_id()
    row["call"] = call_id
    stop = threading.Event()

    def watch_stop() -> None:                      # Stop in Jobs: the call's cancel flag (its process ended 5 s later)
        while not stop.wait(0.1):
            if job.cancelled:
                try:
                    plugins.host.stop(call_id)
                except Exception:                  # it had ended meanwhile
                    pass
                return

    def heard(p: Any) -> None:
        if p.quiet is not None:
            job.text = p.text
        elif p.total > 0:
            job.text = f"{source.name}: {p.text}" if p.text else source.name

    threading.Thread(target=watch_stop, daemon=True).start()
    try:
        r = plugins.host.call(found.id, f"converters/{part.name}",
                              {"parameters": {"path": str(source), **params}, "settings": _settings(plugins, found)},
                              {}, None, heard, call_id=call_id, where=str(source))
    finally:
        stop.set()
    outputs = _scratch_datasets(r.value, who)
    note = cv.converted_note(record, f"{found.id}:{part.name}", found.version, params)
    if any(dated for _, _, dated in outputs):
        row["notes"].append(f"{who} didn't say when the data of {source.name} was made: the new file's date is "
                            f"the source file's.")
    row["notes"] += [f"{found.name}: {w}" if not w.startswith(found.name) else w for w in r.warnings]

    def written(p: Path) -> None:
        row["written"].append(str(p))
        if notes is not None:
            notes.add(p)
        if on_written is not None:
            on_written(p)

    w = cv.write_outputs([(d, name) for d, name, _ in outputs], source=source, folder=folder, suffix=suffix,
                         note=note, who=who, on_written=written)   # checked here too: the plugin's process ran its code (#19)
    row["notes"] += w.notes
    return None


def summary(rows: List[Dict[str, Any]]) -> str:
    """The conversion in one line: "2 files written, 1 skipped (converted before), 1 failed"."""
    written = sum(len(r["written"]) for r in rows)
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in ("skipped", "failed", "stopped")}
    parts = [f"{written} file{'s' if written != 1 else ''} written"]
    if counts["skipped"]:
        parts.append(f"{counts['skipped']} skipped")
    if counts["failed"]:
        parts.append(f"{counts['failed']} failed")
    if counts["stopped"]:
        parts.append(f"{counts['stopped']} stopped")
    return ", ".join(parts)


# ---- reading a foreign file for Explore ----------------------------------------------------------------


_SAID_READ_ONLY: set = set()                       # the copies whose note is in the log


class ReadCopy:
    """A foreign file read by a plugin's reader: LBD's own copy (an `.lbd` in its folder) and who
    read it."""

    def __init__(self, path: Path, copy: Path, found: Any, part: Any, warnings_: List[str]):
        self.path, self.copy, self.found, self.part, self.warnings = path, copy, found, part, warnings_

    def info(self) -> Dict[str, Any]:
        return {"plugin": self.found.id, "plugin_name": self.found.name, "version": self.found.version,
                "reader": self.part.name, "title": self.part.title, "note": self.note()}

    def say(self) -> None:
        """The note as an Info line of LBD's log, once for each copy: nothing is wrong, so it is no
        warning (F-3218)."""
        if self.copy not in _SAID_READ_ONLY:
            _SAID_READ_ONLY.add(self.copy)
            log.write("Info", self.note(), cause=None)

    def note(self) -> str:
        said = (f"{self.path.name} is shown read-only, as {_who(self.found, self.part)} "
                f"reads it: nothing is written to it or next to it. To keep it as LBD data, convert it to .lbd.")
        try:
            size = self.copy.stat().st_size
        except OSError:
            size = 0
        if size >= BIG_COPY:                       # LBD's own copy takes room on this computer: said
            said += (f" LBD keeps the data read in its own folder ({size / 1e6:,.0f} MB); older copies are removed "
                     f"when they take more than {READS_MAX_BYTES / 1e9:g} GB together.")
        return said


# One reading at a time per file version (`key`): two requests for the same file (the file head
# and Explore) wait for one plugin call and share its copy. A few locks, chosen by the key.
_KEY_LOCKS = [threading.Lock() for _ in range(16)]
_read_lock = threading.Lock()                      # tidying the folder


def _lock_for(key: str) -> threading.Lock:
    return _KEY_LOCKS[int(key[:8], 16) % len(_KEY_LOCKS)]


def read_foreign(plugins: Any, path: Path, folder: Path,
                 in_use: Callable[[], Any] = lambda: ()) -> Optional[ReadCopy]:
    """Read the foreign file `path` with the reader of a plugin that is on (its ending and
    signature): the plugin's dataset kept as an `.lbd` in LBD's `folder`, by the file's version
    (read again when the file changes). None when no reader of a plugin that is on takes files
    ending like this one (LBD opens it as it opens any file, and says what it says then); refused
    (PluginRefused) when a reader takes the ending but not this file. `in_use()`: LBD's copies
    open in Explore now (never removed while open)."""
    path = Path(path)
    on = plugins_on(plugins)
    if not cv.matching(on, path, "readers", signature=False):
        return None
    matches = cv.matching(on, path, "readers")
    if not matches:
        raise PluginRefused(f"{path.name} isn't an LBD file, and no reader of a plugin that is on opens it", status=404)
    m = matches[0]
    st = path.stat()
    key = hashlib.sha256(f"{os.path.normcase(str(path))}|{st.st_size}|{st.st_mtime_ns}|{m.ref}|"
                         f"{m.plugin.version}".encode()).hexdigest()[:24]
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{key}.lbd"
    with _lock_for(key):                           # the check, the plugin's call and the write: one at a time
        if copy.is_file():
            os.utime(copy)                         # used now: kept among the newest
            return ReadCopy(path, copy, m.plugin, m.part, [])
        r = plugins.host.call(m.plugin.id, f"readers/{m.part.name}",
                              {"parameters": {"path": str(path)}, "settings": _settings(plugins, m.plugin)}, {},
                              where=str(path))
        who = _who(m.plugin, m.part)
        if not isinstance(r.value, list) or len(r.value) != 1:
            raise cv.ConvertFailed(f"{who} gave an answer LBD can't take; it is a problem in the plugin",
                                   cause=lbd.io.A_PLUGIN)
        fd, name = tempfile.mkstemp(dir=folder, prefix=f"{key}.", suffix=PART)   # a name of its own
        tmp = Path(name)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(bytes(r.value[0]["lbd"]))
            os.replace(tmp, copy)
        except BaseException:
            _remove_quietly(tmp)
            raise
    with _read_lock:
        _keep_newest(folder, [copy, *in_use()])
    return ReadCopy(path, copy, m.plugin, m.part, list(r.warnings))


def _remove_quietly(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _keep_newest(folder: Path, keep: Any = ()) -> None:
    """Remove LBD's older copies: at most READS_KEPT of them, together at most READS_MAX_BYTES
    (the newest first), but never one in `keep` (open in Explore) or used in the last READ_RECENT s
    (a page opening it now). A part left by a reading that stopped (the viewer ended meanwhile) is
    removed after STALE_PART s."""
    now = time.time()
    kept = {os.path.normcase(str(p)) for p in keep}
    for part in [*folder.glob(f"*{PART}"), *folder.glob("*.lbd.tmp-*"), *folder.glob("~*.tmp")]:     # (.tmp-<pid>: an earlier LBD's)
        try:
            if now - part.stat().st_mtime > STALE_PART:
                part.unlink()
        except OSError:
            pass
    copies = []
    for p in folder.glob("*.lbd"):
        try:
            st = p.stat()
        except OSError:
            continue
        copies.append((st.st_mtime, st.st_size, p))
    count = total = 0
    for mtime, size, p in sorted(copies, key=lambda c: c[0], reverse=True):
        if (os.path.normcase(str(p)) in kept or now - mtime < READ_RECENT
                or (count < READS_KEPT and total + size <= READS_MAX_BYTES)):
            count, total = count + 1, total + size
            continue
        try:
            p.unlink()
        except OSError:                            # open elsewhere now: removed another time
            pass
