"""The file watcher of a plugin's process (plan 30, §0.2): what a plugin may not change.

LBD Viewer's worker (`lbd_viewer.plugin_worker`) installs it before the plugin's code is imported,
and `lbd.plugins.testing` (so `lbd plugin check` too) installs the same one in the plugin's process
it starts, so a plugin's own tests and its check are refused what LBD Viewer refuses (review 30g
#3).

`Watch` is an audit hook that refuses changing a measurement file (`.lbd`, `.lbd.writing`) or
anything in a data folder: opening it for writing (or to be deleted when closed), deleting,
renaming or moving it, cutting it short (truncate), a hard link to it, changing its permissions or
times, making a folder in a data folder, and deleting a folder that is or holds one; and
`h5py.File` wrapped the same way (HDF5 opens files in C, which the audit hook doesn't see), with
the other files HDF5 opens for it: a split driver's two files, a family's members, a dataset's
external storage, a virtual dataset's sources and an external link's file (review 30h #1). It
also refuses reading or changing LBD's own files (its settings, its database, the record of the
running viewer with its token; `set_lbd`) and connecting to the viewer's own port or another
running viewer's (review 30h #2, #7; recheck N1). The plugin gets a PermissionError (`WriteRefused`); LBD shows "<plugin> tried to write into
<file> ..." (or delete, rename or move, cut short, read, ...). The same hook notes internet use a
plugin didn't declare. It is a tripwire for mistakes, not a lock: compiled code can get around it.

It imports nothing beyond Python's own modules (h5py when it is wrapped).
"""

from __future__ import annotations

import os
import re
import stat
import sys
import threading
import time
from typing import Any, Callable, List, Optional, Tuple

from lbd.io import A_PLUGIN

LOCAL_NAMES = ("localhost", "127.0.0.1", "::1", "0.0.0.0")   # looked up without the internet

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


def _at(path: Any, dir_fd: Any) -> Any:
    """`path` given relative to an open folder (`os.remove(name, dir_fd=fd)`, as `shutil.rmtree`
    deletes on macOS and Linux): the path from that folder. As given when there is no such folder,
    or its place can't be found."""
    if not isinstance(dir_fd, int) or dir_fd < 0 or not isinstance(path, (str, bytes)):
        return path
    name = os.fsdecode(path)
    if os.path.isabs(name):
        return path
    try:
        if sys.platform == "darwin":
            import fcntl

            folder = os.fsdecode(fcntl.fcntl(dir_fd, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0])
        else:
            folder = os.readlink(f"/proc/self/fd/{dir_fd}")
    except (OSError, AttributeError, ValueError):
        return path
    return os.path.join(folder, name) if os.path.isabs(folder) else path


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
    PermissionError), or reading LBD's own files, or a connection to LBD Viewer itself.
    `lbd_refused`: lbd's own error words let it pass as it is (lbd.io), so a refused
    `lbd.open(path, "r+")` isn't said as a damaged file."""

    cause = A_PLUGIN
    lbd_refused = True


class RefusedTooOften(BaseException):
    """The file watcher refused `Watch.limit` things in one call (review 30h #5): the call ends.
    Not an Exception (and not a PermissionError), so code that tries again on a PermissionError
    (tempfile on Windows does, up to 2^31 times) or catches every Exception can't keep it going."""

    cause = A_PLUGIN


REFUSALS_MAX = 1000              # refusals in one call before it is ended (RefusedTooOften)
SCAN_MAX = 5000                  # entries looked at in a folder renamed outside the data folders


# What a refused change says (the rule of plan 30: measured data is never changed by a plugin):
# "<plugin> tried to <verb> <file>. Plugins may not change <what>; nothing was <done>. …"
ACTIONS = {"write": ("write into", "written"), "delete": ("delete", "deleted"),
           "move": ("rename or move", "moved"), "truncate": ("cut short", "changed"),
           "delete folder": ("delete the folder", "deleted"), "link": ("make a hard link to", "linked"),
           "permissions": ("change the permissions of", "changed"), "times": ("change the times of", "changed"),
           "make folder": ("make the folder", "made")}
WHAT_TO_DO = ("For the plugin's author: write scratch files in ctx.temp_dir (or ctx.cache_dir), and return "
              "results to LBD, which saves them once the user confirms.")
# LBD's own files (review 30h #2, #7): its settings, its database and plugin folder, the record of
# the running viewer (with its token)
LBD_FILES = "LBD's own files (its settings, its database, the plugins' folders and the record of the running viewer)"
READ_TO_DO = "For the plugin's author: a plugin gets its settings as ctx.settings; keep its own files in ctx.cache_dir."
API_TO_DO = ("For the plugin's author: hand results back to LBD from the plugin's functions; LBD asks the user "
             "before it writes them.")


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
            watch._connecting(address)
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
    plugin's other process are given (`set_others`), protected here too while they run.

    LBD's own files (`set_lbd`, review 30h #2, #7): neither read nor changed, except the plugin's
    own folders in them (`own`: its code; its cache and temporary folder are `writable`) and what
    it may read there (`readable`: the style presets lbd.plot reads); the data folders and the
    files a call is given stay readable wherever they are. `port`: LBD Viewer's own port: a
    connection to it on this computer is refused (the viewer's API is the user's), and so is one
    to the port of any viewer in `records` (`server.json` files) or `marks` (folders of the marks of
    running viewers, `lbd.plugins.cli.SettingsMark`), read when the plugin connects (recheck N1:
    the user's own viewer may run beside a viewer with scratch settings).

    `limit`: refusals in one call before it is ended (`RefusedTooOften`; None: never, LBD's own
    cleanup). `new_call()` starts a call's counts."""

    def __init__(self, name: str, folders: List[str] = (), writable: List[str] = (), network: bool = False,
                 on_refused: Optional[Callable[[str, str, str], None]] = None,
                 on_network: Optional[Callable[[str], None]] = None,
                 on_program: Optional[Callable[[str], None]] = None):
        self.name = name
        self._others: List[str] = []
        self.lbd: List[str] = []             # LBD's own folders and files, each as written and as it is
        self.lbd_own: List[str] = []         # the plugin's own folders in them (read and written)
        self.lbd_readable: List[str] = []    # what it may read there
        self.port: Optional[int] = None      # the viewer's own port
        self.records: List[str] = []         # running viewers' records and marks folders: their ports
        self.marks: List[str] = []
        self._ports: Tuple[float, frozenset] = (-1e9, frozenset())   # when read, and the ports read
        self._inner = threading.local()      # the watcher reading those itself: not judged
        self._real_folders: dict = {}        # a folder's real form, for reading (`_read_forms`)
        self.set_folders(list(folders), list(writable))
        self.network = network
        self.on_refused = on_refused
        self.on_network = on_network
        self.networked: set = set()          # addresses already said (once each per call)
        self.on_program = on_program
        self.programs: set = set()           # programs it started, said once each per call
        self.refusals = 0                    # refusals in this call
        self.limit: Optional[int] = None     # ... before the call is ended (RefusedTooOften)

    def new_call(self, limit: Optional[int] = REFUSALS_MAX) -> None:
        """A call starts: its addresses, programs and refusals are counted afresh."""
        self.networked, self.programs, self.refusals, self.limit = set(), set(), 0, limit

    def set_folders(self, folders: List[str], writable: List[str]) -> None:
        self._mine = (list(folders), list(writable))
        self._build()

    def set_others(self, protect: List[str]) -> None:
        """What the plugin's other process's running calls are given (review 2 #10): read-only
        here too until LBD says they ended (an empty list)."""
        self._others = list(protect)
        self._build()

    def set_lbd(self, places: List[str], own: List[str] = (), readable: List[str] = (),
                port: Optional[int] = None, records: List[str] = (), marks: List[str] = ()) -> None:
        """LBD's own folders and files (`places`), the plugin's own folders in them (`own`), what it
        may read there (`readable`), the viewer's port, and where the other running viewers' ports
        are (`records`: their `server.json`; `marks`: folders of their marks)."""
        forms = lambda paths: [f for p in paths if p for f in _forms(str(p))]     # noqa: E731
        self.lbd, self.lbd_own, self.lbd_readable = forms(places), forms(own), forms(readable)
        self.port = int(port) if port else None
        self.records, self.marks = [str(r) for r in records], [str(m) for m in marks]
        self._ports = (-1e9, frozenset())
        self._real_folders = {}

    PORTS_FOR = 1.0     # seconds the ports read from the records and marks are used before reading again

    def viewer_ports(self) -> frozenset:
        """The ports of the running viewers named in `records` and `marks`, read again at most once
        a second. Read by the watcher itself, so the hook doesn't judge it."""
        import json

        read_at, ports = self._ports
        now = time.monotonic()
        if now - read_at < self.PORTS_FOR or not (self.records or self.marks):
            return ports
        found = set()
        self._inner.on = True
        try:
            files = list(self.records)
            for folder in self.marks:
                try:
                    files += [e.path for e in os.scandir(folder) if e.name.endswith(".lock")]
                except OSError:
                    pass
            for name in files:
                try:
                    with open(name, "rb") as f:
                        info = json.loads(f.read(4096).decode() or "{}")
                    port = info.get("port") if isinstance(info, dict) else None
                    if isinstance(port, int) and not isinstance(port, bool):
                        found.add(port)
                except (OSError, ValueError):
                    pass                                 # none there, or being written
        finally:
            self._inner.on = False
        self._ports = (now, frozenset(found))
        return self._ports[1]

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

    def _holds_measured(self, path: str) -> bool:
        """A folder (not a link) outside the data folders holding a measurement file, looked for in
        its first SCAN_MAX entries (review 30h #9): renaming or moving it takes the file along."""
        try:
            if not stat.S_ISDIR(os.lstat(path).st_mode) or self._free(_forms(path, follow=False)):
                return False
        except (OSError, ValueError):
            return False
        seen, todo = 0, [path]
        while todo and seen < SCAN_MAX:
            try:
                with os.scandir(todo.pop()) as entries:
                    for e in entries:
                        seen += 1
                        if e.name.lower().rstrip(". ").endswith(PROTECTED_SUFFIXES):
                            return True
                        if e.is_dir(follow_symlinks=False):
                            todo.append(e.path)
            except OSError:
                continue
        return False

    def _lbd_place(self, path: Any, write: bool, follow: bool = True, whole: bool = False) -> Optional[str]:
        """The file as said to the user, when it is one of LBD's own (`set_lbd`) that the plugin may
        not read (`write` False) or change; else None. `whole`: a folder holding one counts too."""
        if not self.lbd:
            return None
        text = self._text(path)
        if text is None or _device_path(text):
            return None
        main = _main_stream(text)
        forms = _forms(main, follow) if write else self._read_forms(main)
        mine = self.lbd_own + (self.writable if write else self.writable + self.folders + self.lbd_readable)
        if all(_inside(f, mine) for f in forms):
            return None
        if any(_inside(f, self.lbd) for f in forms):
            return text
        if whole and any(_inside(p, [f]) for p in self.lbd for f in forms):
            return text
        return None

    def _read_forms(self, path: str) -> List[str]:
        """`_forms` for reading, the real form of its folder kept (many files are read from one
        folder; a realpath for each would cost more than the reading)."""
        written = _norm(path)
        folder, name = os.path.split(written)
        real = self._real_folders.get(folder)
        if real is None:
            try:
                real = os.path.normcase(_plain(os.path.realpath(folder)))
            except (OSError, ValueError):
                real = folder
            if len(self._real_folders) > 2000:
                self._real_folders = {}
            self._real_folders[folder] = real
        whole = os.path.join(real, name)
        return [written] if whole == written else [written, whole]

    def message(self, path: str, action: str = "write", what: Optional[str] = None) -> str:
        """The words of a refusal: the file (or folder) by its name; its full path goes to the
        plugin's log (`refuse`). A measurement file is known by its real name too (an 8.3 short
        name, review 30h #9)."""
        verb, done = ACTIONS[action]
        if what is None:
            measured = any(f.lower().rstrip(". ").endswith(PROTECTED_SUFFIXES) for f in _forms(path))
            folder = action in ("delete folder", "make folder") or (action == "move" and os.path.isdir(path))
            what = ("measurement files" if measured else
                    "your data folders" if folder else "files in your data folders")
        return (f"{self.name} tried to {verb} {_file_name(path)}. Plugins may not change {what}; "
                f"nothing was {done}. {WHAT_TO_DO}")

    def refuse(self, path: str, how: str, action: str = "write", what: Optional[str] = None,
               message: Optional[str] = None, raw: bool = False) -> BaseException:
        """The refusal raised in the plugin; `on_refused` gets the full path, spelled one way (the
        system's separators; `raw`: not a path, as it is), for the plugin's log. Past `limit` refusals in one call, the call
        ends (`RefusedTooOften`)."""
        message = message or self.message(path, action, what)
        self.refusals += 1
        if self.on_refused is not None:
            self.on_refused(path if raw else _full_path(path), how, message)
        if self.limit is not None and self.refusals >= self.limit:
            return RefusedTooOften(
                f"{self.name} was refused {self.refusals} changes of measured data or of LBD's own files in one "
                f"call, so LBD ended the call; nothing was changed. The last one: {message}")
        return WriteRefused(message)

    def _check(self, path: Any, how: str, action: str, whole: bool = False, follow: bool = True) -> None:
        shown = self.holds_protected(path, follow) if whole else self.protected(path, follow)
        if shown is not None:
            raise self.refuse(shown, how, action)
        shown = self._lbd_place(path, True, follow, whole)
        if shown is not None and action == "make folder" and self._on_the_way(shown):
            shown = None                                  # a folder above the plugin's own (its cache, its temporary folder)
        if shown is not None:
            raise self.refuse(shown, how, action, LBD_FILES)
        if action == "move" and whole:
            text = self._text(path)
            if text is not None and not _device_path(text) and self._holds_measured(text):
                raise self.refuse(text, how, action, "measurement files (the folder holds some)")

    def _on_the_way(self, path: str) -> bool:
        forms = _forms(path, follow=False)
        return any(_inside(w, [f]) for w in self.writable + self.lbd_own for f in forms)

    def _check_read(self, path: Any, how: str) -> None:
        shown = self._lbd_place(path, False)
        if shown is not None:
            raise self.refuse(shown, how, message=(
                f"{self.name} tried to read {_file_name(shown)}. Plugins may not read or change {LBD_FILES}; "
                f"nothing was read. {READ_TO_DO}"))

    def _connecting(self, address: Any) -> None:
        """A connection to `address`: refused when it is LBD Viewer itself or another running viewer
        (review 30h #2, recheck N1: its API acts as the user), else said when it is the internet and
        undeclared."""
        if (isinstance(address, tuple) and len(address) >= 2 and isinstance(address[0], str)
                and _local(address[0]) and (address[1] == self.port or address[1] in self.viewer_ports())):
            where = f"{address[0]}:{address[1]}"
            raise self.refuse(where, "socket.connect", raw=True, message=(
                f"{self.name} tried to connect to LBD Viewer itself ({where}). Plugins may not use LBD's own "
                f"connection, which acts as you; nothing was sent. {API_TO_DO}"))
        if not self.network:
            self._address("connected to", address)

    # the audit hook (sys.addaudithook): called for every audited event of this process. Deleting,
    # renaming or moving judges a link by its own place (follow=False): it changes the link only.
    def audit(self, event: str, args: tuple) -> None:
        if getattr(self._inner, "on", False):            # the watcher reading the viewers' ports itself
            return
        if event == "open":
            path, mode, flags = args
            if isinstance(flags, int) and flags & O_TEMPORARY:     # Windows: deleted when it is closed
                self._check(path, "os.open(..., O_TEMPORARY)", "delete")
            if _writes(mode, flags):
                self._check(path, f"open(..., {mode!r})" if mode else f"os.open(..., flags={flags})", "write")
            elif self.lbd:
                self._check_read(path, f"open(..., {mode!r})" if mode else "os.open(...)")
        elif event in ("tempfile.mkstemp", "tempfile.mkdtemp"):   # before tempfile's own tries (review 30h #5)
            self._check(args[0], event, "write" if event == "tempfile.mkstemp" else "make folder", follow=False)
        elif event == "os.remove":                       # os.remove, os.unlink, Path.unlink
            self._check(_at(args[0], args[1]), "os.remove", "delete", follow=False)
        elif event == "os.rename":                       # os.rename, os.replace, Path.rename/replace, shutil.move
            self._check(_at(args[0], args[2]), "os.rename", "move", whole=True, follow=False)
            self._check(_at(args[1], args[3]), "os.rename", "write", follow=False)    # over a measurement file, or into a data folder
        elif event == "os.truncate":                     # os.truncate (a path; an open file number was opened before)
            self._check(args[0], "os.truncate", "truncate")
        elif event in ("os.rmdir", "shutil.rmtree"):     # os.rmdir, os.removedirs, shutil.rmtree
            self._check(_at(args[0], args[1] if len(args) > 1 else None), event, "delete folder", whole=True, follow=False)
        elif event == "os.link":                         # a second name of a protected file: writing it changes the file
            self._check(_at(args[0], args[2]), event, "link")
            self._check(_at(args[1], args[3]), event, "write", follow=False)
        elif event == "os.symlink":                      # a new name in a data folder, or over a measurement file
            self._check(_at(args[1], args[2]), event, "write", follow=False)
        elif event == "os.mkdir":                        # a new folder in a data folder
            path = _at(args[0], args[2])
            if not isinstance(path, (str, bytes)) or not os.path.lexists(path):   # one there already: mkdir fails by itself
                self._check(path, event, "make folder", follow=False)             # (makedirs' exist_ok)
        elif event == "os.chmod":                        # read-only: LBD couldn't write its labels into it
            self._check(_at(args[0], args[2]), event, "permissions")
        elif event == "os.utime":
            self._check(_at(args[0], args[3]), event, "times")
        elif event == "_winapi.CopyFile2":               # shutil.copy/copy2 on Windows (Python 3.12+)
            self._check(args[1], "shutil.copy (CopyFile2)", "write")
            if self.lbd:
                self._check_read(args[0], "shutil.copy (CopyFile2)")
        elif event == "_winapi.CreateFile":              # Windows' own open (review 2 #9): what it asks to do
            name, access, _, disposition, flags = args
            if isinstance(name, str) and not _device_path(name):
                if isinstance(flags, int) and flags & FILE_FLAG_DELETE_ON_CLOSE:
                    self._check(name, "_winapi.CreateFile(..., FILE_FLAG_DELETE_ON_CLOSE)", "delete")
                if (isinstance(access, int) and access & WRITE_ACCESS) or disposition in CREATING:
                    self._check(name, "_winapi.CreateFile(..., write access)", "write")
                elif self.lbd:
                    self._check_read(name, "_winapi.CreateFile")
        elif event == "_winapi.CreateJunction":          # a junction: a new name in a data folder
            self._check(args[1], event, "write", follow=False)
        elif event == "socket.connect":
            self._connecting(args[1])
        elif event in ("socket.sendto", "socket.sendmsg") and not self.network:
            self._address("sent data to", args[1])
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

    def _hdf5_refused(self, what: str, how: str) -> BaseException:
        """An HDF5 way of opening files LBD can't check (h5py's log driver; a split or family file
        made below h5py.File): refused outright."""
        return self.refuse(how, how, raw=True, message=(
            f"{self.name} {what}, which opens files LBD can't check; nothing was opened. For the plugin's author: "
            f"use h5py.File(...) with its usual driver, in ctx.temp_dir (or ctx.cache_dir)."))

    def wrap_h5py(self) -> None:
        """h5py refuses to write protected files: `h5py.File` with a mode that writes (a, w, w-,
        x, r+; "r" is allowed), and below it `h5py.h5f.open` with ACC_RDWR or SWMR write and
        `h5py.h5f.create`, which `h5py.File` looks up when it is called. HDF5 opens files in C,
        which the audit hook doesn't see, so the other files it opens for a call are checked too
        (review 30h #1): the split driver's two files (`name + meta_ext`, `name + raw_ext`), a
        family's members, a dataset's external storage (`external=`) and a virtual dataset's
        sources (HDF5 writes into them when the dataset is written), both where the dataset is
        made (`h5py.h5d.create`) and written (`Dataset[...] = …`), and an external link's file
        (HDF5 opens it for writing when the file holding the link is open for writing); an external
        link already in a file open for writing (recheck N2) is read through read-only, and a change
        by a name through it, or of an object in a protected file (a dataset's data or size, its
        attributes, a deletion, a new object, a move), is refused. h5py's log
        driver (it writes a log file it names) and the split or family driver below h5py.File are
        refused. Other libraries that open HDF5 in C (PyTables, netCDF4) are not watched."""
        import threading

        import h5py
        from h5py import h5d, h5f, h5fd, h5g, h5i, h5l, h5p
        from h5py._hl import attrs, dataset, files, group
        from h5py._objects import ObjectID

        original = files.File.__init__
        if getattr(original, "_lbd_watched", False):
            return
        watch = self
        vouched = threading.local()                       # h5py.File checked the split driver's files

        def __init__(self, name, mode=None, *args, **kwargs):
            driver = kwargs.get("driver", args[0] if args else None)
            writes = (mode or "r") != "r"
            checked = False
            if isinstance(name, (str, bytes, os.PathLike)):
                name = os.fspath(name)                     # once: what is checked is what h5py opens
                text = os.fsdecode(name)
                how = f"h5py.File(..., {mode!r}" + (f", driver={driver!r})" if driver else ")")
                if writes:
                    watch._check(name, how, "write")
                if driver == "split" and writes:
                    for key, default in (("meta_ext", "-m.h5"), ("raw_ext", "-r.h5")):
                        watch._check(_member(text, kwargs.get(key, default)), how, "write")
                    checked = True
                elif driver == "family":
                    watch._family(text, how, writes)
            vouched.split = checked
            try:
                original(self, name, mode, *args, **kwargs)
            finally:
                vouched.split = False

        open_, create = h5f.open, h5f.create
        writes = h5f.ACC_RDWR | getattr(h5f, "ACC_SWMR_WRITE", 0)

        def _driver(name, fapl, writing: bool, how: str) -> None:
            if fapl is None:
                return
            driver = fapl.get_driver()
            if driver == h5fd.LOG:
                raise watch._hdf5_refused("opened an HDF5 file with h5py's log driver (it writes a log file of its "
                                          "own)", how)
            if driver == h5fd.MULTI and writing and not getattr(vouched, "split", False):
                raise watch._hdf5_refused("wrote an HDF5 file with the split (multi) driver below h5py.File", how)
            if driver == h5fd.FAMILY:
                watch._family(os.fsdecode(name) if isinstance(name, (str, bytes)) else str(name), how, writing)

        def h5f_open(name, flags=h5f.ACC_RDWR, *args, **kwargs):
            writing = bool(flags & writes)
            if writing:
                watch._check(name, "h5py.h5f.open(..., ACC_RDWR)", "write")
            _driver(name, kwargs.get("fapl", args[0] if args else None), writing, "h5py.h5f.open")
            return open_(name, flags, *args, **kwargs)

        def h5f_create(name, *args, **kwargs):
            watch._check(name, "h5py.h5f.create", "write")
            _driver(name, kwargs.get("fapl", args[2] if len(args) > 2 else None), True, "h5py.h5f.create")
            return create(name, *args, **kwargs)

        d_create = h5d.create

        def h5d_create(loc, name, tid, space, *args, **kwargs):
            dcpl = kwargs.get("dcpl", args[0] if args else None)
            dapl = kwargs.get("dapl", args[2] if len(args) > 2 else None)
            where = _h5_file_name(h5f, loc)
            if where:
                watch._check(where, "h5py.h5d.create", "write")      # a group reached in a measurement file
            if dcpl is not None:
                watch._dataset_files(dcpl, dapl, where, "h5py.h5d.create")
            return d_create(loc, name, tid, space, *args, **kwargs)

        # External links already in a file open for writing (recheck N2): HDF5 opens the file a link
        # leads to with the same access, so a measurement file reached through one could be
        # written. Reading through such a link opens it read-only; changing anything by a name that
        # goes through one, or an object in it, is refused.
        def _writable(obj) -> bool:
            try:
                return bool(h5i.get_file_id(obj.id).get_intent() & h5f.ACC_RDWR)
            except Exception:                              # noqa: BLE001 - closed: h5py says so itself
                return False

        def _linked(grp, name, last: bool) -> Optional[str]:
            """The protected file an external link on the way to `name` in `grp` leads to (`last`:
            the name's last part counts too: it is opened), else None."""
            if not isinstance(name, (str, bytes)):
                return None
            text = os.fsdecode(name)
            parts = [p for p in text.split("/") if p and p != "."]
            if not last:
                parts = parts[:-1]
            here = os.path.dirname(os.path.abspath(_h5_file_name(h5f, grp.id))) if _h5_file_name(h5f, grp.id) else os.getcwd()
            prefix = os.environ.get("HDF5_EXT_PREFIX")
            lead = "/" if text.startswith("/") else ""
            for k in range(1, len(parts) + 1):
                path = (lead + "/".join(parts[:k])).encode("utf-8")
                try:
                    if not grp.id.links.exists(path):
                        return None
                    if grp.id.links.get_info(path).type != h5l.TYPE_EXTERNAL:
                        continue
                    target = grp.id.links.get_val(path)[0]
                except Exception:                          # noqa: BLE001 - not a group on the way: h5py says so
                    return None
                names = _candidates(target, here, [prefix] if prefix else [])
                for candidate in names:
                    if watch.protected(candidate) is not None or watch._lbd_place(candidate, True) is not None:
                        return candidate
                here = next((os.path.dirname(os.path.abspath(c)) for c in names if os.path.exists(c)), here)
            return None

        def _read_only():
            lapl = h5p.create(h5p.LINK_ACCESS)
            lapl.set_elink_acc_flags(h5f.ACC_RDONLY)
            return lapl

        g_get, g_contains = group.Group._get, group.Group.__contains__

        def _get(self, name, lapl=None):
            if (lapl is not None or _writable(self)) and _linked(self, name, True) is not None:
                lapl = _read_only()                       # read through it, never written
            return g_get(self, name, lapl)

        def contains(self, name):
            if _writable(self) and _linked(self, name, True) is not None and hasattr(h5g, "_path_valid"):
                return h5g._path_valid(self.id, self._e(name), _read_only())
            return g_contains(self, name)

        def _into(obj, how: str) -> None:
            """An object's own file, when it is changed (reached through a link, or below h5py)."""
            oid = getattr(obj, "id", None)                 # an h5py object's; a low-level id's `id` is a number
            where = _h5_file_name(h5f, oid if isinstance(oid, ObjectID) else obj)
            if where:
                watch._check(where, how, "write")

        def by_name(method, how: str, names=(0,), own: bool = True):
            def changed(self, *args, **kwargs):
                if own:                                    # (copy reads from it: only where it copies to)
                    _into(self, how)
                for i in names:
                    name = args[i] if i < len(args) else None
                    shown = _linked(self, name, False)
                    if shown is not None:
                        raise watch.refuse(shown, how, "write")
                return method(self, *args, **kwargs)
            return changed

        def on_attrs(method, how: str):
            def changed(self, *args, **kwargs):
                _into(self._id, how)
                return method(self, *args, **kwargs)
            return changed

        setitem, write_direct = dataset.Dataset.__setitem__, dataset.Dataset.write_direct

        def _written(ds, how: str) -> None:
            try:
                dcpl, dapl, where = ds.id.get_create_plist(), ds.id.get_access_plist(), ds.file.filename
            except Exception:                              # noqa: BLE001 - h5py says what is wrong when it writes
                return
            watch._check(where, how, "write")              # its own file: one reached through an external link (recheck N2)
            watch._dataset_files(dcpl, dapl, where, how)

        def ds_setitem(self, args, val):
            _written(self, "h5py Dataset[...] = …")
            return setitem(self, args, val)

        def ds_write_direct(self, *args, **kwargs):
            _written(self, "h5py Dataset.write_direct")
            return write_direct(self, *args, **kwargs)

        resize = dataset.Dataset.resize

        def ds_resize(self, *args, **kwargs):
            _into(self, "h5py Dataset.resize")
            return resize(self, *args, **kwargs)

        g_setitem = group.Group.__setitem__

        def group_setitem(self, name, obj):
            _into(self, "h5py Group[...] = …")
            shown = _linked(self, name, False)
            if shown is not None:
                raise watch.refuse(shown, "h5py Group[...] = …", "write")
            if isinstance(obj, h5py.ExternalLink):
                here = os.path.dirname(os.path.abspath(self.file.filename))
                prefix = os.environ.get("HDF5_EXT_PREFIX")
                for candidate in _candidates(obj.filename, here, [prefix] if prefix else []):
                    watch._check(candidate, "h5py ExternalLink", "write")
            return g_setitem(self, name, obj)

        __init__._lbd_watched = True
        __init__.__wrapped__ = original
        files.File.__init__ = __init__
        h5f.open, h5f.create, h5d.create = h5f_open, h5f_create, h5d_create
        dataset.Dataset.__setitem__, dataset.Dataset.write_direct = ds_setitem, ds_write_direct
        dataset.Dataset.resize = ds_resize
        group.Group.__setitem__ = group_setitem
        group.Group._get, group.Group.__contains__ = _get, contains
        G = group.Group
        G.__delitem__ = by_name(G.__delitem__, "del h5py Group[...]")
        G.create_group = by_name(G.create_group, "h5py Group.create_group")
        G.create_dataset = by_name(G.create_dataset, "h5py Group.create_dataset")
        G.create_virtual_dataset = by_name(G.create_virtual_dataset, "h5py Group.create_virtual_dataset")
        G.move = by_name(G.move, "h5py Group.move", (0, 1))
        G.copy = by_name(G.copy, "h5py Group.copy", (1,), own=False)
        A = attrs.AttributeManager
        for name in ("__setitem__", "__delitem__", "create", "modify"):
            setattr(A, name, on_attrs(getattr(A, name), f"h5py attrs.{name}"))
        assert h5py.File is files.File

    def _family(self, name: str, how: str, writing: bool) -> None:
        """A family driver's members (`name` % a number): in the same folder, unless `%` is in a
        folder's name (refused: LBD can't say where they are)."""
        if "%" in os.path.dirname(name):
            raise self._hdf5_refused("named HDF5 family members with % in a folder's name", how)
        if writing:
            self._check(re.sub(r"%[-+ #0]*\d*(?:\.\d+)?[a-zA-Z]+", "0", name), how, "write")

    def _dataset_files(self, dcpl: Any, dapl: Any, where: str, how: str) -> None:
        """The files a dataset's data is in besides its HDF5 file: its external storage and a
        virtual dataset's sources, each where HDF5 may find it (absolute; else beside the HDF5 file,
        in the working folder, after the prefix of its access list or of HDF5's environment)."""
        from h5py import h5d

        here = os.path.dirname(os.path.abspath(where)) if where else os.getcwd()

        def prefix(get: str, env: str) -> List[str]:
            out = [os.environ.get(env)]
            try:
                out.append(os.fsdecode(getattr(dapl, get)()) if dapl is not None else None)
            except Exception:                              # noqa: BLE001 - none set
                pass
            return [p.replace("${ORIGIN}", here) for p in out if p]

        names: List[str] = []
        count = dcpl.get_external_count()
        if count:
            prefixes = prefix("get_efile_prefix", "HDF5_EXTFILE_PREFIX")
            for i in range(count):
                names += _candidates(dcpl.get_external(i)[0], here, prefixes)
        if dcpl.get_layout() == getattr(h5d, "VIRTUAL", -1):
            prefixes = prefix("get_virtual_prefix", "HDF5_VDS_PREFIX")
            for i in range(dcpl.get_virtual_count()):
                source = dcpl.get_virtual_filename(i)
                if source != ".":                          # "." is the dataset's own file
                    names += _candidates(source, here, prefixes)
        for name in names:
            self._check(name, how, "write")

    def install(self) -> None:
        """Watch this process from now on (an audit hook can't be removed: the process is the plugin's).
        The checks are bound to this watcher here (review 30h #8): replacing a method of the class
        later doesn't change what this watcher does."""
        import types

        for name, value in vars(Watch).items():
            if callable(value) and not isinstance(value, (staticmethod, classmethod)) and name != "__init__":
                setattr(self, name, types.MethodType(value, self))
        self.wrap_h5py()
        _watch_asyncio(self)
        sys.addaudithook(self.audit)


def _member(name: str, ext: Any) -> str:
    """A split driver's member file: `name + ext`, or `ext` with `%s` replaced by `name` (HDF5's rule)."""
    ext = os.fsdecode(ext) if isinstance(ext, (bytes, str)) else str(ext)
    return ext.replace("%s", name) if "%s" in ext else name + ext


def _candidates(name: Any, here: str, prefixes: List[str]) -> List[str]:
    """Where HDF5 may find a file named in an HDF5 file: as it is when absolute; else after each
    prefix, beside the HDF5 file (`here`) and in the working folder."""
    text = os.fsdecode(name) if isinstance(name, (bytes, str)) else str(name)
    if os.path.isabs(text):
        return [text]
    return [os.path.join(p, text) for p in prefixes] + [os.path.join(here, text), os.path.abspath(text)]


def _h5_file_name(h5f: Any, loc: Any) -> str:
    try:
        return os.fsdecode(h5f.get_name(loc))
    except Exception:                                      # noqa: BLE001 - an object without a file: the working folder
        return ""


def _writes(mode: Any, flags: Any) -> bool:
    if isinstance(mode, str):
        return any(c in mode for c in "wax+")
    if isinstance(flags, int):
        return bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC))
    return False
