"""Files on the disk, safely (plan 24, decision 6; spec §7.1).

A file written under a temporary name and renamed over another must be on the disk *before* the
rename: otherwise a power cut soon after can leave the new name pointing at a file whose content
never reached the disk (the old file gone, the new one empty or half). So:

- `force(path)`: the file's content to the disk now (`fsync`; on macOS `F_FULLFSYNC`, because
  macOS's `fsync` leaves it in the drive's cache);
- `force_folder(folder)`: the folder's entries (a rename is a change of the folder) on macOS and
  Linux; Windows has no such step (NTFS journals its folders);
- `replace(tmp, path)`: force `tmp`, rename it over `path` (on Windows trying again for a moment
  while another program has `path` open), then force the folder.

Also here, because the viewer asks them too: who has a file open (`who_has_open`) and whether a
folder is on a network share (`on_network_share`).

LBD Viewer uses these for its own files (the label file, settings) as `lbd._durable`.
"""

from __future__ import annotations

import errno
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Callable, BinaryIO, List, Optional, Tuple, Union

from .io import THE_COMPUTER, LBDFileError

PathLike = Union[str, os.PathLike]

REPLACE_WAIT = 3.0       # seconds `replace` waits for a file another program has open (Windows)

# fsync of a folder: what file systems that can't do it answer (the rename is done either way)
_FOLDER_SYNC_UNSUPPORTED = {errno.EINVAL, errno.EBADF, errno.EACCES, errno.EPERM, errno.EISDIR,
                            getattr(errno, "ENOTSUP", errno.EINVAL), getattr(errno, "EOPNOTSUPP", errno.EINVAL)}


class FileHeld(LBDFileError, PermissionError):
    """A file another program has open, so it can't be replaced (Windows): an `LBDFileError`
    and a `PermissionError` (as before plan 24)."""

    cause = THE_COMPUTER


class FolderMissing(LBDFileError, FileNotFoundError):
    """The folder a file is to be written into doesn't exist: an `LBDFileError` and a
    `FileNotFoundError` (as before, when HDF5 said so naming a temporary file; F-1006)."""

    cause = THE_COMPUTER


def _sync(fd: int) -> None:
    if sys.platform == "darwin":
        import fcntl

        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)      # past the drive's own cache
            return
        except OSError:                              # a file system without it (e.g. some network ones)
            pass
    os.fsync(fd)


def force(path_or_fd: Union[PathLike, int, BinaryIO]) -> None:
    """Put a file's content on the disk now. `path_or_fd`: its path, or an open handle (a file, or a file
    descriptor, opened for writing without a buffer). A file this user can't open for writing (read-only) has
    nothing of ours waiting to be written, and is left as it is."""
    if isinstance(path_or_fd, int):
        _sync(path_or_fd)
        return
    if hasattr(path_or_fd, "fileno"):
        _sync(path_or_fd.fileno())
        return
    try:
        fd = os.open(path_or_fd, os.O_RDWR | getattr(os, "O_BINARY", 0))
    except PermissionError:
        if sys.platform == "win32":     # Windows flushes only through a handle that may write
            return
        fd = os.open(path_or_fd, os.O_RDONLY)
    try:
        _sync(fd)
    finally:
        os.close(fd)


def force_folder(folder: PathLike) -> None:
    """Put a folder's entries (a file just renamed or made in it) on the disk now: macOS and
    Linux; nothing to do on Windows. A file system that can't do it (some network ones) is left
    to do what it does: the rename itself has happened."""
    if sys.platform == "win32":
        return
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError as e:
        if e.errno in _FOLDER_SYNC_UNSUPPORTED:
            return
        raise
    try:
        _sync(fd)
    except OSError as e:
        if e.errno not in _FOLDER_SYNC_UNSUPPORTED:
            raise
    finally:
        os.close(fd)


def temporary_name(path: PathLike, unique: str = "") -> Path:
    """The name of a temporary copy of `path` beside it: `~<name>.<pid>[-<unique>].tmp`. Sync tools leave a name alone that starts
    with `~` and ends in `.tmp` (Synology Drive and OneDrive say so), and LBD Viewer names one that a stopped program left."""
    path = Path(path)
    return path.with_name(f"~{path.name}.{os.getpid()}{'-' + unique if unique else ''}.tmp")


def keep_mode(path: PathLike, tmp: PathLike) -> None:
    """Give `tmp`, which will replace `path`, the permissions `path` has, if it exists (not on Windows,
    where a file has its folder's). A file system without permissions is left as it is."""
    if sys.platform == "win32":
        return
    try:
        shutil.copymode(path, tmp)
    except OSError:
        pass


def replace(tmp: PathLike, path: PathLike, wait: Optional[float] = None, changed: Callable[[], bool] = lambda: False) -> bool:
    """Put the finished temporary file `tmp` in place of `path`, durably: `tmp` forced to the
    disk, renamed over `path`, then the folder forced. On Windows a rename fails while another
    program has `path` open, even for a moment (LBD Viewer reading the last version, a sync
    client, an antivirus scan), so it tries again for up to `wait` seconds (default
    `REPLACE_WAIT`).

    `changed()` is asked just before every try, since the program that had `path` open may have changed it: when it
    says True nothing is replaced, `tmp` stays, and the answer is False.

    On macOS and Linux the new file gets the permissions of the one it replaces: a file only its
    owner can read stays so.

    Raises
    ------
    FileHeld
        (an `LBDFileError` and a `PermissionError`) another program kept `path` open: "couldn't
        write <name>: it is open in <program>; close it there and save again."
    LBDFileError
        `path` or its folder is read-only (said at once): "couldn't write <name>: it is
        read-only. Nothing was replaced."
    """
    tmp, path = Path(tmp), Path(path)
    keep_mode(path, tmp)
    force(tmp)
    deadline = time.monotonic() + (REPLACE_WAIT if wait is None else wait)
    while True:
        if changed():
            return False
        try:
            os.replace(tmp, path)
            break
        except PermissionError as e:
            if getattr(e, "lbd_refused", False):     # LBD Viewer's file watcher refused a plugin's change: at once, as it is
                raise
            read_only = _read_only(path)
            if read_only is not None:
                raise read_only from e
            if time.monotonic() > deadline:
                raise held(path) from e
            time.sleep(0.05)
    force_folder(path.parent)
    return True


def held(path: PathLike) -> FileHeld:
    """The error for a file another program keeps open (the README's words, "Held")."""
    path = Path(path)
    who = who_has_open(path) or "another program"
    out = FileHeld(f"couldn't write {path.name}: it is open in {who}; close it there and save again.")
    out.errno = errno.EACCES
    return out


def _read_only(path: Path) -> Optional[LBDFileError]:
    """The error when `path` (or, for a new file, its folder) is read-only; None otherwise."""
    try:
        if path.exists():
            if not path.stat().st_mode & stat.S_IWRITE:
                return _file_error(f"couldn't write {path.name}: it is read-only. Nothing was replaced.")
        elif not folder_writable(path.parent):
            return _file_error(f"couldn't write {path.name}: the folder {path.parent} is read-only. "
                               "Nothing was replaced.")
    except OSError:
        pass
    return None


def _file_error(text: str, code: int = errno.EACCES) -> LBDFileError:
    out = LBDFileError(text, cause=THE_COMPUTER)
    out.errno = code
    return out


# ---- why a file couldn't be written (plan 24, decision 13) -----------------------------------

MIN_FREE = 2 ** 20       # bytes: less than this left on the disk counts as full


def cant_write(path: PathLike, needed: float = 0, cause: Optional[BaseException] = None) -> Optional[LBDFileError]:
    """Why `path` can't be (or couldn't be) written, in the README's words (tests/crosslang/
    README.md, "File safety"), or None when it isn't one of these:

    - its folder doesn't exist: "couldn't write <name>: the folder <folder> doesn't exist; make it
      first, or save elsewhere." (also asked before anything is written);
    - `path` exists and is read-only: "couldn't write <name>: it is read-only. Nothing was
      replaced." (asked before anything is written, `cause` None);
    - after a failure (`cause`): its folder is read-only; the disk is full (less free than
      `needed` bytes, or than 1 MiB): "couldn't write <name>: the disk is full (<free> free;
      <needed> needed). Nothing was replaced."; a file another program holds (`held`)."""
    path = Path(path)
    name = path.name
    try:
        folder = path.absolute().parent
        if not folder.is_dir():
            out = FolderMissing(f"couldn't write {name}: the folder {folder} doesn't exist; make it first, or save "
                                "elsewhere.")
            out.errno = errno.ENOENT
            return out
        if path.exists() and not path.stat().st_mode & stat.S_IWRITE:
            return _file_error(f"couldn't write {name}: it is read-only. Nothing was replaced.")
        if cause is None:
            return None
        folder = path.absolute().parent
        if folder.is_dir():
            if not folder_writable(folder):
                return _file_error(f"couldn't write {name}: the folder {folder} is read-only. Nothing was replaced.")
            free, need = shutil.disk_usage(folder).free, max(float(needed), MIN_FREE)
            if free < need:
                return _file_error(f"couldn't write {name}: the disk is full ({bytes_text(free)} free; "
                                   f"{bytes_text(need)} needed). Nothing was replaced.", errno.ENOSPC)
    except OSError:                          # only for a better message
        return None
    if isinstance(cause, PermissionError) and path.exists():
        return held(path)
    return None


def folder_writable(folder: PathLike) -> bool:
    """Can a file be made in `folder`? (Asked by making one: on Windows a folder's permissions
    aren't in its mode.)"""
    try:
        fd, probe = tempfile.mkstemp(dir=folder, prefix=".lbd-check-")
    except PermissionError:
        return False
    except OSError:                          # not "read-only" (e.g. full): say it otherwise
        return True
    os.close(fd)
    try:
        os.unlink(probe)
    except OSError:
        pass
    return True


def room_for_copy(src: PathLike, what: str) -> None:
    """Refuse (LBDFileError) when the disk beside `src` hasn't room for a whole copy of it:
    "recovering <name> needs room for a whole copy (<needed>); the disk has <free> free."."""
    src = Path(src)
    needed = src.stat().st_size
    free = shutil.disk_usage(src.absolute().parent).free
    if free < needed:
        raise _file_error(f"{what} {src.name} needs room for a whole copy ({bytes_text(needed)}); the disk has "
                          f"{bytes_text(free)} free.", errno.ENOSPC)


def room_to_change(path: PathLike, needed: float) -> None:
    """Refuse (LBDFileError) a change of `path` in place that needs `needed` bytes more than the disk has, with
    some left over: a file HDF5 changes on a full disk can end half changed (spec §7.1)."""
    path = Path(path)
    need = float(needed) + MIN_FREE
    free = shutil.disk_usage(path.absolute().parent).free
    if free < need:
        raise _file_error(f"couldn't write {path.name}: the disk is full ({bytes_text(free)} free; {bytes_text(need)} "
                          "needed). Nothing was replaced.", errno.ENOSPC)


def file_version(path: PathLike) -> Tuple[int, int, int]:
    """A file's version, as a save back to it compares it (spec §7.1): its size, modification
    time (ns) and a CRC-32 of its whole content (a change anywhere counts)."""
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns, _crc(path)


def changed_since(path: PathLike, before: Tuple[int, int, int]) -> bool:
    """Whether the file changed since `before` (`file_version`): its size differs, or its time
    differs and so does its content (a program that only touched its time didn't change it)."""
    st = os.stat(path)
    if st.st_size != before[0]:
        return True
    if st.st_mtime_ns == before[1]:
        return False
    return _crc(path) != before[2]


def _crc(path: PathLike) -> int:
    crc = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(1 << 22)
            if not block:
                return crc
            crc = zlib.crc32(block, crc)


def bytes_text(n: float) -> str:
    """A size in words: "999 bytes", "1.0 kB", "200 kB", "5.5 GB" (powers of 1000)."""
    units = ("bytes", "kB", "MB", "GB", "TB")
    k, x = 0, float(n)
    while x >= 1000 and k < len(units) - 1:
        x /= 1000
        k += 1
    if k == 0:
        return f"{round(x)} bytes"
    return f"{x:.1f} {units[k]}" if x < 10 else f"{round(x)} {units[k]}"


# ---- network shares -------------------------------------------------------------------------

# file systems reached over the network (Linux /proc/mounts, macOS `mount`)
NETWORK_FILE_SYSTEMS = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "afpfs", "webdav", "davfs", "fuse.davfs2",
                        "sshfs", "fuse.sshfs", "afs", "9p", "ncpfs", "ceph", "fuse.ceph", "glusterfs",
                        "fuse.glusterfs", "lustre", "fuse.rclone"}


def on_network_share(path: PathLike) -> bool:
    r"""Is the folder (or file) on a network share? Windows: a `\\server\share` path or a
    mapped network drive; macOS and Linux: the mount it is on has a network file system (NFS,
    SMB, …). False when it can't be told (treated as a local folder)."""
    try:
        text = os.fspath(path)
        if sys.platform == "win32":
            if text.startswith(("\\\\", "//")):
                return True
            import ctypes

            drive = os.path.splitdrive(os.path.abspath(text))[0]
            return bool(drive) and ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4   # DRIVE_REMOTE
        if os.sep == "/":                    # links resolved to where the data is
            text = os.path.realpath(text)
        mounts: List[Tuple[str, str]] = []   # (mount point, file system)
        if sys.platform.startswith("linux"):
            with open("/proc/mounts", encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 3:
                        mounts.append((parts[1].replace("\\040", " "), parts[2]))
        elif sys.platform == "darwin":
            out = subprocess.run(["/sbin/mount"], capture_output=True, text=True, timeout=5).stdout
            for line in out.splitlines():    # "//user@nas/share on /Volumes/share (smbfs, …)"
                if " on " in line and " (" in line:
                    point = line.split(" on ", 1)[1].rsplit(" (", 1)
                    mounts.append((point[0], point[1].split(",")[0].strip(" )")))
        inside = [m for m in mounts if m[0] == "/" or text == m[0] or text.startswith(m[0].rstrip("/") + "/")]
        best = max(inside, key=lambda m: len(m[0]), default=None)
        return best is not None and best[1].lower() in NETWORK_FILE_SYSTEMS
    except Exception:                        # noqa: BLE001 - unknown: treated as a local folder
        return False


# ---- who has a file open --------------------------------------------------------------------


def held_by(path: PathLike, wait: float = 1.0) -> Optional[str]:
    """Whether a program (also this one) has `path` open now: None if none does, else who (the
    program's name, or "another program"). A program that has it open only for a moment (an
    antivirus scan, a reader) is waited for up to `wait` seconds.

    Windows: the file can't be opened without sharing it (any other open handle refuses that).
    macOS and Linux: HDF5's lock on the file (`flock`) is held, or `lsof` lists a program."""
    path = Path(path)
    deadline = time.monotonic() + wait
    while True:
        busy = _busy_windows(path) if sys.platform == "win32" else _busy_posix(path)
        if not busy:
            return None
        if time.monotonic() >= deadline:
            return who_has_open(path) or "another program"
        time.sleep(0.05)


def _busy_windows(path: Path) -> bool:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    generic_read, no_sharing, open_existing, normal = 0x80000000, 0, 3, 0x80
    handle = k32.CreateFileW(str(path), generic_read, no_sharing, None, open_existing, normal, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        error = ctypes.get_last_error()
        if error == 32:                          # ERROR_SHARING_VIOLATION: someone has it open
            return True
        raise OSError(f"{path.name} can't be opened (Windows error {error})")
    k32.CloseHandle(handle)
    return False


def _busy_posix(path: Path) -> bool:
    import fcntl

    fd = os.open(path, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # HDF5 locks the files it opens
        except BlockingIOError:
            return True
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
    return bool(who_has_open(path))             # a program that opened it without HDF5's lock


def who_has_open(path: PathLike) -> str:
    """The programs that have `path` open, as text ("" if unknown). Only for a better message:
    it never fails."""
    try:
        if sys.platform == "win32":
            return _restart_manager(Path(path))
        out = subprocess.run(["lsof", "-Fc", str(path)], capture_output=True, text=True, timeout=5).stdout
        return ", ".join(sorted({line[1:] for line in out.splitlines() if line.startswith("c")}))
    except Exception:          # noqa: BLE001 - only for a better message; never fails the caller
        return ""


def _restart_manager(path: Path) -> str:
    """Windows Restart Manager: what Explorer uses for "the file is open in …"."""
    import ctypes
    from ctypes import wintypes

    rm = ctypes.WinDLL("rstrtmgr")

    class UniqueProcess(ctypes.Structure):
        _fields_ = [("dwProcessId", wintypes.DWORD), ("ProcessStartTime", wintypes.FILETIME)]

    class ProcessInfo(ctypes.Structure):
        _fields_ = [("Process", UniqueProcess), ("strAppName", ctypes.c_wchar * 256),
                    ("strServiceShortName", ctypes.c_wchar * 64), ("ApplicationType", ctypes.c_int),
                    ("AppStatus", wintypes.ULONG), ("TSSessionId", wintypes.DWORD),
                    ("bRestartable", wintypes.BOOL)]

    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
    if rm.RmStartSession(ctypes.byref(session), 0, key):
        return ""
    try:
        files = (ctypes.c_wchar_p * 1)(str(path))
        rm.RmRegisterResources(session, 1, files, 0, None, 0, None)
        needed, count, reason = wintypes.UINT(), wintypes.UINT(0), wintypes.DWORD()
        rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), None, ctypes.byref(reason))
        infos = (ProcessInfo * max(needed.value, 1))()
        count = wintypes.UINT(needed.value)
        if rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), infos, ctypes.byref(reason)):
            return ""
        return ", ".join(f"{infos[i].strAppName} (process {infos[i].Process.dwProcessId})"
                         for i in range(count.value) if infos[i].Process.dwProcessId != os.getpid())
    finally:
        rm.RmEndSession(session)
