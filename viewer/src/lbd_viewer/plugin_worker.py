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
`Quantity`, `Number`, `Curve`, `Mark`, `Analysis`, `FileResults`, `MetaProposal`).

Before the plugin's code is imported the worker installs **the file watcher** (`Watch`): an audit
hook that refuses changing a measurement file (`.lbd`, `.lbd.writing`) or anything in a data
folder: opening it for writing (or to be deleted when closed), deleting, renaming or moving it,
cutting it short (truncate), a hard link to it, changing its permissions or times, making a folder
in a data folder, and deleting a folder that is or holds one; and `h5py.File` wrapped the same way
(HDF5 opens files in C, which the audit hook doesn't see). The plugin gets a PermissionError; LBD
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
import stat
import sys
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

LOCAL_NAMES = ("localhost", "127.0.0.1", "::1", "0.0.0.0")   # looked up without the internet
SMALL = 1 << 20                  # arrays up to 1 MB go through the pipe; bigger ones by shared memory
PARENT_CHECK = 2.0               # seconds between the worker's checks that the viewer still runs

# JSON-RPC 2.0 error codes of a call (the range -32000…-32099 is the server's own)
PLUGIN_ERROR = -32001            # the plugin raised PluginError: a message for the user
CANCELLED = -32002               # Stop: the plugin raised Cancelled
FAULT = -32003                   # any other exception: a fault in the plugin
BAD_RESULT = -32004              # a result that can't cross the pipe (not JSON values and arrays)
LOAD = -32005                    # importing the plugin's module failed
NO_METHOD = -32601               # JSON-RPC's "method not found"
INTERNAL = -32603                # JSON-RPC's "internal error": LBD's own part of the worker failed

# The data types of lbd.plugins that cross the pipe as {"$type": name, "fields": {...}}
TYPES = ("Grid", "Quantity", "Number", "Curve", "Mark", "Analysis", "FileResults", "MetaProposal")
LEVELS = {5: "Trace", 10: "Debug", 20: "Info", 30: "Warning", 40: "Error"}
# The kinds whose calls may ask LBD for a summary file (ctx.save_summary; plan 30e, 3e)
SUMMARY_KINDS = ("commands", "file_actions", "actions", "automations")
# ... but not when a plugin's own screen asked for the call (lbd.call: no user action; review 2 #8)
SCREEN_SAVES = "a plugin's screen can't save files; use its action or command"


class Unsendable(TypeError):
    """A value that can't cross the pipe: only JSON values, numpy arrays and lbd.plugins' types."""

    cause = "a plugin"           # lbd.io.A_PLUGIN (not imported here: this module stays light)


# ---- values <-> JSON and arrays ------------------------------------------------------------------


def encode(value: Any, arrays: List[Any], where: str = "the value") -> Any:
    """`value` as JSON values, its numpy arrays appended to `arrays` and named {"$array": i}.
    Raises Unsendable naming where the value was found."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, complex):
        return {"$complex": [value.real, value.imag]}
    np = sys.modules.get("numpy")
    if np is not None:
        if isinstance(value, np.ndarray):
            if isinstance(value, np.ma.MaskedArray):
                raise Unsendable(f"{where} is a masked array, whose mask LBD can't take: fill it "
                                 f"(a.filled(np.nan)) or pass the mask as an array of its own")
            if value.dtype.hasobject:
                raise Unsendable(f"{where} is an array of Python objects; only arrays of numbers, "
                                 f"booleans or text can be passed")
            arrays.append(value)
            return {"$array": len(arrays) - 1}
        if isinstance(value, np.generic):
            return encode(value.item(), arrays, where)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise Unsendable(f"{where} has the key {k!r}; keys must be text")
            out[k] = encode(v, arrays, f"{where}[{k!r}]")
        if any(k.startswith("$") for k in out):
            return {"$dict": out}           # a plugin's own key starting with $ stays its own
        return out
    if isinstance(value, (list, tuple)):
        return [encode(v, arrays, f"{where}[{i}]") for i, v in enumerate(value)]
    name = type(value).__name__
    if name in TYPES and type(value).__module__ == "lbd.plugins.api":
        import dataclasses

        fields = {f.name: encode(getattr(value, f.name), arrays, f"{where}.{f.name}")
                  for f in dataclasses.fields(value)}
        return {"$type": name, "fields": fields}
    raise Unsendable(f"{where} is a {type(value).__module__}.{name}, which LBD can't take: "
                     f"use JSON values (numbers, text, lists, dicts), numpy arrays or lbd.plugins' types")


def decode(value: Any, arrays: List[Any]) -> Any:
    """The value `encode` made, with its arrays put back."""
    if isinstance(value, list):
        return [decode(v, arrays) for v in value]
    if not isinstance(value, dict):
        return value
    if "$array" in value and len(value) == 1:
        return arrays[value["$array"]]
    if "$complex" in value and len(value) == 1:
        re, im = value["$complex"]
        return complex(re, im)
    if "$dict" in value and len(value) == 1:
        return {k: decode(v, arrays) for k, v in value["$dict"].items()}
    if "$type" in value and set(value) == {"$type", "fields"}:
        if value["$type"] not in TYPES:
            raise Unsendable(f"unknown type {value['$type']!r}")
        from lbd.plugins import api

        fields = {k: decode(v, arrays) for k, v in value["fields"].items()}
        for k in ("labels",):
            if isinstance(fields.get(k), list):
                fields[k] = tuple(fields[k])
        return getattr(api, value["$type"])(**fields)
    return {k: decode(v, arrays) for k, v in value.items()}


def _attach(name: str) -> Any:
    """Open the shared memory `name` the other side made. Python 3.13+: without tracking it here
    (`track=False`): its maker removes it. Before 3.13 (POSIX) opening it registers it with the
    resource tracker once more; that is harmless, because the plugin's process (spawned) shares the
    viewer's tracker, which holds each name once: the maker's `unlink` unregisters it, and a block
    whose maker was ended before freeing it is removed by the tracker when the viewer ends.
    Unregistering it here would take the maker's registration away (a KeyError on its unlink, and
    a block left in /dev/shm if the viewer is killed)."""
    from multiprocessing import shared_memory

    if sys.version_info >= (3, 13):
        return shared_memory.SharedMemory(name=name, track=False)
    return shared_memory.SharedMemory(name=name)


def _dtype_text(dtype: Any) -> Any:
    """A dtype as JSON: its text (`<f8`), or for a structured dtype its fields as numpy's .npy
    files keep them, so the field names come back."""
    np = sys.modules["numpy"]
    return np.lib.format.dtype_to_descr(dtype) if dtype.fields else dtype.str


def _dtype_of(text: Any) -> Any:
    """The dtype `_dtype_text` wrote (JSON made its tuples lists)."""
    import numpy as np

    if isinstance(text, str):
        return np.dtype(text)

    def field(f: List[Any]) -> Tuple[Any, ...]:     # [name or [title, name], descr, shape?]
        name, descr, *shape = f
        name = tuple(name) if isinstance(name, list) else name
        descr = descr if isinstance(descr, str) else [field(x) for x in descr]
        return (name, descr, tuple(shape[0])) if shape else (name, descr)

    return np.lib.format.descr_to_dtype([field(f) for f in text])


def free(blocks: List[Any]) -> None:
    """Close and remove shared memory this process made (the other side has its copy)."""
    for shm in blocks:
        try:
            shm.close()
            shm.unlink()
        except (FileNotFoundError, OSError, BufferError):
            pass
    blocks.clear()


def send(conn: Any, message: Dict[str, Any], arrays: List[Any], kept: List[Any]) -> None:
    """Send one JSON-RPC message with its arrays: their descriptions go into the message's
    `params` or `result` (key `arrays`), small ones follow as raw frames, big ones go into shared
    memory, appended to `kept` (freed by the sender once the other side has copied them)."""
    import json

    descs, frames = [], []
    for a in arrays:
        np = sys.modules["numpy"]
        a = np.ascontiguousarray(a).reshape(np.shape(a))     # ascontiguousarray makes a 0-d array 1-d
        desc = {"dtype": _dtype_text(a.dtype), "shape": list(a.shape)}
        if a.nbytes > SMALL:
            from multiprocessing import shared_memory

            shm = shared_memory.SharedMemory(create=True, size=a.nbytes)
            kept.append(shm)
            np.ndarray(a.shape, a.dtype, buffer=shm.buf)[...] = a
            desc["shm"] = shm.name
        else:
            frames.append(a)
        descs.append(desc)
    if descs:
        body = message.get("params") if "params" in message else message.get("result")
        body["arrays"] = descs
    data = json.dumps(message, allow_nan=True).encode("utf-8")
    conn.send_bytes(data)
    for a in frames:                                         # as bytes: also a structured dtype's
        conn.send_bytes(memoryview(a.reshape(-1).view(sys.modules["numpy"].uint8)) if a.nbytes else b"")


def receive(conn: Any, readonly: bool = False) -> Tuple[Dict[str, Any], List[Any], List[str]]:
    """One message, its arrays (copies: the sender may free its memory) and the names of the
    shared memory they came from (to tell the sender it may free them)."""
    import json

    message = json.loads(conn.recv_bytes().decode("utf-8"))
    body = message.get("params") if "params" in message else message.get("result")
    descs = body.pop("arrays", []) if isinstance(body, dict) else []
    arrays, names = [], []
    if descs:
        import numpy as np
    for desc in descs:
        dtype, shape = _dtype_of(desc["dtype"]), tuple(desc["shape"])
        if "shm" in desc:
            shm = _attach(desc["shm"])
            try:
                a = np.ndarray(shape, dtype, buffer=shm.buf).copy()
            finally:
                shm.close()
            names.append(desc["shm"])
        else:
            a = np.frombuffer(conn.recv_bytes(), dtype=dtype).reshape(shape)
            a = a.copy() if not readonly else a
        if readonly:
            a.setflags(write=False)
        arrays.append(a)
    return message, arrays, names


# ---- the file watcher ----------------------------------------------------------------------------

PROTECTED_SUFFIXES = (".lbd", ".lbd.writing")     # measurement files, and files being measured
O_TEMPORARY = getattr(os, "O_TEMPORARY", 0)       # Windows: the file is deleted when it is closed


def _plain(p: str) -> str:
    """Without Windows' long-path prefix (\\\\?\\C:\\…, \\\\?\\UNC\\server\\…): the same file."""
    if p.startswith("\\\\?\\UNC\\"):
        return "\\\\" + p[8:]
    if p.startswith("\\\\?\\"):
        return p[4:]
    return p


def _norm(path: str) -> str:
    return os.path.normcase(_plain(os.path.abspath(path)))


def _forms(path: str, follow: bool = True) -> List[str]:
    """The path as written (absolute) and as it really is on the disk (a junction or link
    followed, an 8.3 short name made long, a \\\\?\\ prefix taken off), each normcased: a write is
    judged by both, so no other spelling of a data folder gets past the watcher. `follow=False`:
    the path's last part isn't followed, the folders above it are (deleting, renaming or moving a
    link or a junction changes the link, never what it points to)."""
    written = _norm(path)
    try:
        if follow:
            real = os.path.realpath(path)
        else:
            parent, name = os.path.split(os.path.abspath(_plain(path)).rstrip("\\/"))
            real = os.path.join(os.path.realpath(parent), name) if name else os.path.realpath(path)
        real = os.path.normcase(_plain(real))
    except (OSError, ValueError):
        real = written
    return [written] if real == written else [written, real]


def _full_path(path: str) -> str:
    """The path absolute, with the system's separators: one spelling of a file in the log."""
    return os.path.normpath(os.path.abspath(_plain(path)))


def _file_name(path: str) -> str:
    """The file's (or folder's) name, as a refusal says it."""
    full = _full_path(path)
    return os.path.basename(full.rstrip("\\/")) or full


def _inside(p: str, folders: List[str]) -> bool:
    return any(p == f or p.startswith(f.rstrip(os.sep) + os.sep) for f in folders)


def _main_stream(text: str) -> str:
    """Windows: the file a named stream belongs to (`a.txt:notes`, `a.txt::$DATA` → `a.txt`):
    writing a stream changes the file (its size and time, as a sync program sees it). Elsewhere,
    the path as it is (`:` is a plain character there)."""
    if os.name != "nt":
        return text
    drive, rest = os.path.splitdrive(text)
    head, tail = rest[:len(rest) - len(rest.lstrip("\\/"))], rest.lstrip("\\/")
    parts = tail.replace("/", "\\").split("\\")
    if ":" not in parts[-1]:
        return text
    parts[-1] = parts[-1].split(":", 1)[0]
    return drive + head + "\\".join(parts)


Identity = Tuple[int, int]


def _device_path(text: str) -> bool:
    """A Windows device that isn't a file on a disk (`\\\\.\\pipe\\…`, `\\\\.\\NUL`): never looked
    at (opening a pipe to look would take its place)."""
    if os.name != "nt" or not text.startswith(("\\\\.\\", "\\\\?\\", "//./", "//?/")):
        return False
    rest = text[4:].replace("/", "\\").lower()
    return not (len(rest) >= 2 and rest[1] == ":" or rest.startswith(("unc\\", "volume{", "globalroot\\")))


def _identity(path: str, follow: bool = True) -> Optional[Identity]:
    """The file's identity on its disk, (device, file number): the same for every spelling of it
    (a share of this computer, \\\\?\\, a junction, an 8.3 name, another hard link). None: not there,
    not readable, or a file system that gives no file number."""
    try:
        s = os.stat(path) if follow else os.lstat(path)
    except (OSError, ValueError):
        return None
    return (s.st_dev, s.st_ino) if s.st_ino else None


def _identities(path: str, follow: bool = True) -> Tuple[Optional[Identity], List[Identity]]:
    """The identity of `path` (`follow`: as `_forms`) and of each existing folder above it, nearest
    first. A few os.stat calls (some microseconds each); only for changes, never for reading."""
    if _device_path(path):
        return None, []
    try:
        full = os.path.abspath(path)
    except (OSError, ValueError):
        return None, []
    own = _identity(full, follow)
    above: List[Identity] = []
    current = full.rstrip("\\/") or full
    while True:
        parent = os.path.dirname(current)
        if not parent or parent == current:
            break
        found = _identity(parent)
        if found is not None:
            above.append(found)
        current = parent
    return own, above


class WriteRefused(PermissionError):
    """The file watcher refused a change of measured data (a plugin's mistake, told to it as a
    PermissionError). `lbd_refused`: lbd's own error words let it pass as it is (lbd.io), so a
    refused `lbd.open(path, "r+")` isn't said as a damaged file."""

    cause = "a plugin"           # lbd.io.A_PLUGIN (not imported here: this module stays light)
    lbd_refused = True


# What a refused change says (the rule of plan 30: measured data is never changed by a plugin):
# "<plugin> tried to <verb> <file>. Plugins may not change <what>; nothing was <done>. …"
ACTIONS = {"write": ("write into", "written"), "delete": ("delete", "deleted"),
           "move": ("rename or move", "moved"), "truncate": ("cut short", "changed"),
           "delete folder": ("delete the folder", "deleted"), "link": ("make a hard link to", "linked"),
           "permissions": ("change the permissions of", "changed"), "times": ("change the times of", "changed"),
           "make folder": ("make the folder", "made")}
WHAT_TO_DO = ("For the plugin's author: write scratch files in ctx.temp_dir (or ctx.cache_dir), and return "
              "results to LBD, which saves them once the user confirms.")


def _program_name(executable: Any, args: Any) -> str:
    """The name of the program `subprocess.Popen` starts (its audit event's executable and args:
    a list, or on Windows a command line)."""
    first: Any = executable
    if not first:
        if isinstance(args, (list, tuple)):
            first = args[0] if args else ""
        else:
            text = os.fsdecode(args) if isinstance(args, (str, bytes)) else str(args)
            text = text.strip()
            first = text[1:].split('"', 1)[0] if text.startswith('"') else text.split(" ", 1)[0]
    try:
        return os.path.basename(os.fsdecode(first)) or str(first)
    except TypeError:
        return str(first)


# _winapi.CreateFile (Windows' own open, review 2 #9): the access rights that change a file
# (GENERIC_WRITE, GENERIC_ALL, MAXIMUM_ALLOWED, FILE_WRITE_DATA, FILE_APPEND_DATA, FILE_WRITE_EA,
# FILE_WRITE_ATTRIBUTES, DELETE, WRITE_DAC, WRITE_OWNER), the dispositions that make or empty one
# (CREATE_NEW, CREATE_ALWAYS, OPEN_ALWAYS, TRUNCATE_EXISTING), and delete-on-close
WRITE_ACCESS = 0x40000000 | 0x10000000 | 0x02000000 | 0x2 | 0x4 | 0x10 | 0x100 | 0x10000 | 0x40000 | 0x80000
CREATING = (1, 2, 4, 5)
FILE_FLAG_DELETE_ON_CLOSE = 0x04000000
# the audit events of a program started (subprocess, os.system, os.startfile, os.spawn*, os.exec*)
PROGRAM_EVENTS = ("subprocess.Popen", "os.system", "os.startfile", "os.spawn", "os.exec", "os.posix_spawn")


def _started(event: str, args: tuple) -> str:
    """The name of the program a PROGRAM_EVENTS event starts."""
    if event == "subprocess.Popen":
        return _program_name(args[0], args[1])
    if event == "os.system":
        return _program_name(None, args[0])
    if event == "os.spawn":
        return _program_name(args[1], None)
    return _program_name(args[0], None)                   # os.startfile, os.exec, os.posix_spawn: the path


def _local(host: str) -> bool:
    """This computer (loopback: 127.0.0.0/8, ::1, localhost, 0.0.0.0): never the internet."""
    name = host.lower().strip("[]")
    if name in LOCAL_NAMES or name.endswith(".localhost"):
        return True
    import ipaddress

    try:
        address = ipaddress.ip_address(name.split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return address.is_loopback or address.is_unspecified or bool(mapped and mapped.is_loopback)


def _watch_asyncio(watch: "Watch") -> None:
    """asyncio's proactor (Windows) connects and sends by Windows' own calls (ConnectEx,
    WSASendTo), which raise no audit event: its `connect` and `sendto` are wrapped once
    `asyncio.windows_events` is imported (an import hook, so a plugin that never uses asyncio
    never loads it). Elsewhere asyncio uses the socket's own calls, which the audit hook sees."""
    if os.name != "nt":
        return

    def wrap(module: Any) -> None:
        proactor = getattr(module, "IocpProactor", None)
        if proactor is None or getattr(proactor.connect, "_lbd_watched", False):
            return
        connect, sendto = proactor.connect, proactor.sendto

        def watched_connect(self, conn, address):
            if not watch.network:
                watch._address("connected to", address)
            return connect(self, conn, address)

        def watched_sendto(self, conn, buf, flags=0, addr=None):
            if not watch.network and addr is not None:
                watch._address("sent data to", addr)
            return sendto(self, conn, buf, flags, addr)

        watched_connect._lbd_watched = True
        proactor.connect, proactor.sendto = watched_connect, watched_sendto

    if "asyncio.windows_events" in sys.modules:
        wrap(sys.modules["asyncio.windows_events"])
        return

    class Finder:
        """Finds nothing itself: wraps the loader of asyncio.windows_events so the module is
        watched right after it runs."""

        @staticmethod
        def find_spec(name, path=None, target=None):
            if name != "asyncio.windows_events":
                return None
            sys.meta_path.remove(Finder)
            try:
                import importlib.util

                spec = importlib.util.find_spec(name)
            finally:
                sys.meta_path.insert(0, Finder)
            if spec is None or spec.loader is None:
                return spec
            run = spec.loader.exec_module

            def exec_module(module):
                run(module)
                wrap(module)
                if Finder in sys.meta_path:
                    sys.meta_path.remove(Finder)

            spec.loader.exec_module = exec_module
            return spec

    sys.meta_path.insert(0, Finder)


class Watch:
    """What the plugin's process may not change, and what it does about it.

    `folders`: the data folders (nothing in them is written, deleted, renamed, moved, linked or
    cut short); `writable`: the plugin's own folders (its cache, a call's temporary folder), free
    even inside a data folder; `network`: whether the plugin declared internet use.
    `on_refused(path, how, message)` and `on_network(what)` tell LBD (the worker sends a
    warning and a log line); `what`: "connected to <host:port>", "sent data to <host:port>" (UDP's
    sendto, sendmsg), "looked up the address of <name>" (DNS). `on_program(name)`: a program the
    plugin started (an Info line: what it does is beyond LBD's watch, as native libraries are).
    Paths are compared as written and as they really are (`_forms`), and by the file's identity
    on its disk (`_identities`: the target and every existing folder above it), so another
    spelling (a share of this computer, \\\\?\\UNC\\…, an earlier hard link) is judged the same;
    a named stream is judged as its file (`_main_stream`). `others`: what the calls of the
    plugin's other process are given (`set_others`), protected here too while they run."""

    def __init__(self, name: str, folders: List[str] = (), writable: List[str] = (), network: bool = False,
                 on_refused: Optional[Callable[[str, str, str], None]] = None,
                 on_network: Optional[Callable[[str], None]] = None,
                 on_program: Optional[Callable[[str], None]] = None):
        self.name = name
        self._others: List[str] = []
        self.set_folders(list(folders), list(writable))
        self.network = network
        self.on_refused = on_refused
        self.on_network = on_network
        self.networked: set = set()          # addresses already said (once each per call)
        self.on_program = on_program
        self.programs: set = set()           # programs it started, said once each per call

    def set_folders(self, folders: List[str], writable: List[str]) -> None:
        self._mine = (list(folders), list(writable))
        self._build()

    def set_others(self, protect: List[str]) -> None:
        """What the plugin's other process's running calls are given (review 2 #10): read-only
        here too until LBD says they ended (an empty list)."""
        self._others = list(protect)
        self._build()

    def _build(self) -> None:
        folders, writable = self._mine[0] + self._others, self._mine[1]
        folder_ids, file_ids, around = set(), set(), set()
        for folder in folders:
            try:
                s = os.stat(folder)
            except (OSError, ValueError):
                continue
            if s.st_ino:
                (folder_ids if stat.S_ISDIR(s.st_mode) else file_ids).add((s.st_dev, s.st_ino))
            around.update(_identities(folder)[1])         # the folders holding it
        free_ids = {i for w in writable for i in [_identity(w)] if i is not None}
        # assigned whole (the reader thread may call set_others while the plugin's code runs)
        self.folder_ids, self.file_ids, self.around, self.free_ids = folder_ids, file_ids, around, free_ids
        self.folders = [f for folder in folders for f in _forms(folder)]
        self.writable = [f for folder in writable for f in _forms(folder)]

    def _text(self, path: Any) -> Optional[str]:
        if isinstance(path, int):
            return None                                   # an open file's number: opened before
        try:
            return os.fsdecode(os.fspath(path))
        except TypeError:
            return None

    def _free(self, forms: List[str]) -> bool:
        """In the plugin's own folders, as written and as it really is."""
        return bool(self.writable) and all(_inside(f, self.writable) for f in forms)

    def protected(self, path: Any, follow: bool = True) -> Optional[str]:
        """The file as said to the user, when `path` is a measurement file or in a data folder and
        not in the plugin's own folders; else None. `follow`: as `_forms`."""
        text = self._text(path)
        if text is None:
            return None
        main = _main_stream(text)
        file_ids = self.file_ids
        if file_ids and _identity(main, follow) in file_ids:
            return text                                   # a file a call is given, by any of its names
        forms = _forms(main, follow)
        if self._free(forms):
            return None
        if any(f.lower().rstrip(". ").endswith(PROTECTED_SUFFIXES) or _inside(f, self.folders) for f in forms):
            return text
        own, above = _identities(main, follow)            # another spelling of a data folder (review 2 #1)
        for found in ([own] if own is not None else []) + above:
            if found in self.free_ids:
                return None
            if found in self.folder_ids:
                return text
        return None

    def holds_protected(self, path: Any, follow: bool = True) -> Optional[str]:
        """`protected(path)`, or the folder as said to the user when a data folder is inside it
        (deleting or moving it would take the data along)."""
        shown = self.protected(path, follow)
        text = self._text(path)
        if shown is not None or text is None:
            return shown
        main = _main_stream(text)
        forms = _forms(main, follow)
        if self._free(forms):
            return None
        if any(_inside(f, [p]) for f in self.folders for p in forms):
            return text
        own = None if _device_path(main) else _identity(main, follow)
        return text if own is not None and own in self.around else None

    def message(self, path: str, action: str = "write") -> str:
        """The words of a refusal: the file (or folder) by its name; its full path goes to the
        plugin's log (`refuse`)."""
        verb, done = ACTIONS[action]
        measured = _norm(path).lower().rstrip(". ").endswith(PROTECTED_SUFFIXES)
        what = ("measurement files" if measured else
                "your data folders" if action in ("delete folder", "make folder") else "files in your data folders")
        return (f"{self.name} tried to {verb} {_file_name(path)}. Plugins may not change {what}; "
                f"nothing was {done}. {WHAT_TO_DO}")

    def refuse(self, path: str, how: str, action: str = "write") -> WriteRefused:
        """The refusal raised in the plugin; `on_refused` gets the full path, spelled one way (the
        system's separators), for the plugin's log."""
        message = self.message(path, action)
        if self.on_refused is not None:
            self.on_refused(_full_path(path), how, message)
        return WriteRefused(message)

    def _check(self, path: Any, how: str, action: str, whole: bool = False, follow: bool = True) -> None:
        shown = self.holds_protected(path, follow) if whole else self.protected(path, follow)
        if shown is not None:
            raise self.refuse(shown, how, action)

    # the audit hook (sys.addaudithook): called for every audited event of this process. Deleting,
    # renaming or moving judges a link by its own place (follow=False): it changes the link only.
    def audit(self, event: str, args: tuple) -> None:
        if event == "open":
            path, mode, flags = args
            if isinstance(flags, int) and flags & O_TEMPORARY:     # Windows: deleted when it is closed
                self._check(path, "os.open(..., O_TEMPORARY)", "delete")
            if _writes(mode, flags):
                self._check(path, f"open(..., {mode!r})" if mode else f"os.open(..., flags={flags})", "write")
        elif event == "os.remove":                       # os.remove, os.unlink, Path.unlink
            self._check(args[0], "os.remove", "delete", follow=False)
        elif event == "os.rename":                       # os.rename, os.replace, Path.rename/replace, shutil.move
            self._check(args[0], "os.rename", "move", whole=True, follow=False)
            self._check(args[1], "os.rename", "write", follow=False)    # over a measurement file, or into a data folder
        elif event == "os.truncate":                     # os.truncate (a path; an open file number was opened before)
            self._check(args[0], "os.truncate", "truncate")
        elif event in ("os.rmdir", "shutil.rmtree"):     # os.rmdir, os.removedirs, shutil.rmtree
            self._check(args[0], event, "delete folder", whole=True, follow=False)
        elif event == "os.link":                         # a second name of a protected file: writing it changes the file
            self._check(args[0], event, "link")
            self._check(args[1], event, "write", follow=False)
        elif event == "os.symlink":                      # a new name in a data folder, or over a measurement file
            self._check(args[1], event, "write", follow=False)
        elif event == "os.mkdir" and args[2] in (None, -1):    # a new folder in a data folder (dir_fd: see the gaps)
            if not os.path.lexists(args[0]):             # one there already: mkdir fails by itself (makedirs' exist_ok)
                self._check(args[0], event, "make folder", follow=False)
        elif event == "os.chmod" and args[2] in (None, -1):    # read-only: LBD couldn't write its labels into it
            self._check(args[0], event, "permissions")
        elif event == "os.utime" and args[3] in (None, -1):    # dir_fd -1 (or None): a path of its own
            self._check(args[0], event, "times")
        elif event == "_winapi.CopyFile2":               # shutil.copy/copy2 on Windows (Python 3.12+)
            self._check(args[1], "shutil.copy (CopyFile2)", "write")
        elif event == "_winapi.CreateFile":              # Windows' own open (review 2 #9): what it asks to do
            name, access, _, disposition, flags = args
            if isinstance(name, str) and not _device_path(name):
                if isinstance(flags, int) and flags & FILE_FLAG_DELETE_ON_CLOSE:
                    self._check(name, "_winapi.CreateFile(..., FILE_FLAG_DELETE_ON_CLOSE)", "delete")
                if (isinstance(access, int) and access & WRITE_ACCESS) or disposition in CREATING:
                    self._check(name, "_winapi.CreateFile(..., write access)", "write")
        elif event == "_winapi.CreateJunction":          # a junction: a new name in a data folder
            self._check(args[1], event, "write", follow=False)
        elif event in ("socket.connect", "socket.sendto", "socket.sendmsg") and not self.network:
            self._address("connected to" if event == "socket.connect" else "sent data to", args[1])
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr") and not self.network:
            host = args[0]                               # a name looked up (DNS can carry data too)
            if isinstance(host, bytes):
                host = host.decode("ascii", "replace")
            if isinstance(host, str) and host and not _local(host):
                self._said(f"looked up the address of {host}" if event != "socket.gethostbyaddr"
                           else f"looked up the name of {host}")
        elif event == "socket.getnameinfo" and not self.network:
            address = args[0]
            if isinstance(address, tuple) and address and isinstance(address[0], str) and not _local(address[0]):
                self._said(f"looked up the name of {address[0]}")
        elif self.on_program is not None and event in PROGRAM_EVENTS:   # logged only: what LBD can't watch
            self._program(_started(event, args))

    def _address(self, verb: str, address: Any) -> None:
        """A connection or data sent to `address` (host, port, …): said unless it is this computer
        (loopback: 127.0.0.0/8, ::1, localhost; asyncio's own pair of sockets is one). Other
        addresses (a local pipe's name, a Unix socket's path) aren't the internet: not said."""
        if isinstance(address, tuple) and len(address) >= 2 and isinstance(address[0], str) \
                and not _local(address[0]):
            self._said(f"{verb} {address[0]}:{address[1]}")

    def _program(self, program: str) -> None:
        if program and program not in self.programs:
            self.programs.add(program)
            self.on_program(program)

    def _said(self, what: str) -> None:
        """Undeclared internet use, said once per call (`on_network`: a Warning in the plugin's log)."""
        if what not in self.networked:
            self.networked.add(what)
            if self.on_network is not None:
                self.on_network(what)

    def wrap_h5py(self) -> None:
        """h5py refuses to write protected files: `h5py.File` with a mode that writes (a, w, w-,
        x, r+; "r" is allowed), and below it `h5py.h5f.open` with ACC_RDWR or SWMR write and
        `h5py.h5f.create`, which `h5py.File` looks up when it is called. HDF5 opens files in C,
        which the audit hook doesn't see; other libraries that open HDF5 in C (PyTables, netCDF4)
        are not watched."""
        import h5py
        from h5py import h5f
        from h5py._hl import files

        original = files.File.__init__
        if getattr(original, "_lbd_watched", False):
            return
        watch = self

        def __init__(self, name, mode=None, *args, **kwargs):
            if isinstance(name, (str, bytes, os.PathLike)) and (mode or "r") != "r":
                watch._check(name, f"h5py.File(..., {mode!r})", "write")
            original(self, name, mode, *args, **kwargs)

        open_, create = h5f.open, h5f.create
        writes = h5f.ACC_RDWR | getattr(h5f, "ACC_SWMR_WRITE", 0)

        def h5f_open(name, flags=h5f.ACC_RDWR, *args, **kwargs):
            if flags & writes:
                watch._check(name, "h5py.h5f.open(..., ACC_RDWR)", "write")
            return open_(name, flags, *args, **kwargs)

        def h5f_create(name, *args, **kwargs):
            watch._check(name, "h5py.h5f.create", "write")
            return create(name, *args, **kwargs)

        __init__._lbd_watched = True
        __init__.__wrapped__ = original
        files.File.__init__ = __init__
        h5f.open, h5f.create = h5f_open, h5f_create
        assert h5py.File is files.File

    def install(self) -> None:
        """Watch this process from now on (an audit hook can't be removed: the process is the plugin's)."""
        self.wrap_h5py()
        _watch_asyncio(self)
        sys.addaudithook(self.audit)


def _writes(mode: Any, flags: Any) -> bool:
    if isinstance(mode, str):
        return any(c in mode for c in "wax+")
    if isinstance(flags, int):
        return bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC))
    return False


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
        self.watch: Optional[Watch] = None
        self.warned: List[str] = []                      # this call's warnings, in order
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
        self.warn(message, named=True)
        self.log("Warning", f"the file watcher refused {how} on {path}")

    def notify(self, method: str, **params: Any) -> None:
        with self.lock:
            send(self.conn, {"jsonrpc": "2.0", "method": method, "params": params}, [], [])

    def respond(self, request_id: Any, result: Any = None, error: Optional[Dict[str, Any]] = None,
                summaries: Optional[List[Any]] = None) -> None:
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
            except Unsendable as e:
                send(self.conn, {"jsonrpc": "2.0", "id": request_id,
                                 "error": {"code": BAD_RESULT, "message": str(e)}}, [], [])
                return
            send(self.conn, {"jsonrpc": "2.0", "id": request_id, "result": answer}, arrays, self.kept)

    def log(self, level: str, text: str) -> None:
        try:
            self.notify("log", call=self.call, level=level, text=text)
        except Exception:                                # the pipe is gone: the viewer is stopping
            pass

    def warn(self, text: str, named: bool = False) -> None:
        """A warning of the call. `named`: its text names the plugin already (the file watcher's
        refusals), so LBD doesn't put the plugin's name in front of it once more."""
        self.warned.append(text)
        try:
            self.notify("warn", call=self.call, text=text, **({"named": True} if named else {}))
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


def _takes_ctx(function: Callable[..., Any]) -> bool:
    import inspect

    try:
        params = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.name == "ctx" or p.kind is inspect.Parameter.VAR_KEYWORD for p in params)


def _function(worker: _Worker, ref: str) -> Callable[..., Any]:
    """The plugin's function `module:name`, imported on first use."""
    if ref not in worker.functions:
        import importlib

        module, _, attr = ref.partition(":")
        obj: Any = importlib.import_module(module)
        for part in attr.split("."):
            obj = getattr(obj, part)
        if not callable(obj):
            raise TypeError(f"{ref} is not a function")
        worker.functions[ref] = obj
    return worker.functions[ref]


# ---- converters and readers (plan 30e, 3b): the datasets they hand back, as .lbd files ----------------

FILE_KINDS = ("converters", "readers")


class _BadOutput(Exception):
    """A converter's or reader's answer LBD can't save (not datasets, an id of its own, …)."""

    cause = "a plugin"           # lbd.io.A_PLUGIN (not imported here: this module stays light)


def _as_lbd_files(value: Any, temp: str, source: Any, kind: str) -> List[Dict[str, Any]]:
    """A converter's or reader's datasets (lbd.Dataset or Output, or a list or generator of them),
    each saved by LBD's writer into this call's own temporary folder and handed to LBD as the
    file's bytes: [{"name": suggested name or None, "lbd": bytes as a uint8 array, "dated": True
    when the plugin gave no `created` and LBD set the source file's time}]. Only data crosses to
    LBD, never an object of the plugin; LBD reads each file back, adds the note of where it came
    from and writes the new file itself (lbd.plugins.converting). Iterating a generator runs the
    plugin's code: its PluginError, Cancelled and faults are the call's, as for `function()`."""
    import datetime

    import numpy as np

    from lbd.plugins import converting as cv

    try:
        outputs = cv.outputs_of(value, "it", advice=False)
        if kind == "readers" and len(outputs) != 1:
            raise cv.ConvertFailed(f"a reader hands back one dataset, not {len(outputs)}")
        for d, _ in outputs:
            cv.check_dataset(d, "it", advice=False)
    except cv.ConvertFailed as e:
        raise _BadOutput(str(e)) from None
    out = []
    for k, (d, name) in enumerate(outputs):
        dated = d.created is None
        if dated and source is not None and os.path.isfile(source):
            d.created = datetime.datetime.fromtimestamp(os.stat(source).st_mtime, datetime.timezone.utc).astimezone()
        path = os.path.join(temp, f"output-{k + 1}.lbd")
        try:
            d.save(path)
        except Exception as e:                           # noqa: BLE001 - the plugin's dataset that can't make a file
            raise _BadOutput(f"its dataset {k + 1} can't be saved as an .lbd file: {e}") from None
        with open(path, "rb") as f:
            data = np.frombuffer(f.read(), dtype=np.uint8)
        os.unlink(path)
        out.append({"name": name, "lbd": data, "dated": dated})
    return out


def _plugin_traceback(e: BaseException) -> str:
    """The traceback without the worker's own frames (they say nothing about the plugin)."""
    import traceback

    tb = e.__traceback__
    while tb is not None and tb.tb_frame.f_code.co_filename == __file__:
        tb = tb.tb_next
    return "".join(traceback.format_exception(type(e), e, tb)).rstrip()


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

    p = request["params"]
    worker.call = p["call"]
    worker.cancelled.clear()
    worker.warned = []
    worker.watch.networked = set()
    worker.watch.programs = set()
    free(worker.kept)                                    # the last result's memory: copied long ago
    cache = p.get("cache_dir")
    folders = p.get("folders") or []
    own = [cache, os.path.join(os.path.dirname(os.path.abspath(cache)), ".temp")] if cache else []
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
                   if kind in SUMMARY_KINDS else None)
        if summary is not None and p.get("summaries") is False:     # a call its screen made

            def summary(rows: Any, name: str) -> None:
                raise api.PluginError(f"{SCREEN_SAVES} (ctx.save_summary, in a call its screen made); nothing was saved")

        ctx = api.Context(plugin_id=worker.setup["id"], plugin_version=worker.setup["version"],
                          lbd_version=worker.setup["lbd_version"], settings=p.get("settings") or {},
                          temp_dir=temp, cache_dir=cache, on_progress=progress, on_warn=worker.warn,
                          cancelled=worker.cancelled.is_set, on_row=row, on_summary=summary,
                          seed=p.get("seed"))
        kwargs = decode(p.get("args") or {}, arrays)
        if p["contribution"].partition("/")[0] in FILE_KINDS and isinstance(kwargs.get("path"), str):
            from pathlib import Path

            kwargs["path"] = Path(kwargs["path"])        # a converter's or reader's file (plan 30e)
        if _takes_ctx(function):
            kwargs["ctx"] = ctx
        files = bool(p.get("lbd_files"))               # a converter's or reader's own function (not a probe)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                value = function(**kwargs)
                if files:                                # a converter's or reader's datasets, as .lbd files
                    value = _as_lbd_files(value, temp, kwargs.get("path"), p["contribution"].partition("/")[0])
                error = None
            except _BadOutput as e:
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
        if error is not None:
            worker.respond(request["id"], error=error)
        else:
            worker.respond(request["id"], result=value, summaries=summaries)
    finally:
        worker.cleaning = True                           # a refusal now is LBD's cleanup's, in the log only
        try:
            shutil.rmtree(temp, ignore_errors=True)
        finally:
            worker.cleaning = False
            worker.call = None
            # what this call was given and could write ends with it (review 2 #10): a thread the
            # plugin left running can't write an exporter's temporary name later
            worker.watch.set_folders(folders, own)


def _read(worker: _Worker, calls: Any) -> None:
    """The reader thread: requests go to the main thread's queue; `cancel` and `release` are done
    here, at once, while a call runs."""
    while True:
        try:
            message, arrays, names = receive(worker.conn, readonly=True)
        except (EOFError, OSError):
            calls.put(None)                              # LBD closed the pipe: the worker ends
            return
        method = message.get("method")
        if method == "cancel":
            if message["params"].get("call") == worker.call:
                worker.cancelled.set()
        elif method == "release":
            free(worker.kept)
        elif method == "protect":                        # what the plugin's running calls are given (review 2 #10)
            if worker.watch is not None:
                worker.watch.set_others([str(p) for p in message["params"].get("paths") or []])
        else:
            calls.put((message, arrays, names))


def serve(conn: Any, parent_pid: int, setup: Dict[str, Any]) -> None:
    """A plugin worker's life (the target of its process). `setup`: the plugin's `id`, `name`,
    `version`, `path_entry` (put on sys.path, last), `lbd_version`, `network` (declared), `warm`."""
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

    # the file watcher, before any of the plugin's code is imported
    worker.watch = Watch(worker.name, network=bool(setup.get("network")), on_refused=worker.refused,
                         on_network=lambda what: worker.log(
                             "Warning", f"{worker.name} {what} without declaring internet use "
                                        f"(the manifest's [declares] network)"),
                         on_program=lambda program: worker.log(
                             "Info", f"{worker.name} started the program {program} (LBD doesn't watch what other "
                                     f"programs do)"))
    worker.watch.install()
    _no_python_processes(worker)
    if setup.get("path_entry"):
        sys.path.append(setup["path_entry"])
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
