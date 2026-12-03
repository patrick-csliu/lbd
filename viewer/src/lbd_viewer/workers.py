"""Worker processes for work that may run too long (plan 23, decision 7).

A figure with an extreme setting (ten million histogram bins, a hundred thousand typed ticks) can
draw for minutes, and Python can't stop a thread in the middle of matplotlib. So such work runs in
a small pool of long-lived worker processes instead of the server process:

- `Pool(size)` keeps `size` processes (two by default), each started once, with matplotlib and
  LBD's plotting already imported, so a task starts at once.
- `pool.run(task, *args, limit=…, what=…)` runs `task(*args)` in a free worker and returns its
  value (`Result.value`) and the warnings it raised (`Result.warnings`, as (category, text)).
  The task and its arguments are pickled: a function at the top level of a module, and small
  arguments (a file's path, not its data: the worker reads the file itself).
- An exception in the task is raised again here, the same type with the same message (the
  worker's traceback is added as a note, for the log).
- A task still running after `limit` seconds has its process ended at once and replaced by a new
  one: `TaskTimeout`. The pool keeps answering.
- A worker that stops by itself (out of memory, a crash in a library) is replaced too:
  `WorkerCrashed`, with its exit code.
- While every worker is busy, a task waits for one, at most `limit` seconds: `PoolBusy`.

Each worker ends itself when the viewer is gone (killed or crashed), so it never stays behind
holding memory or keeping files open. `shared()` is the viewer's one pool.
"""

from __future__ import annotations

import multiprocessing
import os
import pickle
import signal
import threading
import time
import traceback
import warnings
from typing import Any, Callable, List, NamedTuple, Optional, Tuple

import lbd.io

SIZE = 2                 # worker processes of the viewer's pool (decision 7)
PARENT_CHECK = 2.0       # seconds between a worker's checks that the viewer still runs
END_WAIT = 5.0           # seconds a worker being ended may take before it is killed


class WorkerError(Exception):
    """Base of the pool's own errors (not the task's)."""

    cause = lbd.io.LBD_BUG      # plan 30 §3d.2


class TaskTimeout(WorkerError):
    """The task ran longer than its limit; its worker was ended and replaced."""

    cause = lbd.io.YOUR_ACTION      # plan 30 §3d.2

    def __init__(self, what: str, limit: float):
        super().__init__(f"{what} took longer than {limit:g} s and was stopped")
        self.what, self.limit = what, limit


class WorkerCrashed(WorkerError):
    """The worker stopped by itself while running the task (out of memory, a crash in a library)."""

    cause = lbd.io.THE_COMPUTER      # plan 30 §3d.2

    def __init__(self, what: str, exitcode: Optional[int]):
        super().__init__(f"the process {what} stopped unexpectedly (exit code {exitcode})")
        self.what, self.exitcode = what, exitcode


class PoolBusy(WorkerError):
    """No worker became free within the limit (every worker busy with other tasks)."""

    cause = lbd.io.THE_COMPUTER      # plan 30 §3d.2

    def __init__(self, what: str, limit: float):
        super().__init__(f"every worker was busy for {limit:g} s, so {what} didn't start")
        self.what, self.limit = what, limit


class Result(NamedTuple):
    value: Any
    warnings: List[Tuple[type, str]]       # (category, message) of each warning the task raised


# ---- inside a worker -----------------------------------------------------------------------

def _warm() -> None:
    """What every task needs, loaded once when the worker starts: matplotlib (no windows) and
    LBD's plotting, plus one tiny figure so fonts are found before the first real one."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    import lbd.plot.render  # noqa: F401

    fig = plt.figure(figsize=(1, 1))
    fig.text(0.5, 0.5, "0")
    fig.savefig(io.BytesIO(), format="svg")
    plt.close(fig)


def _watch_parent(parent_pid: int) -> None:
    """End this worker when the viewer that started it is gone. Its start time is compared too, so
    another program that got the same process number later doesn't keep the worker alive."""
    import psutil

    def started() -> Optional[float]:
        try:
            return psutil.Process(parent_pid).create_time()
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            return None

    first = started()
    while True:
        if first is None or started() != first:
            os._exit(0)                               # nothing of a worker's to save
        time.sleep(PARENT_CHECK)


def _sendable(exc: BaseException) -> BaseException:
    """The task's exception as it can travel back: itself, with the worker's traceback as a note,
    or (an exception that can't be pickled and unpickled) a RuntimeError with the same text."""
    note = "in the worker process:\n" + "".join(traceback.format_exception(exc)).rstrip()
    try:
        back = pickle.loads(pickle.dumps(exc))
        if type(back) is type(exc) and str(back) == str(exc):
            exc.add_note(note)
            return exc
    except Exception:
        pass
    out = RuntimeError(f"{type(exc).__name__}: {exc}")
    out.add_note(note)
    return out


def _serve(conn: Any, parent_pid: int, warm: bool) -> None:
    """A worker's life: get a task, run it, send back ("ok", value, warnings) or ("error",
    exception, warnings), until the pipe closes."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)       # Ctrl+C in a console is the viewer's to answer
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    threading.Thread(target=_watch_parent, args=(parent_pid,), name="watch-viewer", daemon=True).start()
    import lbd.io

    lbd.io.OLDER_PART_WORDS = "viewer"                # the viewer's words for older parts (R-9)
    if warm:
        try:
            _warm()
        except Exception:                             # the first task says what is wrong
            pass
    while True:
        try:
            task, args, kwargs = conn.recv()
        except (EOFError, OSError):
            return                                    # the pool closed this worker
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                answer: Tuple[str, Any] = ("ok", task(*args, **kwargs))
            except BaseException as e:               # noqa: BLE001 - every error goes back to the viewer
                answer = ("error", _sendable(e))
        said = [(w.category, str(w.message)) for w in caught]
        try:
            conn.send((*answer, said))
        except Exception as e:                        # a value that can't be pickled
            conn.send(("error", RuntimeError(f"the result couldn't be sent back from the worker: {e}"), said))


# ---- the pool, in the viewer --------------------------------------------------------------

class _Worker:
    def __init__(self, ctx: Any, warm: bool):
        self.conn, child = ctx.Pipe()
        self.process = ctx.Process(target=_serve, args=(child, os.getpid(), warm), name="lbd-worker", daemon=True)
        self.process.start()
        child.close()

    def end(self) -> None:
        """Stop the process now (also in the middle of a task: workers only read files)."""
        try:
            self.process.terminate()
            self.process.join(END_WAIT)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(END_WAIT)
        finally:
            self.conn.close()


class Pool:
    """`size` worker processes, started when first needed (or by `start()`)."""

    def __init__(self, size: int = SIZE, warm: bool = True):
        self.size, self.warm = size, warm
        self._ctx = multiprocessing.get_context("spawn")     # the same on every system; no forked threads
        self._idle: List[_Worker] = []
        self._count = 0                                       # workers alive: idle + busy
        self._cond = threading.Condition()
        self._closed = False
        self.replaced = 0                                     # workers ended and replaced (tests, the log)

    def start(self) -> None:
        """Start every worker now (they warm up in the background), so the first task needn't wait."""
        with self._cond:
            while not self._closed and self._count < self.size:
                self._idle.append(_Worker(self._ctx, self.warm))
                self._count += 1
            self._cond.notify_all()

    def _take(self, what: str, limit: float) -> _Worker:
        deadline = time.monotonic() + limit
        with self._cond:
            while True:
                if self._closed:
                    raise WorkerError("the viewer is stopping")
                if self._idle:
                    return self._idle.pop()
                if self._count < self.size:
                    self._count += 1
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    raise PoolBusy(what, limit)
                self._cond.wait(left)
        try:
            return _Worker(self._ctx, self.warm)
        except BaseException:
            with self._cond:
                self._count -= 1
                self._cond.notify()
            raise

    def _give_back(self, w: _Worker) -> None:
        with self._cond:
            if self._closed:
                w.end()
                return
            self._idle.append(w)
            self._cond.notify()

    def _replace(self, w: _Worker) -> None:
        """End `w` and start a new worker in its place (it warms up while nothing waits for it)."""
        w.end()
        self.replaced += 1
        with self._cond:
            self._count -= 1
        if not self._closed:
            self.start()

    def run(self, task: Callable[..., Any], *args: Any, limit: float, what: str = "the task",
            **kwargs: Any) -> Result:
        """Run `task(*args, **kwargs)` in a worker: its value and warnings, or its exception
        raised here. `what` names the work in messages ("drawing the figure of a.lbd")."""
        w = self._take(what, limit)
        try:
            w.conn.send((task, args, kwargs))
        except BaseException:                         # nothing was sent (pickled first): the worker is fine
            self._give_back(w)
            raise
        try:
            done = w.conn.poll(limit)
        except (EOFError, OSError):
            done = True                               # gone: recv says so below
        if not done:
            self._replace(w)
            raise TaskTimeout(what, limit)
        try:
            status, payload, said = w.conn.recv()
        except (EOFError, OSError):
            w.process.join(END_WAIT)
            code = w.process.exitcode
            self._replace(w)
            raise WorkerCrashed(what, code) from None
        except Exception as e:                        # an answer that can't be unpickled here
            self._give_back(w)
            raise WorkerError(f"the answer of {what} couldn't be read: {type(e).__name__}: {e}") from None
        self._give_back(w)
        if status == "error":
            raise payload
        return Result(payload, said)

    def close(self) -> None:
        """End every worker (the viewer is stopping); a task running now ends with WorkerCrashed."""
        with self._cond:
            self._closed = True
            idle, self._idle = self._idle, []
            self._cond.notify_all()
        for w in idle:
            w.end()


# ---- tasks ---------------------------------------------------------------------------------

class MemoryRefused(Exception):
    """The memory rule refused a read in a worker (memory.need): `ask` True when it is more than
    the free memory and the page may ask "Try anyway", False when it is more than the maximum
    set. The viewer turns it back into AskFirst / ExploreError (those don't travel: their
    arguments aren't all in `args`)."""

    cause = lbd.io.THE_COMPUTER      # plan 30 §3d.2

    def __init__(self, message: str, need: int = 0, free: int = 0, ask: bool = False):
        super().__init__(message, need, free, ask)
        self.need, self.free, self.ask = need, free, ask

    def __str__(self) -> str:
        return str(self.args[0])


def draw_figure(path: str, spec: Any, style: Any, fmt: str, display: bool, creator: str, saved: bool,
                whole: bool, budget: dict) -> Tuple[bytes, dict]:
    """A Figure-page picture or export, drawn in a worker (F-208): the worker reads the file
    itself. `whole`: the values fit in memory (the viewer decided, memory.fits), so they are
    loaded whole; else they are read by part, and each part read asks the memory rule first
    with the viewer's `budget` ({"maximum": bytes unused under the maximum set or None, "free":
    bytes free, "always_whole", "permitted": the user chose Try anyway}) (F-212)."""
    from lbd.plot import render as rnd

    from . import memory

    load = None
    if not whole:
        free = int(budget["free"])
        m = memory.Memory(maximum=budget["maximum"], system=lambda: (free, free),
                          always_whole=int(budget["always_whole"]))
        cache = memory.PartCache(m)
        what = f"drawing the figure of {os.path.basename(path)}"

        def check(nbytes: int) -> None:
            from .explore import AskFirst, ExploreError

            try:
                with memory.permitted(bool(budget["permitted"])):
                    memory.need(nbytes, what, m)
            except AskFirst as e:
                raise MemoryRefused(str(e), e.need, e.free, ask=True) from None
            except ExploreError as e:
                raise MemoryRefused(str(e)) from None

        def load(p: str, names: Any) -> Any:
            return memory.load_values(p, names, "", cache, whole=False, check=check)

    return rnd.render_file(path, spec, style, fmt=fmt, display=display, creator=creator, warn_unused=False,
                           load=load, saved=saved)


_shared: dict = {}
_shared_lock = threading.Lock()


def shared() -> Pool:
    """The viewer's pool of workers (figures, exports, search patterns)."""
    with _shared_lock:
        if "pool" not in _shared:
            _shared["pool"] = Pool()
        return _shared["pool"]


def close_shared() -> None:
    with _shared_lock:
        pool = _shared.pop("pool", None)
    if pool is not None:
        pool.close()
