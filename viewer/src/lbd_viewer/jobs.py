"""One jobs system (plan 30, step 0d): long work that runs in the background, listed in one
place, with its progress and a way to stop it.

The jobs are (one list, plan 30 §3b decision 6): Explore's Save as CSV (export.py), a plugin's long
work (plugin_jobs.py), updating files to a style preset (server.py, the Styles page, §3c). Nothing
else is a job: the large-file summary (summaries.py) shows its status on its own page.

- `Jobs.start(title, owner, items, work)` runs `work(job)` in a thread of its own and returns the
  `Job` at once. `owner` says whose work it is ("LBD", or a plugin's id); `items` names the parts
  of the work (the files written, the files changed), each with its own result.
- The work reports how far it is with `job.step(fraction, text)` (0 … 1, and optionally what it
  does now); after Stop, the next `step` raises `Cancelled`, so the work ends there.
- Each item has its own state and result: `job.each(fn)` runs `fn(item)` for every item in turn,
  keeps each one's result, and a failing item is recorded with its error while the others go on.
  Work that does its items itself calls `item_started`, `item_done` and `item_failed`.
- Stop keeps what is finished: the items done keep their results; the others are "stopped".
- Work that runs in another process uses `job.in_worker(task, …)`: the task runs in the long-work
  lane of LBD's workers (workers.py), its `workers.progress` reports become the job's, and Stop
  stops it there too.
- How a job ended: "done", "stopped", or "failed" (the work raised; its error is kept, as text that
  says what happened). Ended jobs are listed for `KEEP_DONE` seconds more, so the page can say so.
- `Jobs.revision` grows each time the list changes in a way a page shows (a job started or ended,
  an item finished): `on_change(revision)` is called then (the server tells the pages through the
  long poll, `pages.py`); progress alone doesn't count (the page asks /api/jobs while a job runs).
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

import lbd.io

from . import workers
from .summaries import Cancelled
from .summaries import Job as _Progress

KEEP_DONE = 120.0           # seconds an ended job is still listed

log = logging.getLogger("lbd_viewer")

__all__ = ["Cancelled", "Failed", "Item", "Job", "Jobs", "KEEP_DONE"]


class Failed(Exception):
    """Work that failed, with words already written for the user (a plugin's failure, said in the
    plugin's name): the job's error is these words as they are. Only a plugin's work fails so
    (plugin_jobs.py), so its cause is a plugin."""

    cause = lbd.io.A_PLUGIN


class Item:
    """One part of a job: "waiting", "running", "done", "skipped", "failed" or "stopped", with its
    result (done), its error (failed), and a few words for the page (`text`: what a done item
    found, why one was skipped; a plugin's `ctx.row`)."""

    def __init__(self, name: str):
        self.name = name
        self.state = "waiting"
        self.result: Any = None
        self.error: Optional[str] = None
        self.text = ""

    def info(self) -> Dict[str, Any]:
        return {"name": self.name, "state": self.state, "error": self.error, **({"text": self.text} if self.text else {})}


class Job(_Progress):
    """A job: its title, owner and items, how far it is, and how it ended.

    The progress part (fraction, `step`, `cancel`, the time it has run) is the same as a large-file
    summary's (summaries.Job), so code that reports progress works the same for both."""

    def __init__(self, title: str, owner: str, items: Sequence[str], path: str = "",
                 on_change: Callable[[], None] = lambda: None):
        super().__init__(path, title)
        self.id = secrets.token_urlsafe(6)
        self.title, self.owner = title, owner
        self.items = [Item(str(n)) for n in items]
        self.text = ""                     # what the work does now (its last progress message)
        self.state = "running"             # running, done, stopped, failed
        self.error: Optional[str] = None
        self.ended: Optional[float] = None
        self.call: Optional[int] = None      # a plugin's job: its call's number (plugin_jobs.py; Show in Output)
        self._on_change = on_change

    # -- for the work --------------------------------------------------------------------------

    def step(self, fraction: Optional[float] = None, text: Optional[str] = None) -> None:
        """How far the work is (0 … 1; None: unchanged) and what it does now; raises Cancelled
        once the job was stopped."""
        super().step(self.fraction if fraction is None else fraction)
        if text is not None:
            self.text = str(text)

    def item_started(self, k: int) -> None:
        self.items[k].state = "running"

    def item_done(self, k: int, result: Any = None) -> None:
        item = self.items[k]
        item.state, item.result = "done", result
        self._on_change()

    def item_failed(self, k: int, error: str) -> None:
        item = self.items[k]
        item.state, item.error = "failed", str(error)
        self._on_change()

    def item_skipped(self, k: int, why: str) -> None:
        """An item the work left out on purpose (a file being measured, one it can't use): not a
        failure, its reason shown."""
        item = self.items[k]
        item.state, item.text = "skipped", str(why)
        self._on_change()

    def add_item(self, name: str) -> int:
        """An item the work names while it runs (a plugin's `ctx.row` of a name of its own); its index."""
        self.items.append(Item(str(name)))
        return len(self.items) - 1

    def each(self, fn: Callable[[Item], Any]) -> None:
        """Run `fn(item)` for every item in turn: each one's result kept, a failing item recorded
        with its error while the others go on; Stop ends it before the next item."""
        for k, item in enumerate(self.items):
            self.step(k / len(self.items))
            self.item_started(k)
            try:
                result = fn(item)
            except (Cancelled, workers.TaskStopped):
                raise
            except Exception as e:             # said in the item: nothing fails silently
                self.item_failed(k, _said(e))
            else:
                self.item_done(k, result)
        self.fraction = 1.0                    # every item finished: done, even if Stop came just now

    def in_worker(self, task: Callable[..., Any], *args: Any, what: str, **kwargs: Any) -> "workers.Result":
        """Run `task(*args, **kwargs)` in the long-work lane of LBD's workers: its progress
        reports (`workers.progress`) are this job's; Stop stops it (raises Cancelled or
        workers.TaskStopped, which end the job as stopped). Its value and warnings."""
        return workers.shared("long").run(task, *args, limit=None, what=what, on_progress=self.step,
                                          stop=lambda: self.cancelled, **kwargs)

    # -- for the list --------------------------------------------------------------------------

    def stop(self) -> None:
        """Stop the work at its next step (what is finished stays)."""
        self.cancel()

    @property
    def results(self) -> Dict[str, Any]:
        """The result of each item done, by name."""
        return {i.name: i.result for i in self.items if i.state == "done"}

    def info(self) -> Dict[str, Any]:
        return {"id": self.id, "title": self.title, "owner": self.owner, "state": self.state,
                "fraction": round(self.fraction, 4), "text": self.text,
                "seconds": round((self.ended or time.monotonic()) - self.started, 1),
                "error": self.error, "items": [i.info() for i in self.items], "stopping": self.cancelled,
                "call": self.call}


def _said(e: BaseException) -> str:
    """An error as the user reads it: the message of a known kind (a refusal, a file that can't be
    written), else its type too, so a bug is recognised as one."""
    known = isinstance(e, (ValueError, OSError, Failed))
    return str(e) if known else f"{type(e).__name__}: {e}"


class Jobs:
    """The viewer's one list of jobs."""

    def __init__(self, on_change: Callable[[int], None] = lambda revision: None,
                 keep_done: float = KEEP_DONE):
        self._lock = threading.Lock()
        self._jobs: Dict[str, Job] = {}
        self.revision = 0
        self.on_change = on_change
        self.keep_done = keep_done

    def _changed(self) -> None:
        with self._lock:
            self.revision += 1
            revision = self.revision
        try:
            self.on_change(revision)
        except Exception:                     # telling the pages must never break the work: logged
            log.exception("the pages couldn't be told that the jobs changed")

    def start(self, title: str, owner: str, items: Sequence[str], work: Callable[[Job], Any],
              path: str = "", check: Optional[Callable[[List[Job], Job], None]] = None) -> Job:
        """Run `work(job)` in the background. `check(running, job)` sees the jobs running now and
        the new one while no other job starts: it may refuse the start (raise) or note the job."""
        job = Job(title, owner, items, path, on_change=self._changed)
        with self._lock:
            self._forget_old()
            if check is not None:
                check([j for j in self._jobs.values() if j.state == "running"], job)
            self._jobs[job.id] = job

        def run() -> None:
            try:
                work(job)
                state = "done"
            except (Cancelled, workers.TaskStopped):
                state = "stopped"
            except Exception as e:             # shown to the user: nothing fails silently
                job.error, state = _said(e), "failed"
            for item in job.items:                 # items the work didn't finish itself
                if state == "done" and item.state in ("waiting", "running"):
                    item.state = "done"
                elif state == "failed" and item.state == "running":
                    item.state, item.error = "failed", job.error
                elif item.state in ("waiting", "running"):
                    item.state = "stopped"
            job.ended = time.monotonic()
            job.state = state
            self._changed()

        threading.Thread(target=run, name=f"job-{job.id}", daemon=True).start()
        self._changed()
        return job

    def _forget_old(self) -> None:
        now = time.monotonic()
        for k in [k for k, j in self._jobs.items() if j.ended is not None and now - j.ended > self.keep_done]:
            del self._jobs[k]

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> List[Dict[str, Any]]:
        """Every job running, and those ended in the last KEEP_DONE seconds, oldest first."""
        with self._lock:
            self._forget_old()
            jobs = list(self._jobs.values())
        return [j.info() for j in jobs]

    def stop(self, job_id: str) -> bool:
        """Stop a running job; False if there is no such job running."""
        job = self.get(job_id)
        if job is None or job.state != "running":
            return False
        job.stop()
        return True

    def wait(self, job_id: str, timeout: float = 30.0) -> Dict[str, Any]:
        """For tests: until the job has ended; its info."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            job = self.get(job_id)
            if job is None:
                raise KeyError(job_id)
            if job.state != "running":
                return job.info()
            time.sleep(0.01)
        raise TimeoutError(job_id)
