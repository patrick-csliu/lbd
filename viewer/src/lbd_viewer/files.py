"""File actions of the folder panel: show in the file manager, rename, move to the trash.

Rename and trash only act on files the panel shows (data, style and image files), never on
folders. Trash never falls back to deleting permanently: if the system has no trash for that
file, it is an error.

On Windows a file can't be renamed or deleted while any program has it open, even for a moment:
the viewer itself drawing it in another page, an antivirus scan, Explorer's preview. So both
retry for a few seconds (`IN_USE_WAIT`) before reporting that the file is in use.
"""

from __future__ import annotations

import errno
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

import lbd.io
import send2trash
from lbd import _durable, _safe_edit
from lbd.plot.style import STYLE_SUFFIX

from . import scan
from .sdk import open_folder


class FileActionError(ValueError):
    """A rename or trash request that can't be done (wrong name, wrong kind of file, ...)."""

    cause = lbd.io.YOUR_ACTION      # plan 30 §3d.2


class NameTakenError(FileActionError):
    """Another file already has the new name."""


IN_USE_WAIT = 3.0      # seconds to wait for a file another program has open (Windows)


def _in_use(e: BaseException) -> bool:
    """Windows' "the file is open in another program" (sharing violation, or access denied while
    it is being read), or HDF5's "already open for read-only": a read of the same file in this
    viewer (a picture, a preview) that hasn't ended yet, on every system."""
    return (isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32)
            or "already open for read-only" in str(e))


def _read_only(path: Path) -> bool:
    """The file itself is marked read-only (Windows: its read-only attribute; elsewhere: no
    write permission)."""
    try:
        return path.exists() and not os.access(path, os.W_OK)
    except OSError:
        return False


def _folder_read_only(folder: Path) -> bool:
    """No file can be added, renamed or removed in `folder`. On Windows a folder's read-only
    attribute doesn't stop that (Explorer uses it for its own purposes), so it counts only on
    macOS and Linux (the folder's permissions)."""
    return os.name != "nt" and folder.is_dir() and not os.access(folder, os.W_OK)


def disk_full(e: BaseException) -> bool:
    """The disk (or the user's quota on it) is full."""
    return isinstance(e, OSError) and (getattr(e, "errno", None) in (errno.ENOSPC, getattr(errno, "EDQUOT", -1))
                                       or getattr(e, "winerror", None) in (39, 112))


def disk_full_words(path: Path, needed: int) -> str:
    """The shared words for a full disk (tests/crosslang/README.md, "File safety")."""
    try:
        free = _gb(shutil.disk_usage(path.parent).free)
    except OSError:
        free = "unknown"
    return f"couldn't write {path.name}: the disk is full ({free} free; {_gb(needed)} needed). Nothing was replaced."


def _why_not_moved(path: Path, e: BaseException) -> str:
    """Why `path` couldn't be renamed or moved to the trash: a read-only folder is said as such
    (plan 24 decision 13), before blaming another program."""
    if _folder_read_only(path.parent):
        return f"the folder {path.parent} is read-only"
    if _in_use(e):
        return "it is open in another program; close it there and try again"
    return getattr(e, "strerror", None) or str(e)


def _read_only_words(path: Path, swap: bool) -> "str | None":
    """The shared words if `path` can't be edited because it, or (copy and swap) its folder, is
    read-only; None if not."""
    if _read_only(path):
        return f"couldn't write {path.name}: it is read-only. Nothing was replaced."
    if swap and _folder_read_only(path.parent):
        return f"couldn't write {path.name}: the folder {path.parent} is read-only. Nothing was replaced."
    return None


def _while_in_use(action: Callable[[], None], wait: float = None) -> None:
    """Run `action`; while it fails because the file is open elsewhere, try again for a while."""
    deadline = time.monotonic() + (IN_USE_WAIT if wait is None else wait)
    while True:
        try:
            return action()
        except OSError as e:
            if not _in_use(e) or time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def show_in_file_manager(path: Path) -> None:
    """Open the system file manager with `path` selected (a folder is opened itself)."""
    if path.is_dir():
        open_folder(str(path))
    elif os.name == "nt":
        # explorer wants the quotes after the comma; Windows paths can't contain '"'.
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    elif shutil.which("dbus-send"):
        # The freedesktop file manager interface (Nautilus, Dolphin, Nemo, ...) selects the file.
        result = subprocess.run(
            ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
             "--type=method_call", "/org/freedesktop/FileManager1",
             "org.freedesktop.FileManager1.ShowItems", f"array:string:{path.as_uri()}", "string:"],
            capture_output=True, timeout=5)
        if result.returncode != 0:
            open_folder(str(path.parent))
    else:
        open_folder(str(path.parent))


def extension(name: str) -> str:
    """The part of a file name that rename keeps: '.lbd.json' for style files, else the suffix."""
    if name.lower().endswith(STYLE_SUFFIX):
        return name[-len(STYLE_SUFFIX):]
    return Path(name).suffix


def check_shown_file(path: Path) -> None:
    """Rename and trash only work on existing files that the folder panel shows."""
    if path.is_dir():
        raise FileActionError(f"{path.name} is a folder; only data, style and image files can be renamed or moved to the trash")
    if not path.is_file():
        raise FileNotFoundError(f"file not found: {path}")
    if scan.file_type(path.name) is None:
        raise FileActionError(f"{path.name} is not a data, style or image file")


def rename(path: Path, name: str) -> Path:
    """Rename a file inside its folder, keeping its extension. Returns the new path."""
    check_shown_file(path)
    name = name.strip()
    if not name or "/" in name or "\\" in name:
        raise FileActionError("enter a file name without '/' or '\\'")
    old_ext = extension(path.name)
    if extension(name).lower() != old_ext.lower() or len(name) <= len(old_ext):
        raise FileActionError(f"the new name must end in {old_ext} (the file type can't change)")
    target = path.with_name(name)
    if target.exists() and not _same_file(target, path):
        raise NameTakenError(f"{name} already exists in this folder")
    try:
        _while_in_use(lambda: path.rename(target))
    except OSError as e:
        why = _why_not_moved(path, e)
        raise FileActionError(f"couldn't rename {path.name} to {name}: {why}") from e
    return target


def trash(path: Path) -> None:
    """Move a file to the Recycle Bin (Windows) or Trash. Never deletes it permanently."""
    check_shown_file(path)
    send_to_trash(path)


def write_whole(path: Path, data: bytes) -> None:
    """Write a file (a picture, a copy of the settings) under a temporary name and rename it: a stop never leaves half of it, and one
    that is replaced stays until the new one is complete."""
    tmp = _durable.temporary_name(path, secrets.token_hex(3))
    try:
        tmp.write_bytes(data)
        _durable.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def send_to_trash(path: Path) -> None:
    """Move any file to the Recycle Bin (`trash`: those the panel shows; the Library: files left
    behind by a stopped program). Never deletes it permanently."""
    try:
        _while_in_use(lambda: send2trash.send2trash(str(path)))
    except Exception as e:  # send2trash raises OSError or its TrashPermissionError
        why = _why_not_moved(path, e)
        raise OSError(f"couldn't move {path.name} to the trash, so it was not deleted: {why}") from e


def _same_file(a: Path, b: Path) -> bool:
    """True for the same file, e.g. a rename that only changes upper/lower case on Windows."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


# ---- editing a finished data file (plan 16.19 / 17) -------------------------------------------

EDIT_METHODS = ("in_place", "copy_and_swap")
CHANGED_MEANWHILE = "{} was changed by another program while this was saved; nothing was written. Try again."
COPY_MARGIN = 64 * 2**20     # room left free on the disk beyond the copy, in bytes


class DataEditError(ValueError):
    """An edit of a data file that wasn't made; the message says why and what to do. Nothing
    was changed."""

    cause = lbd.io.YOUR_ACTION      # plan 30 §3d.2


def undone(text: str) -> None:
    """A change that a stopped program left half made in a data file was undone (lbd._safe_edit): said to the user. The server puts
    it on the pages (AppState); without one (a drawing process) it is in the log."""
    from . import log

    log.write("Warning", text)
    if on_undone is not None:
        on_undone(text)


on_undone: "Callable[[str], None] | None" = None


def put_right(path: Path) -> None:
    """Before a data file is read or changed here: a change left half made is undone, and said. One that can't be undone now is
    refused in lbd's words."""
    try:
        said = _safe_edit.undo_for(path)
    except _safe_edit.HalfChanged as e:
        raise DataEditError(str(e)) from None
    if said:
        undone(said)


_EDIT_LOCKS: "dict[str, threading.Lock]" = {}
_EDIT_LOCKS_LOCK = threading.Lock()


def _edit_lock(path: Path) -> threading.Lock:
    """One lock per data file (F-410): edits of one file (Save view, the label writer, ids, updating
    files to a preset) wait for each other instead of meeting in the middle of a copy and swap."""
    key = os.path.normcase(str(Path(path).resolve()))
    with _EDIT_LOCKS_LOCK:
        return _EDIT_LOCKS.setdefault(key, threading.Lock())


def edit_data_file(path: Path, change: Callable[["h5py.File"], None], method: str = "in_place",
                   expect: "str | None" = None, progress: "Callable[[float], None] | None" = None, done: str = "") -> None:
    """Change a finished data file: `change(f)` gets it open for writing (h5py).

    `method` is the Settings choice for every edit of a finished data file (ids, Save view,
    labels): "in_place" writes only what changes into the file (about 10 ms at any size; completely or not at
    all: lbd._safe_edit; a change of more than 256 MB is made on a copy),
    "copy_and_swap" writes a complete copy and puts it in the file's place (a power cut leaves the
    old file or the new one, both whole; needs room for the copy; about 1 s per GB, reported to
    `progress` as 0 … 1; a file changed by another program meanwhile is edited once more, then
    refused). `expect`: the version the user saw (versions.content); a
    file changed since is refused. A file being written is refused. `change` never touches measured data:
    what was worked out from it stays valid (versions.data_kept). `done`: the change in words, for one whose replaced
    parts can be brought back (earlier.py); "" for LBD's own (an id, labels, which have their record in the label file).
    """
    path = Path(path)
    if path.is_symlink():
        path = path.resolve()                  # the file it leads to: a copy would take the link's place
    if path.name.lower().endswith(".writing"):
        raise DataEditError(f"{path.name} is being written; it can be changed when it is finished")
    with _edit_lock(path):
        if not done:
            _edit_data_file(path, change, method, expect, progress)
            return
        from . import earlier

        gone: list = []

        def watched(f: "h5py.File") -> None:
            gone.clear()                       # (made again on the file another program changed meanwhile)
            before = earlier.Before(f)
            change(f)
            ident = f.attrs.get("id")
            gone.append((ident.decode() if isinstance(ident, bytes) else ident, before.gone(f)))
        _edit_data_file(path, watched, method, expect, progress)
        for ident, parts in gone:              # (only once it is on the disk)
            earlier.keep(path, ident, done, parts)


def _edit_data_file(path: Path, change: Callable[["h5py.File"], None], method: str, expect: "str | None",
                    progress: "Callable[[float], None] | None") -> None:
    from . import versions

    if method not in EDIT_METHODS:
        raise DataEditError(f"unknown way to edit data files {method!r}; use one of {', '.join(EDIT_METHODS)}")
    if not path.is_file():
        raise FileNotFoundError(f"file not found: {path}")
    put_right(path)                            # (a change that a stopped program left half made)
    if expect is not None and versions.content(path) != expect:
        raise DataEditError(f"{path.name} changed since it was shown; nothing was written. Look at it again "
                            "and repeat if still wanted.")
    read_only = _read_only_words(path, method == "copy_and_swap")
    if read_only:                              # said as read-only, not blamed on another program
        raise DataEditError(read_only)
    too_large = False
    marked = _marked_words(path)
    if marked:                                 # HDF5's mark: lbd's words, naming Repair (plan 24)
        raise DataEditError(marked)
    if method == "in_place":
        stood: "list[str]" = []                # its version before and after, both while it is ours alone: another program's
                                               # change just before or after isn't taken for this one

        def still_as_shown() -> None:          # once the file is ours alone
            stood[:] = [versions.raw(path.stat())]
            if expect is not None and versions.content(path) != expect:
                raise DataEditError(f"{path.name} changed since it was shown; nothing was written. Look at it again "
                                    "and repeat if still wanted.")
        try:
            _while_in_use(lambda: _safe_edit.edit(path, change, locked=still_as_shown, said=undone,
                                                  changed=lambda: stood.append(versions.raw(path.stat()))))
            versions.data_kept(path, *stood)
            return
        except _safe_edit.TooLarge:            # more than memory is for: a copy of the file, below
            too_large = True
        except _safe_edit.Replaced:
            raise DataEditError(CHANGED_MEANWHILE.format(path.name)) from None
        except _safe_edit.NotOpened as e:
            raise DataEditError(f"{lbd.io._why_not_opened(path, e.error)}. Nothing was written.") from None
        except OSError as e:
            if disk_full(e) or isinstance(e, lbd.LBDFileError):      # lbd's words say it
                raise DataEditError(str(e) if isinstance(e, lbd.LBDFileError) else disk_full_words(path, 0)) from None
            raise DataEditError(f"{path.name} couldn't be changed ({e}); it may be open in another program. "
                                "Close it there and try again. Nothing was written.") from None

    size = path.stat().st_size
    free = shutil.disk_usage(path.parent).free
    if free < size + COPY_MARGIN:
        why = (f"this change is too large to make in the file itself ({_safe_edit.MOST // 2**20} MB or more), and a changed copy"
               if too_large else "copy and swap")
        raise DataEditError(
            f"{path.name} wasn't changed: {why} needs room for a copy ({_gb(size + COPY_MARGIN)}), but the disk has {_gb(free)} free. "
            + ("Free some room and try again." if too_large else "Free some room, or choose Settings → Library → Edit data files: in place."))
    # Copy and swap. Just before every try of the swap the original must still be the version that was copied
    # (plan 24 decision 7): a script that changed it meanwhile would lose its change to the rename.
    # Then the copy is dropped and the edit made once more on the new version; if the file changed
    # again, the edit is refused.
    for _ in range(2):
        copied, before = versions.content(path), versions.raw(path.stat())
        if _change_a_copy_and_swap(path, change, size, progress, lambda: versions.content(path) == copied):
            versions.data_kept(path, before, versions.raw(path.stat()))
            return
        size = path.stat().st_size
    raise DataEditError(CHANGED_MEANWHILE.format(path.name))


def _change_a_copy_and_swap(path: Path, change: Callable[["h5py.File"], None], size: int,
                            progress: "Callable[[float], None] | None", unchanged: Callable[[], bool]) -> bool:
    """Copy `path`, `change` the copy, and put it in the file's place if `unchanged()` still holds
    just before; returns False (the copy dropped, nothing written) if not."""
    import h5py
    import lbd

    tmp = _durable.temporary_name(path, secrets.token_hex(3))   # unique: never another's
    try:
        with open(path, "rb") as src, open(tmp, "xb") as out:
            _durable.keep_mode(path, tmp)      # before anything is in it: a private file's copy is private too
            done = 0
            while block := src.read(8 * 2**20):
                out.write(block)
                done += len(block)
                if progress is not None and done < size:
                    progress(done / max(size, 1))
        if progress is not None:
            progress(1.0)                      # (the original is closed: another program may change it now)
        with h5py.File(tmp, "r+") as f:
            change(f)
        lbd.info(tmp)                          # the copy is a readable LBD file before it replaces the original
        try:                                   # the copy forced to the disk, renamed, the folder forced
            if not _durable.replace(tmp, path, changed=lambda: not unchanged()):
                return False
        except lbd.LBDFileError as e:          # read-only, or held by another program: lbd's words
            raise DataEditError(str(e)) from None
        except OSError as e:
            read_only = _read_only_words(path, True)
            raise DataEditError(read_only or f"{path.name} couldn't be replaced by its changed copy ({e}); it may be "
                                "open in another program. Close it there and try again. Nothing was changed.") from None
        return True
    finally:
        if tmp.exists():
            tmp.unlink()


def _marked_words(path: Path) -> "str | None":
    """If a finished file has HDF5's "open for writing" mark, what lbd says about it: another
    program has it open now, or one stopped while changing it (then Repair clears the mark)."""
    from lbd.io import _marked_words as words
    from lbd.writer import marked

    if not marked(path):
        return None
    who = _durable.held_by(path, wait=0)
    if who is not None:
        return f"couldn't write {path.name}: it is open in {who}; close it there and save again."
    return str(words(path))


def _gb(n: int) -> str:
    return f"{n / 2**30:.2f} GB" if n >= 2**30 else f"{n / 2**20:.0f} MB"
