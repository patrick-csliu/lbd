"""The tick numbers LBD chooses (plan 28, item 16).

matplotlib chooses ticks and writes their numbers; LBD keeps that, with two changes where LBD
chose the ticks (never on ticks the user typed, never on a locator or formatter a call set):

1. **A log axis over less than a decade** (no power of ten in view, e.g. 6.99 … 7.01 GHz) is
   labelled as a linear axis would be: a few ticks (matplotlib's `MaxNLocator`, as its
   `AutoLocator` chooses them) written as plain numbers ("6.990 6.995 7.000"), with plain minor
   ticks between them and no minor labels. The scale stays log. With a power of ten in view,
   matplotlib's own log ticks and labels, as before. matplotlib on its own labels every minor
   tick there as "m × 10ⁿ" and the labels run together.
2. **Tick labels that would overlap** (long numbers on a narrow figure) are thinned: LBD asks
   for fewer ticks (a smaller `nbins`) until they don't. Where nothing overlaps, the ticks are
   exactly matplotlib's.

Both are decided at every drawing from the axis' view, so zooming (Explore) and typed limits
are followed. `use_lbd_ticks` puts them on the axes LBD drew: it replaces only matplotlib's own
default locators and formatters (by their exact class), so typed ticks (`FixedLocator`), an
axis with element names and a user's `set_major_formatter` keep theirs.

The classes are subclasses of matplotlib's (`AutoLocator`, `LogLocator`,
`LogFormatterSciNotation`), so everything matplotlib does with its own (autoscaling, the
offset text, `nonsingular`) works as before.

**The unit prefix (plan 28a, D1).** LBD draws the file's numbers (Hz, V, s as stored) and shows
the unit prefix in the tick labels: `PrefixFormatter` (a `ScalarFormatter`) and `LogLabels` write
each number × the prefix's factor (6.99e9 Hz as "6.99" under "Frequency (GHz)"). They scale only
`set_locs` and `__call__`, through a view of the axis whose intervals read × the factor, so the
offset text, `ticklabel_format` and `axes.formatter.*` work as on any axis (`format_data`, which
writes the offset text, is not scaled: it would be scaled twice). The drawing marks each axis
with its `Prefix` (`mark_prefix`); `use_prefixes` puts the formatters on, after LBD's ticks, and
again after any later scale or colour norm (Explore), on axes whose formatter is still
matplotlib's default or LBD's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

import matplotlib
import numpy as np
from matplotlib import cbook
from matplotlib import ticker as mticker

# ---- axis formats: how an axis writes its tick numbers (plan 30, 0f) ---------------------------


@dataclass(frozen=True)
class AxisFormat:
    """How an axis writes its tick numbers (the axis settings' Labels; a view's
    `lbd.<kind>.axis_formats`). `formatter(axis, prefix)`: a matplotlib Formatter for `axis`, given
    LBD's mark of its unit (`prefix_of(axis)`, None: none); None: LBD's own, the number with the
    unit prefix (`use_prefixes`). An axis with another format writes the file's numbers its way, so
    its automatic label shows the stored unit (as for a call's `set_major_formatter`)."""

    name: str
    title: str
    formatter: Optional[Callable[[Any, Optional["Prefix"]], Any]] = None


AXIS_FORMATS: Dict[str, AxisFormat] = {}
OWN_FORMAT = "number"          # LBD's own: today's numbers with the unit prefix


def register_format(f: AxisFormat) -> None:
    """Add an axis format (a name can be registered once)."""
    if f.name in AXIS_FORMATS:
        raise ValueError(f"the axis format {f.name!r} is registered twice")
    AXIS_FORMATS[f.name] = f


def listed_formats() -> List[Dict[str, Any]]:
    """The axis formats for the page: name and title (LBD's own first)."""
    return [{"name": f.name, "title": f.title, "kinds": None} for f in list(AXIS_FORMATS.values())]


def use_format(axis: Any, name: str) -> None:
    """Axis format `name` (registered) on `axis`; LBD's own changes nothing."""
    f = AXIS_FORMATS[name]
    if f.formatter is not None:
        axis.set_major_formatter(f.formatter(axis, prefix_of(axis)))


register_format(AxisFormat(OWN_FORMAT, "Number with unit prefix"))

# Neighbouring tick labels need at least this much room between them (a fraction of their font
# size): less, and they read as one number.
LABEL_GAP_EM = 0.3


def short_log_range(vmin: float, vmax: float, base: float = 10.0) -> bool:
    """True when a log axis' view from `vmin` to `vmax` holds no power of `base` (it spans less
    than one decade): such an axis gets plain ticks (item 16)."""
    lo, hi = sorted((float(vmin), float(vmax)))
    if not (lo > 0 and math.isfinite(lo) and math.isfinite(hi)):
        return False
    first = math.ceil(math.log(lo, base) - 1e-9)        # the lowest power of the base at or above lo
    return base ** first > hi * (1 + 1e-9)


# ---- overlapping labels --------------------------------------------------------------------


_SIZES: dict = {}


def _text_size(text: str, prop: Any) -> tuple:
    """(width, height) of a tick label in points, measured as matplotlib draws it (no renderer
    needed). Kept, since the same labels come back at every drawing."""
    key = (text, hash(prop))
    found = _SIZES.get(key)
    if found is None:
        from matplotlib.textpath import text_to_path

        w, h, _ = text_to_path.get_text_width_height_descent(text, prop, ismath=cbook.is_math_text(text))
        if len(_SIZES) > 4096:
            _SIZES.clear()
        found = _SIZES[key] = (w, h)
    return found


def labels_overlap(axis: Any, locs: Sequence[float], labels: Sequence[str]) -> bool:
    """Whether the labels at `locs` (data numbers of `axis`) would run into each other, with
    less than LABEL_GAP_EM of their font size between neighbours. Rotated labels are left to
    matplotlib (False)."""
    shown = [(loc, lab) for loc, lab in zip(locs, labels) if lab]
    if len(shown) < 2 or axis.axes is None:
        return False
    ticks = axis.get_major_ticks(1)
    if not ticks:
        return False
    label = ticks[0].label1 if ticks[0].label1.get_visible() else ticks[0].label2
    if label.get_rotation() % 360 not in (0.0,):
        return False
    prop = label.get_fontproperties()
    ax = axis.axes
    px = ax.get_figure(root=True).dpi / 72              # pixels per point
    along = 0 if axis.axis_name == "x" else 1
    at = np.array([loc for loc, _ in shown], dtype=float)
    other = (ax.get_ylim() if along == 0 else ax.get_xlim())[0]
    xy = np.column_stack([at, np.full(at.size, other)] if along == 0 else [np.full(at.size, other), at])
    with np.errstate(all="ignore"):
        pos = ax.transData.transform(xy)[:, along]
    if not np.all(np.isfinite(pos)):
        return False
    size = np.array([_text_size(lab, prop)[along] for _, lab in shown]) * px
    order = np.argsort(pos)
    pos, size = pos[order], size[order]
    gaps = np.diff(pos) - (size[:-1] + size[1:]) / 2
    return bool(np.any(gaps < LABEL_GAP_EM * prop.get_size_in_points() * px))


def _in_view(axis: Any, locs: np.ndarray) -> np.ndarray:
    lo, hi = sorted(axis.get_view_interval())
    tol = (hi - lo) * 1e-10
    return locs[(locs >= lo - tol) & (locs <= hi + tol)]


def _thinned(locator: mticker.MaxNLocator, vmin: float, vmax: float,
             ticks: Callable[[float, float], np.ndarray], keep: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """`ticks(vmin, vmax)` as matplotlib chooses them, or, when their labels would overlap,
    with fewer intervals (MaxNLocator's `nbins`) until they don't (item 16)."""
    axis = locator.axis
    if axis is None or axis.axes is None:
        return keep(np.asarray(ticks(vmin, vmax), dtype=float))
    formatter = axis.get_major_formatter()
    # matplotlib asks some 50 times per axis and drawing, and choosing ticks is the slow part: so
    # look for the kept answer first. It only changes with these (all quick to read; the label's
    # font and rotation too, which can change while the view stays)
    first = axis.get_major_ticks(1)
    key = (float(vmin), float(vmax), tuple(axis.get_view_interval()), tuple(axis.axes.bbox.bounds),
           axis.axes.get_figure(root=True).dpi, id(formatter), _formatter_state(formatter),
           hash(first[0].label1.get_fontproperties()) if first else None,
           first[0].label1.get_rotation() if first else None)
    kept = getattr(locator, "_lbd_kept", None)
    if kept is not None and kept[0] == key:
        return kept[1].copy()

    def overlap(at: np.ndarray) -> bool:
        shown = _in_view(axis, at)
        return labels_overlap(axis, shown, formatter.format_ticks(list(shown)))

    locs = keep(np.asarray(ticks(vmin, vmax), dtype=float))
    locs = _fewer_if_overlapping(locator, vmin, vmax, ticks, keep, locs, overlap)
    locator._lbd_kept = (key, locs.copy())
    return locs


def _formatter_state(f: Any) -> tuple:
    """What of a formatter changes its labels besides the numbers (ticklabel_format, a factor)."""
    return tuple(repr(getattr(f, k, None)) for k in ("factor", "_useMathText", "_useOffset", "_scientific",
                                                       "_powerlimits", "_usetex", "fmt", "minor"))


def _fewer_if_overlapping(locator, vmin, vmax, ticks, keep, locs, overlap) -> np.ndarray:
    if not overlap(locs):
        return locs
    nbins = max(len(_in_view(locator.axis, locs)) - 2, 1)
    saved = locator._nbins, locator._min_n_ticks
    locator._min_n_ticks = 1                           # down to one labelled tick if need be
    try:
        while nbins >= 1:
            locator._nbins = nbins
            locs = keep(np.asarray(ticks(vmin, vmax), dtype=float))
            if not overlap(locs):
                break
            nbins -= 1
    finally:
        locator._nbins, locator._min_n_ticks = saved
    return locs


class ThinnedLocator(mticker.AutoLocator):
    """matplotlib's AutoLocator, with fewer ticks where their labels would overlap (item 16)."""

    def tick_values(self, vmin, vmax):
        return _thinned(self, vmin, vmax, super().tick_values, lambda locs: locs)


# ---- log axes over less than a decade -------------------------------------------------------


class _PlainOnLog(ThinnedLocator):
    """The plain ticks of a short log range: AutoLocator's, positive only."""

    def tick_values(self, vmin, vmax):
        return _thinned(self, vmin, vmax, super(ThinnedLocator, self).tick_values, lambda locs: locs[locs > 0])


def _view_short(axis: Any, base: float) -> bool:
    return axis is not None and short_log_range(*axis.get_view_interval(), base=base)


class LogTicks(mticker.LogLocator):
    """matplotlib's LogLocator, or over less than a decade a linear axis' few ticks (item 16)."""

    def __init__(self, base: float = 10.0, subs: Any = (1.0,), *, numticks: Any = None):
        super().__init__(base, subs, numticks=numticks)
        self._plain = _PlainOnLog()

    def set_axis(self, axis):
        super().set_axis(axis)
        self._plain.set_axis(axis)

    def tick_values(self, vmin, vmax):
        if short_log_range(vmin, vmax, self._base):
            return self._plain.tick_values(vmin, vmax)
        return super().tick_values(vmin, vmax)


class LogMinorTicks(mticker.LogLocator):
    """matplotlib's minor LogLocator, or over less than a decade plain minor ticks between the
    major ones, as matplotlib's AutoMinorLocator puts them on a linear axis (item 16)."""

    def tick_values(self, vmin, vmax):
        if not short_log_range(vmin, vmax, self._base) or self.axis is None:
            return super().tick_values(vmin, vmax)
        majors = np.unique(self.axis.get_majorticklocs())
        if len(majors) < 2:
            return np.array([])
        step = majors[1] - majors[0]
        ndivs = matplotlib.rcParams["ytick.minor.ndivs" if self.axis.axis_name == "y" else "xtick.minor.ndivs"]
        if ndivs == "auto":
            mantissa = 10 ** (np.log10(step) % 1)
            ndivs = 5 if np.isclose(mantissa, [1, 2.5, 5, 10]).any() else 4
        minor = step / ndivs
        lo, hi = sorted((vmin, vmax))
        locs = np.arange(round((lo - majors[0]) / minor), round((hi - majors[0]) / minor) + 1) * minor + majors[0]
        return self.raise_if_exceeds(locs[locs > 0])


class _ScaledView:
    """An axis whose view and data intervals read × `factor`: what a prefix formatter's matplotlib
    parent sees, so it works out offset, order of magnitude and precision in the numbers shown."""

    def __init__(self, axis: Any, factor: float):
        self._axis, self._factor = axis, factor

    def get_view_interval(self):
        return tuple(np.asarray(self._axis.get_view_interval(), dtype=float) * self._factor)

    def get_data_interval(self):
        return tuple(np.asarray(self._axis.get_data_interval(), dtype=float) * self._factor)

    def __getattr__(self, name):
        return getattr(self._axis, name)


class _Scaling:
    """Runs a formatter's matplotlib method with `self.axis` seen × the factor."""

    factor = 1.0

    def _scaled(self, method, *args):
        axis = self.axis
        if axis is None or self.factor == 1.0:
            return method(*args)
        self.axis = _ScaledView(axis, self.factor)
        try:
            return method(*args)
        finally:
            self.axis = axis


class PrefixFormatter(_Scaling, mticker.ScalarFormatter):
    """matplotlib's ScalarFormatter writing the axis' numbers × `factor` (the unit prefix: Hz
    drawn, GHz shown), so the data stay the file's numbers (plan 28a, D1). Being matplotlib's own
    class, the offset text, `ticklabel_format` and `axes.formatter.*` work as on any axis."""

    def __init__(self, factor: float = 1.0, **kwargs):
        super().__init__(**kwargs)
        self.factor = float(factor)

    def set_locs(self, locs):
        self._scaled(super().set_locs, np.asarray(locs, dtype=float) * self.factor)

    def __call__(self, x, pos=None):
        return super().__call__(x * self.factor, pos)


class LogLabels(_Scaling, mticker.LogFormatterSciNotation):
    """matplotlib's log tick labels ("10⁹", "2 × 10⁹"), or over less than a decade plain numbers
    as a linear axis has them, by LBD's PrefixFormatter (offset text included); minor ticks are
    then not labelled (item 16). Both write the numbers × `factor` (the unit prefix, D1)."""

    def __init__(self, base: float = 10.0, labelOnlyBase: bool = False, minor_thresholds: Any = None,
                 linthresh: Any = None, minor: bool = False, factor: float = 1.0):
        super().__init__(base, labelOnlyBase, minor_thresholds, linthresh)
        self.minor = minor
        self.factor = float(factor)
        self.plain = PrefixFormatter(self.factor)

    def set_axis(self, axis):
        super().set_axis(axis)
        self.plain.set_axis(axis)

    def short(self) -> bool:
        return _view_short(self.axis, self._base)

    def set_locs(self, locs=None):
        if self.short():
            if not self.minor:
                self.plain.set_locs(locs)
            return
        self._scaled(super().set_locs, locs)

    def __call__(self, x, pos=None):
        if self.short():
            return "" if self.minor else self.plain(x, pos)
        return self._scaled(super().__call__, x * self.factor, pos)

    def get_offset(self):
        return self.plain.get_offset() if self.short() and not self.minor else super().get_offset()


# ---- putting them on LBD's axes -------------------------------------------------------------


def _long_axes(ax: Any) -> List[Any]:
    cb = getattr(ax, "_colorbar", None)
    if cb is not None:
        return [cb.long_axis]
    return [ax.xaxis, ax.yaxis]


def _setter(ax: Any, axis: Any, which: str) -> Callable[[Any], None]:
    """Sets one of an axis' locators or formatters; a colour bar's through the colour bar, which
    otherwise puts its own back when it is updated."""
    cb = getattr(ax, "_colorbar", None)
    if cb is not None and axis is cb.long_axis:
        return lambda v: setattr(cb, which, v)
    return {"locator": axis.set_major_locator, "minorlocator": axis.set_minor_locator,
            "formatter": axis.set_major_formatter, "minorformatter": axis.set_minor_formatter}[which]


def use_lbd_ticks(axes: Iterable[Any]) -> None:
    """LBD's ticks (this module) on `axes` (2D axes, a right-hand axis, colour bars; 3D axes are
    left as they are): on each axis whose locators and formatters are still matplotlib's own
    defaults. Call after the scales and norms are set (setting a scale or a colour bar's norm puts
    matplotlib's defaults back) and before typed ticks; calling again is harmless."""
    for ax in axes:
        if getattr(ax, "name", "") == "3d":
            continue
        for axis in _long_axes(ax):
            major, minor = axis.get_major_locator(), axis.get_minor_locator()
            if type(major) is mticker.AutoLocator:
                _setter(ax, axis, "locator")(ThinnedLocator())
            elif type(major) is mticker.LogLocator and axis.get_scale() == "log":
                _setter(ax, axis, "locator")(LogTicks(major._base, major._subs, numticks=major.numticks))
                if type(minor) is mticker.LogLocator:
                    _setter(ax, axis, "minorlocator")(LogMinorTicks(minor._base, minor._subs, numticks=minor.numticks))
                for which, f in (("formatter", axis.get_major_formatter()), ("minorformatter", axis.get_minor_formatter())):
                    if type(f) is mticker.LogFormatterSciNotation:
                        _setter(ax, axis, which)(LogLabels(f._base, f.labelOnlyBase, f.minor_thresholds, f._linthresh,
                                                           minor=which == "minorformatter"))


# ---- the unit prefix on the tick labels (plan 28a, D1) --------------------------------------


@dataclass(frozen=True)
class Prefix:
    """An axis' unit prefix, as LBD's drawing marks it (`mark_prefix`): `factor`, the numbers shown
    per file number (1e-9: Hz drawn, GHz shown); `unit`, the unit shown ("GHz"); `plain_label`,
    the automatic axis label with the stored unit, shown when the axis no longer shows LBD's
    prefix (a call set another formatter: plan 28a §5 step 5), or None when the label was typed
    (it stays as typed)."""

    factor: float
    unit: str = ""
    plain_label: Optional[str] = None


def mark_prefix(axis: Any, factor: float, unit: str, plain_label: Optional[str]) -> None:
    """Mark `axis` (an Axis, a colour bar's long axis) with its unit prefix, for `use_prefixes`."""
    axis._lbd_prefix = Prefix(float(factor), unit, plain_label)


def prefix_of(axis: Any) -> Optional[Prefix]:
    return getattr(axis, "_lbd_prefix", None)


def use_prefix(ax: Any, axis: Any, factor: float) -> bool:
    """LBD's prefix formatter showing `axis`' numbers × `factor`, where its major formatter is
    still matplotlib's default (`ScalarFormatter`) or LBD's (a colour bar's axis through the colour
    bar). False when the axis has another formatter (typed tick labels, element names, a call's
    `set_major_formatter`): it then shows the file's numbers."""
    done = False
    major = axis.get_major_formatter()
    if type(major) is mticker.ScalarFormatter:
        new = PrefixFormatter(factor)
        new.__dict__.update({k: v for k, v in major.__dict__.items() if k != "factor"})   # its rcParams' choices
        _setter(ax, axis, "formatter")(new)
        done = True
    elif isinstance(major, PrefixFormatter):
        major.factor, done = float(factor), True
    for f in (axis.get_major_formatter(), axis.get_minor_formatter()):
        if isinstance(f, LogLabels):
            f.factor = f.plain.factor = float(factor)
            done = True
    return done


def shows_prefix(axis: Any) -> bool:
    """Whether `axis` writes its numbers with LBD's prefix formatter (or has no prefix to show)."""
    p = prefix_of(axis)
    if p is None or p.factor == 1.0:
        return True
    return isinstance(axis.get_major_formatter(), (PrefixFormatter, LogLabels))


def _prefixed_axes(ax: Any) -> List[Any]:
    """The axes of `ax` that may carry a prefix: its x and y axes, a colour bar's long axis."""
    cb = getattr(ax, "_colorbar", None)
    return [cb.long_axis] if cb is not None else [ax.xaxis, ax.yaxis]


def use_prefixes(axes: Iterable[Any]) -> None:
    """The prefix formatters (`use_prefix`) on every axis of `axes` (and their child axes) that the
    drawing marked with a prefix. Call after `use_lbd_ticks`, and again after a scale or a colour
    norm is set (that puts matplotlib's own formatter back)."""
    for ax in axes:
        if getattr(ax, "name", "") == "3d":
            continue
        for axis in _prefixed_axes(ax):
            p = prefix_of(axis)
            if p is not None and p.factor != 1.0:
                use_prefix(ax, axis, p.factor)
        use_prefixes(getattr(ax, "child_axes", []))


def lbd_axes(fig: Any, ax: Any, before: Optional[Iterable[Any]] = None) -> List[Any]:
    """The axes LBD drew for `ax`: `ax`, its right-hand axis and child axes, and every axes of
    `fig` not in `before` (the colour bars made while drawing)."""
    seen = set(before or ())
    out = [ax, *getattr(ax, "child_axes", [])]
    out += [a for a in fig.axes if a not in seen and a not in out]
    return out
