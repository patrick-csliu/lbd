"""Draw LBD datasets with matplotlib, using a Style.

LBD Viewer and `lbd.plot` both use these functions, so a figure looks the same whether it was
made in the viewer or in a Python script. This module is internal: use `lbd.plot.plot` and
`lbd.plot.quick`.

Plot settings given explicitly are checked strictly: anything invalid raises RenderError, and
settings that don't apply to the chosen plot type give a RenderWarning. A dataset's *saved*
view (d.plot) may be older than the data; its invalid parts are ignored with a warning.
"""

from __future__ import annotations

import contextlib
import difflib
import functools
import io
import math
import numbers
import re
import threading
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import matplotlib
import matplotlib.colors as mcolors
import numpy as np
from matplotlib.artist import Artist
from matplotlib.cm import ScalarMappable
from matplotlib.figure import Figure

import lbd
from lbd.io import PLOT_SPEC_KEYS, _warn
from lbd.io import _flat_view as flat   # drawing sees one axis per dimension (a data point's too)

from . import kinds, ticks
from .style import QuantityStyle, Style
from .units import AUTO_UNITS, PREFIXES, UnitWarning, axis_label, mathsafe, prefix_scale

COMPLEX_MODES = ("abs", "db", "phase", "phase_deg", "phase_unwrap", "phase_deg_unwrap", "real", "imag", "iq")
SCALES = ("linear", "log")
FORMATS = {"svg": "image/svg+xml", "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}
DISPLAY_RASTER_DPI = 200  # raster layers (heat-map pixels, dense scatter) in the on-screen SVG
SCATTER_RASTER_ABOVE = 5000  # rasterize scatter plots with more points than this (vector files stay small)
EXPORT_MOST_SIDE = 20_000          # px: the largest export (check_export_size, plan 23 F-206)
EXPORT_MOST_PIXELS = 200 * 10**6   # px in all (200 Mpx: about 800 MB while it is made)
SPEC_KEYS = PLOT_SPEC_KEYS
# Saved-view settings that mean the same for every plot type: kept when another type is chosen
# (resolve_spec). Axes, series, colours, slices, axis labels and annotations belong to the plot
# they were made for.
# Keys of a resolved spec that are answers (what the drawing found), not settings: they are left
# out when a spec comes back. `levels`: a variable sweep's levels drawn as a map; `real_axes`: the
# axes and values of a variable sweep's curves (16.41), see `for_kind`; `style_grid`: whether the
# style draws a grid (LBD Viewer: where the Grid tick starts, 16.32).
ANSWER_KEYS = frozenset({"levels", "real_axes", "style_grid", "shown", "drawn_curves", "frame", "along", "legend_box"})
# `options`: each plot type reads its own and leaves the others alone, so they come back with the
# type (plan 26, F-1412).
KIND_FREE_KEYS = frozenset({"values", "complex", "x_scale", "y_scale", "title", "options"})
# Saved-view settings made for the plot drawn (its horizontal axis): left out with another
# horizontal axis (plan 26, decision 1 b); the Figure page's PLOT_OWN_KEYS (figureState.ts).
PLOT_OWN_KEYS = frozenset({"x_label", "y_label", "z_label", "right_label", "annotations", "limits", "ticks", "curves",
                           "select"})

# rcParams are global in matplotlib, so renders are serialized.
RENDER_LOCK = threading.RLock()
# While LBD draws a figure, a tick locator that would place more ticks than matplotlib's own limit
# stops the drawing with an error instead of building them (plan 22, F-019: millions of minor
# ticks took all memory and never finished). Other matplotlib use is left as it is.
_DRAWING = threading.local()


def _guard_tick_counts() -> None:
    import matplotlib.ticker as mticker

    if getattr(mticker.Locator.raise_if_exceeds, "_lbd_guard", False):
        return
    original = mticker.Locator.raise_if_exceeds

    def raise_if_exceeds(self, locs):
        if getattr(_DRAWING, "on", False) and len(locs) > self.MAXTICKS:
            raise RenderError(f"an axis would get {len(locs):,} ticks (more than {self.MAXTICKS}); check its "
                              "typed ticks and limits")
        return original(self, locs)

    raise_if_exceeds._lbd_guard = True
    mticker.Locator.raise_if_exceeds = raise_if_exceeds


_guard_tick_counts()


class _drawing:
    """Marks this thread as drawing an LBD figure (for the tick guard above)."""

    def __enter__(self):
        self.before = getattr(_DRAWING, "on", False)
        _DRAWING.on = True

    def __exit__(self, *exc):
        _DRAWING.on = self.before
        return False


class RenderError(ValueError):
    """The requested plot can't be made from this data (e.g. a heat map of a 1-D value, an unknown axis).

    The message says what is wrong and lists the valid choices.
    """


class RenderWarning(lbd.LBDWarning):
    """A plot was drawn, but a setting was ignored (it doesn't apply to this plot type, or the
    file's saved view refers to something that no longer exists).
    """


# ---- spec resolution ----------------------------------------------------------


def for_kind(d: "lbd.Dataset", kind: str) -> "lbd.Dataset":
    """The view of `d` that plot kind `kind` draws: curves see a variable sweep of two levels on
    its real axes (`lbd.groups.curve_view`, 16.41) and a matrix per data point as one curve per
    entry (`matrix_entries`); every other kind sees the flat view."""
    if kind == "curve":
        from lbd.groups import curve_view

        return matrix_entries(curve_view(d))
    if kind == "scatter":
        from .scatter import element_values

        return element_values(flat(d))
    return flat(d)


def matrix_entries(d: "lbd.Dataset") -> "lbd.Dataset":
    """`d` (a flat view) with each matrix data point's two dimensions as one: its entries, row by
    row, named "I·I", "I·Q" … from the dimensions' elements (else "1·1" …), so curves draw one
    curve per entry, every one named (plan 19, 19.16; not a row with the column on a slider).
    The axis is `<value>[1·2]`, marked `point_of`. Values without such a data point are shared."""
    import copy
    import dataclasses

    from lbd import Axis

    matrices = [v for v in d.values.values() if len(getattr(v, "point_shape", ()) or ()) == 2
                and len(v.axes) >= 2 and all(getattr(d.axes.get(a), "point_of", None) for a in v.axes[-2:])]
    if not matrices:
        return d
    out = copy.copy(d)
    out.axes, out.values = dict(d.axes), dict(d.values)
    for v in matrices:
        rows, cols = (d.axes[a] for a in v.axes[-2:])
        names = [r.elements or [str(i + 1) for i in range(len(r))] for r in (rows, cols)]
        entries = Axis(f"{v.name}[1·2]", np.arange(len(rows) * len(cols)), label=f"{v.label} entry",
                       elements=[f"{a}·{b}" for a in names[0] for b in names[1]], point_of=v.name)
        out.axes[entries.name] = entries
        n = len(entries)

        def joined(a):
            return None if a is None else np.asarray(a).reshape(np.shape(a)[:-2] + (n,))

        axes = list(v.axes[:-2]) + [entries.name]
        out.values[v.name] = dataclasses.replace(
            v, data=joined(v.data), measured=joined(v.measured), axes=axes, dims=[(a,) for a in axes],
            shape=tuple(v.shape[:-2]) + (n,), point_shape=(n,), elements=[entries.elements],
            point_labels=[f"{v.label} entry"])
    return out


# Computed plots are Explore only (plan 20.18): figures (the Figure page, its exports, lp.plot) draw
# the stored numbers. A spec asking for one is refused; a saved view using one is drawn without it.
FIGURE_REFUSED_OPTIONS = {
    "stat": "a statistic over All (Bar shows)", "errors": "error bars of a statistic",
    "row_sums": "row sums", "sides": "histograms beside the plot",
}
COMPUTED_PLOTS_HINT = ("compute it yourself (e.g. numpy.histogram, numpy.mean, numpy.std) and draw it with lp.quick, "
                       "or with matplotlib on lp.subplots() (e.g. ax.stairs for a histogram); Explore shows it")


def figure_spec(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], saved_view: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The spec for a figure (the Figure page, its exports, lp.plot): computed plots refused.
    Asked for in `spec`: a RenderError saying what to do. From the file's saved view: drawn
    without it, with a RenderWarning (the saved view keeps it, for Explore).

    `saved_view`: `spec` is the whole plot setting as the Figure page shows it, and this is the
    file's saved view: a refused setting it has with the same value came from the file (a note),
    not from the page (an error)."""
    spec = dict(spec or {})
    saved = d.plot if isinstance(d.plot, dict) else {}
    if saved_view is not None:
        saved = saved_view
        if spec.get("kind") == "histogram" and saved.get("kind") == "histogram":
            del spec["kind"]                               # the saved one: the note below
        so, ss = spec.get("options"), saved.get("options")
        if isinstance(so, dict) and isinstance(ss, dict):
            from_file = [k for k in so if k in FIGURE_REFUSED_OPTIONS and ss.get(k) == so[k]]
            if from_file:
                _warn(f"{_where(d)}the saved view uses {', '.join(FIGURE_REFUSED_OPTIONS[k] for k in from_file)}, which "
                      "figures don't draw (Explore does); drawn without", RenderWarning)
                spec["options"] = {k: v for k, v in so.items() if k not in from_file}
    if spec.get("kind") == "histogram":
        raise RenderError(f"histograms aren't drawn in figures (they count the values): {COMPUTED_PLOTS_HINT}")
    asked = [k for k in (spec.get("options") or {}) if k in FIGURE_REFUSED_OPTIONS]
    if asked:
        what = ", ".join(FIGURE_REFUSED_OPTIONS[k] for k in asked)
        raise RenderError(f"{what} {'is' if len(asked) == 1 else 'are'} computed, and figures draw the stored numbers: "
                          f"{COMPUTED_PLOTS_HINT}")
    if "kind" not in spec and saved.get("kind") == "histogram":
        _warn(f"{_where(d)}the saved view is a histogram, which figures don't draw (Explore does); "
              "the automatic plot type is shown", RenderWarning)
        spec["kind"] = "auto"
    if "options" not in spec and isinstance(saved.get("options"), dict):
        left = [k for k in saved["options"] if k in FIGURE_REFUSED_OPTIONS]
        if left:
            _warn(f"{_where(d)}the saved view uses {', '.join(FIGURE_REFUSED_OPTIONS[k] for k in left)}, which figures "
                  "don't draw (Explore does); drawn without", RenderWarning)
            spec["options"] = {k: v for k, v in saved["options"].items() if k not in FIGURE_REFUSED_OPTIONS}
    return spec


def _as_set(v: Any) -> Any:
    """Plotted values as a set (one name or a list of names); anything else as it is."""
    if isinstance(v, str):
        return frozenset([v])
    if isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v):
        return frozenset(v)
    return v


def _saved_x(d: "lbd.Dataset") -> Optional[str]:
    """The horizontal axis the saved view draws when it names none (automatic), or None."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return resolve_spec(d, {}, warn_unused=False).get("x")
        except RenderError:
            return None


def resolve_spec(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], warn_unused: bool = True) -> Dict[str, Any]:
    """Fill in defaults and check a plot spec against a dataset. `d` may be header-only.

    Keys in `spec` win over the dataset's saved view (d.plot). Invalid explicit settings raise
    RenderError; invalid saved settings are ignored with a RenderWarning. With `warn_unused`,
    explicit settings that the chosen plot type doesn't use give a RenderWarning.

    When `spec` asks for another plot kind than the saved view's, only the settings that mean the
    same for every kind are taken from the saved view (KIND_FREE_KEYS: the values, complex mode,
    scales, title); its axes, series, colours, slices, axis labels and annotations belong to that
    plot and are not used. When `spec` asks for another kind or other values, a saved setting
    that doesn't fit is left out quietly: the saved view isn't wrong, it was made for another
    plot.

    Axes with a single point are fixed parameters (a setting that wasn't swept): they don't count
    as dimensions for the automatic kind or a heat map, and are not chosen as the horizontal
    axis, vertical axis or series unless asked for.
    """
    d = flat(d)
    if spec is None:
        spec = {}
    if not isinstance(spec, dict):
        raise RenderError(f"plot settings must be a dict, not {type(spec).__name__}")
    spec = {k: v for k, v in spec.items() if k not in ANSWER_KEYS}     # answers of ours, sent back
    unknown = sorted(str(k) for k in spec if k not in SPEC_KEYS)
    if unknown:
        raise RenderError(f"unknown plot setting(s) {unknown}; allowed: {sorted(SPEC_KEYS)}")
    if (spec.get("kind") or (getattr(d, "plot", None) or {}).get("kind")) == "scatter":
        d = for_kind(d, "scatter")     # a vector's elements may be named: bloch.x (19.16)
    file_spec = d.plot if isinstance(d.plot, dict) else {}
    saved_kind = file_spec.get("kind")
    other_kind = (spec.get("kind") not in (None, "") and saved_kind not in (None, "", "auto")
                  and spec.get("kind") != saved_kind)
    if other_kind:
        file_spec = {k: v for k, v in file_spec.items() if k in KIND_FREE_KEYS}
    # Another horizontal axis is another plot too (plan 26, decision 1 b; the Figure page has the
    # same rule): what the saved view made for its axis is left out. Other values are the same plot.
    other_x = (not other_kind and spec.get("x") not in (None, "") and bool(file_spec)
               and spec["x"] != (file_spec.get("x") or _saved_x(d)))
    if other_x:
        file_spec = {k: v for k, v in file_spec.items() if k not in PLOT_OWN_KEYS}
    # The saved view was made for its own kind and values: a saved setting that doesn't fit the
    # kind or values chosen now is left out quietly (it isn't an error of the view). Values are
    # compared as a set: the same values in another order are the saved ones.
    other_values = spec.get("values") not in (None, "", []) and _as_set(spec["values"]) != _as_set(file_spec.get("values"))
    quiet = other_kind or other_x or other_values
    names = list(d.values)
    if not names:
        raise RenderError("this dataset has no values to plot")

    def explicit(key: str) -> bool:
        return spec.get(key) not in (None, "")

    def pick(key: str, check: Callable[[Any], Any], default: Any = None) -> Any:
        """The checked setting: from `spec` (errors raise) or else the saved view (errors warn)."""
        if explicit(key):
            return check(spec[key])
        raw = file_spec.get(key)
        if raw in (None, ""):
            return default
        try:
            return check(raw)
        except RenderError as e:
            if not quiet:               # made for another plot: not an error of the view
                _warn(f"{_where(d)}saved view: {e}; using the default instead", RenderWarning)
            return default

    # values
    asked_kind = kinds.KINDS.get(spec.get("kind") or file_spec.get("kind"))

    def shows_it(name: str) -> bool:
        """Single numbers aren't plotted, except by a plot type that takes them (Bars)."""
        return len(d.values[name].shape) > 0 or (asked_kind is not None and asked_kind.fits(d, name) is None)

    def check_values(v: Any) -> List[str]:
        items = [v] if isinstance(v, str) else v
        if not isinstance(items, (list, tuple)) or not all(isinstance(x, str) for x in items) or not items:
            raise RenderError(f"values must be a value name or a list of names, not {v!r}")
        missing = [x for x in items if x not in d.values]
        if missing:
            raise RenderError(f"no value named {', '.join(map(repr, missing))}; this file has {names}")
        single = [x for x in items if not shows_it(x)]
        if single:
            raise RenderError(f"{_single_number(d.values[single[0]])} is a single number; it can't be plotted "
                              f"(plot one of {plottable})")
        return list(items)

    # Single numbers (values without axes) aren't plotted; the viewer lists them with the values.
    plottable = [n for n in names if shows_it(n)]
    if not plottable:
        numbers_ = ", ".join(_single_number(v) for v in d.values.values())
        raise RenderError(f"this file has only single numbers ({numbers_}); there is nothing to plot")
    values = pick("values", check_values, [plottable[0]])

    def fits(name: str, k: str) -> bool:
        """Whether this value can be drawn as plot kind k."""
        kind = kinds.KINDS.get(k)          # (an unknown kind is refused below, with its message)
        return k == "auto" or (kind.fits(d, name) is None if kind else len(d.values[name].shape) > 0)

    if other_kind and not explicit("values") and not fits(values[0], spec["kind"]):
        # the saved values were for another kind of plot: the first value this kind can show
        values = [next((n for n in names if fits(n, spec["kind"])), values[0])]
    first = d.values[values[0]]
    # its sweep axes: not the axes of one data point (format 1.2), which become curves, not maps
    sweep = [a for a in _swept(first) if not _is_point(d, a)]

    # kind
    def check_kind(k: Any) -> str:
        if k == "scalar":
            raise RenderError(f"single numbers aren't plotted (kind='scalar' was removed); use one of {KINDS}")
        if k not in KINDS:
            raise RenderError(f"unknown plot kind {k!r}; use one of {KINDS}")
        if k == "auto":
            return "heatmap" if len(sweep) >= 2 or _on_levels(d, first.name) else "curve"
        why = kinds.KINDS[k].fits(d, first.name)
        if why:
            raise RenderError(why)
        return k

    kind = pick("kind", check_kind, check_kind("auto"))
    if kind == "scatter":
        d = for_kind(d, kind)          # a vector's elements as values of their own (19.16)
        first = d.values[first.name]
    if kind == "curve":
        # curves draw a variable sweep on its real axes (16.41): the curve view of the dataset
        d = for_kind(d, kind)
        first = d.values[first.name]

    # complex
    def check_complex(m: Any) -> str:
        if m in ("re_im", "abs_phase") and m in kinds.KINDS[kind].applies:
            return m                                 # modes of a plot type's own: read_grid, read_bars, bars3d
        if m not in COMPLEX_MODES:
            raise RenderError(f"unknown complex mode {m!r}; use one of {COMPLEX_MODES}")
        if m == "iq" and kind != "scatter":
            raise RenderError("complex='iq' (the I/Q plane) only exists for scatter plots")
        return m

    complex_mode = pick("complex", check_complex, "abs")
    if explicit("complex") and complex_mode not in ("abs", "iq") and warn_unused \
            and not any(d.values[n].dtype.startswith("complex") for n in values):
        _warn(f"complex={complex_mode!r} has no effect: {values} {'is' if len(values) == 1 else 'are'} real",
              RenderWarning)

    out: Dict[str, Any] = {"kind": kind, "values": values, "complex": complex_mode}

    def check_scale(v: Any) -> str:
        if v not in SCALES:
            raise RenderError(f"scale must be 'linear' or 'log', not {v!r}")
        return v

    for key in ("x_scale", "y_scale"):
        out[key] = pick(key, check_scale, "linear")
    right_scale = pick("right_scale", check_scale, None)          # curves: the right-hand axis (20.1)
    if right_scale:
        out["right_scale"] = right_scale
    # limits and ticks (plan 20a §12): in the plotted base unit (after the complex mode, before the
    # unit prefix), so they mean the same whatever prefix or style draws them
    curves = pick("curves", check_curves, None)
    if curves:
        out["curves"] = curves
    for key, check in (("limits", check_limits), ("ticks", check_ticks)):
        val = pick(key, check, None)
        if val:
            same_complex = explicit(key) or (file_spec.get("complex") or "abs") == complex_mode
            if not same_complex:
                # made for another way of showing the complex numbers (dB, phase …): their vertical and
                # colour positions mean something else now
                dropped = [a for a in ("y", "right", "color") if a in val]
                if dropped:
                    _warn(f"{_where(d)}saved view: {key} for {', '.join(dropped)} were made for complex={file_spec.get('complex') or 'abs'}; "
                          "not used", RenderWarning)
                val = {a: v for a, v in val.items() if a not in dropped}
            if val:
                out[key] = val
    if explicit("annotations"):
        annotations = check_annotations(spec["annotations"])
    elif isinstance(file_spec.get("annotations"), list):
        annotations = check_annotations(file_spec["annotations"], saved=True, where_from=_where(d))
    else:
        annotations = pick("annotations", check_annotations, [])
    if annotations:
        out["annotations"] = annotations
    for key in ("title", "x_label", "y_label", "z_label", "right_label"):
        val = spec[key] if key in spec else file_spec.get(key)
        if val is None or val == "":
            continue
        if not isinstance(val, str):
            if key in spec:
                raise RenderError(f"{key} must be text, not {type(val).__name__}")
            _warn(f"{_where(d)}saved view: {key} is not text; ignored", RenderWarning)
            continue
        if key in spec:                                  # typed: say which (a saved one: see _plain_bad_math)
            _refuse_bad_math(val, key)
        out[key] = val
    if explicit("annotations"):
        for k, a in enumerate(annotations):
            if "mark" in a and isinstance(a.get("text"), str):
                _refuse_bad_math(a["text"], f"annotations[{k}].text")

    def check_index(v: Any) -> Dict[str, int]:
        if not isinstance(v, dict):
            raise RenderError(f"index must be a dict {{axis name: position}}, not {type(v).__name__}")
        for a in v:
            if a not in d.axes:
                raise RenderError(f"index: no axis named {a!r}; axes: {list(d.axes)}")
        return dict(v)

    index_in = {**pick_dict(file_spec, "index", check_index, d), **(check_index(spec["index"]) if explicit("index") else {})}

    def check_all(v: Any) -> List[str]:
        if not isinstance(v, (list, tuple)) or not all(isinstance(a, str) for a in v):
            raise RenderError(f"all must be a list of axis names, not {v!r}")
        wrong = [a for a in v if a not in first.axes]
        if wrong:
            raise RenderError(f"all: '{first.name}' has no axis {', '.join(map(repr, wrong))}; its axes: {list(first.axes)}")
        return list(v)

    def check_options(v: Any) -> Dict[str, Any]:
        if not isinstance(v, dict):
            raise RenderError(f"options must be a dict of a plot type's own choices, not {type(v).__name__}")
        return dict(v)

    whole = pick("all", check_all, [])
    if whole:
        out["all"] = whole
    options = pick("options", check_options, {})
    if options:
        out["options"] = options

    if warn_unused:
        unused = sorted(k for k in spec if explicit(k) and not _empty(spec[k])           # [] / {}: nothing set (F-210)
                        and k not in {"kind", "values", "complex", "title", "all", "options", "limits", "ticks"}
                        and k not in kinds.KINDS[kind].applies)
        if unused:
            _warn(f"{unused} {'is' if len(unused) == 1 else 'are'} not used by a {kind} plot; ignored", RenderWarning)

    return kinds.KINDS[kind].resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec)


def _resolve_curve_or_map(d, out, values, pick, spec, index_in, warn_unused, file_spec) -> Dict[str, Any]:
    """The rest of `resolve_spec` for curves and maps: axes, series and slices."""
    kind = out["kind"]
    if kind == "heatmap" and _on_levels(d, values[0]):
        from . import groupmap

        return groupmap.resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec)
    first = d.values[values[0]]
    swept = _swept(first)                  # its axes with more than one point
    sweep = [a for a in swept if not _is_point(d, a)]

    def explicit(key: str) -> bool:
        return spec.get(key) not in (None, "")

    axes = list(first.axes)
    # Curves may also take a value as x, as scatter plots do: one with the same axes as the
    # plotted value, e.g. a frequency that differs from trace to trace. The points then run along
    # the value's last swept axis (`along`); a series, if any, is another axis.
    x_values = ([n for n, v in d.values.items() if n not in values and v.axes == axes and len(v.shape) > 0]
                if kind == "curve" else [])

    def check_x(v: Any) -> str:
        if kind == "curve" and isinstance(v, str) and v in d.values:
            if v not in x_values:
                raise RenderError(f"'{v}' can't be the horizontal axis of '{first.name}': a value used as x needs "
                                  f"the same axes {axes}; values that have them: {x_values or 'none'}")
            if d.values[v].dtype.startswith("complex"):
                raise RenderError(f"'{v}' is complex; the horizontal axis needs real numbers (plot its magnitude "
                                  "or phase as a value of its own)")
            return v
        return _pick(v, axes, role="horizontal axis")

    # a variable sweep's curves start on the inner level's real coordinates (16.41)
    in_step = getattr(d, "_in_step", {})
    inner = next((in_step[a] for a in reversed(axes) if a in in_step), None)
    x = pick("x", check_x, inner if inner in x_values else (sweep or swept or axes)[-1])
    out["x"] = x
    along = x
    if x in d.values:
        along = (sweep or swept or axes)[-1]
        out["along"] = along
    keep = [along]
    if kind == "heatmap":
        if len(values) > 1 and warn_unused:
            _warn(f"a heat map shows one value; {values[1:]} ignored", RenderWarning)
        out["values"] = values[:1]
        rest = [a for a in axes if a != x]
        y_default = ([a for a in rest if a in swept] or rest)[-1]
        if explicit("x") and not explicit("y") and file_spec.get("y") == x:
            # x chosen now is the saved vertical axis: they swap
            y = file_spec.get("x") if file_spec.get("x") in rest else y_default
        else:
            y = pick("y", lambda v: _pick(v, rest, role="vertical axis"), y_default)
        out["y"] = y
        keep.append(y)
    else:
        for name in values[1:]:
            if x in d.values and d.values[name].axes != axes:
                steps = [a for a in axes if a in in_step and a not in d.values[name].axes]
                if steps and set(d.values[name].axes) <= set(axes):
                    outer = [a for a in d.values[name].axes if a in axes]
                    raise RenderError(f"'{name}' has one number per step of {', '.join(_label(d, a) for a in outer)}, "
                                      f"not one per point of {_label(d, x)}, so it can't be drawn against it together "
                                      f"with '{values[0]}'; with {_label(d, outer[-1]) if outer else 'that axis'} "
                                      "horizontal they can")
                raise RenderError(f"'{name}' doesn't have the axes {axes}, so it can't be plotted against '{x}' "
                                  f"together with '{values[0]}'")
            if x not in d.values and x not in d.values[name].axes:
                raise RenderError(f"'{name}' has no axis '{x}', so it can't share the x axis with '{values[0]}'")
        others = [a for a in axes if a != along]
        if len(values) == 1 and others:
            series = spec.get("series") if explicit("series") else file_spec.get("series")
            if series != "none":
                # by default one curve per swept axis; a single-point axis is a fixed parameter
                default = next((a for a in others if a in swept), None)
                saved_x = file_spec.get("x")
                if explicit("x") and not explicit("series") and file_spec.get("series") == x:
                    # x chosen now is the saved series: they swap (the saved x becomes the series)
                    series = saved_x if saved_x in others else default
                else:
                    series = pick("series", lambda v: _pick(v, others, role="series"), default)
                if series is not None:
                    out["series"] = series
                    keep.append(series)
                    chosen = _chosen_curves(d, spec, file_spec, series, explicit)
                    if chosen is not None:
                        out["select"] = chosen
        elif explicit("series") and spec["series"] != "none" and warn_unused:
            why = "several values are plotted" if len(values) > 1 else f"'{first.name}' is 1-D"
            _warn(f"series={spec['series']!r} is ignored: {why}", RenderWarning)
        if explicit("select") and "series" not in out and warn_unused:
            _warn("select is ignored: the curves aren't one per position of an axis (no series)", RenderWarning)
        right = pick("right", lambda v: _check_right(d, v, out["values"], out["complex"]), None)
        if right:
            out["right"] = right

    # Every remaining dimension is fixed at one index (a slice).
    all_axes: List[str] = []
    for name in out["values"]:
        all_axes += [a for a in d.values[name].axes if a not in all_axes]
    if warn_unused and explicit("index"):
        unused_idx = [a for a in spec["index"] if a in keep or a not in all_axes]
        if unused_idx:
            _warn(f"index for {unused_idx} is ignored: those axes are drawn, not sliced", RenderWarning)
    whole = out.get("all", [])                    # all their points go in: no slider
    out["index"], out["slices"] = _slices(d, [a for a in all_axes if a not in keep and a not in whole], index_in, spec)
    variable = [a for a in all_axes if getattr(d.axes[a], "group", None) is not None]
    if getattr(d, "_curve_view", False):
        out["real_axes"] = real_axes(d, out["values"])
    if kind == "curve":
        from .matrix import checked_options

        checked_options(d, out, spec, CURVE_OPTIONS)
    if variable:
        _warn(f"{_where(d)}{', '.join(variable)} {'is' if len(variable) == 1 else 'are'} part of a variable sweep "
              "(its values differ from point to point) of more than two levels: drawn against the point number",
              RenderWarning)
    return out


def _chosen_curves(d, spec: Dict[str, Any], file_spec: Dict[str, Any], series: str,
                   explicit: Callable[[str], bool]) -> Optional[Dict[str, List[int]]]:
    """`select` of curves (plan 28, item 21): {series axis: [positions]}, the curves drawn of one
    per position of the series axis (a matrix's entries, or any other axis); None: every one.
    Typed wrong it is an error; saved wrong, a warning and every curve. A saved choice for
    another series axis was made for another plot: left out quietly."""

    def check(v: Any) -> Dict[str, List[int]]:
        if not isinstance(v, dict) or len(v) != 1:
            raise RenderError(f"select must be {{series axis: [positions]}}, not {v!r}")
        (axis, positions), = v.items()
        if axis != series:
            raise RenderError(f"select: curves are chosen along the series axis ('{series}'), not {axis!r}")
        n = len(d.axes[series].data)
        if not isinstance(positions, (list, tuple)) or any(
                isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < n for i in positions):
            raise RenderError(f"select: the positions of '{series}' are whole numbers from 0 to {n - 1}, "
                              f"not {positions!r}")
        if not positions:
            raise RenderError(f"select: no curve of '{series}' is chosen; choose at least one")
        return {axis: sorted(set(positions))}

    if explicit("select"):
        return check(spec["select"])
    saved = file_spec.get("select")
    if saved in (None, ""):
        return None
    if explicit("series") and isinstance(saved, dict) and series not in saved:
        return None                                  # another series axis chosen now: another plot
    try:
        return check(saved)
    except RenderError as e:
        if explicit("values") and _as_set(spec["values"]) != _as_set(file_spec.get("values")):
            return None                              # made for other values: not an error of the view
        _warn(f"{_where(d)}saved view: {e}; every curve is drawn instead", RenderWarning)
        return None


def plotted_unit(d, name: str, mode: str) -> str:
    """A value's unit as plotted (after the complex mode: dB, rad …); `d` may be header-only."""
    v = d.values[name]
    probe = np.array([1 + 1j]) if str(v.dtype).startswith("complex") else np.array([1.0])
    return apply_complex(probe, v.label or v.name, v.unit, mode)[2]


def _check_right(d, v: Any, values: List[str], mode: str) -> List[str]:
    """`right` (20.1): the plotted values drawn on the right-hand axis; each side shows one unit.
    An empty list is the same as none given: by unit (plan 21, F-001)."""
    items = [v] if isinstance(v, str) else v
    if not isinstance(items, (list, tuple)) or not all(isinstance(x, str) for x in items):
        raise RenderError(f"right must be a list of the plotted values' names, not {v!r}")
    if not items:
        return []
    wrong = [x for x in items if x not in values]
    if wrong:
        raise RenderError(f"right: {', '.join(map(repr, wrong))} {'is' if len(wrong) == 1 else 'are'} not plotted; "
                          f"plotted: {values}")
    left = [x for x in values if x not in items]
    if not left:
        raise RenderError("right: every plotted value is on the right; leave at least one on the left")
    for side, names in (("left", left), ("right", [x for x in values if x in items])):
        units = list(dict.fromkeys(plotted_unit(d, n, mode) for n in names))
        if len(units) > 1:
            raise RenderError(f"the {side}-hand axis shows one unit, but {', '.join(names)} have "
                              f"{', '.join(u or 'no unit' for u in units)}: put each unit's values on one side")
    return [x for x in values if x in items]                  # in the plotted order


def _right_values(spec: Dict[str, Any], units: List[str]) -> List[str]:
    """The values on the right-hand axis: `right`, or else by unit (the first value's unit on the
    left, the other on the right, as Explore does); a third unit can't be shown."""
    if spec.get("right"):
        return list(spec["right"])
    distinct = list(dict.fromkeys(units))
    if len(distinct) < 2:
        return []
    if len(distinct) > 2:
        raise RenderError(f"these values have three units ({', '.join(u or 'no unit' for u in distinct)}); a plot "
                          "shows two (left and right axis): plot the third value in another figure")
    return [n for n, u in zip(spec["values"], units) if u != units[0]]


def right_axis(ax) -> Optional[Any]:
    """The right-hand Axes LBD drew beside `ax` (values of a second unit, or `right`), or None."""
    return next((a for a in ax.figure.axes if a is not ax and getattr(a, "_lbd_right_of", None) is ax), None)


def _label(d, name: str) -> str:
    """An axis's or value's label, for messages."""
    a = d.axes.get(name) or d.values.get(name)
    return (a.label or name) if a is not None else name


def real_axes(d, values: List[str]) -> Dict[str, Any]:
    """What the controls need of a variable sweep's curves (16.41), as the answer `real_axes`:
    every axis of the curve view (name, label, unit, length; `in_step` for the position inside a
    step), every value's axes there (a step's real coordinates are values too), and the
    coordinates the first drawn value can be drawn against."""
    in_step = getattr(d, "_in_step", {})
    return {
        "axes": [{"name": n, "label": a.label or n, "unit": a.unit, "length": len(a.data), "in_step": n in in_step}
                 for n, a in d.axes.items()],
        "values": {n: list(v.axes) for n, v in d.values.items()},
        "coordinates": [in_step[a] for a in d.values[values[0]].axes if a in in_step],
    }


# ---- annotations ------------------------------------------------------------------

# Axes methods that would wreck the plot instead of drawing on it (get_* only read, so they are
# refused as well: they would do nothing).
BLOCKED_METHODS = frozenset({"clear", "cla", "remove", "draw", "draw_artist", "redraw_in_frame"})
_ANNOTATION_KEYS = {"method", "patch", "args", "kwargs", "on"}

# Marks placed on the Figure page by clicking (plan 20a §11.4): LBD's own items, their positions in the
# plotted base unit (converted when drawn, so they stay on the same data whatever prefix is shown);
# raw calls (method / patch) keep the units shown on the axes. Look keys: matplotlib's words.
MARKS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {   # mark: (needed keys, optional keys)
    "vline": (("x",), ("color", "linestyle", "linewidth", "label")),
    "hline": (("y",), ("color", "linestyle", "linewidth", "label")),
    "span": ((), ("x", "y", "color", "alpha", "label")),        # x: [from, to] or y: [from, to]
    "text": (("x", "y", "text"), ("color", "fontsize")),
    "arrow": (("x", "y", "text", "text_x", "text_y"), ("color", "fontsize")),
    "letter": (("text",), ("fontsize",)),                      # a panel letter, top left inside the plot
}

# Where a call goes (plan 20a §12): matplotlib's objects of the plot. `axes` is the default.
TARGETS = ("axes", "xaxis", "yaxis", "right_axes", "colorbar", "legend")
# Each LBD setting that does a method's job: the method is refused on its target, naming the setting,
# so a setting has one home (20a §4.2, §11.9, §12). Generated lists below; add here with a new field.
FIELD_METHODS: Dict[str, Tuple[str, List[str]]] = {
    "title": ("axes", ["set_title"]),
    "x_label": ("axes", ["set_xlabel"]),
    "y_label": ("axes", ["set_ylabel"]),
    "x_scale": ("axes", ["set_xscale"]),
    "y_scale": ("axes", ["set_yscale"]),
    "the style's legend (figure.axes.legend)": ("axes", ["legend"]),
    "the style's legend position (figure.axes.legend.anchor, location)": ("legend", ["set_bbox_to_anchor", "set_loc"]),
    "right (the right-hand axis)": ("axes", ["twinx", "twiny", "secondary_xaxis", "secondary_yaxis"]),
    "limits": ("axes", ["set_xlim", "set_ylim", "set_xbound", "set_ybound"]),
    "ticks": ("axes", ["set_xticks", "set_yticks", "set_xticklabels", "set_yticklabels"]),
}
# Methods that would break the plot or its file rather than draw on it, per target.
TARGET_BLOCKED: Dict[str, frozenset] = {
    "axes": BLOCKED_METHODS,
    "xaxis": frozenset({"remove", "clear", "set_visible", "set_units", "set_converter", "set_label_text"}),
    "yaxis": frozenset({"remove", "clear", "set_visible", "set_units", "set_converter", "set_label_text"}),
    "right_axes": BLOCKED_METHODS,
    "colorbar": frozenset({"remove", "update_normal", "set_label"}),
    "legend": frozenset({"remove", "set_visible"}),
}


def _refused(target: str, name: str) -> Optional[str]:
    """Why method `name` can't be called on `target`, or None."""
    if name in TARGET_BLOCKED.get(target, frozenset()) or name.startswith("get_"):
        return f"'{name}' can't be used in annotations (it doesn't draw anything or would remove the plot)"
    for field, (t, methods) in FIELD_METHODS.items():
        if t == target and name in methods:
            return f"'{name}' does what the plot setting {field} does: use that instead"
    return None


def _target_class(target: str):
    """The matplotlib class of a target, for checking a method exists before drawing."""
    from matplotlib.axes import Axes
    from matplotlib.axis import XAxis, YAxis
    from matplotlib.colorbar import Colorbar
    from matplotlib.legend import Legend

    return {"axes": Axes, "right_axes": Axes, "xaxis": XAxis, "yaxis": YAxis, "colorbar": Colorbar,
            "legend": Legend}[target]


def _axes_methods() -> List[str]:
    from matplotlib.axes import Axes

    return sorted(n for n in dir(Axes) if not n.startswith("_") and n not in BLOCKED_METHODS
                  and not n.startswith("get_") and callable(getattr(Axes, n, None)))


def _patch_classes() -> List[str]:
    import matplotlib.patches as mpatches

    return sorted(n for n, c in vars(mpatches).items()
                  if isinstance(c, type) and issubclass(c, mpatches.Patch) and not n.startswith("_"))


def call_words() -> Dict[str, Any]:
    """The names an editor suggests in `annotations` (plan 20a §7.4): the targets (`on`), each
    target's methods that may be called, the patch classes and LBD's marks."""
    methods = {}
    for t in TARGETS:
        names = _axes_methods() if t in ("axes", "right_axes") else sorted(
            n for n in dir(_target_class(t)) if not n.startswith("_") and callable(getattr(_target_class(t), n, None)))
        methods[t] = [n for n in names if _refused(t, n) is None]
    return {"targets": list(TARGETS), "methods": methods, "patches": _patch_classes(), "marks": list(MARKS)}


def _suggest(name: str, choices: List[str]) -> str:
    close = difflib.get_close_matches(name, choices, n=3)
    return f"; did you mean {', '.join(close)}?" if close else ""


def check_annotations(v: Any, saved: bool = False, where_from: str = "") -> List[Dict[str, Any]]:
    """Check the `annotations` setting: a list of {"method" or "patch", "args", "kwargs", "on"?}.

    `on`: the object the method is called on (TARGETS; `axes` by default). Checks that matplotlib
    has the method (or the patch class) and that no plot setting does its job (FIELD_METHODS);
    the arguments are matplotlib's business and are checked when drawing. `saved`: from a file's
    saved view: an item that can't be used is left out with a warning (the others are drawn);
    typed: an error, whose `problems` name the item.
    """
    if not isinstance(v, list):
        raise RenderError(f"annotations must be a list, not {type(v).__name__}")
    if saved:
        out = []
        for i, item in enumerate(v):
            try:
                out += check_annotations([item])
            except RenderError as e:
                _warn(f"{where_from}saved view: annotations[{i}]: {str(e).split(': ', 1)[-1]}; left out", RenderWarning)
        return out
    out = []
    for i, item in enumerate(v):
        where = f"annotations[{i}]"
        try:
            out.append(_check_annotation(item, where))
        except RenderError as e:
            e.problems = [{"path": where, "message": str(e)}]
            raise
    return out


LIMIT_AXES = ("x", "y", "right", "color")

# A curve's look (plan 20a §12): matplotlib's Line2D properties, by their own names. These would
# replace the data, break the figure or its file, or can't come from a JSON file:
CURVE_REFUSED = frozenset({"data", "xdata", "ydata", "transform", "figure", "axes", "clip_box", "clip_on",
                           "clip_path", "path_effects", "agg_filter", "sketch_params", "picker", "pickradius",
                           "gid", "url", "animated", "mouseover", "in_layout", "rasterized", "snap", "visible",
                           "drawstyle", "ds", "markevery", "dash_joinstyle", "solid_joinstyle", "dashes"})


@functools.lru_cache(maxsize=1)
def curve_properties() -> frozenset:
    """Line2D's setter names (generated from matplotlib, no copy kept), less CURVE_REFUSED."""
    from matplotlib.artist import ArtistInspector
    from matplotlib.lines import Line2D

    return frozenset(ArtistInspector(Line2D).get_setters()) - CURVE_REFUSED


def check_curves(v: Any) -> List[Dict[str, Any]]:
    """`curves`: [{"value": name, "index"?: position on the series axis, <Line2D property>: …}].
    Aliases (c, lw, ls …) are written in full (one spelling)."""
    from matplotlib import cbook
    from matplotlib.lines import Line2D

    if not isinstance(v, list):
        raise RenderError(f"curves must be a list of records like {{\"value\": \"v\", \"color\": \"red\"}}, not {type(v).__name__}")
    out = []
    for i, rec in enumerate(v):
        where = f"curves[{i}]"
        if not isinstance(rec, dict) or not isinstance(rec.get("value"), str):
            raise RenderError(f"{where} must be a record with the value it is for: {{\"value\": \"v\", …}}")
        index = rec.get("index")
        if index is not None and (not isinstance(index, int) or isinstance(index, bool) or index < 0):
            raise RenderError(f"{where}: index is the curve's position on the series axis: 0, 1, 2 …")
        props = {k: val for k, val in rec.items() if k not in ("value", "index")}
        try:
            props = cbook.normalize_kwargs(props, Line2D)
        except TypeError as e:                                # an alias and its full name both given
            raise RenderError(f"{where}: {e}") from None
        allowed = curve_properties()
        for k in props:
            if k in CURVE_REFUSED:
                raise RenderError(f"{where}: '{k}' can't be set for a curve (it would replace the data, break the figure "
                                  "or its file, or needs a Python object)")
            if k not in allowed:
                raise RenderError(f"{where}: a curve has no property '{k}'{_suggest(k, sorted(allowed))}")
        out.append({"value": rec["value"], **({"index": index} if index is not None else {}), **props})
    return out


def _apply_curves(ax, model, drawn_lines, spec: Dict[str, Any]) -> None:
    """Each `curves` record on the curve it names (value, and position on the series axis);
    a record that matches no curve: not applied, a warning."""
    records = spec.get("curves") or []
    ids = getattr(model, "ids", None)
    if not records or not ids:
        return
    coloured = set()                                     # the curves a record gives a colour
    not_chosen = getattr(model, "not_chosen", set())
    for i, rec in enumerate(records):
        props = {k: v for k, v in rec.items() if k not in ("value", "index")}
        hits = [line for line, (name, j) in zip(drawn_lines, ids)
                if name == rec["value"] and (rec.get("index") is None or j == rec["index"])]
        if not hits:
            if rec.get("index") in not_chosen:
                continue                                 # a curve not chosen (`select`): its look waits for it
            _warn(f"curves[{i}] ({rec['value']}{'' if rec.get('index') is None else ' at ' + str(rec['index'])}) "
                  "matches no curve of this plot; not applied", RenderWarning)
            continue
        for line in hits:
            try:
                line.set(**props)
            except (ValueError, TypeError, AttributeError) as e:
                raise RenderError(f"curves[{i}]: {e}") from None
            if "color" in props:
                coloured.add(line)
    if coloured and getattr(model, "colors", None) is None:
        _free_cycle_colours(drawn_lines, coloured)


def _free_cycle_colours(lines, coloured) -> None:
    """The curves that keep the colour cycle's colour don't share one with a curve whose record
    gives it a colour: such a curve gets the next cycle colour no curve uses (plan 26, F-1418), so
    every curve can be told apart in the figure and its legend."""
    cycle = [mcolors.to_hex(c) for c in matplotlib.rcParams["axes.prop_cycle"].by_key().get("color") or []]
    taken = {mcolors.to_hex(line.get_color()) for line in coloured}
    automatic = [line for line in lines if line not in coloured]
    for k, line in enumerate(automatic):
        own = mcolors.to_hex(line.get_color())
        if own in taken:
            later = {mcolors.to_hex(other.get_color()) for other in automatic[k + 1:]}
            free = next((c for c in cycle if c not in taken and c not in later), None)
            if free is not None:
                line.set_color(free)
                own = free
        taken.add(own)


def check_limits(v: Any) -> Dict[str, List[Optional[float]]]:
    """`limits`: {axis: [from, to]} for x, y, right, color, in the plotted base unit; null: automatic."""
    if not isinstance(v, dict):
        raise RenderError(f"limits must be an object like {{\"x\": [0, 1]}}, not {type(v).__name__}")
    out = {}
    for axis, lim in v.items():
        if axis not in LIMIT_AXES:
            raise RenderError(f"limits: {axis!r} is not one of {', '.join(LIMIT_AXES)}")
        if not (isinstance(lim, (list, tuple)) and len(lim) == 2
                and all(x is None or (isinstance(x, (int, float)) and not isinstance(x, bool) and np.isfinite(x)) for x in lim)):
            raise RenderError(f"limits.{axis} must be [from, to]: numbers or null (automatic), not {lim!r}")
        if lim[0] is not None and lim[1] is not None and lim[0] == lim[1]:
            raise RenderError(f"limits.{axis}: from and to are the same ({lim[0]})")
        out[axis] = [None if x is None else float(x) for x in lim]
    return out


def check_ticks(v: Any) -> Dict[str, Dict[str, Any]]:
    """`ticks`: {axis: [positions]} or {axis: {"at": [positions], "labels": [texts]}}, in the
    plotted base unit."""
    if not isinstance(v, dict):
        raise RenderError(f"ticks must be an object like {{\"y\": [0, 0.5, 1]}}, not {type(v).__name__}")
    out = {}
    for axis, t in v.items():
        if axis not in LIMIT_AXES:
            raise RenderError(f"ticks: {axis!r} is not one of {', '.join(LIMIT_AXES)}")
        at, labels = (t, None) if isinstance(t, list) else ((t or {}).get("at"), (t or {}).get("labels")) if isinstance(t, dict) else (None, None)
        if not (isinstance(at, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) and np.isfinite(x) for x in at)):
            raise RenderError(f"ticks.{axis} must be a list of numbers, or {{\"at\": [numbers], \"labels\": [texts]}}")
        if isinstance(t, dict) and set(t) - {"at", "labels"}:
            raise RenderError(f"ticks.{axis}: use at and labels, not {sorted(set(t) - {'at', 'labels'})}")
        if labels is not None and not (isinstance(labels, list) and len(labels) == len(at) and all(isinstance(x, str) for x in labels)):
            raise RenderError(f"ticks.{axis}.labels must be a text for each position ({len(at)})")
        out[axis] = {"at": [float(x) for x in at], **({"labels": labels} if labels is not None else {})}
    return out


def _apply_positions(fig, ax, model, spec: Dict[str, Any]) -> None:
    """The spec's limits and ticks (base unit) on the drawn plot: converted with the model's unit
    factors (plot units per stored unit). Automatic < the quantity's fixed scale < these."""
    limits, ticks = spec.get("limits") or {}, spec.get("ticks") or {}
    if not limits and not ticks:
        return
    factor = {"x": getattr(model, "xf", None), "y": getattr(model, "yf", None), "color": getattr(model, "zf", None)}
    if ax.name == "3d":
        if limits or ticks:
            _warn("limits and ticks aren't used on 3D bars", RenderWarning)
        return
    for axis, lim in limits.items():
        f = factor.get(axis)
        if axis == "right":
            rax = _right_for(ax, model, "limits")
            if rax is not None:
                _set_limits(rax, "y", lim, *(None if x is None else x * model.right["yf"] for x in lim), key="limits.right")
            continue
        if f is None:
            _warn(f"limits.{axis} isn't used by this plot type", RenderWarning)
            continue
        lo, hi = (None if x is None else x * f for x in lim)
        if axis in ("x", "y"):
            _set_limits(ax, axis, lim, lo, hi)
        else:
            mappables = [m for m in ax.collections + ax.images if getattr(m, "get_array", lambda: None)() is not None]
            if not mappables:
                _warn("limits.color isn't used: this plot has no colours from a value", RenderWarning)
            for m in mappables:
                m.set_clim(lo, hi)
    units = getattr(model, "units", None) or {}          # as shown, for the notes
    for axis, t in ticks.items():
        f = factor.get(axis)
        if axis == "right":
            rax = _right_for(ax, model, "ticks")
            if rax is not None:
                _ticks_keeping_range(rax.yaxis, rax.get_ylim, rax.set_ylim, [x * model.right["yf"] for x in t["at"]], t.get("labels"), "right", units.get("right", ""))
            continue
        if f is None:
            _warn(f"ticks.{axis} isn't used by this plot type", RenderWarning)
            continue
        at = [x * f for x in t["at"]]
        if axis == "color":
            bars = [a._colorbar for a in fig.axes if getattr(a, "_colorbar", None) is not None]
            for cb in bars:
                cb.set_ticks(at, labels=t.get("labels"))
                long_axis = cb.ax.yaxis if cb.orientation == "vertical" else cb.ax.xaxis
                if long_axis.get_scale() != "log":          # minor ticks between the typed ones (F-204)
                    cb.set_ticks(_minor_between(at, long_axis.axis_name), minor=True)
            continue
        if axis == "x":
            _ticks_keeping_range(ax.xaxis, ax.get_xlim, ax.set_xlim, at, t.get("labels"), "x", units.get("x", ""))
        else:
            _ticks_keeping_range(ax.yaxis, ax.get_ylim, ax.set_ylim, at, t.get("labels"), "y", units.get("y", ""))


LIMIT_MOST = 1e200     # as shown: beyond it matplotlib's tick labels overflow (plan 23, F-214)


def _set_limits(ax, axis: str, typed: List[Optional[float]], lo: Optional[float], hi: Optional[float],
                key: str = "") -> None:
    """limits.x / limits.y (`key`: limits.right) on the plot, or a RenderError naming the setting
    (plan 23, F-214, F-215): a log axis shows numbers above 0 only; a limit larger than LIMIT_MOST
    as shown can't be labelled; matplotlib's own refusals (from ≥ to on a log axis once the
    automatic end is placed) say which limit."""
    key = key or f"limits.{axis}"
    log = (ax.get_xscale() if axis == "x" else ax.get_yscale()) == "log"
    if log and any(v is not None and v <= 0 for v in typed):
        raise RenderError(f"{key}: a log axis shows only numbers above 0, not {typed}; change the limit, "
                          "or use a linear scale")
    if any(v is not None and abs(v) > LIMIT_MOST for v in (lo, hi)):
        raise RenderError(f"{key}: {typed} is beyond what an axis can label (at most {LIMIT_MOST:g} as shown); "
                          "change the limit")
    try:
        (ax.set_xlim if axis == "x" else ax.set_ylim)(lo, hi)
    except ValueError as e:
        raise RenderError(f"{key} {typed}: {e}; change the limit") from None


def _ticks_keeping_range(axis, get_lim, set_lim, at: List[float], labels: Optional[List[str]],
                         name: str = "", unit: str = "") -> None:
    """Ticks at chosen positions without widening the range shown: matplotlib's set_ticks widens
    the view to show every tick; a tick outside the range (limits or automatic) is left out, with a
    note giving the range as shown, with its `unit`. The minor ticks go only between the typed
    ticks (`_minor_between`)."""
    lo, hi = get_lim()
    low, high = min(lo, hi), max(lo, hi)
    keep = [i for i, x in enumerate(at) if low <= x <= high]
    if len(keep) < len(at):
        shown = f"{low:.6g} … {high:.6g}" + (f" {unit}" if unit else "")
        _warn(f"ticks.{name or axis.axis_name}: {len(at) - len(keep)} of {len(at)} typed ticks are outside the "
              f"range shown ({shown}), so they are left out", RenderWarning)
    if not keep:
        return                                          # the automatic ticks stay
    kept = [at[i] for i in keep]
    axis.set_ticks(kept, labels=[labels[i] for i in keep] if labels else None)
    _set_minor_between(axis, kept)
    set_lim(lo, hi)


def _bound_minor_ticks(fig) -> None:
    """Every axis of the figure with ticks at chosen positions (a typed `ticks`, or an annotation
    call such as `set_ticks`) and matplotlib's automatic minor ticks gets the minor ticks of
    `_set_minor_between` instead, before anything is drawn (plan 23, F-204)."""
    from matplotlib.ticker import AutoMinorLocator, FixedLocator

    for a in fig.axes:
        for axis in (a.xaxis, a.yaxis, *([a.zaxis] if hasattr(a, "zaxis") else [])):
            major, minor = axis.get_major_locator(), axis.get_minor_locator()
            if isinstance(major, FixedLocator) and isinstance(minor, AutoMinorLocator):
                _set_minor_between(axis, list(major.locs))


def _set_minor_between(axis, at: List[float]) -> None:
    """Minor ticks for typed ticks, set before matplotlib places any. Its automatic minor ticks
    fill the whole axis at the spacing of the first two typed ticks, so two close ticks on a wide
    axis gave millions (refused) or billions of them, built before any check could stop them
    (plan 22 F-019, plan 23 F-026 / F-204). A log axis keeps its own minor ticks (a few per
    decade)."""
    from matplotlib.ticker import FixedLocator

    if axis.get_scale() == "log":
        return
    axis.set_minor_locator(FixedLocator(_minor_between(at, axis.axis_name)))


def _minor_between(at: List[float], axis_name: str = "y") -> List[float]:
    """Minor tick positions for typed ticks: between the first and the last typed tick, each step
    divided as matplotlib divides an automatic one (`xtick.minor.ndivs` / `ytick.minor.ndivs`;
    'auto': 5 parts for a step of 1, 2.5 or 5 × 10^n, else 4). Evenly typed ticks only: uneven ones
    get none, since their minor ticks wouldn't be evenly spaced. At most (ticks − 1) × (parts − 1)."""
    import matplotlib as mpl

    ticks = sorted(set(float(x) for x in at))
    if len(ticks) < 2:
        return []
    steps = np.diff(ticks)
    step = float(steps[0])
    if not np.allclose(steps, step, rtol=1e-6, atol=0):
        return []
    ndivs = mpl.rcParams["xtick.minor.ndivs" if axis_name == "x" else "ytick.minor.ndivs"]
    if ndivs == "auto":
        mantissa = 10 ** (np.log10(step) % 1)
        ndivs = 5 if np.isclose(mantissa, [1, 2.5, 5, 10]).any() else 4
    ndivs = max(int(ndivs), 1)
    return [ticks[0] + step * k / ndivs for k in range(1, ndivs * (len(ticks) - 1)) if k % ndivs]


def _right_for(ax, model, key: str):
    rax = right_axis(ax)
    if rax is None or getattr(model, "right", None) is None:
        _warn(f"{key}.right isn't used: this plot has no right-hand axis", RenderWarning)
        return None
    return rax


def _check_mark(item: Dict[str, Any], where: str) -> Dict[str, Any]:
    mark = item["mark"]
    if mark not in MARKS:
        raise RenderError(f"{where}: mark must be one of {', '.join(MARKS)}, not {mark!r}")
    needed, optional = MARKS[mark]
    missing = [k for k in needed if k not in item]
    if missing:
        raise RenderError(f"{where}: a {mark} needs {', '.join(missing)}")
    extra = sorted(set(item) - set(needed) - set(optional) - {"mark"})
    if extra:
        raise RenderError(f"{where}: a {mark} has no {', '.join(extra)}")

    def number(k):
        v = item[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v):
            raise RenderError(f"{where}: {k} must be a number (in the data's own unit), not {v!r}")

    for k in ("x", "y", "text_x", "text_y"):
        if k in item and not (mark == "span" and k in ("x", "y")):
            number(k)
    if mark == "span":
        ranges = [k for k in ("x", "y") if k in item]
        if len(ranges) != 1 or not (isinstance(item[ranges[0]], list) and len(item[ranges[0]]) == 2
                                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in item[ranges[0]])):
            raise RenderError(f"{where}: a span needs x: [from, to] or y: [from, to]")
    if "text" in item and not isinstance(item["text"], str):
        raise RenderError(f"{where}: text must be text")
    return dict(item)


def _draw_mark(ax, item: Dict[str, Any], f: Dict[str, float], style: "Style") -> None:
    """A mark (MARKS) drawn with its positions converted from the base unit."""
    mark = item["mark"]
    look = {k: item[k] for k in ("color", "linestyle", "linewidth", "label", "alpha") if k in item}
    a = style.figure.axes
    if mark == "vline":
        ax.axvline(item["x"] * f["x"], **{"linestyle": ":", "color": a.frame.color, **look})
    elif mark == "hline":
        ax.axhline(item["y"] * f["y"], **{"linestyle": ":", "color": a.frame.color, **look})
    elif mark == "span":
        axis = "x" if "x" in item else "y"
        lo, hi = (v * f[axis] for v in item[axis])
        (ax.axvspan if axis == "x" else ax.axhspan)(lo, hi, **{"alpha": 0.15, "color": a.frame.color, "linewidth": 0, **look})
    elif mark == "text":
        ax.annotate(mathsafe(item["text"]), (item["x"] * f["x"], item["y"] * f["y"]),
                    **{k: item[k] for k in ("color", "fontsize") if k in item})
    elif mark == "arrow":
        ax.annotate(mathsafe(item["text"]), (item["x"] * f["x"], item["y"] * f["y"]),
                    xytext=(item["text_x"] * f["x"], item["text_y"] * f["y"]),
                    arrowprops={"arrowstyle": "->", "color": item.get("color", a.frame.color),
                                "linewidth": a.frame.linewidth_pt},
                    **{k: item[k] for k in ("color", "fontsize") if k in item})
    elif mark == "letter":
        ax.annotate(mathsafe(item["text"]), (0.02, 0.98), xycoords="axes fraction", va="top", ha="left",
                    fontweight="bold", **{k: item[k] for k in ("fontsize",) if k in item})


def _check_annotation(item: Any, where: str) -> Dict[str, Any]:
    """One annotation item checked (see check_annotations)."""
    if isinstance(item, dict) and "mark" in item:
        return _check_mark(item, where)
    if not isinstance(item, dict):
        raise RenderError(f"{where} must be an object like {{\"method\": \"axvline\", \"args\": [1.0]}}, "
                          f"not {type(item).__name__}")
    extra = sorted(str(k) for k in item if k not in _ANNOTATION_KEYS)
    if extra:
        raise RenderError(f"{where}: unknown key(s) {extra}; use method or patch, args, kwargs, on")
    if ("method" in item) == ("patch" in item):
        raise RenderError(f"{where} needs exactly one of 'method' (an Axes method, e.g. axvline) "
                          "or 'patch' (a matplotlib.patches class, e.g. Rectangle)")
    if not isinstance(item.get("args", []), list):
        raise RenderError(f"{where}: args must be a list, not {type(item['args']).__name__}")
    if not isinstance(item.get("kwargs", {}), dict):
        raise RenderError(f"{where}: kwargs must be an object, not {type(item['kwargs']).__name__}")
    target = item.get("on", "axes")
    if target not in TARGETS:
        raise RenderError(f"{where}: on must be one of {', '.join(TARGETS)}, not {target!r}")
    if "method" in item:
        name = item["method"]
        if not isinstance(name, str):
            raise RenderError(f"{where}: method must be text, not {type(name).__name__}")
        why = _refused(target, name)
        if why:
            raise RenderError(f"{where}: {why}")
        cls = _target_class(target)
        methods = _axes_methods() if target in ("axes", "right_axes") else sorted(
            n for n in dir(cls) if not n.startswith("_") and callable(getattr(cls, n, None)))
        if name not in methods:
            raise RenderError(f"{where}: matplotlib's {cls.__name__} has no method {name!r}{_suggest(name, methods)}")
    else:
        if target not in ("axes", "right_axes"):
            raise RenderError(f"{where}: a patch is drawn on the axes (on: axes or right_axes)")
        name = item["patch"]
        if not isinstance(name, str):
            raise RenderError(f"{where}: patch must be text, not {type(name).__name__}")
        patches = _patch_classes()
        if name not in patches:
            raise RenderError(f"{where}: matplotlib.patches has no shape {name!r}{_suggest(name, patches)}")
    return dict(item)


def _auto_prefix(q: QuantityStyle, unit: str, auto: bool) -> bool:
    """Whether _unit_scale picks this axis' unit prefix automatically (so it may change)."""
    return auto and q.prefix is None and unit in AUTO_UNITS


def _annotate(ax, d, spec, auto_axes: List[Tuple[str, str]]) -> None:
    """Draw the spec's annotations: each calls one Axes method, or adds one patch."""
    items = spec.get("annotations") or []
    if not items:
        return
    _prefix_note(items, auto_axes, None)
    saved = getattr(d, "matplotlib", None)
    for i, item in enumerate(items):
        args, kwargs = list(item.get("args", [])), dict(item.get("kwargs", {}))
        try:
            if "patch" in item:
                import matplotlib.patches as mpatches

                name = item["patch"]
                ax.add_patch(getattr(mpatches, name)(*args, **kwargs))
            else:
                name = item["method"]
                getattr(ax, name)(*args, **kwargs)
        except Exception as e:
            versions = (f" (the view was saved with matplotlib {saved}; this is {matplotlib.__version__})"
                        if saved and saved != matplotlib.__version__ else "")
            raise RenderError(f"annotations[{i}] ({name}): {type(e).__name__}: {e}{versions}") from e


# ---- calls and the units their numbers are in (plan 26, F-1408, F-1409, F-1700) --------------------

# Axes methods whose numbers are on one axis only; any other call on the axes: both x and y.
ONE_AXIS_METHODS = {"axvline": ("x",), "axvspan": ("x",), "axhline": ("y",), "axhspan": ("y",)}
AXIS_NAMES = {"x": "horizontal axis", "y": "vertical axis", "right": "right-hand axis", "color": "colour bar"}
# Plot settings that never change what an axis shows (its unit and prefix).
_LOOK_KEYS = frozenset({"annotations", "title", "x_label", "y_label", "z_label", "curves", "limits", "ticks"})


def call_axes(item: Dict[str, Any]) -> Tuple[str, ...]:
    """The axes (x, y, right, color) whose shown numbers a call's numbers are in: `axhline(1.5)`
    is 1.5 of what the vertical axis shows. A mark (its numbers are in the data's own unit), a
    call on the legend, and an `annotate` placed in fractions of the axes or figure: none."""
    if "mark" in item:
        return ()
    on = item.get("on", "axes")
    if on in ("xaxis", "yaxis"):
        return (on[0],)
    if on == "colorbar":
        return ("color",)
    if on not in ("axes", "right_axes"):
        return ()
    name = item.get("method") or ""
    kwargs = item.get("kwargs") or {}
    if name == "annotate":
        where = kwargs.get("xycoords", "data")
        text = kwargs.get("textcoords", where)
        if where != "data" and text != "data":
            return ()
    axes = ONE_AXIS_METHODS.get(name, ("x", "y"))
    return tuple("right" if a == "y" else a for a in axes) if on == "right_axes" else axes


def _prefix_of(shown: str) -> Optional[str]:
    """The automatic prefix in a shown unit ("G" in GHz), or None ("" for a unit without one)."""
    if shown in AUTO_UNITS:
        return ""
    for p in sorted(PREFIXES, key=len, reverse=True):
        if p and shown.startswith(p) and shown[len(p):] in AUTO_UNITS:
            return p
    return None


def _prefix_note(items: List[Dict[str, Any]], auto_axes: List[Tuple[str, str]],
                 units: Optional[Dict[str, str]]) -> None:
    """The note that calls on an axis whose unit prefix is chosen automatically may move with it:
    only for the axes the calls are on (F-1408: calls on a dB axis say nothing about the
    frequency axis' GHz), naming the prefix shown now, the one the calls are written for. Without
    `units` (what each axis shows), every automatic axis is named when a call is on any axis."""
    on = {a for c in items for a in call_axes(c)}
    if not auto_axes or not on:
        return
    if units:
        auto_axes = [(n, u) for n, u in auto_axes if any(units.get(a) == u for a in on)]
        if not auto_axes:
            return
    names = ", ".join(f"'{n}' (now {u})" for n, u in auto_axes)
    first, shown = auto_axes[0]
    now = _prefix_of(shown)
    example = f'quantities.{first}.prefix: "{now}"' if now is not None else f"quantities.{first}.prefix"
    _warn(f"annotations use the units shown on the axes, but the unit prefix of {names} is chosen "
          "automatically and may change with the data or style; set a fixed prefix "
          f"(style quantities, e.g. {example}, the prefix they are written for)", RenderWarning)


def _call_name(item: Dict[str, Any]) -> str:
    return item.get("method") or item.get("patch") or item.get("mark") or "?"


def _numbered(items: List[Tuple[int, Dict[str, Any]]]) -> str:
    """annotations[0] (axhspan 'drive band') and [1] (axhline): a call's legend label, when it has
    one, says which line or band it is (the index alone doesn't, to a reader of the figure)."""
    def name(c: Dict[str, Any]) -> str:
        label = (c.get("kwargs") or {}).get("label")
        return f"{_call_name(c)} '{label}'" if isinstance(label, str) and label and not label.startswith("_")             else _call_name(c)

    parts = [f"[{i}] ({name(c)})" for i, c in items]
    joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return "annotations" + joined


def _bare(item: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if k != "_index"}


def view_units(d: "lbd.Dataset", view: Any, style: Style) -> Optional[Dict[str, str]]:
    """What each axis shows (unit with its prefix) when the view `view` (a saved plot spec) is
    drawn from `d` with `style`; None when it can't be worked out (the view can't be drawn, or
    the data of one of its values isn't loaded)."""
    if not isinstance(view, dict):
        return None
    base = without_saved_view(flat(d))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            resolved = resolve_spec(base, figure_spec(base, dict(view)), warn_unused=False)
            if any(base.values[n].data is None for n in needed_values(base, resolved)):
                return None
            with matplotlib.rc_context(style.to_rcparams()):
                model = kinds.KINDS[resolved["kind"]].prepare(base, resolved, style)
    except (RenderError, KeyError, ValueError, TypeError):
        return None
    return dict(getattr(model, "units", None) or {})


def _view_calls(view: Any) -> List[Dict[str, Any]]:
    """A saved view's annotation calls (not marks) that are on an axis, as checked."""
    items = (view or {}).get("annotations") if isinstance(view, dict) else None
    if not isinstance(items, list):
        return []
    try:
        checked = check_annotations(items)
    except RenderError:
        return []
    return [c for c in checked if call_axes(c)]


def _moved(calls: List[Tuple[int, Dict[str, Any]]], before: Dict[str, str], after: Dict[str, str]):
    """{(axis, unit before, unit after): [(index, call)]} for the calls on an axis whose shown
    unit differs between `before` and `after`."""
    out: Dict[Tuple[str, str, str], List[Tuple[int, Dict[str, Any]]]] = {}
    for i, c in calls:
        for axis in call_axes(c):
            if axis in before and axis in after and before[axis] != after[axis]:
                out.setdefault((axis, before[axis], after[axis]), []).append((i, c))
                break
    return out


def _unit_words(unit: str) -> str:
    return unit or "no unit"


def _calls_for_shown_units(d, spec: Dict[str, Any], calls: List[Dict[str, Any]], model, style: Style,
                           saved_view: Any) -> List[Dict[str, Any]]:
    """The calls to draw: a call of the saved view whose axis now shows another unit or prefix
    than the saved view does (a value left out: V becomes mV) is left out, with a note naming it
    (F-1409): its numbers would be somewhere else in the data. A call that isn't the saved view's
    (added or changed since) is written for the axes as shown now and is drawn."""
    saved = [_bare(c) for c in _view_calls(saved_view)]
    from_view = [(c["_index"], c) for c in calls if "mark" not in c and call_axes(c) and _bare(c) in saved]
    if not from_view:
        return calls
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            view = resolve_spec(without_saved_view(flat(d)), figure_spec(d, dict(saved_view)), warn_unused=False)
        except RenderError:
            return calls
    if {k: v for k, v in view.items() if k not in _LOOK_KEYS} == {k: v for k, v in spec.items() if k not in _LOOK_KEYS}:
        return calls                                     # drawn as saved: the same units
    before = view_units(d, saved_view, style)
    now = dict(getattr(model, "units", None) or {})
    if before is None:
        return calls
    moved = _moved(from_view, before, now)
    left_out = set()
    for (axis, old, new), items in moved.items():
        one = len(items) == 1
        _warn(f"{_numbered(items)} {'is' if one else 'are'} left out: {'it was' if one else 'they were'} written for "
              f"the {AXIS_NAMES[axis]} in {_unit_words(old)}, which now shows {_unit_words(new)}, so "
              f"{'its numbers' if one else 'their numbers'} would be somewhere else in the data. Fix that axis' "
              f"prefix (style quantities) to show {_unit_words(old)}, or change {'it' if one else 'them'} for "
              f"{_unit_words(new)}", RenderWarning)
        left_out |= {i for i, _ in items}
    return [c for c in calls if c.get("_index") not in left_out]


def calls_moved(d: "lbd.Dataset", old: Style, new: Style) -> Optional[str]:
    """Why the saved view's calls would be somewhere else in the data if `d` were drawn with the
    style `new` instead of `old` (an axis they are on shows another prefix), or None (F-1700).
    `d` needs the data of the saved view's values."""
    calls = list(enumerate(check_annotations((d.plot or {}).get("annotations") or []))) \
        if isinstance(d.plot, dict) and isinstance(d.plot.get("annotations"), list) else []
    calls = [(i, c) for i, c in calls if call_axes(c)]
    if not calls:
        return None
    before, after = view_units(d, d.plot, old), view_units(d, d.plot, new)
    if before is None or after is None:
        return None
    moved = _moved(calls, before, after)
    if not moved:
        return None
    parts = []
    for (axis, was, will), items in moved.items():
        parts.append(f"{_numbered(items)} {'is' if len(items) == 1 else 'are'} written for the {AXIS_NAMES[axis]} in "
                     f"{_unit_words(was)}; with this style it shows {_unit_words(will)}")
    many = sum(len(v) for v in moved.values()) > 1
    return (f"its {'; '.join(parts)}, so the call{'s' if many else ''} would be somewhere else in the data: open the "
            "file on the Figure page to change the call or the style")


def reference_values(header: "lbd.Dataset", view: Any) -> List[str]:
    """The values a saved view with calls reads, so that the units its calls were written for can
    be worked out while another view is drawn (F-1409); [] for a view without calls."""
    if not _view_calls(view):
        return []
    base = without_saved_view(flat(header))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return needed_values(base, resolve_spec(base, figure_spec(base, dict(view)), warn_unused=False))
    except (RenderError, KeyError, ValueError, TypeError):
        return []


LEGEND_DOT_PT = 6.0        # a legend's dots are at least this wide, whatever the plotted points' size (16.11)


def readable_dots(legend: Any) -> None:
    """A legend's markers at least LEGEND_DOT_PT wide, so that their colour can be seen: they copy
    the plotted points, which may be tiny (a scatter of many points). Bigger ones stay."""
    if legend is None:
        return
    for h in legend.legend_handles:
        if hasattr(h, "get_sizes") and len(h.get_sizes()):        # a scatter's points (area in pt²)
            h.set_sizes(np.maximum(h.get_sizes(), LEGEND_DOT_PT ** 2))
        elif hasattr(h, "get_marker") and h.get_marker() not in (None, "None", "", " "):
            h.set_markersize(max(h.get_markersize(), LEGEND_DOT_PT))


# The places beside the plot (plan 21.2b): (matplotlib's place for a figure legend, the corner that
# sits at a chosen position). A figure legend with constrained layout goes beyond everything at that
# side (a right-hand axis, a colour bar, the title) and the plot area gets smaller to make room.
LEGEND_OUTSIDE_PLACES = {
    "outside right": ("outside right upper", "upper left"),
    "outside top": ("outside upper center", "lower left"),
}
LEGEND_TOP_COLUMNS = 4         # at most this many entries side by side in a legend above the plot
# Without constrained layout (a figure that isn't LBD's own), a legend beside the plot is an Axes
# legend at these points (parts of the plot area): it may then cover a right-hand axis or a title.
LEGEND_OUTSIDE_ANCHORS = {"outside right": (1.02, 1.0), "outside top": (0.0, 1.02)}


def legend_place(legend, entries: int, constrained: bool = True) -> Tuple[str, Dict[str, Any]]:
    """Where the style's legend (LegendStyle) goes: ("axes" or "figure", the legend's keywords).

    `location` alone; with `anchor` the legend's `location` corner at that point of the plot area
    (parts of it); "best" has no corner, so with an anchor it is the upper-right one (plan 21.2a).
    "outside right" / "outside top" without an anchor: a figure legend beside or above everything
    (constrained layout makes room); with one, the corner facing the plot at the anchor (21.2b).
    """
    columns = {"ncols": min(entries, LEGEND_TOP_COLUMNS)} if legend.location == "outside top" else {}
    outside = LEGEND_OUTSIDE_PLACES.get(legend.location)
    if outside is not None:
        figure_loc, corner = outside
        if legend.anchor is None and constrained:
            return "figure", {"loc": figure_loc, **columns}
        anchor = legend.anchor if legend.anchor is not None else LEGEND_OUTSIDE_ANCHORS[legend.location]
        return "axes", {"loc": corner, "bbox_to_anchor": tuple(anchor), **columns, **_on_the_point(legend)}
    if legend.anchor is None:
        return "axes", {"loc": legend.location}
    loc = "upper right" if legend.location == "best" else legend.location
    return "axes", {"loc": loc, "bbox_to_anchor": tuple(legend.anchor), "borderaxespad": 0.0}


def _on_the_point(legend) -> Dict[str, Any]:
    """A position puts the legend's corner exactly on its point (no padding between them), so a
    legend dragged on the Figure page lands where it was dropped (plan 21.2c)."""
    return {"borderaxespad": 0.0} if legend.anchor is not None else {}


def _standard_legend(fig, ax):
    """The legend this rule made (on the axes, or beside the plot on the figure), or None."""
    figure_legends = list(fig.legends) if fig is not None else []
    return next((g for g in [ax.get_legend(), *figure_legends]
                 if g is not None and getattr(g, "_lbd_standard", False)), None)


def _remove_standard_legend(ax) -> None:
    """Remove the legend this rule made before (on the axes, or beside the plot on the figure)."""
    fig = ax.figure
    for legend in [ax.get_legend(), *(fig.legends if fig is not None else [])]:
        if legend is not None and getattr(legend, "_lbd_standard", False):
            legend.remove()


def _legend(ax, a) -> None:
    """The legend of the labelled entries (curves, and annotations with a label), when the style's
    `legend.show` wants one for that many (LegendStyle.shown_for), where `legend_place` says."""
    _remove_standard_legend(ax)                        # made again: never two
    handles, labels = ax.get_legend_handles_labels()
    right = right_axis(ax)
    if right is not None:                              # one legend for both sides (20.1)
        h, lab = right.get_legend_handles_labels()
        handles, labels = handles + h, labels + lab
    if a.legend.shown_for(len(handles)):
        from matplotlib.layout_engine import ConstrainedLayoutEngine

        fig = ax.figure
        engine = fig.get_layout_engine() if fig is not None else None
        constrained = isinstance(engine, ConstrainedLayoutEngine)
        on, keywords = legend_place(a.legend, len(handles), constrained)
        legend = (fig if on == "figure" else ax).legend(handles, labels, **keywords)
        if on == "figure" and a.legend.location == "outside top":
            legend = _fit_width(fig, legend, handles, labels, keywords)
        if on == "axes" and keywords.get("loc") == "best" and "bbox_to_anchor" not in keywords and not a.legend.frame:
            _background_where_crowded(legend, ax)
        legend._lbd_standard = True                    # made by this rule: build_figure makes it again (20a §12)
        readable_dots(legend)


LEGEND_COVERS_AT_MOST = 0.05     # of the curves' points: more under a legend without a frame, it gets a background


def _background_where_crowded(legend, ax) -> None:
    """A legend at best, without a frame, gets a background (the plot's colour) when even the best
    place has more than LEGEND_COVERS_AT_MOST of the curves' points under it: the curves no longer
    run through its texts (F-1420). Decided at each drawing, once matplotlib has placed it."""
    draw = legend.draw

    def draw_with_room(renderer):
        legend.set_frame_on(False)
        box = legend.get_window_extent(renderer)
        right = right_axis(ax)
        lines = ax.get_lines() + (right.get_lines() if right is not None else [])
        points = [line.get_transform().transform(line.get_xydata()) for line in lines if line.get_visible()]
        xy = np.concatenate(points) if points else np.empty((0, 2))
        xy = xy[np.isfinite(xy).all(axis=1)]
        inside = ((xy[:, 0] >= box.x0) & (xy[:, 0] <= box.x1) & (xy[:, 1] >= box.y0) & (xy[:, 1] <= box.y1)).sum()
        if xy.size and inside > LEGEND_COVERS_AT_MOST * len(xy):
            legend.set_frame_on(True)
            frame = legend.get_frame()
            frame.set_facecolor(ax.get_facecolor() if ax.patch.get_visible() else ax.figure.get_facecolor())
            frame.set_edgecolor("none")
            frame.set_alpha(None)
        return draw(renderer)

    legend.draw = draw_with_room


def _fit_width(fig, legend, handles, labels, keywords):
    """A legend above the plot with as many entries side by side as fit the figure's width (one
    row of all of them was cut at both edges, F-1419); a note when even one column is wider."""
    renderer = fig._get_renderer()
    columns = keywords.get("ncols", 1)
    while columns > 1 and legend.get_window_extent(renderer).width > fig.bbox.width:
        legend.remove()
        columns -= 1
        legend = fig.legend(handles, labels, **{**keywords, "ncols": columns})
    if legend.get_window_extent(renderer).width > fig.bbox.width:
        _warn("The legend is wider than the figure, so it is cut at both edges: shorten the legend names "
              "(Curves), make the figure wider or the legend text smaller", RenderWarning)
    return legend


def pick_dict(file_spec: Dict[str, Any], key: str, check: Callable[[Any], Any], d) -> Dict[str, Any]:
    raw = file_spec.get(key)
    if not raw:
        return {}
    try:
        return check(raw)
    except RenderError as e:
        _warn(f"{_where(d)}saved view: {e}; ignored", RenderWarning)
        return {k: v for k, v in raw.items() if k in d.axes} if isinstance(raw, dict) else {}


def _single_number(v) -> str:
    """A single number (0-D value) for messages: "'T1' (21 µs)", or "'T1'" if it wasn't read."""
    if v.data is None:
        return repr(v.name)
    x = np.asarray(v.data)
    if np.iscomplexobj(x):
        return f"{v.name!r} ({complex(x):.6g} {v.unit})".replace(" )", ")")
    factor, unit = prefix_scale(x, v.unit, "auto", warn=False)
    return f"{v.name!r} ({float(x) * factor:.6g} {unit})".replace(" )", ")")


def _on_levels(d, name: str) -> bool:
    """A value on two levels or more of an axis group: it has its own way to be a map (groupmap.py)."""
    from . import groupmap

    return groupmap.levels(d, name) is not None


def _swept(value) -> List[str]:
    """The value's axes with more than one point; the others are fixed parameters."""
    return [a for a, n in zip(value.axes, value.shape) if n > 1]


def _is_point(d, axis: str) -> bool:
    """An axis of one data point (drawing code's flat view marks it `point_of`), not a sweep."""
    return getattr(d.axes[axis], "point_of", None) is not None


def position_text(axis, i: int) -> Optional[str]:
    """The text of position i of an axis with elements (format 1.2), or None."""
    elements = getattr(axis, "elements", None)
    return elements[i] if elements is not None and 0 <= i < len(elements) else None


def _element_axis(axis, ticks: Optional[Tuple[np.ndarray, List[str]]]) -> None:
    """An axis with elements: its texts at their positions, no minor ticks between them."""
    if ticks is None:
        return
    from matplotlib.ticker import NullLocator

    axis.set_ticks(*ticks)
    axis.set_minor_locator(NullLocator())


MAX_ELEMENT_TICKS = 15     # an axis with elements shows at most this many of them (every k-th)


def _element_ticks(axis, f: float) -> Optional[Tuple[np.ndarray, List[str]]]:
    """Tick positions (in plot units) and texts for an axis with elements, or None."""
    elements = getattr(axis, "elements", None)
    if elements is None:
        return None
    step = max(1, math.ceil(len(elements) / MAX_ELEMENT_TICKS))
    pos = np.asarray(axis.data, dtype=float)[::step] * f
    return pos, [mathsafe(e) for e in elements[::step]]


def _category_ticks(d, spec: Dict[str, Any], f: float) -> Optional[Tuple[np.ndarray, List[str]]]:
    """Ticks (in plot units) naming the numbers of the plotted values when they have categories
    (19.6), the same for all of them and real; else None."""
    values = [d.values[n] for n in spec.get("values", []) if n in d.values]
    cats = [getattr(v, "categories", None) for v in values]
    if not cats or cats[0] is None or any(c != cats[0] for c in cats) or any(v.dtype.startswith("complex") for v in values):
        return None
    step = max(1, math.ceil(len(cats[0]) / MAX_ELEMENT_TICKS))
    return np.arange(len(cats[0]), dtype=float)[::step] * f, [mathsafe(c) for c in cats[0][::step]]


def _slices(d, axes: List[str], index_in: Dict[str, Any], spec: Dict[str, Any]):
    slices = []
    explicit = spec.get("index") or {}
    for a in axes:
        n = len(d.axes[a])
        raw = index_in.get(a, 0)
        try:
            i = _as_index(raw, a, n)
        except RenderError as e:
            if a in explicit:
                raise
            _warn(f"{_where(d)}saved view: {e}; using the first point", RenderWarning)
            i = 0
        ax = d.axes[a]
        item = {"axis": a, "index": i, "length": n, "label": ax.label, "unit": ax.unit, "value": _num(ax.data[i])}
        if getattr(ax, "elements", None) is not None:          # an axis with elements (format 1.2)
            item.update(text=position_text(ax, i), elements=ax.elements)
        slices.append(item)
    return {s["axis"]: s["index"] for s in slices}, slices


def _as_index(raw: Any, axis: str, n: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, numbers.Real):
        raise RenderError(f"index of '{axis}' must be a whole number, not {raw!r}")
    if not float(raw).is_integer():
        raise RenderError(f"index of '{axis}' must be a whole number, not {raw!r}")
    i = int(raw)
    if not -n <= i < n:
        raise RenderError(f"index {i} is out of range for axis '{axis}' (it has {n} points: 0…{n - 1}, "
                          f"or -1…-{n} from the end)")
    return i % n


def _pick(requested: Any, choices: List[str], role: str) -> str:
    if requested not in choices:
        raise RenderError(f"{requested!r} can't be used as {role}; choose from {choices}")
    return requested


def _empty(v: Any) -> bool:
    """An empty list or object: no setting given (e.g. annotations=[])."""
    return isinstance(v, (list, tuple, dict)) and not v


def _where(d) -> str:
    return f"{d.path.name}: " if getattr(d, "path", None) else ""


def _num(x: Any) -> Any:
    x = x.item() if hasattr(x, "item") else x
    return x if not isinstance(x, float) or math.isfinite(x) else None


def _legend_label(axis, value: Any, i: Optional[int] = None) -> str:
    """'Power = −60 dBm': one point of an axis in a legend (with a real minus, like the tick labels).
    Position i of an axis with elements: 'Prepared state = excited'; of a data point's axis, the
    element alone ('x')."""
    text = None if i is None else position_text(axis, i)
    if text is not None:
        return mathsafe(text) if getattr(axis, "point_of", None) is not None else f"{mathsafe(axis.label)} = {mathsafe(text)}"
    number = _fmt(value).replace("-", "−")
    return f"{mathsafe(axis.label)} = {number} {axis.unit}".strip()


def _fmt(x: Any) -> str:
    """A coordinate for a legend or slider label (NaN-safe)."""
    v = x.item() if hasattr(x, "item") else x
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


# ---- data helpers ---------------------------------------------------------------


def _take(v: "lbd.Value", keep: List[str], index: Dict[str, int]) -> np.ndarray:
    """Slice a value down to the axes in `keep`, in that order."""
    idx = tuple(slice(None) if a in keep else index.get(a, 0) for a in v.axes)
    arr = np.asarray(v._read(idx if v.axes else ()))       # a value opened with lbd.open: only this part
    remaining = [a for a in v.axes if a in keep]
    order = [remaining.index(a) for a in keep if a in remaining]
    return np.transpose(arr, order) if len(order) > 1 else arr


def _unwrap(phase: np.ndarray, axis: int) -> np.ndarray:
    """np.unwrap along `axis`, skipping missing points (np.unwrap would make everything after a
    NaN missing too). One number has nothing to unwrap (plan 23, F-214)."""
    if np.ndim(phase) == 0:
        return np.array(phase, dtype=float)
    p = np.moveaxis(np.array(phase, dtype=float), axis, -1)
    flat = p.reshape(-1, p.shape[-1]) if p.ndim else p.reshape(1, 1)
    for row in flat:
        ok = np.isfinite(row)
        if ok.sum() > 1:
            row[ok] = np.unwrap(row[ok])
    return np.moveaxis(flat.reshape(p.shape), -1, axis)


def whole_numbers(v: "lbd.Value", mode: str) -> Optional[np.ndarray]:
    """A value's numbers as shown in a complex mode, over all of it (every slider position), flat;
    None when its data isn't held whole (read by part: reading it all would cost too much). Used
    to choose one unit prefix and one range for every slider position (16.49)."""
    if not isinstance(v.data, np.ndarray):
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        numbers = apply_complex(v.data, v.label, v.unit, mode)[0]
    return np.ravel(numbers)


def whole_range(arrays: Sequence[Optional[np.ndarray]]) -> Optional[Tuple[float, float]]:
    """The lowest and highest finite number of these arrays; None if any is missing or none is finite."""
    if any(a is None for a in arrays):
        return None
    parts = [a[np.isfinite(a)] for a in arrays if a is not None and a.size]
    parts = [p for p in parts if p.size]
    if not parts:
        return None
    return float(min(p.min() for p in parts)), float(max(p.max() for p in parts))


def apply_complex(arr: np.ndarray, label: str, unit: str, mode: str, axis: int = 0) -> Tuple[np.ndarray, str, str]:
    """Turn data into what is plotted for a complex mode: (numbers, label, unit).

    Real data is returned unchanged for every mode (see resolve_spec, which warns). The unwrapped
    phases remove the 2π jumps along `axis`, the direction of the plot's x (the traces).
    """
    if mode not in COMPLEX_MODES:
        raise RenderError(f"unknown complex mode {mode!r}; use one of {COMPLEX_MODES}")
    if not np.iscomplexobj(arr):
        return (arr.astype(float, copy=False) if arr.dtype.kind in "biu" else arr), label, unit
    if mode in ("abs", "iq"):
        return np.abs(arr), f"|{label}|", unit
    if mode == "db":
        mag = np.abs(arr)
        if np.any(mag == 0):
            _warn(f"'{label}' has zeros; their dB value (-inf) is not drawn", RenderWarning)
        with np.errstate(divide="ignore"):
            return 20 * np.log10(mag), f"|{label}|", "dB"
    if mode == "phase":
        return np.angle(arr), f"arg {label}", "rad"
    if mode == "phase_deg":
        return np.degrees(np.angle(arr)), f"arg {label}", "°"
    if mode == "phase_unwrap":
        return _unwrap(np.angle(arr), axis), f"arg {label}", "rad"
    if mode == "phase_deg_unwrap":
        return np.degrees(_unwrap(np.angle(arr), axis)), f"arg {label}", "°"
    if mode == "real":
        return arr.real, f"Re {label}", unit
    return arr.imag, f"Im {label}", unit


def find_quantity(style: Style, name: str, label: str, mode: Optional[str]) -> QuantityStyle:
    """The fixed scale for a quantity: by `<name>.<mode>`, then name, then label; else defaults."""
    q = style.quantities
    for key in ([f"{name}.{mode}"] if mode else []) + [name, label]:
        if key in q:
            return q[key]
    return QuantityStyle()


def _unit_scale(values, unit: str, q: QuantityStyle, auto: bool) -> Tuple[float, str]:
    """(factor, unit) for one axis or colour scale: the quantity's fixed prefix, else automatic."""
    if q.prefix is not None:
        if q.prefix and not unit:
            _warn(f"a unit prefix {q.prefix!r} is set for a quantity without a unit; ignored", UnitWarning)
            return 1.0, unit
        return prefix_scale(values, unit, q.prefix)
    if auto:
        return prefix_scale(values, unit, "auto", warn=False)
    return 1.0, unit


def _norm(q: QuantityStyle, factor: float = 1.0) -> mcolors.Normalize:
    vmin = None if q.vmin is None else q.vmin * factor
    vmax = None if q.vmax is None else q.vmax * factor
    return mcolors.LogNorm(vmin=vmin, vmax=vmax) if q.scale == "log" else mcolors.Normalize(vmin=vmin, vmax=vmax)


def _label_of(d, name: str) -> str:
    """A value's or axis' label as the page shows it (its name when it has none), for notes."""
    item = d.values.get(name) if hasattr(d, "values") else None
    item = item if item is not None else (d.axes.get(name) if hasattr(d, "axes") else None)
    return (getattr(item, "label", None) or name) if item is not None else name


def map_axis_scale(scale: str, raw: np.ndarray, key: str, axis) -> str:
    """The scale a map's axis is drawn with. A log scale (often carried over from another plot
    type, plan 23 F-016) on an axis with no place above 0 can't show anything: it is drawn linear,
    with a note naming the setting; one with some places at or below 0 leaves those out, with a
    note (`_check_log`)."""
    if scale != "log":
        return scale
    finite = raw[np.isfinite(raw)]
    if finite.size and not np.any(finite > 0):
        _warn(f"{key}: every place of the axis {axis.label or axis.name} is at or below 0, so it is drawn on a "
              "linear scale", RenderWarning)
        return "linear"
    _check_log(raw, f"the axis {axis.label or axis.name}")
    return scale


def _check_log(values: np.ndarray, what: str) -> None:
    finite = values[np.isfinite(values)] if values.size else values
    if finite.size and np.any(finite <= 0):
        _warn(f"{what} uses a log scale but has values <= 0; those points are not drawn", RenderWarning)


# ---- drawing ---------------------------------------------------------------------


def new_figure(style: Style) -> Figure:
    """A Figure of the style's size (no pyplot involved; safe in servers and threads)."""
    from .style import MM

    return Figure(figsize=(style.figure.width_mm * MM, style.figure.height_mm * MM), layout="constrained")


def build_figure(d: "lbd.Dataset", spec: Dict[str, Any], style: Style,
                 fig: Optional[Figure] = None, ax=None, saved_view: Any = None):
    """Draw a resolved spec. Call inside `matplotlib.rc_context(style.to_rcparams())`.

    `d` must have the data of the plotted values loaded (and of `x`/`color` if they are values).
    `saved_view`: the file's saved view, whose calls were written for the axes as it shows them
    (a call whose axis now shows another prefix is left out, with a note; F-1409); its values'
    data is needed too. Returns (figure, axes).
    """
    d = flat(d)
    if ax is None:
        fig = fig or new_figure(style)
    else:
        fig = ax.figure
    kind = kinds.KINDS[spec["kind"]]
    model = kind.prepare(d, spec, style)
    if ax is None:
        fig._lbd_model = model                            # what shown_axes reads (the Figure page)
    if ax is None:
        ax = kind.make_axes(fig, model)
    # The order by target (plan 20a §12), so nothing the user sets is overwritten by LBD:
    # 1. LBD draws (without the calls), then the title and the tick setup;
    calls = [{**c, "_index": i} for i, c in enumerate(spec.get("annotations") or [])]
    if saved_view is not None:
        calls = _calls_for_shown_units(d, spec, calls, model, style, saved_view)
    before = list(fig.axes)
    drawn = kind.draw(fig, ax, model, d, {**spec, "annotations": []}, style)
    # LBD's ticks (plan 28 item 16), after the scales and norms, before typed ticks and the calls
    ticks.use_lbd_ticks(ticks.lbd_axes(fig, ax, before))
    _quick_dense_points(ax)
    for a in ax.artists:                                  # numbers that don't fit: a note in a figure (F-1421)
        if hasattr(a, "say") and hasattr(a, "fit"):
            a.say = True
    if kind.name == "curve" and isinstance(drawn, list):
        _apply_curves(ax, model, drawn, spec)              # each curve's look, before the legend is made
        if fig is not None:                                # the curves as drawn: the Figure page's Curves rows
            fig._lbd_curves = _drawn_curves(model, drawn)
    if spec.get("title"):
        room = getattr(ax, "_lbd_title_room_pt", 0.0)     # captions above the plot (a matrix's Re / Im)
        ax.set_title(mathsafe(spec["title"]), **({"pad": matplotlib.rcParams["axes.titlepad"] + room} if room else {}))
    apply_axis_text(ax, style)
    _right_look(ax, style)
    _apply_positions(fig, ax, model, spec)
    auto = getattr(model, "auto_axes", None) or getattr(getattr(model, "bars", None), "auto_axes", None) or []
    # 2. the calls on the axes, axis, right axes, colour bar, in list order;
    factors = {"x": getattr(model, "xf", 1.0) or 1.0, "y": getattr(model, "yf", 1.0) or 1.0}
    _calls(fig, ax, d, [c for c in calls if c.get("on", "axes") != "legend"], auto, factors, style,
           getattr(model, "units", None))
    _bound_minor_ticks(fig)                              # also after a call's set_ticks (F-204)
    # 3. the legend, made from every labelled artist (also the calls' own: an axvline with a label)
    #    and from the curves as they look now: on the axes, or beside the plot on the figure (F-1202);
    legend = _standard_legend(fig, ax) or ax.get_legend()
    if legend is not None and getattr(legend, "_lbd_standard", False):
        legend.remove()
        _legend(ax, style.figure.axes)
    elif legend is None and any((c.get("kwargs") or {}).get("label") or c.get("label") for c in calls) and kind.name != "bars":
        _legend(ax, style.figure.axes)
    # 4. the calls on the legend.
    _calls(fig, ax, d, [c for c in calls if c.get("on", "axes") == "legend"], [])
    _plain_bad_math(fig)
    _check_title_width(fig, ax)
    if getattr(ax, "name", "") != "3d":
        _TextsInTheFigure(ax, getattr(fig, "_lbd_call_texts", []))
    return fig, ax


def _quick_dense_points(ax) -> None:
    """A dense scatter (drawn as a picture, SCATTER_RASTER_ABOVE) of one colour without an edge
    gets an edge of its own colour and no width: it looks the same, and matplotlib then draws
    every point as one stamped marker, several times quicker (F-1308: a million points took
    seconds to minutes). Without an edge matplotlib draws each point on its own."""
    from matplotlib.collections import PathCollection

    for c in ax.collections:
        if (isinstance(c, PathCollection) and c.get_rasterized() and len(c.get_offsets()) > SCATTER_RASTER_ABOVE
                and len(c.get_facecolor()) == 1 and len(c.get_edgecolor()) == 0 and c.get_array() is None):
            c.set_edgecolor(c.get_facecolor())
            c.set_linewidth(0.0)


class _TextsInTheFigure(Artist):
    """At each drawing, once the layout is made and before the axes draw their ticks (F-1226):
    the first tick label of the vertical axis is hidden where it runs into the first one of the
    horizontal axis in the corner they share, and an annotation text that runs off the figure
    (annotation texts take no room in the layout, so a long one can't squeeze the plot) is noted
    once: it is cut off there."""

    def __init__(self, ax, texts: List[Tuple[int, str, Any]]):
        super().__init__()
        self.texts, self.hidden, self.said = texts, None, set()
        self.set_zorder(-3)
        self.set_in_layout(False)
        ax.add_artist(self)

    def draw(self, renderer) -> None:
        ax = self.axes
        if self.hidden is not None:
            self.hidden.set_visible(True)
            self.hidden = None
        firsts = []
        for axis in (ax.xaxis, ax.yaxis):
            shown = [t for t in axis._update_ticks() if t.label1.get_visible() and t.label1.get_text()]
            firsts.append(min(shown, key=lambda t: t.get_loc()) if shown else None)
        if all(firsts):
            xbox, ybox = (t.label1.get_window_extent(renderer) for t in firsts)
            if xbox.overlaps(ybox):
                firsts[1].label1.set_visible(False)
                self.hidden = firsts[1].label1
        page = self.get_figure(root=True).bbox
        for i, name, t in self.texts:
            if i in self.said or not t.get_visible() or not t.get_text():
                continue
            box = t.get_window_extent(renderer)
            if box.x0 < page.x0 - 0.5 or box.x1 > page.x1 + 0.5 or box.y0 < page.y0 - 0.5 or box.y1 > page.y1 + 0.5:
                self.said.add(i)
                _warn(f"annotations[{i}] ({name}): its text runs off the figure, so it is cut off there: shorten it, "
                      "or place it further inside", RenderWarning)


def math_problem(text: str) -> Optional[str]:
    """Why matplotlib can't read the math text (between $ signs) in `text`, or None. Read with the
    current rcParams' math fonts, as drawing does."""
    from matplotlib import cbook
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import MathTextParser

    if not cbook.is_math_text(text):
        return None
    try:
        MathTextParser("path").parse(text, 72, FontProperties())
    except ValueError as e:
        lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
        return lines[-1] if lines else "it can't be read"
    return None


def _refuse_bad_math(text: str, key: str) -> None:
    """A typed text whose math matplotlib can't read: refused, naming the setting (plan 23, F-215)."""
    why = math_problem(mathsafe(text))
    if why:
        raise RenderError(f"{key}: {text!r} isn't valid math text ({why}); correct what is between the $ signs, "
                          r"or write \$ for a dollar sign")


def _plain_bad_math(fig) -> None:
    """Any other text in the figure whose math matplotlib can't read (a label from the file, a
    saved view's title, an annotation call's text) is shown as typed, with a note, instead of
    stopping the figure (plan 23, F-215)."""
    from matplotlib.text import Text

    for t in fig.findobj(Text):
        text = t.get_text()
        why = "$" in text and math_problem(text)
        if why:
            t.set_text(re.sub(r"(?<!\\)\$", r"\\$", text))
            _warn(f"{text!r} isn't valid math text ({why}), so it is shown as typed", RenderWarning)


def _check_title_width(fig: Figure, ax) -> None:
    """A title wider than the whole figure is cut off at both ends (in the figure and in every
    export), so say so (plan 21.5n). The title's width doesn't depend on the layout, only on its
    text and font, so it is measured without drawing the figure."""
    title = ax.title.get_text()
    if not title:
        return
    width = ax.title.get_window_extent().width             # display pixels, like the figure's width
    if width > fig.bbox.width:
        _warn("The title is wider than the figure: shorten it or make the figure wider", RenderWarning)


def _right_look(ax, style: Style) -> None:
    """The right-hand axis (20.1): its ticks, label size and colour like the y axis' (`yaxis`),
    the left axes' right side left to it, and with `right_axis.match_color` and one curve on it
    its axis line, ticks and label in that curve's colour."""
    rax = right_axis(ax)
    if rax is None:
        return
    s, rc = style.axis_style("y"), style.to_rcparams()
    ax.tick_params(axis="y", which="both", right=False, labelright=False)
    ax.spines["right"].set_visible(False)
    for side in ("left", "top", "bottom"):
        rax.spines[side].set_visible(False)
    if s.label.size_pt:
        rax.yaxis.label.set_size(s.label.size_pt)
    rax.yaxis.labelpad = s.label.pad_pt
    common = dict(direction=s.ticks.direction, color=style.figure.axes.frame.color,
                  labelfontfamily=rc["font.family"][0], left=False, labelleft=False, right=True, labelright=True)
    rax.tick_params(axis="y", which="major", length=s.ticks.length_pt, width=rc["ytick.major.width"],
                    labelsize=s.ticks.label_size_pt or style.figure.font.size_pt, **common)
    rax.tick_params(axis="y", which="minor", length=s.minor.length_pt, width=rc["ytick.minor.width"], **common)
    lines = rax.get_lines()
    if style.figure.axes.right_axis.match_color and len(lines) == 1:
        c = lines[0].get_color()
        rax.yaxis.label.set_color(c)
        rax.tick_params(axis="y", which="both", colors=c)
        rax.spines["right"].set_color(c)


def _target(fig, ax, on: str):
    """The matplotlib object `on` names in this plot, or a RenderError saying it has none."""
    if on == "axes":
        return ax
    if on == "xaxis":
        return ax.xaxis
    if on == "yaxis":
        return ax.yaxis
    if on == "legend":
        found = ax.get_legend() or (fig.legends[0] if fig.legends else None)
        if found is None:
            raise RenderError("this plot has no legend (one curve, or the style hides it): nothing to call on")
        return found
    if on == "colorbar":
        found = [a._colorbar for a in fig.axes if getattr(a, "_colorbar", None) is not None]
        if not found:
            raise RenderError("this plot has no colour bar: nothing to call on")
        return found[0]
    if on == "right_axes":
        found = right_axis(ax)
        if found is None:
            raise RenderError("this plot has no right-hand axis: nothing to call on")
        return found
    raise RenderError(f"unknown target {on!r}")


def _calls(fig, ax, d, items: List[Dict[str, Any]], auto_axes: List[Tuple[str, str]],
           factors: Optional[Dict[str, float]] = None, style: Optional["Style"] = None,
           units: Optional[Dict[str, str]] = None) -> None:
    """Run calls (the spec's annotations) on their targets, in order; marks (MARKS) are drawn with
    their positions converted from the base unit."""
    if not items:
        return
    _prefix_note(items, auto_axes, units)
    saved = getattr(d, "matplotlib", None)
    for item in items:
        i = item.get("_index", 0)
        before = set(ax.patches) | set(ax.collections) | set(ax.lines)
        texts_before = set(ax.texts)
        _call_one(fig, ax, item, i, factors, style, saved)
        for t in ax.texts:                                # a long text doesn't squeeze the plot (F-1226)
            if t not in texts_before:
                t.set_in_layout(False)
                if fig is not None:
                    fig.__dict__.setdefault("_lbd_call_texts", []).append((i, _call_name(item), t))
        flat = [a for a in (set(ax.patches) | set(ax.collections) | set(ax.lines)) - before
                if not hasattr(a, "do_3d_projection")]
        if ax.name == "3d" and flat:                     # matplotlib fails on them, or draws them flat (F-214)
            for a in flat:
                a.remove()
            what = f"the mark {item['mark']}" if "mark" in item else item.get("method") or item.get("patch")
            raise RenderError(f"annotations[{i}] ({what}): a flat shape ({type(flat[0]).__name__}) can't be drawn on "
                              "3D bars; on them use the marks letter and text")


def _call_one(fig, ax, item: Dict[str, Any], i: int, factors: Optional[Dict[str, float]],
              style: Optional["Style"], saved: Optional[str]) -> None:
    """One annotation: a mark, or a call on its target (see _calls)."""
    if "mark" in item:
        try:
            _draw_mark(ax, item, factors or {"x": 1.0, "y": 1.0}, style or Style())
        except Exception as e:
            raise RenderError(f"annotations[{i}] ({item['mark']}): {type(e).__name__}: {e}") from e
        return
    name = item.get("method") or item.get("patch")
    where = f"annotations[{i}]"
    try:
        target = _target(fig, ax, item.get("on", "axes"))
    except RenderError as e:
        raise RenderError(f"{where} ({name}): {e}") from None
    args, kwargs = list(item.get("args", [])), dict(item.get("kwargs", {}))
    try:
        if "patch" in item:
            import matplotlib.patches as mpatches

            target.add_patch(getattr(mpatches, name)(*args, **kwargs))
        else:
            getattr(target, name)(*args, **kwargs)
    except Exception as e:
        versions = (f" (the view was saved with matplotlib {saved}; this is {matplotlib.__version__})"
                    if saved and saved != matplotlib.__version__ else "")
        err = RenderError(f"{where} ({name}): {type(e).__name__}: {e}{versions}")
        err.problems = [{"path": where, "message": str(err)}]
        raise err from e


def apply_axis_text(ax, style: Style) -> None:
    """Per-axis label size and padding (rcParams only have one setting for both axes), and the
    tick settings pinned on the Axes.

    matplotlib creates tick marks lazily while drawing and gives new ticks the *current*
    rcParams. Pinning them with tick_params keeps a figure identical when it is saved later
    outside the style (e.g. a plain fig.savefig after lp.plot)."""
    rc = style.to_rcparams()
    font = style.figure.font
    for name, axis, s in (("x", ax.xaxis, style.axis_style("x")), ("y", ax.yaxis, style.axis_style("y"))):
        if s.label.size_pt:
            axis.label.set_size(s.label.size_pt)
        axis.labelpad = s.label.pad_pt
        side = {"top": s.ticks.mirror, "bottom": True} if name == "x" else {"right": s.ticks.mirror, "left": True}
        common = dict(direction=s.ticks.direction, color=style.figure.axes.frame.color,
                      labelfontfamily=rc["font.family"][0], **side)
        ax.tick_params(axis=name, which="major", length=s.ticks.length_pt, width=rc[f"{name}tick.major.width"],
                       labelsize=s.ticks.label_size_pt or font.size_pt, **common)
        ax.tick_params(axis=name, which="minor", length=s.minor.length_pt, width=rc[f"{name}tick.minor.width"],
                       **common)


def _colorbar(fig, mappable, ax, style: Style, label: str, beside: bool = False):
    """`beside`: as tall as the axes box, for axes with equal cells (the layout doesn't know about those)."""
    cb_style = style.figure.axes.image.colorbar
    if not cb_style.visible:
        return
    if beside:
        cax = ax.inset_axes([1 + cb_style.pad_pct / 100, 0, cb_style.size_pct / 100, 1])
        cb = fig.colorbar(mappable, cax=cax, label=label)
    else:
        cb = fig.colorbar(mappable, ax=ax, fraction=cb_style.size_pct / 100, pad=cb_style.pad_pct / 100, label=label)
    # Pin the colour bar's ticks like the plot's (see apply_axis_text).
    rc = style.to_rcparams()
    s = style.axis_style("y")
    common = dict(direction=s.ticks.direction, color=style.figure.axes.frame.color,
                  labelfontfamily=rc["font.family"][0])
    cb.ax.tick_params(which="major", length=s.ticks.length_pt, width=rc["ytick.major.width"],
                      labelsize=s.ticks.label_size_pt or style.figure.font.size_pt, **common)
    cb.ax.tick_params(which="minor", length=s.minor.length_pt, width=rc["ytick.minor.width"], **common)
    if s.label.size_pt:
        cb.ax.yaxis.label.set_size(s.label.size_pt)
    return cb


def _axis_quantity(style: Style, d, name: str) -> QuantityStyle:
    a = d.axes[name] if name in d.axes else d.values[name]
    return find_quantity(style, name, a.label, None)


# Curves' own choices (`options`), checked as lbd.plot.matrix.checked_options does
CURVE_OPTIONS = {
    "points": (lambda v: isinstance(v, bool), "points must be true or false"),
    "grid": (lambda v: isinstance(v, bool), "grid must be true or false"),
    "equal": (lambda v: isinstance(v, bool), "equal must be true or false"),
}


@dataclass
class CurveModel:
    """A curve plot worked out from the full data (prepare_curves): what draw_curves draws.

    Everything is in plot units (the axes' unit prefixes applied), so a reduced copy of the lines
    (lbd.plot.reduce, for the Explore view) is drawn with the same labels, prefixes and scales.
    """

    xs: List[np.ndarray]                                # each line's x (one shared array when x is an axis)
    lines: List[Tuple[np.ndarray, str]]                 # (y, legend label)
    colors: Optional[np.ndarray]                        # per line (many series), or None: the colour cycle
    xf: float                                           # plot units per stored unit
    yf: float
    x_label: str
    y_label: str
    x_scale: str
    y_scale: str
    ylim: Optional[Tuple[Optional[float], Optional[float]]]
    series_bar: Optional[Tuple[ScalarMappable, str]]    # many series: a colour bar instead of a legend
    auto_axes: List[Tuple[str, str]]
    x_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # an axis with elements: its texts as ticks
    y_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # a value with categories: its names (19.6)
    whole: Optional[Tuple[float, float]] = None        # the values' range at every slider position (plot units)
    ids: Optional[List[Tuple[str, Optional[int]]]] = None   # each line: (value, its position on the series axis)
    not_chosen: Set[int] = field(default_factory=set)   # positions on the series axis left out by `select`
    # the right-hand axis (20.1): {"lines": indices of its lines, "yf", "label", "scale", "ylim"}; its
    # lines are in its own plot units (yf). None: one vertical axis (and always in Explore, `two_axes`).
    right: Optional[Dict[str, Any]] = None
    # each axis' unit as shown (with its prefix) and a quantity's fixed range there (base unit), for
    # the Figure page's limits (shown_axes)
    units: Dict[str, str] = field(default_factory=dict)
    fixed: Dict[str, Tuple[Optional[float], Optional[float]]] = field(default_factory=dict)


@dataclass
class MapModel:
    """A heat map worked out from the full data (prepare_map): what draw_map draws, in plot units."""

    x: np.ndarray                                       # cell centres
    y: np.ndarray
    z: np.ndarray                                       # rows = y, columns = x
    xf: float
    yf: float
    zf: float
    norm: mcolors.Normalize
    cmap: str
    x_label: str
    y_label: str
    z_label: str
    x_scale: str
    y_scale: str
    auto_axes: List[Tuple[str, str]]
    x_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # an axis with elements: its texts as ticks
    y_ticks: Optional[Tuple[np.ndarray, List[str]]] = None
    z_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # a value with categories: its names (19.6)
    units: Dict[str, str] = field(default_factory=dict)     # as CurveModel's
    fixed: Dict[str, Tuple[Optional[float], Optional[float]]] = field(default_factory=dict)


def prepare_curves(d, spec, style: Style, big: Optional[Any] = None, whole_span: bool = False,
                   two_axes: bool = False) -> CurveModel:
    """`big`: stands for the curves when they are too big to read whole (LBD Viewer's
    summaries.BigCurves, one value): `big.trace(j)` for each line, `big.range()` their lowest and
    highest number, `trace * factor` scaled; the model's lines are then read part by part.
    `whole_span`: the vertical unit prefix is chosen from the values' numbers at every slider
    position, not only the ones shown, so it stays the same while a slider moves (Explore,
    16.49); the model's `whole` then holds their range (plot units). `two_axes`: a second unit
    gets its own right-hand axis (Explore), so there is no note that the axis shows no unit."""
    d = for_kind(d, "curve")
    a = style.figure.axes
    xs, ys = style.axis_style("x"), style.axis_style("y")
    # x is an axis (shared by every curve) or a value (its own x for each curve, see resolve_spec)
    x_is_value = spec["x"] in d.values
    along = spec.get("along", spec["x"])
    keep = [along] + ([spec["series"]] if spec.get("series") else [])
    xa = d.values[spec["x"]] if x_is_value else d.axes[spec["x"]]
    x_raw = np.asarray(_take(xa, keep, spec["index"]) if x_is_value else xa.data, dtype=float)
    xq = _axis_quantity(style, d, spec["x"])
    xf, xunit = _unit_scale(x_raw, xa.unit, xq, xs.label.auto_prefix)
    auto_axes = [(spec["x"], xunit)] if _auto_prefix(xq, xa.unit, xs.label.auto_prefix) else []
    x_shown = x_raw * xf
    lines: List[Tuple[np.ndarray, str]] = []
    line_x: List[np.ndarray] = []
    ids: List[Tuple[str, Optional[int]]] = []
    labels, units = [], []
    quantity: Optional[QuantityStyle] = None
    series_colors = None
    series_mappable = None
    not_chosen: Set[int] = set()                         # positions of the series axis `select` leaves out
    for name in spec["values"]:
        v = d.values[name]
        if big is None:
            arr = _take(v, keep, spec["index"])
            arr, label, unit = apply_complex(arr, v.label, v.unit, spec["complex"])
        else:
            _, label, unit = apply_complex(np.ones(1, dtype=v.dtype), v.label, v.unit, spec["complex"])
            arr = None
        labels.append(label)
        units.append(unit)
        if quantity is None:  # the first value's fixed scale sets the vertical axis
            quantity = find_quantity(style, name, v.label, spec["complex"] if np.iscomplexobj(v.data) else None)
        if spec.get("series"):
            sa = d.axes[spec["series"]]
            n = arr.shape[1] if big is None else big.traces
            # the curves chosen (`select`, plan 28 item 21), else every one
            drawn = (spec.get("select") or {}).get(spec["series"], range(n))
            not_chosen = set(range(n)) - set(drawn)
            if n > len(a.colors):
                # a colour per position along the colour map, the same whichever curves are chosen
                cmap = matplotlib.colormaps[a.image.cmap]
                series_colors = cmap(np.linspace(0, 1, n))[list(drawn)]
                norm = mcolors.Normalize(float(np.min(sa.data)), float(np.max(sa.data)))
                series_mappable = (ScalarMappable(norm=norm, cmap=cmap), sa)
            for j in drawn:
                legend = (f"point {j} of each step" if spec["series"] in getattr(d, "_in_step", {})   # 16.41
                          else _legend_label(sa, sa.data[j], j))
                lines.append((arr[:, j] if big is None else big.trace(j), legend))
                line_x.append(x_shown[:, j] if x_is_value else x_shown)
                ids.append((name, j))
        else:
            lines.append((arr if big is None else big.trace(0), label))
            line_x.append(x_shown)
            ids.append((name, None))
    quantity = quantity or QuantityStyle()

    if big is not None:
        yall = np.asarray(big.range(), dtype=float)
    else:
        yall = np.concatenate([np.ravel(y) for y, _ in lines]) if lines else np.array([])
    # The right-hand axis (20.1): values of a second unit, or those in `right`. Explore (`two_axes`)
    # puts them on a right-hand axis of its own instead.
    right_values = [] if two_axes else _right_values(spec, units)
    on_right = {k for k, (n, _) in enumerate(ids) if n in right_values}
    left_values = [n for n in spec["values"] if n not in right_values]
    if right_values and spec["values"][0] in right_values:      # the left axis' fixed scale: its first value
        v0 = d.values[left_values[0]]
        quantity = find_quantity(style, v0.name, v0.label, spec["complex"] if np.iscomplexobj(v0.data) else None)
    left_units = [u for n, u in zip(spec["values"], units) if n not in right_values]
    left_labels = [lab for n, lab in zip(spec["values"], labels) if n not in right_values]
    if on_right:
        yall = np.concatenate([np.ravel(y) for k, (y, _) in enumerate(lines) if k not in on_right])
    if two_axes and len(set(units)) > 2:
        _warn(f"the curves have different units {sorted(set(units))}; the vertical axis shows no unit", RenderWarning)
    common_unit = left_units[0] if len(set(left_units)) == 1 else ""
    whole = None
    if whole_span and big is None:
        whole = whole_range([whole_numbers(d.values[n], spec["complex"]) for n in spec["values"]])
    yf, yunit = _unit_scale(np.array(whole) if whole else yall, common_unit, quantity, ys.label.auto_prefix)
    if _auto_prefix(quantity, common_unit, ys.label.auto_prefix):
        auto_axes.append((left_values[0], yunit))
    # Several values: the legend names them, so the axis gets a generic label.
    ylabel = spec.get("y_label") or (left_labels[0] if len(set(left_labels)) == 1 else "Value")
    right = None
    rq, rshown = QuantityStyle(), ""
    if on_right:
        r0 = d.values[right_values[0]]
        rq = find_quantity(style, r0.name, r0.label, spec["complex"] if np.iscomplexobj(r0.data) else None)
        rall = np.concatenate([np.ravel(lines[k][0]) for k in sorted(on_right)])
        runit = units[spec["values"].index(right_values[0])]
        rf, rshown = _unit_scale(rall, runit, rq, ys.label.auto_prefix)
        if _auto_prefix(rq, runit, ys.label.auto_prefix):
            auto_axes.append((right_values[0], rshown))
        rlabels = [lab for n, lab in zip(spec["values"], labels) if n in right_values]
        rscale = "log" if rq.scale == "log" else spec.get("right_scale", "linear")
        if rscale == "log":
            _check_log(rall, "the right-hand axis")
        right = {"lines": sorted(on_right), "yf": rf, "scale": rscale,
                 "label": axis_label(spec.get("right_label") or (rlabels[0] if len(set(rlabels)) == 1 else "Value"),
                                     rshown, ys.label.unit_format),
                 "ylim": None if rq.vmin is None and rq.vmax is None else
                 (None if rq.vmin is None else rq.vmin * rf, None if rq.vmax is None else rq.vmax * rf)}
    y_scale = "log" if quantity.scale == "log" else spec["y_scale"]
    if spec["x_scale"] == "log":
        _check_log(x_raw, f"the horizontal axis ({xa.label or xa.name})")
    if y_scale == "log":
        _check_log(yall.real if np.iscomplexobj(yall) else yall, "the vertical axis")
    ylim = None
    if quantity.vmin is not None or quantity.vmax is not None:
        ylim = (None if quantity.vmin is None else quantity.vmin * yf,
                None if quantity.vmax is None else quantity.vmax * yf)
    series_bar = None
    if series_mappable is not None:
        sm, sa = series_mappable
        series_bar = (sm, axis_label(sa.label, sa.unit, ys.label.unit_format))
    return CurveModel(
        xs=line_x, lines=[((np.asarray(y) if big is None else y) * (right["yf"] if k in on_right else yf), lab)
                          for k, (y, lab) in enumerate(lines)], colors=series_colors,
        xf=xf, yf=yf,
        x_label=axis_label(spec.get("x_label") or xa.label, xunit, xs.label.unit_format),
        y_label=axis_label(ylabel, yunit, ys.label.unit_format), x_scale=spec["x_scale"], y_scale=y_scale,
        ylim=ylim, series_bar=series_bar, auto_axes=auto_axes,
        x_ticks=None if x_is_value else _element_ticks(xa, xf),
        y_ticks=None if y_scale == "log" else _category_ticks(d, spec, yf),
        units={"x": xunit, "y": yunit, **({"right": rshown} if right else {})},
        fixed={k: v for k, v in (("y", (quantity.vmin, quantity.vmax)), ("right", (rq.vmin, rq.vmax) if right else (None, None)))
               if v != (None, None)},
        whole=None if whole is None else (whole[0] * yf, whole[1] * yf), ids=ids, right=right,
        not_chosen=not_chosen)


def look_options(ax, spec: Dict[str, Any], xf: float = 1.0, yf: float = 1.0) -> None:
    """Grid and Equal axes (16.32), for curves and scatter plots: `options.grid` (True or False)
    overrides the style's grid; `options.equal` gives one stored unit the same length on both
    axes (also when the axes show other prefixes), on linear axes only. The viewer's Explore
    widens its view itself instead (kinds.Interaction.frame)."""
    options = spec.get("options") or {}
    if options.get("grid") is not None:
        if options["grid"]:
            ax.grid(True, which=matplotlib.rcParams["axes.grid.which"])
        else:
            ax.grid(False, which="both")
    if options.get("equal") and ax.get_xscale() == ax.get_yscale() == "linear":
        ax.set_aspect(xf / yf, adjustable="datalim")


def draw_curves(fig: Figure, ax, model: CurveModel, d, spec, style: Style,
                data: Optional[List[Tuple[np.ndarray, np.ndarray]]] = None) -> List[Any]:
    """Draw a CurveModel; `data` replaces each line's (x, y), e.g. by a reduced copy. Returns the lines."""
    drawn = []
    # Show points (16.39): matplotlib's small dot on every stored point
    dots = {"marker": "."} if (spec.get("options") or {}).get("points") else {}
    right, rax = model.right, None
    if right is not None:                               # the right-hand axis (20.1): matplotlib's second Axes
        rax = ax.twinx()
        rax._lbd_right_of = ax
        ax.set_zorder(rax.get_zorder() + 1)             # the left axes in front: its legend over every curve
        ax.patch.set_visible(False)
        cycle = matplotlib.rcParams["axes.prop_cycle"].by_key().get("color") or ["C0"]
    for j, (y, lab) in enumerate(model.lines):
        kw = {"color": model.colors[j], **dots} if model.colors is not None else dict(dots)
        target = ax
        if right is not None:                           # one colour cycle over both sides
            kw.setdefault("color", cycle[j % len(cycle)])
            if j in right["lines"]:
                target = rax
                kw["linestyle"] = style.figure.axes.right_axis.linestyle
        x, y = (model.xs[j], y) if data is None else data[j]
        drawn += target.plot(x, y, label=lab, **kw)
    if rax is not None:
        rax.set_ylabel(right["label"])
        rax.set_yscale(right["scale"])
        if right["ylim"] is not None:
            rax.set_ylim(*right["ylim"])
        rax.grid(False, which="both")                   # the grid: the left axis' only
    ax.set_xlabel(model.x_label)
    ax.set_ylabel(model.y_label)
    ax.set_xscale(model.x_scale)
    ax.set_yscale(model.y_scale)
    if model.ylim is not None:
        ax.set_ylim(*model.ylim)
    _element_axis(ax.xaxis, model.x_ticks)
    _element_axis(ax.yaxis, model.y_ticks)
    ax.margins(x=0)
    look_options(ax, spec, model.xf, model.yf)
    _annotate(ax, d, spec, model.auto_axes)
    if model.series_bar is not None:
        _colorbar(fig, model.series_bar[0], ax, style, model.series_bar[1])
    else:
        _legend(ax, style.figure.axes)
    return drawn


def prepare_map(d, spec, style: Style, big: Optional[Any] = None,
                zspan: Optional[Tuple[float, float]] = None) -> MapModel:
    """`big`: stands for the map when it is too big to read whole (LBD Viewer's
    summaries.BigMap): `big.range()` gives its lowest and highest drawn number, `big * factor`
    the same map scaled; the model's `z` is then `big` scaled, read part by part. `zspan`: the
    numbers the colour bar's unit prefix is chosen for, instead of this map's (LBD Viewer: the
    range of every slider position, so the prefix stays while the slider moves). A value on an
    axis group gives a groupmap.GroupMapModel."""
    d = flat(d)
    if _on_levels(d, spec["values"][0]):
        from . import groupmap

        return groupmap.prepare(d, spec, style, zspan)
    a = style.figure.axes
    xs, ys = style.axis_style("x"), style.axis_style("y")
    name = spec["values"][0]
    v = d.values[name]
    xa, ya = d.axes[spec["x"]], d.axes[spec["y"]]
    if big is None:
        z = _take(v, [spec["y"], spec["x"]], spec["index"])     # rows = y, columns = x
        z, label, unit = apply_complex(z, v.label, v.unit, spec["complex"], axis=1)      # x runs along rows
        span = z
    else:
        _, label, unit = apply_complex(np.ones(1, dtype=v.dtype), v.label, v.unit, spec["complex"])
        z, span = big, np.asarray(big.range(), dtype=float)
    q = find_quantity(style, name, v.label, spec["complex"] if np.iscomplexobj(v.data) else None)
    x_raw = np.asarray(xa.data, dtype=float)
    y_raw = np.asarray(ya.data, dtype=float)
    xq, yq = _axis_quantity(style, d, spec["x"]), _axis_quantity(style, d, spec["y"])
    xf, xunit = _unit_scale(x_raw, xa.unit, xq, xs.label.auto_prefix)
    yf, yunit = _unit_scale(y_raw, ya.unit, yq, ys.label.auto_prefix)
    auto_axes = [(n, u) for n, q, unit, auto, u in ((spec["x"], xq, xa.unit, xs.label.auto_prefix, xunit),
                                                   (spec["y"], yq, ya.unit, ys.label.auto_prefix, yunit))
                 if _auto_prefix(q, unit, auto)]
    # With fixed limits, the colour bar keeps the value's own unit so the limits read as entered.
    if zspan is not None:
        span = np.asarray(zspan, dtype=float)
    zf, zunit = _unit_scale(span, unit, q, ys.label.auto_prefix and q.vmin is None and q.vmax is None)
    if q.scale == "log":
        _check_log(np.asarray(span, dtype=float), f"the colour scale of {_label_of(d, name)}")
    x_scale = map_axis_scale(spec["x_scale"], x_raw, "x_scale", xa)
    y_scale = map_axis_scale(spec["y_scale"], y_raw, "y_scale", ya)
    return MapModel(
        x=x_raw * xf, y=y_raw * yf, z=z * zf, xf=xf, yf=yf, zf=zf, norm=_norm(q, zf), cmap=q.cmap or a.image.cmap,
        x_label=axis_label(spec.get("x_label") or xa.label, xunit, xs.label.unit_format),
        y_label=axis_label(spec.get("y_label") or ya.label, yunit, ys.label.unit_format),
        z_label=axis_label(spec.get("z_label") or label, zunit, ys.label.unit_format),
        x_scale=x_scale, y_scale=y_scale, auto_axes=auto_axes,
        x_ticks=_element_ticks(xa, xf), y_ticks=_element_ticks(ya, yf), z_ticks=_category_ticks(d, spec, zf),
        units={"x": xunit, "y": yunit, "color": zunit},
        fixed={"color": (q.vmin, q.vmax)} if (q.vmin, q.vmax) != (None, None) else {})


def draw_map(fig: Figure, ax, model: MapModel, d, spec, style: Style, image: Optional[np.ndarray] = None):
    """Draw a MapModel. `image` replaces the cells by a picture of exactly the plot area's pixels
    (rows bottom to top, e.g. reduced by lbd.plot.reduce): it is placed on the axes box, whatever
    the limits and scales, so no pixel is resampled. Returns the drawn mappable."""
    from . import groupmap

    if isinstance(model, groupmap.GroupMapModel) and image is None:
        return groupmap.draw(fig, ax, model, d, spec, style)
    if image is None:
        mappable = ax.pcolormesh(model.x, model.y, model.z, shading="nearest", norm=model.norm,
                                 cmap=model.cmap, rasterized=True)
    else:
        mappable = ax.imshow(image, extent=(0, 1, 0, 1), transform=ax.transAxes, origin="lower",
                             interpolation="nearest", aspect="auto", norm=model.norm, cmap=model.cmap)
    ax.set_xlabel(model.x_label)
    ax.set_ylabel(model.y_label)
    ax.set_xscale(model.x_scale)
    ax.set_yscale(model.y_scale)
    _element_axis(ax.xaxis, model.x_ticks)
    _element_axis(ax.yaxis, model.y_ticks)
    _annotate(ax, d, spec, model.auto_axes)
    cb = _colorbar(fig, mappable, ax, style, model.z_label)
    if cb is not None and getattr(model, "z_ticks", None) is not None:   # a value with categories: named colours
        _element_axis(cb.ax.yaxis, model.z_ticks)
    return mappable


# ---- output ---------------------------------------------------------------------


def check_format(fmt: Any) -> str:
    if isinstance(fmt, str) and fmt.lower() == "jpeg":
        fmt = "jpg"
    if not isinstance(fmt, str) or fmt.lower() not in FORMATS:
        raise RenderError(f"unknown format {fmt!r}; use one of {sorted(FORMATS)}")
    return fmt.lower()


def check_export_size(width_in: float, height_in: float, dpi: float) -> None:
    """Refuse a picture larger than EXPORT_MOST_SIDE pixels a side or EXPORT_MOST_PIXELS in all
    (plan 23, F-206): a PNG of it never finishes and a PDF's colour layer runs out of memory. The
    same for every format, since vector files draw their maps and dense scatter plots at the dpi."""
    w, h = round(width_in * dpi), round(height_in * dpi)
    if max(w, h) > EXPORT_MOST_SIDE or w * h > EXPORT_MOST_PIXELS:
        raise RenderError(f"this export would be {w:,} × {h:,} px ({w * h / 1e6:,.0f} Mpx) at {dpi:g} dpi, more than "
                          f"can be made (at most {EXPORT_MOST_SIDE:,} px a side and {EXPORT_MOST_PIXELS // 10**6} Mpx): "
                          "make the figure smaller (figure.width_mm, figure.height_mm) or lower figure.dpi")


def figure_bytes(fig: Figure, style: Style, fmt: str, display: bool, metadata: Dict[str, Any]) -> bytes:
    """Save a figure built with build_figure. `display` lowers the raster dpi for on-screen SVG."""
    fmt = check_format(fmt)
    buf = io.BytesIO()
    dpi = DISPLAY_RASTER_DPI if display and fmt == "svg" else style.figure.dpi
    check_export_size(*fig.get_size_inches(), dpi)
    with ticks_as_on_screen(fig, fmt):
        if fmt == "jpg":          # JPEG has no room for matplotlib's metadata; high quality keeps text readable
            fig.savefig(buf, format=fmt, dpi=dpi, pil_kwargs={"quality": 95})
        else:
            fig.savefig(buf, format=fmt, dpi=dpi, metadata=metadata)
    return buf.getvalue()


@contextlib.contextmanager
def ticks_as_on_screen(fig: Figure, fmt: str):
    """Inside: every automatic tick (and range) of the figure as an SVG of it has them, the
    picture the Figure page shows (plan 26, F-1203). matplotlib counts automatic ticks from the
    plot area's size, which constrained layout makes a fraction of a pixel different for each
    format (each measures text its own way): at a border the count, and with it the step, changed
    between the screen and a PNG or PDF. So the layout is made once as for SVG (without drawing
    anything), the ticks found there are fixed for the save, and put back afterwards."""
    if fmt == "svg" or not fig.axes:
        yield
        return
    from matplotlib.backends.backend_svg import FigureCanvasSVG, RendererSVG
    from matplotlib.ticker import FixedLocator, NullLocator

    dpi, canvas = fig.dpi, fig.canvas
    width, height = fig.get_size_inches()
    try:
        FigureCanvasSVG(fig)                              # the layout measures text as an SVG does
        fig.dpi = 72                                      # and at its size
        renderer = RendererSVG(width * 72, height * 72, io.StringIO(), image_dpi=72)
        with renderer._draw_disabled():
            fig.draw(renderer)
    finally:
        fig.dpi = dpi
        fig.set_canvas(canvas)
    kept = []
    for a in fig.axes:
        if getattr(a, "name", "") == "3d":
            continue
        for name, axis in (("x", a.xaxis), ("y", a.yaxis)):
            auto = a.get_autoscalex_on() if name == "x" else a.get_autoscaley_on()
            lim = a.get_xlim() if name == "x" else a.get_ylim()
            locators = (axis.get_major_locator(), axis.get_minor_locator())
            majors, minors = list(axis.get_majorticklocs()), list(axis.get_minorticklocs())
            kept.append((a, name, axis, auto, lim, locators))
            if not isinstance(locators[0], (FixedLocator, NullLocator)):
                axis.set_major_locator(FixedLocator(majors))
            if not isinstance(locators[1], (FixedLocator, NullLocator)):
                axis.set_minor_locator(FixedLocator(minors))
            (a.set_xlim if name == "x" else a.set_ylim)(lim)
    try:
        yield
    finally:
        for a, name, axis, auto, lim, (major, minor) in kept:
            axis.set_major_locator(major)
            axis.set_minor_locator(minor)
            (a.set_xlim if name == "x" else a.set_ylim)(lim)
            (a.set_autoscalex_on if name == "x" else a.set_autoscaley_on)(auto)


def _from_matplotlib(e: BaseException) -> bool:
    tb = e.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return tb is not None and "matplotlib" in tb.tb_frame.f_code.co_filename.replace("\\", "/")


def plot_frame(ax) -> Optional[Dict[str, Any]]:
    """Where the plot area is in the saved picture (fractions of its width and height from the top
    left) and what its axes span, in the numbers shown: the Figure page turns a click into a data
    position (placing marks). None for 3D plots."""
    if ax is None or getattr(ax, "name", "") == "3d":
        return None
    p = ax.get_position()
    return {"box": [float(p.x0), float(1 - p.y1), float(p.width), float(p.height)],
            "xlim": [float(v) for v in ax.get_xlim()], "ylim": [float(v) for v in ax.get_ylim()],
            "xscale": ax.get_xscale(), "yscale": ax.get_yscale()}


def legend_box(fig, ax, style: Style) -> Optional[Dict[str, Any]]:
    """Where the style's legend is in the saved picture (as `plot_frame`'s box: fractions from the
    top left) and its `corner` (fractions of the box from its top left) that a position (legend
    `anchor`) puts on a point: the Figure page drags the legend and writes that point (plan 21.2c).
    None without a legend of the style's."""
    legend = _standard_legend(fig, ax)
    if legend is None:
        return None
    bb = legend.get_window_extent()
    w, h = fig.bbox.width, fig.bbox.height
    # the corner once a position is set (an outside place's corner faces the plot)
    placed = style.figure.axes.legend.model_copy(update={"anchor": (0.5, 0.5)})
    loc = legend_place(placed, len(legend.texts))[1]["loc"]
    across = 0.0 if "left" in loc else 1.0 if "right" in loc else 0.5
    down = 0.0 if "upper" in loc else 1.0 if "lower" in loc else 0.5
    return {"box": [float(bb.x0 / w), float(1 - bb.y1 / h), float(bb.width / w), float(bb.height / h)],
            "corner": [across, down]}


def _drawn_curves(model: Any, drawn: List[Any]) -> List[Dict[str, Any]]:
    """Each curve drawn: its value and position on the series axis (as `curves` records name them),
    its own legend text (before a record's `label`) and its colour as drawn."""
    ids = getattr(model, "ids", None) or []
    out = []
    for line, (y, label), (value, index) in zip(drawn, model.lines, ids):
        out.append({"value": value, "index": index, "label": label, "color": mcolors.to_hex(line.get_color())})
    return out


def shown_axes(model: Any) -> Dict[str, Dict[str, Any]]:
    """Per axis a plot shows (x, y, right, color): `factor` (shown numbers per base-unit number),
    `unit` (as shown, with its prefix) and `fixed` (a quantity's fixed range, base unit, or None).
    The Figure page shows and takes limits and ticks in these units and stores them in the base
    unit (plan 20a §12). Plot types without it: empty."""
    units = getattr(model, "units", None) or {}
    factors = {"x": getattr(model, "xf", None), "y": getattr(model, "yf", None), "color": getattr(model, "zf", None),
               "right": (getattr(model, "right", None) or {}).get("yf")}
    out = {}
    for axis, unit in units.items():
        f = factors.get(axis)
        if f is not None:
            fixed = (getattr(model, "fixed", None) or {}).get(axis)
            out[axis] = {"factor": float(f), "unit": unit, "fixed": list(fixed) if fixed else None}
    return out


def render_dataset(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], style: Style, fmt: str = "svg",
                   display: bool = False, creator: Optional[str] = None,
                   warn_unused: bool = True, figure: bool = True,
                   saved_view: Any = "file") -> Tuple[bytes, Dict[str, Any]]:
    """Render an in-memory (fully loaded) dataset. Returns (image bytes, resolved spec).
    `figure`: computed plots are refused (figure_spec); False only for Explore's own pictures.
    `saved_view`: the view the annotation calls were written for (build_figure); "file": `d`'s."""
    d = flat(d)
    if saved_view == "file":
        saved_view = d.plot if figure else None
    fmt = check_format(fmt)
    if figure:
        spec = figure_spec(d, spec)
    resolved = resolve_spec(d, spec, warn_unused=warn_unused)
    meta = metadata(fmt, d, creator)
    with RENDER_LOCK, _drawing(), _matplotlib_notes() as notes, _from_matplotlib_as_render_error():
        with matplotlib.rc_context(style.to_rcparams()):
            fig, ax = build_figure(d, resolved, style, saved_view=saved_view)
            notes.figure = fig
            shown = shown_axes(getattr(fig, "_lbd_model", None))
            if shown:
                resolved = {**resolved, "shown": shown}
            curves = getattr(fig, "_lbd_curves", None)
            if curves:
                resolved = {**resolved, "drawn_curves": curves}
            data = figure_bytes(fig, style, fmt, display, meta)
            frame = plot_frame(ax)                        # after saving: the layout is final
            if frame:
                resolved = {**resolved, "frame": frame}
                box = legend_box(fig, ax, style)
                if box:
                    resolved = {**resolved, "legend_box": box}
    return data, resolved


# matplotlib's own warnings while LBD draws, said in LBD's words (plan 23, F-211): (the start of
# matplotlib's message, LBD's note or None when LBD's own note already says it)
MATPLOTLIB_NOTES = (
    ("Data has no positive values, and therefore cannot be log-scaled",
     "an axis uses a log scale but has no value above 0, so it shows nothing: use a linear scale"),
    ("Attempt to set non-positive xlim on a log-scaled axis",
     "an axis uses a log scale, which shows only numbers above 0, so its range from a number at or below 0 "
     "isn't used: set the range above 0, or use a linear scale"),
    ("Attempt to set non-positive ylim on a log-scaled axis",
     "an axis uses a log scale, which shows only numbers above 0, so its range from a number at or below 0 "
     "isn't used: set the range above 0, or use a linear scale"),
    ("constrained_layout not applied",
     "the figure is too small for what is in it (text, colour bar, legend), so its layout couldn't be made: "
     "make the figure larger or the text smaller"),
)


class _matplotlib_notes:
    """While a figure is drawn for LBD Viewer, the UserWarnings (matplotlib's) become RenderWarnings
    in LBD's words (MATPLOTLIB_NOTES; others as "matplotlib: …"), each once, and none that repeats
    a note of LBD's own (a log scale with values at or below 0). Other warnings pass unchanged."""

    figure = None                                        # the figure drawn, when known: its texts are named

    def _missing_glyph(self, text: str) -> Optional[str]:
        """matplotlib's "Glyph 8320 (…) missing from font(s) Arial." in LBD's words: which
        character, in which text, and what to do (F-1416)."""
        m = re.match(r"Glyph (\d+) \(.*\) missing from font\(s\) (.+?)\.?$", text)
        if not m:
            return None
        char, font = chr(int(m.group(1))), m.group(2)
        from matplotlib.text import Text

        texts = [t.get_text() for t in self.figure.findobj(Text)] if self.figure is not None else []
        where = next((f" (in the text {t!r})" for t in texts if char in t), "")
        return (f"The font {font} has no {char!r}{where}, so it is drawn as an empty box: write it as math text "
                "between $ signs (e.g. $f_0$), or choose a font that has it")

    def __enter__(self):
        self._catch = warnings.catch_warnings(record=True)
        self.caught = self._catch.__enter__()
        warnings.simplefilter("always")
        return self

    def __exit__(self, *exc):
        self._catch.__exit__(*exc)
        own = [str(w.message) for w in self.caught if issubclass(w.category, RenderWarning)]
        said = set()
        for w in self.caught:
            text = str(w.message)
            # matplotlib warns with a plain UserWarning, placed at the caller (outside matplotlib)
            if w.category is not UserWarning:
                if not (issubclass(w.category, lbd.LBDWarning) and lbd.io._heard(text, w.category)):
                    warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)
                continue
            note = next((n for start, n in MATPLOTLIB_NOTES if text.startswith(start)), None) \
                or self._missing_glyph(text) or f"matplotlib: {text}"
            if note.startswith("an axis uses a log scale") and any("log scale" in o for o in own):
                continue                                 # LBD's note said it, naming the axis (F-211, F-1415)
            if note not in said:
                said.add(note)
                _warn(note, RenderWarning)
        return False


class _from_matplotlib_as_render_error:
    """An error raised inside matplotlib while LBD draws (data it can't draw, a setting its checks
    took but its drawing can't) becomes a RenderError saying so, also from the style's
    rc_context: never a Python error the viewer can only call a bug (plan 23, F-214). Running out
    of memory stays a MemoryError, which the viewer reports as such."""

    def __enter__(self):
        return self

    def __exit__(self, kind, e, tb):
        if e is None or isinstance(e, (RenderError, MemoryError)) or not isinstance(e, Exception) \
                or not _from_matplotlib(e):
            return False
        what = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        raise RenderError(f"matplotlib couldn't draw this plot: {what}") from e


def without_saved_view(d: "lbd.Dataset") -> "lbd.Dataset":
    """A shallow copy of `d` without its saved view: `spec` alone says what is drawn (a key left
    out is automatic, not the file's). The data is shared, not copied."""
    import copy

    out = copy.copy(d)
    out._plot, out._plot_unknown = None, {}
    return out


def render_file(path, spec: Optional[Dict[str, Any]], style: Style, fmt: str = "svg",
                display: bool = True, creator: Optional[str] = None,
                warn_unused: bool = True, load: Optional[Any] = None, figure: bool = True,
                saved: bool = True) -> Tuple[bytes, Dict[str, Any]]:
    """Render a file, reading only the values the plot needs (with `load(path, names)`, by
    default `lbd.load(path, values=names)`). `saved`: `spec` goes over the file's saved view
    (True), or is the whole plot setting (False: LBD Viewer's Figure page, which shows and edits
    the saved view itself, so a setting it removes is gone)."""
    fmt = check_format(fmt)
    header = lbd.info(path)
    file_view = header.plot if isinstance(header.plot, dict) else None
    if not saved:
        if figure:                                         # the saved view's refused settings: a note
            spec = figure_spec(header, spec, saved_view=header.plot if isinstance(header.plot, dict) else {})
        header = without_saved_view(header)
    import warnings as _w

    with _w.catch_warnings():  # the same checks run again below on the loaded data
        _w.simplefilter("ignore", RenderWarning)
        resolved = resolve_spec(header, figure_spec(header, spec) if figure else spec, warn_unused=warn_unused)
    names = needed_values(header, resolved)
    view = file_view if figure else None
    names += [n for n in reference_values(header, view) if n not in names]    # what the calls were written for
    d = load(path, names) if load else lbd.load(path, values=names)
    if not saved:
        d = without_saved_view(d)
    return render_dataset(d, spec, style, fmt, display, creator, warn_unused=warn_unused, figure=figure,
                          saved_view=view)


def needed_values(d: "lbd.Dataset", resolved: Dict[str, Any]) -> List[str]:
    """The values of the file a resolved plot reads (a vector's element, `bloch.x`, is `bloch`)."""
    d = flat(d)

    def stored(n: str) -> str:
        base = n.rsplit(".", 1)[0]
        return base if n not in d.values and "." in n and base in d.values else n

    names = list(dict.fromkeys(stored(n) for n in resolved["values"]))
    for key in ("x", "color"):
        n = resolved.get(key)
        n = stored(n) if n else n
        if n and n in d.values and n not in names:
            names.append(n)
    kind = kinds.KINDS.get(resolved.get("kind"))
    if kind:
        names += [n for n in (stored(m) for m in kind.needs(resolved)) if n not in names]
    return names


def metadata(fmt: str, d: "lbd.Dataset", creator: Optional[str] = None) -> Dict[str, Any]:
    creator = creator or f"LBD {lbd.__version__} (matplotlib {matplotlib.__version__})"
    title = d.title or (d.path.name if d.path else "")
    if fmt == "png":
        return {"Software": creator, "Title": title, "Source": d.path.name if d.path else ""}
    if fmt == "pdf":
        return {"Creator": creator, "Title": title}
    if fmt == "jpg":
        return {}
    return {"Creator": creator, "Title": title, "Date": None}


def safe_filename(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s).strip("_") or "figure"


# ---- the plot types of this module (the others have a file of their own: kinds.load_types) -------

def _fits_curve(d, name: str) -> Optional[str]:
    return None if len(d.values[name].shape) > 0 else f"'{name}' is a single number"


def _fits_map(d, name: str) -> Optional[str]:
    from . import groupmap

    v = d.values[name]
    if groupmap.levels(d, name):
        return groupmap.fits(d, name)
    swept = _swept(v)
    if len(v.shape) < 2:
        return f"'{name}' is {len(v.shape)}-D; a heat map needs 2 dimensions"
    if len(swept) < 2:
        fixed = [a for a in v.axes if a not in swept]
        return (f"a heat map needs 2 axes with more than one point; '{name}' has "
                f"{len(swept)} ({fixed} {'is' if len(fixed) == 1 else 'are'} a single point)")
    return None


kinds.register(kinds.Kind(
    "curve", "Curves", _fits_curve, _resolve_curve_or_map, prepare_curves, draw_curves,
    frozenset({"x", "series", "select", "index", "x_scale", "y_scale", "x_label", "y_label", "annotations", "curves",
               "right", "right_label", "right_scale"})))
kinds.register(kinds.Kind(
    "heatmap", "Heat map", _fits_map, _resolve_curve_or_map, prepare_map, draw_map,
    frozenset({"x", "y", "index", "x_scale", "y_scale", "x_label", "y_label", "z_label", "annotations"})))
kinds.load_types()
KINDS = ("auto", *kinds.KINDS)

from . import groupmap  # noqa: E402  (it uses this module; the session reaches its model through here)
