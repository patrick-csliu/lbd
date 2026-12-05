"""A plugin's long call as a job (plan 30 §3b decision 6; plan 30d, step 2c): the one list of jobs
(jobs.py, the status bar's **Jobs**) shows it with its progress and **Stop**.

A page's call of a plugin's command, file action or action on several selected files (work the
user starts: `JOB_KINDS`) runs in the request's thread as every call does. Once it has run for
`JOB_AFTER` seconds, or as soon as it reports progress (`ctx.progress`), it is listed in Jobs:
titled by the contribution, its owner the plugin's id, its progress and words the plugin's. A
quick call is never listed, so the status bar looks as before.

**Per-item results:** a call given files (the parameter LBD fills with `x-lbd-kind = "file"` or
`"files"`) is a job over those files: one item per file, named by the file's name. The plugin
says how each one ended with `ctx.row(path, "done" | "skipped" | "failed", text)`; an item it
names that LBD didn't give is added. Items it said nothing about are done when the call worked,
stopped when it was stopped. A call that hasn't reported progress for 30 s says so in its job
(the host's note), beside **Stop**.

**Stop** in Jobs stops the call by its number (`Plugins.stop`, as `POST /api/plugins/{id}/stop`):
the plugin's next `ctx.progress()` or `ctx.check_cancel()` raises Cancelled, and its process is
ended 5 s later if it goes on. The job ends as the call did: done, stopped, or failed with the
plugin's words (the job keeps the call's number: the page's Show in Output filters the plugin's
log to it). The call's own answer (or failure) goes to the page that asked, unchanged.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import lbd.io

from . import jobs as jobs_
from . import plugin_outputs
from .plugin_host import PluginStopped, Progress
from .plugin_worker import SCREEN_SAVES

JOB_KINDS = ("commands", "file_actions", "actions", "exporters", "automations")
JOB_AFTER = 1.0          # seconds a call runs before it is listed in Jobs (sooner when it reports progress)
ITEMS_MAX = 10_000       # items a plugin's job lists (names of its own past it: one "more items" line; review #19)
TEXT_MAX = 300           # characters of an item's name or text (the page's MESSAGE_MAX)


class _Run:
    """One call that may become a job: listed when `show` is first called (the timer, a progress
    report), never after the call ended. `files`: the files it was given (its job's items)."""

    def __init__(self, jobs: jobs_.Jobs, plugins: Any, plugin_id: str, call_id: int, title: str,
                 files: Sequence[str] = ()):
        self.jobs, self.plugins, self.plugin_id, self.call_id, self.title = jobs, plugins, plugin_id, call_id, title
        self.files = [str(f) for f in files]
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.job: Optional[jobs_.Job] = None
        self.progress: Optional[Progress] = None
        self.rows: List[Dict[str, str]] = []          # items that ended before the job was listed
        self.failure: Optional[str] = None
        self.stopped = False
        self.named: Optional[Dict[str, int]] = None    # the job's items by name (ctx.row)
        self.more: Optional[int] = None                # the "more items not shown" item, and how many
        self.dropped = 0
        self.said: set = set()                         # the items the plugin said how they ended (ctx.row)

    def show(self) -> None:
        with self.lock:
            if self.job is not None or self.done.is_set():
                return
            # the call number is on the job before the pages first see it (Show in Output)
            self.job = self.jobs.start(self.title, self.plugin_id, [Path(f).name for f in self.files], self._wait,
                                       check=lambda running, job: setattr(job, "call", self.call_id))
            progress, rows, self.rows = self.progress, self.rows, []
        for row in rows:
            self._row(self.job, row)
        if progress is not None:
            self._step(self.job, progress)

    def on_progress(self, progress: Progress) -> None:
        """A report of the call (the plugin host's thread): how far it is, or how an item ended."""
        with self.lock:
            job = self.job
            if progress.row is not None:
                self.said.add(progress.row["item"])
                if job is None:
                    self.rows.append(progress.row)
            else:
                self.progress = progress
        if job is None:
            self.show()
        elif progress.row is not None:
            self._row(job, progress.row)
        else:
            self._step(job, progress)

    def with_warnings(self, warnings: List[str]) -> None:
        """The call worked with warnings: each item it said nothing about is "done with warnings"
        (in its text), so the job doesn't look as if all went well (review 30e #8)."""
        if self.job is None:
            return                       # a quick call, never listed: its warnings are in its answer
        text = "done with warnings: " + "; ".join(warnings)
        for f in self.files:
            if f not in self.said:
                self.on_progress(Progress(self.call_id, 0.0, 0.0, "", row={"item": f, "status": "done", "text": text}))

    def _row(self, job: jobs_.Job, row: Dict[str, str]) -> None:
        """How one item ended (`ctx.row`): found by the path LBD gave (or its name); another name is
        a new item of the job."""
        item = row["item"]
        if self.named is None:
            self.named = {}
            for i, it in enumerate(job.items):
                self.named.setdefault(it.name, i)
        if item in self.files:
            k: Optional[int] = self.files.index(item)
        else:                            # a file's name, or a name of the plugin's own (seen before, or new)
            k = self.named.get(_cut(item))
        if k is None:
            if len(job.items) >= ITEMS_MAX:          # a plugin naming items without end: counted, not listed
                self.dropped += 1
                if self.more is None:
                    self.more = job.add_item("more items")
                job.item_skipped(self.more, f"{self.dropped} more items, not shown (a job lists at most {ITEMS_MAX})")
                return
            k = self.named[_cut(item)] = job.add_item(_cut(item))
        status, text = row["status"], _cut(row["text"])
        if status == "failed":
            job.item_failed(k, text or "failed")
        elif status == "skipped":
            job.item_skipped(k, text or "skipped")
        else:
            job.items[k].text = text
            job.item_done(k, text or None)

    @staticmethod
    def _step(job: jobs_.Job, p: Progress) -> None:
        fraction = p.done / p.total if p.total > 0 else None
        try:
            job.step(None if fraction is None else max(0.0, min(1.0, fraction)), p.text or None)
        except jobs_.Cancelled:
            pass                         # Stop was pressed: _wait stops the call

    def _wait(self, job: jobs_.Job) -> None:
        """The job's work: wait for the call to end; Stop pressed in Jobs stops the call."""
        asked = False
        while not self.done.wait(0.1):
            if job.cancelled and not asked:
                asked = True
                try:
                    self.plugins.stop(self.plugin_id, self.call_id)
                except Exception:        # it had ended meanwhile: the call's end says how
                    pass
        if self.stopped:
            raise jobs_.Cancelled(f"{self.title}: stopped")
        if self.failure is not None:
            raise jobs_.Failed(self.failure)
        job.fraction = 1.0


def _cut(text: str) -> str:
    return text if len(text) <= TEXT_MAX else text[:TEXT_MAX - 1] + "…"


def given_files(contribution: Any, args: Any) -> List[str]:
    """The files a call is given: the value of its parameter LBD fills (`x-lbd-kind` "file" or
    "files"), as a list; none when it declares none (or the page left it out: refused later)."""
    if not isinstance(args, dict):
        return []
    for key, schema in (getattr(contribution, "parameters", None) or {}).items():
        kind = schema.get("x-lbd-kind") if isinstance(schema, dict) else None
        value = args.get(key)
        if kind == "files" and isinstance(value, list):
            return [str(v) for v in value if isinstance(v, str)]
        if kind == "file" and isinstance(value, str):
            return [value]
    return []


# The kinds a page calls through the one call route (POST /api/plugins/{id}/call, and so a screen's
# `lbd.call`). The others run only from their own place, where LBD adds its part (an exporter's
# target, an automation's output folder, a converter's new file, an analysis's data): review 30e #5.
# An analysis is always given the data Explore shows (a grid LBD makes, per trace, in its range),
# which a page or a screen can't give: called here it is refused in LBD's words, never run without
# its data and blamed on the plugin (plan 30h, finding 5).
PAGE_KINDS = ("commands", "file_actions", "actions", "views", "library_sections", "inspector_tabs", "status_items")
OWN_PLACES = {"converters": "Convert to .lbd… in the Library (or `lbd convert`)",
              "readers": "opening its kind of file in the Library or Explore",
              "exporters": "Figure → Export or Explore's Save as CSV dialog",
              "automations": "turning the automation on for a folder (Settings → Plugins)",
              "operations": "Explore → Processing → + Add operation", "value_forms": "Explore's complex values list",
              "analyses": "Explore → Processing → Analysis, with the data shown there",
              "extractors": "the Library's columns"}


def check_page_call(found: Any, kind: str, name: str, args: Any, allowed: Callable[[str], Path]) -> None:
    """A page's call through the one call route, checked before anything runs: only `PAGE_KINDS`
    (the others: "use <its place> instead"), and every file LBD fills in (`x-lbd-kind` "file" or
    "files") inside your folders (`allowed`: the server's check_allowed, which refuses with 403),
    not a folder, and for a file action one with its endings (a data file, `.lbd` or being
    measured, when it declares none): review 30e #4. A file that isn't there is the plugin's to
    say in its job (a file moved meanwhile). Raises PluginRefused saying why; nothing runs then."""
    from lbd.plugins.manifest import DRAWING_KINDS, Contributions

    from .plugin_state import PluginRefused

    if kind not in Contributions.model_fields:
        return                                    # not a kind: the call says so in its words
    try:
        contribution = found.manifest.contribution(kind, name)
    except (KeyError, AttributeError):
        return                                    # no such kind or contribution: the call says so in its words
    if kind not in PAGE_KINDS:
        place = OWN_PLACES.get(kind, "a figure, as it draws" if kind in DRAWING_KINDS else "its own place")
        raise PluginRefused(f"{found.name}'s {contribution.title} ({kind}) isn't called this way: LBD runs it from "
                            f"{place}; use that instead")
    endings = list(getattr(contribution, "suffixes", None) or []) or [".lbd", ".lbd.writing"]
    files: List[Any] = []
    for key, schema in (getattr(contribution, "parameters", None) or {}).items():
        by = schema.get("x-lbd-kind") if isinstance(schema, dict) else None
        if by in ("file", "files") and isinstance(args, dict) and key in args:
            value = args[key]
            files += value if by == "files" and isinstance(value, list) else [value]
    for f in files:
        if not isinstance(f, str):
            raise PluginRefused(f"{found.name}'s {contribution.title} is given files by their paths (text), not "
                                f"{type(f).__name__}; it wasn't run")
        p = allowed(f)
        if p.is_dir():
            raise PluginRefused(f"{p.name} is a folder, not a file; {found.name}'s {contribution.title} wasn't run")
        if kind == "file_actions" and not any(p.name.lower().endswith(e.lower()) for e in endings):
            raise PluginRefused(f"{found.name}'s {contribution.title} works on files ending in {', '.join(endings)}; "
                                f"{p.name} isn't one, so it wasn't run")


def _no_edits(plugins: Any, found: Any, result: Any) -> None:
    """An automation's results or metadata changes for a file (FileResults, MetaProposal): never
    written (an automation never edits a file), said as a warning of the call and in its log."""
    from lbd.plugins.api import FileResults, MetaProposal

    value = result.value
    handed = [value] if isinstance(value, (FileResults, MetaProposal)) else         [v for v in value if isinstance(v, (FileResults, MetaProposal))] if isinstance(value, list) else []
    if not handed:
        return
    files = ", ".join(sorted({Path(str(h.file)).name for h in handed}))
    text = (f"{found.name} {found.version}: an automation never edits a file, so what it handed back to write into "
            f"{files} wasn't written")
    result.warnings.append(text)
    try:
        plugins.logs.lbd_line(found.id, found.version, result.call_id, "Warning", text)
    except Exception:                    # noqa: BLE001 - the warning is in the call's answer and its job anyway
        pass


def _summaries_failed(failed: List[Exception], saved: List[str]) -> Exception:
    """One error for the summaries that couldn't be written, naming those that were."""
    text = " ".join(str(e).rstrip(".") + "." for e in failed)
    if saved:
        text += f" Written: {', '.join(saved)}."
    e = plugin_outputs.OutputRefused(text)
    e.cause = lbd.io.THE_COMPUTER if isinstance(failed[0], OSError) else lbd.io.cause_of(failed[0])
    return e


def call(plugins: Any, jobs: jobs_.Jobs, plugin_id: str, kind: str, name: str, args: Dict[str, Any],
         call_id: Optional[int] = None, after: float = JOB_AFTER, files: Optional[Sequence[str]] = None,
         title: Optional[str] = None, summary_folder: Optional[Path] = None, **lbd_part: Any) -> Any:
    """`plugins.call(...)`, listed in Jobs while it runs long (for `JOB_KINDS`; others as they are).
    `files`: the job's items (default: the files the call is given, `given_files`); `title`: the
    job's (default: the contribution's); `lbd_part`: LBD's own part of the call (`given`,
    `writable`, `protect`, `where`: plugin_state.Plugins.call, which also makes the files the call
    is given read-only for it, whatever they are: review 30e #7).

    An automation hands nothing back to write into a file (it never edits one): results or
    metadata changes it returns are refused with a warning (review #8); a call's warnings show
    on its job's items ("done with warnings").

    The summaries the call asked for (`ctx.save_summary`) are written by LBD once it worked
    (plugin_outputs.write_summary: beside the first file, or into `summary_folder`), their paths
    in the result's `saved`; one that can't be written fails the call (and its job) saying why."""
    if kind not in JOB_KINDS:
        return plugins.call(plugin_id, kind, name, args, call_id=call_id, **lbd_part)
    found = plugins.get_on(plugin_id)
    try:
        contribution = found.manifest.contribution(kind, name)
    except KeyError:                     # refused by the call below, in its own words
        return plugins.call(plugin_id, kind, name, args, call_id=call_id, **lbd_part)
    title = title or contribution.title
    if kind == "actions":
        after = 0.0                      # an action on several files is a job over them from its start
    if call_id is None:
        call_id = plugins.new_call_id()
    run = _Run(jobs, plugins, plugin_id, call_id, title, given_files(contribution, args) if files is None else files)
    timer = threading.Timer(after, run.show)
    timer.daemon = True
    timer.start()
    try:
        result = plugins.call(plugin_id, kind, name, args, call_id=call_id, on_progress=run.on_progress, **lbd_part)
        given = given_files(contribution, args) if files is None else list(files)
        # the parameters its note keeps: the files LBD filled in are its sources (names only, never folders)
        schema = getattr(contribution, "parameters", None) or {}
        params = {k: v for k, v in args.items() if (schema.get(k) or {}).get("x-lbd-kind") not in ("file", "files")}
        failed: List[Exception] = []
        if getattr(result, "summaries", None) and lbd_part.get("summaries") is False:     # past the worker's refusal
            raise plugin_outputs.OutputRefused(f"{found.name} {found.version}: {SCREEN_SAVES}; nothing was written")
        for summary in getattr(result, "summaries", None) or []:    # each on its own: one failing keeps the others
            try:
                result.saved.append(str(plugin_outputs.write_summary(summary, found, f"{kind}/{name}", params, given,
                                                                     summary_folder, getattr(result, "seed", None))))
            except (plugin_outputs.OutputRefused, OSError, lbd.io.LBDError) as e:
                failed.append(e)
        if getattr(result, "summaries", None):
            result.summaries = []                    # written: the page gets their paths (`saved`)
        if failed:                                   # the call fails, naming what was written too (review #14)
            raise _summaries_failed(failed, result.saved)
        if kind == "automations":
            _no_edits(plugins, found, result)
            run.show()                   # an automation is a job from its start (`after` 0)
        if getattr(result, "warnings", None):
            run.with_warnings(list(result.warnings))
        return result
    except PluginStopped:
        run.stopped = True
        raise
    except Exception as e:               # the job says it failed, in the same words as the answer
        run.failure = str(e)
        raise
    finally:
        timer.cancel()
        run.done.set()
