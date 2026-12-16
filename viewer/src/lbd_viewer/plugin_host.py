"""The plugin host: runs a plugin's calls in that plugin's own process (plan 30, §0.1, §0.2, 1b).

Plugin code never runs in the viewer's server and never in LBD's own drawing and preview workers.
`PluginHost` keeps, per plugin, a worker process (`plugin_worker.py`), started on first use:

- `call(plugin_id, contribution, args, arrays, limit, on_progress) -> Result` runs one of the
  plugin's contributions (`"<kind>/<name>"`, e.g. `"analyses/peak_fit"`) with its arguments
  (JSON values, numpy arrays, lbd.plugins' types) and returns its value and warnings.
- Calls with a time limit run in the plugin's worker; calls without one (long work: converters,
  exporters, actions, commands) in a second worker of the same plugin, so a conversion never
  blocks Explore. Two plugins never share a process.
- **Time limits** (`LIMITS`, research 04 §4.5): the first import of a module may take
  `IMPORT_LIMIT` s ("failed to load"); a call over its limit has its worker ended (a new one
  starts on the next call). A call without a limit reports progress at least every `QUIET` s, or
  `on_progress` hears "<plugin> hasn't reported progress for 30 s" (the page offers Stop).
- **Stop** (`stop(call_id)`): the call's cancel flag is set (`ctx.progress()` and
  `ctx.check_cancel()` raise `lbd.plugins.Cancelled` in the plugin); a call still running
  `STOP_WAIT` s later has its worker ended. Either way the call raises `PluginStopped`.
- A worker idle for `IDLE_AFTER` s (10 min) ends (`end_idle`, run every `REAP_EVERY` s); `end(id)`
  ends a plugin's workers at once (turned off, removed). A worker that crashed is replaced by a
  new one on the next call. Ending a worker also ends the programs it started (psutil, theirs
  too; on Windows a job object (`_Job`) also ends those a launcher started and left). A call
  whose worker LBD ended for its own reasons (a newer copy of the plugin, idle) raises
  PluginStopped ("LBD ended its process"), never a crash with its question. A worker that
  couldn't start (before any plugin code ran) raises PluginStartFailed, cause *the computer*.
- **Busy:** one call at a time per worker. A call with a limit waits for the one before (at most
  its limit); long work never waits: `PluginBusy` at once (a page's call waiting would hold one of
  the server's threads), cause *your action*.
- **On only:** made with the viewer's plugins, the host finds a plugin through `get_on` (refused
  when off) and checks its files before starting its process (`check_before_start`), and before
  a call at most every `RECHECK_EVERY` s (a file changed while its process runs); a call whose
  plugin was turned off between that check and its start doesn't run.
- **Failures are the plugin's** (`PluginFailure`, cause *a plugin*): its own message
  (`PluginError`), a fault (any other exception, with its traceback), a crash (the process ended),
  a time limit, a failed import. Each names the plugin, its version and the contribution; the
  server's handler answers with it, never "a bug in LBD".
- **The crash question** (the user's choice B5): each crash or time limit asks "<plugin> stopped
  working: keep it on / turn it off" (`CrashQuestions`), with **Don't ask again for this plugin**
  (a mute kept in the plugins' state); a muted plugin's crashes are still counted (and logged).

The host learns about plugins through `find(plugin_id) -> lbd.plugins.Found` (the plugins that
are on: LBD's plugin state decides), the data folders through `data_folders()` (the file watcher
refuses writing into them), a plugin's settings through `settings_of(plugin_id)` (analyses and
operations never get them, 05-A5), and writes the plugin's log lines through
`on_log(plugin_id, version, call_id, level, text)`. Made with the viewer's plugins instead
(`PluginHost(plugins)`, plugin_state.Plugins), it takes all of these from them: `plugins.get`,
their data folders, their `state.json` for crash counts and mutes (`StateBook`), and their logs
(`plugins.logs`, plugin_log.py).

**The plugin's log** (plugin_log.py, 1d): the plugin's own lines (`on_log`) and LBD's lines around
each call, written by the host so a plugin can't forget them: what was asked (the contribution,
its parameters by name, its arrays by name, type and shape: never data values), how long it took,
and how it ended (worked, its warnings, failed with the traceback, a time limit, a crash, Stop).
A host made without logs (`plugin_log=None`, no viewer plugins) gives its lines to Python's
`logging` (the logger "lbd_viewer.plugins").
"""

from __future__ import annotations

import itertools
import logging
import multiprocessing
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol, Sequence, Tuple

import lbd.io
from lbd.plugins import calling
from lbd.plugins import cli as plugin_cli
from lbd.plugins.cli import ADDRESS_FILE_ENV

from . import VERSION, plugin_worker as pw

# The kinds' rules are lbd.plugins.calling's (shared with lbd.plugins.testing and `lbd plugin check`)
IMPORT_LIMIT = calling.IMPORT_LIMIT      # seconds the first import of a plugin's module may take
START_LIMIT = calling.START_LIMIT        # seconds a worker may take to start (warming included) before a call fails
STOP_WAIT = 5.0          # seconds a stopped call may go on before its worker is ended
QUIET = calling.QUIET    # a call without a limit says how far it is at least this often
IDLE_AFTER = 600.0       # a worker without calls for 10 min ends
REAP_EVERY = 30.0        # seconds between the checks for idle workers
END_WAIT = 5.0           # seconds a worker being ended may take before it is killed
POLL = 0.1               # seconds between the checks of Stop while a call runs
LISTEN_EVERY = 0.2       # seconds between reads of a plugin's pipe between calls (`_listen`)
WARNINGS_MAX = 100       # warnings kept of one call; more are counted (review 30h #5)
SAME_KEPT = 10           # ... the same text at most this often, the rest counted ("and N more like it")
RECHECK_EVERY = 2.0      # seconds: a plugin's files are checked again before a call at most this often

# The time limit of a call by its contribution's kind (seconds; None: no limit, but progress at
# least every QUIET s). Operations and analyses may declare their own (`seconds`, at most 60 / 300).
LIMITS: Dict[str, Optional[float]] = calling.LIMITS
# What the page draws from a plugin's answer (a list, a status text, a panel's facts): an answer
# larger than this, as JSON, is refused as the plugin's failure (the page shows ~200 rows anyway).
DISPLAY_KINDS = calling.DISPLAY_KINDS
DISPLAY_MAX = calling.DISPLAY_MAX
NO_SETTINGS = calling.NO_SETTINGS            # anything that changes a result is a parameter (05-A5)
DEFAULT = object()                           # `call(limit=DEFAULT)`: the kind's limit (LIMITS, `seconds`)

_log = logging.getLogger("lbd_viewer.plugins")


# ---- what a call gives back, and how it fails ---------------------------------------------------


@dataclass
class Result:
    """A call's answer: its value, the warnings it raised (each with the plugin's name), its id
    and how long it took (seconds: from handing it to the plugin's process to its answer, the
    import of the plugin's module included; starting that process is not)."""
    value: Any
    warnings: List[str]
    call_id: int
    seconds: float
    plugin: str
    version: str

    # plan 30e, 3e (not fields: the answer's fields stay as they were): `summaries`, the summary
    # files it asked for (ctx.save_summary: {"name", "rows"}), written by LBD after the call
    # (plugin_outputs.write_summary); `saved`, the paths LBD wrote; `seed`, a `random = true`
    # contribution's seed. `extras()`: those of them the page gets.
    def __post_init__(self):
        self.summaries: List[Dict[str, Any]] = []
        self.saved: List[str] = []
        self.seed: Optional[int] = None

    def extras(self) -> Dict[str, Any]:
        """What the page gets besides the fields: the files LBD wrote, the seed (when there are)."""
        return {**({"saved": list(self.saved)} if self.saved else {}),
                **({"seed": self.seed} if self.seed is not None else {})}


@dataclass
class Progress:
    """How far a call is: `done` of `total` and a few words. `quiet`: set (seconds) when a call
    without a time limit hasn't said anything for that long; `text` then says so. `row`: instead,
    how one item of the work ended (`ctx.row`: {"item", "status", "text"}); done, total and text
    then say nothing."""
    call_id: int
    done: float
    total: float
    text: str
    quiet: Optional[float] = None
    row: Optional[Dict[str, str]] = None


class PluginFailure(Exception):
    """A plugin's call failed: the plugin's message or fault, never LBD's. `str()` is the message
    for the user (it names the plugin, its version and the contribution); `traceback` the
    plugin's own (for its log); `call_id` ties it to the call's lines in the log (Show in Output).

    `kind`: "error" (the plugin's PluginError: its words), "fault" (another exception),
    "crash" (its process ended), "timeout", "load" (importing its module failed or took too long),
    "result" (an answer LBD can't take), "busy", "stopped"."""

    cause = lbd.io.A_PLUGIN
    # said in the plugin's own log already (LBD's line about the call): the server doesn't write it
    # in viewer.log too, so Output's All has it once (plan 30h, finding 6)
    in_plugin_log = False

    def __init__(self, text: str, *, plugin: str, name: str, version: str, title: str, kind: str = "fault",
                 call_id: Optional[int] = None, traceback: str = "", question: Optional[int] = None,
                 plugins: Optional[List[Tuple[str, str, str]]] = None):
        super().__init__(text)
        self.text, self.plugin, self.name, self.version, self.title = text, plugin, name, version, title
        self.kind, self.call_id, self.traceback, self.question = kind, call_id, traceback, question
        self.plugins = plugins or [(plugin, name, version)]       # (id, name, version) of each involved

    def __reduce__(self):                    # it travels back from LBD's drawing workers (plugin_draw.py)
        return _rebuild, (type(self), self.text, dict(plugin=self.plugin, name=self.name, version=self.version,
                                                      title=self.title, kind=self.kind, call_id=self.call_id,
                                                      traceback=self.traceback, question=self.question,
                                                      plugins=self.plugins))

    def page(self) -> Dict[str, Any]:
        """What the page needs besides the words: the plugin, the call (Show in Output filters the
        plugin's log to it) and the crash question to show, if any."""
        return {"plugin": self.plugin, "version": self.version, "failure": self.kind, "call": self.call_id,
                **({"question": self.question} if self.question is not None else {}),
                **({"plugins": [p[0] for p in self.plugins]} if len(self.plugins) > 1 else {})}


def _rebuild(cls: type, text: str, fields: Dict[str, Any]) -> PluginFailure:
    return cls(text, **fields)


class PluginCrashed(PluginFailure):
    """The plugin's process ended while it ran the call (a crash in a library, out of memory)."""


class PluginStartFailed(PluginFailure):
    """LBD couldn't start the plugin's process: it ended, or took too long, before any of the
    plugin's code ran (the plugin is imported on its first call). Not the plugin's fault."""

    cause = lbd.io.THE_COMPUTER


class PluginLoadTimeout(PluginFailure):
    """Importing the plugin's code took longer than the import limit (kind "load"): slow, perhaps a
    busy computer or a first start, not known to be broken (an update's check keeps it, 30f)."""


class PluginTimeout(PluginFailure):
    """The call ran over its time limit; the plugin's process was ended."""


class PluginStopped(PluginFailure):
    """The call was stopped (Stop, or the plugin turned off) before it finished."""

    cause = lbd.io.YOUR_ACTION


class PluginBusy(PluginFailure):
    """The call didn't start: the plugin's process for it was busy with another call (long work: at
    once; a call with a time limit: after waiting that long). Not the plugin's fault: try again."""

    cause = lbd.io.YOUR_ACTION


class UnknownContribution(LookupError):
    """The plugin has no such contribution (the page asked for one its manifest doesn't declare)."""

    cause = lbd.io.YOUR_ACTION


class CallRefused(ValueError):
    """A call id that can't be used: not given by `new_call_id`, or used by a call running now."""

    cause = lbd.io.YOUR_ACTION


# ---- the crash question (choice B5) -------------------------------------------------------------


class CrashBook(Protocol):
    """Where crashes are counted and mutes kept: the plugins' state (`state.json`, plugin_state.py)."""

    def crashed(self, plugin_id: str) -> int: ...          # count one more crash; the count now

    def muted(self, plugin_id: str) -> bool: ...           # "Don't ask again for this plugin"

    def mute(self, plugin_id: str, muted: bool) -> None: ...

    def turn_off(self, plugin_id: str) -> None: ...


class MemoryBook:
    """A CrashBook kept in memory (tests, and a host made without the plugins' state)."""

    def __init__(self):
        self.counts: Dict[str, int] = {}
        self.mutes: set = set()
        self.off: List[str] = []

    def crashed(self, plugin_id: str) -> int:
        self.counts[plugin_id] = self.counts.get(plugin_id, 0) + 1
        return self.counts[plugin_id]

    def muted(self, plugin_id: str) -> bool:
        return plugin_id in self.mutes

    def mute(self, plugin_id: str, muted: bool) -> None:
        (self.mutes.add if muted else self.mutes.discard)(plugin_id)

    def turn_off(self, plugin_id: str) -> None:
        self.off.append(plugin_id)


class StateBook:
    """The CrashBook of the viewer's plugins (plugin_state.Plugins): counts and mutes in
    `state.json`; "turn it off" as the page's Turn off does."""

    def __init__(self, plugins: Any):
        self.plugins = plugins

    def crashed(self, plugin_id: str) -> int:
        return int(self.plugins.state.record_crash(plugin_id)["crashes"])

    def muted(self, plugin_id: str) -> bool:
        try:
            return bool(self.plugins.state.entry(plugin_id)["muted"])
        except (KeyError, LookupError):
            return False

    def mute(self, plugin_id: str, muted: bool) -> None:
        self.plugins.state.set_muted(plugin_id, muted)

    def turn_off(self, plugin_id: str) -> None:
        self.plugins.turn_off(plugin_id)


@dataclass
class CrashQuestion:
    """"<name> stopped working: keep it on / turn it off", with Don't ask again for this plugin."""
    id: int
    plugin: str
    name: str
    version: str
    what: str                    # the message of the crash
    count: int                   # crashes so far (also those not asked about)

    def page(self) -> Dict[str, Any]:
        """The command sent to every page (2b draws the dialog)."""
        return {"question": self.id, "plugin": self.plugin, "name": self.name, "version": self.version,
                "text": f"{self.name} stopped working", "what": self.what, "count": self.count}


class CrashQuestions:
    """The crash questions waiting for an answer. `on_ask(question)` sends one to the pages;
    `on_answered(question)` tells them it was answered (another page drops its copy);
    `on_turn_off(plugin_id)` ends the plugin's workers when the answer is "turn it off"."""

    def __init__(self, book: Optional[CrashBook] = None, on_ask: Optional[Callable[[CrashQuestion], None]] = None,
                 on_answered: Optional[Callable[[CrashQuestion], None]] = None,
                 on_turn_off: Optional[Callable[[str], None]] = None):
        self.book: CrashBook = book if book is not None else MemoryBook()
        self.on_ask, self.on_answered, self.on_turn_off = on_ask, on_answered, on_turn_off
        self._pending: Dict[int, CrashQuestion] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def crashed(self, plugin: str, name: str, version: str, what: str) -> Optional[CrashQuestion]:
        """Count a crash and ask (None: muted). A question already waiting for this plugin is
        updated, not asked twice."""
        try:
            count = self.book.crashed(plugin)
            muted = self.book.muted(plugin)
        except Exception as e:                            # noqa: BLE001 - the crash is what the user must hear
            count, muted = 0, False                       # (e.g. state.json can't be written): said, then asked
            _said_elsewhere(f"the crash of {name} {version} couldn't be counted: {e}")
        if muted:
            return None
        with self._lock:
            q = next((q for q in self._pending.values() if q.plugin == plugin), None)
            if q is None:
                q = CrashQuestion(next(self._ids), plugin, name, version, what, count)
                self._pending[q.id] = q
            else:
                q.what, q.count = what, count
        if self.on_ask is not None:
            self.on_ask(q)
        return q

    def pending(self) -> List[CrashQuestion]:
        with self._lock:
            return list(self._pending.values())

    def answer(self, question_id: int, keep_on: bool, dont_ask_again: bool = False) -> CrashQuestion:
        """The user's answer. KeyError if the question was already answered (by another page)."""
        with self._lock:
            q = self._pending.pop(question_id, None)
        if q is None:
            raise KeyError(f"the question {question_id} was already answered")
        if dont_ask_again:
            self.book.mute(q.plugin, True)
        if not keep_on:
            self.book.turn_off(q.plugin)
            if self.on_turn_off is not None:
                self.on_turn_off(q.plugin)
        if self.on_answered is not None:
            self.on_answered(q)
        return q


# ---- the host side of a worker ------------------------------------------------------------------


class _Ended(Exception):
    """The worker's pipe closed (the process ended) while a call waited for it."""

    cause = lbd.io.A_PLUGIN


class _Job:
    """Windows: a job object holding a plugin's process, made to end every process in it when it
    is closed (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE). The programs the plugin starts are in it too,
    and theirs, also those a launcher started and left (psutil no longer sees them as the
    plugin's); and when the viewer ends in any way, Windows closes the job and ends them all."""

    KILL_ON_JOB_CLOSE = 0x2000
    EXTENDED_LIMIT_INFORMATION = 9          # JobObjectExtendedLimitInformation

    def __init__(self, process_handle: int):
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Counters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                       "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Counters),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        k.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k.CloseHandle.argtypes = (wintypes.HANDLE,)
        self._close = k.CloseHandle
        self.handle = k.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            info = Extended()
            info.BasicLimitInformation.LimitFlags = self.KILL_ON_JOB_CLOSE
            if not k.SetInformationJobObject(self.handle, self.EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                             ctypes.sizeof(info)):
                raise ctypes.WinError(ctypes.get_last_error())
            if not k.AssignProcessToJobObject(self.handle, process_handle):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """End every process still in the job (the plugin's and all it started)."""
        handle, self.handle = self.handle, None
        if handle:
            self._close(handle)


class _Worker:
    """One plugin process, seen from the viewer."""

    def __init__(self, ctx: Any, found: Any, lane: str, warm: bool, places: Optional[Dict[str, Any]] = None):
        self.found, self.lane = found, lane
        self.conn, child = ctx.Pipe()
        setup = {"id": found.id, "name": found.name, "version": found.version,
                 "path_entry": str(found.path_entry) if found.path_entry else None,
                 "packages": str(found.packages) if getattr(found, "packages", None) else None,
                 "lbd_version": VERSION, "warm": warm, "lane": lane,
                 "network": bool(found.manifest is not None and found.manifest.declares.network.uses),
                 **(places or {})}                  # LBD's own files and the viewer's port (`PluginHost.places`)
        self.process = ctx.Process(target=pw.serve, args=(child, os.getpid(), setup),
                                   name=f"lbd-plugin-{found.id}", daemon=True)
        self.process.start()
        child.close()
        self.job: Optional[_Job] = None
        if os.name == "nt":                         # before any of the plugin's code runs (on its first call)
            try:
                self.job = _Job(self.process.sentinel)
            except Exception as e:                  # noqa: BLE001 - psutil still ends what it started (end_children)
                _said_elsewhere(f"LBD couldn't put {found.name} {found.version}'s process in a job object ({e}); "
                                f"a program it starts through a launcher may go on running after the plugin "
                                f"ends")
        self.ready = False
        self.ended_why = ""                         # why LBD ended it (said to a call it was running)
        self.busy = threading.Lock()                # one call at a time
        self.send_lock = threading.Lock()
        self.last_used = 0.0
        self.ended = False
        self.told: List[str] = []                   # the plugin's protected paths it was told (`_tell_protect`)
        self.listening = False                      # `busy` is (about to be) held by the reader between calls

    def send(self, message: Dict[str, Any], arrays: List[Any], kept: List[Any]) -> None:
        with self.send_lock:
            calling.send(self.conn, message, arrays, kept)

    def notify(self, method: str, **params: Any) -> None:
        try:
            self.send({"jsonrpc": "2.0", "method": method, "params": params}, [], [])
        except (OSError, EOFError, ValueError):
            pass                                    # gone: nothing to tell it

    def receive(self, timeout: float) -> Optional[Tuple[Dict[str, Any], List[Any], List[str]]]:
        """The next message within `timeout` s, or None. Raises _Ended when the process is gone."""
        try:
            if not self.conn.poll(timeout):
                if self.process.is_alive() or self.conn.poll(0):
                    return None
                raise _Ended()                      # ended without the pipe saying so (before it began)
            return calling.receive(self.conn)
        except (EOFError, OSError, BrokenPipeError):
            raise _Ended() from None

    def end(self, why: str = "") -> Optional[int]:
        """End the process now (also in the middle of a call), and every program it started; its
        exit code. `why`: said to a call it was running ("LBD ended its process: <why>")."""
        if why and not self.ended_why:
            self.ended_why = why
        self.ended = True
        try:
            if self.process.is_alive():
                try:
                    import psutil

                    pw.end_children(psutil.Process(self.process.pid))
                except Exception:                    # noqa: BLE001 - psutil missing or the process gone: end it all the same
                    _log.debug("ending the programs a plugin started", exc_info=True)
                self.process.terminate()
                self.process.join(END_WAIT)
                if self.process.is_alive():
                    self.process.kill()
                    self.process.join(END_WAIT)
            else:
                self.process.join(END_WAIT)
        finally:
            if self.job is not None:
                self.job.close()                    # what is left of it: a launcher's programs too
            try:
                self.conn.close()
            except OSError:
                pass
        return self.process.exitcode


@dataclass
class _Call:
    id: int
    plugin: str
    stop: threading.Event = field(default_factory=threading.Event)
    why: str = "stopped"                            # "stopped" (Stop) or "turned off"
    refused: int = 0                                # the file watcher's refusals (LBD's log hears of them, 30h #6)
    refused_texts: set = field(default_factory=set)  # ... their words; the first one said in LBD's log
    refused_first: str = ""


def _said_elsewhere(text: str, level: str = "Error", cause: str = lbd.io.THE_COMPUTER, record: Optional[str] = None) -> None:
    """A problem of LBD's own bookkeeping beside a plugin's failure: into LBD's log, never in
    place of the failure the user must hear (also: what the file watcher refused in a call;
    `record`: the plugin whose log holds it, log.write)."""
    try:
        from . import log

        log.write(level, text, cause=cause, record=record)
    except Exception:                                   # noqa: BLE001 - no log at all: Python's
        _log.exception(text)


def lbd_files(config_dir: Path, data_dir: Path) -> List[Path]:
    """LBD's own files a plugin's process may neither read nor change (review 30h #2, #7): its
    settings folder, its local data folder (database, plugins, logs; `catalog_dir`), the running
    viewer's record (`viewer_record`), and LBD's default settings, data and runtime folders
    (`default_places`): a viewer with scratch settings (LBD_CONFIG_DIR, LBD_RUNTIME_DIR) may run
    beside the user's own viewer, whose token and Library are there (recheck N1)."""
    return _unique([Path(config_dir), Path(data_dir)] + viewer_record() + default_places())


def default_places() -> List[Path]:
    """LBD's settings, local data and runtime folders as LBD finds them without LBD_CONFIG_DIR and
    LBD_RUNTIME_DIR (platformdirs): where the user's own viewer keeps its settings, its Library
    and its record with its token."""
    import platformdirs

    return [Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True)),
            Path(platformdirs.user_data_dir("lbd", appauthor=False, roaming=False)),
            Path(platformdirs.user_runtime_dir("lbd", appauthor=False))]


def viewer_record() -> List[Path]:
    """The records of running viewers with their tokens (`server.json`'s folder, cli.lock_path: this
    viewer's, and the default one, recheck N1) and `lbd plugin dev`'s address file
    (cli.ADDRESS_FILE_ENV), with its part file."""
    out = _runtime_folders()
    address = os.environ.get(ADDRESS_FILE_ENV)
    if address:
        out += [Path(address), Path(address + ".part")]
    return out


def _runtime_folders() -> List[Path]:
    """This viewer's runtime folder (LBD_RUNTIME_DIR) and the default one."""
    import platformdirs

    default = Path(platformdirs.user_runtime_dir("lbd", appauthor=False))
    return _unique([Path(os.environ.get("LBD_RUNTIME_DIR") or default), default])


def viewer_ports(config_dir: Path) -> Dict[str, List[str]]:
    """Where a plugin's process finds the ports of the viewers it may not connect to (recheck N1),
    read when it connects (`Watch.set_lbd`): each runtime folder's record (`server.json`) and the
    marks of the viewers running on these settings and on LBD's default settings
    (`lbd.plugins.cli.marks_folder`)."""
    import platformdirs

    default = Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))
    return {"records": [str(p / "server.json") for p in _runtime_folders()],
            "marks": [str(m) for m in _unique([plugin_cli.marks_folder(Path(config_dir)), plugin_cli.marks_folder(default)])]}


def _unique(paths: List[Path]) -> List[Path]:
    seen, out = set(), []
    for p in paths:
        key = os.path.normcase(os.path.abspath(str(p)))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _default_cache_root() -> Path:
    from lbd.plugins.discovery import default_plugin_folder

    return default_plugin_folder().parent / "plugin-cache"


class PluginHost:
    """The plugins' processes, one per plugin (and a second for its long work)."""

    def __init__(self, find: Any, *, data_folders: Optional[Callable[[], List[str]]] = None,
                 settings_of: Optional[Callable[[str], Dict[str, Any]]] = None,
                 on_log: Optional[Callable[[str, str, Optional[int], str, str], None]] = None,
                 plugin_log: Any = None,
                 questions: Optional[CrashQuestions] = None, cache_root: Optional[Path] = None,
                 warm: bool = True, clock: Callable[[], float] = time.monotonic,
                 idle_after: float = IDLE_AFTER, reap_every: Optional[float] = REAP_EVERY,
                 import_limit: float = IMPORT_LIMIT, start_limit: float = START_LIMIT,
                 stop_wait: float = STOP_WAIT, quiet: float = QUIET,
                 before_start: Optional[Callable[[Any], None]] = None, recheck_every: float = RECHECK_EVERY,
                 lbd_places: Optional[Sequence[Path]] = None, viewer_port: Optional[int] = None):
        plugins = None if callable(find) else find     # the viewer's plugins (plugin_state.Plugins)
        config_dir = getattr(plugins, "config_dir", None) if plugins is not None else None
        if lbd_places is None and config_dir is not None:
            lbd_places = lbd_files(config_dir, Path(plugins.folder).parent)
        # where the ports of running viewers are read when a plugin connects (recheck N1)
        self.viewer_ports = viewer_ports(config_dir) if config_dir is not None else {}
        # LBD's own files a plugin's process may neither read nor change, and the viewer's port it
        # may not connect to (review 30h #2, #7); the plugin's own folders in them stay its own
        self.lbd_places, self.viewer_port = [str(p) for p in lbd_places or []], viewer_port
        if plugins is not None:
            find = getattr(plugins, "get_on", plugins.get)          # only a plugin that is on
            before_start = before_start or getattr(plugins, "check_before_start", None)
            data_folders = data_folders or (lambda: [str(f) for f in plugins.data_folders()])
            questions = questions or CrashQuestions(StateBook(plugins))
            plugin_log = plugin_log if plugin_log is not None else getattr(plugins, "logs", None)
            if cache_root is None and getattr(plugins, "folder", None) is not None:
                cache_root = Path(plugins.folder).parent / "plugin-cache"     # beside its plugin folder
        self.before_start = before_start                   # checks a plugin before its process starts
        self.recheck_every = recheck_every                 # ... and before a call, at most this often
        self._checked: Dict[str, float] = {}               # per plugin: when its files were checked last
        self.find, self.data_folders, self.settings_of = find, data_folders or (lambda: []), settings_of
        self.plugin_log = plugin_log                       # plugin_log.PluginLogs, or None
        self.on_log = on_log if on_log is not None else (plugin_log.plugin_line if plugin_log is not None else _log_line)
        self.questions = questions if questions is not None else CrashQuestions()
        if self.questions.on_turn_off is None:
            self.questions.on_turn_off = self.end
        self.cache_root = cache_root
        self.warm, self.clock, self.idle_after = warm, clock, idle_after
        self.import_limit, self.start_limit, self.stop_wait, self.quiet = import_limit, start_limit, stop_wait, quiet
        self._ctx = multiprocessing.get_context("spawn")
        self._workers: Dict[Tuple[str, str], _Worker] = {}
        self._calls: Dict[int, _Call] = {}
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._issued = 0                                  # the last call id given
        self._ended: Dict[str, int] = {}                  # per plugin: how often `end` ended it
        self._closed = False
        self._reaper: Optional[threading.Thread] = None
        self._listener: Optional[threading.Thread] = None
        self._reap_every = reap_every
        # per plugin, the files and folders its running calls are given (`protect`): read-only in
        # each of its processes while the call runs (review 2 #10); told to them by `_tell_protect`
        self._protects: Dict[str, Dict[int, List[str]]] = {}
        self._protect_lock = threading.Lock()

    def places(self, found: Any) -> Dict[str, Any]:
        """What a plugin's process is told of LBD's own files (`Watch.set_lbd`): them, the plugin's
        own code folder in them, what lbd.plot reads there (the style presets and the settings file,
        which names the default preset: a plugin draws with them as before), the viewer's port, and
        where the other running viewers' ports are read (`viewer_ports`)."""
        if not self.lbd_places and self.viewer_port is None:
            return {}
        readable = [str(Path(p) / n) for p in self.lbd_places[:1] for n in ("styles", "settings.json")]
        own = [str(p) for p in (found.path_entry, getattr(found, "packages", None)) if p]
        return {"lbd_places": self.lbd_places, "lbd_own": own,
                "lbd_readable": readable, "viewer_port": self.viewer_port,
                "viewer_records": self.viewer_ports.get("records", []), "viewer_marks": self.viewer_ports.get("marks", [])}

    def tell(self, broadcast: Callable[..., None]) -> None:
        """Send the crash questions to every page: `broadcast(event, **data)` (the viewer's
        `Pages.broadcast`) gets "plugin_crashed" with `CrashQuestion.page()` when one is asked and
        "plugin_crash_answered" (`question`) when a page answered it."""
        self.questions.on_ask = lambda q: broadcast("plugin_crashed", **q.page())
        self.questions.on_answered = lambda q: broadcast("plugin_crash_answered", question=q.id)

    # -- ids, stop, end

    def new_call_id(self) -> int:
        """A call id to give `call(..., call_id=)`, so the caller can `stop` it while it runs."""
        with self._lock:
            self._issued = next(self._ids)
            return self._issued

    def running(self, call_id: int) -> Optional[str]:
        """The plugin whose call `call_id` runs now, or None."""
        with self._lock:
            c = self._calls.get(call_id)
            return c.plugin if c is not None else None

    def stop(self, call_id: int) -> bool:
        """Stop a running call: its cancel flag now, its worker ended after STOP_WAIT s. False if
        no such call is running (it had ended)."""
        with self._lock:
            c = self._calls.get(call_id)
        if c is None:
            return False
        c.stop.set()
        return True

    def end(self, plugin_id: str) -> None:
        """End every process of the plugin now (turned off, removed, updated). Its running calls
        raise PluginStopped."""
        with self._lock:
            self._ended[plugin_id] = self._ended.get(plugin_id, 0) + 1     # a call between its check and start sees it
            mine = [k for k in self._workers if k[0] == plugin_id]
            ended = [self._workers.pop(k) for k in mine]
            for c in self._calls.values():
                if c.plugin == plugin_id:
                    c.why = "turned off"
                    c.stop.set()
        for w in ended:
            w.end("the plugin was turned off")

    def end_idle(self) -> List[str]:
        """End the workers without a call for `idle_after` s; the plugin ids whose worker ended. A
        worker is taken (its `busy` held) before it is taken out, so a call can't start in it
        meanwhile: a call that was about to use it waits and then starts a new one."""
        now = self.clock()
        ended = []
        with self._lock:
            for k, w in list(self._workers.items()):
                if w.last_used and now - w.last_used >= self.idle_after and w.busy.acquire(blocking=False):
                    self._workers.pop(k)
                    w.ended = True
                    w.ended_why = "it had no calls for a while"
                    ended.append(w)
        for w in ended:
            try:
                w.end()
            finally:
                w.busy.release()
        return [w.found.id for w in ended]

    def close(self) -> None:
        """End every plugin process (the viewer is stopping)."""
        with self._lock:
            self._closed = True
            ended = list(self._workers.values())
            self._workers.clear()
            for c in self._calls.values():
                c.why = "turned off"
                c.stop.set()
        for w in ended:
            w.end("the viewer is stopping")

    def processes(self) -> List[Dict[str, Any]]:
        """The plugin processes running now: plugin id, lane ("call" or "long"), process id, busy."""
        with self._lock:
            return [{"plugin": k[0], "lane": k[1], "pid": w.process.pid, "busy": w.busy.locked()}
                    for k, w in self._workers.items() if w.process.is_alive()]

    # -- a call

    def call(self, plugin_id: str, contribution: str, args: Optional[Dict[str, Any]] = None,
             arrays: Optional[Dict[str, Any]] = None, limit: Any = DEFAULT,
             on_progress: Optional[Callable[[Progress], None]] = None, *, call_id: Optional[int] = None,
             where: Optional[str] = None, writable: Sequence[str] = (), seed: Optional[int] = None,
             protect: Sequence[str] = (), summaries: bool = True,
             run: str = "function") -> Result:
        """Run the plugin's `contribution` (`"<kind>/<name>"`) with `args` (JSON values and
        lbd.plugins' types) and `arrays` (numpy arrays by name), both handed to its function as
        keyword arguments (and `ctx`, if it takes one); `args` may also be `{"parameters": {…},
        "settings": {…}}` (the page's calls, plugin_state.py), the settings then the context's. `limit`: seconds (None: no limit, the
        plugin's second worker; DEFAULT: its kind's, `LIMITS`, or the contribution's `seconds`).
        `on_progress(Progress)`: each report of the call. `where`: the file (or page) the call is
        about, for the plugin's log. `call_id`: one `new_call_id` gave (to `stop` the call), not
        used by a call running now (CallRefused). `writable`: paths the call may write although they
        are in a data folder (an exporter's temporary file, plugin_outputs.py). `protect`: files
        and folders the call may only read although they aren't data (the files it is given, an
        automation's watched folder: review 30e #7). `summaries` False: ctx.save_summary is refused
        (a call a plugin's screen made, review 2 #8). `seed`: for a
        contribution with `random = true`, the seed of its `ctx.rng` (None: LBD chooses one); the
        result's `seed` says which was used. `run`: which of the contribution's functions
        (`"function"`; a converter's `"probe"`, plan 30e; an analysis's `"start"`, `"curve"` and `"describe"`, plans 36 and 42; `"load"`: LBD's check call, the function's
        module imported and nothing called, see `load`). Raises PluginFailure (or a subclass); what
        `find` and `before_start` raise (a plugin that is off, or whose files changed) as it is."""
        with self._lock:
            ended_before = self._ended.get(plugin_id, 0)
            if call_id is not None and (not isinstance(call_id, int) or call_id < 1 or call_id > self._issued):
                raise CallRefused(f"{call_id!r} isn't a call number the viewer gave; ask for one first")
            if call_id is not None and call_id in self._calls:
                raise CallRefused(f"the call {call_id} is running already; ask for a new call number")
        found = self.find(plugin_id)
        kind, c = self._contribution(found, contribution)
        settings = None
        if isinstance(args, dict) and set(args) == {"parameters", "settings"}:
            args, settings = args["parameters"], args["settings"]      # as plugin_state's page calls give them
        function = getattr(c, "function" if run == "load" else run, None) if run in ("function", "probe", "start", "curve", "describe", "load") else None
        if not function:
            raise UnknownContribution(f"{found} {contribution} runs no {run} of its own")
        if limit is DEFAULT:
            limit = calling.limit_of(kind, c)
        title = getattr(c, "title", None) or c.name
        if getattr(c, "random", False) and run not in ("start", "curve", "describe"):     # they make no random numbers
            seed = new_seed() if seed is None else check_seed(seed)
        elif seed is not None:
            raise UnknownContribution(f"{found} {contribution} doesn't declare random = true, so it takes no seed")
        call = _Call(call_id if call_id is not None else self.new_call_id(), found.id)
        named = dict(plugin=found.id, name=found.name, version=found.version, title=title, call_id=call.id)
        with self._lock:
            if self._closed:
                raise PluginStopped(f"{title} of {found.name} {found.version} didn't start: the viewer is stopping",
                                    kind="stopped", **named)
            if self._ended.get(found.id, 0) != ended_before:     # turned off after `find` saw it on
                raise PluginStopped(f"{title} of {found.name} {found.version} didn't start: the plugin was turned "
                                    f"off", kind="stopped", **named)
            if call.id in self._calls:
                raise CallRefused(f"the call {call.id} is running already; ask for a new call number")
            self._calls[call.id] = call
        self._lbd_line(found, call.id, "Info", f"asked: {kind}/{c.name} ({title}){_asked(args, arrays, where)}")
        started = time.monotonic()
        try:
            result = self._run(found, kind, c, function, call, named, args or {}, arrays or {}, limit, on_progress,
                               settings, [str(w) for w in writable], seed, [str(p) for p in protect],
                               load_only=run == "load", summaries=summaries)
            result.seed = seed
            if kind in DISPLAY_KINDS and run != "load":
                _check_display_size(result.value, title, found, named)
        except (PluginStopped, PluginBusy) as e:
            self._lbd_line(found, call.id, "Info", f"{e.kind} after {time.monotonic() - started:.3g} s: {e}")
            raise
        except PluginFailure as e:
            e.in_plugin_log = self._lbd_line(found, call.id, "Warning" if e.kind == "error" else "Error",
                                             f"failed ({e.kind}) after {time.monotonic() - started:.3g} s: {e}",
                                             e.traceback)
            raise
        except BaseException as e:
            if getattr(e, "status", None) is not None:        # refused by the viewer's plugins (turned off: files changed)
                self._lbd_line(found, call.id, "Warning", f"not run: {e}")
            else:
                self._lbd_line(found, call.id, "Error", f"LBD couldn't run it: {type(e).__name__}: {e}")
            raise
        finally:
            with self._lock:
                self._calls.pop(call.id, None)
            if call.refused:                                   # in LBD's own log too, which a plugin can't fill (30h #6)
                _said_elsewhere(f"{found.name} {found.version}, call {call.id}: the file watcher refused "
                                f"{call.refused} change{'s' if call.refused != 1 else ''}; the first: "
                                f"{call.refused_first}", "Warning", lbd.io.A_PLUGIN, record=found.id)   # read in its log (N5)
        for w in result.warnings:
            self._lbd_line(found, call.id, "Warning", f"warned: {w}")
        self._lbd_line(found, call.id, "Info", f"worked in {result.seconds:.3g} s"
                       + (f", {len(result.warnings)} warning{'s' if len(result.warnings) != 1 else ''}"
                          if result.warnings else ""))
        return result

    def load(self, plugin_id: str) -> int:
        """LBD's check call (an updated plugin turned on, plugin_state.py): the plugin's process
        started and each module its manifest's functions are in imported, none of them called.
        How many modules; raises as `call` does (a module that fails to import: PluginFailure,
        kind "load")."""
        found = self.find(plugin_id)
        seen = set()
        for kind in LIMITS:
            for c in getattr(found.manifest.contributions, kind, None) or []:
                function = getattr(c, "function", None)
                module = function.partition(":")[0] if isinstance(function, str) else None
                if module and module not in seen:
                    seen.add(module)
                    self.call(plugin_id, f"{kind}/{c.name}", {}, limit=self.import_limit, run="load")
        return len(seen)

    def _lbd_line(self, found: Any, call_id: Optional[int], level: str, text: str, detail: str = "") -> bool:
        """LBD's line about a call in the plugin's log (never data values: see `_asked`); True if
        it is in the plugin's log."""
        try:
            if self.plugin_log is not None:
                self.plugin_log.lbd_line(found.id, found.version, call_id, level, text, detail)
                return True
            _log.debug("[%s %s] [LBD] [call %s] %s", found.id, found.version, call_id, text)
        except Exception:                                 # noqa: BLE001 - a log that fails mustn't stop the call
            _log.exception("writing a plugin's log line")
        return False

    def _contribution(self, found: Any, contribution: str) -> Tuple[str, Any]:
        kind, _, name = contribution.partition("/")
        if kind not in LIMITS:                             # never a name the manifest's model has besides kinds
            raise UnknownContribution(f"{found} has no contribution {contribution!r}: {kind!r} isn't a kind of "
                                      f"contribution that runs code ({', '.join(sorted(LIMITS))})")
        if found.manifest is None:
            raise UnknownContribution(f"{found}: its manifest can't be read")
        try:
            return kind, found.manifest.contribution(kind, name)
        except (KeyError, AttributeError):
            raise UnknownContribution(f"{found} has no contribution {contribution!r} "
                                      f"(give \"<kind>/<name>\", e.g. \"commands/hello\")") from None

    def _worker(self, found: Any, lane: str, may_start: bool = True) -> Optional[_Worker]:
        """The plugin's worker of `lane`, started if needed (a newer version replaces an older one).
        None when a new one is needed and `may_start` is False (its files weren't checked for this
        call: the worker it checked for was ended meanwhile, e.g. idle)."""
        key = (found.id, lane)
        old = dead = None
        with self._lock:
            w = self._workers.get(key)
            replaced = w is not None and (w.found.version != found.version or w.found.path_entry != found.path_entry)
            crashed = w is not None and not replaced and not w.process.is_alive()
            if (w is None or replaced or crashed) and not may_start:
                return None                               # nothing changed: the caller checks the files first
            if replaced:
                self._workers.pop(key)                    # a call running in it is stopped by LBD
                old, w = w, None
                old.ended_why = old.ended_why or f"{found.name} {found.version} from {found.path_entry or found.where} replaced it"
            elif crashed:
                self._workers.pop(key)                    # a call running in it hears the crash
                dead, w = w, None
            if w is None:
                w = _Worker(self._ctx, found, lane, self.warm, self.places(found))
                self._workers[key] = w
            if self._reaper is None and self._reap_every:
                self._reaper = threading.Thread(target=self._reap, name="plugin-idle", daemon=True)
                self._reaper.start()
            if self._listener is None:
                self._listener = threading.Thread(target=self._listen, name="plugin-between-calls", daemon=True)
                self._listener.start()
        if old is not None:
            old.end()
        if dead is not None and dead.busy.acquire(blocking=False):     # no call in it: tidied up here
            try:
                dead.end()
            finally:
                dead.busy.release()
        return w

    def _reap(self) -> None:
        while not self._closed:
            time.sleep(self._reap_every)
            try:
                self.end_idle()
            except Exception:                             # noqa: BLE001 - the next round tries again
                _log.exception("ending idle plugin workers")

    def _listen(self) -> None:
        """Between calls, read what each plugin process sends (a thread the plugin left running:
        its log lines, the file watcher's refusals): written into its log now, so a process that
        says a lot never waits for the next call, and nothing it said between calls is taken for
        that call's (recheck N8; the main session, 2026-12-06). A call takes its process's pipe
        back at once (`listening`)."""
        while not self._closed:
            time.sleep(LISTEN_EVERY)
            with self._lock:
                workers = [w for w in self._workers.values() if w.ready and not w.ended]
            for w in workers:
                w.listening = True
                try:
                    if not w.busy.acquire(blocking=False):
                        continue                          # a call runs: it reads the pipe itself
                    try:
                        self.read_between(w)
                    finally:
                        w.busy.release()
                except Exception:                         # noqa: BLE001 - the next round tries again
                    _log.exception("reading a plugin's process between calls")
                finally:
                    w.listening = False

    def read_between(self, w: "_Worker", most: int = 1000) -> int:
        """What `w` sent since its last call (its `busy` held): log lines into its log; a late
        answer or report of an ended call is dropped (its shared memory given back). How many."""
        n = 0
        while n < most:
            try:
                got = w.receive(0)
            except _Ended:
                return n                                  # the next call hears of it
            if got is None:
                return n
            message, _, shared = got
            n += 1
            if shared:
                w.notify("release", names=shared)
            if message.get("method") == "log":
                self._logged(w.found, message.get("params") or {})
        return n

    def _check_due(self, plugin_id: str) -> bool:
        """The plugin's files weren't checked for `recheck_every` s (a file changed while its
        process runs is found at its next call after that)."""
        with self._lock:
            last = self._checked.get(plugin_id)
        return last is None or time.monotonic() - last >= self.recheck_every

    def _check(self, found: Any) -> None:
        """`before_start(found)`: raises when the plugin may not run (its files changed: turned off,
        its processes ended)."""
        self.before_start(found)
        with self._lock:
            self._checked[found.id] = time.monotonic()

    def _needs_start(self, found: Any, lane: str) -> bool:
        """The next call of `found` in `lane` starts a new process."""
        with self._lock:
            w = self._workers.get((found.id, lane))
            return (w is None or w.ended or not w.process.is_alive() or w.found.version != found.version
                    or w.found.path_entry != found.path_entry)

    def _forget(self, w: _Worker) -> Optional[int]:
        """End `w` and take it out (the next call starts a new one); its exit code."""
        with self._lock:
            if self._workers.get((w.found.id, w.lane)) is w:
                self._workers.pop((w.found.id, w.lane))
        return w.end()

    def _run(self, found, kind, c, function, call, named, args, arrays, limit, on_progress, settings,
             writable=(), seed=None, protect=(), load_only=False, summaries=True) -> Result:
        lane = "long" if limit is None else "call"
        what = calling.who(found.name, found.version, named["title"])
        # one call at a time per worker: wait for it (at most the limit), unless stopped; a worker
        # ended meanwhile (the call before crashed or ran over its limit) is replaced by a new one
        # long work (no limit) never waits: the plugin's long process busy answers at once (a page
        # call waiting would hold one of the server's threads for as long as the other call runs)
        checked = self.before_start is None
        if not checked and (self._needs_start(found, lane) or self._check_due(found.id)):
            self._check(found)                           # e.g. its files changed since it was turned on
            checked = True
        waited = time.monotonic() + (limit or 0.0)
        while True:
            w = self._worker(found, lane, may_start=checked)
            if w is None:                                # its process ended since: checked before a new one
                self._check(found)
                checked = True
                continue
            got = w.busy.acquire(blocking=False)
            while not got:
                if call.stop.is_set():
                    raise PluginStopped(f"{what} was {call.why} before it started", kind="stopped", **named)
                if not w.ended and not w.listening:      # busy with another call (one being ended, or read between calls: wait)
                    if limit is None:
                        raise PluginBusy(f"{what} didn't start: {found.name} is busy with other long work. Wait "
                                         f"for it to end, or stop it, then try again.", kind="busy", **named)
                    if time.monotonic() > waited:
                        raise PluginBusy(f"{what} didn't start: {found.name} was busy with another call for "
                                         f"{limit:g} s; try again in a moment", kind="busy", **named)
                got = w.busy.acquire(timeout=POLL)
            if not w.ended:
                break
            w.busy.release()                             # ended meanwhile: a new one on the next round
            if call.stop.is_set():                       # turned off while this call waited
                raise PluginStopped(f"{what} was {call.why} before it started", kind="stopped", **named)
        kept: List[Any] = []

        try:
            self._wait_ready(w, call, what, named)
            started = time.monotonic()                   # the call's own time: its process's start left out
            if kind in NO_SETTINGS:
                settings = {}
            elif settings is None:
                settings = self.settings_of(found.id) if self.settings_of is not None else found.manifest.default_settings()
            payload = calling.paths_as_text(dict(args))   # a file as text (a converter's arrives as a Path)
            for k, v in arrays.items():
                payload[k] = v
            encoded_arrays: List[Any] = []
            encoded = calling.encode(payload, encoded_arrays, "the arguments")
            cache = str((self.cache_root or _default_cache_root()) / found.id)
            folders = [str(f) for f in self.data_folders()]
            request = {"jsonrpc": "2.0", "id": call.id, "method": "call",
                       "params": {"call": call.id, "contribution": f"{kind}/{c.name}", "function": function,
                                  "args": encoded, "settings": settings, "cache_dir": cache, "folders": folders,
                                  "writable": list(writable), "seed": seed, "protect": list(protect),
                                  "load_only": load_only, "summaries": summaries,
                                  # a converter's or reader's datasets come back as .lbd files (plan 30e)
                                  "lbd_files": kind in calling.FILE_KINDS and function == getattr(c, "function", None)}}
            self._tell_protect(found.id, call.id, protect)
            try:
                w.send(request, encoded_arrays, kept)
            except (OSError, EOFError, ValueError) as e:
                code = self._forget(w)
                raise PluginCrashed(f"{found.name} {found.version} stopped unexpectedly before running "
                                    f"{named['title']} (exit code {code}; {e}). LBD is fine and your data is "
                                    f"unchanged; try again, or turn the plugin off in Settings → Plugins.",
                                    kind="crash", **named) from None
            return self._answer(w, found, call, named, what, limit, on_progress, started)
        finally:
            self._tell_protect(found.id, call.id, None)
            calling.free(kept)
            w.last_used = self.clock()
            w.busy.release()

    def _tell_protect(self, plugin_id: str, call_id: int, protect: Optional[Sequence[str]]) -> None:
        """A call of the plugin starts with `protect` (None: it ended): each of the plugin's
        processes is told what all its running calls are given, so a file an automation (the long
        process) is given is read-only for a view called meanwhile (the other process) too, and
        no longer once the call ended (review 2 #10). Sent as a notification, in order, before the
        call; a process started later is told before its first call."""
        with self._protect_lock:
            running = self._protects.setdefault(plugin_id, {})
            if protect is None:
                running.pop(call_id, None)
            elif protect:
                running[call_id] = list(protect)
            union = sorted({p for paths in running.values() for p in paths})
            with self._lock:
                workers = [w for (pid, _), w in self._workers.items() if pid == plugin_id]
            for w in workers:
                if getattr(w, "told", []) != union:
                    w.notify("protect", paths=union)
                    w.told = union

    def _wait_ready(self, w: _Worker, call: _Call, what: str, named: Dict[str, Any]) -> None:
        if w.ready:
            return
        end = time.monotonic() + self.start_limit
        while time.monotonic() < end:
            if call.stop.is_set():
                self._forget(w)
                raise PluginStopped(f"{what} was {call.why} before it started", kind="stopped", **named)
            try:
                got = w.receive(POLL)
            except _Ended:
                by_lbd = w.ended
                code = self._forget(w)
                if call.stop.is_set():
                    raise PluginStopped(f"{what} was {call.why} before it started", kind="stopped", **named) from None
                if by_lbd:
                    raise self._ended_by_lbd(w, what, named, "before it started") from None
                raise PluginStartFailed(f"LBD couldn't start a process for {named['name']} {named['version']}: it "
                                        f"ended at once (exit code {code}), before any of the plugin's code ran. "
                                        f"Try again; if it keeps failing, the computer may be short of memory, or "
                                        f"a security program may block Python.", kind="crash", **named) from None
            if got is None:
                continue
            message = got[0]
            if message.get("method") == "ready":
                w.ready = True
                return
            if message.get("method") == "log":
                self._logged(w.found, message["params"])
        self._forget(w)
        raise PluginStartFailed(f"LBD couldn't start a process for {named['name']} {named['version']} within "
                                f"{self.start_limit:g} s (Python, numpy and matplotlib load there before any of the "
                                f"plugin's code runs). The computer may be busy: try again in a moment.",
                                kind="load", **named)

    def _logged(self, found: Any, p: Dict[str, Any]) -> None:
        try:
            self.on_log(found.id, found.version, p.get("call"), p.get("level", "Info"), str(p.get("text", "")))
        except Exception:                                 # noqa: BLE001 - a log that fails mustn't stop the call
            _log.exception("writing a plugin's log line")

    def _answer(self, w, found, call, named, what, limit, on_progress, started) -> Result:
        warned: List[str] = []
        seen: Dict[str, int] = {}                              # a warning's text: how often it is kept
        again: Dict[str, int] = {}                             # ... and how often more it came (counted)
        left_out = 0                                           # different warnings past WARNINGS_MAX
        loaded_by = time.monotonic() + self.import_limit     # until "started": the module's import
        deadline: Optional[float] = None                       # after it: the call's limit
        stop_by: Optional[float] = None
        heard = time.monotonic()
        quiet_said = False
        while True:
            now = time.monotonic()
            if call.stop.is_set() and stop_by is None:
                w.notify("cancel", call=call.id)
                stop_by = now + self.stop_wait
            if stop_by is not None and now >= stop_by:
                self._forget(w)
                raise PluginStopped(f"{what} was {call.why}; it didn't stop within {self.stop_wait:g} s, "
                                    f"so its process was ended", kind="stopped", **named)
            if deadline is None and now >= loaded_by:
                self._forget(w)
                raise PluginLoadTimeout(f"{found.name} {found.version} failed to load: importing {named['title']}'s "
                                        f"code took longer than {self.import_limit:g} s. Try again (a first start "
                                        f"after an update can be slow); if it keeps failing, it is a problem in the "
                                        f"plugin: tell its author, or turn it off in Settings → Plugins.",
                                        kind="load", **named)
            if deadline is not None and limit is not None and now >= deadline:
                self._forget(w)
                q = self.questions.crashed(found.id, found.name, found.version,
                                           f"{named['title']} took longer than {limit:g} s")
                raise PluginTimeout(f"{what} took longer than {limit:g} s and was stopped. LBD is fine and your "
                                    f"data is unchanged; try again with less data, or turn the plugin off in "
                                    f"Settings → Plugins.", kind="timeout", question=q.id if q else None, **named)
            if deadline is not None and limit is None and not quiet_said and now - heard >= self.quiet:
                quiet_said = True
                if on_progress is not None:
                    on_progress(Progress(call.id, 0.0, 0.0, f"{found.name} hasn't reported progress for "
                                                            f"{self.quiet:g} s", quiet=now - heard))
            try:
                got = w.receive(POLL)
            except _Ended:
                by_lbd = w.ended
                code = self._forget(w)
                if by_lbd and call.stop.is_set():       # ended by LBD: turned off, or the viewer stops
                    raise PluginStopped(f"{what} was {call.why}", kind="stopped", **named) from None
                if by_lbd:                               # ended by LBD for another reason: not a crash, not asked
                    raise self._ended_by_lbd(w, what, named, "") from None
                q = self.questions.crashed(found.id, found.name, found.version,
                                           f"its process ended while running {named['title']} (exit code {code})")
                raise PluginCrashed(f"{found.name} {found.version} stopped unexpectedly while running "
                                    f"{named['title']} (exit code {code}). LBD is fine and your data is unchanged; "
                                    f"try again, or turn the plugin off in Settings → Plugins.",
                                    kind="crash", question=q.id if q else None, **named) from None
            if got is None:
                continue
            message, arrays, shared = got
            method = message.get("method")
            if method is not None:
                p = message.get("params") or {}
                if method == "log":                       # with its own call: a late line of a stopped call
                    self._logged(found, p)                # stays that call's, a line between calls has none
                    continue
                if p.get("call") != call.id:
                    continue                              # a late report of an earlier call, or of none
                if method == "started":
                    deadline = time.monotonic() + (limit or 0.0)
                    heard = time.monotonic()
                elif method == "progress":
                    heard, quiet_said = time.monotonic(), False
                    if on_progress is not None:
                        on_progress(Progress(call.id, float(p.get("done", 0)), float(p.get("total", 1)),
                                             str(p.get("text", ""))))
                elif method == "row":                     # one item ended (ctx.row): progress too
                    heard, quiet_said = time.monotonic(), False
                    if on_progress is not None:
                        on_progress(Progress(call.id, 0.0, 0.0, "", row={
                            "item": str(p.get("item", "")), "status": str(p.get("status", "done")),
                            "text": str(p.get("text", ""))}))
                elif method == "warn":                    # `named`: it names the plugin already (the file watcher's)
                    text = str(p.get("text", ""))
                    text = text if p.get("named") else f"{found.name}: {text}"
                    more = p.get("again")                 # the worker counted the rest (review 30h #5)
                    if p.get("refused") or text in call.refused_texts:     # the file watcher's: counted for LBD's log
                        call.refused_first = call.refused_first or text
                        call.refused_texts.add(text)
                        call.refused += more if isinstance(more, int) and more > 0 else int(p.get("more") or 1)
                    if isinstance(more, int) and more > 0:
                        if text in seen:
                            again[text] = again.get(text, 0) + more
                    elif seen.get(text, 0) >= SAME_KEPT:
                        again[text] = again.get(text, 0) + 1
                    elif len(warned) < WARNINGS_MAX:
                        warned.append(text)
                        seen[text] = seen.get(text, 0) + 1
                    else:
                        left_out += 1
                continue
            if message.get("id") != call.id:
                if shared:
                    w.notify("release", names=shared)
                continue                                  # the answer of an earlier, stopped call
            if shared:
                w.notify("release", names=shared)
            took = time.monotonic() - started
            if "error" in message:
                raise self._failure(message["error"], found, call, named, what, w)
            value = calling.decode(message["result"].get("value"), arrays)
            summaries = calling.decode(message["result"].get("summaries") or [], arrays)
            last = {t: i for i, t in enumerate(warned)}
            warned = [t + (f" (and {again[t]} more like it)" if again.get(t) and last[t] == i else "")
                      for i, t in enumerate(warned)]
            if left_out:
                warned.append(f"{found.name}: … and {left_out} more different warnings in this call (its log has them)")
            result = Result(value, warned, call.id, took, found.id, found.version)
            result.summaries = summaries
            return result

    @staticmethod
    def _ended_by_lbd(w: _Worker, what: str, named: Dict[str, Any], when: str) -> "PluginStopped":
        """A call whose process LBD ended (a newer copy of the plugin replaced it, it was idle): not
        the plugin's crash, so no crash question."""
        why = f": {w.ended_why}" if w.ended_why else ""
        return PluginStopped(f"{what} was stopped{(' ' + when) if when else ''}: LBD ended its process{why}. "
                             f"Try again.", kind="stopped", **named)

    def _failure(self, error: Dict[str, Any], found, call, named, what, w) -> Exception:

        code, text = error.get("code"), str(error.get("message", ""))
        trace = (error.get("data") or {}).get("traceback", "")
        if code == pw.INTERNAL:                          # LBD's own part of the worker: a bug in LBD
            return RuntimeError(f"LBD's process for {found.name} {found.version} couldn't run {named['title']}: {text}")
        if code == pw.PLUGIN_ERROR:
            return PluginFailure(f"{what}: {text}", kind="error", **named)
        if code == pw.CANCELLED:
            return PluginStopped(f"{what} was {call.why}", kind="stopped", **named)
        if code == pw.LOAD:
            return PluginFailure(f"{found.name} {found.version} failed to load: {text}. It is a problem in the "
                                 f"plugin: reinstall it or tell its author.", kind="load", traceback=trace, **named)
        if code == pw.BAD_RESULT:
            return PluginFailure(f"{what} gave an answer LBD can't take: {text}. It is a problem in the plugin.",
                                 kind="result", **named)
        refusal = (error.get("data") or {}).get("type")
        if refusal in ("WriteRefused", "ProcessRefused", "RefusedTooOften"):   # the file watcher's (or worker's) own words
            refused = text.split(": ", 1)[1] if text.startswith(f"{refusal}: ") else text
            return PluginFailure(f"{refused} Its call ({named['title']}) ended there; the details are in its log.",
                                 kind="fault", traceback=trace, **named)
        return PluginFailure(f"{what} failed: {text.rstrip('.')}. It is a problem in the plugin, not in LBD or your data; "
                             f"the details are in its log.", kind="fault", traceback=trace, **named)


SEED_MAX = 2 ** 53          # seeds are whole numbers below this: exact as JSON numbers in every language


def new_seed() -> int:
    """A seed from the system's random source (plan 30e, 3e: `random = true`)."""
    import secrets

    return secrets.randbelow(SEED_MAX)


def check_seed(seed: Any) -> int:
    """A seed asked for (to make numbers again): a whole number 0 … 2**53 - 1, else CallRefused."""
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < SEED_MAX:
        raise CallRefused(f"a seed is a whole number from 0 to {SEED_MAX - 1}, not {seed!r}")
    return seed


def _check_display_size(value: Any, title: str, found: Any, named: Dict[str, Any]) -> None:
    """An answer the page only shows (DISPLAY_KINDS) is at most DISPLAY_MAX as JSON: a larger one
    is the plugin's failure ("result"), said where its part is."""
    size = calling.display_size(value)
    if size > DISPLAY_MAX:
        raise PluginFailure(f"{title} of {found.name} {found.version} gave an answer LBD can't take: "
                            f"{size / 1024:.0f} KB to show, more than the {DISPLAY_MAX // 1024} KB a part of the "
                            f"page shows. It is a problem in the plugin: return fewer rows or shorter texts.",
                            kind="result", **named)


def _asked(args: Any, arrays: Optional[Dict[str, Any]], where: Optional[str]) -> str:
    """What a call was given, for LBD's line in the plugin's log: the parameters by name, the
    arrays by name, type and shape, and the file it is about. Never their values: a parameter may
    be a number read from the data."""
    if isinstance(args, dict) and set(args) == {"parameters", "settings"}:
        args = args["parameters"]
    names = sorted(args) if isinstance(args, dict) else []
    parts = []
    if names:
        parts.append("parameters " + ", ".join(names))
    for name, a in sorted((arrays or {}).items()):
        shape = getattr(a, "shape", None)
        parts.append(f"array {name} ({getattr(a, 'dtype', type(a).__name__)}, {tuple(shape) if shape is not None else '?'})")
    if where:
        parts.append(f"on {where}")
    return (" with " + "; ".join(parts)) if parts else ""


def _log_line(plugin_id: str, version: str, call_id: Optional[int], level: str, text: str) -> None:
    """A host without the plugins' logs (tests, scripts): a plugin's line into Python's logging,
    never lost."""
    number = {"Trace": 5, "Debug": logging.DEBUG, "Info": logging.INFO, "Warning": logging.WARNING}.get(level, logging.ERROR)
    _log.log(number, "[%s %s] [call %s] %s", plugin_id, version, call_id, text)
