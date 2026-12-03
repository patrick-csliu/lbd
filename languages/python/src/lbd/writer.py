"""Writing while measuring: `lbd.Writer` (spec §7, "Files being written").

The Writer writes `name.lbd.writing` in HDF5's single-writer / multiple-reader (SWMR) mode, so
LBD readers can show the data while it is measured, and holds the **guard**: an exclusive lock on
one byte at offset 2^40 of the file, for as long as it writes. The lock disappears with the
process, so `writing_status` tells "measuring" (held) from "stopped" (a crash or a script that
ended without closing; `recover` turns such a file into an `.lbd` file). At the finish the file
is closed and renamed to `name.lbd`.

Measurements are put in with the same calls as `lbd.Dataset` (`add_axis`, `add_value`, `write`);
`write` only checks and collects, and a background thread writes what was collected every
`flush_every` seconds, forcing it to disk every `force_every` seconds. The same thread keeps the
heartbeat file `name.lbd.live` up to date (live.py): how far the measurement is, for this and
other computers.
"""

from __future__ import annotations

import atexit
import contextlib
import datetime as _dt
import os
import shutil
import struct
import sys
import tempfile
import threading
import time
import weakref
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Union

import h5py
import numpy as np

from .io import (
    THE_COMPUTER,
    YOUR_ACTION,
    YOUR_FILE,
    RESCUE_SUFFIX,
    SUPERBLOCK_SWMR_WRITE,
    SUPERBLOCK_WRITE,
    WRITING_SUFFIX,
    _quiet,
    _load_stopped,
    _read_rescue,
    Axis,
    Dataset,
    Group,
    LBDError,
    LBDFileError,
    Value,
    program_name,
    _chunk_shape,
    _created_text,
    _file_axes,
    _write_point,
    _normalize_dtype,
    _view_json,
    _style_json,
    _check_style_name,
    _check_text,
    _matplotlib_version,
    _version_needed,
    _attr_str,
    _has_labels,
    _raise_version_for_labels,
    _warn,
    _write_meta,
    _rewrite_meta,
    _write_plot,
    clear_superblock_flags,
    load,
    new_uuid7,
    superblock_flags,
)
from . import _crash, _durable, _labels
from .live import Heartbeat, beat_from_elsewhere, live_path

PathLike = Union[str, os.PathLike]

FINISHING_SUFFIX = ".finishing"     # name.lbd.finishing: finish_on_copy's copy (spec §7)
GUARD_OFFSET = 2 ** 40      # the guard's byte: far beyond any data, so no read is ever blocked
FINISH_WAIT = 10.0          # seconds the finish waits for a program holding the file (Windows)

_OWN: Dict[str, "Writer"] = {}      # files written by this process (POSIX locks don't see their own)


# ---- the guard lock --------------------------------------------------------


def _take_guard(path: Path) -> int:
    """Lock the guard byte on a handle of our own; returns it (closing it releases the lock)."""
    fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, GUARD_OFFSET, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.fcntl(fd, _SETLK, _flock(fcntl.F_WRLCK))
    except OSError:
        os.close(fd)
        raise
    return fd


def _guard_held(path: Path) -> bool:
    """Does another process (or a Writer in this one) hold the guard of `path`?"""
    if str(path.resolve()) in _OWN:
        return True
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    except PermissionError:
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        except PermissionError:
            # not even readable: a process still holds it whole (on Windows, a killed writer's
            # for a moment), so it is held, not stopped
            return True
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, GUARD_OFFSET, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            os.lseek(fd, GUARD_OFFSET, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return False
        import fcntl

        answer = fcntl.fcntl(fd, _GETLK, _flock(fcntl.F_WRLCK))
        return _flock_type(answer) != fcntl.F_UNLCK
    finally:
        os.close(fd)


if sys.platform != "win32":
    import fcntl as _fcntl

    # Linux: locks of an open file description (not released when this process closes another
    # handle of the file, e.g. a reader's); other systems: classic POSIX record locks.
    _SETLK = getattr(_fcntl, "F_OFD_SETLK", _fcntl.F_SETLK)
    _GETLK = getattr(_fcntl, "F_OFD_GETLK", _fcntl.F_GETLK)
    _FLOCK = "@hhqqi4x" if sys.platform.startswith("linux") else "@qqihh"

    def _flock(kind: int) -> bytes:
        if sys.platform.startswith("linux"):
            return struct.pack(_FLOCK, kind, os.SEEK_SET, GUARD_OFFSET, 1, 0)
        return struct.pack(_FLOCK, GUARD_OFFSET, 1, 0, kind, os.SEEK_SET)

    def _flock_type(raw: bytes) -> int:
        fields = struct.unpack(_FLOCK, raw)
        return fields[0] if sys.platform.startswith("linux") else fields[3]


def _own_writer(path: Path) -> Optional["Writer"]:
    """The Writer of this process writing `path`, if any."""
    try:
        return _OWN.get(str(Path(path).resolve()))
    except OSError:
        return None


_who_has_open = _durable.who_has_open      # lbd._durable: the viewer asks it too


def _free_name(path: Path) -> Path:
    """`path`, or `name (2).lbd`, `name (3).lbd` … if it is taken."""
    if not path.exists():
        return path
    k = 2
    while True:
        other = path.with_name(f"{path.stem} ({k}){path.suffix}")
        if not other.exists():
            return other
        k += 1


def _writing_path(path: PathLike) -> Path:
    path = Path(path)
    if path.name.lower().endswith(WRITING_SUFFIX):
        return path
    if path.suffix.lower() == ".lbd":
        return path.with_name(path.name + WRITING_SUFFIX)
    raise LBDError(f"{path.name} is not a file being written (name.lbd{WRITING_SUFFIX})", cause=YOUR_ACTION)


# ---- status and recovery ---------------------------------------------------


def writing_status(path: PathLike) -> str:
    """Is a file being written still measuring?

    Parameters
    ----------
    path : str or path-like
        The `name.lbd.writing` file (or `name.lbd`, meaning its `.writing` file).

    Returns
    -------
    str
        `"measuring"`: its writer holds the guard lock; `"stopped"`: it doesn't (it crashed, or
        the script ended or was stopped before finishing) — [`recover`][lbd.recover] makes it an
        `.lbd` file. Only programs on this computer are seen: a file measured on another
        computer and synced here is always `"stopped"`.

    Raises
    ------
    FileNotFoundError
        There is no such `.writing` file.

    Examples
    --------
    >>> lbd.writing_status("rabi.lbd.writing")
    'measuring'
    """
    p = _writing_path(path)
    if not p.exists():
        raise FileNotFoundError(f"no file being written: {p}")
    return "measuring" if _guard_held(p) else "stopped"


def recover(path: PathLike, keep: bool = False) -> Any:
    """Make a stopped `.writing` file into an `.lbd` file with everything it holds; or read
    back a rescue file (`name.lbd.rescue`).

    A rescue file is written by `Dataset.save` when the data can't make a valid file (a value
    whose shape doesn't match its axes): everything given, as it was. `recover` returns it as a
    dict (`title`, `meta`, `labels`, `error`, and `axes` and `values` as `{name: {"data",
    "unit", "label", "axes"}}`), to fix and save as a new dataset.

    A Writer that stopped before finishing (a crash, a script ended without `close`) leaves
    `name.lbd.writing`; this copies what was written into `name.lbd` (or `name (2).lbd` … if
    that is taken), checks the copy, and removes the `.writing` file and its heartbeat
    `name.lbd.live`. Points never measured stay `NaN` (or masked, for integers and booleans).
    The file keeps its id, and its `writer` stays the program that measured (its attribute
    `recovered_by` names this one, spec §1.1).

    A measurement stopped while its Writer finished the file leaves HDF5's "open for writing"
    mark in it, and HDF5 refuses to open it: `recover` clears the mark first (as HDF5's
    `h5clear -s`; in a temporary copy with `keep`), spec §7.

    **Repairing a finished file** (spec §7.1). A program stopped while it changed a finished
    `name.lbd` in place (a label, the saved view, `lbd.open(..., "r+")`) leaves the same mark,
    and every reader refuses the file, saying so; its data is most likely intact. `recover` of
    such a file copies it (`name.lbd.tmp-<pid>` beside it), clears the mark on the copy, checks
    that the copy reads, and puts it in the file's place, forced to the disk. It refuses while a
    program still has the file open, and when the file changed during the repair (nothing is
    replaced then). A file made by `Dataset.save` is never marked (HDF5's earliest format).

    Parameters
    ----------
    path : str or path-like
        The `name.lbd.writing` file; or a finished `name.lbd` with HDF5's mark, to repair it
        (a `name.lbd` without the mark means its `.writing` file, if there is one).
    keep : bool, optional
        Make a copy, `name (recovered).lbd`, and leave the `.writing` and `.live` files as they
        are. For a file measured on another computer and synced here: whether it still
        measures there can't be known here, and removing it would travel back through the sync.
        Without it, `recover` does the same, with a warning, when the heartbeat names another
        computer, or none, or can't be read (`lbd.live.beat_from_elsewhere`; never judged by the
        heartbeat file's time, spec §7). For a finished file: the
        repaired copy is `name (repaired).lbd`, and the file is left as it is.

    Returns
    -------
    pathlib.Path
        The `.lbd` file made (for a repair in place: `path`).

    Raises
    ------
    LBDError
        Its writer is still measuring; nothing was measured yet (a growing axis without a
        point: the file can be deleted); HDF5 had written only part of the file when its
        program stopped, so it can't be read back (the file is kept as it was); a finished
        file without the mark (nothing to repair).
    LBDFileError
        Not enough room beside the file for a whole copy ("recovering … needs room for a whole
        copy (…); the disk has … free.", checked before anything is written); the copy couldn't
        be saved (as `Dataset.save`); repair refused: a program has the file open ("… is open in <program>; close it there,
        then repair it."), or it changed during the repair ("… changed while it was repaired;
        nothing was replaced. Try again.").
    FileNotFoundError
        There is no such file.

    Warns
    -----
    LBDWarning
        The measurement may still run on another computer: a copy was made instead.

    Examples
    --------
    >>> lbd.recover("rabi.lbd.writing")
    WindowsPath('rabi.lbd')
    """
    if str(path).lower().endswith(RESCUE_SUFFIX):
        return _read_rescue(Path(path))
    finished = Path(path)
    if finished.suffix.lower() == ".lbd" and finished.is_file() and (
            marked(finished) or not finished.with_name(finished.name + WRITING_SUFFIX).exists()):
        return _repair(finished, keep)

    from .io import LBDWarning

    src = _writing_path(path)
    if src.exists():
        _durable.room_for_copy(src, "recovering")      # before anything is written
    if writing_status(src) == "measuring":
        raise LBDError(f"{src.name} is still being written (its writer holds it); recover it only after "
                       "the measurement stopped", cause=YOUR_ACTION)
    beat = beat_from_elsewhere(src)
    if beat is not None and not keep:          # it may still be measured there: keep both (rule 4)
        _warn(f"{src.name} may still be measured on {beat['computer']} (its heartbeat {live_path(src).name} says "
              "so), so it is left as it is and a copy is made; removing it would travel back through the sync. "
              f"Recover it again on {beat['computer']} once that measurement has stopped, or remove it by hand once "
              "you know it stopped", cause=YOUR_ACTION)
        keep = True
    with contextlib.ExitStack() as stack:
        readable, mark = _repaired(src, keep, stack)
        if mark is None:
            with _quiet(LBDWarning, ".*still being written"):
                d = load(readable)
        else:
            try:
                d = _load_stopped(readable)
            except Exception as e:             # noqa: BLE001 - said below, with the file kept as it was
                if readable == src:              # as it was: readers refuse it at once, saying why
                    with open(src, "r+b") as fh:
                        fh.write(mark)
                if not live_path(src).exists():      # the heartbeat comes with the first write
                    raise LBDError(
                        f"{src.name}: its program stopped while the file was being made, before anything was "
                        f"measured into it, and HDF5 had written only part of it (HDF5: {e.__cause__ or e}). There "
                        "is nothing to recover; the file can be deleted", cause=YOUR_FILE, rule="7") from e
                raise LBDError(
                    f"{src.name} was being finished when its program stopped, and HDF5 had written only part of "
                    f"the file's description then, so it can't be read back (HDF5: {e.__cause__ or e}). The file is "
                    "kept as it is; a copy or backup of the folder may hold it whole", cause=YOUR_FILE, rule="7") from e
    _crash.point("recover.copied")
    empty = [a.name for a in d.axes.values() if a.group is None and len(a.data) == 0]
    if empty:
        raise LBDError(f"{src.name}: nothing was measured yet ({', '.join(repr(a) for a in empty)} has no points), "
                       "so there is nothing to recover. The file can be deleted", cause=YOUR_FILE, rule="7")
    name = src.with_name(src.name[: -len(WRITING_SUFFIX)])
    target = _free_name(name.with_name(f"{name.stem} (recovered){name.suffix}") if keep else name)
    d.path = target                          # the same measurement: keep its id
    d._recovering = True                     # `writer` stays the program that measured (F-1224)
    try:
        d.save(target)
    finally:
        d._recovering = False
    check = load(target)
    if check.id != d.id or {k: v.shape for k, v in check.values.items()} != {k: v.shape for k, v in d.values.items()}:
        raise LBDError(f"recovering {src.name}: the copy {target.name} doesn't match; {src.name} is kept", cause=THE_COMPUTER)
    _crash.point("recover.saved")
    if not keep:
        _remove(src)
        beat = live_path(src)
        if beat.exists():
            _remove(beat)
    return target


def marked(path: PathLike) -> bool:
    """Does HDF5's "open for writing" mark make HDF5 refuse this finished file (spec §7.1)? Its
    superblock (version 2 or 3) has a write flag set: a program has it open to write, or one
    stopped while it had."""
    flags = superblock_flags(path)
    return flags is not None and bool(flags & (SUPERBLOCK_WRITE | SUPERBLOCK_SWMR_WRITE))


def _repair(path: Path, keep: bool) -> Path:
    """Repair a finished file left with HDF5's mark (spec §7.1): a copy beside it, the mark
    cleared on the copy, the copy read back, then put in the file's place (`keep`: beside it)."""

    from .io import LBDFileError, LBDWarning, info

    _refuse_held(path)                       # first: a program holding it may keep others from reading it
    if not marked(path):
        raise LBDError(f'{path.name} has no HDF5 "open for writing" mark: HDF5 opens it as it is, so there is '
                       "nothing to repair", cause=YOUR_ACTION)
    _durable.room_for_copy(path, "recovering")
    before = _version(path)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    try:
        shutil.copyfile(path, tmp)
        _crash.point("repair.copied")
        clear_superblock_flags(tmp)
        _crash.point("repair.cleared")
        try:
            with _quiet(LBDWarning):      # only "does it read": its warnings come when it is read
                info(tmp)
                with h5py.File(tmp, "r") as f:   # every object's header, not only the description's
                    f.visititems(lambda name, obj: None)
        except Exception as e:                   # noqa: BLE001 - said below, with the file kept as it was
            raise LBDError(
                f"{path.name} was being changed when its program stopped, and HDF5 had written only part of it "
                f"then, so it can't be read back even without the mark ({e}). The file is kept as it is; a copy "
                "or backup of it may hold it whole", cause=YOUR_FILE, rule="7") from e
        _refuse_held(path)
        if _version(path) != before:
            raise LBDFileError(f"{path.name} changed while it was repaired; nothing was replaced. Try again.", cause=THE_COMPUTER)
        target = _free_name(path.with_name(f"{path.stem} (repaired){path.suffix}")) if keep else path
        _durable.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()
    return target


def _refuse_held(path: Path) -> None:
    from .io import LBDFileError

    who = _durable.held_by(path)
    if who is not None:
        raise LBDFileError(f"{path.name} is open in {who}; close it there, then repair it.", cause=THE_COMPUTER)


def _version(path: Path) -> tuple:
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def _repaired(src: Path, keep: bool, stack: contextlib.ExitStack) -> tuple:
    """(`src` made readable, the superblock's bytes before the repair or None). A measurement
    stopped while its writer finished it leaves HDF5's "open for writing" mark in the
    superblock (spec §7), and HDF5 then refuses the file. The mark is cleared (as `h5clear -s`):
    in `src` itself when it is removed afterwards, else (`keep`) in a temporary copy, so the file
    kept is never changed."""
    flags = superblock_flags(src)
    if flags is None or not flags & SUPERBLOCK_WRITE or flags & SUPERBLOCK_SWMR_WRITE:
        return src, None                     # readable as it is (a SWMR writer's mark is fine)
    with open(src, "rb") as fh:
        mark = fh.read(64)
    if not keep:
        clear_superblock_flags(src)
        return src, mark
    folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="lbd-recover-")))
    copy = folder / src.name
    shutil.copyfile(src, copy)
    clear_superblock_flags(copy)
    return copy, mark


def _remove(path: Path) -> None:
    deadline = time.monotonic() + FINISH_WAIT
    while True:
        try:
            path.unlink()
            return
        except PermissionError as e:
            if time.monotonic() > deadline:
                who = _who_has_open(path)
                raise PermissionError(f"can't remove {path}: {who or 'another program'} keeps it open") from e
            time.sleep(0.1)


# ---- the Writer --------------------------------------------------------------


class Writer:
    """Write a file while measuring: readers see the data as it comes, and a crash loses at
    most the last moments.

    Build it like an [`lbd.Dataset`][lbd.Dataset] (`add_axis`, `add_value` without data,
    `meta`), then [`write`][lbd.Writer.write] each point, trace or map as it is measured. It
    writes `name.lbd.writing`; at the finish (`close`, or leaving the `with` block) the file
    becomes `name.lbd`. Saving a whole dataset at the end with `Dataset.save` stays the simple
    way when nobody needs to look while it is measured.

    Parameters
    ----------
    path : str or path-like
        The finished file's name, ending in `.lbd`. With `mode="x"`, neither it nor
        `path.writing` may exist.
    mode : {"x", "w"}, optional
        As Python's `open`: `"x"` (the default) refuses a file that exists; `"w"` replaces it:
        a stopped `path.writing` (and its heartbeat) is removed when the measurement starts, and
        `path` is replaced when the new measurement finishes (until then it stays as it was).
        A `.writing` file being measured now here, or whose heartbeat names another computer
        (or none, or can't be read: it may be measured there), is never replaced.
    title, description : str, optional
        As for `Dataset`; may be changed until the finish.
    created : str or datetime, optional
        When the measurement started; default: the first `write`.
    flush_every : float, optional
        Seconds between writes to the file (readers see new data this often). Default 0.5.
    force_every : float, optional
        Seconds between forcing the written data to the disk (for a power cut). Default 2.
    finish_on_copy : bool, optional
        What was set or changed after the first `write` (an end temperature, a note, labels
        while measuring) is written when the measurement finishes, outside SWMR. HDF5 has no
        journal: a kill in the moment of that rewrite (about 0.2 s) can leave a file no program
        reads. With `True`, the finish does it on a copy, `name.lbd.finishing`, checks that the
        copy reads, forces it to the disk and renames it: a kill at any moment leaves a readable
        file (the `.writing` file, which `lbd.recover` makes an `.lbd` file, or the finished
        one). It costs one copy of the file (about 1 s per GB on a local disk, more on a network
        drive) and room for it (refused, with the numbers, when there isn't). Default `False`.
        When nothing was set or changed after the first `write`, the finish rewrites nothing,
        with or without it.

    Attributes
    ----------
    path : pathlib.Path
        The finished file's name.
    writing_path : pathlib.Path
        The file while written: `path` + `.writing`.
    title, description, meta, plot, style, style_name
        As for `Dataset`. Given before the first `write`, they are in the file from the start;
        set or changed later, they are written at the finish (see `finish_on_copy`).

    Raises
    ------
    LBDError
        `path` doesn't end in `.lbd`; an unknown `mode`; with `"w"`, `path.writing` is being
        measured now.
    LBDFileError
        `path`'s folder doesn't exist, or with `"w"` `path` is read-only (both said before the
        measurement, also a `FileNotFoundError` for the folder); the `.writing` file
        can't be made or written: the disk is full, the folder is read-only (the README's
        words, also from `write`, `flush` and `close`).
    FileExistsError
        With `mode="x"`: `path` or its `.writing` file exists.

    Warns
    -----
    LBDWarning
        The folder is on a network share (any system: a mapped drive or a server's share, an
        NFS or SMB mount, …): measuring there is not tested and a dropped connection can damage
        the file.

    Examples
    --------
    >>> with lbd.Writer("sweep.lbd", title="Resonator power sweep") as w:
    ...     w.add_axis("power", p, unit="dBm")
    ...     w.add_axis("freq", f, unit="Hz")
    ...     w.add_value("S21", axes=["power", "freq"], dtype="complex128")
    ...     for i in range(len(p)):
    ...         w.write(power=i, S21=vna.trace(p[i]))
    """

    def __init__(self, path: PathLike, title: str = "", description: str = "", created: Any = None,
                 flush_every: float = 0.5, force_every: float = 2.0, mode: str = "x", finish_on_copy: bool = False):
        path = Path(path)
        if not isinstance(finish_on_copy, bool):
            raise TypeError(f"finish_on_copy must be True or False, not {finish_on_copy!r}")
        self.finish_on_copy = finish_on_copy
        if path.suffix.lower() != ".lbd":
            raise LBDError(f"{path.name}: lbd.Writer writes .lbd files; give a name ending in .lbd", cause=YOUR_ACTION)
        if mode not in ("x", "w"):
            raise LBDError(f"mode must be 'x' (refuse a file that exists, the default) or 'w' (replace it), "
                           f"not {mode!r}", cause=YOUR_ACTION)
        self.path = path
        self.writing_path = path.with_name(path.name + WRITING_SUFFIX)
        self.mode = mode
        if mode == "x":
            for p in (path, self.writing_path):
                if p.exists():
                    raise FileExistsError(f"{p} exists; lbd.Writer doesn't replace a file unless asked: choose "
                                          'another name, or use mode="w" to replace it')
        else:
            self._check_replaceable()
        why = _durable.cant_write(path)              # a missing folder, a read-only file: before the measurement
        if why is not None:
            raise why
        if not (flush_every > 0 and force_every > 0):
            raise LBDError("flush_every and force_every must be positive numbers of seconds", cause=YOUR_ACTION)
        folder = path.parent if path.parent.exists() else Path.cwd()
        if _durable.on_network_share(folder):
            _warn(f"{folder} is on a network share: measuring there is not tested and a dropped connection can "
                  "damage the file; measure into a local folder and copy it afterwards.", cause=THE_COMPUTER)
        self._d = Dataset(title, description, created)
        self._d._placeholders = set()
        self.flush_every = float(flush_every)
        self.force_every = float(force_every)
        self._file: Optional[h5py.File] = None
        self._guard: Optional[int] = None
        self._pending: List[tuple] = []
        self._lock = threading.Lock()        # guards _pending
        self._io = threading.Lock()          # one user of the HDF5 file at a time
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None
        self._last_force = 0.0
        self._beat: Optional[Heartbeat] = None   # name.lbd.live, from the start
        self._state = "new"                  # new → writing → finished | stopped
        self._at_start: Any = None           # what was in the file at the start (`_described`)

    # ---- description, as Dataset ---------------------------------------

    title = property(lambda self: self._d.title, lambda self, v: setattr(self._d, "title", v))
    description = property(lambda self: self._d.description, lambda self, v: setattr(self._d, "description", v))
    meta = property(lambda self: self._d.meta, lambda self, v: setattr(self._d, "meta", v))
    plot = property(lambda self: self._d.plot, lambda self, v: setattr(self._d, "plot", v))
    style = property(lambda self: self._d.style, lambda self, v: setattr(self._d, "style", v))
    style_name = property(lambda self: self._d.style_name, lambda self, v: setattr(self._d, "style_name", v))
    style_base = property(lambda self: self._d.style_base, lambda self, v: setattr(self._d, "style_base", v))

    def set_style(self, style: Any) -> None:
        """The style of this file's figures, saved whole when the file finishes; as
        [`Dataset.set_style`][lbd.Dataset.set_style]."""
        self._d.set_style(style)
    labels = property(lambda self: self._d.labels, lambda self, v: setattr(self._d, "labels", v),
                      doc="The file's labels, as `Dataset.labels`. Set before the first write, they are in the "
                          "file from the start; set later, they are written when it finishes.")

    def add_tags(self, *tags: str) -> None:
        """Add tags to the file's labels, as `Dataset.add_tags`."""
        self._d.add_tags(*tags)

    @property
    def axes(self) -> Dict[str, Axis]:
        return self._d.axes

    @property
    def values(self) -> Dict[str, Value]:
        return self._d.values

    @property
    def id(self) -> Optional[str]:
        """The measurement's id, given when the file is created (the first `write`)."""
        return self._d.id

    @property
    def groups(self) -> Dict[str, Group]:
        return self._d.groups

    def add_group(self, name: str) -> Group:
        """As [`Dataset.add_group`][lbd.Dataset.add_group]; before the first `write`. Its points
        are written into the file as `write` adds them."""
        self._before_start("add_group")
        return self._d.add_group(name)

    def add_axis(self, name: str, data: Any = None, unit: str = "", label: Optional[str] = None,
                 elements: Optional[Sequence[str]] = None, grows: bool = False,
                 group: Optional[str] = None) -> Axis:
        """As [`Dataset.add_axis`][lbd.Dataset.add_axis]; before the first `write`."""
        self._before_start("add_axis")
        return self._d.add_axis(name, data, unit=unit, label=label, elements=elements, grows=grows, group=group)

    def add_value(self, name: str, data: Any = None, axes: Union[str, Sequence[str], None] = None,
                  unit: str = "", label: Optional[str] = None, dtype: str = "auto",
                  shape: Optional[Sequence[int]] = None, elements: Optional[Sequence[Any]] = None,
                  point_labels: Optional[Sequence[Optional[str]]] = None,
                  categories: Optional[Sequence[str]] = None) -> Value:
        """As [`Dataset.add_value`][lbd.Dataset.add_value]; before the first `write`. Without
        data the value is filled by `write`; with data it is written whole at the start."""
        self._before_start("add_value")
        return self._d.add_value(name, data, axes=axes, unit=unit, label=label, dtype=dtype,
                                 shape=shape, elements=elements, point_labels=point_labels,
                                 categories=categories)

    def _check_replaceable(self) -> None:
        """mode="w": a `.writing` file may be replaced only when its measurement stopped."""
        p = self.writing_path
        if not p.exists():
            return
        if writing_status(p) == "measuring":
            raise LBDError(f"{p.name} is being measured now on this computer (its writer holds it); "
                           'mode="w" never replaces a measurement that runs. Choose another name, or stop it first', cause=YOUR_ACTION)
        beat = beat_from_elsewhere(p)
        if beat is not None:
            who = beat["computer"]
            raise LBDError(f"{p.name} may be measured now on {who}; it is never replaced from here. Remove it on "
                           f"{who}, or by hand once you know it stopped.", cause=YOUR_ACTION)

    def _before_start(self, what: str) -> None:
        if self._state != "new":
            raise LBDError(f"{what}: give every axis and value before the first write "
                           "(a file being written can't get new ones)", cause=YOUR_ACTION)

    # ---- writing --------------------------------------------------------

    def start(self) -> None:
        """Create the `.writing` file now (the first `write` does it otherwise)."""
        if self._state != "new":
            return
        d = self._d
        if not d.values:
            raise LBDError("add at least one value before writing", cause=YOUR_ACTION)
        d._check_complete(live=True)
        if d.created is None:
            d.created = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
        d.new_id()
        d.writer = program_name()
        description = self._finished_description()     # bad metadata or view: refused before the file is made
        if self.mode == "w" and self.writing_path.exists():
            self._check_replaceable()
            _remove(self.writing_path)               # a stopped measurement, replaced as asked
            beat = live_path(self.writing_path)
            if beat.exists():
                _remove(beat)
        try:
            # the HDF5 1.10 format (SWMR needs it): readable by every HDF5 since, unlike "latest";
            # HDF5's own locking off: the guard locks it
            f = h5py.File(self.writing_path, "w-", libver=("v110", "v110"), locking=False)
        except FileExistsError:
            raise FileExistsError(f"{self.writing_path} exists (made meanwhile by another program); "
                                  "lbd.Writer doesn't replace it") from None
        except OSError as e:                     # a full disk, a read-only folder: in words
            why = _durable.cant_write(self.writing_path, _needed_bytes(d), e)
            if why is None:
                raise
            raise why from e
        try:
            self._guard = _take_guard(self.writing_path)   # at once: from now on it reads "measuring"
            self._create(f, description)
            self._at_start = self._described(description)
            _crash.point("writer.started", f)
            f.swmr_mode = True
        except BaseException:
            f.close()
            if self._guard is not None:
                os.close(self._guard)
                self._guard = None
            self.writing_path.unlink()
            raise
        self._file = f
        self._beat = Heartbeat(self.writing_path, d, d.writer)
        self._state = "writing"
        _OWN[str(self.writing_path.resolve())] = self
        _open_writers.add(self)
        self._last_force = time.monotonic()
        self._thread = threading.Thread(target=self._run, name=f"lbd.Writer {self.path.name}", daemon=True)
        self._thread.start()

    def _create(self, f: h5py.File, description: tuple) -> None:
        d = self._d
        f.attrs["lbd_format"] = "LBD"
        d.lbd_version = _version_needed(d)
        f.attrs["lbd_version"] = d.lbd_version
        f.attrs["title"] = d.title
        f.attrs["description"] = d.description
        f.attrs["created"] = _created_text(d.created)
        f.attrs["writer"] = d.writer
        f.attrs["id"] = d.id
        g_axes = f.create_group("axes")
        for a in _file_axes(d):
            if a.grows:
                ds = g_axes.create_dataset(a.name, shape=(0,), maxshape=(None,), dtype="f8", chunks=(1024,))
            else:
                ds = g_axes.create_dataset(a.name, data=_normalize_dtype(np.asarray(a.data), a.name))
            ds.attrs["unit"] = a.unit
            ds.attrs["label"] = a.label
            if a.elements is not None:
                ds.attrs.create("elements", np.array(a.elements, dtype=object), dtype=h5py.string_dtype("utf-8"))
        for g in d.groups.values():                 # each level grows as write adds points
            gg = g_axes.create_group(g.name)
            gg.attrs["order"] = ",".join(g.order)
            for k, name in enumerate(g.order):
                ds = gg.create_dataset(name, shape=(0,), maxshape=(None,), dtype="f8",
                                       chunks=_chunks((0,), 8, grows=(0,)))
                ds.attrs["unit"] = d.axes[name].unit
                ds.attrs["label"] = d.axes[name].label
                if k:
                    gg.create_dataset(name + "._parent", shape=(0,), maxshape=(None,), dtype="i8",
                                      chunks=_chunks((0,), 8, grows=(0,)))
        g_values = f.create_group("values")
        g_measured = None
        for v in d.values.values():
            grows = _growing_dims(d, v)
            is_bool = v.dtype == "bool"
            store = "uint8" if is_bool else v.dtype
            placeholder = v.name in d._placeholders
            fill = complex(np.nan, np.nan) if store.startswith("complex") else np.nan if store.startswith("float") else 0
            chunks = _chunks(v.data.shape, np.dtype(store).itemsize, len(v.point_shape), grows)
            maxshape = tuple(None if i in grows else n for i, n in enumerate(v.data.shape))
            if grows:
                ds = g_values.create_dataset(v.name, shape=v.data.shape, maxshape=maxshape,
                                             dtype=store, fillvalue=fill, chunks=chunks)
            elif placeholder:
                ds = g_values.create_dataset(v.name, shape=v.data.shape, dtype=store, fillvalue=fill,
                                             chunks=chunks)
            else:
                data = _normalize_dtype(np.asarray(v.data), v.name)
                ds = g_values.create_dataset(v.name, data=data.astype(np.uint8) if is_bool else data)
            ds.attrs["unit"] = v.unit
            ds.attrs["label"] = v.label
            ds.attrs["axes"] = ",".join(v.axes)
            _write_point(ds, v)
            if is_bool:
                ds.attrs["lbd_bool"] = np.int64(1)
            if v.measured is not None and placeholder:
                g_measured = g_measured or f.create_group("measured")
                mask_chunks = _chunks(v.data.shape, 1, len(v.point_shape), grows)
                if grows:
                    g_measured.create_dataset(v.name, shape=v.data.shape, maxshape=maxshape,
                                              dtype="u1", fillvalue=0, chunks=mask_chunks)
                else:
                    g_measured.create_dataset(v.name, shape=v.data.shape, dtype="u1", fillvalue=0,
                                              chunks=mask_chunks)
            elif v.measured is not None:
                v.measured = None                # given whole: everything measured
        _write_meta(f, d.meta, "meta")
        _labels.write(f, d.labels)
        plot_json, style_json, style_name = description
        base_json = None if d.style_base is None else _style_json(d.style_base, "style_base")
        viewed = any(x is not None for x in (plot_json, style_json, style_name, base_json))
        _write_plot(f, plot_json, style_json, style_name, base_json, _matplotlib_version() if viewed else None,
                    d._plot_extras)

    def write(self, names: Optional[Mapping[str, Any]] = None, *, parent: Any = None, **more: Any) -> Any:
        """Put measured data in its place: as [`Dataset.write`][lbd.Dataset.write], with the
        same return value (the index of a group's point, for `parent=`).

        It returns at once: the data is written to the file by a background thread within
        `flush_every` seconds (or at [`flush`][lbd.Writer.flush] / the finish).

        Raises
        ------
        LBDError
            As `Dataset.write`; also when writing to the file failed earlier (e.g. the disk is
            full: what was written before stays in the `.writing` file), or after the finish.
        """
        self._raise_error()
        if self._state == "new":
            self.start()
        if self._state != "writing":
            raise LBDError(f"{self.path.name}: the Writer is closed; nothing more can be written", cause=YOUR_ACTION)
        plan = self._d._plan_write(names, more, parent)
        items: List[tuple] = []
        if plan["grow"] is not None:
            g, coords = plan["grow"]
            ax = self._d.axes[g]
            ax.data = np.concatenate([ax.data, np.atleast_1d(coords).astype(float)])
            items.append(("grow", g, np.atleast_1d(coords).astype(float), len(ax.data)))
        self._d._grow_levels(plan)                      # the points in memory (lookups), at once
        for a, coords, parents in plan["levels"]:
            items.append(("level", a, coords.astype(float), parents, len(self._d.axes[a].data)))
        for name, index, arr in plan["puts"]:
            store = "uint8" if self._d.values[name].dtype == "bool" else self._d.values[name].dtype
            items.append(("put", name, index, np.array(arr, dtype=store)))   # a copy: the caller may reuse its buffer
        with self._lock:
            self._pending.extend(items)
            self._beat.record(plan["puts"])
        self._beat_now()                    # the first at once, then when due (the thread does the rest)
        return plan["result"]

    def flush(self) -> None:
        """Write everything collected so far to the file now (readers see it)."""
        self._raise_error()
        if self._state == "writing":
            self._write_pending()
            self._raise_error()

    @contextlib.contextmanager
    def _reading(self) -> Iterator[Optional[h5py.File]]:
        """The open file, with everything written so far, for `lbd.load` in this process."""
        self._write_pending()
        with self._io:
            yield self._file

    def _run(self) -> None:
        while not self._stop.wait(self.flush_every):
            self._write_pending()
            if self._error is not None:
                return
            self._beat_now()

    def _beat_now(self, force: bool = False) -> None:
        """Rewrite the heartbeat file when it is due (live.py)."""
        beat = self._beat
        if beat is None or not (force or beat.due()):
            return
        with self._lock:
            content = beat.content()
        beat.write(content)

    def _write_pending(self) -> None:
        with self._io:
            if self._file is None or self._error is not None:
                return
            with self._lock:
                items, self._pending = self._pending, []
            try:
                if items:
                    marks = self._apply(items)
                    self._file.flush()
                    if marks:                   # after the data is in the file: a mask never says
                        for name, index in marks:    # "measured" for a point a crash left unwritten
                            self._file["measured"][name][index] = 1
                        self._file.flush()
                if time.monotonic() - self._last_force >= self.force_every and self._guard is not None:
                    os.fsync(self._guard)
                    self._last_force = time.monotonic()
            except BaseException as e:      # raised in the user's thread at the next call
                self._error = e

    def _apply(self, items: List[tuple]) -> List[tuple]:
        """Write the collected items; returns the (value, index) whose measured mask is set
        once they are flushed."""
        f = self._file
        d = self._d
        marks: List[tuple] = []
        for item in items:
            if item[0] in ("grow", "level"):
                g, coords, n = item[1], item[2], item[-1]
                for v in d.values.values():           # values first: readers cut to the shortest
                    for pos, dim in enumerate(v.dims):
                        if dim[-1] == g:
                            f["values"][v.name].resize(n, axis=pos)
                            if "measured" in f and v.name in f["measured"]:
                                f["measured"][v.name].resize(n, axis=pos)
                ax = d.axes[g]
                where = f["axes"] if ax.group is None else f["axes"][ax.group]
                if item[0] == "level" and item[3] is not None:
                    par = where[g + "._parent"]
                    par.resize(n, axis=0)
                    par[n - coords.size:] = item[3]
                ds = where[g]
                ds.resize(n, axis=0)
                ds[n - coords.size:] = coords
            else:
                _, name, index, arr = item
                ds = f["values"][name]
                ds[index] = arr
                if "measured" in f and name in f["measured"]:
                    marks.append((name, index))
        return marks

    def _raise_error(self) -> None:
        if self._error is not None:
            e = self._error
            then = (f"What was written before is in {self.writing_path}; lbd.recover makes it an .lbd file once this "
                    "Writer is closed")
            why = _durable.cant_write(self.writing_path, 0, e) if isinstance(e, OSError) else None
            if why is not None:                  # a full disk, a read-only folder: in words
                raise LBDFileError(f"{why} {then}", cause=THE_COMPUTER) from e
            raise LBDError(f"writing {self.writing_path.name} failed: {e}. {then}", cause=THE_COMPUTER) from e

    # ---- the finish ---------------------------------------------------

    def close(self, stopped: bool = False) -> Path:
        """Finish: write what is left, close the file and rename it to `path`.

        Parameters
        ----------
        stopped : bool, optional
            The measurement was stopped on purpose before every point was measured: the file
            is finished the same way (the points not measured stay `NaN`, or masked), without
            the warning that an integer or boolean value was not measured everywhere.

        Returns
        -------
        pathlib.Path
            The finished file: `path`, or `name (2).lbd` if `path` was made meanwhile (with a
            warning).

        Raises
        ------
        LBDError
            Writing to the file failed (what was written is in the `.writing` file).
        PermissionError
            Another program kept the file open for 10 s, so it couldn't be renamed: the message
            names the program; the complete file is the `.writing` file (`lbd.recover`).
        """
        if self._state == "new":
            self.start()
        if self._state == "stopped":
            raise LBDError(f"{self.writing_path.name}: this Writer stopped before the measurement was finished; "
                           f"what was measured is in {self.writing_path}: lbd.recover({str(self.writing_path)!r}) "
                           "makes it an .lbd file", cause=YOUR_ACTION)
        if self._state != "writing":
            return self.path
        description = self._finished_description()      # bad metadata: still writing, nothing lost
        changed = self._described(description) != self._at_start
        self._end_thread()
        self._write_pending()
        if self._error is not None:
            self._abandon()
            self._raise_error()
        self._file.close()
        self._file = None
        source = self.writing_path
        try:
            if not changed:                  # everything is in the file already: no rewrite, no window
                missing = self._not_measured_everywhere()
            elif self.finish_on_copy:
                source = self.path.with_name(self.path.name + FINISHING_SUFFIX)
                missing = self._finish_copy(source, description)
            else:
                missing = self._finish_description(self.writing_path, *description)
        except BaseException:
            self._release()
            self._state = "stopped"
            raise
        if source == self.writing_path:
            self._release()
        if missing and not stopped:
            _warn(f"{self.path.name}: {', '.join(missing)} not measured everywhere; the points not measured are "
                  "marked in the file (close(stopped=True) says the measurement was stopped on purpose)", cause=YOUR_ACTION)
        target = self.path if self.mode == "w" else _free_name(self.path)
        if target != self.path:
            _warn(f"{self.path.name} was made by someone else while measuring; the measurement is saved as "
                  f"{target.name}", cause=THE_COMPUTER)
        _durable.force(source)                      # on the disk before its new name is (spec §7.1)
        deadline = time.monotonic() + FINISH_WAIT
        while True:
            try:
                (os.replace if self.mode == "w" else os.rename)(source, target)
                break
            except PermissionError as e:
                if time.monotonic() > deadline:
                    who = _who_has_open(source)
                    self._release()
                    self._state = "stopped"          # complete, but not renamed: lbd.recover finishes it
                    copy = (f"; the finished copy is {source.name}" if source != self.writing_path else "")
                    raise _durable.FileHeld(
                        f"the measurement is complete, but {who or 'another program'} kept {source.name} "
                        f"open for {FINISH_WAIT:g} s, so it couldn't be renamed to {target.name}{copy}. Close it there, "
                        f"then rename it yourself or use lbd.recover({str(self.writing_path)!r})") from e
                time.sleep(0.1)
        _durable.force_folder(target.parent)
        _crash.point("writer.finish.renamed")
        if source != self.writing_path:              # finished on a copy: the measured file isn't needed now
            self._release()
            _remove(self.writing_path)
        self._state = "finished"
        self.path = target
        if self._beat is not None:
            self._beat.remove()
        return target

    def _described(self, description: tuple) -> Any:
        """What the finish would write (description, metadata, saved view, labels), to compare
        with what was in the file at the start: None when it can't be compared (then it is
        written, as if changed)."""
        import pickle

        d = self._d
        labels = d.labels.as_dict()
        try:
            return (d.title, d.description, description,
                    None if d.style_base is None else _style_json(d.style_base, "style_base"),
                    pickle.dumps(dict(d.meta)), pickle.dumps(dict(d._plot_extras)),
                    tuple((k, tuple(sorted(v)) if isinstance(v, list) else v) for k, v in sorted(labels.items())),
                    getattr(d.labels, "written", None))
        except Exception:                            # noqa: BLE001 - not comparable: rewritten
            return object()

    def _not_measured_everywhere(self) -> List[str]:
        """The values whose `measured` mask isn't complete, read from the closed file."""
        with h5py.File(self.writing_path, "r", locking=False) as f:
            masks = f.get("measured")
            if not isinstance(masks, h5py.Group):
                return []
            return [name for name in masks if not np.all(masks[name][()])]

    def _finish_copy(self, copy: Path, description: tuple) -> List[str]:
        """finish_on_copy: the `.writing` file copied to `copy`, the copy finished and checked;
        the `.writing` file is never changed (spec §7, "Finishing on a copy")."""

        from .io import LBDWarning, info

        need = self.writing_path.stat().st_size
        free = shutil.disk_usage(self.writing_path.absolute().parent).free
        if free < need:
            raise LBDFileError(
                f"{self.path.name} couldn't be finished on a copy: it needs {_durable.bytes_text(need)}, the disk has "
                f"{_durable.bytes_text(free)} free. Free some room, or finish without finish_on_copy. The "
                f"measurement is in {self.writing_path.name}: lbd.recover({str(self.writing_path)!r}) makes it an "
                ".lbd file", cause=THE_COMPUTER)
        try:
            shutil.copyfile(self.writing_path, copy)
            _crash.point("writer.finish.copied")
            missing = self._finish_description(copy, *description)
            with _quiet(LBDWarning):          # only "does it read": its warnings come when it is read
                info(copy)
        except BaseException:
            if copy.exists():
                copy.unlink()
            raise
        return missing

    def _finished_description(self) -> tuple:
        """The saved view as text, after checking it and the metadata (raises if they can't be
        stored)."""
        d = self._d
        _check_text(d.title, "title")
        _check_text(d.description, "description")
        with h5py.File(f"lbd-meta-check-{id(self)}", "w", driver="core", backing_store=False) as scratch:
            _write_meta(scratch, d.meta, "meta")
        return (_view_json(d),
                None if d.style is None else _style_json(d.style, "style"),
                None if d.style_name is None else _check_style_name(d.style_name))

    def _finish_description(self, where: Path, plot_json: Optional[str], style_json: Optional[str],
                            style_name: Optional[str]) -> List[str]:
        """What SWMR can't change while writing, set or changed after the start: the
        description, metadata, saved view, labels; and the masks of values measured completely
        removed. In `where`: the `.writing` file, or its copy. Returns the values not measured
        everywhere."""
        d = self._d
        missing: List[str] = []
        base_json = None if d.style_base is None else _style_json(d.style_base, "style_base")
        viewed = any(x is not None for x in (plot_json, style_json, style_name, base_json))
        with h5py.File(where, "r+", locking=False) as f:
            _crash.point("writer.finish.reopened")
            f.attrs["title"] = d.title
            f.attrs["description"] = d.description
            _rewrite_meta(f, d.meta)
            _write_plot(f, plot_json, style_json, style_name, base_json, _matplotlib_version() if viewed else None,
                        d._plot_extras)
            if _has_labels(d.labels):          # labels set while measuring: written with their own time
                _raise_version_for_labels(f, where)
                d.lbd_version = _attr_str(f, "lbd_version", "", where)
            _labels.write(f, d.labels)
            if "measured" in f:
                for name in list(f["measured"]):
                    if np.all(f["measured"][name][()]):
                        del f["measured"][name]
                    else:
                        missing.append(name)
                if not len(f["measured"]):
                    del f["measured"]
            _crash.point("writer.finish.rewritten", f)
        return missing

    def _end_thread(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    def _release(self) -> None:
        if self._guard is not None:
            os.close(self._guard)
            self._guard = None
        _OWN.pop(str(self.writing_path.resolve()), None)
        _open_writers.discard(self)

    def _abandon(self) -> None:
        """Stop without finishing: what was written stays in the `.writing` file ("stopped")."""
        if self._state != "writing":
            return
        self._end_thread()
        try:
            self._write_pending()
            if self._file is not None:
                self._file.close()
        finally:
            self._file = None
            self._release()
            self._state = "stopped"

    def __enter__(self) -> "Writer":
        return self

    def __exit__(self, kind, error, tb) -> None:
        if kind is None:
            self.close()
            return
        try:
            self._abandon()
        except Exception as e:                    # the original error goes on; say what else happened
            _warn(f"{self.writing_path.name}: after {kind.__name__}, writing what was measured failed too: {e}", cause=THE_COMPUTER)
        if self._state == "stopped" and self.writing_path.exists():
            _warn(f"the measurement stopped with {kind.__name__}; what was measured is in {self.writing_path.name} "
                  f"(lbd.recover makes it an .lbd file)", cause=YOUR_ACTION)

    def __repr__(self) -> str:
        return f"<lbd.Writer {self.writing_path if self._state == 'writing' else self.path} ({self._state})>"


LIVE_CHUNK_BYTES = 1 << 16     # chunks of a file being written: about 64 kB (it is flushed often)


def _needed_bytes(d: Dataset) -> int:
    """About the bytes a Writer's whole file needs: every value at its full size (a growing axis
    as it is now), and at least 1 MiB."""
    n = 2 ** 20
    for v in d.values.values():
        n += int(np.prod(v.data.shape, dtype=np.int64)) * np.dtype("uint8" if v.dtype == "bool" else v.dtype).itemsize
    return n


def _growing_dims(d: Dataset, v: Value) -> tuple:
    """The dimensions of `v` that grow while it is written: a growing axis, a group's level."""
    return tuple(i for i, dim in enumerate(v.dims) if d.axes[dim[-1]].grows or d.axes[dim[-1]].group is not None)


def _chunks(shape: tuple, itemsize: int, whole: int = 0, grows: Sequence[int] = ()) -> Optional[tuple]:
    """Chunks of a value in a file being written: `_chunk_shape`'s rule (`None` for one number)."""
    if not shape:
        return None
    return _chunk_shape(shape, itemsize, whole, size=LIVE_CHUNK_BYTES, grows=grows)


_open_writers: "weakref.WeakSet[Writer]" = weakref.WeakSet()


@atexit.register
def _stop_open_writers() -> None:
    for w in list(_open_writers):
        try:
            w._abandon()
            _warn(f"{w.writing_path.name} was not closed before Python ended; what was measured is in it "
                  "(lbd.recover makes it an .lbd file)", cause=YOUR_ACTION)
        except Exception:
            pass


