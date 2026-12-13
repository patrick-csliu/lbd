"""Scatter: a marker per point.

Three sources: an axis against a value, a value against a value, Re against Im of a complex value
(`complex="iq"`, the I/Q plane). `color` is an axis (a colour and legend entry per step, or a colour
bar when it has many) or another value. Without `all`, every axis not fixed in `index` keeps all its
points (a figure saved before there was a choice); with `all`, every axis not listed, drawn or
giving the colours is a slider.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

import matplotlib
import matplotlib.colors as mcolors
import numpy as np
from matplotlib.cm import ScalarMappable

from lbd.io import _warn

from . import kinds
from .histogram import BLOCK, _parts, auto_bins, count_bins
from .points import Points, _fixed
from .points import points_of as read_points
from .render import own_choices, readable_dots, units_text, view_scale
from .render import (SCATTER_RASTER_ABOVE, RenderError, RenderWarning, _auto_prefix, _axis_quantity, _check_log,
                     _colorbar, _fits_curve, _is_point, _legend, _legend_label, _map_norm, _mark_axes, _prefixed, _slices,
                     _swept, apply_complex, find_quantity, flat, whole_numbers, whole_range)
from .style import MM, Style

DENSITY_ABOVE = 200_000     # more points than this: LBD Viewer shows how many are in each pixel
# The histograms beside a scatter plot are Explore only (a computation, plan 20.18): their look
SIDES_SIZE_MM = 14.0       # height of the histograms beside the plot
SIDES_ALPHA = 0.7          # opacity of their bars
SHORT_FOR_COLOURS = 32       # an axis with names for its points and at most this many gives a new scatter its colours (20.5c)
# A scatter plot's own choices (the view's lbd.scatter): the histograms beside it (Explore only)
OPTIONS = {"sides": (lambda v: isinstance(v, bool), "sides must be true or false")}


@dataclass
class ScatterModel:
    """A scatter plot worked out from the data: what `draw_scatter` draws, in the file's numbers
    (as stored, after the complex mode: plan 28a, D1); `prefix` holds the unit prefix the tick
    labels show per axis (x, y, color), as a CurveModel's.

    `series`: (x, y, label) of each value. `index`: per series, each point's stored index on every
    dimension. `groups`: colour by a short axis: (mask, label) per step. `cvals`: colour by a long
    axis or a value: a number per point, with `cnorm`, `cmap` and `c_label`."""

    series: List[Tuple[np.ndarray, np.ndarray, str]]
    index: List[Dict[str, np.ndarray]]
    groups: Optional[List[Tuple[np.ndarray, str]]]
    cvals: Optional[np.ndarray]
    cnorm: Optional[mcolors.Normalize]
    cmap: Optional[str]
    xf: float
    yf: float
    x_label: str
    y_label: str
    c_label: str
    x_scale: str
    y_scale: str
    equal: bool
    auto_axes: List[Tuple[str, str]]
    ylim: Optional[Tuple[Optional[float], Optional[float]]] = None
    x_text: Tuple[str, str] = ("", "")          # what x, y and the colours are: label and stored unit
    y_text: Tuple[str, str] = ("", "")
    c_text: Tuple[str, str] = ("", "")
    cf: float = 1.0                             # drawn numbers of `cvals` per stored number: 1 (D1)
    # x and y at every slider position (file's numbers), when asked for (`whole_span`): one prefix
    # and one range while a slider moves (16.49)
    whole: Optional[Tuple[Tuple[float, float], Tuple[float, float]]] = None
    # each axis' unit as shown (with its prefix), for the Figure page (shown_axes; F-2200)
    units: Dict[str, str] = field(default_factory=dict)
    iq: bool = False                            # the I/Q plane: Re and Im of one value, so the same unit
    # per axis (x, y, color): the numbers shown per file number (the unit prefix), and the automatic
    # label with the stored unit (shown when a call gives the axis another formatter)
    prefix: Dict[str, float] = field(default_factory=dict)
    plain: Dict[str, str] = field(default_factory=dict)
    alpha: Optional[float] = None               # the view's mappable.alpha (points coloured by numbers)


def _numbers(v: Any, points: Points, mode: str) -> Tuple[np.ndarray, str, str]:
    """The points of a value as shown, 1-D: (numbers, label, unit). On the value's own shape, so that
    an unwrapped phase runs along its first dimension, as a figure always did."""
    numbers, label, unit = apply_complex(points.data.reshape(points.shape), v.label, v.unit, mode)
    return np.ravel(numbers), label, unit


def _axis_of(d: Any, v: Any, name: str) -> Any:
    """The axis `name` with its real label and unit: an axis group's are the owner's."""
    owner = getattr(v, "_owner", None)
    if owner is not None and getattr(d.axes.get(name), "group", None) is not None and name in owner.axes:
        return owner.axes[name]
    return d.axes[name]


@dataclass
class Span:
    """The lowest and highest x, y and colour number of points too many to hold (stored units)."""

    x: Tuple[float, float] = (0.0, 1.0)
    y: Tuple[float, float] = (0.0, 1.0)
    c: Tuple[float, float] = (0.0, 1.0)


def _no_points(v: Any) -> Points:
    """No points, for a model made from a `Span`: its labels, units and colours, not its numbers."""
    none = np.zeros(0, dtype=np.int64)
    return Points(np.zeros(0, dtype=complex if v.dtype.startswith("complex") else float),
                  {a: np.zeros(0) for a in v.axes}, {a: none for a in v.axes}, (0,))


def _steps_of(v: Any, sel: Tuple[Any, ...], axis: str, shape: Tuple[int, ...]) -> np.ndarray:
    """The stored index on `axis` of each number of the part `v[sel]`, 1-D."""
    i = v.axes.index(axis)
    at = np.arange(v.shape[i])[sel[i]]
    if np.ndim(at) == 0:
        return np.full(int(np.prod(shape, dtype=np.int64)), int(at))
    kept = [j for j, s in enumerate(sel) if not isinstance(s, (int, np.integer))]
    view = [1] * len(kept)
    view[kept.index(i)] = at.size
    return np.broadcast_to(at.reshape(view), shape).ravel()


def iter_points(d: Any, spec: Dict[str, Any], block: int = BLOCK) -> Iterator[Tuple[int, np.ndarray, np.ndarray, Optional[np.ndarray], Optional[np.ndarray]]]:
    """Every point shown, part by part, never a whole value: (series, x, y, Colour by step or None,
    colour number or None), in stored units."""
    d = element_values(flat(d))       # a vector's elements: values of their own (19.16)
    mode = spec["complex"]
    colour = spec.get("color")
    if colour == "none":
        colour = None
    for k, name in enumerate(spec["values"]):
        v = d.values[name]
        index = _fixed(v, spec)
        kept = [i for i, a in enumerate(v.axes) if a not in index]
        where = {i: index[a] for i, a in enumerate(v.axes) if a in index}
        for part in _parts(v.shape, kept, where, block, False):
            sel = tuple(part.get(i, slice(None)) for i in range(len(v.axes)))
            arr = np.asarray(v._read(sel))

            def shown(value: Any, how: str) -> np.ndarray:
                return np.ravel(apply_complex(np.asarray(value._read(sel)), value.label, value.unit, how, axis=-1)[0])

            if mode == "iq":
                x, y = arr.real.ravel(), arr.imag.ravel()
            else:
                y = np.ravel(apply_complex(arr, v.label, v.unit, mode, axis=-1)[0])
                if spec["x"] in d.values:
                    x = shown(d.values[spec["x"]], mode)
                else:
                    x = np.asarray(d.axes[spec["x"]].data, dtype=float)[_steps_of(v, sel, spec["x"], arr.shape)]
            step = number = None
            if colour in d.values:
                number = shown(d.values[colour], mode if mode != "iq" else "abs")
            elif colour:
                step = _steps_of(v, sel, colour, arr.shape)
                number = np.asarray(d.axes[colour].data, dtype=float)[step]
            yield k, x, y, step, number


def prepare_scatter(d: Any, spec: Dict[str, Any], style: Style, big: Optional[Span] = None, whole_span: bool = False,
                    **kw: Any) -> ScatterModel:
    """`big`: the numbers' ends, for points too many to hold: the model has no points then (LBD
    Viewer counts them per pixel, part by part). `whole_span`: the unit prefixes are chosen from
    the numbers at every slider position, not only the ones shown, so they stay while a slider
    moves (Explore, 16.49); the model's `whole` then holds their ranges."""
    d = element_values(flat(d))       # a vector's elements: values of their own (19.16)

    def points_of(d_: Any, spec_: Dict[str, Any], name: str) -> Points:
        return _no_points(d_.values[name]) if big is not None else read_points(d_, spec_, name)

    mode = spec["complex"]
    first = d.values[spec["values"][0]]
    raw: List[Tuple[np.ndarray, np.ndarray, str]] = []
    index: List[Dict[str, np.ndarray]] = []
    points = points_of(d, spec, first.name)
    if mode == "iq":
        raw.append((points.data.real, points.data.imag, first.label))
        index.append(points.stored)
        xlab, xunit, ylab, yunit = f"Re {first.label}", first.unit, f"Im {first.label}", first.unit
        xq = yq = find_quantity(style, first.name, first.label, "iq")
    else:
        x = spec["x"]
        labels, units = [], []
        for name in spec["values"]:
            v = d.values[name]
            p = points if name == first.name else points_of(d, spec, name)
            yarr, lab, unit = _numbers(v, p, mode)
            if x in d.values:
                xv = d.values[x]
                xarr, xlab, xunit = _numbers(xv, points_of(d, spec, x), mode)
            else:
                axis = _axis_of(d, v, x)
                xarr, xlab, xunit = np.asarray(p.coords[x], dtype=float), axis.label, axis.unit
            raw.append((xarr, yarr, lab))
            index.append(p.stored)
            labels.append(lab)
            units.append(unit)
        ylab = labels[0] if len(set(labels)) == 1 else "Value"
        if len(set(units)) > 1:
            _warn(f"the values have different units ({units_text(units)}); the vertical axis shows no unit", RenderWarning)
        yunit = units[0] if len(set(units)) == 1 else ""
        xq = _axis_quantity(style, d, x)
        yq = find_quantity(style, first.name, first.label, mode if first.dtype.startswith("complex") else None)

    stored_x, stored_y = xunit, yunit
    all_x = np.concatenate([s[0] for s in raw]) if big is None else np.asarray(big.x)
    all_y = np.concatenate([s[1] for s in raw]) if big is None else np.asarray(big.y)
    whole = None
    if whole_span and big is None:
        if mode == "iq":
            held = first.data if isinstance(first.data, np.ndarray) else None
            wx = None if held is None else np.ravel(held.real).astype(float)
            wy = None if held is None else np.ravel(held.imag).astype(float) if np.iscomplexobj(held) else np.zeros(1)
            wys = [wy]
        else:
            x = spec["x"]
            wx = whole_numbers(d.values[x], mode) if x in d.values else np.asarray(_axis_of(d, first, x).data, dtype=float)
            wys = [whole_numbers(d.values[n], mode) for n in spec["values"]]
        xr, yr = whole_range([wx]), whole_range(wys)
        whole = (xr, yr) if xr and yr else None
    if whole is not None:                  # the prefixes from every slider position
        all_x, all_y = np.array(whole[0]), np.array(whole[1])
    # The file's numbers are drawn; the tick labels show them with a unit prefix (plan 28a, D1)
    auto = style.lbd.labels.auto_prefix
    if mode == "iq":  # one prefix for both axes keeps the I/Q plane undistorted
        both = np.concatenate([all_x, all_y])
        xp, xshown, x_label, x_plain = _prefixed(both, xunit, xq, auto, xlab, style)
        yp, yshown, y_label, y_plain = _prefixed(both, yunit, yq, auto, ylab, style)
        auto_axes = [(first.name, xshown)] if _auto_prefix(xq, xunit, auto) else []
    else:
        xp, xshown, x_label, x_plain = _prefixed(all_x, xunit, xq, auto, xlab, style)
        yp, yshown, y_label, y_plain = _prefixed(all_y, yunit, yq, auto, ylab, style)
        auto_axes = [(n, u) for n, q, unit, u in ((spec["x"], xq, xunit, xshown), (first.name, yq, yunit, yshown))
                     if _auto_prefix(q, unit, auto)]
    prefix, units, plain = {"x": xp, "y": yp}, {"x": xshown, "y": yshown}, {"x": x_plain, "y": y_plain}

    mappable = spec.get("mappable") or {}
    cvals = cnorm = cmap = groups = None
    clabel = ""
    c_text = ("", "")
    c = spec.get("color")
    if c and c != "none":
        cq = _axis_quantity(style, d, c)
        fixed_scale = cq.vmin is not None or cq.vmax is not None or cq.cmap is not None
        if c in d.axes and len(d.axes[c].data) <= len(style.colors) and not fixed_scale:
            ca = d.axes[c]
            groups = [(points.stored[c] == k, _legend_label(ca, val, k)) for k, val in enumerate(ca.data)]
        else:
            if c in d.axes:
                cvals = np.asarray(points.coords.get(c, np.asarray(d.axes[c].data)[points.stored[c]]))
                cname, clab, cunit, cmode = c, d.axes[c].label, d.axes[c].unit, None
            else:
                cv = d.values[c]
                cmode = mode if mode != "iq" else "abs"
                cvals, clab, cunit = _numbers(cv, points_of(d, spec, c), cmode)
                cname = c
                cmode = cmode if cv.dtype.startswith("complex") else None
            q = find_quantity(style, cname, clab, cmode)
            c_text = (clab, cunit)
            cspan = cvals if big is None else np.asarray(big.c)
            fixed = q.vmin is not None or q.vmax is not None         # (a fixed range keeps the stored unit, as a map's)
            cp, cshown, clabel, c_plain = _prefixed(cspan, cunit, q, auto and not fixed, clab, style)
            prefix["color"], units["color"], plain["color"] = cp, cshown, c_plain
            cnorm = _map_norm(q, spec)                   # the view's mappable over the quantity's scale
            if big is not None:
                cnorm.autoscale_None(cspan)
            cmap = mappable.get("cmap") or q.cmap or style.rc("image.cmap")
    if mappable and cvals is None:
        _warn(f"mappable ({', '.join(mappable)}) isn't used: the points aren't coloured by numbers here "
              f"({'a colour per step of ' + repr(c) if groups is not None else 'no colours chosen'})", RenderWarning)

    x_scale = view_scale(spec, "axes", "xscale") or "linear"
    y_scale = view_scale(spec, "axes", "yscale") or ("log" if yq.scale == "log" and mode != "iq" else "linear")
    if x_scale == "log":
        _check_log(all_x, "the horizontal axis")
    if y_scale == "log":
        _check_log(all_y, "the vertical axis")
    ylim = None
    if mode != "iq" and (yq.vmin is not None or yq.vmax is not None):
        ylim = (yq.vmin, yq.vmax)
    axes = spec.get("axes") or {}
    return ScatterModel(
        series=raw, index=index, groups=groups, cvals=cvals, cnorm=cnorm, cmap=cmap,
        xf=1.0, yf=1.0, x_label=x_label, y_label=y_label, c_label=clabel, x_scale=x_scale, y_scale=y_scale,
        equal=axes.get("aspect") == "equal" and axes.get("adjustable") == "datalim",
        auto_axes=auto_axes, ylim=ylim, x_text=(xlab, stored_x), y_text=(ylab, stored_y), c_text=c_text,
        units=units, prefix=prefix, plain=plain, alpha=mappable.get("alpha"),
        iq=mode == "iq", whole=whole)


def draw_scatter(fig: Any, ax: Any, model: ScatterModel, d: Any, spec: Dict[str, Any], style: Style,
                 image: Optional[np.ndarray] = None, top: int = 2) -> Any:
    """Draw a ScatterModel: markers, a colour per group or a colour bar. Returns the artists.
    `image` replaces the markers by a picture of the plot area's pixels (`density_image`, `top`
    points in the fullest pixel): returns it and the colour bar's mappable."""
    if image is not None:
        drawn, bar = _draw_density(fig, ax, model, style, image, top)
        label = (model.c_label if model.cvals is not None else "Points per pixel") if bar is not None else ""
        _finish(fig, ax, model, d, spec, style, bar, label)
        return drawn, bar
    kw = style.kw("scatter")            # the marker and its edge colour: rcParams scatter.*
    mappable = None
    drawn = []
    several = len(model.series) > 1
    for x, y, lab in model.series:
        raster = x.size > SCATTER_RASTER_ABOVE
        if model.groups is not None:
            for k, (mask, glab) in enumerate(model.groups):
                drawn.append(ax.scatter(x[mask], y[mask], color=style.colors[k], rasterized=raster,
                                        label=f"{lab}, {glab}" if several else glab, **kw))
        elif model.cvals is not None:
            alpha = {"alpha": model.alpha} if model.alpha is not None else {}
            mappable = ax.scatter(x, y, c=model.cvals, cmap=model.cmap, norm=model.cnorm, label=lab, rasterized=raster,
                                  **{**kw, **alpha})
            drawn.append(mappable)
        else:
            drawn.append(ax.scatter(x, y, label=lab, rasterized=raster, **kw))
    _finish(fig, ax, model, d, spec, style, mappable, model.c_label)
    return drawn


def after_view(fig: Any, ax: Any, model: ScatterModel, spec: Dict[str, Any], style: Style) -> None:
    """Once the view's limits and calls are on (plan 28a §5): the histograms beside the plot, of
    the points in those limits, when asked for (`lbd.scatter.sides`)."""
    if own_choices(spec, "scatter").get("sides"):
        draw_sides(fig, ax, model, spec, style)


def _finish(fig: Any, ax: Any, model: ScatterModel, d: Any, spec: Dict[str, Any], style: Style, mappable: Any,
            label: str) -> None:
    ax.set_xlabel(model.x_label)
    ax.set_ylabel(model.y_label)
    ax.set_xscale(model.x_scale)
    ax.set_yscale(model.y_scale)
    _mark_axes(ax, model)
    if model.ylim is not None:
        ax.set_ylim(*model.ylim)
    if mappable is not None:
        # the colours' unit prefix, when they show numbers (not "Points per pixel")
        colour = ((model.prefix["color"], model.units.get("color", ""), model.plain.get("color"))
                  if "color" in model.prefix and label == model.c_label else None)
        _colorbar(fig, mappable, ax, style, label, spec=spec, prefix=colour)
    else:
        _legend(ax, style)


# ---- many points: how many are in each pixel --------------------------------------------------

@dataclass
class Density:
    """Points per pixel of a view, rows bottom to top. `counts`: per colour (group or value), with
    its `colours`. `sums`: colour by a value: the sum of that value per pixel."""

    counts: List[np.ndarray]
    colours: List[str]
    sums: Optional[np.ndarray]
    note: str
    sides: Optional[Dict[str, Any]] = None      # counted in the same pass, when from a file

    @property
    def total(self) -> np.ndarray:
        return np.sum(self.counts, axis=0)


def _pixel(v: np.ndarray, lim: Tuple[float, float], size: int, scale: str) -> np.ndarray:
    """The pixel column (or row) of each number; -1 outside the view."""
    with np.errstate(invalid="ignore", divide="ignore"):
        if scale == "log":
            v, lim = np.log10(v), tuple(np.log10(lim))
        at = (v - lim[0]) / (lim[1] - lim[0]) * size
    ok = (at >= 0) & (at <= size)                      # (NaN is neither)
    return np.where(ok, np.minimum(at, size - 1), -1).astype(np.int64)


def groups_of(model: ScatterModel, colours: List[str]) -> List[Tuple[int, Optional[np.ndarray], str, str]]:
    """What gets a colour of its own: (series, mask or None, colour, label)."""
    several = len(model.series) > 1
    out = []
    for k, (_, _, lab) in enumerate(model.series):
        if model.groups is None:
            out.append((k, None, colours[k % len(colours)], lab))
        else:
            out += [(k, mask, colours[g % len(colours)], f"{lab}, {glab}" if several else glab)
                    for g, (mask, glab) in enumerate(model.groups)]
    return out


def density(model: ScatterModel, xlim: Tuple[float, float], ylim: Tuple[float, float], width: int, height: int,
            scales: Tuple[str, str], colours: List[str]) -> Density:
    """Every point in the view counted into its pixel: none is dropped."""
    counts, used = [], []
    sums = np.zeros(width * height) if model.cvals is not None else None
    for k, mask, colour, _ in groups_of(model, colours):
        x, y, _ = model.series[k]
        ix, iy = _pixel(x, xlim, width, scales[0]), _pixel(y, ylim, height, scales[1])
        keep = (ix >= 0) & (iy >= 0) if mask is None else (ix >= 0) & (iy >= 0) & mask
        where = iy[keep] * width + ix[keep]
        counts.append(np.bincount(where, minlength=width * height).reshape(height, width))
        used.append(colour)
        if sums is not None:
            good = np.isfinite(model.cvals[keep])
            sums += np.bincount(where[good], weights=model.cvals[keep][good], minlength=width * height)
    return Density(counts, used, None if sums is None else sums.reshape(height, width), counted_note(counts))


def counted_note(counts: List[np.ndarray]) -> str:
    return f"{sum(int(c.sum()) for c in counts):,} points: each pixel shows how many are there"


# ---- histograms of the points in view ----------------------------------------------------------

SIDE_BINS = 100             # the most bins of a side histogram (a strip is about this many pixels)
FEWEST_SIDE_BINS = 2
FILE_SIDE_BINS = 64         # counted from the file: the bins come before the numbers, so a fixed count


def side_edges(lim: Tuple[float, float], scale: str, bins: int) -> np.ndarray:
    """Bins over a view: on a log axis even in the logarithm, so a bar's height is what counts."""
    if scale == "log":
        return 10.0 ** count_bins([], bins, tuple(np.log10(lim)))[0]
    return count_bins([], bins, lim)[0]


def _in_log(v: np.ndarray, scale: str) -> np.ndarray:
    return np.log10(v[v > 0]) if scale == "log" else v


def _span(lim: Tuple[float, float], scale: str) -> float:
    """How long a view is along an axis: in the logarithm on a log axis."""
    lo, hi = sorted(lim)
    if scale == "log":
        return float(np.log10(hi) - np.log10(lo)) if lo > 0 else 0.0
    return float(hi - lo)


def side_width(values: List[np.ndarray], lim: Tuple[float, float], scale: str) -> float:
    """The bin width that suits every group: each group's own Freedman-Diaconis width (Sturges over
    the view when its IQR is 0), the finest of them; so two clouds apart don't widen the bins, as
    their gap would widen one IQR of all the points. In plot units (in the logarithm on a log axis)."""
    span = _span(lim, scale)
    found = []
    for v in values:
        numbers = _in_log(np.asarray(v, dtype=float), scale)
        numbers = numbers[np.isfinite(numbers)]
        if numbers.size:
            found.append(span / auto_bins(numbers, most=10 ** 9, span=(0.0, span)))
    return min(found) if found else span / FEWEST_SIDE_BINS


def _bins_of(span: float, width: float, most: int) -> int:
    if not width > 0 or not np.isfinite(width):
        return FEWEST_SIDE_BINS
    return int(min(max(round(span / width), FEWEST_SIDE_BINS), most))


def _shared(model: ScatterModel, scales: Tuple[str, str]) -> bool:
    """Whether both sides get the same bin width: the I/Q plane, or both axes in the same unit (and
    the same kind of scale), so that the two histograms can be compared."""
    if scales[0] != scales[1]:
        return False
    return model.iq or bool(model.x_text[1]) and model.x_text[1] == model.y_text[1]


def _stored(model: ScatterModel, scales: Tuple[str, str]) -> Tuple[float, float]:
    """Plot units per stored unit of a width, per side (a logarithm's width has no unit)."""
    return tuple(1.0 if s == "log" else f for s, f in zip(scales, (model.xf, model.yf)))  # type: ignore[return-value]


def check_side_bins(bins: Any) -> Any:
    if bins == "auto":
        return bins
    if isinstance(bins, (bool, np.bool_)) or not isinstance(bins, (int, np.integer)) \
            or not FEWEST_SIDE_BINS <= bins <= SIDE_BINS:
        raise ValueError(f"the side histograms' bins are auto or a whole number from {FEWEST_SIDE_BINS} to "
                         f"{SIDE_BINS}, not {bins!r}")
    return int(bins)


def file_side_bins(model: ScatterModel, xlim: Tuple[float, float], ylim: Tuple[float, float],
                   scales: Tuple[str, str], bins: Any = "auto") -> Tuple[int, int]:
    """How many bins each side gets when the points are counted from the file: the bins must be
    known before the numbers are read, so Auto is `FILE_SIDE_BINS` on each side, or the same width
    on both (the longer side's) when they share it; a number is used on both sides."""
    bins = check_side_bins(bins)
    if bins != "auto":
        return bins, bins
    if not _shared(model, scales):
        return FILE_SIDE_BINS, FILE_SIDE_BINS
    f = _stored(model, scales)
    spans = [_span(lim, s) / k for lim, s, k in ((xlim, scales[0], f[0]), (ylim, scales[1], f[1]))]
    width = max(spans) / FILE_SIDE_BINS
    return _bins_of(spans[0], width, FILE_SIDE_BINS), _bins_of(spans[1], width, FILE_SIDE_BINS)


def side_bins(values: List[np.ndarray], lim: Tuple[float, float], scale: str, bins: int) -> Dict[str, Any]:
    """{edges, counts: per group} of numbers in view, in `bins` bins over the view."""
    edges = side_edges(lim, scale, bins)
    return {"edges": edges, "counts": [count_bins(v, edges)[1] for v in values]}


def side_counts(model: ScatterModel, xs: List[np.ndarray], ys: List[np.ndarray], xlim: Tuple[float, float],
                ylim: Tuple[float, float], scales: Tuple[str, str], bins: Any = "auto") -> Tuple[int, int]:
    """How many bins each side gets for these numbers in view (plot units). `bins`: "auto" or a
    number from 2 to 100, used on both sides. Auto: `side_width` per side; with a shared width
    (`_shared`) the finer of the two on both sides, compared in stored units. 2 to 100 bins a side;
    a width so fine that the longer side would need more is widened to fit it."""
    bins = check_side_bins(bins)
    if bins != "auto":
        return bins, bins
    spans = (_span(xlim, scales[0]), _span(ylim, scales[1]))
    wx, wy = side_width(xs, xlim, scales[0]), side_width(ys, ylim, scales[1])
    if not _shared(model, scales):
        return _bins_of(spans[0], wx, SIDE_BINS), _bins_of(spans[1], wy, SIDE_BINS)
    fx, fy = _stored(model, scales)
    width = max(min(wx / fx, wy / fy), max(spans[0] / fx, spans[1] / fy) / SIDE_BINS)      # stored units
    return _bins_of(spans[0], width * fx, SIDE_BINS), _bins_of(spans[1], width * fy, SIDE_BINS)


def sides(model: ScatterModel, xlim: Tuple[float, float], ylim: Tuple[float, float], scales: Tuple[str, str],
          colours: List[str], bins: Any = "auto") -> Dict[str, Any]:
    """Histograms of the points in view (both limits applied), per group: `x`, `y`, `labels`,
    `colours`. `bins`: "auto" (`side_counts`) or how many on each side."""
    xs, ys, labels, used = [], [], [], []
    (xlo, xhi), (ylo, yhi) = sorted(xlim), sorted(ylim)
    for k, mask, colour, label in groups_of(model, colours):
        x, y, _ = model.series[k]
        with np.errstate(invalid="ignore"):
            seen = (x >= xlo) & (x <= xhi) & (y >= ylo) & (y <= yhi)
        if mask is not None:
            seen &= mask
        xs.append(x[seen])
        ys.append(y[seen])
        labels.append(label)
        used.append(colour)
    nx, ny = side_counts(model, xs, ys, xlim, ylim, scales, bins)
    return {"x": side_bins(xs, xlim, scales[0], nx), "y": side_bins(ys, ylim, scales[1], ny), "labels": labels,
            "colours": used}


def draw_sides(fig: Any, ax: Any, model: ScatterModel, spec: Dict[str, Any], style: Style) -> Tuple[Any, Any]:
    """Histograms of the points in the figure's limits, above and beside the plot, on its axes:
    bars for one group, outlines for several. Returns the two axes. Equal axes (`axes.aspect` with
    `adjustable` "datalim") keep their aspect by the box: matplotlib allows no "datalim" on axes
    shared both ways, as the strips are."""
    if ax.get_aspect() != "auto" and ax.get_adjustable() == "datalim":
        ax.set_aspect(ax.get_aspect(), adjustable="box", anchor="SW")     # (the strips go above and to the right of it)
    ax.apply_aspect()
    found = sides(model, ax.get_xlim(), ax.get_ylim(), (ax.get_xscale(), ax.get_yscale()), style.colors)
    width_mm, height_mm = (v / MM for v in fig.get_size_inches())
    top = ax.inset_axes([0, 1.03, 1, SIDES_SIZE_MM / height_mm * 1.3], sharex=ax)
    right = ax.inset_axes([1.03, 0, SIDES_SIZE_MM / width_mm * 1.3, 1], sharey=ax)
    one = len(found["colours"]) == 1
    for strip, bins, orientation in ((top, found["x"], "vertical"), (right, found["y"], "horizontal")):
        for counts, colour, label in zip(bins["counts"], found["colours"], found["labels"]):
            if one:
                strip.stairs(counts, bins["edges"], orientation=orientation, fill=True, color=colour, alpha=SIDES_ALPHA,
                             linewidth=0)
            else:
                strip.stairs(counts, bins["edges"], orientation=orientation, color=colour, linewidth=style.rc("lines.linewidth"))
    top.tick_params(labelbottom=False, labelleft=False, left=False, bottom=False, top=False, right=False, which="both")
    right.tick_params(labelbottom=False, labelleft=False, left=False, bottom=False, top=False, right=False, which="both")
    top.set_ylim(bottom=0)
    right.set_xlim(left=0)
    _make_room(fig, ax)
    return top, right


def _make_room(fig: Any, ax: Any) -> None:
    """The strips take the room a legend and a colour bar had: the legend goes under the figure, a
    colour bar a little away, and the top strip's frame stays inside the picture."""
    legend = ax.get_legend()
    if legend is not None:
        handles, labels = ax.get_legend_handles_labels()
        legend.remove()
        short = [label.split(" = ", 1)[-1] for label in labels]      # (one row, under a narrow figure)
        readable_dots(fig.legend(handles, short, loc="outside lower center", ncols=len(labels)))
    for other in fig.axes:
        info = getattr(other, "_colorbar_info", None)
        if info:
            info["pad"] = max(info["pad"], 0.04)
    engine = fig.get_layout_engine()
    if engine is not None and hasattr(engine, "set"):
        engine.set(rect=(0, 0, 1, 0.95 if ax.get_aspect() != "auto" else 0.985))


def _visibility(n: np.ndarray) -> np.ndarray:
    """Opacity from a pixel's count: on a log scale, and a pixel with one point stays visible."""
    top = max(int(n.max()), 2)
    return np.where(n > 0, 0.35 + 0.65 * np.log(np.maximum(n, 1)) / np.log(top), 0.0)


def density_image(model: ScatterModel, found: Density) -> np.ndarray:
    """The RGBA picture of a Density (float, 0 to 1). Colour by a value: the mean there; several
    groups: their colours, mixed by each one's share of the pixel."""
    total = found.total
    out = np.zeros(total.shape + (4,))
    out[..., 3] = _visibility(total)
    if found.sums is not None:
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = found.sums / total
        norm = model.cnorm
        if norm.vmin is None or norm.vmax is None:
            norm.autoscale_None(np.ma.masked_invalid(model.cvals))
        out[..., :3] = matplotlib.colormaps[model.cmap](norm(np.ma.masked_invalid(mean)))[..., :3]
        return out
    safe = np.maximum(total, 1)
    for n, colour in zip(found.counts, found.colours):
        out[..., :3] += (n / safe)[..., None] * np.asarray(mcolors.to_rgb(colour))
    return out


def _draw_density(fig: Any, ax: Any, model: ScatterModel, style: Style, image: np.ndarray, top: int) -> Tuple[Any, Any]:
    """The picture on the axes box (as a map's), a legend for groups, or a colour bar: the value's,
    or Points per pixel. Returns the picture and the colour bar's mappable (None: a legend)."""
    drawn = ax.imshow(image, extent=(0, 1, 0, 1), transform=ax.transAxes, origin="lower",
                      interpolation="nearest", aspect="auto", zorder=1)
    colours = groups_of(model, style.colors)
    if model.cvals is not None:
        return drawn, ScalarMappable(norm=model.cnorm, cmap=model.cmap)
    if len(colours) > 1:
        for _, _, colour, label in colours:
            ax.scatter([], [], color=colour, label=label)
        return drawn, None
    faint = mcolors.to_rgba(colours[0][2], 0.35)
    scale = mcolors.LinearSegmentedColormap.from_list("points", [faint, mcolors.to_rgba(colours[0][2], 1.0)])
    return drawn, ScalarMappable(norm=mcolors.LogNorm(1, max(top, 2)), cmap=scale)


def element_names(v: Any) -> List[str]:
    """The names a vector data point's elements get as values of their own in a scatter plot:
    `bloch.x`, `bloch.y`, `bloch.z` (its elements' texts, else 1, 2, 3)."""
    texts = (v.elements[0] if getattr(v, "elements", None) and v.elements[0] else None) or         [str(k + 1) for k in range(v.point_shape[0])]
    return [f"{v.name}.{t}" for t in texts]


def element_values(d: Any) -> Any:
    """`d` (a flat view) with each element of a vector data point as a value of its own over the
    sweep (plan 19, 19.16): scatter draws one element against another (`bloch.x` against
    `bloch.z`), coloured by the sweep. The vector stays; values without one are shared."""
    import copy
    import dataclasses

    vectors = [v for v in d.values.values() if len(getattr(v, "point_shape", ()) or ()) == 1
               and v.axes and getattr(d.axes.get(v.axes[-1]), "point_of", None)]
    if not vectors:
        return d
    out = copy.copy(d)
    out.values = dict(d.values)
    for v in vectors:
        texts = [n.split(".", 1)[1] for n in element_names(v)]
        sweep = list(v.axes[:-1])
        for k, (name, text) in enumerate(zip(element_names(v), texts)):
            if name in d.values:
                continue
            out.values[name] = dataclasses.replace(
                v, name=name, label=f"{v.label} {text}", axes=sweep, dims=[(a,) for a in sweep],
                data=None if v.data is None else np.asarray(v.data)[..., k],
                measured=None if v.measured is None else np.asarray(v.measured)[..., k],
                shape=tuple(v.shape[:-1]), point_shape=(), elements=[], point_labels=[])
    return out


def resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec=None) -> Dict[str, Any]:
    file_spec = file_spec or {}
    first = d.values[values[0]]
    vector_x = None
    if len(getattr(first, "point_shape", ()) or ()) == 1:
        # a vector per point: one element against another (19.16), at first the second against
        # the first, coloured by the sweep
        names = [n for n in element_names(first) if n in d.values]
        if not names:
            raise RenderError(f"'{first.name}' holds a vector per point; Scatter draws its elements against "
                              "each other in a view made for it (lbd.plot does this by itself)")
        values = out["values"] = [names[min(1, len(names) - 1)]]
        vector_x = names[0]
        first = d.values[values[0]]
    axes = list(first.axes)
    same_shape = [n for n, v in d.values.items() if v.axes == axes]   # values usable point by point
    if out["complex"] == "iq":
        if not first.dtype.startswith("complex"):
            raise RenderError(f"'{first.name}' is not complex; the I/Q plane needs complex data")
        if warn_unused:
            ignored = [k for k in ("x",) if spec.get(k) not in (None, "")]
            if len(values) > 1:
                ignored.append(f"values {values[1:]}")
            if ignored:
                _warn(f"the I/Q plane plots one complex value against itself; {', '.join(ignored)} ignored",
                      RenderWarning)
        out["values"] = values[:1]
    else:
        def check_x(x: Any) -> str:
            if x not in axes and x not in same_shape:
                raise RenderError(f"'{x}' can't be the horizontal axis: use one of the axes {axes} "
                                  f"or a value with the same axes ({[n for n in same_shape if n not in values]})")
            return x

        x = pick("x", check_x, vector_x or ([a for a in _swept(first) if not _is_point(d, a)] or _swept(first) or axes)[-1])
        out["x"] = x
        for name in values[1:]:
            v = d.values[name]
            ok = (x in v.axes) if x in axes else (v.axes == axes)
            if not ok:
                raise RenderError(f"'{name}' can't be plotted against '{x}' together with '{values[0]}'")

    def check_color(c: Any) -> Optional[str]:
        if c == "none":
            return None
        if c not in axes and c not in same_shape:
            raise RenderError(f"'{c}' can't colour the points: use one of the axes {axes} "
                              f"or a value with the same axes {same_shape}")
        return c

    # an element of a vector (bloch.z): coloured by the sweep at first, which a scatter of two elements hides
    element = "." in first.name and first.name.rsplit(".", 1)[0] in d.values
    # Where a scatter plot starts when neither colours nor All are chosen (plan 20.5c; the same rule
    # for the viewer's pages and lp.plot): an axis with names for its points, short enough to tell
    # apart, gives the colours; the longest other axis goes in whole; the rest are sliders. It
    # depends on whether an axis has names for its points (data), never on what it is called.
    start_color, start_all = None, None
    # Only for a new scatter plot: nothing about colours, All or slider positions given, and no
    # scatter view saved in the file (a saved view from before `all` keeps every point, as it drew).
    saved_scatter = file_spec.get("kind") == "scatter"
    # (an empty `all` is a choice: every axis a slider)
    nothing_chosen = (not saved_scatter and spec.get("color") is None and spec.get("all") is None
                      and file_spec.get("color") is None and file_spec.get("all") is None)
    if nothing_chosen and not (vector_x or element):
        drawn = [] if out["complex"] == "iq" else [out.get("x")]
        free = [a for a in axes if a not in drawn and getattr(d.axes[a], "group", None) is None]
        start_color = next((a for a in free if getattr(d.axes[a], "elements", None) and len(d.axes[a]) <= SHORT_FOR_COLOURS), None)
        rest = [a for a in free if a != start_color]
        start_all = [max(rest, key=lambda a: len(d.axes[a]))] if rest else []
        # Slider positions of this starting choice's sliders keep it (plan 28 item 2: a slider step
        # on a new scatter plot changes only that slider). An index that fixes an axis this choice
        # would colour, draw whole or put along x is the older choice (every point but those fixed).
        sliders = [a for a in rest if a not in start_all]
        if any(a in axes and a not in sliders for a in (spec.get("index") or {})):
            start_color, start_all = None, None
    default_color = axes[-1] if (vector_x or element) and axes else start_color
    color = pick("color", check_color, default_color)
    if color:
        for name in out["values"][1:]:
            if d.values[name].axes != axes:
                raise RenderError(f"colouring by '{color}' needs every value to have the axes {axes}; "
                                  f"'{name}' has {d.values[name].axes}")
        out["color"] = color
    elif warn_unused and spec.get("z_label") not in (None, ""):
        _warn("z_label is the colour bar label; it is ignored without color=", RenderWarning)
    chosen = spec.get("all") is not None or file_spec.get("all") is not None
    whole = out.get("all", [])
    if start_all is not None:                            # the starting choice above: as if chosen
        chosen, whole = True, start_all
    on_group = [a for a in axes if getattr(d.axes[a], "group", None) is not None]
    if chosen:
        # each axis a slider or All; what is drawn or gives the colours has no slider
        out["all"] = whole + [a for a in on_group if a not in whole]
        fixed = [a for a in axes if a not in out["all"] and a != color and a != out.get("x")]
    else:
        # a figure from before the choice: every point, but for axes fixed explicitly in `index`
        fixed = [a for a in axes if a in index_in]
        for role, name in (("horizontal axis", out.get("x")), ("colour", color)):
            if name in fixed:
                raise RenderError(f"index fixes '{name}', which is the {role} of this scatter plot; remove it "
                                  "from index or choose another axis")
    if warn_unused and spec.get("index"):
        unused_idx = [a for a in spec["index"] if a not in axes]
        if unused_idx:
            _warn(f"index for {unused_idx} is ignored: '{first.name}' has no such axes", RenderWarning)
    out["index"], out["slices"] = _slices(d, fixed, index_in, spec)
    from .matrix import checked_options

    checked_options(d, out, spec, OPTIONS)
    return out


KIND = kinds.Kind("scatter", "Scatter", _fits_curve, resolve, prepare_scatter, draw_scatter,
                  frozenset({"x", "color", "index", "mappable", "kwargs"}), after_view=after_view,
                  sees=lambda d: element_values(flat(d)), named_in_sees=True)
