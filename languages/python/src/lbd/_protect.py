"""Measured data is write-once (plan 31, spec §7.1): what counts as changing it, and the
`edited` note a deliberate change leaves in the file.

A save onto an existing file (`Dataset.save`) and a write into a file opened with
`lbd.open(path, "r+")` change a finished file's measured data only when the caller says so
(`overwrite=True`). Changing measured data means:

- a measured point's number changes (NaN equals NaN; a complex number part by part);
- a measured point becomes unmeasured (its `measured` mask 1 → 0, or a number → NaN);
- a value or an axis is removed, or points are dropped;
- an axis's coordinates change, a value's `axes` (their order too), a group's `order` or its
  points' parents;
- a unit, an axis's `elements`, a value's `categories` or the element names of its data point.

Allowed without it: filling points never measured (NaN for float and complex values; mask 0
where the value has a mask; without a mask every point of an integer or boolean value counts
as measured), a new value, more points on an axis (the old points unchanged), and everything
that isn't data (title, description, metadata, display names, the saved view, labels).

`save` compares the file it has just written with the existing one, both read as a reader sees
them (`lbd.open`), so every writing rule (masks, booleans, old-form files) is compared the way
it reads back: structure first, then the data block by block, each value only up to its first
difference. Only points measured in the existing file matter. On a 76 MB file (one float64
value, 9.5 million points) the compare takes about 0.2 s on an SSD (measured 2026-12-03,
`test_write_once.py::test_compare_time_of_a_big_file`); it reads both files once, and only
when the name is taken.
"""

from __future__ import annotations

import datetime as _dt
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

EDITED_FIRST = 10      # `edited` keeps the first 10 entries,
EDITED_LAST = 40       # and the last 40, with {"more": n} between them (an attribute holds ~64 KB)
SHOWN = 5              # changes named in a refusal, then "…"
BLOCK_BYTES = 16 * 2 ** 20    # the data compare reads about this much of each file at a time


# ---- the `edited` note ------------------------------------------------------------------------


def entry(changed: Sequence[str]) -> Dict[str, Any]:
    """One `edited` entry: now, this LBD, what changed."""
    from .io import __version__

    return {"when": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "by": f"python lbd {__version__}", "changed": list(changed)}


def capped(entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The list as it is stored: the first EDITED_FIRST and the last EDITED_LAST entries, with
    `{"more": n}` between them (n: how many were left out, over every save)."""
    more = sum(int(e.get("more", 0)) for e in entries if "more" in e)
    real = [dict(e) for e in entries if "more" not in e]
    keep = EDITED_FIRST + EDITED_LAST
    if len(real) > keep:
        more += len(real) - keep
        real = real[:EDITED_FIRST] + real[-EDITED_LAST:]
    if not more:
        return real
    return real[:EDITED_FIRST] + [{"more": more}] + real[EDITED_FIRST:]


def parse(text: str) -> Optional[List[Dict[str, Any]]]:
    """The `edited` attribute's text as a list of entries; None if it isn't a JSON list of
    objects."""
    try:
        got = json.loads(text)
    except ValueError:
        return None
    if not isinstance(got, list) or not all(isinstance(e, dict) for e in got):
        return None
    return got


def text(entries: Sequence[Dict[str, Any]]) -> str:
    return json.dumps(list(entries))


# ---- which measured points a change touches ---------------------------------------------------


def _unmeasured_nan(a: np.ndarray) -> np.ndarray:
    """Points a float or complex value holds as never measured: NaN (complex: either part, as
    numpy's isnan and MATLAB's isnan say; MATLAB writes a missing complex point as NaN+0i)."""
    if a.dtype.kind in "fc":
        return np.isnan(a)
    return np.zeros(a.shape, dtype=bool)


def _same(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Point by point: equal, NaN counting as equal to NaN (complex: part by part)."""
    if a.dtype.kind == "c" or b.dtype.kind == "c":
        a, b = a.astype(complex), b.astype(complex)
        return _same(a.real, b.real) & _same(a.imag, b.imag)
    eq = a == b
    if a.dtype.kind == "f" or b.dtype.kind == "f":
        eq |= np.isnan(a.astype(float)) & np.isnan(b.astype(float))
    return np.asarray(eq)


def changed_points(old: np.ndarray, new: np.ndarray, old_mask: Optional[np.ndarray],
                   new_mask: Optional[np.ndarray]) -> np.ndarray:
    """The points measured in `old` that `new` changes (another number, or no longer measured)."""
    old, new = np.asarray(old), np.asarray(new)
    measured = np.ones(old.shape, dtype=bool) if old_mask is None else np.asarray(old_mask).astype(bool)
    measured = measured & ~_unmeasured_nan(old)
    same = _same(old, new)
    if new_mask is not None:
        same = same & np.asarray(new_mask).astype(bool)
    return measured & ~same


# ---- comparing two datasets as a reader sees them -------------------------------------------


def _dtype(x: Any) -> str:
    from .io import _normalize_dtype

    if x is None:
        return ""
    dt = x.dtype if hasattr(x, "_source") else np.asarray(x).dtype
    return str(_normalize_dtype(np.empty(0, dt), "", quiet=True).dtype)


def _names(x: Any) -> Optional[List[Any]]:
    return None if x is None else [None if e is None else list(e) if isinstance(e, (list, tuple)) else e for e in x]


def _prefix(old: Any, new: Any) -> bool:
    """`new` holds `old`'s points first (more after them is growth)."""
    a, b = np.asarray(old), np.asarray(new)
    if a.ndim != 1 or b.ndim != 1 or b.size < a.size:
        return a.shape == b.shape and np.array_equal(a, b)
    return bool(np.array_equal(a, b[: a.size]))


def _shape(v: Any) -> Tuple[int, ...]:
    return tuple(np.shape(v.data)) if v.data is not None else tuple(v.shape)


def structure_changes(old: Any, new: Any) -> Tuple[List[str], List[str]]:
    """What of `old`'s structure `new` changes (`axes/<name>`, `values/<name>`), and the values
    whose structure is kept (their data is compared next)."""
    changed: List[str] = []
    for name, a in old.axes.items():
        b = new.axes.get(name)
        # an axis's element names may grow at the end with its points, as MATLAB and Julia allow
        if (b is None or a.group != b.group or a.unit != b.unit or (a.elements is None) != (b.elements is None)
                or (a.elements is not None and _names(b.elements)[:len(a.elements)] != _names(a.elements))
                or _dtype(a.data) != _dtype(b.data) or not _prefix(a.data, b.data)):
            changed.append(f"axes/{name}")
    for name, g in old.groups.items():
        h = new.groups.get(name)
        bad = h is None or list(g.order) != list(h.order)
        if not bad:
            for a in g.order[1:]:
                pa, pb = old.axes[a].parent, new.axes[a].parent if a in new.axes else None
                if pb is None or pa is None or not _prefix(pa, pb):
                    bad = True
        if bad:
            changed.append(f"axes/{name}")
    kept: List[str] = []
    for name, v in old.values.items():
        w = new.values.get(name)
        if w is None:
            changed.append(f"values/{name}")
            continue
        so, sn = _shape(v), _shape(w)
        k = len(v.dims) if getattr(v, "dims", None) else len(so) - len(tuple(v.point_shape))
        grown_ok = (len(so) == len(sn) and all(n >= o for o, n in zip(so[:k], sn[:k]))
                    and tuple(so[k:]) == tuple(sn[k:]))
        if (v.unit != w.unit or list(v.axes) != list(w.axes) or tuple(v.point_shape) != tuple(w.point_shape)
                or _dtype(v.data) != _dtype(w.data) or _names(v.elements) != _names(w.elements)
                or _names(v.categories) != _names(w.categories) or not grown_ok):
            changed.append(f"values/{name}")
            continue
        kept.append(name)
    return changed, kept


def data_changed(v: Any, w: Any) -> bool:
    """Whether `w` (on disk, maybe grown) changes a point measured in `v` (on disk); reads both
    block by block along the first dimension and stops at the first changed point."""
    shape = tuple(v.data.shape)
    if not shape:
        return bool(changed_points(v.data[()], w.data[()],
                                   None if v.measured is None else v.measured[()],
                                   None if w.measured is None else w.measured[()]).any())
    if 0 in shape:
        return False
    row = max(1, int(np.prod(shape[1:], dtype=np.int64)) * v.data.dtype.itemsize)
    step = max(1, BLOCK_BYTES // row)
    rest = tuple(slice(0, n) for n in shape[1:])
    for start in range(0, shape[0], step):
        box = (slice(start, min(start + step, shape[0])),) + rest
        if changed_points(v.data[box], w.data[box],
                          None if v.measured is None else v.measured[box],
                          None if w.measured is None else w.measured[box]).any():
            return True
    return False


def compare_files(old_path: Any, new_path: Any) -> List[str]:
    """What the file at `new_path` changes of the measured data in `old_path` (both readable LBD
    files; the caller opens `old_path` first to say why it can't be read)."""
    from . import lazy
    from .io import LBDWarning, _quiet

    with _quiet(LBDWarning):
        old = lazy.open(old_path)
        try:
            new = lazy.open(new_path)
            try:
                changed, kept = structure_changes(old, new)
                for name in kept:
                    if data_changed(old.values[name], new.values[name]):
                        changed.append(f"values/{name}")
            finally:
                new.close()
        finally:
            old.close()
    return changed


def shown(changed: Sequence[str]) -> str:
    """The changes as a refusal names them: at most SHOWN, then "…"."""
    return "; ".join(list(changed[:SHOWN]) + (["…"] if len(changed) > SHOWN else []))


def refusal(name: str, changed: Sequence[str]) -> str:
    """The words when a save would change measured data (the same in every language)."""
    stem = name[:-4] if name.lower().endswith(".lbd") else name
    return (f"{name} already holds measured data, and this save would change it ({shown(changed)}). "
            f'Save to a new name, e.g. d.save("{stem} fixed.lbd"), or if you mean to replace the measured data: '
            f'd.save("{name}", overwrite=True)')


def write_refusal(name: str, changed: Sequence[str]) -> str:
    """The words when a write into a file opened "r+" would change measured points."""
    return (f"{name}: this write would change measured points of {shown(changed)}. Open it with "
            f'lbd.open("{name}", mode="r+", overwrite=True) to change measured data, or write only into points '
            "not measured yet")
