"""A plugin's own process: where its code runs (plan 30, §0.1, §0.2; the host is plugin_host.py).

One process per plugin (the user's choice B4), started by `plugin_host.PluginHost` on first use.
It speaks **JSON-RPC 2.0** over a `multiprocessing` pipe:

- LBD sends the request `call` (`{"call", "contribution", "function", "args", "arrays", ...}`;
  with `"load_only": true`, LBD's check call: the function's module is imported, nothing called) and
  the notifications `cancel` (Stop), `release` (LBD has copied the result's shared memory) and
  `protect` (`{"paths"}`: what the plugin's running calls, in either of its processes, are given:
  read-only here too until LBD sends the next `protect`).
- The worker sends the notifications `ready` (started and warmed), `started` (the plugin's module
  is imported: the call's time limit starts), `progress`, `row` (one item of long work ended:
  `ctx.row`), `log` and `warn` while a call runs, and
  then the response: `result` (`{"value", "arrays"}`) or `error` (`{"code", "message", "data"}`).

Only JSON values and arrays cross the pipe, so a plugin can never hand LBD code. Each message is
one JSON frame; the arrays it names follow it: up to `SMALL` bytes as raw buffers through the
pipe, larger ones through **shared memory** (named in the message; the sender keeps it until the
other side has copied it). `encode`/`decode` turn values into that form and back: JSON values,
numpy arrays (anywhere in lists and dicts) and the data types of `lbd.plugins` (`Grid`,
`Quantity`, `Number`, `Curve`, `Mark`, `Analysis`, `FileResults`, `MetaProposal`). That code is
`lbd.plugins.calling` (with LBD's preparation of a call, which the host and Explore do), shared
with `lbd.plugins.testing`, so a plugin's own tests cross the same way.

Before the plugin's code is imported the worker installs **the file watcher** (`lbd.plugins.watch.Watch`): an audit
hook that refuses changing a measurement file (`.lbd`, `.lbd.writing`) or anything in a data
folder: opening it for writing (or to be deleted when closed), deleting, renaming or moving it,
cutting it short (truncate), a hard link to it, changing its permissions or times, making a folder
in a data folder, and deleting a folder that is or holds one; and `h5py.File` wrapped the same way
(HDF5 opens files in C, which the audit hook doesn't see), with the other files HDF5 opens; and
reading or changing LBD's own files (`setup["lbd_places"]`) or connecting to the viewer's own port
(`setup["viewer_port"]`) or another running viewer's (`setup["viewer_records"]`, `["viewer_marks"]`). The plugin gets a PermissionError; LBD
shows "<plugin> tried to write into <file> …" (or delete, rename or move, cut short, …) and the
plugin's log gets the details. The same hook notes internet use a plugin didn't declare (a Warning
in its log). It is a tripwire for mistakes, not a lock: compiled code can get around it.

The worker is a daemon (it never outlives the viewer), so `multiprocessing` can't start Python
worker processes in it: `_no_python_processes` says so in words (`ProcessRefused`).

This module imports nothing at the top beyond Python's own small modules (a test checks it): a
bare worker starts in about 0.15 s; numpy, matplotlib and `lbd.plot` are loaded by `_warm`.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Any, Callable, Dict, List, Optional

PARENT_CHECK = 2.0               # seconds between the worker's checks that the viewer still runs

# JSON-RPC 2.0 error codes of a call (the range -32000…-32099 is the server's own)
PLUGIN_ERROR = -32001            # the plugin raised PluginError: a message for the user
CANCELLED = -32002               # Stop: the plugin raised Cancelled
FAULT = -32003                   # any other exception: a fault in the plugin
BAD_RESULT = -32004              # a result that can't cross the pipe (not JSON values and arrays)
LOAD = -32005                    # importing the plugin's module failed
NO_METHOD = -32601               # JSON-RPC's "method not found"
INTERNAL = -32603                # JSON-RPC's "internal error": LBD's own part of the worker failed

LEVELS = {5: "Trace", 10: "Debug", 20: "Info", 30: "Warning", 40: "Error"}
SAME_SENT = 10                   # the same warning sent at most this often in a call; the rest counted
REFUSALS_SAID = 50               # the file watcher's refusals said one by one in a call; the rest counted (review 30h #5)
# A call its plugin's own screen made (lbd.call: no user action; review 2 #8) can't save a summary
SCREEN_SAVES = "a plugin's screen can't save files; use its action or command"

# The values across the pipe and the kinds' rules are lbd.plugins.calling's, the file watcher is
# lbd.plugins.watch's: one copy, which lbd.plugins.testing (and `lbd plugin check`) use too (review
# 30g #15). They are loaded on first use, never when this module is imported (`serve` takes the
# working folder off the import path first); their names are this module's too (`pw.encode`, …).
_SHARED = {"calling": ("encode", "decode", "Unsendable", "TYPES", "SUMMARY_KINDS", "FILE_KINDS", "SMALL", "send",
                       "receive", "free", "attach", "dtype_text", "dtype_of"),
           "watch": ("Watch", "WriteRefused", "WHAT_TO_DO", "ACTIONS", "PROTECTED_SUFFIXES", "LOCAL_NAMES",
                     "PROGRAM_EVENTS")}
_RENAMED = {"_attach": ("calling", "attach"), "_dtype_text": ("calling", "dtype_text"),
            "_dtype_of": ("calling", "dtype_of"), "_local": ("watch", "_local")}


def __getattr__(name: str) -> Any:
    import importlib

    where = _RENAMED.get(name) or next(((m, name) for m, names in _SHARED.items() if name in names), None)
    if where is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(f"lbd.plugins.{where[0]}"), where[1])


def _wire() -> Any:
    """lbd.plugins.calling: the values across the pipe, the kinds' rules."""
    from lbd.plugins import calling

    return calling


# ---- inside the worker ---------------------------------------------------------------------------


class _Worker:
    """The worker's state: the pipe, the current call, the plugin's functions."""

    def __init__(self, conn: Any, setup: Dict[str, Any]):
        self.conn = conn
        self.setup = setup
        self.name = f"{setup['name']} {setup['version']}"
        self.lock = threading.Lock()                     # one sender at a time
        self.call: Optional[int] = None                  # the call running now
        self.cancelled = threading.Event()
        self.kept: List[Any] = []                        # shared memory of the last result
        self.functions: Dict[str, Callable[..., Any]] = {}
        self.watch: Any = None                           # lbd.plugins.watch.Watch, from `serve`
        self.warned: Dict[str, int] = {}                 # this call's warnings: how often each text came
        self.named: set = set()                          # ... those that name the plugin already
        self.refusals_more = 0                           # the file watcher's refusals past REFUSALS_SAID, counted
        self.temp_ready = False                          # the temporary folders of an ended worker removed
        self.cleaning = False                            # LBD removes temporary folders: a refusal is logged only

    def refused(self, path: str, how: str, message: str) -> None:
        """The file watcher refused something (`Watch.on_refused`): a warning of the call, its
        details in the log. During LBD's own cleanup of temporary folders only the log hears it
        (no call of the plugin did it)."""
        if self.cleaning:
            self.log("Warning", f"LBD couldn't remove all of {self.name}'s temporary files: the file watcher "
                                f"refused {how} on {path}")
            return
        if self.watch is not None and self.watch.refusals > REFUSALS_SAID:   # counted, said once at the call's end
            self.refusals_more += 1
            return
        if self.call is not None:                        # between calls there is no call to warn: its log only
            self.warn(message, named=True, refused=True)
        self.log("Warning", f"the file watcher refused {how} on {path}")

    def said_counts(self) -> None:
        """At a call's end: how often each warning came again, and the refusals not said one by one
        (review 30h #5: a plugin trying again thousands of times fills neither memory nor logs)."""
        for text, times in self.warned.items():
            if times > SAME_SENT:
                try:
                    self.notify("warn", call=self.call, text=text, again=times - SAME_SENT,
                                **({"named": True} if text in self.named else {}))
                except Exception:
                    pass
        if self.refusals_more:
            more, self.refusals_more = self.refusals_more, 0
            text = (f"The file watcher refused {more} more change{'s' if more != 1 else ''} by {self.name} in this "
                    f"call (the first {REFUSALS_SAID} are said one by one).")
            self.warn(text, named=True, refused=True, more=more)
            self.log("Warning", text)

    def said_between(self) -> None:
        """Before a call starts: the refusals made since the last call ended by a thread the plugin
        left running, past the first REFUSALS_SAID (each of those is a line in its log): their count
        in its log (recheck N8)."""
        if self.refusals_more:
            more, self.refusals_more = self.refusals_more, 0
            self.log("Warning", f"The file watcher refused {more} more change{'s' if more != 1 else ''} by "
                                f"{self.name} between calls (the first {REFUSALS_SAID} are said one by one).")

    def notify(self, method: str, **params: Any) -> None:
        with self.lock:
            _wire().send(self.conn, {"jsonrpc": "2.0", "method": method, "params": params}, [], [])

    def respond(self, request_id: Any, result: Any = None, error: Optional[Dict[str, Any]] = None,
                summaries: Optional[List[Any]] = None) -> None:
        wire = _wire()
        send, encode = wire.send, wire.encode
        with self.lock:
            if error is not None:
                send(self.conn, {"jsonrpc": "2.0", "id": request_id, "error": error}, [], [])
                return
            arrays: List[Any] = []
            try:
                value = encode(result, arrays, "the result")
                answer = {"value": value}
                if summaries:                            # ctx.save_summary: written by LBD after the call
                    answer["summaries"] = encode(summaries, arrays, "a summary (ctx.save_summary)")
            except wire.Unsendable as e:
                send(self.conn, {"jsonrpc": "2.0", "id": request_id,
                                 "error": {"code": BAD_RESULT, "message": str(e)}}, [], [])
                return
            send(self.conn, {"jsonrpc": "2.0", "id": request_id, "result": answer}, arrays, self.kept)

    def log(self, level: str, text: str) -> None:
        try:
            self.notify("log", call=self.call, level=level, text=text)
        except Exception:                                # the pipe is gone: the viewer is stopping
            pass

    def warn(self, text: str, named: bool = False, refused: bool = False, more: int = 0) -> None:
        """A warning of the call. `named`: its text names the plugin already (the file watcher's
        refusals), so LBD doesn't put the plugin's name in front of it once more; `refused`: the
        file watcher's (LBD writes it in its own log too; `more`: so many refusals). The same text again is counted, not
        sent past SAME_SENT times (`said_counts`)."""
        times = self.warned[text] = self.warned.get(text, 0) + 1
        if named:
            self.named.add(text)
        if times > SAME_SENT:
            return
        try:
            self.notify("warn", call=self.call, text=text, **({"named": True} if named else {}),
                        **({"refused": True} if refused else {}), **({"more": more} if more else {}))
        except Exception:
            pass


class _Lines:
    """sys.stdout or sys.stderr of the worker: each line the plugin prints becomes a log line of the
    call (stdout as Info, stderr as Warning)."""

    def __init__(self, worker: _Worker, level: str):
        self.worker, self.level, self.buffer = worker, level, ""
        self.encoding, self.errors = "utf-8", "replace"

    def write(self, text: str) -> int:
        self.buffer += str(text)
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self.worker.log(self.level, line.rstrip("\r"))
        return len(text)

    def flush(self) -> None:
        if self.buffer:
            line, self.buffer = self.buffer, ""
            self.worker.log(self.level, line)

    def isatty(self) -> bool:
        return False

    def writable(self) -> bool:
        return True


def _log_handler(worker: _Worker) -> Any:
    """A handler of the logger "lbd.plugins" (`lbd.plugins.log`): each line to LBD, with its level."""
    import logging

    class ToLBD(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            level = max((n for n in LEVELS if n <= record.levelno), default=5)
            try:
                text = record.getMessage()
            except Exception as e:                       # a wrong format: said, not lost
                text = f"{record.msg!r} (couldn't be formatted: {e})"
            worker.log(LEVELS[level], text)

    return ToLBD()


def _watch_parent(parent_pid: int) -> None:
    """End this worker when the viewer that started it is gone (its start time is compared too)."""
    import time

    import psutil

    def started() -> Optional[float]:
        try:
            return psutil.Process(parent_pid).create_time()
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            return None

    first = started()
    while True:
        if first is None or started() != first:
            end_children(psutil.Process(), pause=False)  # what the plugin started goes with it
            os._exit(0)
        time.sleep(PARENT_CHECK)


def end_children(process: Any, pause: bool = True) -> None:
    """End every process `process` (a psutil.Process) started, and theirs: the programs a plugin
    started don't outlive its process (the viewer ends it: a time limit, Stop, turned off, the
    viewer stops; or the viewer is gone). `process` is paused while its children are listed and
    ended (`pause`; never this process itself), so it can't start new ones meanwhile."""
    import psutil

    paused = False
    if pause:
        try:
            process.suspend()
            paused = True
        except (psutil.Error, OSError):
            pass
    try:
        children = process.children(recursive=True)
    except (psutil.Error, OSError):
        children = []
    for child in children:
        try:
            child.kill()
        except (psutil.Error, OSError):
            pass                                          # ended already
    psutil.wait_procs(children, timeout=2.0)
    if paused:
        try:
            process.resume()
        except (psutil.Error, OSError):
            pass


class ProcessRefused(RuntimeError):
    """A plugin started a Python worker process (multiprocessing, ProcessPoolExecutor): not
    possible for now. The plugin's process is a daemon (it ends with the viewer, and LBD ends what
    it started), and a daemon can't have Python worker processes of its own."""

    cause = "a plugin"           # lbd.io.A_PLUGIN (not imported here: this module stays light)


PROCESSES_TO_DO = ("For the plugin's author: use threads (threading, concurrent.futures.ThreadPoolExecutor), or do "
                   "the work in one call.")


def _no_python_processes(worker: _Worker) -> None:
    """`multiprocessing`'s processes (also those of `Pool` and `ProcessPoolExecutor`) refuse to
    start in the plugin's process, in words that say so, instead of Python's "daemonic processes
    are not allowed to have children". Other programs (`subprocess`) start as before."""
    from multiprocessing import process

    def start(self: Any) -> None:
        message = (f"{worker.name} tried to start a Python worker process (multiprocessing, ProcessPoolExecutor). "
                   f"Plugins can't start Python worker processes for now; nothing was started. {PROCESSES_TO_DO}")
        worker.warn(message, named=True)
        worker.log("Warning", f"refused multiprocessing's Process.start ({type(self).__name__} {self.name})")
        raise ProcessRefused(message)

    process.BaseProcess.start = start


def _drop_working_folder() -> None:
    """Take the working folder ('' or its path) off sys.path: the viewer started with `python -m`
    in a data folder hands its working folder on, and a file there must never be imported in
    place of a module of the plugin's (data can't bring code)."""
    try:
        here = os.path.normcase(os.path.abspath(os.getcwd()))
    except OSError:
        here = None
    sys.path[:] = [p for p in sys.path
                   if p not in ("", ".") and os.path.normcase(os.path.abspath(p)) != here]


def _warm() -> None:
    """numpy, matplotlib (no windows) and LBD's plotting, loaded once: what most plugins use."""
    import matplotlib

    matplotlib.use("Agg")
    import numpy  # noqa: F401

    import lbd.plot.render  # noqa: F401


def _function(worker: _Worker, ref: str) -> Callable[..., Any]:
    """The plugin's function `module:name`, imported on first use."""
    if ref not in worker.functions:
        worker.functions[ref] = _wire().import_function(ref)
    return worker.functions[ref]


def _plugin_traceback(e: BaseException) -> str:
    """The traceback without the worker's own frames (they say nothing about the plugin)."""
    return _wire().plugin_traceback(e, __file__)


def _process_mark(pid: int) -> Optional[str]:
    """`<pid>-<start time in ms>` of a running process (None: no such process): a process id
    alone may be given again to a new process."""
    import psutil

    try:
        return f"{pid}-{int(psutil.Process(pid).create_time() * 1000)}"
    except (psutil.Error, OSError):
        return None


def _owner_runs(name: str) -> bool:
    """The temporary folder `<pid>-<start time in ms>` belongs to a process that still runs."""
    pid, _, started = name.partition("-")
    if not (pid.isdigit() and started.isdigit()):
        return False                                     # not a worker's folder (an older LBD's): left over
    mark = _process_mark(int(pid))
    return mark is not None and abs(int(mark.partition("-")[2]) - int(started)) <= 2


def _temp_root(worker: _Worker, cache: Optional[str]) -> Optional[str]:
    """Where this worker's per-call temporary folders go: `<plugin cache>/.temp/<id>/<pid>-<start>`,
    beside the plugins' caches (a plugin id never starts with a dot). A call's folder is deleted
    after the call; those left by a worker that was ended (a time limit, Stop, a crash) are
    deleted when another worker of that plugin makes its first call, never those of a worker
    that still runs (another lane, another viewer using the same plugin cache). None: the
    system's temporary folder."""
    if not cache:
        return None
    plugin_temp = os.path.join(os.path.dirname(os.path.abspath(cache)), ".temp", worker.setup["id"])
    mine = _process_mark(os.getpid()) or str(os.getpid())
    root = os.path.join(plugin_temp, mine)
    if not worker.temp_ready:
        import shutil

        try:
            left = [n for n in os.listdir(plugin_temp) if n != mine and not _owner_runs(n)]
        except OSError:
            left = []
        worker.cleaning = True
        try:
            for name in left:                            # what ended workers left
                shutil.rmtree(os.path.join(plugin_temp, name), ignore_errors=True)
        finally:
            worker.cleaning = False
        os.makedirs(root, exist_ok=True)
        worker.temp_ready = True
    return root


def _run_call(worker: _Worker, request: Dict[str, Any], arrays: List[Any]) -> None:
    import shutil
    import tempfile
    import warnings

    from lbd.plugins import api

    wire = _wire()
    p = request["params"]
    worker.said_between()                                # what a thread of the plugin did since the last call (no call's)
    worker.call = p["call"]
    worker.cancelled.clear()
    worker.warned, worker.named, worker.refusals_more = {}, set(), 0
    worker.watch.new_call()                              # its addresses, programs and refusals counted afresh
    wire.free(worker.kept)                               # the last result's memory: copied long ago
    cache = p.get("cache_dir")
    folders = p.get("folders") or []
    own = [cache, os.path.join(os.path.dirname(os.path.abspath(cache)), ".temp", worker.setup["id"])] if cache else []
    worker.watch.set_folders(folders, own)               # this call's data folders; LBD's folders for it free
    if cache:
        os.makedirs(cache, exist_ok=True)
    temp = tempfile.mkdtemp(prefix=f"call{p['call']}-", dir=_temp_root(worker, cache))
    given = [str(w) for w in p.get("writable") or []]     # what LBD lets this call write (an exporter's file)
    # what this call may only read, as data (the files it is given, an automation's watched folder)
    protect = [str(x) for x in p.get("protect") or []]
    worker.watch.set_folders(folders + protect, [temp] + ([cache] if cache else []) + given)
    try:
        try:
            function = _function(worker, p["function"])
        except BaseException as e:                       # noqa: BLE001 - the plugin's failure to load, named
            worker.respond(request["id"], error={
                "code": LOAD, "message": f"importing {p['function']} failed: {type(e).__name__}: {e}",
                "data": {"type": type(e).__name__, "traceback": _plugin_traceback(e)}})
            return
        worker.notify("started", call=worker.call)
        if p.get("load_only"):                           # LBD's check call: imported, nothing called
            worker.respond(request["id"], result=None)
            return

        def progress(done: float, total: float, text: str) -> None:
            worker.notify("progress", call=worker.call, done=done, total=total, text=text)

        def row(item: str, status: str, text: str) -> None:
            worker.notify("row", call=worker.call, item=item, status=status, text=text)

        summaries: List[Dict[str, Any]] = []
        kind = str(p.get("contribution", "")).partition("/")[0]
        summary = ((lambda rows, name: summaries.append({"name": name, "rows": rows}))
                   if kind in wire.SUMMARY_KINDS else None)
        if summary is not None and p.get("summaries") is False:     # a call its screen made

            def summary(rows: Any, name: str) -> None:
                raise api.PluginError(f"{SCREEN_SAVES} (ctx.save_summary, in a call its screen made); nothing was saved")

        ctx = api.Context(plugin_id=worker.setup["id"], plugin_version=worker.setup["version"],
                          lbd_version=worker.setup["lbd_version"], settings=p.get("settings") or {},
                          temp_dir=temp, cache_dir=cache, on_progress=progress, on_warn=worker.warn,
                          cancelled=worker.cancelled.is_set, on_row=row, on_summary=summary,
                          seed=p.get("seed"))
        kwargs = wire.arrived(kind, wire.decode(p.get("args") or {}, arrays))   # a converter's file: a Path
        if wire.takes_ctx(function):
            kwargs["ctx"] = ctx
        files = bool(p.get("lbd_files"))               # a converter's or reader's own function (not a probe)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                value = function(**kwargs)
                if files:                                # a converter's or reader's datasets, as .lbd files
                    value = wire.as_lbd_files(value, temp, kwargs.get("path"), kind)
                error = None
            except wire.BadOutput as e:
                error = {"code": BAD_RESULT, "message": str(e), "data": {"type": "BadOutput"}}
            except api.PluginError as e:
                error = {"code": PLUGIN_ERROR, "message": str(e), "data": {"type": type(e).__name__}}
            except api.Cancelled as e:
                error = {"code": CANCELLED, "message": str(e) or "stopped", "data": {"type": "Cancelled"}}
            except BaseException as e:                   # noqa: BLE001 - a fault in the plugin, named by LBD
                error = {"code": FAULT, "message": f"{type(e).__name__}: {e}",
                         "data": {"type": type(e).__name__, "traceback": _plugin_traceback(e)}}
        for w in caught:                                 # library warnings and PluginWarning, per call
            worker.warn(str(w.message) if issubclass(w.category, api.PluginWarning)
                        else f"{w.category.__name__}: {w.message}")
        for stream in (sys.stdout, sys.stderr):
            if isinstance(stream, _Lines):
                stream.flush()
        worker.said_counts()
        if error is not None:
            worker.respond(request["id"], error=error)
        else:
            worker.respond(request["id"], result=value, summaries=summaries)
    finally:
        worker.watch.limit = None                        # LBD's own cleanup is never ended
        worker.cleaning = True                           # a refusal now is LBD's cleanup's, in the log only
        try:
            shutil.rmtree(temp, ignore_errors=True)
        finally:
            worker.cleaning = False
            worker.call = None
            # from now on refusals are between calls, counted afresh (recheck N8)
            worker.watch.refusals, worker.refusals_more = 0, 0
            # what this call was given and could write ends with it (review 2 #10): a thread the
            # plugin left running can't write an exporter's temporary name later
            worker.watch.set_folders(folders, own)


def _read(worker: _Worker, calls: Any) -> None:
    """The reader thread: requests go to the main thread's queue; `cancel` and `release` are done
    here, at once, while a call runs."""
    while True:
        try:
            message, arrays, names = _wire().receive(worker.conn, readonly=True)
        except (EOFError, OSError):
            calls.put(None)                              # LBD closed the pipe: the worker ends
            return
        method = message.get("method")
        if method == "cancel":
            if message["params"].get("call") == worker.call:
                worker.cancelled.set()
        elif method == "release":
            _wire().free(worker.kept)
        elif method == "protect":                        # what the plugin's running calls are given (review 2 #10)
            if worker.watch is not None:
                worker.watch.set_others([str(p) for p in message["params"].get("paths") or []])
        else:
            calls.put((message, arrays, names))


def serve(conn: Any, parent_pid: int, setup: Dict[str, Any]) -> None:
    """A plugin worker's life (the target of its process). `setup`: the plugin's `id`, `name`,
    `version`, `path_entry` and `packages` (put on sys.path, last), `lbd_version`, `network` (declared), `warm`."""
    import queue
    import signal

    _drop_working_folder()                             # before anything is imported from there
    signal.signal(signal.SIGINT, signal.SIG_IGN)       # Ctrl+C in a console is the viewer's to answer
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    threading.Thread(target=_watch_parent, args=(parent_pid,), name="watch-viewer", daemon=True).start()
    worker = _Worker(conn, setup)
    sys.stdout, sys.stderr = _Lines(worker, "Info"), _Lines(worker, "Warning")
    if setup.get("warm"):
        try:
            _warm()
        except Exception as e:                          # the plugin's own imports will say more
            worker.log("Warning", f"LBD couldn't load numpy, matplotlib and lbd.plot in advance: {e}")
    import logging

    import lbd.plugins  # noqa: F401 - the API the plugin imports; light
    from lbd.plugins.watch import Watch

    # the file watcher, before any of the plugin's code is imported
    worker.watch = Watch(worker.name, network=bool(setup.get("network")), on_refused=worker.refused,
                         on_network=lambda what: worker.log(
                             "Warning", f"{worker.name} {what} without declaring internet use "
                                        f"(the manifest's [declares] network)"),
                         on_program=lambda program: worker.log(
                             "Info", f"{worker.name} started the program {program} (LBD doesn't watch what other "
                                     f"programs do)"))
    # LBD's own files (its settings, database, the running viewer's record) and the viewer's port (review 30h #2)
    worker.watch.set_lbd(setup.get("lbd_places") or [], own=setup.get("lbd_own") or [],
                         readable=setup.get("lbd_readable") or [], port=setup.get("viewer_port"),
                         records=setup.get("viewer_records") or [], marks=setup.get("viewer_marks") or [])
    worker.watch.install()
    _no_python_processes(worker)
    if setup.get("path_entry"):
        sys.path.append(setup["path_entry"])
    if setup.get("packages"):                           # a project folder's packages (plugin_install.py)
        sys.path.append(setup["packages"])
    logger = logging.getLogger("lbd.plugins")
    logger.addHandler(_log_handler(worker))
    logger.setLevel(5)                                  # every line goes to LBD; it decides what is written
    logger.propagate = False

    calls: "queue.Queue[Any]" = queue.Queue()
    threading.Thread(target=_read, args=(worker, calls), name="read-viewer", daemon=True).start()
    worker.notify("ready", pid=os.getpid())
    while True:
        item = calls.get()
        if item is None:
            os._exit(0)                                  # nothing of the worker's to save
        message, arrays, _ = item
        if message.get("method") == "call":
            try:
                _run_call(worker, message, arrays)
            except Exception as e:                       # noqa: BLE001 - LBD's part, not the plugin's: said, the worker goes on
                import traceback

                worker.call = None
                worker.respond(message["id"], error={"code": INTERNAL, "message": f"{type(e).__name__}: {e}",
                                                     "data": {"traceback": traceback.format_exc()}})
        elif "id" in message:
            worker.respond(message["id"], error={"code": NO_METHOD, "message": f"no method {message.get('method')!r}"})
