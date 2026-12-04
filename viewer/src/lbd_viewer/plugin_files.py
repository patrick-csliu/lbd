"""Converters and readers in LBD Viewer (plan 30e, 3b): a plugin reads a foreign file, LBD writes.

- **Which files** (`converters_on`, `readers_on`): the converters and readers of the plugins that
  are on, matched by the file's ending and the manifest's signature (lbd.plugins.converting), never
  by running the plugin. The Library's scans list the files a converter takes (library.py's
  `convertible`); without plugins nothing is listed and the Library is as before.
- **Convert to .lbd…** (`plan`, then `convert`): `plan` says, per chosen file, which converters
  take it (a converter's `probe` runs here, on the chosen files only, at most `PROBE_LIMIT` s; a
  file over its `max_source_mb` is refused before) and whether it was **converted before** (by its
  SHA-256 or its name: the Library's index of `/meta/converted_from` and the destination folder).
  `convert` runs the converter in the plugin's long-work process as a job in the status bar's
  **Jobs** (progress, **Stop**: files done stay), one item per source. The plugin hands datasets;
  LBD saves each as a new `.lbd` (a temporary name, read back, renamed; never over another file)
  with the note of where it came from (`/meta/converted_from`). A file converted before is skipped
  unless the user said to convert it again: **never re-converted silently**.
- **Reading a foreign file** (`read_foreign`): the plugin's reader runs in its process and hands
  one dataset; LBD keeps it as an `.lbd` in its own folder (`<local data>/plugin-reads`, never next
  to the file) and Explore shows that copy, read-only. Nothing is written next to the file.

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

from .plugin_host import PluginFailure, PluginStopped
from .plugin_state import PluginRefused

PROBE_LIMIT = 2.0          # seconds a converter's probe may take per file (30c-host.md's table)
READS_KEPT = 20            # copies of foreign files read for Explore, kept in LBD's own folder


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


def _who(found: Any, part: Any) -> str:
    return f"{found.name} {found.version} ({part.title})"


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


def before_of(library: Any, path: Path, folder: Path, record: Dict[str, Any]) -> cv.Before:
    """Earlier outputs of the source `record` describes: in the Library's index (when it reads
    files' details) and in the destination folder."""
    candidates = [(Path(p), None) for p in (library.converted_from(record["sha256"], record["file"])
                                            if library is not None else [])]
    return cv.converted_before(record, candidates + cv.folder_candidates(folder))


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
        before = before_of(library, path, folder, record)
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
                    skipped = _one(plugins, library, found, part, params, source, to, row, again_keys, job, on_written)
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
         on_written: Optional[Callable[[Path], None]]) -> Optional[str]:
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
    before = before_of(library, source, folder, record)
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
        if on_written is not None:
            on_written(p)

    w = cv.write_outputs([(d, name) for d, name, _ in outputs], source=source, folder=folder, suffix=suffix,
                         note=note, who=who, check=False, on_written=written)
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


class ReadCopy:
    """A foreign file read by a plugin's reader: LBD's own copy (an `.lbd` in its folder) and who
    read it."""

    def __init__(self, path: Path, copy: Path, found: Any, part: Any, warnings_: List[str]):
        self.path, self.copy, self.found, self.part, self.warnings = path, copy, found, part, warnings_

    def info(self) -> Dict[str, Any]:
        return {"plugin": self.found.id, "plugin_name": self.found.name, "version": self.found.version,
                "reader": self.part.name, "title": self.part.title}

    def note(self) -> str:
        return (f"{self.path.name} is shown read-only, as {self.found.name} {self.found.version} ({self.part.title}) "
                f"reads it: nothing is written to it or next to it. To keep it as LBD data, convert it to .lbd.")


_read_lock = threading.Lock()


def read_foreign(plugins: Any, path: Path, folder: Path) -> ReadCopy:
    """Read the foreign file `path` with the reader of a plugin that is on (its ending and
    signature): the plugin's dataset kept as an `.lbd` in LBD's `folder`, by the file's version
    (read again when the file changes). Refused (PluginRefused) when no reader takes it."""
    path = Path(path)
    matches = readers_on(plugins, path)
    if not matches:
        raise PluginRefused(f"{path.name} isn't an LBD file, and no reader of a plugin that is on opens it", status=404)
    m = matches[0]
    st = path.stat()
    key = hashlib.sha256(f"{os.path.normcase(str(path))}|{st.st_size}|{st.st_mtime_ns}|{m.ref}|"
                         f"{m.plugin.version}".encode()).hexdigest()[:24]
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{key}.lbd"
    if copy.is_file():
        os.utime(copy)                             # used now: kept among the newest
        return ReadCopy(path, copy, m.plugin, m.part, [])
    r = plugins.host.call(m.plugin.id, f"readers/{m.part.name}",
                          {"parameters": {"path": str(path)}, "settings": _settings(plugins, m.plugin)}, {},
                          where=str(path))
    who = _who(m.plugin, m.part)
    if not isinstance(r.value, list) or len(r.value) != 1:
        raise cv.ConvertFailed(f"{who} gave an answer LBD can't take; it is a problem in the plugin",
                               cause=lbd.io.A_PLUGIN)
    tmp = folder / f"{key}.lbd.tmp-{os.getpid()}"
    tmp.write_bytes(bytes(r.value[0]["lbd"]))
    with _read_lock:
        os.replace(tmp, copy)
        _keep_newest(folder)
    return ReadCopy(path, copy, m.plugin, m.part, list(r.warnings))


def _keep_newest(folder: Path) -> None:
    copies = sorted(folder.glob("*.lbd"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in copies[READS_KEPT:]:
        try:
            old.unlink()
        except OSError:                            # open in Explore now: removed another time
            pass
