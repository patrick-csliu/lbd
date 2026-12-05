"""The file watcher of a plugin's process (plan 30, §0.2): what a plugin may not change.

LBD Viewer's worker (`lbd_viewer.plugin_worker`) installs it before the plugin's code is imported,
and `lbd.plugins.testing` (so `lbd plugin check` too) installs the same one in the plugin's process
it starts, so a plugin's own tests and its check are refused what LBD Viewer refuses (review 30g
#3).

`Watch` is an audit hook that refuses changing a measurement file (`.lbd`, `.lbd.writing`) or
anything in a data folder: opening it for writing (or to be deleted when closed), deleting,
renaming or moving it, cutting it short (truncate), a hard link to it, changing its permissions or
times, making a folder in a data folder, and deleting a folder that is or holds one; and
`h5py.File` wrapped the same way (HDF5 opens files in C, which the audit hook doesn't see). The
plugin gets a PermissionError (`WriteRefused`); LBD shows "<plugin> tried to write into <file> ..."
(or delete, rename or move, cut short, ...). The same hook notes internet use a plugin didn't
declare. It is a tripwire for mistakes, not a lock: compiled code can get around it.

It imports nothing beyond Python's own modules (h5py when it is wrapped).
"""

from __future__ import annotations

import os
import stat
import sys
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

    cause = A_PLUGIN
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
