"""Change a finished file in place, completely or not at all (spec §7.1; plan 39).

HDF5 changes a file in many places, one after the other. A full disk, a program that is stopped or a
power cut between two of them leaves a file that is neither the old one nor the new one, and often one that
nothing can open. So HDF5 never writes into the file here:

1. `change` works on the file through an overlay in memory (`_Overlay`): what HDF5 reads comes from the file, what it
   writes stays in memory. If it fails, nothing has happened.
2. The old and the new bytes of every place to change go into an **undo note**, forced to the disk. The note
   is in LBD's own folder on this computer (`notes_folder`), never beside the data.
3. The file is made longer for the new part, forced. No room: it is cut back; nothing old was touched.
4. The new bytes are written, forced.
5. The note is marked finished, then removed: from here on the file is the new one. A file that got shorter is cut last, since a
   note can't bring back an end that is gone.

A program stopped between 2 and 5 leaves its note. `undo_for(path)` (before LBD opens a file) and `undo_all()` (when
LBD Viewer starts) then put the old bytes back, or find the change complete and keep it. They never touch a file that
isn't the one the note is of: every 512 bytes of every place must be the old ones, the new ones, or one written up to somewhere.
A note is locked by the program that writes it, so one being used is left alone; where files can't be locked, the program in
the note must be gone.

A half changed file is never read as if it were whole: when it can't be put right now (another program has it open, it is
read-only), that is refused (`HalfChanged`). One that another program changed since can't be put right any more: said, and the
note is kept. A note finds its file again after a rename by what is in it.

The data file is locked during all of it as HDF5 locks the files it opens, so no other HDF5 program reads or writes it
half changed. What isn't covered: a file on a network drive half changed by another computer (its note is there), and
a change so large that it doesn't fit in memory (`TooLarge`; the caller copies the file instead).
"""

from __future__ import annotations

import contextlib
import errno
import functools
import hashlib
import io
import json
import os
import secrets
import sys
import time
import uuid
import zlib
from pathlib import Path
from typing import Any, BinaryIO, Callable, Dict, Iterator, List, Optional, Set, Tuple, TypeVar, Union

import h5py

from . import _crash, _durable
from .io import THE_COMPUTER, YOUR_ACTION, YOUR_FILE, LBDFileError, flags_in

PathLike = Union[str, os.PathLike]
T = TypeVar("T")

PAGE = 4096
MOST = 256 * 2**20          # bytes a change may touch; a larger one is for a copy of the file
MAGIC = b"LBDUNDO1"
DONE = b"FINISHED"          # at the end of a note: the file is whole, the note only has to go
SUFFIX = ".undo"
SECTOR = 512                # a disk writes this much whole, or not at all
YOUNG = 600                 # seconds: a note that isn't whole yet may be in the making
KEPT_DAYS = 90              # a note that fits no file any more is kept this long, for a person to look at


class TooLarge(Exception):
    """The change touches more than `MOST` bytes. Nothing was written."""

    cause = YOUR_ACTION


class Replaced(Exception):
    """Another program put another file in this one's place, or changed it without HDF5's lock, while it was being
    changed. Nothing of ours is in the file that is there now."""

    cause = THE_COMPUTER


class HalfChanged(LBDFileError):
    """A change stopped in the middle, and the file can't be put right now. It is put right the next time LBD opens it."""

    cause = THE_COMPUTER

    def __init__(self, text: str) -> None:
        super().__init__(text, cause=THE_COMPUTER)
        self.errno = errno.EACCES                            # (as for a file another program holds: tried again later)


class NotOpened(Exception):
    """HDF5 can't open the file (`error`). Nothing was touched."""

    cause = YOUR_FILE

    def __init__(self, error: OSError) -> None:
        super().__init__(str(error))
        self.error = error


class _Overlay(io.RawIOBase):
    """A file HDF5 may change without touching it: reads come from `base`, writes stay in memory (whole pages), at most
    `most` bytes of them (then `TooLarge`, and `full`)."""

    def __init__(self, base: BinaryIO, size: int, most: int = MOST) -> None:
        self.base, self.size0, self.size, self.pos, self.most = base, size, size, 0, most
        self.low = size                                      # cut off from here at some time: zeros, if it got longer again
        self.pages: Dict[int, bytearray] = {}
        self.full = False

    def readable(self) -> bool:
        return True

    writable = seekable = readable

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = offset if whence == 0 else (self.pos if whence == 1 else self.size) + offset
        return self.pos

    def _page(self, n: int) -> Union[bytes, bytearray]:
        if n in self.pages:
            return self.pages[n]
        if n * PAGE >= self.low:
            return bytes(PAGE)
        return _read_at(self.base, n * PAGE, min(PAGE, self.low - n * PAGE)).ljust(PAGE, b"\0")

    def readinto(self, buffer: Any) -> int:
        out = memoryview(buffer).cast("B")
        n = max(0, min(len(out), self.size - self.pos))
        done = 0
        while done < n:
            page, start = divmod(self.pos + done, PAGE)
            if page not in self.pages and start == 0 and n - done >= PAGE and (page + 1) * PAGE <= self.low:
                last = page                                  # many whole pages of the file itself: in one read
                while last + 1 not in self.pages and (last + 2 - page) * PAGE <= n - done and (last + 2) * PAGE <= self.low:
                    last += 1
                k = (last + 1 - page) * PAGE
                out[done:done + k] = _read_at(self.base, page * PAGE, k)
            else:
                k = min(PAGE - start, n - done)
                out[done:done + k] = self._page(page)[start:start + k]
            done += k
        self.pos += n
        return n

    def write(self, data: Any) -> int:
        given = memoryview(data).cast("B")
        done = 0
        while done < len(given) and not self.full:           # (full: HDF5 still closes its file; what it writes is dropped)
            page, start = divmod(self.pos + done, PAGE)
            k = min(PAGE - start, len(given) - done)
            if page not in self.pages:
                if len(self.pages) * PAGE >= self.most:
                    self.full = True
                    raise TooLarge
                self.pages[page] = bytearray(self._page(page))
            self.pages[page][start:start + k] = given[done:done + k]
            done += k
        self.pos += len(given)
        self.size = max(self.size, self.pos)
        return len(given)

    def truncate(self, size: Optional[int] = None) -> int:
        size = self.pos if size is None else size
        if size < self.size:
            for n in [n for n in self.pages if n * PAGE >= size]:
                del self.pages[n]
            self.low = min(self.low, size)
            if size % PAGE and size // PAGE in self.pages:
                self.pages[size // PAGE][size % PAGE:] = bytes(PAGE - size % PAGE)
        self.size = size
        return size

    def flush(self) -> None:
        pass

    def touched(self) -> int:
        """About the bytes this change writes, at most (looked at before they are put together)."""
        return (len(self.pages) * PAGE + max(0, min(self.size0, self.size) - self.low)
                + max(0, self.size - max(self.size0, PAGE * (max(self.pages, default=-1) + 1))))

    def places(self) -> List[Tuple[int, bytes, bytes]]:
        """(offset, old bytes, new bytes) of each stretch of the old file that changes, neighbours together."""
        end = min(self.size0, self.size)                     # (an end that is cut off isn't overwritten)
        zeros = range(self.low // PAGE, -(-end // PAGE)) if self.low < end else ()     # cut off, then longer again
        stretches: List[Tuple[int, List[bytes], List[bytes]]] = []
        after = -1
        for n in sorted({*self.pages, *zeros}):
            at = n * PAGE
            if at >= end:
                break
            new = bytes(self._page(n)[:end - at])
            old = _read_at(self.base, at, len(new))
            if old == new:
                continue
            if at != after:
                stretches.append((at, [], []))
            stretches[-1][1].append(old)
            stretches[-1][2].append(new)
            after = at + len(new)
        return [(at, b"".join(old), b"".join(new)) for at, old, new in stretches]

    def added(self) -> Iterator[Tuple[int, bytes]]:
        """(offset, bytes) of the part beyond the old end."""
        for n in sorted(self.pages):
            first, last = max(n * PAGE, self.size0), min((n + 1) * PAGE, self.size)
            if last > first:
                yield first, bytes(self.pages[n][first - n * PAGE:last - n * PAGE])


def _read_at(f: BinaryIO, at: int, n: int) -> bytes:
    f.seek(at)
    parts = []
    while n > 0:
        part = f.read(n)
        if not part:
            raise OSError(errno.EIO, "the file ended while it was read")
        parts.append(part)
        n -= len(part)
    return b"".join(parts)


def _write_at(f: BinaryIO, at: int, data: bytes) -> None:
    f.seek(at)
    left = memoryview(data)
    while left:
        left = left[f.write(left):]


# ---- one writer at a time -----------------------------------------------------------------------------


def _lock_data(f: BinaryIO) -> bool:
    """Lock a data file for this program alone, as HDF5 does (`_lock`). True also where the file system has no locks, or HDF5's
    are switched off (HDF5_USE_FILE_LOCKING), as HDF5 then works without."""
    if os.environ.get("HDF5_USE_FILE_LOCKING", "").upper() in ("FALSE", "0"):
        return True
    return _lock(f) is not False


def _lock(f: BinaryIO) -> Optional[bool]:
    """Lock an open file for this program alone (Windows: LockFileEx over the whole file; macOS, Linux: flock), without
    waiting. False: another program has it. None: there are no locks here."""
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class Overlapped(ctypes.Structure):
            _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", wintypes.DWORD),
                        ("OffsetHigh", wintypes.DWORD), ("hEvent", wintypes.HANDLE)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.POINTER(Overlapped)]
        k32.LockFileEx.restype = wintypes.BOOL
        at_once, alone, everything = 1, 2, 0xFFFFFFFF
        if k32.LockFileEx(msvcrt.get_osfhandle(f.fileno()), at_once | alone, 0, everything, everything, ctypes.byref(Overlapped())):
            return True
        return False if ctypes.get_last_error() in (33, 32, 997) else None      # (33: locked by another)
    import fcntl

    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False
    except OSError as e:
        return False if e.errno in (errno.EACCES, errno.EAGAIN) else None


@functools.lru_cache(maxsize=1)
def _computer() -> str:
    """This computer, by what the system keeps for it (a computer's name can change with its network)."""
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return str(winreg.QueryValueEx(k, "MachineGuid")[0])
        if sys.platform == "darwin":
            import ctypes

            class Wait(ctypes.Structure):
                _fields_ = [("s", ctypes.c_long), ("ns", ctypes.c_long)]
            out = (ctypes.c_ubyte * 16)()
            if ctypes.CDLL(None).gethostuuid(out, ctypes.byref(Wait(1, 0))) == 0:
                return bytes(out).hex()
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            if os.path.exists(p):
                return Path(p).read_text().strip()
    except (OSError, AttributeError):
        pass
    return f"{uuid.getnode():012x}"


def _started(pid: int) -> Optional[str]:
    """When a running program was started, so that another one with the same number isn't taken for it; "" when this can't be
    said here; None: there is no such program."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return None if ctypes.get_last_error() == 87 else ""      # (87: no such program)
            try:
                code = wintypes.DWORD()
                if k32.GetExitCodeProcess(h, ctypes.byref(code)) and code.value != 259:
                    return None                              # it has ended; somebody still has its handle
                times = [wintypes.FILETIME() for _ in range(4)]
                if not k32.GetProcessTimes(h, *map(ctypes.byref, times)):
                    return ""
                return f"{times[0].dwHighDateTime}-{times[0].dwLowDateTime}"
            finally:
                k32.CloseHandle(h)
        os.kill(pid, 0)
        try:
            return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
        except (OSError, IndexError):
            return ""
    except ProcessLookupError:
        return None
    except (OSError, AttributeError, ValueError):
        return ""


def _gone(info: Dict[str, Any]) -> bool:
    """Whether the program that wrote a note isn't running any more. Asked only where files can't be locked."""
    now = _started(int(info["pid"]))
    return now is None or bool(now and info["started"] and now != info["started"])


# ---- the notes ------------------------------------------------------------------------------------------


def notes_folder() -> Path:
    """Where the undo notes are: LBD's folder for what belongs to this computer (never one that is copied to
    others, as a roaming profile is). `LBD_CONFIG_DIR` (tests, a second viewer) has its own."""
    given = os.environ.get("LBD_CONFIG_DIR")
    if given:
        return Path(given) / "undo"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "lbd" / "undo"


def _key(path: PathLike) -> str:
    """The start of the names of a file's notes."""
    return hashlib.sha256(os.path.normcase(os.path.realpath(path)).encode("utf-8", "surrogatepass")).hexdigest()[:24]


def _make_note(path: Path, size0: int, size: int, places: List[Tuple[int, bytes, bytes]], file: os.stat_result) -> Tuple[Path, BinaryIO]:
    """Write the undo note, forced to the disk; (its path, the open and locked file)."""
    folder = notes_folder()
    body = b"".join(old for _, old, _ in places) + b"".join(new for _, _, new in places)
    head = json.dumps({"path": os.path.realpath(path), "computer": _computer(), "pid": os.getpid(), "started": _started(os.getpid()),
                       "file": [file.st_dev, file.st_ino], "when": time.time(), "old_size": size0, "new_size": size,
                       "places": [[at, len(old)] for at, old, _ in places], "crc": zlib.crc32(body)}).encode()
    note, f = folder / f"{_key(path)}-{os.getpid()}-{secrets.token_hex(4)}{SUFFIX}", None
    try:
        if not folder.is_dir():
            folder.mkdir(parents=True, exist_ok=True)
            _durable.force_folder(folder.parent)
        f = open(note, "xb", buffering=0)
        # held until it is closed: "being used". (Another program may be looking at it just now; it leaves a note alone that
        # isn't whole yet.)
        for _ in range(200):
            if _lock(f) is not False:
                break
            time.sleep(0.005)
        _write_at(f, 0, MAGIC + len(head).to_bytes(8, "little") + zlib.crc32(head).to_bytes(4, "little") + head + body)
        _durable.force(f)
        _durable.force_folder(folder)
        return note, f
    except OSError as e:
        if f is not None:
            f.close()
            _remove(note)
        raise _durable._file_error(
            f"{path.name} wasn't changed: LBD first keeps what it will replace in {folder}, and couldn't write there "
            f"({e.strerror or e}). Nothing was written.", e.errno or errno.EIO) from e


def _finished(f: BinaryIO) -> None:
    """Mark a note: the file is whole, so nothing is ever undone with it, also if it can't be removed now."""
    with contextlib.suppress(OSError):
        _write_at(f, os.fstat(f.fileno()).st_size, DONE)
        _durable.force(f)


def _read_note(f: BinaryIO) -> Optional[Tuple[Dict[str, Any], List[Tuple[int, bytes, bytes]]]]:
    """A note's head and places, or None if it isn't whole (its program stopped while writing it: the file wasn't touched)."""
    f.seek(0)
    raw = f.read()
    n = len(MAGIC) + 12
    if len(raw) < n or raw[:len(MAGIC)] != MAGIC:
        return None
    k = int.from_bytes(raw[len(MAGIC):len(MAGIC) + 8], "little")
    head, body = raw[n:n + k], raw[n + k:]
    if len(head) != k or zlib.crc32(head) != int.from_bytes(raw[len(MAGIC) + 8:n], "little"):
        return None
    info = json.loads(head)
    total = sum(size for _, size in info["places"])
    info["finished"] = body[2 * total:] == DONE
    if len(body) < 2 * total or zlib.crc32(body[:2 * total]) != info["crc"]:
        return None
    places, at = [], 0
    for where, size in info["places"]:
        places.append((where, body[at:at + size], body[total + at:total + at + size]))
        at += size
    return info, places


def _remove(note: Path) -> None:
    for wait in (0.02, 0.1, 0.5, None):                      # (Windows: a virus scanner reads it for a moment)
        try:
            note.unlink()
            return
        except FileNotFoundError:
            return
        except OSError:
            if wait is None:
                return                                       # found again later: it is marked finished, so it only goes then
            time.sleep(wait)


# ---- the change -----------------------------------------------------------------------------------------


def edit(path: PathLike, change: Callable[[h5py.File], T], *, locked: Optional[Callable[[], None]] = None, wait: float = 0.0,
         most: int = MOST, changed: Optional[Callable[[], None]] = None, said: Optional[Callable[[str], None]] = None) -> T:
    """`change(f)` gets the finished file open for writing (h5py). When it returns, the file is changed completely,
    and on the disk; whatever stops it, the file is the old one. Returns what `change` returned.

    `locked()` is called once the file is this program's alone, before `change` (raise there to refuse), and `changed()` when it is
    changed, while it still is. `wait`: seconds to wait while another program has the file open. `said(text)`: a change that a
    stopped program left half made was undone first.

    Raises
    ------
    lbd._durable.FileHeld
        Another program has the file open.
    NotOpened, TooLarge, Replaced
        See there. Nothing was written into the file that is there now.
    HalfChanged
        Writing failed, and the old bytes couldn't be put back either: the words say so.
    OSError
        The disk is full, the file is read-only …: nothing was changed.
    """
    path = Path(path)

    def undone(text: Optional[str]) -> None:
        if text and said is not None:
            said(text)
    undone(undo_for(path))
    deadline = time.monotonic() + wait
    for again in (True, False):
        with _old_time(path) as put_back, _open_alone(path, deadline) as f:
            undone(undo_for(path, f))                        # (its program was stopped while we waited for the file)
            if locked is not None:
                locked()
            before = os.fstat(f.fileno())
            # (HDF5 looks at its own mark only in files it opens itself: a file left with it may be half changed)
            if flags_in(_read_at(f, 0, min(12, before.st_size))):
                raise NotOpened(OSError("HDF5 marks it as open for writing"))
            overlay = _Overlay(f, before.st_size, most)
            try:
                try:
                    h = h5py.File(overlay, "r+")
                except OSError as e:
                    raise NotOpened(e) from e
                with h:
                    _crash.point("edit.opened")
                    out = change(h)
                    _crash.point("edit.changed", h)
            except BaseException as e:
                if overlay.full or isinstance(e, MemoryError):
                    raise TooLarge(path.name) from None
                raise
            if overlay.full or overlay.touched() > most:
                raise TooLarge(path.name)
            if overlay.size != overlay.size0 or overlay.pages:
                with h5py.File(overlay, "r") as h:            # what would be written can be opened
                    if "lbd_format" not in h.attrs:
                        raise OSError(errno.EIO, "the changed file isn't an LBD file any more; nothing was written")
            places = overlay.places()

            def ours() -> bool:                              # (a program that doesn't ask for HDF5's lock)
                now = os.fstat(f.fileno())
                return (now.st_size, now.st_mtime_ns) == (before.st_size, before.st_mtime_ns) and _still_there(path, now)
            if not ours() or ((places or overlay.size != overlay.size0) and not _commit(path, f, overlay, places, put_back, ours)) \
                    or not _still_there(path, before):       # put there while we wrote into the one it replaced
                if again:
                    continue
                raise Replaced(path.name)
            if changed is not None:
                changed()
            return out
    raise AssertionError("unreachable")


@contextlib.contextmanager
def _old_time(path: Path) -> Iterator[List[os.stat_result]]:
    """A change that failed half-way and was put back: the file is the old one, so it gets its old time again (once it
    is closed) and nobody takes it for another version. `_commit` gives the old file's `stat` to what this yields."""
    put_back: List[os.stat_result] = []
    try:
        yield put_back
    finally:
        for old in put_back:
            with contextlib.suppress(OSError):
                os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))


@contextlib.contextmanager
def _open_alone(path: Path, deadline: float) -> Iterator[BinaryIO]:
    while True:
        try:
            f = open(path, "r+b", buffering=0)
        except PermissionError as e:
            why = _durable.cant_write(path)
            if why is not None:                              # read-only: said at once
                raise why from e
            if time.monotonic() >= deadline:
                raise _durable.held(path) from e
            time.sleep(0.05)
            continue
        if _lock_data(f):
            break
        f.close()
        if time.monotonic() >= deadline:
            raise _durable.held(path)
        time.sleep(0.05)
    with f:
        yield f


def _still_there(path: Path, mine: os.stat_result) -> bool:
    try:
        now = os.stat(path)
    except OSError:
        return False
    return not (mine.st_ino and now.st_ino) or (now.st_ino, now.st_dev) == (mine.st_ino, mine.st_dev)


def _commit(path: Path, f: BinaryIO, overlay: _Overlay, places: List[Tuple[int, bytes, bytes]], put_back: List[os.stat_result],
            ours: Callable[[], bool]) -> bool:
    """Steps 2 to 5 (see above). False: the file isn't `ours()` any more, nothing was written."""
    old = os.fstat(f.fileno())
    note, held = _make_note(path, overlay.size0, overlay.size, places, old)
    whole = True                                             # the file is the old one
    try:
        # Both looked at only now that our note can be seen: without locks (a network drive, HDF5's switched off) two programs
        # could be here at once.
        if _another_at_work(path, note):
            raise _durable.held(path)
        if not ours():
            held.close()
            _remove(note)
            return False
        _crash.point("edit.undo_note")
        whole = False
        try:
            for at, data in overlay.added():
                _write_at(f, at, data)
            if overlay.size > overlay.size0:
                f.truncate(overlay.size)                     # (an end HDF5 reserved and didn't write)
            _durable.force(f)
            _crash.point("edit.longer")
            for at, _, new in places:
                _write_at(f, at, new)
                _crash.point("edit.part")
            _durable.force(f)
            _crash.point("edit.written")
        except BaseException as e:                           # a full disk, Ctrl+C: the old file again, now
            try:
                _put_back(f, overlay.size0, places)
            except OSError as again:                         # the note stays, for later
                raise HalfChanged(
                    f"{path.name} is half changed: writing it failed ({e}), and what was there before couldn't be put back now "
                    f"({again.strerror or again}). LBD puts it right the next time it opens the file; until then, don't change it "
                    "with another program.") from e
            whole = True
            put_back.append(old)
            if isinstance(e, OSError):
                why = _durable.cant_write(path, max(0, overlay.size - overlay.size0), e)
                if why is not None and why.errno == errno.ENOSPC or e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                    raise (why or _durable._file_error(f"couldn't write {path.name}: the disk is full. Nothing was replaced.",
                                                       errno.ENOSPC)) from e
            raise
    except BaseException:
        if whole and not held.closed:
            _finished(held)
        held.close()
        if whole:
            _remove(note)
        raise
    _finished(held)
    held.close()
    _remove(note)
    _crash.point("edit.note_removed")
    if overlay.size < overlay.size0:
        with contextlib.suppress(OSError):                   # (a longer end than needed harms nothing)
            f.truncate(overlay.size)
    return True


def _another_at_work(path: Path, mine: Path) -> bool:
    """Whether another program has a note for this file too: it is changing it now."""
    for note in _notes(_key(path)):
        if note.name != mine.name:
            with contextlib.suppress(OSError), open(note, "r+b", buffering=0) as f:
                got = _lock(f)
                if got is False:
                    return True
                if got is None:
                    found = _read_note(f)
                    if found is None or not (found[0]["finished"] or _gone(found[0])):
                        return True
    return False


def _put_back(f: BinaryIO, size0: int, places: List[Tuple[int, bytes, bytes]]) -> None:
    for at, old, _ in places:
        _write_at(f, at, old)
    f.truncate(size0)
    _durable.force(f)


# ---- after a stop -----------------------------------------------------------------------------------------


def _notes(key: str = "") -> List[Path]:
    try:
        folder = notes_folder()
        return [folder / n for n in os.listdir(folder) if n.startswith(key) and n.endswith(SUFFIX)]
    except OSError:
        return []


def undo_for(path: PathLike, f: Optional[BinaryIO] = None) -> Optional[str]:
    """Put `path` right if a program was stopped while it changed it: what was done, in words, or None (the usual case: one
    look into a folder that is mostly empty). `f`: the file, open and locked by the caller.

    Raises `HalfChanged` when the file is half changed and can't be put right now: it must not be read."""
    notes = _notes()
    if not notes:
        return None
    path, key = Path(path), _key(path)
    said = [_undo(n, path, f, wait=1.0) for n in notes if n.name.startswith(key)]
    if not any(said):                                        # a file renamed or moved since: known by what is in it
        said = [_undo(n, path, f, elsewhere=True) for n in notes if not n.name.startswith(key)]
    return next((s for s in said if s), None)


def undo_all() -> List[str]:
    """Every note left by a stopped program (LBD Viewer, when it starts): what was done, in words."""
    out = []
    for n in _notes():
        try:
            out.append(_undo(n))
        except HalfChanged as e:
            out.append(str(e))
    return [s for s in out if s]


def _undo(note: Path, path: Optional[Path] = None, f: Optional[BinaryIO] = None, elsewhere: bool = False, wait: float = 0.0) -> Optional[str]:
    """Use one note: on `path` (None: the file it is of). `elsewhere`: `path` isn't where the note's file was; it may be that file."""
    deadline = time.monotonic() + wait
    while True:
        try:
            n = open(note, "r+b", buffering=0)
        except OSError:                                      # gone meanwhile
            return None
        with n:
            got = _lock(n)
            if got is not False:
                try:
                    found = _read_note(n)
                except (OSError, ValueError, KeyError, TypeError):
                    return None
                if found is None:                            # cut off while it was written: the file wasn't touched yet
                    st = os.fstat(n.fileno())                # (its program locks it before it writes: an empty one, or any
                    if (st.st_size == 0 or got is None) and time.time() - st.st_mtime < YOUNG:
                        return None                          # without locks, may be in the making)
                    used, said = True, None
                elif found[0]["finished"]:
                    used, said = True, None
                elif got is None and not _gone(found[0]):
                    return None                              # its program is at work, or may be
                else:
                    used, said = _apply(note, *found, path, f, elsewhere)
                    if used:
                        _finished(n)
                break
        if time.monotonic() >= deadline:                     # its program is at work
            return None
        time.sleep(0.02)
    if used:
        _remove(note)
    return said


def _apply(note: Path, info: Dict[str, Any], places: List[Tuple[int, bytes, bytes]], path: Optional[Path], f: Optional[BinaryIO],
           elsewhere: bool) -> Tuple[bool, Optional[str]]:
    """(whether the note is used up, what to say)."""
    if info["computer"] != _computer():
        return False, None                                   # (a home folder several computers share)
    if path is None:
        path = Path(info["path"])
    old_by_now = time.time() - info["when"] > KEPT_DAYS * 86400
    if elsewhere:
        with contextlib.suppress(OSError):
            size = os.stat(path).st_size
            if not info["old_size"] <= size <= max(info["old_size"], info["new_size"]):
                return False, None                           # (the usual file that isn't the one)
    try:
        if f is not None:
            state = _state(f, info, places)
            same = _is_the_file(os.fstat(f.fileno()), info)
        else:
            with open(path, "rb", buffering=0) as looked:
                state = _state(looked, info, places)
                same = _is_the_file(os.fstat(looked.fileno()), info)
    except FileNotFoundError:
        return old_by_now and not elsewhere, None            # renamed, or on a drive that isn't here now
    except OSError:
        return False, None                                   # another program is writing it now, or it can't be read at all
    if elsewhere and not same and state != "half":
        return False, None
    # a copy of the half changed file: put right too, but the note stays for the file itself
    for_another = elsewhere and not same and os.path.exists(info["path"])
    if state == "half":
        try:
            if f is not None:
                _put_back(f, info["old_size"], places)
            else:
                with _open_alone(path, time.monotonic() + 1.0) as mine:
                    if _state(mine, info, places) != "half":
                        return False, None                   # (somebody changed it this moment: the next time)
                    _put_back(mine, info["old_size"], places)
        except OSError as e:
            raise HalfChanged(
                f"{path.name} is half changed: a program was stopped while it changed this file, and LBD can't put it right now, "
                f"since {_why_not(path, e)}. Then open it again: LBD puts it right by itself.") from e
        return not for_another, (f"{path.name}: a program was stopped while it changed this file, so the change was undone. "
                                 "The file is as it was before.")
    if state in ("old", "new"):                              # never begun, undone already, or complete
        return not for_another, None
    if not same:                                             # another file is there now: is it one?
        try:
            if f is None:
                with h5py.File(path, "r"):
                    pass
            return True, None
        except OSError:
            pass
    if note.name in _told:                                   # once in each program
        return old_by_now, None
    _told.add(note.name)
    return old_by_now, (f"{path.name}: a program was stopped while it changed this file, and the file was changed again "
                        f"since, so LBD left it as it is: some of it may be damaged. What was there before is kept in {note} "
                        "(delete that file if the data file is as it should be).")


_told: Set[str] = set()


def _is_the_file(now: os.stat_result, info: Dict[str, Any]) -> bool:
    return bool(now.st_ino) and [now.st_dev, now.st_ino] == info["file"]


def _why_not(path: Path, e: OSError) -> str:
    if isinstance(e, _durable.FileHeld):
        return f"it is open in {_durable.who_has_open(path) or 'another program'}. Close it there"
    with contextlib.suppress(OSError):
        if not os.stat(path).st_mode & 0o200 or not os.access(path, os.W_OK):
            return "it is read-only. Make it writable"
    return f"it can't be written ({e.strerror or e}). Solve that"


def _state(f: BinaryIO, info: Dict[str, Any], places: List[Tuple[int, bytes, bytes]]) -> str:
    """What a note's file is now: the "old" one, the "new" one, "half" changed, or "other": another program changed it since, or
    it is another file."""
    size = os.fstat(f.fileno()).st_size
    longer = max(info["old_size"], info["new_size"])         # (a file that gets shorter is cut after the note is finished)
    if not info["old_size"] <= size <= longer and size != info["new_size"]:
        return "other"
    olds = news = 0                                          # sectors
    for at, old, new in places:
        if at + len(old) > size:
            return "other"
        now = _read_at(f, at, len(old))
        if now == old:
            olds += 1
        elif now == new:
            news += 1
        else:
            for k in range(0, len(now), SECTOR):
                n, o, w = now[k:k + SECTOR], old[k:k + SECTOR], new[k:k + SECTOR]
                if o == w:
                    if n != o:
                        return "other"
                elif n == o:
                    olds += 1
                elif n == w:
                    news += 1
                elif _written_up_to_somewhere(n, o, w):
                    olds += 1
                    news += 1
                else:
                    return "other"
    if not news and size == info["old_size"]:
        return "old"
    if not olds and size in (info["new_size"], longer):
        return "new"
    return "half" if info["old_size"] <= size <= longer else "other"


def _written_up_to_somewhere(now: bytes, old: bytes, new: bytes) -> bool:
    """A sector of which only the first part was written (a network drive, a file system that doesn't write whole ones)."""
    k = next((i for i, (n, w) in enumerate(zip(now, new)) if n != w), len(now))
    return now[k:] == old[k:]
