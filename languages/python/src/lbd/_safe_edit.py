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
5. The note is removed: from here on the file is the new one. A file that got shorter is cut last, since a note can't
   bring back an end that is gone.

A program stopped between 2 and 5 leaves its note. `undo_for(path)` (before LBD opens a file) and `undo_all()` (when
LBD Viewer starts) then put the old bytes back, or find the change complete and keep it. They never touch a file that
isn't the one the note is of: every place must hold its old bytes, its new bytes, or some of each. A note is locked
by the program that writes it, so one being used is left alone.

The data file is locked during all of it as HDF5 locks the files it opens, so no other HDF5 program reads or writes it
half changed. What isn't covered: a file on a network drive half changed by another computer (its note is there), and
a change so large that it doesn't fit in memory (`TooLarge`; the caller copies the file instead).
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import os
import secrets
import socket
import sys
import time
import zlib
from pathlib import Path
from typing import Any, BinaryIO, Callable, Dict, Iterator, List, Optional, Tuple, TypeVar, Union

import h5py

from . import _crash, _durable
from .io import THE_COMPUTER, YOUR_ACTION, YOUR_FILE, flags_in

PathLike = Union[str, os.PathLike]
T = TypeVar("T")

PAGE = 4096
MOST = 256 * 2**20          # bytes a change may touch; a larger one is for a copy of the file
MAGIC = b"LBDUNDO1"
SUFFIX = ".undo"
KEPT_DAYS = 90              # a note that fits no file any more is kept this long, for a person to look at


class TooLarge(Exception):
    """The change touches more than `MOST` bytes. Nothing was written."""

    cause = YOUR_ACTION


class Replaced(Exception):
    """Another program put another file in this one's place, or changed it without HDF5's lock, while it was being
    changed. Nothing of ours is in the file that is there now."""

    cause = THE_COMPUTER


class NotOpened(Exception):
    """HDF5 can't open the file (`error`). Nothing was touched."""

    cause = YOUR_FILE

    def __init__(self, error: OSError) -> None:
        super().__init__(str(error))
        self.error = error


class _Overlay(io.RawIOBase):
    """A file HDF5 may change without touching it: reads come from `base`, writes stay in memory (whole pages)."""

    def __init__(self, base: BinaryIO, size: int) -> None:
        self.base, self.size0, self.size, self.pos = base, size, size, 0
        self.pages: Dict[int, bytearray] = {}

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
        if n * PAGE >= self.size0:
            return bytes(PAGE)
        return _read_at(self.base, n * PAGE, min(PAGE, self.size0 - n * PAGE)).ljust(PAGE, b"\0")

    def readinto(self, buffer: Any) -> int:
        out = memoryview(buffer).cast("B")
        n = max(0, min(len(out), self.size - self.pos))
        done = 0
        while done < n:
            page, start = divmod(self.pos + done, PAGE)
            if page not in self.pages and start == 0 and n - done >= PAGE and (page + 1) * PAGE <= self.size0:
                last = page                                  # many whole pages of the file itself: in one read
                while last + 1 not in self.pages and (last + 2 - page) * PAGE <= n - done and (last + 2) * PAGE <= self.size0:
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
        while done < len(given):
            page, start = divmod(self.pos + done, PAGE)
            k = min(PAGE - start, len(given) - done)
            if page not in self.pages:
                self.pages[page] = bytearray(self._page(page))
            self.pages[page][start:start + k] = given[done:done + k]
            done += k
        self.pos += len(given)
        self.size = max(self.size, self.pos)
        return len(given)

    def truncate(self, size: Optional[int] = None) -> int:
        size = self.pos if size is None else size
        if size < self.size:                                 # what is cut off reads as zeros if the file grows again
            for n in [n for n in self.pages if n * PAGE >= size]:
                del self.pages[n]
            for n in range(-(-size // PAGE), -(-min(self.size, self.size0) // PAGE)):
                self.pages[n] = bytearray(PAGE)
            if size % PAGE:
                page = self.pages.setdefault(size // PAGE, bytearray(self._page(size // PAGE)))
                page[size % PAGE:] = bytes(PAGE - size % PAGE)
        self.size = size
        return size

    def flush(self) -> None:
        pass

    def places(self) -> List[Tuple[int, bytes, bytes]]:
        """(offset, old bytes, new bytes) of each stretch of the old file that changes, neighbours together."""
        end = min(self.size0, self.size)                     # (an end that is cut off isn't overwritten)
        out: List[Tuple[int, bytes, bytes]] = []
        for n in sorted(self.pages):
            at = n * PAGE
            if at >= end:
                break
            new = bytes(self.pages[n][:end - at])
            old = _read_at(self.base, at, len(new))
            if old == new:
                continue
            if out and out[-1][0] + len(out[-1][1]) == at:
                out[-1] = (out[-1][0], out[-1][1] + old, out[-1][2] + new)
            else:
                out.append((at, old, new))
        return out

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


def _lock(f: BinaryIO) -> bool:
    """Lock an open file for this program alone, as HDF5 does the files it opens (Windows: LockFileEx over the whole
    file; macOS, Linux: flock), without waiting. False: another program has it. True also where the file system has
    no locks, or HDF5's are switched off (HDF5_USE_FILE_LOCKING), as HDF5 then works without."""
    if os.environ.get("HDF5_USE_FILE_LOCKING", "").upper() in ("FALSE", "0"):
        return True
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
        return ctypes.get_last_error() not in (33, 32, 997)      # (33: locked by another; others: no locks here)
    import fcntl

    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False
    except OSError as e:
        return e.errno not in (errno.EACCES, errno.EAGAIN)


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


def _make_note(path: Path, size0: int, size: int, places: List[Tuple[int, bytes, bytes]]) -> Tuple[Path, BinaryIO]:
    """Write the undo note, forced to the disk; (its path, the open and locked file)."""
    folder = notes_folder()
    body = b"".join(old for _, old, _ in places) + b"".join(new for _, _, new in places)
    head = json.dumps({"path": os.path.realpath(path), "computer": socket.gethostname(), "when": time.time(), "old_size": size0,
                       "new_size": size, "places": [[at, len(old)] for at, old, _ in places], "crc": zlib.crc32(body)}).encode()
    note, f = folder / f"{_key(path)}-{os.getpid()}-{secrets.token_hex(4)}{SUFFIX}", None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        f = open(note, "xb", buffering=0)
        _lock(f)                                             # held until it is closed: "being used"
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


def _read_note(f: BinaryIO) -> Optional[Tuple[Dict[str, Any], List[Tuple[int, bytes, bytes]]]]:
    """A note's head and places, or None if it isn't whole (its program stopped while writing it: the file wasn't touched)."""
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
    if len(body) != 2 * total or zlib.crc32(body) != info["crc"]:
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
                return                                       # found again later: the change is complete, so it only goes then
            time.sleep(wait)


# ---- the change -----------------------------------------------------------------------------------------


def edit(path: PathLike, change: Callable[[h5py.File], T], *, locked: Optional[Callable[[], None]] = None, wait: float = 0.0,
         most: int = MOST) -> T:
    """`change(f)` gets the finished file open for writing (h5py). When it returns, the file is changed completely,
    and on the disk; whatever stops it, the file is the old one. Returns what `change` returned.

    `locked()` is called once the file is this program's alone, before `change` (raise there to refuse). `wait`: seconds to
    wait while another program has the file open.

    Raises
    ------
    lbd._durable.FileHeld
        Another program has the file open.
    NotOpened, TooLarge, Replaced
        See there. Nothing was written into the file that is there now.
    OSError
        The disk is full, the file is read-only …: nothing was changed.
    """
    path = Path(path)
    undo_for(path)
    deadline = time.monotonic() + wait
    for again in (True, False):
        with _old_time(path) as put_back, _open_alone(path, deadline) as f:
            if locked is not None:
                locked()
            before = os.fstat(f.fileno())
            # (HDF5 looks at its own mark only in files it opens itself: a file left with it may be half changed)
            if flags_in(_read_at(f, 0, min(12, before.st_size))):
                raise NotOpened(OSError("HDF5 marks it as open for writing"))
            overlay = _Overlay(f, before.st_size)
            try:
                h = h5py.File(overlay, "r+")
            except OSError as e:
                raise NotOpened(e) from e
            with h:
                _crash.point("edit.opened")
                out = change(h)
                _crash.point("edit.changed", h)
            if overlay.size != overlay.size0 or overlay.pages:
                with h5py.File(overlay, "r") as h:            # what would be written can be opened
                    if "lbd_format" not in h.attrs:
                        raise OSError(errno.EIO, "the changed file isn't an LBD file any more; nothing was written")
            places = overlay.places()
            if sum(len(old) for _, old, _ in places) + max(0, overlay.size - overlay.size0) > most:
                raise TooLarge(path.name)
            now = os.fstat(f.fileno())                       # (a program that doesn't ask for HDF5's lock)
            if (now.st_size, now.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or not _still_there(path, now):
                if again:
                    continue
                raise Replaced(path.name)
            if places or overlay.size != overlay.size0:
                _commit(path, f, overlay, places, put_back)
            if not _still_there(path, now):                  # put there while we wrote into the one it replaced
                if again:
                    continue
                raise Replaced(path.name)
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
        if _lock(f):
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


def _commit(path: Path, f: BinaryIO, overlay: _Overlay, places: List[Tuple[int, bytes, bytes]], put_back: List[os.stat_result]) -> None:
    """Steps 2 to 5 (see above)."""
    old = os.fstat(f.fileno())
    note, held = _make_note(path, overlay.size0, overlay.size, places)
    whole = True                                             # the file is the old one
    try:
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
            _put_back(f, overlay.size0, places)              # (this failing too: the note stays, for later)
            whole = True
            put_back.append(old)
            if isinstance(e, OSError):
                why = _durable.cant_write(path, max(0, overlay.size - overlay.size0), e)
                if why is not None and why.errno == errno.ENOSPC or e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                    raise (why or _durable._file_error(f"couldn't write {path.name}: the disk is full. Nothing was replaced.",
                                                       errno.ENOSPC)) from e
            raise
    except BaseException:
        held.close()
        if whole:
            _remove(note)
        raise
    held.close()
    _remove(note)
    _crash.point("edit.note_removed")
    if overlay.size < overlay.size0:
        with contextlib.suppress(OSError):                   # (a longer end than needed harms nothing)
            f.truncate(overlay.size)


def _put_back(f: BinaryIO, size0: int, places: List[Tuple[int, bytes, bytes]]) -> None:
    for at, old, _ in places:
        _write_at(f, at, old)
    f.truncate(size0)
    _durable.force(f)


# ---- after a stop -----------------------------------------------------------------------------------------


def undo_for(path: PathLike) -> Optional[str]:
    """Put `path` right if a program was stopped while it changed it: what was done, in words, or None (the usual case: one
    look into a folder that is mostly empty)."""
    try:
        names = os.listdir(notes_folder())
    except OSError:
        return None
    if not names:
        return None
    key = _key(path)
    said = [_undo(notes_folder() / n) for n in names if n.startswith(key) and n.endswith(SUFFIX)]
    return next((s for s in said if s), None)


def undo_all() -> List[str]:
    """Every note left by a stopped program (LBD Viewer, when it starts): what was done, in words."""
    try:
        names = [n for n in os.listdir(notes_folder()) if n.endswith(SUFFIX)]
    except OSError:
        return []
    return [s for s in (_undo(notes_folder() / n) for n in names) if s]


def _undo(note: Path) -> Optional[str]:
    try:
        f = open(note, "r+b", buffering=0)
    except OSError:                                          # gone meanwhile, or its program is using it (Windows)
        return None
    with f:
        if not _lock(f):
            return None                                      # its program is at work
        try:
            found = _read_note(f)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if found is None:                                    # cut off while it was written: the file wasn't touched yet
            done, said = True, None
        else:
            done, said = _apply(note, *found)
    if done:
        _remove(note)
    return said


def _apply(note: Path, info: Dict[str, Any], places: List[Tuple[int, bytes, bytes]]) -> Tuple[bool, Optional[str]]:
    """(whether the note is used up, what to say)."""
    path = Path(info["path"])
    if info["computer"] != socket.gethostname():
        return False, None                                   # (a home folder several computers share)
    old_by_now = time.time() - info["when"] > KEPT_DAYS * 86400
    try:
        with _open_alone(path, time.monotonic() + 1.0) as f:
            size = os.fstat(f.fileno()).st_size
            longer = max(info["old_size"], info["new_size"])  # (a file that gets shorter is cut after the note is gone)
            is_old, is_new, is_mix = size == info["old_size"], size in (info["new_size"], longer), True
            for at, old, new in places:
                if at + len(old) > size:
                    is_old = is_new = is_mix = False
                    break
                now = _read_at(f, at, len(old))
                is_old, is_new = is_old and now == old, is_new and now == new
                is_mix = is_mix and (now in (old, new) or all(n in (o, w) for n, o, w in zip(now, old, new)))
            if is_old or is_new:                             # never begun, undone already, or complete
                return True, None
            if is_mix and info["old_size"] <= size <= longer:
                _put_back(f, info["old_size"], places)
                return True, (f"{path.name}: a program was stopped while it changed this file, so the change was undone. "
                              "The file is as it was before.")
    except FileNotFoundError:
        return old_by_now, None                              # renamed, or on a drive that isn't here now
    except OSError:
        return False, None                                   # in use, or can't be written now: the next time
    try:                                                     # another file is there now
        with h5py.File(path, "r"):
            return True, None
    except OSError:
        return old_by_now, (f"{path.name}: a program was stopped while it changed this file, and the file was changed again "
                            f"since, so LBD left it as it is. What was there before is kept in {note}.")
