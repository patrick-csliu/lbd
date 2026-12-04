"""A plugin's long call as a job (plan 30 §3b decision 6; plan 30d, step 2c): the one list of jobs
(jobs.py, the status bar's **Jobs**) shows it with its progress and **Stop**.

A page's call of a plugin's command, file action or action on several selected files (work the
user starts: `JOB_KINDS`) runs in the request's thread as every call does. Once it has run for
`JOB_AFTER` seconds, or as soon as it reports progress (`ctx.progress`), it is listed in Jobs:
titled by the contribution, its owner the plugin's id, its progress and words the plugin's. A
quick call is never listed, so the status bar looks as before.

**Stop** in Jobs stops the call by its number (`Plugins.stop`, as `POST /api/plugins/{id}/stop`):
the plugin's next `ctx.progress()` or `ctx.check_cancel()` raises Cancelled, and its process is
ended 5 s later if it goes on. The job ends as the call did: done, stopped, or failed with the
plugin's words (the job keeps the call's number: the page's Show in Output filters the plugin's
log to it). The call's own answer (or failure) goes to the page that asked, unchanged.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from . import jobs as jobs_
from .plugin_host import PluginStopped, Progress

JOB_KINDS = ("commands", "file_actions", "actions")
JOB_AFTER = 1.0          # seconds a call runs before it is listed in Jobs (sooner when it reports progress)


class _Run:
    """One call that may become a job: listed when `show` is first called (the timer, a progress
    report), never after the call ended."""

    def __init__(self, jobs: jobs_.Jobs, plugins: Any, plugin_id: str, call_id: int, title: str):
        self.jobs, self.plugins, self.plugin_id, self.call_id, self.title = jobs, plugins, plugin_id, call_id, title
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.job: Optional[jobs_.Job] = None
        self.progress: Optional[Progress] = None
        self.failure: Optional[str] = None
        self.stopped = False

    def show(self) -> None:
        with self.lock:
            if self.job is not None or self.done.is_set():
                return
            # the call number is on the job before the pages first see it (Show in Output)
            self.job = self.jobs.start(self.title, self.plugin_id, [], self._wait,
                                       check=lambda running, job: setattr(job, "call", self.call_id))
            progress = self.progress
        if progress is not None:
            self._step(self.job, progress)

    def on_progress(self, progress: Progress) -> None:
        """A report of the call (the plugin host's thread)."""
        with self.lock:
            self.progress = progress
            job = self.job
        if job is None:
            self.show()
        else:
            self._step(job, progress)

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


def call(plugins: Any, jobs: jobs_.Jobs, plugin_id: str, kind: str, name: str, args: Dict[str, Any],
         call_id: Optional[int] = None, after: float = JOB_AFTER) -> Any:
    """`plugins.call(...)`, listed in Jobs while it runs long (for `JOB_KINDS`; others as they are)."""
    if kind not in JOB_KINDS:
        return plugins.call(plugin_id, kind, name, args, call_id=call_id)
    found = plugins.get_on(plugin_id)
    try:
        title = found.manifest.contribution(kind, name).title
    except KeyError:                     # refused by the call below, in its own words
        return plugins.call(plugin_id, kind, name, args, call_id=call_id)
    if call_id is None:
        call_id = plugins.new_call_id()
    run = _Run(jobs, plugins, plugin_id, call_id, title)
    timer = threading.Timer(after, run.show)
    timer.daemon = True
    timer.start()
    try:
        return plugins.call(plugin_id, kind, name, args, call_id=call_id, on_progress=run.on_progress)
    except PluginStopped:
        run.stopped = True
        raise
    except Exception as e:               # the job says it failed, in the same words as the answer
        run.failure = str(e)
        raise
    finally:
        timer.cancel()
        run.done.set()
