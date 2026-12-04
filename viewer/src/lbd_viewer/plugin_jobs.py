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
from typing import Any, Dict, List, Optional, Sequence

from . import jobs as jobs_
from . import plugin_outputs
from .plugin_host import PluginStopped, Progress

JOB_KINDS = ("commands", "file_actions", "actions", "exporters", "automations")
JOB_AFTER = 1.0          # seconds a call runs before it is listed in Jobs (sooner when it reports progress)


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

    def _row(self, job: jobs_.Job, row: Dict[str, str]) -> None:
        """How one item ended (`ctx.row`): found by the path LBD gave (or its name); another name is
        a new item of the job."""
        item = row["item"]
        if item in self.files:
            k: Optional[int] = self.files.index(item)
        else:                            # a file's name, or a name of the plugin's own (seen before, or new)
            k = next((i for i, it in enumerate(job.items) if it.name == item), None)
        if k is None:
            k = job.add_item(item)
        status, text = row["status"], row["text"]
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


def call(plugins: Any, jobs: jobs_.Jobs, plugin_id: str, kind: str, name: str, args: Dict[str, Any],
         call_id: Optional[int] = None, after: float = JOB_AFTER, files: Optional[Sequence[str]] = None,
         title: Optional[str] = None, summary_folder: Optional[Path] = None, **lbd_part: Any) -> Any:
    """`plugins.call(...)`, listed in Jobs while it runs long (for `JOB_KINDS`; others as they are).
    `files`: the job's items (default: the files the call is given, `given_files`); `title`: the
    job's (default: the contribution's); `lbd_part`: LBD's own part of the call (`given`,
    `writable`, `where`: plugin_state.Plugins.call).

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
        for summary in getattr(result, "summaries", None) or []:
            result.saved.append(str(plugin_outputs.write_summary(summary, found, f"{kind}/{name}", params, given,
                                                                 summary_folder, getattr(result, "seed", None))))
        if getattr(result, "summaries", None):
            result.summaries = []                    # written: the page gets their paths (`saved`)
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
