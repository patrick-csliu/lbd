"""Reading only what is needed: `lbd.open` and the on-disk array (plan 6d).

`lbd.open(path)` reads a file's structure (header, axes, groups, each value's shape and type)
and gives every value an `OnDisk` array as its `data`: indexing it reads only that part of the
file (`v.data[3]`, `v.data[3, 100:200]`); `np.asarray(v.data)` reads it all. The file stays
open until `close()` (or the end of a `with` block).

`mode="r"` (the default) only reads. `mode="r+"` also writes: `write` puts data into the file at
points that exist, `save()` rewrites the description, metadata and saved view in place, and
`save(other)` copies the file piece by piece (no value is read whole).

Measured data is write-once (plan 31): a write into the file reads the place first, and writing
over measured points (not NaN, `measured` True) is refused unless the file was opened with
`overwrite=True`; then the first such write notes the change in the file's `edited` attribute,
and later ones add their value's name to that same entry. A session that wrote anything forces
the file to the disk when it closes.

A file being written (`.lbd.writing`) is read with sizes as they were at `open`, opening the
file for each read and closing it again (spec §7: readers don't keep it open). LBD Viewer reads
every file that way (`hold=False`), so it never holds one open.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, List, Optional, Tuple, Union

import h5py
import numpy as np

from .io import (
    YOUR_ACTION,
    YOUR_FILE,
    WRITING_SUFFIX,
    Dataset,
    LBDError,
    PathLike,
    _attr_str,
    _check_style_name,
    _check_text,
    _mask_fits,
    _matplotlib_version,
    _open,
    _view_json,
    _rewrite_meta,
    _write_plot,
    _read_structure,
    _reading,
    _same_target,
    _base_style_json,
    _own_style_json,
    _validate_loaded,
    _has_labels,
    _raise_version_for_labels,
    _warn,
    _write_meta,
)
from . import _crash, _durable, _labels, _protect

MODES = ("r", "r+")


class _Source:
    """The file an opened dataset reads from: held open, or opened for each read (`hold=False`).
    Reads are serialised (one at a time), so threads can share an opened dataset."""

    def __init__(self, path: Path, mode: str, hold: bool, overwrite: bool = False):
        self.path, self.mode = path, mode
        self.overwrite = overwrite                  # writing over measured points allowed (plan 31)
        self.owner: Optional[Dataset] = None        # the dataset opened (its `edited` follows the file)
        self.wrote = False                          # anything written: forced to the disk at close
        self.entry: Optional[dict] = None           # this session's `edited` entry, once data was changed
        self.before: list = []                      # `edited` as it was before that entry
        self.writing = path.name.lower().endswith(WRITING_SUFFIX)
        self.hold = hold and not self.writing
        self.lock = threading.RLock()
        self.file: Optional[h5py.File] = None
        self.closed = False
        if self.hold:
            self.file = _open(path, mode)
            if mode == "r+":
                _crash.point("edit.opened")         # opened to change it, as in MATLAB and Julia

    def run(self, fn):
        """`fn(file)` with the file open; refused once closed."""
        with self.lock:
            if self.closed:
                raise LBDError(f"{self.path.name} is closed: open it again, or use lbd.load", cause=YOUR_ACTION)
            if self.file is not None:
                return fn(self.file)
            with _reading(self.path, self.writing) as f:
                return fn(f)

    def close(self) -> None:
        with self.lock:
            if self.file is not None:
                self.file.close()
                self.file = None
                if self.wrote:                      # HDF5 closed it: now to the disk (spec §7.1)
                    _durable.force(self.path)
                    self.wrote = False
            self.closed = True

    def note(self, f: h5py.File, where: str) -> None:
        """Measured data at `where` is changed (with overwrite): this session's `edited` entry,
        written at the first change, then `where` added to the same entry."""
        first = self.entry is None
        if first:
            self.before = [] if self.owner is None else self.owner._edited
            self.entry = _protect.entry([where])
        elif where in self.entry["changed"]:
            return
        else:
            self.entry["changed"].append(where)
        now = _protect.capped(list(self.before) + [dict(self.entry, changed=list(self.entry["changed"]))])
        f.attrs["edited"] = _protect.text(now)
        if first:
            _crash.point("edit.noted", f)
        if self.owner is not None:
            self.owner._edited = now


class OnDisk:
    """A value's data (or its `measured` mask) in the file: shape and type without reading;
    indexing reads only that part and gives a numpy array (a copy).

    Index with integers, slices, `...`, a list or array of indices, or a boolean array per
    dimension, as numpy. `np.asarray(x)` reads it all.

    Attributes
    ----------
    shape, dtype, ndim, size :
        As numpy's, known without reading.
    nbytes :
        The bytes it takes in memory once read whole: what `np.asarray(x)` needs.
    """

    def __init__(self, source: _Source, where: str, shape: Tuple[int, ...], dtype: np.dtype, is_bool: bool):
        self._source, self._where = source, where
        self.shape = tuple(int(n) for n in shape)
        self.dtype = np.dtype(bool) if is_bool else np.dtype(dtype)
        self._is_bool = is_bool

    ndim = property(lambda self: len(self.shape))
    size = property(lambda self: int(np.prod(self.shape, dtype=np.int64)))
    nbytes = property(lambda self: self.size * self.dtype.itemsize)

    def __len__(self) -> int:
        if not self.shape:
            raise TypeError("len() of a 0-d value")
        return self.shape[0]

    def __repr__(self) -> str:
        return f"<lbd.OnDisk {self._where} {self.shape} {self.dtype} in {self._source.path.name}>"

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
        arr = self[...]
        return arr if dtype is None else arr.astype(dtype, copy=False)

    def __iter__(self):
        for i in range(len(self)):
            yield self[i]

    def __getitem__(self, key: Any) -> np.ndarray:
        boxes, picks = _plan(key, self.shape)

        def read(f: h5py.File) -> np.ndarray:
            ds = f[self._where]
            if any(b.stop <= b.start for b in boxes if isinstance(b, slice)):
                shape = [0 if isinstance(b, slice) and b.stop <= b.start else (b.stop - b.start)
                         for b in boxes if isinstance(b, slice)]
                return np.empty(shape, dtype=ds.dtype)
            return np.asarray(ds[tuple(boxes)] if boxes else ds[()])

        arr = self._source.run(read)
        if picks:                                   # steps, index lists, masks: taken from the box
            arr = arr[tuple(picks)]
        if self._is_bool:
            arr = arr.astype(bool)
        return np.array(arr, copy=True) if isinstance(arr, np.ndarray) else np.asarray(arr)

    def __setitem__(self, key: Any, value: Any) -> None:
        if self._source.mode != "r+":
            raise LBDError(f"{self._source.path.name} is opened read-only (mode='r'); open it with mode='r+' "
                           "to write into it, or use lbd.load", cause=YOUR_ACTION)
        idx = _simple(key, self.shape)
        arr = np.asarray(value)
        arr = arr.astype(np.uint8) if self._is_bool else arr.astype(self.dtype, copy=False)   # as the value stores it
        source = self._source

        def write(f: h5py.File) -> None:
            ds = f[self._where]
            old = np.asarray(ds[idx])                # the place first: does it hold measured data?
            try:
                new = np.broadcast_to(arr, old.shape)
            except ValueError:
                raise LBDError(f"{source.path.name}: data of shape {arr.shape} doesn't fit {self._where}"
                               f"[{key!r}] (shape {old.shape})", cause=YOUR_ACTION) from None
            group, _, name = self._where.partition("/")
            if group == "measured":                  # a mask: 1 → 0 makes a measured point unmeasured
                changed = bool(np.any((old != 0) & (new == 0)))
            else:
                masks = f.get("measured")
                mask = masks.get(name) if isinstance(masks, h5py.Group) else None
                mask = np.asarray(mask[idx]) if isinstance(mask, h5py.Dataset) and mask.shape == ds.shape else None
                changed = bool(_protect.changed_points(old, new, mask, None).any())
            # HDF5 writes straight into the file here (an undo note of hours of writing would be as large as the data)
            placed = ds.chunks is None and ds.id.get_storage_size() > 0
            _durable.room_to_change(source.path, 0 if placed else new.nbytes)
            if changed:
                if not source.overwrite:
                    raise LBDError(_protect.write_refusal(source.path.name, [f"values/{name}"]), cause=YOUR_ACTION)
                source.note(f, f"values/{name}")
            ds[idx] = arr
            source.wrote = True
            _crash.point("edit.changed", f)          # the data written, not yet flushed (as MATLAB, Julia)
            f.flush()

        source.run(write)

    def _copy_to(self, group: h5py.Group, name: str) -> h5py.Dataset:
        """This dataset copied into another file, inside HDF5 (no value is read whole)."""
        def copy(f: h5py.File) -> h5py.Dataset:
            f.flush()                               # what write changed, on disk before it is copied
            f.copy(f[self._where], group, name=name)
            return group[name]

        return self._source.run(copy)


def _plan(key: Any, shape: Tuple[int, ...]) -> Tuple[List[Any], List[Any]]:
    """A numpy index → (a box to read: an int or a slice per dimension, h5py-style; what to
    take from the box afterwards: steps, index lists, masks), reading as little as possible."""
    if not isinstance(key, tuple):
        key = (key,)
    if not shape:
        if len(key) == 0 or (len(key) == 1 and key[0] is Ellipsis):
            return [], []
        raise IndexError("a 0-d value takes no index (use [()] or [...])")
    if sum(k is Ellipsis for k in key) > 1:
        raise IndexError("an index can only have a single ellipsis ('...')")
    if any(k is Ellipsis for k in key):
        i = next(j for j, k in enumerate(key) if k is Ellipsis)
        key = key[:i] + (slice(None),) * (len(shape) - len(key) + 1) + key[i + 1:]
    if len(key) > len(shape):
        raise IndexError(f"too many indices: {len(key)} for {len(shape)} dimension(s)")
    key = key + (slice(None),) * (len(shape) - len(key))
    boxes: List[Any] = []
    picks: List[Any] = []
    arrays = 0
    for k, n in zip(key, shape):
        if k is None:
            raise IndexError("np.newaxis isn't supported here; read the part, then add the axis")
        if isinstance(k, (int, np.integer)) and not isinstance(k, (bool, np.bool_)):
            i = int(k) + n if k < 0 else int(k)
            if not 0 <= i < n:
                raise IndexError(f"index {int(k)} is out of bounds for a dimension of size {n}")
            boxes.append(i)
            continue
        if isinstance(k, slice):
            start, stop, step = k.indices(n)
            if step > 0:
                lo, hi = start, max(start, stop)
                boxes.append(slice(lo, hi))
                picks.append(slice(None, None, step) if step != 1 else slice(None))
            else:                                   # backwards: read the span forwards, then reverse
                count = len(range(start, stop, step))
                lo = start + step * (count - 1) if count else 0
                boxes.append(slice(lo, lo + (start - lo + 1) if count else lo))
                picks.append(slice(None, None, step) if count else slice(0, 0))
            continue
        arr = np.asarray(k)
        if arr.dtype == bool:
            if arr.shape != (n,):
                raise IndexError(f"a boolean index must match its dimension ({n}), not {arr.shape}")
            arr = np.flatnonzero(arr)
        if arr.dtype.kind not in "iu" or arr.ndim != 1:
            raise IndexError(f"index {k!r}: give integers, slices, '...', or a 1-D list of indices per dimension")
        arr = np.where(arr < 0, arr + n, arr)
        if arr.size and (arr.min() < 0 or arr.max() >= n):
            raise IndexError(f"an index is out of bounds for a dimension of size {n}")
        arrays += 1
        if arrays > 1:
            raise IndexError("give a list of indices for one dimension at a time")
        lo = int(arr.min()) if arr.size else 0
        hi = int(arr.max()) + 1 if arr.size else 0
        boxes.append(slice(lo, hi))
        picks.append(arr - lo)
    # `picks` holds one entry per dimension the box keeps (not the integers), in order
    return boxes, picks if any(not (isinstance(p, slice) and p == slice(None)) for p in picks) else []


def _simple(key: Any, shape: Tuple[int, ...]) -> Tuple[Any, ...]:
    """An index for writing: integers and slices of step 1 (as `write` makes them)."""
    boxes, picks = _plan(key, shape)
    if picks:
        raise IndexError("writing into an opened file takes integers and plain slices")
    return tuple(boxes)


def open(path: PathLike, mode: str = "r", *, hold: bool = True, overwrite: bool = False) -> Dataset:   # noqa: A001 - lbd.open
    """Open an `.lbd` file to read only what is needed: the structure now, value data when it
    is indexed.

    Every value's `data` is an `OnDisk` array: `v.data[3]` reads row 3 only, `v.data.shape` reads
    nothing, `np.asarray(v.data)` reads it all. Axes, groups, metadata and the saved view are
    read at once, as by [`load`][lbd.load]; `coords`, `rows` and `to_dense` work as after `load`
    and read only what they need (`rows` one row at a time). Close it with `close()` or a `with`
    block; what was read stays usable.

    Parameters
    ----------
    path : str or path-like
        The file. A file being written (`.lbd.writing`) is read as it was at `open`, and is
        opened for each read and closed again (spec §7).
    mode : {"r", "r+"}, optional
        `"r"` (default): read only; `write` and `save` are refused. `"r+"`: `write` (and
        `v.data[i] = x`) puts data into the file at points that exist (no new points or axes),
        `save()` rewrites the description, metadata and saved view in place, and
        `save(other)` copies the file piece by piece.
    overwrite : bool, optional
        **Measured data is write-once.** With `"r+"`, writing into points never measured (NaN,
        or `measured` False) is allowed; writing over measured points is refused (nothing is
        written) unless `overwrite=True`. Then the first such write notes it in the file's
        [`edited`][lbd.Dataset.edited] (when, which program, what changed), and later writes
        of the same session add to that entry. Refused with `"r"`.

    Returns
    -------
    Dataset

    Raises
    ------
    LBDError, LBDVersionError, OSError
        As for [`load`][lbd.load]; also an unknown `mode`, `"r+"` for a file being written, or
        `overwrite=True` with `"r"`. A write over measured points without `overwrite`:
        "sweep.lbd: this write would change measured points of values/S21. Open it with
        lbd.open("sweep.lbd", mode="r+", overwrite=True) to change measured data, or write
        only into points not measured yet".

    Examples
    --------
    >>> with lbd.open("big.lbd") as d:
    ...     row = d.values["S21"].data[3]          # only row 3 is read
    >>> with lbd.open("big.lbd", mode="r+") as d:
    ...     d.write(power=3, S21=trace)            # into the file, at once (points not measured yet)
    >>> with lbd.open("big.lbd", mode="r+", overwrite=True) as d:
    ...     d.write(power=3, S21=fixed)            # over measured points, noted in d.edited
    """
    if mode not in MODES:
        raise LBDError(f"mode must be 'r' (read) or 'r+' (read and write), not {mode!r}", cause=YOUR_ACTION)
    if not isinstance(overwrite, (bool, np.bool_)):
        raise TypeError(f"overwrite must be True or False, not {overwrite!r}")
    path = Path(path)
    if overwrite and mode != "r+":
        raise LBDError(f"{path.name}: overwrite=True is for writing over measured data, with mode='r+'; "
                       "mode='r' only reads", cause=YOUR_ACTION)
    writing = path.name.lower().endswith(WRITING_SUFFIX)
    if writing and mode != "r":
        raise LBDError(f"{path.name} is being written by a measurement: open it with mode='r'", cause=YOUR_ACTION)
    if writing:
        _warn(f"{path.name} is still being written, or its writer stopped before finishing "
              "(lbd.writing_status tells which); reading it as it is now", cause=YOUR_FILE, rule="7")
    source = _Source(path, mode, hold, bool(overwrite))
    try:
        def structure(f: h5py.File) -> Dataset:
            d, described = _read_structure(f, path, writing)
            masks = f["measured"] if isinstance(f.get("measured"), h5py.Group) else None
            for name, ds in f["values"].items():
                v = described[name]
                v.data = OnDisk(source, f"values/{name}", v.shape, ds.dtype, v.dtype == "bool")
                if masks is not None and name in masks:
                    if _mask_fits(masks[name], v, writing):
                        v.measured = OnDisk(source, f"measured/{name}", v.shape, np.uint8, True)
                    else:
                        _warn(f"{path.name}: the measured mask of '{name}' has shape "
                              f"{getattr(masks[name], 'shape', None)}, not {tuple(v.shape)}; it is ignored", cause=YOUR_FILE, rule="1.7")
                d.values[name] = v
            return d

        d = source.run(structure)
        _validate_loaded(d, path)
    except BaseException:
        source.close()
        raise
    d._source = source
    source.owner = d
    return d


def save_in_place(d: Dataset) -> Path:
    """`save()` of a dataset opened with mode="r+": the description, metadata and saved view
    rewritten in the file; the data is already there."""
    source = d._source
    _check_text(d.title, "title")
    _check_text(d.description, "description")
    plot_json = _view_json(d)
    style_json = _own_style_json(d)
    style_name = None if d.style_name is None else _check_style_name(d.style_name)
    base_json = _base_style_json(d)
    with h5py.File(f"lbd-meta-check-{id(d)}", "w", driver="core", backing_store=False) as scratch:
        _write_meta(scratch, d.meta, "meta")      # refused before anything changes
    viewed = any(x is not None for x in (plot_json, style_json, style_name, base_json))
    mpl = (_matplotlib_version() or d.matplotlib) if viewed else None

    def rewrite(f: h5py.File) -> None:
        _crash.point("edit.opened")
        f.attrs["title"] = d.title
        f.attrs["description"] = d.description
        _rewrite_meta(f, d.meta)                    # datasets another program put in /meta stay
        _write_plot(f, plot_json, style_json, style_name, base_json, mpl, d._plot_extras)
        if _has_labels(d.labels):
            _raise_version_for_labels(f, source.path)
            d.lbd_version = _attr_str(f, "lbd_version", "", source.path)
        _labels.write(f, d.labels)
        _crash.point("edit.changed", f)
        f.flush()                                   # held open: HDF5's part to the file, then to the disk

    _durable.room_to_change(source.path, 0)
    source.run(rewrite)
    _durable.force(source.path)
    return source.path


def check_change(d: Dataset, what: str, path: Optional[PathLike] = None) -> bool:
    """Whether a dataset opened with lbd.open may do `what` ("write" or "save"); raises if not.
    Returns True for `save` in place (no path, or the file itself)."""
    source = d._source
    if source.mode != "r+":
        raise LBDError(f"{source.path.name} is opened read-only (mode='r'): {what} is refused. Open it with "
                       "mode='r+' to change it, or use lbd.load", cause=YOUR_ACTION)
    if source.closed:
        raise LBDError(f"{source.path.name} is closed: open it again, or use lbd.load", cause=YOUR_ACTION)
    return what == "save" and (path is None or _same_target(Path(path), source.path))
