"""Operations on plotted data: corrections of complex values (electrical delay, rotation,
auto-rotate), then on the values as shown: subtract the mean, normalize, scale 0 to 1, d/dx, smoothing, between
traces, FFT, histogram; and the I/Q histogram of complex values.

LBD Viewer's Explore view uses them as a viewing tool (its list is remembered with the Explore view,
never in the file: docs/viewer/explore.md, "Operations"; the Explore glue is
`lbd_viewer.operations`). A figure's view may hold a list too, in the view key `steps`: LBD's
own pages never put one there (Open in Figure leaves Explore's operations out), but a plugin may,
and then the Figure page and `lp.plot` draw the view with them (`prepared`).

The data is a **grid**: traces × points. A curve plot's lines (one per series step) are its
traces, sharing one x; a map's rows are its traces, its vertical axis their coordinate. So an
operation runs **along x** (within each trace or row) or **across traces** (along a map's y,
or across the curves of a series): the same functions serve both. Curves whose x differs per
trace (a value as x) only allow operations along x.

Each operation is a small function from a grid to a grid, NaN-aware, working in stored units
(as plotted: e.g. |S21| in dB); the result knows its label and unit, and whether each shown
point still comes from one stored point (`one_to_one`), so read-outs can name the stored value.
Units are not worked out: an operation that keeps the unit (smooth, subtract the mean, …) keeps
it; one that changes it (derivative, FFT, normalize, scale 0 to 1) shows none, its label says what was done.

**Complex operations** work on the complex values before the complex mode (magnitude, dB, phase
…) makes numbers of them, so they come first in the list: `complex_data` applies them to a copy
of the plotted values, and the plot is then prepared from that copy as usual. The **I/Q
histogram** counts the complex points in the I/Q plane: a map, the last operation.

**One list** (`OPERATIONS`): each operation's descriptor (name, title, parameters with their types
and defaults, which way it runs) is the only one; LBD Viewer serves it to the page
(`/api/operations`) and `check` checks a list against it. `register` adds one (a plugin's).
"""

from __future__ import annotations

import copy
import math
import warnings
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from lbd.io import YOUR_ACTION

from .histogram import count_bins
from .units import axis_label, prefix_scale


@dataclass(frozen=True)
class Quantity:
    """What numbers mean: a label and a unit (stored units, no prefix)."""

    label: str
    unit: str = ""


@dataclass
class Grid:
    """Traces × points, in stored units (as plotted).

    `a` (traces, points); `x` the points' coordinate, shared (points,) or one array per trace
    (`ragged`, a value as x); `t` the traces' coordinate (series values, a map's y) or None."""

    a: np.ndarray
    x: Any
    t: Optional[np.ndarray]
    value: Quantity
    xq: Quantity
    tq: Optional[Quantity]
    ragged: bool = False
    one_to_one: bool = True          # each point is still the stored point at the same indices
    labels: Optional[List[str]] = None   # the traces' names (curves)
    kind: str = "curve"              # drawn as curves or as a map (rows = traces, along t)
    units: Tuple[str, ...] = ()      # curves of values of different units, drawn on one axis: their units
    notes: Tuple[str, ...] = ()      # what an operation left out, in words (Explore keeps them on screen)


class OpError(Exception):
    """An operation that can't apply here; the message says why (shown at its row)."""

    cause = YOUR_ACTION      # plan 30 §3d.2


class BadOps(ValueError):
    """A list of operations that isn't valid at all (LBD Viewer answers with ExploreError)."""

    cause = YOUR_ACTION      # plan 30 §3d.2


# -- the operations ---------------------------------------------------------------------------------

ALONG = ("x", "traces")


def _rows(g: Grid, along: str) -> Tuple[np.ndarray, np.ndarray, bool]:
    """The data as rows to work along, their coordinate, and whether it was transposed."""
    if along == "x":
        return g.a, (g.x if not g.ragged else None), False
    if g.ragged:
        raise OpError("across traces needs one shared horizontal axis (not a value as x)")
    if g.t is None or g.a.shape[0] < 2:
        raise OpError("across traces needs several traces")
    return g.a.T, g.t, True


def _back(g: Grid, rows: np.ndarray, flipped: bool) -> np.ndarray:
    return rows.T if flipped else rows


def _per_row(g: Grid, along: str, fn: Callable[[np.ndarray, Optional[np.ndarray]], np.ndarray]) -> np.ndarray:
    """Apply fn(values, coordinate) to each row along `along` (ragged x: each trace its own)."""
    rows, coord, flipped = _rows(g, along)
    if g.ragged and along == "x":
        return np.array([fn(r, np.asarray(x, dtype=float)) for r, x in zip(rows, g.x)])
    return _back(g, np.array([fn(r, coord) for r in rows]), flipped)


def _axis_q(g: Grid, along: str) -> Quantity:
    return g.xq if along == "x" else g.tq  # type: ignore[return-value]


def subtract_mean(g: Grid, along: str = "x") -> Grid:
    def f(r, _):
        return r - np.nanmean(r) if np.isfinite(r).any() else r
    with np.errstate(invalid="ignore"):
        a = _per_row(g, along, f)
    return replace(g, a=a, value=Quantity(f"{g.value.label} − mean", g.value.unit))


def normalize(g: Grid, along: str = "x") -> Grid:
    def f(r, _):
        if not np.isfinite(r).any():
            return r
        if np.nanmin(r) == np.nanmax(r):                 # constant: its σ is only rounding error, or 0
            return r * np.nan
        sd = np.nanstd(r)
        return (r - np.nanmean(r)) / sd if sd > 0 else r * np.nan
    with np.errstate(invalid="ignore"):
        a = _per_row(g, along, f)
    return replace(g, a=a, value=Quantity(f"({g.value.label} − mean)/σ", ""), units=(),     # no unit left to differ
                   notes=(*g.notes, *_constant(g, along)))


def scale_0_1(g: Grid, along: str = "x") -> Grid:
    """Each trace from 0 (its lowest value) to 1 (its highest), so traces of very different sizes can be
    compared by their shape."""
    def f(r, _):
        if not np.isfinite(r).any():
            return r
        low, high = np.nanmin(r), np.nanmax(r)
        return (r - low) / (high - low) if high > low else r * np.nan
    with np.errstate(invalid="ignore"):
        a = _per_row(g, along, f)
    return replace(g, a=a, value=Quantity(f"{g.value.label}, each from 0 to 1", ""), units=(), notes=(*g.notes, *_constant(g, along)))


def _constant(g: Grid, along: str) -> Tuple[str, ...]:
    """The traces that are the same everywhere: what divides by a trace's spread leaves them out, and says so."""
    rows = g.a if along == "x" else g.a.T
    some = np.isfinite(rows).any(axis=1)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)              # (an empty trace)
        n = int((some & (np.nanmin(rows, axis=1) == np.nanmax(rows, axis=1))).sum())
    what = ("trace" if along == "x" else "column") + "s" * (n != 1)
    return (f"{n} constant {what} {'have' if n != 1 else 'has'} no shape to scale and {'are' if n != 1 else 'is'} left out.",) if n else ()


def derivative(g: Grid, along: str = "x") -> Grid:
    q = _axis_q(g, along)

    def f(r, x):
        out = np.full(r.shape, np.nan)
        ok = np.isfinite(r) & np.isfinite(x)
        if ok.sum() >= 2:
            xs, ys = x[ok], r[ok]
            order = np.argsort(xs, kind="stable")
            if np.any(np.diff(xs[order]) == 0):
                raise OpError(f"d/d{q.label}: '{q.label}' has repeated values")
            d = np.empty(xs.size)
            d[order] = np.gradient(ys[order], xs[order])
            out[ok] = d
        return out
    a = _per_row(g, along, f)
    return replace(g, a=a, value=Quantity(f"d{g.value.label}/d{q.label}", ""))     # another unit: none shown


SMOOTH_METHODS = ("mean", "gaussian", "median")


def smooth(g: Grid, along: str = "x", n: int = 5, method: str = "mean", sigma: float = 2.0) -> Grid:
    """Smoothing along a row: a running mean over n points, a Gaussian of width σ points (to ±3σ),
    or the median of n points (n odd; a one-point spike goes, an edge stays sharp). Missing points
    are left out of every window and stay missing; windows shrink at the ends."""
    if method == "gaussian":
        return _gaussian(g, along, sigma)
    if not isinstance(n, int) or n < 2:
        raise OpError("smoothing needs a whole number of points, 2 or more")
    if method == "median":
        return _median(g, along, n)

    def f(r, _):
        ok = np.isfinite(r)
        v, c = np.where(ok, r, 0.0), ok.astype(float)
        cv, cc = np.r_[0.0, np.cumsum(v)], np.r_[0.0, np.cumsum(c)]
        lo = np.clip(np.arange(r.size) - n // 2, 0, r.size)
        hi = np.clip(np.arange(r.size) - n // 2 + n, 0, r.size)        # windows shrink at the ends
        with np.errstate(invalid="ignore", divide="ignore"):
            out = (cv[hi] - cv[lo]) / (cc[hi] - cc[lo])
        out[~ok] = np.nan                                                 # gaps stay gaps
        return out
    return replace(g, a=_per_row(g, along, f), value=Quantity(f"{g.value.label} (smoothed over {n})", g.value.unit))


def _gaussian(g: Grid, along: str, sigma: float) -> Grid:
    if not 0 < sigma <= 1000:
        raise OpError("the Gaussian's σ is a number of points above 0 (up to 1000)")
    half = int(math.ceil(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-half, half + 1) / sigma) ** 2)

    def f(r, _):
        ok = np.isfinite(r)
        win_v = np.lib.stride_tricks.sliding_window_view(np.pad(np.where(ok, r, 0.0), half), kernel.size)
        win_c = np.lib.stride_tricks.sliding_window_view(np.pad(ok.astype(float), half), kernel.size)
        with np.errstate(invalid="ignore", divide="ignore"):
            out = (win_v @ kernel) / (win_c @ kernel)      # weights of the points present only
        out[~ok] = np.nan
        return out
    label = f"{g.value.label} (Gaussian, σ = {sigma:g} points)"
    return replace(g, a=_per_row(g, along, f), value=Quantity(label, g.value.unit))


def _median(g: Grid, along: str, n: int) -> Grid:
    if n % 2 == 0:
        raise OpError("the median filter needs an odd number of points (e.g. 5)")
    half = n // 2

    def f(r, _):
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(np.asarray(r, dtype=float), half,
                                                                  constant_values=np.nan), n)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)     # a window of missing points: missing
            out = np.nanmedian(windows, axis=1)
        out[~np.isfinite(r)] = np.nan
        return out
    return replace(g, a=_per_row(g, along, f), value=Quantity(f"{g.value.label} (median of {n})", g.value.unit))


def _first_rows(g: Grid) -> np.ndarray:
    """Indices of the traces that have data (left-out traces are all NaN)."""
    return np.flatnonzero(np.isfinite(g.a).any(axis=1))


def subtract_first(g: Grid, along: str = "traces") -> Grid:
    _rows(g, "traces")
    have = _first_rows(g)
    if not have.size:
        raise OpError("no trace has data")
    return replace(g, a=g.a - g.a[have[0]], value=Quantity(f"{g.value.label} − first", g.value.unit))


def subtract_previous(g: Grid, along: str = "traces") -> Grid:
    _rows(g, "traces")
    out = np.full(g.a.shape, np.nan)
    have = _first_rows(g)
    for prev, k in zip(have[:-1], have[1:]):          # the first shown trace has no previous one
        out[k] = g.a[k] - g.a[prev]
    return replace(g, a=out, value=Quantity(f"{g.value.label} − previous", g.value.unit))


def _reduce(g: Grid, fn, name: str) -> Grid:
    _rows(g, "traces")
    have = _first_rows(g)
    if not have.size:
        raise OpError("no trace has data")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)              # an all-empty column: NaN, as wanted
        row = fn(g.a[have], axis=0)
    return replace(g, a=row[None, :], t=None, tq=None, one_to_one=False, kind="curve",   # one row: a curve
                   labels=[f"{name} of {have.size} traces"], value=Quantity(f"{name} of {g.value.label}", g.value.unit))


def average(g: Grid, along: str = "traces") -> Grid:
    return _reduce(g, np.nanmean, "average")


def std(g: Grid, along: str = "traces") -> Grid:
    return _reduce(g, np.nanstd, "std")


def fft(g: Grid, along: str = "x") -> Grid:
    """Amplitude spectrum of each row (positive frequencies): 2|rfft|/N, the DC term (and for an
    even N the Nyquist term) not doubled,
    so a sine of amplitude A shows a peak of height A. Needs evenly spaced points, no gaps."""
    rows, coord, flipped = _rows(g, along)
    if g.ragged:
        raise OpError("FFT needs one shared horizontal axis (not a value as x)")
    q = _axis_q(g, along)
    x = np.asarray(coord, dtype=float)
    d = np.diff(x)
    if x.size < 4 or not np.all(np.isfinite(d)) or d.mean() == 0 or np.ptp(d) > 1e-6 * abs(d.mean()):
        raise OpError(f"FFT needs evenly spaced '{q.label}' (it isn't)")
    if not np.isfinite(rows[np.isfinite(rows).any(axis=1)]).all():
        raise OpError("FFT needs traces without missing points")
    n = x.size
    spec = np.abs(np.fft.rfft(np.nan_to_num(rows), axis=1)) * 2 / n
    spec[:, 0] /= 2
    if n % 2 == 0:                                   # the Nyquist term has no mirror either (F-604)
        spec[:, -1] /= 2
    spec[~np.isfinite(rows).any(axis=1)] = np.nan                      # left-out traces stay empty
    freq = np.fft.rfftfreq(n, abs(d.mean()))
    # the unit it has (F-1509): Hz from s, s from Hz, so the usual prefix applies ("Time (µs)");
    # another unit: none (its label says 1/…)
    fq = Quantity({"s": "Frequency", "Hz": "Time"}.get(q.unit, f"1/{q.label}"), {"s": "Hz", "Hz": "s"}.get(q.unit, ""))
    out = replace(g, a=_back(g, spec, flipped), one_to_one=False,
                  value=Quantity(f"FFT of {g.value.label}", g.value.unit))
    return replace(out, x=freq, xq=fq) if along == "x" else replace(out, t=freq, tq=fq)


def histogram(g: Grid, along: str = "x", bins: int = 50) -> Grid:
    """Counts of each trace's values (along x: per trace; across traces: per point column) in
    `bins` bins over the common value range; x becomes the value."""
    if not isinstance(bins, int) or not 2 <= bins <= 10_000:
        raise OpError("a histogram needs 2 to 10000 bins")
    rows, _, flipped = _rows(g, along)
    finite = rows[np.isfinite(rows)]
    if not finite.size:
        raise OpError("no values to count")
    lo, hi = float(finite.min()), float(finite.max())
    if lo == hi:
        lo, hi = lo - 0.5, hi + 0.5
    edges = np.linspace(lo, hi, bins + 1)
    counts = np.array([count_bins(r, edges)[1] for r in rows], dtype=float)
    counts[~np.isfinite(rows).any(axis=1)] = np.nan
    centres = (edges[:-1] + edges[1:]) / 2
    out = replace(g, a=counts, x=centres, xq=g.value, ragged=False, one_to_one=False,
                  value=Quantity("Counts", ""))
    if flipped:                                         # one histogram per point column: those are the traces now
        out = replace(out, t=np.asarray(g.x, dtype=float), tq=g.xq, labels=None)
    return out


# -- the one list: each operation's descriptor ---------------------------------------------------

PARAM_TYPES = ("number", "integer", "choice")


@dataclass(frozen=True)
class Param:
    """A parameter of an operation: its name in a step (`{"op": "smooth", "n": 5}`), its type
    ("number", "integer" or "choice" of `choices`), its default, and what the page shows: a
    title and a unit. `min`/`max`: the range it makes sense in (the page keeps to it); with
    `refused_outside` a list with a number outside it is refused (`check`), otherwise the
    operation's row says why when it runs."""

    name: str
    type: str
    default: Any
    title: str = ""
    unit: str = ""
    choices: Tuple[str, ...] = ()
    min: Optional[float] = None
    max: Optional[float] = None
    refused_outside: bool = False

    def descriptor(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"name": self.name, "type": self.type, "default": self.default,
                               "title": self.title, "unit": self.unit}
        if self.choices:
            out["choices"] = list(self.choices)
        for k in ("min", "max"):
            if getattr(self, k) is not None:
                out[k] = getattr(self, k)
        return out


@dataclass(frozen=True)
class Operation:
    """One operation: `name` (in a step's `op`), `title` (as the page lists it; `short`: in notes,
    if shorter), `tip` (what it does, one line), `along` (the ways it may run, the first the
    default), `params`, and `fn(grid, along=…, **params) -> grid` (raises OpError when it can't
    apply). `on_complex`: it works on the complex values before the complex mode (LBD's own
    ones only: they come first in a list, and `fn` is None)."""

    name: str
    title: str
    tip: str
    fn: Optional[Callable[..., Grid]]
    along: Tuple[str, ...] = ()
    params: Tuple[Param, ...] = ()
    on_complex: bool = False
    short: str = ""

    @property
    def note_title(self) -> str:
        return self.short or self.title

    def descriptor(self) -> Dict[str, Any]:
        """The operation as the page reads it (JSON)."""
        return {"name": self.name, "title": self.title, "tip": self.tip,
                "group": "complex" if self.on_complex else "values", "along": list(self.along),
                "params": [p.descriptor() for p in self.params]}


_POINTS = Param("n", "integer", 5, title="points", min=2)
OPERATIONS: Dict[str, Operation] = {}


def register(op: Operation) -> None:
    """Add an operation to the list (a plugin's). Its name must be new; it runs on the values as
    shown (operations on the complex values are LBD's own)."""
    if not isinstance(op, Operation):
        raise TypeError("register takes an Operation")
    if op.on_complex:
        raise ValueError(f"{op.name!r}: operations on the complex values are LBD's own; give one on the values as shown")
    if op.fn is None or not op.along or any(a not in ALONG for a in op.along):
        raise ValueError(f"{op.name!r} needs a function and the ways it runs (along: some of {', '.join(ALONG)})")
    for p in op.params:
        if p.type not in PARAM_TYPES:
            raise ValueError(f"{op.name!r}: parameter {p.name!r} has type {p.type!r}; use one of {', '.join(PARAM_TYPES)}")
        if p.name in ("op", "along", "on"):
            raise ValueError(f"{op.name!r}: a parameter can't be called {p.name!r} (a step's own word)")
    _add(op)


def _add(op: Operation) -> None:
    if op.name in OPERATIONS:
        raise ValueError(f"the operation {op.name!r} is registered twice")
    OPERATIONS[op.name] = op


# LBD's own, in the order the page lists them: the complex ones first (`complex_data`, `iq_grid`).
for _op in (
    Operation("delay", "Electrical delay", "× e^(i·2π·f·τ): removes a cable's phase slope. Calculate: from the "
              "phase between the cursors (else in view)", None, on_complex=True,
              params=(Param("tau", "number", 0.0, title="τ", unit="s"),)),
    Operation("rotation", "Rotation", "× e^(iφ). Calculate: the angle that puts the I/Q points' spread onto the "
              "real axis", None, on_complex=True, params=(Param("phi", "number", 0.0, title="φ", unit="°"),)),
    Operation("auto_rotate", "Auto-rotate each trace", "Each trace turned so its I/Q spread lies on the real axis",
              None, on_complex=True, short="Auto-rotate"),
    Operation("iq_histogram", "I/Q histogram", "The complex points counted in the I/Q plane: a map (the last "
              "operation)", None, on_complex=True,
              params=(Param("bins", "integer", 100, title="bins each way", min=2, max=2000, refused_outside=True),)),
    Operation("subtract_mean", "Subtract the mean", "Each trace minus its mean (along the other axis: a background)",
              subtract_mean, ALONG),
    Operation("normalize", "Normalize", "(value − mean) / standard deviation", normalize, ALONG),
    Operation("scale_0_1", "Scale 0 to 1", "(value − lowest) / (highest − lowest) of each trace: compares their shapes",
              scale_0_1, ALONG),
    Operation("derivative", "Derivative", "d/dx, with the real steps (uneven ones too)", derivative, ALONG),
    Operation("smooth", "Smooth", "Running mean, Gaussian or median over a few points (missing points skipped)",
              smooth, ALONG, params=(_POINTS, Param("method", "choice", "mean", choices=SMOOTH_METHODS),
                                     Param("sigma", "number", 2.0, title="σ", unit="points", max=1000))),
    Operation("subtract_first", "Subtract the first trace", "Each trace minus the first shown one", subtract_first,
              ("traces",)),
    Operation("subtract_previous", "Subtract the previous trace", "Each trace minus the one before it",
              subtract_previous, ("traces",)),
    Operation("average", "Average of the traces", "One curve: the mean of the shown traces", average, ("traces",)),
    Operation("std", "Std of the traces", "One curve: the standard deviation of the shown traces", std, ("traces",)),
    Operation("fft", "FFT", "Amplitude spectrum, positive frequencies (needs even steps)", fft, ALONG),
    Operation("histogram", "Histogram", "Counts of the values; the value becomes the horizontal axis", histogram,
              ALONG, params=(Param("bins", "integer", 50, title="bins", min=2, max=10_000),)),
):
    _add(_op)
del _op


def descriptors() -> List[Dict[str, Any]]:
    """Every operation as the page reads it, in the list's order."""
    return [op.descriptor() for op in OPERATIONS.values()]


def title(name: str) -> str:
    """An operation's name in notes ("left out: Smooth …"); an unknown one: its name."""
    op = OPERATIONS.get(name)
    return op.note_title if op else name


def _checked_param(p: Param, v: Any, where: str) -> Any:
    """A parameter's value, checked against its type (BadOps naming it)."""
    if p.type == "choice":
        if v not in p.choices:
            raise BadOps(f"{where}: {p.name} must be one of {', '.join(p.choices)}")
        return v
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise BadOps(f"{where}: {p.name} must be {'a whole number' if p.type == 'integer' else 'a number'}")
    if p.type == "integer":
        if not float(v).is_integer():
            raise BadOps(f"{where}: {p.name} must be a whole number")
        v = int(v)
    else:
        v = float(v)
    if p.refused_outside and ((p.min is not None and v < p.min) or (p.max is not None and v > p.max)):
        raise BadOps(f"{where}: {p.name} must be {p.min:g} to {p.max:g}")
    return v


# -- a plugin's operation as a step (plan 30, 3a) ------------------------------------------------------
#
# A plugin's operation is a step of its own shape, named "<plugin id>:<name>" (LBD's own names have
# no ":"), with the plugin and its version recorded and its parameters kept apart from the step's
# own words: {"op": "lbd-demo:offset", "plugin": "lbd-demo", "version": "0.1.0", "on": true,
# "along": "x", "params": {...}}, and, for an operation that makes random numbers (`random = true`
# in its manifest), the "seed" they are made with (so the same numbers come back). A plugin's
# operation on the complex values as stored (`input = "complex"`) says so with "input": "complex":
# like LBD's own complex operations it comes first, and is applied before the grid is made (by
# whoever runs it), so `run` only hands it to `plugin` for its outcome. Its parameters are the plugin's (JSON Schema in its manifest):
# checked where it is run, never here. `run` hands such a step to whoever can run it (`plugin`);
# where nobody can (a figure drawn without the plugin), the step is said and skipped.

PLUGIN_STEP_KEYS = ("op", "plugin", "version", "on", "along", "params", "seed", "input")
SEED_MAX = 2 ** 53                   # a seed is a whole number below this (exact as a JSON number everywhere)


def is_plugin_step(step: Any) -> bool:
    """Whether `step` names a plugin's operation ("<plugin id>:<name>")."""
    return isinstance(step, dict) and isinstance(step.get("op"), str) and ":" in step["op"]


def check_plugin_step(step: Dict[str, Any], where: str) -> Dict[str, Any]:
    """A plugin's step, its shape checked (BadOps naming what is wrong); its parameters are the
    plugin's and are checked where it runs."""
    unknown = sorted(set(step) - set(PLUGIN_STEP_KEYS))
    if unknown:
        raise BadOps(f"{where}: unknown key{'s' if len(unknown) > 1 else ''} {', '.join(unknown)} (a plugin's "
                     f"step has {', '.join(PLUGIN_STEP_KEYS)})")
    plugin, _, name = step["op"].partition(":")
    if not plugin or not name or step.get("plugin") != plugin:
        raise BadOps(f"{where}: a plugin's step is named \"<plugin id>:<name>\" and records its plugin "
                     f"(\"plugin\": \"{plugin}\")")
    version = step.get("version")
    if not isinstance(version, str) or not version:
        raise BadOps(f"{where}: a plugin's step records the plugin's version (\"version\": \"1.0.0\")")
    along = step.get("along", "x")
    if along not in ALONG:
        raise BadOps(f"{where}: along must be one of {', '.join(ALONG)}")
    params = step.get("params", {})
    if not isinstance(params, dict):
        raise BadOps(f"{where}: params are {{name: value}}")
    out = {"op": step["op"], "plugin": plugin, "version": version, "on": step.get("on", True) is not False,
           "along": along, "params": dict(params)}
    if "seed" in step:
        seed = step["seed"]
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < SEED_MAX:
            raise BadOps(f"{where}: a seed is a whole number from 0 to {SEED_MAX - 1}, not {seed!r}")
        out["seed"] = seed
    if "input" in step:
        if step["input"] not in ("shown", "complex"):
            raise BadOps(f"{where}: input is \"shown\" or \"complex\", not {step['input']!r}")
        if step["input"] == "complex":
            out["input"] = "complex"
    return out


def is_complex_plugin_step(step: Any) -> bool:
    """Whether `step` is a plugin's operation on the complex values as stored."""
    return is_plugin_step(step) and step.get("input") == "complex"


def check(ops: Any, plugins: bool = False) -> List[Dict[str, Any]]:
    """A list of steps, checked: each {op, along?, on?, <parameters>}; a missing parameter gets its
    default. The operations on the complex values come first. `plugins`: a plugin's steps are
    taken too (`check_plugin_step`); without, they are refused."""
    if ops is None:
        return []
    if not isinstance(ops, list):
        raise BadOps("operations are a list")
    out = []
    seen_real = False
    for i, step in enumerate(ops):
        if is_plugin_step(step):
            if not plugins:
                raise BadOps(f"operation {i + 1} ({step['op']}) is a plugin's; it isn't run here")
            clean = check_plugin_step(step, f"operation {i + 1} ({step['op']})")
            if clean.get("input") == "complex":
                if seen_real:
                    raise BadOps(f"operation {i + 1} ({step['op']}) works on the complex values: it must come before "
                                 "the operations on the values as shown")
            else:
                seen_real = True
            out.append(clean)
            continue
        op = OPERATIONS.get(step.get("op")) if isinstance(step, dict) and isinstance(step.get("op"), str) else None
        if op is None:
            raise BadOps(f"operation {i + 1}: unknown; use one of {', '.join(OPERATIONS)}")
        where = f"operation {i + 1} ({op.name})"
        if op.on_complex:
            if seen_real:
                raise BadOps(f"{where} works on the complex values: it must come before the operations on the "
                             "values as shown")
            clean = {"op": op.name, "on": step.get("on", True) is not False}
        else:
            seen_real = True
            along = step.get("along", op.along[0])
            if along not in op.along:
                raise BadOps(f"{where}: along must be one of {', '.join(op.along)}")
            clean = {"op": op.name, "along": along, "on": step.get("on", True) is not False}
        for p in op.params:
            clean[p.name] = _checked_param(p, step.get(p.name, p.default), where)
        out.append(clean)
    return out


@dataclass
class Result:
    grid: Grid
    notes: List[Optional[str]]       # per operation: None (applied), or why not
    applied: int                     # how many were applied


class StepSkipped(Exception):
    """A plugin's step that isn't run here (its plugin is off or missing): its row says why, and the
    chain goes on without it."""

    cause = YOUR_ACTION


def not_run_here(g: Grid, step: Dict[str, Any]) -> Grid:
    """A plugin's step where no plugin runs (a figure, `lp.plot`): said, and drawn without it."""
    raise StepSkipped(f"a step of the plugin {step['plugin']} {step['version']}, which isn't run here: "
                      "drawn without it")


def run(g: Grid, ops: Sequence[Dict[str, Any]], iq_done: bool = False,
        plugin: Callable[[Grid, Dict[str, Any]], Grid] = not_run_here) -> Result:
    """Apply the operations that are on, in order. One that can't apply stops the chain there:
    its row says why, the rows after it say they weren't applied, and the result is the grid
    before it (never a silent half-result). A plugin's step is run by `plugin(grid, step)` (an
    OpError stops the chain as above; StepSkipped says why at its row and the chain goes on); for a
    step on the complex values, applied before the grid was made, `plugin` returns None when it
    was applied (or raises as above, for its row)."""
    notes: List[Optional[str]] = [None] * len(ops)
    applied = 0
    for i, step in enumerate(ops):
        if not step.get("on", True):
            notes[i] = "off"
            continue
        if is_plugin_step(step):
            if iq_done and not is_complex_plugin_step(step):
                notes[i] = "not applied: the I/Q histogram is the last operation"
                continue
            try:
                out = plugin(g, step)
                if out is not None:                  # (None: on the complex values, applied before the grid)
                    g = out
                    applied += 1
            except StepSkipped as e:
                notes[i] = str(e)
            except OpError as e:
                notes[i] = str(e)
                for j in range(i + 1, len(ops)):
                    notes[j] = "not applied (an operation above can't apply)"
                break
            continue
        op = OPERATIONS[step["op"]]
        if op.on_complex:                            # applied before the grid was made (complex_data, iq_grid)
            applied += step["op"] == "iq_histogram" and iq_done
            continue
        if iq_done:
            notes[i] = "not applied: the I/Q histogram is the last operation"
            continue
        try:
            g = op.fn(g, along=step["along"], **{p.name: step[p.name] for p in op.params})
            applied += 1
        except OpError as e:
            notes[i] = str(e)
            for j in range(i + 1, len(ops)):
                notes[j] = "not applied (an operation above can't apply)"
            break
    return Result(g, notes, applied)


def without_iq(base: Grid, ops: Sequence[Dict[str, Any]], iq: Dict[str, Any], why: str) -> Result:
    """The result when the I/Q histogram `iq` can't be made: nothing is applied to the grid, `why` at
    its row, and each other operation that is on says it wasn't applied (those on the complex values
    were, before the grid was made)."""
    def note(step: Dict[str, Any]) -> Optional[str]:
        if step is iq:
            return why
        if not step.get("on", True):
            return "off"
        before = is_complex_plugin_step(step) if is_plugin_step(step) else OPERATIONS[step["op"]].on_complex
        return None if before else "not applied (the I/Q histogram can't apply)"
    return Result(base, [note(s) for s in ops], 0)


# -- units --------------------------------------------------------------------------------------------

def shown(values: np.ndarray, q: Quantity, fmt: str) -> Tuple[float, str, str]:
    """(numbers shown per stored number, unit shown, axis label) for numbers in stored units: an
    SI prefix where the unit takes one (Hz, V, s, …). The numbers are drawn as stored; the factor
    is the prefix the tick labels show (plan 28a, D1)."""
    f, u = prefix_scale(values, q.unit, warn=False) if q.unit else (1.0, "")
    return f, u, axis_label(q.label, u, fmt)


# -- from a plot's model to a grid, and back --------------------------------------------------------

@dataclass
class Shown:
    """How an operated grid is shown: the value's unit prefix (numbers shown per stored number)
    and unit as shown, and which axes the operations made anew."""

    value_factor: float
    value_unit: str                  # as shown (with its prefix)
    x_changed: bool                  # the horizontal axis is another quantity now (FFT, histogram)
    t_changed: bool                  # the traces' coordinate too (operations across traces)


def plotted_quantity(d, name: str, mode: str) -> Quantity:
    """The plotted value's label and unit (after the complex mode, e.g. |S21| in dB)."""
    from .render import apply_complex

    v = d.values[name]
    probe = np.array([1 + 1j]) if np.iscomplexobj(v.data) else np.array([1.0])
    _, label, unit = apply_complex(probe, v.label or v.name, v.unit, mode)
    return Quantity(label, unit)


SEVERAL = "Value"        # what the values of one plot are called together, when their names differ


def shared_quantity(d, names: Sequence[str], mode: str) -> Tuple[Quantity, Tuple[str, ...]]:
    """The label and unit that are true for every one of these values (operations draw them on one
    axis), and their units when they differ: one name and unit stay, different names become
    "Value" (the legend names each curve), different units none."""
    quantities = [plotted_quantity(d, name, mode) for name in names]
    labels = {q.label for q in quantities}
    units = tuple(dict.fromkeys(q.unit for q in quantities))
    return (Quantity(quantities[0].label if len(labels) == 1 else SEVERAL, units[0] if len(units) == 1 else ""),
            units if len(units) > 1 else ())


def units_note(g: Grid) -> Optional[str]:
    """What to say about curves of different units on one axis; None when they don't differ."""
    if not g.units:
        return None
    return (f"After the operations, values of different units ({', '.join(u or 'no unit' for u in g.units)}) share "
            "one axis: compare their shapes, not their numbers.")


def grid_of_model(m, d, spec: Dict[str, Any], kind: str) -> Grid:
    """A curve plot's or heat map's model (`kind` "curve" or "heatmap") before operations, as a
    grid in stored units."""
    value, units = shared_quantity(d, spec["values"] if kind == "curve" else spec["values"][:1], spec["complex"])
    if kind == "heatmap":
        xa, ya = d.axes[spec["x"]], d.axes[spec["y"]]
        return Grid(a=np.array(m.z, dtype=float), x=m.x, t=m.y, value=value,
                    xq=Quantity(xa.label or xa.name, xa.unit), tq=Quantity(ya.label or ya.name, ya.unit),
                    kind="heatmap")
    shared = all(x is m.xs[0] for x in m.xs)
    ys = [np.asarray(y, dtype=float) for y, _ in m.lines]
    a = np.array(ys) if shared or len({y.size for y in ys}) == 1 else None
    if a is None:
        raise BadOps("these curves have different lengths; operations need traces of one length")
    series = spec.get("series")
    one_value = len(spec["values"]) == 1
    t = tq = None
    if series and one_value:
        sa = d.axes[series]
        every = np.asarray(sa.data, dtype=float)
        at = [j for _, j in (getattr(m, "ids", None) or [])]
        # the curves drawn (a view's `select` may leave some out): their places on the series axis
        t = every[at] if len(at) == a.shape[0] and all(j is not None for j in at) else every
        tq = Quantity(sa.label or series, sa.unit)
    xname = spec["x"]
    xa = d.values[xname] if xname in d.values else d.axes[xname]
    return Grid(a=a, x=m.xs[0] if shared else list(m.xs), t=t, value=value,
                xq=Quantity(xa.label or xa.name, xa.unit), tq=tq, ragged=not shared, labels=[lab for _, lab in m.lines],
                units=units)


def _axis_shown(m, axis: str, changed: bool, numbers: Any, q: Optional[Quantity], fmt: str
                ) -> Tuple[str, Dict[str, Any]]:
    """An operated model's axis (`axis` "x", "y" or "color"): its label, and its prefix as
    lbd.plot's models carry it ({prefix, unit, plain}; empty: no prefix). An axis the operations
    made anew gets the prefix of its own numbers; one they left alone keeps the base model's (as
    the style made it)."""
    if not changed:
        label = {"x": m.x_label, "y": m.y_label}.get(axis, "")
        keep = {k: getattr(m, k, {}).get(axis) for k in ("prefix", "units", "plain")}
        return label, {k: v for k, v in keep.items() if v is not None}
    f, unit, label = shown(np.asarray(numbers, dtype=float) if not isinstance(numbers, list)
                           else np.concatenate([np.ravel(np.asarray(x, dtype=float)) for x in numbers]), q, fmt)
    return label, {"prefix": f, "units": unit, "plain": axis_label(q.label, q.unit, fmt)}


def _prefixes(parts: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """{"prefix": {axis: f}, "units": {axis: u}, "plain": {axis: label}} from each axis' part."""
    return {k: {axis: part[k] for axis, part in parts.items() if k in part} for k in ("prefix", "units", "plain")}


def model_of(m, base_kind: str, base: Grid, g: Grid, fmt: str) -> Tuple[Any, Shown]:
    """The plot model (CurveModel / MapModel) that draws grid `g`, made from base model `m` (of
    plot type `base_kind`, whose grid is `base`): the numbers as the operations made them (stored
    units), each axis with its unit prefix for the tick labels, as every LBD plot (plan 28a, D1).
    Axes the operations left alone keep the base model's prefix and label (as the style made
    them). `fmt`: the style's unit format."""
    from matplotlib.colors import Normalize

    from .render import CurveModel, MapModel

    x_changed = g.x is not base.x
    t_changed = g.t is not base.t
    vf, vu, vlabel = shown(g.a, g.value, fmt)
    value = {"prefix": vf, "units": vu, "plain": axis_label(g.value.label, g.value.unit, fmt)}
    if g.kind == "heatmap":
        x_changed = x_changed or base_kind != "heatmap"     # curves turned into a map
        t_changed = t_changed or base_kind != "heatmap"
        xlabel, xpart = _axis_shown(m, "x", x_changed, g.x, g.xq, fmt)
        tlabel, tpart = _axis_shown(m, "y", t_changed, g.t, g.tq, fmt)
        model = MapModel(x=np.asarray(g.x, dtype=float), y=np.asarray(g.t, dtype=float), z=np.asarray(g.a, dtype=float),
                         xf=1.0, yf=1.0, zf=1.0, norm=Normalize(), cmap=getattr(m, "cmap", "viridis"),
                         x_label=xlabel, y_label=tlabel,
                         z_label=vlabel, x_scale="linear" if x_changed else m.x_scale,
                         y_scale="linear" if t_changed else m.y_scale,
                         **_prefixes({"x": xpart, "y": tpart, "color": value}))
        return model, Shown(vf, vu, x_changed, t_changed)
    xlabel, xpart = _axis_shown(m, "x", x_changed, g.x, g.xq, fmt)
    n = g.a.shape[0]
    if g.ragged:
        xs = [np.asarray(x, dtype=float) for x in g.x]
    else:
        xs = [np.asarray(g.x, dtype=float)] * n          # one array: the lines are reduced together
    base_lines = getattr(m, "lines", [])               # a map made into one curve (average) has none
    labels = g.labels if g.labels and len(g.labels) == n else [lab for _, lab in base_lines][:n]
    if len(labels) < n:                                 # one curve per point column (histogram across traces)
        labels = [f"{base.xq.label} = {v:g}" for v in np.asarray(base.x, dtype=float)[:n]]
    same = n == len(base_lines)
    model = CurveModel(xs=xs, lines=[(np.asarray(g.a[k], dtype=float), labels[k]) for k in range(n)],
                       colors=m.colors if same else None, xf=1.0, yf=1.0, x_label=xlabel,
                       y_label=vlabel, x_scale="linear" if x_changed else m.x_scale,
                       y_scale="linear", ylim=None, series_bar=None, **_prefixes({"x": xpart, "y": value}))
    return model, Shown(vf, vu, x_changed, t_changed)


# -- complex values: electrical delay, rotation, auto-rotate; Calculate; the I/Q histogram -----------

def _principal_angle(z: np.ndarray) -> float:
    """The direction of the I/Q points' main spread (radians), turned so the mean lies at Re > 0
    after rotating by minus it."""
    z = z[np.isfinite(z)]
    if z.size < 2:
        return 0.0
    re, im = z.real - z.real.mean(), z.imag - z.imag.mean()
    theta = 0.5 * math.atan2(2 * float(np.mean(re * im)), float(np.mean(re * re) - np.mean(im * im)))
    if (z.mean() * np.exp(-1j * theta)).real < 0:
        theta += math.pi
    return theta


CORRECTIONS = ("delay", "rotation", "auto_rotate")    # the complex operations that change the values


def complex_data(d, spec: Dict[str, Any], ops: Sequence[Dict[str, Any]], upto: Optional[int] = None):
    """A copy of dataset `d` whose plotted complex values have the complex operations (that are on,
    before `upto`) applied; `d` itself when there are none. Delay multiplies by e^(+i·2π·f·τ) along
    the plot's horizontal axis f; rotation by e^(iφ); auto-rotate turns each trace (each line along
    the horizontal axis) by minus its principal angle."""
    todo = [op for op in list(ops)[:upto] if op["op"] in CORRECTIONS and op.get("on", True)]
    if not todo:
        return d
    along = spec.get("along", spec["x"])
    out = copy.copy(d)
    out.values = dict(d.values)
    for name in spec["values"]:
        v = d.values[name]
        if v.data is None or not np.iscomplexobj(v.data):
            continue
        if along not in v.axes:
            raise BadOps(f"'{name}' doesn't run along '{along}', the horizontal axis")
        ax = v.axes.index(along)
        f = np.asarray(d.axes[along].data, dtype=float)
        if hasattr(v.data, "_source"):                     # read by part (plan 6d): turned part by part
            out.values[name] = replace(v, data=_Turned(v.data, ax, f, todo))
        else:
            out.values[name] = replace(v, data=_turn(np.asarray(v.data, dtype=complex), ax, f, todo))
    return out


def _turn(z: np.ndarray, ax: int, f: np.ndarray, todo: Sequence[Dict[str, Any]]) -> np.ndarray:
    """The complex operations `todo` applied to `z`, whose dimension `ax` is the horizontal axis f."""
    shape = [1] * z.ndim
    shape[ax] = -1
    f = f.reshape(shape)
    for op in todo:
        if op["op"] == "delay":
            z = z * np.exp(2j * np.pi * f * op["tau"])
        elif op["op"] == "rotation":
            z = z * np.exp(1j * np.radians(op["phi"]))
        else:                                              # each line along the horizontal axis
            moved = np.moveaxis(z, ax, -1)
            flat = moved.reshape(-1, moved.shape[-1])
            turned = np.array([row * np.exp(-1j * _principal_angle(row)) for row in flat])
            z = np.moveaxis(turned.reshape(moved.shape), -1, ax)
    return z


class _Turned:
    """A value read by part with the complex operations applied to each part read: the part is
    read with its whole horizontal axis (auto-rotate needs each whole line), turned, then the
    asked points of that axis are picked."""

    def __init__(self, data: Any, ax: int, f: np.ndarray, todo: Sequence[Dict[str, Any]]):
        self._data, self._ax, self._f, self._todo = data, ax, f, list(todo)
        self.shape, self.dtype = data.shape, np.dtype(complex)
        self._source = data._source                        # still "on disk" for lbd (Value._read)

    ndim = property(lambda self: len(self.shape))

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
        arr = self[(slice(None),) * self.ndim]
        return arr if dtype is None else arr.astype(dtype, copy=False)

    def __getitem__(self, key: Any) -> np.ndarray:
        key = key if isinstance(key, tuple) else (key,)
        if any(k is Ellipsis for k in key) or len(key) > self.ndim:
            raise IndexError("a value read by part takes one index per dimension")
        key = key + (slice(None),) * (self.ndim - len(key))
        along = key[self._ax]
        z = np.asarray(self._data[key[:self._ax] + (slice(None),) + key[self._ax + 1:]], dtype=complex)
        pos = sum(1 for k in key[:self._ax] if not isinstance(k, (int, np.integer)))   # f's dimension in z
        z = _turn(z, pos, self._f, self._todo)
        return z[(slice(None),) * pos + (along,)]


def traces_of(d, spec: Dict[str, Any], kind: str) -> Tuple[np.ndarray, np.ndarray]:
    """The plotted (first) value as complex traces × points, and the points' x (stored units)."""
    from .render import _take

    v = d.values[spec["values"][0]]
    if kind == "heatmap":
        z = _take(v, [spec["y"], spec["x"]], spec["index"])
        x = np.asarray(d.axes[spec["x"]].data, dtype=float)
    else:
        along = spec.get("along", spec["x"])
        keep = [along] + ([spec["series"]] if spec.get("series") else [])
        z = _take(v, keep, spec["index"])
        z = z.T if z.ndim == 2 else z[None, :]
        x = np.asarray(d.axes[along].data, dtype=float)
    return np.atleast_2d(np.asarray(z, dtype=complex)), x


def calculate(d, spec: Dict[str, Any], kind: str, ops: Sequence[Dict[str, Any]], index: int, what: str,
              xlim: Sequence[float], traces: Optional[List[int]]) -> Dict[str, Any]:
    """The value for operation `index` (delay τ in s, rotation φ in degrees) that straightens the
    data in x range `xlim` (stored units) of `traces` (None: all), with the complex operations
    above it applied: delay from the slope of the unwrapped phase, rotation from the I/Q points'
    main direction (so the spread lies along Re)."""
    if what not in ("delay", "rotation"):
        raise BadOps("Calculate is for the delay or the rotation")
    data = complex_data(d, spec, ops, upto=index)
    z, x = traces_of(data, spec, kind)
    if not np.iscomplexobj(d.values[spec["values"][0]].data):
        raise BadOps("Calculate needs complex values")
    lo, hi = sorted(float(v) for v in xlim)
    cols = np.flatnonzero((x >= lo) & (x <= hi))
    rows = list(range(z.shape[0])) if traces is None else [t for t in traces if 0 <= t < z.shape[0]]
    part = z[np.ix_(rows, cols)] if rows and cols.size else np.empty((0, 0), complex)
    if not np.isfinite(part).any() or cols.size < 2:
        raise BadOps("not enough points in this range to calculate from")
    if what == "rotation":
        return {"value": -math.degrees(_principal_angle(part.ravel())), "unit": "°"}
    slopes = []
    for row in part:
        ok = np.isfinite(row)
        if ok.sum() >= 2:
            phase = np.unwrap(np.angle(row[ok]))
            slopes.append(np.polyfit(x[cols][ok], phase, 1)[0])
    if not slopes:
        raise BadOps("not enough points in this range to calculate from")
    return {"value": -float(np.mean(slopes)) / (2 * math.pi), "unit": "s"}


def iq_grid(d, spec: Dict[str, Any], kind: str, chosen_rows: Optional[set], bins: int) -> Grid:
    """The complex points of all shown traces counted in the I/Q plane: a map of counts (rows: Q)."""
    v = d.values[spec["values"][0]]
    if not np.iscomplexobj(v.data):
        raise OpError("the I/Q histogram needs complex values")
    z, _ = traces_of(d, spec, kind)
    if chosen_rows is not None:
        z = z[[k for k in range(z.shape[0]) if k in chosen_rows]]
    z = z[np.isfinite(z)]
    if not z.size:
        raise OpError("no points to count")
    span = lambda a: (float(a.min()), float(a.max())) if a.max() > a.min() else (float(a.min()) - 0.5, float(a.min()) + 0.5)
    (r0, r1), (i0, i1) = span(z.real), span(z.imag)
    counts, re_edges, im_edges = np.histogram2d(z.real, z.imag, bins=bins, range=[[r0, r1], [i0, i1]])
    counts = counts.T                                    # rows: Q (imaginary), columns: I (real)
    counts[counts == 0] = np.nan                         # empty bins show as empty
    label = v.label or v.name
    return Grid(a=counts, x=(re_edges[:-1] + re_edges[1:]) / 2, t=(im_edges[:-1] + im_edges[1:]) / 2,
                value=Quantity("Counts", ""), xq=Quantity(f"Re {label} (I)", v.unit),
                tq=Quantity(f"Im {label} (Q)", v.unit), one_to_one=False, kind="heatmap")


# -- a figure's view key `steps`: operations a plugin put there ----------------------------------------

FIGURE_KINDS = ("curve", "heatmap")       # the plot types a figure draws operations on


def check_view(v: Any, kind: str) -> List[Dict[str, Any]]:
    """The view key `steps` for a figure of plot type `kind`: the checked steps (RenderError
    naming what is wrong)."""
    from .view import RenderError

    try:
        steps = check(v, plugins=True)          # a plugin's steps: recorded with plugin and version
    except BadOps as e:
        raise RenderError(f"steps: {e}") from None
    if steps and kind not in FIGURE_KINDS:
        raise RenderError(f"steps: a figure draws operations on curves and heat maps, not on a {kind} plot")
    return steps


def prepared(kind, d, spec: Dict[str, Any], style) -> Tuple[Any, Any, Any]:
    """(plot type, data, model) to draw a resolved view with: `kind.prepare` when the view has no
    operations that are on. With some, the complex ones are applied to the data first, then the
    others to the model; curves may become a map (the I/Q histogram) or a map one curve (an
    average). An operation that can't apply is said (a RenderWarning) and the figure is drawn
    with the ones before it, as Explore does."""
    from . import kinds
    from .render import RenderWarning, _warn

    steps = spec.get("steps") or []
    if not any(s.get("on", True) for s in steps):
        return kind, d, kind.prepare(d, spec, style)
    try:
        data = complex_data(d, spec, steps)
    except BadOps as e:
        from .view import RenderError
        raise RenderError(f"steps: {e}") from None
    model = kind.prepare(data, spec, style)
    base = grid_of_model(model, data, spec, kind.name)
    iq = next((s for s in steps if s["op"] == "iq_histogram" and s.get("on", True)), None)
    start, result = base, None
    if iq is not None:
        try:
            start = iq_grid(data, spec, kind.name, None, iq["bins"])
        except OpError as e:
            result = without_iq(base, steps, iq, str(e))
    if result is None:
        result = run(start, steps, iq_done=start is not base)
    real = not any(np.dtype(d.values[n].dtype).kind == "c" for n in spec["values"])
    for i, (step, note) in enumerate(zip(steps, result.notes)):
        if real and note is None and step.get("on", True) and step["op"] in CORRECTIONS:
            note = "on complex values only: this value is real"
        if note not in (None, "off"):
            _warn(f"operation {i + 1} ({title(step['op'])}): {note}", RenderWarning)
    if not result.applied:
        return kind, data, model
    shared = units_note(result.grid) if result.grid.kind == "curve" else None
    if shared:
        _warn(shared, RenderWarning)
    operated, _ = model_of(model, kind.name, base, result.grid, style.lbd.labels.unit_format)
    if type(operated) is type(model) and getattr(model, "ids", None) and len(operated.lines) == len(model.lines):
        operated.ids, operated.not_chosen = model.ids, model.not_chosen    # the view's `lines` still name them
    return kinds.KINDS["heatmap" if result.grid.kind == "heatmap" else "curve"], data, operated
