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
- A task may report how far it is: it calls `progress(fraction, text)` (in the worker), and the
  viewer gets each report through `run(…, on_progress=…)` while the task runs (plan 30, 0d2).
- A task may be stopped: `run(…, stop=…)` asks `stop()` a few times a second; once it says so (or
  `on_progress` raises, as a stopped job's `step` does), the worker is asked to stop: the task's
  next `progress` call raises there, and a task that doesn't call it within `END_WAIT` seconds has
  its process ended and replaced. `run` then raises `TaskStopped` (or what `on_progress` raised).

Each worker ends itself when the viewer is gone (killed or crashed), so it never stays behind
holding memory or keeping files open. `shared()` is the viewer's pool for drawing; long work (a
plugin's batch, updating many files) runs in a lane of its own, `shared("long")`, so it never
waits behind drawing and drawing never waits behind it.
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
LANES = {"draw": SIZE, "long": 1}   # the shared pools: drawing, and long work (plan 30, 0d2)
POLL_STEP = 0.2          # seconds between the checks of `stop` while a task runs
ENDED_STEP = 1.0         # seconds between the checks of whether LBD ended the worker (close(end_busy))
STOP = "stop"            # the message asking a worker's task to stop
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


class TaskStopped(WorkerError):
    """The task was stopped (Stop) before it finished."""

    def __init__(self, what: str):
        super().__init__(f"{what} was stopped")
        self.what = what


class Result(NamedTuple):
    value: Any
    warnings: List[Tuple[type, str]]       # (category, message) of each warning the task raised


# ---- inside a worker -----------------------------------------------------------------------

_conn: Any = None        # in a worker: the pipe to the viewer


class _StopAsked(Exception):
    """Raised in the worker by `progress` once the viewer asked the task to stop."""


def progress(fraction: Optional[float] = None, text: Optional[str] = None) -> None:
    """For a task running in a worker: tell the viewer how far it is (0 … 1; None: not known) and
    what it does now. Raises if the viewer asked the task to stop (let it pass: the task ends).
    Outside a worker (a task called directly) it does nothing."""
    if _conn is None:
        return
    _conn.send(("progress", fraction, text))
    if _conn.poll() and _conn.recv() == STOP:
        raise _StopAsked("stopped")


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
    exception, warnings), until the pipe closes. While it runs, the task may send ("progress",
    fraction, text) (`progress`)."""
    global _conn
    _conn = conn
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
            message = conn.recv()
        except (EOFError, OSError):
            return                                    # the pool closed this worker
        if message == STOP:                           # asked after the task had ended: nothing to stop
            continue
        task, args, kwargs = message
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
        self.ended = False                            # end() was called: a task waiting on it stops waiting

    def end(self) -> None:
        """Stop the process now (also in the middle of a task: workers only read files)."""
        self.ended = True
        try:
            self.process.terminate()
            self.process.join(END_WAIT)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(END_WAIT)
        finally:
            try:
                self.conn.close()
            except OSError:                           # closed already: ended by close(end_busy) while its task ran
                pass


class Pool:
    """`size` worker processes, started when first needed (or by `start()`)."""

    def __init__(self, size: int = SIZE, warm: bool = True):
        self.size, self.warm = size, warm
        self._ctx = multiprocessing.get_context("spawn")     # the same on every system; no forked threads
        self._idle: List[_Worker] = []
        self._count = 0                                       # workers alive: idle + busy
        self._cond = threading.Condition()
        self._closed = False
        self._busy: set = set()                               # workers running a task now
        self.ended_busy = False                               # close(end_busy=True): their tasks were ended by LBD
        self.replaced = 0                                     # workers ended and replaced (tests, the log)

    def start(self) -> None:
        """Start every worker now (they warm up in the background), so the first task needn't wait."""
        with self._cond:
            while not self._closed and self._count < self.size:
                self._idle.append(_Worker(self._ctx, self.warm))
                self._count += 1
            self._cond.notify_all()

    def _take(self, what: str, limit: Optional[float], stop: Optional[Callable[[], bool]] = None) -> _Worker:
        deadline = None if limit is None else time.monotonic() + limit
        with self._cond:
            while True:
                if self._closed:
                    raise WorkerError("the viewer is stopping")
                if self._idle:
                    return self._idle.pop()
                if self._count < self.size:
                    self._count += 1
                    break
                if stop is not None and stop():
                    raise TaskStopped(what)
                left = None if deadline is None else deadline - time.monotonic()
                if left is not None and left <= 0:
                    raise PoolBusy(what, limit or 0.0)
                self._cond.wait(POLL_STEP if stop is not None and (left is None or left > POLL_STEP) else left)
        try:
            return _Worker(self._ctx, self.warm)
        except BaseException:
            with self._cond:
                self._count -= 1
                self._cond.notify()
            raise

    @property
    def busy(self) -> bool:
        """A worker is running a task now (work that can wait leaves the pool to it)."""
        with self._cond:
            return bool(self._busy)

    def _give_back(self, w: _Worker) -> None:
        with self._cond:
            self._busy.discard(w)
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
            self._busy.discard(w)
            self._count -= 1
        if not self._closed:
            self.start()

    def run(self, task: Callable[..., Any], *args: Any, limit: Optional[float], what: str = "the task",
            on_progress: Optional[Callable[[Optional[float], Optional[str]], None]] = None,
            stop: Optional[Callable[[], bool]] = None, drop_if: Optional[Callable[[], bool]] = None,
            **kwargs: Any) -> Result:
        """Run `task(*args, **kwargs)` in a worker: its value and warnings, or its exception
        raised here. `what` names the work in messages ("drawing the figure of a.lbd").
        `limit`: seconds it may wait for a worker and then run (None: no limit, for long work that
        can be stopped). `on_progress(fraction, text)`: each report of the task's `progress`.
        `stop()`: True once the task is to stop (TaskStopped). `drop_if()`: True once the task is
        no longer wanted (a newer figure of the same page replaced it): asked only while it waits
        for a free worker (TaskStopped); once started it runs to its end, as stopping a drawing
        that doesn't ask ends its worker, and a new one takes a second or two to start."""
        waiting = stop if drop_if is None else (drop_if if stop is None else (lambda: stop() or drop_if()))
        w = self._take(what, limit, waiting)
        with self._cond:
            self._busy.add(w)
        try:
            w.conn.send((task, args, kwargs))
        except BaseException:                         # nothing was sent (pickled first): the worker is fine
            self._give_back(w)
            raise
        deadline = None if limit is None else time.monotonic() + limit
        while True:
            left = None if deadline is None else deadline - time.monotonic()
            if left is not None and left <= 0:
                self._replace(w)
                raise TaskTimeout(what, limit or 0.0)
            step = ENDED_STEP if stop is None else POLL_STEP
            wait = step if left is None else min(left, step)
            try:
                ready = w.conn.poll(wait) or w.ended  # (ended by LBD: on macOS a pipe closed meanwhile may
            except (EOFError, OSError):               # never wake the wait)
                ready = True                          # gone: recv says so below
            if stop is not None and stop():
                self._stop(w)
                raise TaskStopped(what)
            if not ready:
                continue
            try:
                status, payload, said = w.conn.recv()
            except (EOFError, OSError):
                w.process.join(END_WAIT)
                code = w.process.exitcode
                self._replace(w)
                raise WorkerCrashed(what, code) from None
            except Exception as e:                    # an answer that can't be unpickled here
                self._give_back(w)
                raise WorkerError(f"the answer of {what} couldn't be read: {type(e).__name__}: {e}") from None
            if status != "progress":
                break
            if on_progress is not None:
                try:
                    on_progress(payload, said)
                except BaseException:                 # a stopped job's step: the task stops too
                    self._stop(w)
                    raise
        self._give_back(w)
        if status == "error":
            raise payload
        return Result(payload, said)

    def _stop(self, w: _Worker) -> None:
        """Ask the task in `w` to stop; once it has ended the worker is free again. A task that
        doesn't end within END_WAIT seconds has its process ended and replaced."""
        try:
            w.conn.send(STOP)
            end = time.monotonic() + END_WAIT
            while True:
                left = end - time.monotonic()
                if left <= 0 or not w.conn.poll(left):
                    break
                if w.conn.recv()[0] != "progress":    # the task's answer: it has ended
                    self._give_back(w)
                    return
        except Exception:                             # gone, or an answer that can't be read
            pass
        self._replace(w)

    def close(self, end_busy: bool = False) -> None:
        """End every worker (the viewer is stopping): the idle ones now, a busy one when its task
        hands it back. `end_busy`: the busy ones now too (a plugin's drawing workers when the
        plugin is turned off or removed, plugin_draw.py); their tasks raise WorkerCrashed, and
        `ended_busy` says it was LBD's doing."""
        with self._cond:
            self._closed = True
            idle, self._idle = self._idle, []
            busy = list(self._busy) if end_busy else []
            self.ended_busy = self.ended_busy or bool(busy)
            self._cond.notify_all()
        for w in idle + busy:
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
                whole: bool, budget: dict, off: Optional[dict] = None) -> Tuple[bytes, dict]:
    """A Figure-page picture or export, drawn in a worker (F-208): the worker reads the file
    itself. `whole`: the values fit in memory (the viewer decided, memory.fits), so they are
    loaded whole; else they are read by part, and each part read asks the memory rule first
    with the viewer's `budget` ({"maximum": bytes unused under the maximum set or None, "free":
    bytes free, "always_whole", "permitted": the user chose Try anyway}) (F-212). `off`: the
    plugins turned off (plugin_draw.turned_off), for the words about a part of one."""
    from lbd.plot import plugin_parts, render as rnd

    from . import memory

    plugin_parts.in_viewer(off or {})        # a plugin's part not here: said in the viewer's words (plan 30)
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


def shared(lane: str = "draw") -> Pool:
    """The viewer's pool of workers for `lane`: "draw" (figures and their exports) or "long"
    (long work, which never waits behind drawing nor drawing behind it)."""
    if lane not in LANES:
        raise ValueError(f"no worker lane '{lane}': choose one of {', '.join(LANES)}")
    key = "pool" if lane == "draw" else lane
    with _shared_lock:
        if key not in _shared:
            _shared[key] = Pool(LANES[lane])
        return _shared[key]


def close_shared() -> None:
    """End every shared pool's workers (the viewer is stopping)."""
    with _shared_lock:
        pools = list(_shared.values())
        _shared.clear()
    for pool in pools:
        pool.close()
