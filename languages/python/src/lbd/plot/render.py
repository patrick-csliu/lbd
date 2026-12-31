"""Draw LBD datasets with matplotlib, using a Style.

LBD Viewer and `lbd.plot` both use these functions, so a figure looks the same whether it was
made in the viewer or in a Python script. This module is internal: use `lbd.plot.plot` and
`lbd.plot.quick`.

A plot is set by a view (`lbd.plot.view`: LBD's data choices and matplotlib's own groups, `axes`,
`right_axes`, `mappable`, `kwargs`, `lines`, `calls`, and each plot type's `lbd`). Settings given
explicitly are checked strictly: anything invalid raises RenderError, and settings that don't
apply to the chosen plot type give a RenderWarning. A dataset's *saved* view (d.plot) may be
older than the data; its invalid parts are left out with a warning. A saved view of an older LBD
(no `"lbd_view": 2`) is not read at all (spec §1.5).

LBD draws the file's numbers (as stored, after the complex mode) and shows the unit prefix in
the tick labels (`ticks.PrefixFormatter`, plan 28a D1): a limit, a tick or a call's position is
the file's number (Hz) whatever prefix (GHz) the axis shows. It applies a view in one order,
never the JSON's key order (`build_figure`, plan 28a §5).
"""

from __future__ import annotations

import contextlib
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
from matplotlib.font_manager import FontProperties

import lbd
from lbd.io import YOUR_FILE, _warn, is_older_view
from lbd.io import _flat_view as flat   # drawing sees one axis per dimension (a data point's too)

from . import additions, kinds, plugin_parts, ticks, value_forms
from . import view as views
from .style import QuantityStyle, Style
from .units import AUTO_UNITS, UnitWarning, axis_label, mathsafe, prefix_scale
from .view import RenderError, RenderWarning, call_words, check_calls, check_lines  # noqa: F401 - part of this module's interface

# The value forms (the Complex values list): LBD's own and any registered later (lbd.plot.value_forms)
COMPLEX_MODES = kinds.Names(lambda: tuple(value_forms.FORMS))
SCALES = views.SCALES
FORMATS = {"svg": "image/svg+xml", "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}
DISPLAY_RASTER_DPI = 200  # raster layers (heat-map pixels, dense scatter) in the on-screen SVG
SCATTER_RASTER_ABOVE = 5000  # rasterize scatter plots with more points than this (vector files stay small)
EXPORT_MOST_SIDE = 20_000          # px: the largest export (check_export_size, plan 23 F-206)
EXPORT_MOST_PIXELS = 200 * 10**6   # px in all (200 Mpx: about 800 MB while it is made)
# The keys a view may have (lbd.plot.view): the same as a saved view's (lbd.io.PLOT_SPEC_KEYS)
SPEC_KEYS = views.VIEW_KEYS
# Keys of a resolved spec that are answers (what the drawing found), not settings: they are left
# out when a spec comes back. `levels`: a variable sweep's levels drawn as a map; `real_axes`: the
# axes and values of a variable sweep's curves (16.41), see `for_kind`; `style_grid`: whether the
# style draws a grid (LBD Viewer: where the Grid tick starts, 16.32); `shown`: each axis' unit and
# prefix as drawn (shown_axes); `slices`: the sliders' positions as worked out from `index`.
ANSWER_KEYS = frozenset({"levels", "real_axes", "style_grid", "shown", "drawn_curves", "frame", "along", "legend_box",
                         "slices", "drawn_as", "curves_of"})
# The dict groups of a view: a group given with a call (lp.plot's keywords) goes over the saved
# view's property by property (`kwargs` and `lbd` one call / plot type deeper)
DICT_GROUPS = ("axes", "right_axes", "mappable", "kwargs", "lbd")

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

# ---- spec resolution ----------------------------------------------------------


def for_kind(d: "lbd.Dataset", kind: str) -> "lbd.Dataset":
    """The view of `d` that plot kind `kind` draws (its `Kind.sees`): curves see a variable sweep
    of two levels on its real axes and a matrix per data point as one curve per entry
    (`_curves_see`), scatter a vector's elements as values; every other kind sees the flat view."""
    k = kinds.KINDS.get(kind)
    return k.sees(d) if k is not None and k.sees is not None else flat(d)


def _curves_see(d: "lbd.Dataset") -> "lbd.Dataset":
    """What curves draw: a variable sweep of two levels on its real axes (`lbd.groups.curve_view`,
    16.41) and a matrix per data point as one curve per entry (`matrix_entries`)."""
    from lbd.groups import curve_view

    return matrix_entries(curve_view(d))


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
# the stored numbers. A spec asking for one (a plot type's own choice in `lbd`) is refused; a saved
# view using one is drawn without it.
FIGURE_REFUSED_OPTIONS = {
    "stat": "a statistic over All (Bar shows)", "errors": "error bars of a statistic",
    "row_sums": "row sums", "sides": "histograms beside the plot",
}
COMPUTED_PLOTS_HINT = ("compute it yourself (e.g. numpy.histogram, numpy.mean, numpy.std) and draw it with lp.quick, "
                       "or with matplotlib on lp.subplots() (e.g. ax.stairs for a histogram); Explore shows it")


def own_choices(spec: Dict[str, Any], kind: Optional[str] = None) -> Dict[str, Any]:
    """A view's `lbd`: every plot type's own choices, or with `kind` that type's (`{}`: none)."""
    own = spec.get("lbd") if isinstance(spec, dict) else None
    own = own if isinstance(own, dict) else {}
    if kind is None:
        return own
    mine = own.get(kind)
    return mine if isinstance(mine, dict) else {}


def _computed_in(spec: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(plot type, choice) for each computed plot (FIGURE_REFUSED_OPTIONS) the view's `lbd` asks for."""
    return [(kind, k) for kind, own in own_choices(spec).items() if isinstance(own, dict)
            for k in own if k in FIGURE_REFUSED_OPTIONS]


def _without_computed(own: Dict[str, Any], drop: List[Tuple[str, str]]) -> Dict[str, Any]:
    return {kind: ({k: v for k, v in o.items() if (kind, k) not in drop} if isinstance(o, dict) else o)
            for kind, o in own.items()}


def _named(found: List[Tuple[str, str]]) -> str:
    return ", ".join(dict.fromkeys(FIGURE_REFUSED_OPTIONS[k] for _, k in found))


def _not_in_figures(kind: Any) -> bool:
    """Whether `kind` names a type figures don't draw (`Kind.in_figures`: Histogram)."""
    k = kinds.KINDS.get(kind) if isinstance(kind, str) else None
    return k is not None and not k.in_figures


def figure_spec(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], saved_view: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The spec for a figure (the Figure page, its exports, lp.plot): computed plots refused.
    Asked for in `spec`: a RenderError saying what to do. From the file's saved view: drawn
    without it, with a RenderWarning (the saved view keeps it, for Explore). A saved view of an
    older LBD isn't read: reading the file says so once (lbd.load), not this.

    `saved_view`: `spec` is the whole plot setting as the Figure page shows it, and this is the
    file's saved view: a refused setting it has with the same value came from the file (a note),
    not from the page (an error)."""
    spec = dict(spec or {})
    saved = d.plot if isinstance(d.plot, dict) else {}
    if saved_view is not None:
        saved = saved_view
        if _not_in_figures(spec.get("kind")) and saved.get("kind") == spec.get("kind"):
            del spec["kind"]                               # the saved one: the note below
        from_file = [(kind, k) for kind, k in _computed_in(spec)
                     if own_choices(saved, kind).get(k, object()) == own_choices(spec, kind)[k]]
        if from_file:
            _warn(f"{_where(d)}the saved view uses {_named(from_file)}, which figures don't draw (Explore does); "
                  "drawn without", RenderWarning, cause=YOUR_FILE, rule="1.5")
            spec["lbd"] = _without_computed(own_choices(spec), from_file)
    if _not_in_figures(spec.get("kind")):
        title = kinds.KINDS[spec["kind"]].title.lower()
        raise RenderError(f"{title}s aren't drawn in figures (they count the values): {COMPUTED_PLOTS_HINT}")
    asked = _computed_in(spec)
    if asked:
        many = len({k for _, k in asked}) > 1
        raise RenderError(f"{_named(asked)} {'are' if many else 'is'} computed, and figures draw the stored numbers: "
                          f"{COMPUTED_PLOTS_HINT}")
    if "kind" not in spec and _not_in_figures(saved.get("kind")):
        _warn(f"{_where(d)}the saved view is a {kinds.KINDS[saved['kind']].title.lower()}, which figures don't draw (Explore does); "
              "the automatic plot type is shown", RenderWarning, cause=YOUR_FILE, rule="1.5")
        spec["kind"] = "auto"
    if "lbd" not in spec:
        left = _computed_in(saved)
        if left:
            _warn(f"{_where(d)}the saved view uses {_named(left)}, which figures don't draw (Explore does); "
                  "drawn without", RenderWarning, cause=YOUR_FILE, rule="1.5")
            spec["lbd"] = _without_computed(own_choices(saved), left)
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
    with warnings.catch_warnings(), lbd.io._quiet():
        warnings.simplefilter("ignore")
        try:
            return resolve_spec(d, {}, warn_unused=False).get("x")
        except RenderError:
            return None


def _saved_view(d: "lbd.Dataset") -> Dict[str, Any]:
    """The dataset's saved view as resolve_spec reads it: {} for none (an older LBD's isn't read)."""
    saved = d.plot if isinstance(getattr(d, "plot", None), dict) else {}
    return {k: v for k, v in saved.items() if k != "lbd_view"}


def _leave_out(d, file_spec: Dict[str, Any], spec: Dict[str, Any], other_x: bool, complex_mode: str) -> Dict[str, Any]:
    """The saved view less what was made for another plot (the leave-out rule, view_paths.json;
    another plot type: resolve_spec): with another horizontal axis without its plot-own paths;
    with another complex mode without the paths made for one (a note: a saved setting is not
    used)."""
    if other_x:
        file_spec = views.without(file_spec, lambda p: views.path_class(p) == "plot_own")
    saved_mode = file_spec.get("complex") or "abs"
    if saved_mode != complex_mode:
        given = set(views.paths({k: v for k, v in spec.items() if not _empty(v)}))
        dropped = [p for p in views.paths(file_spec) if views.made_for_one_complex_mode(p) and p not in given]
        if dropped:
            _warn(f"{_where(d)}saved view: {', '.join(dropped)} {'was' if len(dropped) == 1 else 'were'} made for "
                  f"complex={saved_mode}; not used", RenderWarning, cause=YOUR_FILE, rule="1.5")
            file_spec = views.without(file_spec, lambda p: p in dropped)
    return file_spec


def _own_kinds(v: Any) -> List[str]:
    """The plot types a view's `lbd` may hold choices of: LBD's and those registered, and a plugin's
    plot type that isn't here (its choices are kept, unchecked, and come back with it: plan 35)."""
    names = list(kinds.KINDS)
    return names + [k for k in v if k not in names and plugin_parts.plugin_of(k)] if isinstance(v, dict) else names


def _checked_group(d, key: str, spec: Dict[str, Any], file_spec: Dict[str, Any], quiet: bool,
                   three_d: bool = False, kind: str = "") -> Any:
    """A group of the view (`axes`, `lines` …): the saved one with the given one over it (dicts
    property by property, `kwargs` and `lbd` one call or plot type deeper; lists whole). Given
    wrong: a RenderError. Saved wrong: that part left out with a note (none when the saved view was
    made for another plot, `quiet`). `three_d`: the plot type draws on Axes3D (its calls' methods);
    `kind`: the plot type (the drawing additions it takes)."""
    check: Callable[[Any], Any] = {
        "axes": views.check_axes, "right_axes": lambda v: views.check_axes(v, "right_axes"),
        "mappable": views.check_mappable, "kwargs": views.check_kwargs, "lines": views.check_lines,
        "calls": lambda v: views.check_calls(v, three_d), "lbd": lambda v: views.check_own(v, _own_kinds(v)),
        "drawings": lambda v: _checked_additions(v, kind),
    }[key]
    given = spec.get(key)
    if given is not None:
        given = check(given)
    saved = file_spec.get(key)
    if saved is not None:
        saved = _saved_part(d, key, saved, check, quiet)
    if given is None:
        return saved
    if saved is None or not isinstance(given, dict):
        return given
    if key in ("kwargs", "lbd"):
        return {k: {**saved.get(k, {}), **given.get(k, {})} for k in {**saved, **given}}
    return {**saved, **given}


def _checked_additions(v: Any, kind: str) -> List[Dict[str, Any]]:
    """A view's `drawings` (lbd.plot.additions): its shape, and each registered type's options."""
    try:
        return [additions.check_entry(i, item, kind) for i, item in enumerate(additions.check_shape(v))]
    except ValueError as e:
        raise RenderError(str(e)) from None


def _saved_part(d, key: str, saved: Any, check: Callable[[Any], Any], quiet: bool) -> Any:
    """The parts of a saved group that pass its check: each property (or list item) on its own."""
    try:
        return check(saved)
    except RenderError as e:
        whole_why = e
    if isinstance(saved, list):
        kept, parts = [], list(enumerate(saved))
    elif isinstance(saved, dict):
        kept, parts = {}, list(saved.items())
    else:
        parts = []
    for k, item in parts:
        try:
            if isinstance(saved, list):
                kept.append(check([item])[0])
            else:
                kept.update(check({**kept, k: item}))
        except RenderError as e:
            if not quiet:
                said = str(e)
                if isinstance(saved, list):              # checked alone, the item was [0]: say which it is
                    said = re.sub(rf"^{key}\[0\]", f"{key}[{k}]", said)
                    said = said if said.startswith(f"{key}[{k}]") else f"{key}[{k}]: {said}"
                elif not said.startswith(f"{key}."):
                    said = f"{key}.{k}: {said}"
                _warn(f"{_where(d)}saved view: {said}; left out", RenderWarning, cause=YOUR_FILE, rule="1.5")
    if not parts:
        if not quiet:
            _warn(f"{_where(d)}saved view: {whole_why}; left out", RenderWarning, cause=YOUR_FILE, rule="1.5")
        return None
    return kept or None


def _typed_texts(spec: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(path, text) of each text typed in a view's groups: the title, labels, tick labels."""
    out = []
    for group in ("axes", "right_axes"):
        props = spec.get(group) or {}
        for k in ("title", "xlabel", "ylabel"):
            if isinstance(props.get(k), str):
                out.append((f"{group}.{k}", props[k]))
        for k in ("xticklabels", "yticklabels"):
            for i, t in enumerate(props.get(k) or []):
                out.append((f"{group}.{k}[{i}]", t))
    label = ((spec.get("kwargs") or {}).get("colorbar") or {}).get("label")
    if isinstance(label, str):
        out.append(("kwargs.colorbar.label", label))
    return out


def resolve_spec(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], warn_unused: bool = True) -> Dict[str, Any]:
    """Fill in defaults and check a plot spec (a view, lbd.plot.view) against a dataset. `d` may be
    header-only.

    Keys in `spec` win over the dataset's saved view (d.plot); a group goes over the saved one
    property by property. Invalid explicit settings raise RenderError; invalid saved settings are
    left out with a RenderWarning. With `warn_unused`, explicit settings that the chosen plot type
    doesn't use give a RenderWarning.

    When `spec` asks for another plot kind than the saved view's, only the saved settings that
    mean the same for every kind are taken (the leave-out rule, `view_paths.json`: the values,
    complex mode, scales, title, looks, each type's own choices); its axes, series, positions,
    texts, lines and calls belong to that plot and are not used. With another horizontal axis its
    plot-own settings are left out; with another complex mode the ones made for that mode. A
    saved setting that doesn't fit the kind or values chosen now is left out quietly: the saved
    view isn't wrong, it was made for another plot.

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
    if "lbd_view" in spec and is_older_view(spec):
        raise RenderError(f"lbd_view {spec['lbd_view']!r}: a view of an older LBD isn't read; leave lbd_view out and "
                          "give the settings of the plot settings page")
    spec = {k: v for k, v in spec.items() if k != "lbd_view"}
    # -- plan 30 (3c): the plugins the view's parts come from; a plot type of a plugin not here --
    saved_plugins = _plugins_record(d, spec)
    d, spec, drawn_as = _without_missing_plot_type(d, spec, saved_plugins)
    # -- end of plan 30 (3c) ----------------------------------------------------------------------
    named_in = kinds.KINDS.get(spec.get("kind") or _saved_view(d).get("kind"))
    if named_in is not None and named_in.named_in_sees:
        d = for_kind(d, named_in.name)     # scatter: a vector's elements may be named: bloch.x (19.16)
    file_spec = _saved_view(d)
    saved_kind = file_spec.get("kind")
    other_kind = (spec.get("kind") not in (None, "") and saved_kind not in (None, "", "auto")
                  and spec.get("kind") != saved_kind)
    if other_kind:
        file_spec = views.without(file_spec, lambda p: views.path_class(p) != "kind_free")
    # Another horizontal axis is another plot too (plan 26, decision 1 b; the Figure page has the
    # same rule): what the saved view made for its axis is left out. Other values are the same plot.
    other_x = (not other_kind and spec.get("x") not in (None, "") and bool(file_spec)
               and spec["x"] != (file_spec.get("x") or _saved_x(d)))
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
                _warn(f"{_where(d)}saved view: {e}; using the default instead", RenderWarning, cause=YOUR_FILE, rule="1.5")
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
    if kinds.KINDS[kind].sees is not None:
        # the type's own view: curves a variable sweep on its real axes (16.41), scatter a vector's
        # elements as values of their own (19.16)
        d = for_kind(d, kind)
        first = d.values[first.name]

    # complex
    def check_complex(m: Any) -> str:
        if m in ("re_im", "abs_phase") and m in kinds.KINDS[kind].applies:
            return m                                 # modes of a plot type's own: read_grid, read_bars, bars3d
        if m not in COMPLEX_MODES:
            raise RenderError(f"unknown complex mode {m!r}; use one of {COMPLEX_MODES}")
        form = value_forms.FORMS[m]
        if form.kinds is not None and kind not in form.kinds:
            where = " or ".join(kinds.KINDS[k].title.lower() if k in kinds.KINDS else k for k in form.kinds)
            raise RenderError(f"complex={m!r} ({form.only or form.title}) only exists for {where} plots")
        return m

    complex_mode = pick("complex", check_complex, "abs")
    if explicit("complex") and complex_mode not in ("abs", "iq") and warn_unused \
            and not any(d.values[n].dtype.startswith("complex") for n in values):
        _warn(f"complex={complex_mode!r} has no effect: {values} {'is' if len(values) == 1 else 'are'} real",
              RenderWarning)

    out: Dict[str, Any] = {"kind": kind, "values": values, "complex": complex_mode}

    # matplotlib's groups and the plot types' own choices: the saved view's less what was made for
    # another plot (the leave-out rule, by paths), the given ones over them
    file_spec = _leave_out(d, file_spec, spec, other_x, complex_mode)
    for key in views.GROUPS:
        group = _checked_group(d, key, spec, file_spec, quiet, kinds.KINDS[kind].three_d, kind)
        if group:
            out[key] = group
    for name in additions.missing(out.get("drawings") or []):
        # kept in the view (it is the plugin's, and comes back with it), not drawn
        if plugin_parts.plugin_of(name):
            _warn(f"{_where(d)}" + plugin_parts.missing("drawing addition", name, saved_plugins,
                                                        "the plot is drawn without it"), RenderWarning)
            continue
        _warn(f"{_where(d)}the drawing addition {name!r} isn't available here (no plugin gives it); "
              "the plot is drawn without it", RenderWarning)
    for path, text in _typed_texts({k: spec[k] for k in ("axes", "right_axes", "kwargs") if k in spec}):
        _refuse_bad_math(text, path)                    # typed: say which (a saved one: see _plain_bad_math)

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

    whole = pick("all", check_all, [])
    if whole:
        out["all"] = whole

    # -- plan 30 (0b2): the view's `steps`: operations a plugin put there (lbd.plot.operations)
    from . import operations as view_operations
    steps = pick("steps", lambda v: view_operations.check_view(v, kind), [])
    if steps:
        out["steps"] = steps
    # -- end of plan 30 (0b2) ---------------------------------------------------------------------

    if warn_unused:
        unused = sorted(k for k in spec if explicit(k) and not _empty(spec[k])           # [] / {}: nothing set (F-210)
                        and k not in views.EVERY_KIND and k not in kinds.KINDS[kind].applies)
        if unused:
            _warn(f"{unused} {'is' if len(unused) == 1 else 'are'} not used by a {kind} plot; ignored", RenderWarning)

    shared = _take_shared(out, kind)               # LBD's places in lbd.<kind>: checked here, not by the type
    out = kinds.KINDS[kind].resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec)
    out = _put_shared(d, out, kind, shared, spec, quiet, saved_plugins)
    drawn_as = drawn_as if drawn_as is not None and out["kind"] == drawn_as["kind"] else None
    out = _with_plugins_record(d, _without_set_by_lbd(d, out, spec, quiet), saved_plugins,
                               drawn_as["type"] if drawn_as else None)
    if drawn_as is not None:
        out["drawn_as"] = drawn_as                 # (an answer: the figure is the fallback of a plugin's type)
    return out


# -- plan 30 (3c): the view's record of the plugins its parts come from (lbd.plot.plugin_parts) ----


def _plugins_record(d, spec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The view's `plugins` ({plugin id: {version, name, homepage, parts}}, plugin_parts.check_shape):
    given, checked (wrong: refused); else the saved view's (wrong: left out with a note)."""
    if spec.get("plugins") not in (None, ""):
        try:
            return plugin_parts.check_shape(spec["plugins"])
        except ValueError as e:
            raise RenderError(str(e)) from None
    saved = _saved_view(d).get("plugins")
    if saved in (None, ""):
        return {}
    try:
        return plugin_parts.check_shape(saved)
    except ValueError as e:
        _warn(f"{_where(d)}saved view: {e}; left out", RenderWarning, cause=YOUR_FILE, rule="1.5")
        return {}


def _missing_type(kind: Any) -> bool:
    return bool(plugin_parts.plugin_of(kind)) and kind not in kinds.KINDS


def drawn_as_type(kind: Any, record: Dict[str, Dict[str, Any]]) -> Optional[str]:
    """The plugin's plot type a view of LBD's type `kind` stands for: the view was a plugin's plot
    type drawn as its fallback `kind` where the plugin isn't, and the page sends it back (its record
    still holds that type, which isn't here, with that fallback). None for any other view."""
    for rec in record.values():
        for ref in rec.get("parts") or {}:
            if _missing_type(ref) and plugin_parts.fallback_of(ref, record) == kind:
                return ref
    return None


def _without_missing_plot_type(d, spec: Dict[str, Any], saved_plugins: Dict[str, Dict[str, Any]]):
    """A plot type of a plugin that isn't here (plan 35 §19a). The view's record names the LBD type
    it is drawn as (its `fallback`): the figure is that type with the view's settings, said once, and
    `drawn_as` (the resolved view's answer) says so; the resolved view's kind is the fallback, and
    sent back (the page) it still stands for the plugin's type (`drawn_as_type`). Asked for without a
    recorded fallback: refused. In a saved view without one (plan 30's): drawn without the saved view.
    The file is not changed. Returns (the dataset to resolve, the spec, drawn_as or None)."""
    asked = spec.get("kind")
    saved = _saved_view(d).get("kind")
    saved = saved if _missing_type(saved) else None
    saved_fallback = plugin_parts.fallback_of(saved, saved_plugins) if saved else None
    if saved and saved_fallback is not None:           # the saved view as of its fallback: the same plot
        import copy

        d = copy.copy(d)
        d._plot = {**d.plot, "kind": saved_fallback}
    if _missing_type(asked):
        fallback = plugin_parts.fallback_of(asked, saved_plugins)
        if fallback is None:
            raise RenderError(plugin_parts.missing("plot type", asked, saved_plugins, "choose another plot type"))
        spec, shown = {**spec, "kind": fallback}, asked
    elif asked in (None, ""):
        if saved and saved_fallback is None:
            _warn(f"{_where(d)}" + plugin_parts.missing("plot type", saved, saved_plugins,
                                                        "the figure is drawn without the saved view"), RenderWarning)
            return without_saved_view(d), spec, None
        shown = saved if saved_fallback is not None else None
    else:
        shown = drawn_as_type(asked, saved_plugins)
        if shown is None and saved and asked == saved_fallback:
            shown = saved
    if shown is None:
        return d, spec, None
    fallback = plugin_parts.fallback_of(shown, saved_plugins)
    title = kinds.KINDS[fallback].title
    words = plugin_parts.missing("plot type", shown, saved_plugins, f"drawn as {title} instead")
    _warn(f"{_where(d)}{words}", RenderWarning)
    drawn_as = {"kind": fallback, "title": title, "type": shown, "type_title": plugin_parts.title_of(shown, saved_plugins),
                "needs": plugin_parts.needs(shown, saved_plugins), "words": words,
                **({"off": plugin_parts.plugin_of(shown)} if plugin_parts.plugin_of(shown) in plugin_parts.OFF else {})}
    return d, spec, drawn_as


def _with_plugins_record(d, out: Dict[str, Any], saved_plugins: Dict[str, Dict[str, Any]],
                         drawn_as: Optional[str] = None) -> Dict[str, Any]:
    """The resolved view with its `plugins` made again from the parts it still uses (the versions
    drawn with here); another version here than the view was saved with is said once. `drawn_as`:
    the plugin's plot type the figure is drawn as the fallback of: still the view's, recorded."""
    used = plugin_parts.parts_of({**out, "kind": drawn_as} if drawn_as else out)
    plugin_parts.say_versions(used, saved_plugins, lambda text: _warn(f"{_where(d)}{text}", RenderWarning))
    out = {k: v for k, v in out.items() if k != "plugins"}
    record = plugin_parts.record(used, saved_plugins)
    return {**out, "plugins": record} if record else out


# Places of LBD's inside a plot type's own choices (lbd.<kind>), for entries added later (plan 30,
# 0f): `axis_formats` {axis: format name} (ticks.AXIS_FORMATS) and `plugins` {owner: options}
# (kinds.PLOT_OPTIONS). The type's own check never sees them.
SHARED_OWN = ("axis_formats", "plugins")
FORMAT_AXES = ("x", "y", "right", "color")


def _take_shared(out: Dict[str, Any], kind: str) -> Dict[str, Any]:
    own = own_choices(out, kind)
    taken = {k: own[k] for k in SHARED_OWN if k in own}
    if taken:
        out["lbd"] = {**out["lbd"], kind: {k: v for k, v in own.items() if k not in SHARED_OWN}}
    return taken


def _put_shared(d, out: Dict[str, Any], kind: str, taken: Dict[str, Any], spec: Dict[str, Any],
                quiet: bool, saved_plugins: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """`taken` (_take_shared) checked entry by entry and put back: a wrong entry given is refused,
    from a saved view left out with a note; an entry nothing registered gives (its plugin is
    missing) is kept, said, and not drawn."""
    given = own_choices(spec, kind)
    checked: Dict[str, Any] = {}
    for key in SHARED_OWN:
        if key not in taken:
            continue
        path = f"lbd.{kind}.{key}"
        entries = taken[key]
        if not isinstance(entries, dict):
            text = f"{path} must be an object, not {type(entries).__name__}"
            if key in given:
                raise RenderError(text)
            if not quiet:
                _warn(f"{_where(d)}saved view: {text}; left out", RenderWarning)
            continue
        kept = {}
        for name, value in entries.items():
            try:
                kept[name] = (_axis_format if key == "axis_formats" else _plot_option)(d, kind, f"{path}.{name}", name, value,
                                                                                       saved_plugins or {})
            except RenderError as e:
                if name in (given.get(key) or {}):
                    raise
                if not quiet:
                    _warn(f"{_where(d)}saved view: {e}; left out", RenderWarning)
        if kept:
            checked[key] = kept
    if checked:
        out["lbd"] = {**(out.get("lbd") or {}), kind: {**own_choices(out, kind), **checked}}
    return out


def _axis_format(d, kind: str, path: str, axis: str, name: Any, saved_plugins: Dict[str, Dict[str, Any]]) -> str:
    if axis not in FORMAT_AXES:
        raise RenderError(f"{path}: no axis {axis!r}; the axes: {', '.join(FORMAT_AXES)}")
    if not isinstance(name, str):
        raise RenderError(f"{path} must be the name of an axis format, not {name!r}")
    if name not in ticks.AXIS_FORMATS and plugin_parts.plugin_of(name):
        _warn(f"{_where(d)}{path}: " + plugin_parts.missing("axis format", name, saved_plugins, "the axis shows LBD's numbers"),
              RenderWarning)
    elif name not in ticks.AXIS_FORMATS:
        _warn(f"{_where(d)}{path}: the axis format {name!r} isn't available here (no plugin gives it); the axis "
              "shows LBD's numbers", RenderWarning)
    return name


def _plot_option(d, kind: str, path: str, owner: str, options: Any, saved_plugins: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(options, dict):
        raise RenderError(f"{path} must be an object of options, not {type(options).__name__}")
    option = kinds.PLOT_OPTIONS.get((kind, owner))
    if option is None and plugin_parts.plugin_of(owner):
        _warn(f"{_where(d)}{path}: " + plugin_parts.missing("plot options", owner, saved_plugins,
                                                         "the plot is drawn without them"), RenderWarning)
        return options
    if option is None:
        _warn(f"{_where(d)}{path}: no options of {owner!r} on {kinds.KINDS[kind].title} here (no plugin gives "
              "them); the plot is drawn without them", RenderWarning)
        return options
    try:
        return option.check(dict(options))
    except (ValueError, TypeError) as e:
        raise RenderError(f"{path} ({option.title}): {e}") from None


def _draw_plot_options(fig, ax, model, d, spec: Dict[str, Any], style: Style, kind: str) -> None:
    """The registered plot options of the view (lbd.<kind>.plugins), each after the type's drawing."""
    for owner, options in (own_choices(spec, kind).get("plugins") or {}).items():
        option = kinds.PLOT_OPTIONS.get((kind, owner))
        if option is not None:
            option.draw(fig, ax, model, d, spec, style, options)


def _use_axis_formats(fig, ax, drawn_axes: List[Any], spec: Dict[str, Any], kind: str) -> None:
    """The view's axis formats (lbd.<kind>.axis_formats) on the axes they name (registered ones)."""
    chosen = own_choices(spec, kind).get("axis_formats") or {}
    rax = right_axis(ax)
    bar = next((a._colorbar.long_axis for a in drawn_axes if getattr(a, "_colorbar", None) is not None), None)
    where = {"x": ax.xaxis, "y": ax.yaxis, "right": rax.yaxis if rax is not None else None, "color": bar}
    for axis, name in chosen.items():
        if name in ticks.AXIS_FORMATS and where.get(axis) is not None:
            ticks.use_format(where[axis], name)


def _without_set_by_lbd(d, out: Dict[str, Any], spec: Dict[str, Any], quiet: bool) -> Dict[str, Any]:
    """The resolved view less what its plot type's drawing sets itself (Kind.set_by_lbd, plan 28a
    §3): given in `spec`, refused, naming it; from the saved view, left out with a note (none when
    the saved view was made for another plot, `quiet`)."""
    kind = kinds.KINDS[out["kind"]]
    found = kinds.set_by_lbd_problems(kind, views.paths({k: out[k] for k in views.GROUPS if k in out}))
    if not found:
        return out
    given = set(views.paths({k: spec[k] for k in views.GROUPS if isinstance(spec.get(k), dict)}))
    for path, message in found:
        if path in given:
            raise RenderError(message)
    if not quiet:
        for path, message in found:
            _warn(f"{_where(d)}saved view: {message}; left out", RenderWarning, cause=YOUR_FILE, rule="1.5")
    dropped = {path for path, _ in found}
    kept = views.without({k: out[k] for k in views.GROUPS if k in out}, lambda p: p in dropped)
    return {**{k: v for k, v in out.items() if k not in views.GROUPS}, **kept}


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
        along_of = {values[0]: along}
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
            along_of[name] = along if along in d.values[name].axes else _along_of_same_unit(d, name, x, values[0])
        curves_of = _series_of_values(d, values, along_of, spec, file_spec, pick, explicit, warn_unused)
        series = curves_of[values[0]]["series"]
        if series is not None:
            out["series"] = series
        entries = spec.get("series_of") if explicit("series_of") else file_spec.get("series_of")
        own = {n: c["series"] or "none" for n, c in curves_of.items()
               if n != values[0] and isinstance(entries, dict) and n in entries}
        if own:                                           # the entries that were used, as drawn
            out["series_of"] = own
        for c in curves_of.values():
            keep += [a for a in (c["along"], c["series"]) if a is not None and a not in keep]
        series_axes = [c["series"] for c in curves_of.values() if c["series"] is not None]
        if series_axes:
            chosen = _chosen_curves(d, spec, file_spec, list(dict.fromkeys(series_axes)), explicit,
                                    others=len(series_axes) < len(curves_of))
            if chosen is not None:
                out["select"] = chosen
        if len(values) > 1 or any(c["along"] != along for c in curves_of.values()):
            out["curves_of"] = curves_of
        if explicit("select") and "select" not in out and not series_axes and warn_unused:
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
    from .groupmap import refuse_cells_on_grid
    from .matrix import checked_options

    if kind == "heatmap":
        refuse_cells_on_grid(d, out, spec)               # (a map of a variable sweep's own choice)
    checked_options(d, out, spec, {})                    # lbd.curve / lbd.heatmap: none of their own
    if variable:
        _warn(f"{_where(d)}{', '.join(variable)} {'is' if len(variable) == 1 else 'are'} part of a variable sweep "
              "(its values differ from point to point) of more than two levels: drawn against the point number",
              RenderWarning)
    return out


def _chosen_curves(d, spec: Dict[str, Any], file_spec: Dict[str, Any], series: List[str],
                   explicit: Callable[[str], bool], others: bool = False) -> Optional[Dict[str, List[int]]]:
    """`select` of curves (plan 28, item 21): {series axis: [positions]}, the curves drawn of one
    per position of the series axis (a matrix's entries, or any other axis); None: every one.
    With values of their own series axes (plan 43) one entry per axis; an axis without an entry
    draws every curve, and one of them may have none chosen while another curve is drawn (`others`:
    a value of one curve is plotted too). Typed wrong it is an error; saved wrong, a warning and every curve. A saved
    choice for another series axis was made for another plot: left out quietly."""

    def check(v: Any) -> Dict[str, List[int]]:
        if not isinstance(v, dict) or not v:
            raise RenderError(f"select must be {{series axis: [positions]}}, not {v!r}")
        out: Dict[str, List[int]] = {}
        for axis, positions in v.items():
            if axis not in series:
                along = series[0] if len(series) == 1 else " or ".join(repr(a) for a in series)
                raise RenderError(f"select: curves are chosen along the series axis ({along}), not {axis!r}")
            n = len(d.axes[axis].data)
            if not isinstance(positions, (list, tuple)) or any(
                    isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < n for i in positions):
                raise RenderError(f"select: the positions of '{axis}' are whole numbers from 0 to {n - 1}, "
                                  f"not {positions!r}")
            out[axis] = sorted(set(positions))
        if not others and all(out.get(axis) == [] for axis in series):
            raise RenderError(f"select: no curve of '{series[0]}' is chosen; choose at least one")
        return out

    if explicit("select"):
        return check(spec["select"])
    saved = file_spec.get("select")
    if saved in (None, ""):
        return None
    if isinstance(saved, dict) and not set(saved) <= set(series):
        saved = {a: p for a, p in saved.items() if a in series}   # made for other series axes: another plot
        if not saved:
            return None
    try:
        return check(saved)
    except RenderError as e:
        if explicit("values") and _as_set(spec["values"]) != _as_set(file_spec.get("values")):
            return None                              # made for other values: not an error of the view
        _warn(f"{_where(d)}saved view: {e}; every curve is drawn instead", RenderWarning, cause=YOUR_FILE, rule="1.5")
        return None


def curve_axes(spec: Dict[str, Any], name: str) -> Tuple[str, Optional[str]]:
    """A plotted value's horizontal axis (stored; `along` when x is a value) and series axis (one
    curve per point of it, or None) in a resolved curve spec. The values usually share both; one
    along another axis of the same unit, or with its own series, has them in `curves_of` (plan 43)."""
    own = (spec.get("curves_of") or {}).get(name)
    if own is not None:
        return own["along"], own["series"]
    return spec.get("along", spec["x"]), spec.get("series")


def _along_of_same_unit(d, name: str, x: str, first: str) -> str:
    """The horizontal axis of a plotted value that hasn't the plot's (plan 43): its one axis of the
    same unit, e.g. the 18 widths HFSS solved beside the 241 of the models, both in m. By unit only,
    never by names; an axis of named points (elements) has no unit to share. Refused with the
    reason when there is none, or more than one."""
    xa = d.axes[x]
    v = d.values[name]

    def numbered(a: str) -> bool:
        return getattr(d.axes[a], "elements", None) is None and not _is_point(d, a)

    same = [a for a in v.axes if numbered(a) and numbered(x) and d.axes[a].unit == xa.unit]
    swept = [a for a in same if len(d.axes[a].data) > 1]
    found = swept or same
    unit = f"in {xa.unit}" if xa.unit else "without a unit"
    if len(found) == 1:
        return found[0]
    if not numbered(x):
        raise RenderError(f"'{name}' has no axis '{x}' ({_label(d, x)}), so it can't be drawn along it together with "
                          f"'{first}' (an axis of named points or of one point is shared only as the same axis)")
    if not found:
        raise RenderError(f"'{name}' has no axis '{x}' ({_label(d, x)}) and no other axis {unit}, so it can't be "
                          f"drawn along the horizontal axis together with '{first}'")
    raise RenderError(f"'{name}' has no axis '{x}' ({_label(d, x)}) but {len(found)} axes {unit} "
                      f"({', '.join(_label(d, a) for a in found)}): it can't be told which to draw it along")


def _series_of_values(d, values: List[str], along_of: Dict[str, str], spec: Dict[str, Any],
                      file_spec: Dict[str, Any], pick: Callable[..., Any], explicit: Callable[[str], bool],
                      warn_unused: bool) -> Dict[str, Dict[str, Optional[str]]]:
    """Each plotted value's horizontal axis and series axis (one curve per point of it), or None.

    One value: `series` as before (by default its first other swept axis; "none": one curve).
    Several values (plan 43): one curve per point only when asked (`series`, saved or given),
    as before none by default, so a plot of several values stays one curve each. The first value
    takes `series`; each other value its own `series_of` entry, else `series` when it has that
    axis, else its own first other swept axis.
    """
    first = d.values[values[0]]
    swept = _swept(first)
    others = [a for a in first.axes if a != along_of[values[0]]]
    out: Dict[str, Dict[str, Optional[str]]] = {}
    series: Optional[str] = None
    if others:
        asked = spec.get("series") if explicit("series") else file_spec.get("series")
        if len(values) == 1 and asked != "none":
            # by default one curve per swept axis; a single-point axis is a fixed parameter
            default = next((a for a in others if a in swept), None)
            saved_x = file_spec.get("x")
            if explicit("x") and not explicit("series") and file_spec.get("series") == spec["x"]:
                # x chosen now is the saved series: they swap (the saved x becomes the series)
                series = saved_x if saved_x in others else default
            else:
                series = pick("series", lambda v: _pick(v, others, role="series"), default)
        elif len(values) > 1 and asked not in (None, "", "none"):
            series = pick("series", lambda v: _pick(v, others, role="series"), None)
    elif explicit("series") and spec["series"] != "none" and warn_unused:
        _warn(f"series={spec['series']!r} is ignored: '{first.name}' is 1-D", RenderWarning)
    out[values[0]] = {"along": along_of[values[0]], "series": series}
    own_given = spec.get("series_of") if explicit("series_of") else None
    own_saved = file_spec.get("series_of") if not explicit("series_of") else None
    for name in values[1:]:
        v = d.values[name]
        rest = [a for a in v.axes if a != along_of[name]]
        own = _own_series(d, name, rest, own_given, own_saved)
        if own is not False:
            s = own
        elif series is None:
            s = None
        elif series in rest:
            s = series
        else:
            s = next((a for a in rest if a in _swept(v)), None)
        out[name] = {"along": along_of[name], "series": s}
    if explicit("series_of") and len(values) == 1 and warn_unused:
        _warn("series_of is ignored: it says the series of the second and further values plotted", RenderWarning)
    return out


def _own_series(d, name: str, rest: List[str], given: Any, saved: Any) -> Any:
    """A value's own `series_of` entry: its series axis, None for "none" (one curve), or False for
    no entry. Given wrong it is refused; saved wrong (made for another plot), left out quietly."""
    for raw, typed in ((given, True), (saved, False)):
        if raw in (None, ""):
            continue
        if not isinstance(raw, dict):
            if typed:
                raise RenderError(f"series_of must be {{value: series axis or 'none'}}, not {raw!r}")
            continue
        if name not in raw:
            continue
        axis = raw[name]
        if axis == "none":
            return None
        if axis in rest:
            return axis
        if typed:
            raise RenderError(f"series_of: {axis!r} can't be the series of '{name}'; choose from {rest + ['none']}")
    return False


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
    """The right-hand Axes LBD drew beside `ax` (values of a second unit, or `right`; a bar chart's
    `secondary_yaxis`, a child of `ax`), or None."""
    return next((a for a in [*ax.figure.axes, *getattr(ax, "child_axes", [])]
                 if a is not ax and getattr(a, "_lbd_right_of", None) is ax), None)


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


# ---- the view's groups on the drawn plot (plan 28a §5, steps 3 to 5) ----------------------------


def _apply_lines(ax, model, drawn_lines, spec: Dict[str, Any]) -> None:
    """Each `lines` record on the curve it names (value, and position on the series axis);
    a record that matches no curve: not applied, a warning."""
    records = spec.get("lines") or []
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
            _warn(f"lines[{i}] ({rec['value']}{'' if rec.get('index') is None else ' at ' + str(rec['index'])}) "
                  "matches no curve of this plot; not applied", RenderWarning)
            continue
        for line in hits:
            try:
                line.set(**props)
            except (ValueError, TypeError, AttributeError) as e:
                raise RenderError(f"lines[{i}]: {e}") from None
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


def _apply_axes(ax, props: Dict[str, Any], where: str) -> None:
    """Step 3 of the order for one Axes (`axes` or `right_axes`, `where`): aspect with adjustable;
    ticks with their labels together; limits; the title and the labels; every other property. The
    scales are not set again: they were set when the artists were made (setting a scale puts
    matplotlib's own formatter back, without the unit prefix). Typed ticks may widen the range
    when no limits are set; limits, applied after them, win (D5)."""
    props = {k: v for k, v in props.items() if k not in ("xscale", "yscale")}
    if "aspect" in props or "adjustable" in props:
        ax.set_aspect(props.pop("aspect", ax.get_aspect()), adjustable=props.pop("adjustable", None))
    for axis in ("x", "y"):
        at, labels = props.pop(f"{axis}ticks", None), props.pop(f"{axis}ticklabels", None)
        if at is not None:
            target = ax.xaxis if axis == "x" else ax.yaxis
            target.set_ticks(at, labels=[mathsafe(t) for t in labels] if labels is not None else None)
            _set_minor_between(target, list(at))
    for axis in ("x", "y"):
        lim = props.pop(f"{axis}lim", None)
        if lim is not None:
            _set_limits(ax, axis, list(lim), f"{where}.{axis}lim")
            _ticks_outside(ax, axis, where)
    title = props.pop("title", None)
    if title:
        room = getattr(ax, "_lbd_title_room_pt", 0.0)     # captions above the plot (a matrix's Re / Im)
        ax.set_title(mathsafe(title), **({"pad": matplotlib.rcParams["axes.titlepad"] + room} if room else {}))
    for axis in ("x", "y"):
        text = props.pop(f"{axis}label", None)
        if text is not None:                             # typed: matplotlib's whole label, nothing added (D2)
            target = ax.xaxis if axis == "x" else ax.yaxis
            target.set_label_text(mathsafe(text))
            p = ticks.prefix_of(target)
            if p is not None:
                ticks.mark_prefix(target, p.factor, p.unit, None)
    if props:
        try:
            ax.set(**props)
        except (ValueError, TypeError, AttributeError) as e:
            raise RenderError(f"{where}: {e}") from None


def _ticks_outside(ax, axis: str, where: str) -> None:
    """Typed ticks outside typed limits aren't shown (the limits win, D5): a note, with the range in
    the numbers and unit the axis shows."""
    target = ax.xaxis if axis == "x" else ax.yaxis
    from matplotlib.ticker import FixedLocator

    locator = target.get_major_locator()
    if not isinstance(locator, FixedLocator):
        return
    lo, hi = sorted(ax.get_xlim() if axis == "x" else ax.get_ylim())
    at = list(locator.locs)
    outside = [x for x in at if not lo <= x <= hi]
    if outside:
        p = ticks.prefix_of(target)
        f, unit = (p.factor, p.unit) if p is not None else (1.0, "")
        shown = f"{lo * f:.6g} … {hi * f:.6g}" + (f" {unit}" if unit else "")
        _warn(f"{where}.{axis}ticks: {len(outside)} of {len(at)} typed ticks are outside {where}.{axis}lim (the range "
              f"shown: {shown}), so they aren't shown", RenderWarning)


LIMIT_MOST = 1e200     # beyond it matplotlib's tick labels overflow (plan 23, F-214)


def _set_limits(ax, axis: str, typed: List[Optional[float]], key: str) -> None:
    """A typed limit (`key`: axes.xlim, right_axes.ylim …) on the plot, or a RenderError naming the
    setting (plan 23, F-214, F-215): a log axis shows numbers above 0 only; a limit larger than
    LIMIT_MOST can't be labelled; matplotlib's own refusals (from ≥ to on a log axis once the
    automatic end is placed) say which limit."""
    log = (ax.get_xscale() if axis == "x" else ax.get_yscale()) == "log"
    if log and any(v is not None and v <= 0 for v in typed):
        raise RenderError(f"{key}: a log axis shows only numbers above 0, not {typed}; change the limit, "
                          "or use a linear scale")
    if any(v is not None and abs(v) > LIMIT_MOST for v in typed):
        raise RenderError(f"{key}: {typed} is beyond what an axis can label (at most {LIMIT_MOST:g}); "
                          "change the limit")
    try:
        (ax.set_xlim if axis == "x" else ax.set_ylim)(*typed)
    except ValueError as e:
        raise RenderError(f"{key} {typed}: {e}; change the limit") from None


def _bound_minor_ticks(fig) -> None:
    """Every axis of the figure with ticks at chosen positions (typed ticks, or a call such as
    `set_major_locator`) and matplotlib's automatic minor ticks gets the minor ticks of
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

    ticks_ = sorted(set(float(x) for x in at))
    if len(ticks_) < 2:
        return []
    steps = np.diff(ticks_)
    step = float(steps[0])
    if not np.allclose(steps, step, rtol=1e-6, atol=0):
        return []
    ndivs = mpl.rcParams["xtick.minor.ndivs" if axis_name == "x" else "ytick.minor.ndivs"]
    if ndivs == "auto":
        mantissa = 10 ** (np.log10(step) % 1)
        ndivs = 5 if np.isclose(mantissa, [1, 2.5, 5, 10]).any() else 4
    ndivs = max(int(ndivs), 1)
    return [ticks_[0] + step * k / ndivs for k in range(1, ndivs * (len(ticks_) - 1)) if k % ndivs]


def _plain_units(axes: Sequence[Any]) -> None:
    """Step 5's label rule: an axis whose formatter is no longer LBD's (a call's
    `set_major_formatter`, typed tick labels) writes the file's numbers, so its automatic label
    shows the stored unit, without a prefix; a typed label stays as typed."""
    for ax in axes:
        for axis in ticks._prefixed_axes(ax):
            p = ticks.prefix_of(axis)
            if p is not None and p.plain_label is not None and not ticks.shows_prefix(axis):
                axis.set_label_text(p.plain_label)


def _call_name(item: Dict[str, Any]) -> str:
    return item.get("method") or item.get("patch") or "?"


def _auto_prefix(q: QuantityStyle, unit: str, auto: bool) -> bool:
    """Whether _unit_scale picks this axis' unit prefix automatically (so it may change)."""
    return auto and q.prefix is None and unit in AUTO_UNITS


# Curves of named points past the style's colours (plan 43): the colours again, with these line styles in turn
NAMED_DASHES = ["-", "--", ":", "-."]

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


# The places beside the plot (plan 28a, D4): matplotlib's figure legend's own `loc` values (in the
# style's `kwargs.legend.loc`), and the corner that faces the plot when a position is given. A
# figure legend with constrained layout goes beyond everything at that side (a right-hand axis, a
# colour bar, the title) and the plot area gets smaller to make room.
LEGEND_OUTSIDE_PLACES = {
    "outside right upper": "upper left",
    "outside upper center": "lower left",
}
LEGEND_TOP_COLUMNS = 4         # at most this many entries side by side in a legend above the plot
# Without constrained layout (a figure that isn't LBD's own), a legend beside the plot is an Axes
# legend at these points (parts of the plot area): it may then cover a right-hand axis or a title.
LEGEND_OUTSIDE_ANCHORS = {"outside right upper": (1.02, 1.0), "outside upper center": (0.0, 1.02)}


def legend_place(style: Style, entries: int, constrained: bool = True) -> Tuple[str, Dict[str, Any]]:
    """Where the style's legend goes: ("axes" or "figure", the legend's keywords).

    Inside the plot: an Axes legend with the style's `kwargs.legend`, its place the rcParam
    `legend.loc`; with `bbox_to_anchor` (a position, the Figure page's drag) the legend's `loc`
    corner at that point of the plot area, and "best", which has no corner, as the upper-right
    one. Beside the plot (`kwargs.legend.loc` "outside right upper" / "outside upper center"):
    a figure legend beyond everything (constrained layout makes room); with a position, or
    without constrained layout, an Axes legend whose corner facing the plot is at that point.
    A legend above the plot without `ncols` gets LBD's automatic columns. `kwargs.legend.loc`
    null (a style over one with a place beside the plot) is the Axes legend at `legend.loc`.
    """
    kw = style.kw("legend")
    loc = kw.pop("loc", None)
    anchor = kw.pop("bbox_to_anchor", None)
    if loc in LEGEND_OUTSIDE_PLACES:
        if loc == "outside upper center" and "ncols" not in kw:
            kw["ncols"] = min(entries, LEGEND_TOP_COLUMNS)
        if anchor is None and constrained:
            return "figure", {"loc": loc, **kw}
        anchor = anchor if anchor is not None else LEGEND_OUTSIDE_ANCHORS[loc]
        return "axes", {"loc": LEGEND_OUTSIDE_PLACES[loc], "bbox_to_anchor": tuple(anchor), **kw}
    if anchor is None:
        return "axes", kw
    inside = style.rc("legend.loc")
    return "axes", {"loc": "upper right" if inside == "best" else inside, "bbox_to_anchor": tuple(anchor), **kw}


def legend_corner(style: Style) -> str:
    """The legend's corner a position (`kwargs.legend.bbox_to_anchor`) puts on its point."""
    loc = style.kw("legend").get("loc")
    if loc in LEGEND_OUTSIDE_PLACES:
        return LEGEND_OUTSIDE_PLACES[loc]
    inside = style.rc("legend.loc")
    return "upper right" if inside == "best" else inside if isinstance(inside, str) else "center"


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


def _legend(ax, style: Style) -> None:
    """The legend of the labelled entries (curves, and calls with a label), when the style's
    `lbd.legend.show` wants one for that many (LegendChoices.shown_for), where `legend_place` says."""
    _remove_standard_legend(ax)                        # made again: never two
    handles, labels = ax.get_legend_handles_labels()
    right = right_axis(ax)
    if right is not None:                              # one legend for both sides (20.1)
        h, lab = right.get_legend_handles_labels()
        handles, labels = handles + h, labels + lab
    # curves of named points (an axis with elements) are told apart only by the legend: shown however
    # many there are, unless the style says never (plan 43; a colour bar would show their numbers)
    named = getattr(ax, "_lbd_named_curves", False) and style.lbd.legend.show != "off"
    if style.lbd.legend.shown_for(len(handles)) or (named and handles):
        from matplotlib.layout_engine import ConstrainedLayoutEngine

        fig = ax.figure
        engine = fig.get_layout_engine() if fig is not None else None
        constrained = isinstance(engine, ConstrainedLayoutEngine)
        on, keywords = legend_place(style, len(handles), constrained)
        if named and fig is not None:                    # however many: two long names squeezed the plot too
            fitted = _names_that_fit(fig, labels, keywords, getattr(ax, "_lbd_legend_room", LEGEND_ROOM))
            if fitted is None:
                if not hasattr(ax, "_lbd_legend_room"):
                    _warn(f"the {len(handles)} names of the curves don't fit in this figure, so its legend is left out: "
                          "make the figure larger, or show fewer curves", RenderWarning)
                return
            labels, keywords = fitted[0], {**keywords, **fitted[1]}
        legend = (fig if on == "figure" else ax).legend(handles, labels, **keywords)
        if on == "figure" and keywords["loc"] == "outside upper center" and "ncols" not in style.kw("legend"):
            legend = _fit_width(fig, legend, handles, labels, keywords)
        at_best = keywords.get("loc", style.rc("legend.loc")) == "best"
        if on == "axes" and at_best and "bbox_to_anchor" not in keywords and not keywords.get(
                "frameon", style.rc("legend.frameon")):
            _background_where_crowded(legend, ax)
        legend._lbd_standard = True                    # made by this rule: build_figure makes it again (20a §12)
        readable_dots(legend)


LEGEND_ROOM = (0.78, 0.78)       # of the figure's width and height: about its plot area


def _names_that_fit(fig, labels: List[str], keywords: Dict[str, Any], part: Tuple[float, float] = LEGEND_ROOM
                    ) -> Optional[Tuple[List[str], Dict[str, Any]]]:
    """The names of a legend of named curves so that it fits in `part` of the figure's
    width and height, and the legend's keywords for it: as they are; many of them up to a fifth smaller;
    long ones without their axis' label ("Z0, Model = a" → "Z0, a"), else ended with "…". None when
    they are too many for its height (plan 45: 18 names left no room for the plot)."""
    normal = FontProperties(size=keywords.get("fontsize", matplotlib.rcParams["legend.fontsize"])).get_size_in_points()
    spacing = keywords.get("labelspacing", matplotlib.rcParams["legend.labelspacing"])
    columns = max(1, int(keywords.get("ncols", 1)))
    rows = math.ceil(len(labels) / columns)
    size = min(normal, part[1] * fig.get_figheight() * 72 / (rows * (1.0 + spacing) + 0.8))
    if size < 0.8 * normal:
        return None
    smaller = {"fontsize": size} if size < normal else {}
    room = part[0] * fig.get_figwidth() * 72 / columns - size * (
        matplotlib.rcParams["legend.handlelength"] + matplotlib.rcParams["legend.handletextpad"] + 1.8)
    if max(text_width(t, size) for t in labels) <= room:
        return list(labels), smaller
    short = [re.sub(r"(^|, )[^,=]+ = ", r"\1", t) for t in labels]
    return [_shortened(t, size, room) for t in short], smaller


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
        _warn(f"{_where(d)}saved view: {e}; ignored", RenderWarning, cause=YOUR_FILE, rule="1.5")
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


NAMES_SLANT = 40           # degrees: names under a horizontal axis that don't fit beside each other


def names_fit(pos: Sequence[float], widths: Sequence[float], line: float, room: float,
              span: Optional[float] = None) -> Tuple[bool, int]:
    """How names stand under a horizontal axis `room` long (widths, `line` height and `room` in one
    unit): (slanted, every how many one is drawn). Level when each fits beside the next; else
    slanted; and where even slanted names would touch, only every k-th (plan 45: 8 long names lay
    over each other). `span`: the axis' length in the positions' unit (default: first to last)."""
    p = np.sort(np.asarray(pos, dtype=float))
    if len(p) < 2 or not np.all(np.isfinite(p)) or room <= 0:
        return False, 1
    gap = float(np.min(np.diff(p))) / (span or float(p[-1] - p[0]) or 1.0) * room
    if gap <= 0 or max(widths) + 0.6 * line <= gap:
        return False, 1
    return True, max(1, math.ceil(1.15 * line / math.sin(math.radians(NAMES_SLANT)) / gap))


def _element_axis(axis, ticks: Optional[Tuple[np.ndarray, List[str]]], spec: Optional[Dict[str, Any]] = None) -> None:
    """An axis with elements: its texts at their positions, no minor ticks between them. Under a
    horizontal axis they are slanted when they don't fit beside each other (`names_fit`; not
    where the view gives its own ticks)."""
    if ticks is None:
        return
    from matplotlib.ticker import NullLocator

    axis._lbd_names = ticks                              # whole, for a layout made again (LBD Viewer's Explore)
    pos, names = ticks
    looks: Dict[str, Any] = {"rotation": 0, "ha": "center"} if axis.axis_name == "x" else {}
    fig = axis.axes.figure
    own = (spec or {}).get("axes") or {}
    if axis.axis_name == "x" and fig is not None and own.get("xticks") is None and own.get("xticklabels") is None:
        size = FontProperties(size=matplotlib.rcParams["xtick.labelsize"]).get_size_in_points()
        # the plot area isn't laid out yet: about 0.8 of the figure for the only plot, else its own part
        part = 0.8 if len(fig.axes) == 1 else axis.axes.get_position().width
        slanted, step = names_fit(pos, [text_width(t, size) for t in names], size, part * fig.get_figwidth() * 72)
        if slanted:
            # at most 0.3 of the figure's height under the plot: longer ones end with "…", whole in a taller figure
            longest = 0.3 * fig.get_figheight() * 72 / math.sin(math.radians(NAMES_SLANT))
            pos, names = pos[::step], [_shortened(t, size, longest) for t in names[::step]]
            looks = {"rotation": NAMES_SLANT, "ha": "right", "rotation_mode": "anchor"}
    axis.set_ticks(pos, names, **looks)
    axis.set_minor_locator(NullLocator())


def _shortened(text: str, size: float, room: float) -> str:
    """The text, or its start with "…", at most `room` points wide."""
    if text_width(text, size) <= room:
        return text
    n = len(text) - 1
    while n > 1 and text_width(text[:n].rstrip() + "…", size) > room:
        n -= 1
    return text[:n].rstrip() + "…"


def text_width(text: str, size: float) -> float:
    """A tick label's width in points at this font size, without a renderer."""
    from matplotlib.textpath import text_to_path

    try:
        return float(text_to_path.get_text_width_height_descent(text, FontProperties(size=size), ismath=False)[0])
    except (RuntimeError, ValueError):                    # a font without outlines: a usual width
        return 0.55 * size * len(text)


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
            _warn(f"{_where(d)}saved view: {e}; using the first point", RenderWarning, cause=YOUR_FILE, rule="1.5")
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
    """An empty list or object: no setting given (e.g. calls=[])."""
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


_unwrap = value_forms._unwrap


def whole_numbers(v: "lbd.Value", mode: str) -> Optional[np.ndarray]:
    """A value's numbers as shown in a complex mode, over all of it (every slider position), flat;
    None when its data isn't held whole (read by part: reading it all would cost too much). Used
    to choose one unit prefix and one range for every slider position (16.49)."""
    if not isinstance(v.data, np.ndarray):
        return None
    with warnings.catch_warnings(), lbd.io._quiet():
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
    """Turn data into what is plotted for a complex mode (a value form, lbd.plot.value_forms):
    (numbers, label, unit).

    Real data is returned unchanged for every mode (see resolve_spec, which warns). The unwrapped
    phases remove the 2π jumps along `axis`, the direction of the plot's x (the traces).
    """
    if mode not in COMPLEX_MODES:
        raise RenderError(f"unknown complex mode {mode!r}; use one of {COMPLEX_MODES}")
    if not np.iscomplexobj(arr):
        return (arr.astype(float, copy=False) if arr.dtype.kind in "biu" else arr), label, unit
    if mode == "db" and np.any(np.abs(arr) == 0):
        _warn(f"'{label}' has zeros; their dB value (-inf) is not drawn", RenderWarning)
    return value_forms.apply(arr, label, unit, mode, axis)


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
    return Figure(figsize=style.figsize, layout="constrained")


def build_figure(d: "lbd.Dataset", spec: Dict[str, Any], style: Style,
                 fig: Optional[Figure] = None, ax=None):
    """Draw a resolved spec. Call inside `matplotlib.rc_context(style.to_rcparams())`.

    `d` must have the data of the plotted values loaded (and of `x`/`color` if they are values).
    The view is applied in LBD's order (plan 28a §5), never the JSON's key order:

    2. LBD draws: the scales (`axes.xscale` …) and the colours (`mappable`) are set once, when the
       artists are made; the colour bar after the norm; the automatic labels; LBD's ticks; last,
       the unit prefix on the tick labels (where the settings give no formatter); the type's
       options declared by others (`lbd.<kind>.plugins`) right after it draws, the axis formats
       (`lbd.<kind>.axis_formats`) after the prefix;
    3. `axes`, then `right_axes`: aspect, ticks with their labels, limits, title and labels, the
       other properties;
    4. `lines`, then the right-hand axis' colour (it takes a line's colour from `lines`); then the
       drawing additions (`drawings`), in list order;
    5. the calls on the axes, axis, right axes and colour bar, in list order; an axis whose
       formatter is no longer LBD's shows its automatic label with the stored unit;
    6. the legend (LBD's automatic rule), from every labelled artist;
    7. the calls on the legend.

    Returns (figure, axes).
    """
    d = flat(d)
    if ax is None:
        fig = fig or new_figure(style)
    else:
        fig = ax.figure
    kind = kinds.KINDS[spec["kind"]]
    # -- plan 30 (0b2): the view's `steps` (a plugin's operations) change the data and the model; curves may
    #    become a map or a map one curve, drawn by that type (lbd.plot.operations.prepared) --------
    from . import operations as view_operations
    kind, d, model = view_operations.prepared(kind, d, spec, style)
    # -- end of plan 30 (0b2) ---------------------------------------------------------------------
    if ax is None:
        fig._lbd_model = model                            # what shown_axes reads (the Figure page)
        ax = kind.make_axes(fig, model)
    calls = [{**c, "_index": i} for i, c in enumerate(spec.get("calls") or [])]
    # 2. LBD draws (without the calls): scales, norms, colour bar, automatic labels; then its ticks
    #    (plan 28 item 16) and the unit prefix on the tick labels (D1)
    before = list(fig.axes)
    drawn = kind.draw(fig, ax, model, d, {**spec, "calls": []}, style)
    _draw_plot_options(fig, ax, model, d, spec, style, kind.name)       # options declared by others (0f)
    drawn_axes = ticks.lbd_axes(fig, ax, before)
    ticks.use_lbd_ticks(drawn_axes)
    ticks.use_prefixes(drawn_axes)
    _use_axis_formats(fig, ax, drawn_axes, spec, kind.name)              # then the axes' Labels (0f)
    _quick_dense_points(ax)
    for a in ax.artists:                                  # numbers that don't fit: a note in a figure (F-1421)
        if hasattr(a, "say") and hasattr(a, "fit"):
            a.say = True
    apply_axis_text(ax, style)
    # 3. axes, then right_axes
    rax = right_axis(ax)
    if spec.get("axes"):
        for panel in kind.panels(ax, model):            # (3D bars of Re and Im: both panels)
            _apply_axes(panel, spec["axes"], "axes")
    if spec.get("right_axes"):
        if rax is None:
            _warn("right_axes isn't used: this plot has no right-hand axis", RenderWarning)   # (pageWords.ts says it in the page's words)
        else:
            _apply_axes(rax, spec["right_axes"], "right_axes")
    # 4. lines, then the right-hand axis' look and colour
    if "lines" in kind.applies and isinstance(drawn, list):
        _apply_lines(ax, model, drawn, spec)
        if fig is not None:                                # the curves as drawn: the Figure page's Curves rows
            fig._lbd_curves = _drawn_curves(model, drawn)
    _right_look(ax, style)
    # 4b. the drawing additions (lbd.plot.additions), in list order
    labelled = additions.draw(fig, ax, model, d, spec, style)
    # 5. the calls on the axes, axis, right axes, colour bar, in list order; then the label rule
    _calls(fig, ax, d, [c for c in calls if c.get("on", "axes") != "legend"])
    _bound_minor_ticks(fig)                              # also after a call's set_major_locator (F-204)
    _plain_units(drawn_axes)
    # 6. the legend, made from every labelled artist (also the calls' own: an axvline with a label)
    #    and from the curves as they look now: on the axes, or beside the plot on the figure (F-1202);
    #    a plot type with a legend of its own (bars: above them) makes it here the same way
    if kind.legend is not None:
        kind.legend(fig, ax, model, style)
    else:
        legend = _standard_legend(fig, ax) or ax.get_legend()
        if legend is not None and getattr(legend, "_lbd_standard", False):
            legend.remove()
            _legend(ax, style)
        elif legend is None and (labelled or any((c.get("kwargs") or {}).get("label") for c in calls)):
            _legend(ax, style)
    if kind.after_view is not None:                       # what needs the final limits (a scatter's sides)
        kind.after_view(fig, ax, model, spec, style)
    # 7. the calls on the legend
    _calls(fig, ax, d, [c for c in calls if c.get("on", "axes") == "legend"])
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
    horizontal axis in the corner they share, and a call's text that runs off the figure
    (those texts take no room in the layout, so a long one can't squeeze the plot) is noted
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
                _warn(f"calls[{i}] ({name}): its text runs off the figure, so it is cut off there: shorten it, "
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
        # matplotlib's math parser (pyparsing, with a shared cache) is not safe in two threads at
        # once: a check beside a drawing refused valid math (seen on Linux); one at a time, as drawing
        with RENDER_LOCK:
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
    saved view's title, a call's text) is shown as typed, with a note, instead of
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
    """The right-hand axis (20.1): its ticks like the y axis' (`ytick.*`), the left axes' right
    side left to it, and with `lbd.right_axis.match_color` and one curve on it its axis line,
    ticks and label in that curve's colour."""
    rax = right_axis(ax)
    if rax is None or getattr(rax, "_lbd_own_look", False):     # (a bar chart's: its own look, bars.draw)
        return
    ax.tick_params(axis="y", which="both", right=False, labelright=False)
    ax.spines["right"].set_visible(False)
    for side in ("left", "top", "bottom"):
        rax.spines[side].set_visible(False)
    _pin_ticks(rax, "y", style, left=False, labelleft=False, right=True, labelright=True)
    lines = rax.get_lines()
    if style.lbd.right_axis.match_color and len(lines) == 1:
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


def _calls(fig, ax, d, items: List[Dict[str, Any]]) -> None:
    """Run the view's calls on their targets, in order. Their numbers are the file's numbers
    (D1): an `axvline(7e9)` is at 7 GHz whatever prefix the axis shows."""
    if not items:
        return
    saved = getattr(d, "matplotlib", None)
    for item in items:
        i = item.get("_index", 0)
        before = set(ax.patches) | set(ax.collections) | set(ax.lines)
        texts_before = set(ax.texts)
        _call_one(fig, ax, item, i, saved)
        for t in ax.texts:                                # a long text doesn't squeeze the plot (F-1226)
            if t not in texts_before:
                t.set_in_layout(False)
                if fig is not None:
                    fig.__dict__.setdefault("_lbd_call_texts", []).append((i, _call_name(item), t))
        flat_ = [a for a in (set(ax.patches) | set(ax.collections) | set(ax.lines)) - before
                 if not hasattr(a, "do_3d_projection")]
        if ax.name == "3d" and flat_:                    # matplotlib fails on them, or draws them flat (F-214)
            for a in flat_:
                a.remove()
            raise RenderError(f"calls[{i}] ({_call_name(item)}): a flat shape ({type(flat_[0]).__name__}) can't be "
                              "drawn on 3D bars; on them use annotate with xycoords \"axes fraction\"")


def _call_one(fig, ax, item: Dict[str, Any], i: int, saved: Optional[str]) -> None:
    """One call on its target (see _calls)."""
    name = _call_name(item)
    where = f"calls[{i}]"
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


def _pin_ticks(ax, name: Optional[str], style: Style, **sides: Any) -> None:
    """Pin the style's tick settings (`xtick.*` / `ytick.*`) on an Axes' axis `name` (None: both
    axes, with the y axis' settings: a colour bar)."""
    rc = style.rc
    t = f"{name or 'y'}tick"
    common = dict(direction=rc(f"{t}.direction"), color=rc(f"{t}.color"), labelfontfamily=rc("font.family")[0],
                  **sides)
    where = {"axis": name} if name else {}
    ax.tick_params(which="major", length=rc(f"{t}.major.size"), width=rc(f"{t}.major.width"),
                   labelsize=rc(f"{t}.labelsize"), **where, **common)
    ax.tick_params(which="minor", length=rc(f"{t}.minor.size"), width=rc(f"{t}.minor.width"), **where, **common)


def apply_axis_text(ax, style: Style) -> None:
    """The tick settings pinned on the Axes.

    matplotlib creates tick marks lazily while drawing and gives new ticks the *current*
    rcParams. Pinning them with tick_params keeps a figure identical when it is saved later
    outside the style (e.g. a plain fig.savefig after lp.plot)."""
    rc = style.rc
    _pin_ticks(ax, "x", style, top=rc("xtick.top"), bottom=rc("xtick.bottom"))
    _pin_ticks(ax, "y", style, right=rc("ytick.right"), left=rc("ytick.left"))


# matplotlib's own place for a colour bar (fig.colorbar's defaults), when the style gives none
COLORBAR_FRACTION, COLORBAR_PAD = 0.15, 0.05
# The colour bar's arguments about its own place: with `cax=` (a colour bar beside equal cells)
# LBD places it, from `fraction` and `pad` only
COLORBAR_PLACE = ("fraction", "pad", "shrink", "aspect", "anchor", "panchor", "location", "orientation")


def call_kwargs(spec: Optional[Dict[str, Any]], style: Style, call: str) -> Dict[str, Any]:
    """The arguments of LBD's call `call`: the style's `kwargs.<call>` with the view's over them."""
    own = dict(((spec or {}).get("kwargs") or {}).get(call) or {})
    base = style.kw(call) if call in _style_calls() else {}
    return {**base, **own}


@functools.lru_cache(maxsize=1)
def _style_calls() -> frozenset:
    from .style import CALLS

    return frozenset(CALLS)


def _colorbar(fig, mappable, ax, style: Style, label: str, beside: bool = False,
              spec: Optional[Dict[str, Any]] = None, prefix: Optional[Tuple[float, str, str]] = None):
    """The colour bar, when the style shows one (`lbd.colorbar.visible`), made after the norm, with
    the style's `kwargs.colorbar` and the view's over them. Its label: the view's
    `kwargs.colorbar.label` as typed, else `label` (automatic). `prefix`: (factor, unit shown, the
    automatic label with the stored unit) of the colours' unit prefix (D1). `beside`: as tall as
    the axes box, for axes with equal cells (the layout doesn't know about those): placed by LBD
    from `fraction` and `pad`."""
    if not style.lbd.colorbar.visible:
        return None
    kw = call_kwargs(spec, style, "colorbar")
    typed = kw.pop("label", None)
    fraction, pad = kw.get("fraction", COLORBAR_FRACTION), kw.get("pad", COLORBAR_PAD)
    text = mathsafe(typed) if typed is not None else label
    try:
        if beside:
            unused = [k for k in kw if k in COLORBAR_PLACE and k not in ("fraction", "pad")]
            if unused:                                   # (matplotlib ignores them with cax=, without a word)
                _warn(f"kwargs.colorbar: {', '.join(unused)} {'is' if len(unused) == 1 else 'are'} not used here: LBD "
                      "places this colour bar beside the plot's equal cells itself, from fraction and pad only",
                      RenderWarning)
            cax = ax.inset_axes([1 + pad, 0, fraction, 1])
            cb = fig.colorbar(mappable, cax=cax, label=text, **{k: v for k, v in kw.items() if k not in COLORBAR_PLACE})
        else:
            cb = fig.colorbar(mappable, ax=ax, label=text, **{**kw, "fraction": fraction, "pad": pad})
    except (ValueError, TypeError) as e:
        raise RenderError(f"kwargs.colorbar: {e}") from None
    if prefix is not None:
        factor, unit, plain = prefix
        ticks.mark_prefix(cb.long_axis, factor, unit, None if typed is not None else plain)
    if kw.get("ticks") is not None and cb.long_axis.get_scale() != "log":
        cb.set_ticks(_minor_between(list(kw["ticks"]), cb.long_axis.axis_name), minor=True)   # F-204
    _pin_ticks(cb.ax, None, style)                       # like the plot's (see apply_axis_text)
    return cb


def _axis_quantity(style: Style, d, name: str) -> QuantityStyle:
    a = d.axes[name] if name in d.axes else d.values[name]
    return find_quantity(style, name, a.label, None)


def view_scale(spec: Dict[str, Any], group: str, prop: str) -> Optional[str]:
    """A scale the view gives (`axes.xscale`, `right_axes.yscale` …), or None: automatic."""
    return ((spec.get(group) or {}).get(prop)) or None


@dataclass
class CurveModel:
    """A curve plot worked out from the full data (prepare_curves): what draw_curves draws.

    The numbers are the file's (as stored, after the complex mode: D1); `prefix` holds, per axis
    (x, y, right), the unit prefix the tick labels show (numbers shown per file number), so a
    reduced copy of the lines (lbd.plot.reduce, for the Explore view) is drawn with the same
    labels, prefixes and scales.
    """

    xs: List[np.ndarray]                                # each line's x (one shared array when x is an axis)
    lines: List[Tuple[np.ndarray, str]]                 # (y, legend label)
    colors: Optional[np.ndarray]                        # per line (many series), or None: the colour cycle
    # drawn numbers per stored number: 1 here (the file's numbers are drawn, D1); an operated copy
    # (LBD Viewer's Explore) may draw others
    xf: float
    yf: float
    x_label: str
    y_label: str
    x_scale: str
    y_scale: str
    ylim: Optional[Tuple[Optional[float], Optional[float]]]
    series_bar: Optional[Tuple[ScalarMappable, str]]    # many series: a colour bar instead of a legend
    x_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # an axis with elements: its texts as ticks
    y_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # a value with categories: its names (19.6)
    whole: Optional[Tuple[float, float]] = None        # the values' range at every slider position
    ids: Optional[List[Tuple[str, Optional[int]]]] = None   # each line: (value, its position on the series axis)
    not_chosen: Set[int] = field(default_factory=set)   # positions on the series axis left out by `select`
    # the right-hand axis (20.1): {"lines": indices of its lines, "yf", "label", "scale", "ylim"}.
    # None: one vertical axis (and always in Explore, `two_axes`).
    right: Optional[Dict[str, Any]] = None
    # each axis' unit as shown (with its prefix) and a quantity's fixed range there (file's
    # numbers), for the Figure page's limits (shown_axes)
    units: Dict[str, str] = field(default_factory=dict)
    fixed: Dict[str, Tuple[Optional[float], Optional[float]]] = field(default_factory=dict)
    # per axis (x, y, right): the numbers shown per file number (the unit prefix, D1), and the
    # automatic label with the stored unit (shown when a call gives the axis another formatter)
    prefix: Dict[str, float] = field(default_factory=dict)
    plain: Dict[str, str] = field(default_factory=dict)
    # one curve per named point (an axis with elements, plan 43): always a legend; past the style's
    # colours, each curve's line style (`dashes`, per line), so every curve differs from the others
    named: bool = False
    dashes: Optional[List[str]] = None


@dataclass
class MapModel:
    """A heat map worked out from the full data (prepare_map): what draw_map draws, in the file's
    numbers (D1), with the unit prefixes of its axes and colour bar in `prefix`."""

    x: np.ndarray                                       # cell centres
    y: np.ndarray
    z: np.ndarray                                       # rows = y, columns = x
    xf: float                                           # drawn numbers per stored number: 1 (D1)
    yf: float
    zf: float
    norm: mcolors.Normalize
    cmap: str
    x_label: str
    y_label: str
    z_label: str
    x_scale: str
    y_scale: str
    x_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # an axis with elements: its texts as ticks
    y_ticks: Optional[Tuple[np.ndarray, List[str]]] = None
    z_ticks: Optional[Tuple[np.ndarray, List[str]]] = None   # a value with categories: its names (19.6)
    units: Dict[str, str] = field(default_factory=dict)     # as CurveModel's
    fixed: Dict[str, Tuple[Optional[float], Optional[float]]] = field(default_factory=dict)
    prefix: Dict[str, float] = field(default_factory=dict)  # as CurveModel's (x, y, color)
    plain: Dict[str, str] = field(default_factory=dict)
    alpha: Optional[float] = None                       # the view's mappable.alpha


def _prefixed(values, unit: str, q: QuantityStyle, auto: bool, text: str, style: Style) -> Tuple[float, str, str, str]:
    """(numbers shown per file number, the unit shown, the automatic label, the same label with the
    stored unit) of one axis or colour scale: the quantity's fixed prefix, else automatic (D1)."""
    factor, shown = _unit_scale(values, unit, q, auto)
    fmt = style.lbd.labels.unit_format
    return factor, shown, axis_label(text, shown, fmt), axis_label(text, unit, fmt)


def prepare_curves(d, spec, style: Style, big: Optional[Any] = None, whole_span: bool = False,
                   two_axes: bool = False) -> CurveModel:
    """`big`: stands for the curves when they are too big to read whole (LBD Viewer's
    summaries.BigCurves, one value): `big.trace(j)` for each line, `big.range()` their lowest and
    highest number; the model's lines are then read part by part. `whole_span`: the vertical unit
    prefix is chosen from the values' numbers at every slider position, not only the ones shown,
    so it stays the same while a slider moves (Explore, 16.49); the model's `whole` then holds
    their range. `two_axes`: a second unit gets its own right-hand axis (Explore), so there is no
    note that the axis shows no unit."""
    d = for_kind(d, "curve")
    auto = style.lbd.labels.auto_prefix
    # x is an axis (shared by every curve) or a value (its own x for each curve, see resolve_spec)
    x_is_value = spec["x"] in d.values
    along = spec.get("along", spec["x"])
    keep = [along] + ([spec["series"]] if spec.get("series") else [])
    xa = d.values[spec["x"]] if x_is_value else d.axes[spec["x"]]
    x_raw = np.asarray(_take(xa, keep, spec["index"]) if x_is_value else xa.data, dtype=float)
    xq = _axis_quantity(style, d, spec["x"])
    xp, xunit, x_label, x_plain = _prefixed(x_raw, xa.unit, xq, auto, xa.label, style)
    lines: List[Tuple[np.ndarray, str]] = []
    line_x: List[np.ndarray] = []
    ids: List[Tuple[str, Optional[int]]] = []
    labels, units = [], []
    quantity: Optional[QuantityStyle] = None
    series_colors = None
    series_dashes = None
    series_mappable = None
    named = False
    not_chosen: Set[int] = set()                         # positions of the series axis `select` leaves out
    several = len(spec["values"]) > 1
    many_numbered = False                                 # a colour map by position along a numbered series
    places: List[int] = []                                # each line's place among all curves, chosen or not
    placed = 0
    for name in spec["values"]:
        v = d.values[name]
        # this value's own horizontal and series axes (plan 43: another axis of the same unit)
        v_along, v_series = curve_axes(spec, name)
        v_keep = [v_along] + ([v_series] if v_series else [])
        v_x = x_raw if v_along == along else np.asarray(d.axes[v_along].data, dtype=float)
        if big is None:
            arr = _take(v, v_keep, spec["index"])
            arr, label, unit = apply_complex(arr, v.label, v.unit, spec["complex"])
        else:
            _, label, unit = apply_complex(np.ones(1, dtype=v.dtype), v.label, v.unit, spec["complex"])
            arr = None
        labels.append(label)
        units.append(unit)
        if quantity is None:  # the first value's fixed scale sets the vertical axis
            quantity = find_quantity(style, name, v.label, spec["complex"] if np.iscomplexobj(v.data) else None)
        if v_series:
            sa = d.axes[v_series]
            n = arr.shape[1] if big is None else big.traces
            # the curves chosen (`select`, plan 28 item 21), else every one
            drawn = (spec.get("select") or {}).get(v_series, range(n))
            if v_series == spec.get("series"):
                not_chosen = set(range(n)) - set(drawn)
            v_named = getattr(sa, "elements", None) is not None and getattr(sa, "point_of", None) is None
            named = named or v_named
            if not several and v_named and n > len(style.colors):
                # named points: the style's colours in turn, then again with the next line style;
                # a colour map would make neighbours look alike, and its bar shows numbers (plan 43)
                cycle = list(style.colors)
                series_colors = [cycle[j % len(cycle)] for j in drawn]
                series_dashes = [NAMED_DASHES[(j // len(cycle)) % len(NAMED_DASHES)] for j in drawn]
            elif n > len(style.colors) and not v_named:
                # each curve in the colour the colour bar gives its number, whichever curves are chosen;
                # several values: each value's curves in a line style of their own (plan 43)
                cmap = matplotlib.colormaps[style.rc("image.cmap")]
                numbers = np.asarray(sa.data, dtype=float)
                ends = numbers[np.isfinite(numbers)] if np.isfinite(numbers).any() else np.zeros(1)
                norm = mcolors.Normalize(float(ends.min()), float(ends.max()))
                own = list(cmap(norm(numbers))[list(drawn)])
                series_colors = own if not several else [*(series_colors or []), *own]
                if several:
                    k = spec["values"].index(name)
                    series_dashes = [*(series_dashes or []), *[NAMED_DASHES[k % len(NAMED_DASHES)]] * len(own)]
                if series_mappable is None:
                    series_mappable = (ScalarMappable(norm=norm, cmap=cmap), sa)
                many_numbered = True
            for j in drawn:
                legend = (f"point {j} of each step" if v_series in getattr(d, "_in_step", {})   # 16.41
                          else _legend_label(sa, sa.data[j], j))
                if several:                               # whose curve: "Z0, Model = Chang (Nb)"
                    legend = f"{mathsafe(label)}, {legend}"
                lines.append((arr[:, j] if big is None else big.trace(j), legend))
                line_x.append(v_x[:, j] if x_is_value else v_x)
                ids.append((name, j))
            if not several and series_colors is None and len(drawn) < n:
                # some of the curves chosen: each keeps the colour it has among all of them (plan 45)
                series_colors = [style.colors[j % len(style.colors)] for j in drawn]
            places += [placed + j for j in drawn]
            placed += n
        else:
            lines.append((arr if big is None else big.trace(0), label))
            line_x.append(v_x)
            ids.append((name, None))
            places.append(placed)
            placed += 1
    if several and many_numbered and len(series_colors or []) != len(lines):
        # some values with a colour map, others not: every curve in turn instead (one rule for all)
        many_numbered, series_mappable = False, None
    if several and not many_numbered and any(j is not None for _, j in ids):
        # several values of one curve per point: the colours in turn over every curve, past them
        # again with the next line style (each value's curves would take the same colours otherwise).
        # By their place among all curves, so a curve looks the same whichever are chosen (plan 45)
        cycle = list(style.colors)
        series_colors = [cycle[k % len(cycle)] for k in places]
        series_dashes = [NAMED_DASHES[(k // len(cycle)) % len(NAMED_DASHES)] for k in places] if placed > len(cycle) else None
        named = True                                      # told apart by the legend alone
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
        _warn(f"the curves have different units ({units_text(units)}); the vertical axis shows no unit", RenderWarning)
    common_unit = left_units[0] if len(set(left_units)) == 1 else ""
    whole = None
    if whole_span and big is None:
        whole = whole_range([whole_numbers(d.values[n], spec["complex"]) for n in spec["values"]])
    # Several values: the legend names them, so the axis gets a generic label.
    ytext = left_labels[0] if len(set(left_labels)) == 1 else "Value"
    yp, yunit, y_label, y_plain = _prefixed(np.array(whole) if whole else yall, common_unit, quantity, auto, ytext, style)
    right = None
    rq, rshown = QuantityStyle(), ""
    plain = {"x": x_plain, "y": y_plain}
    prefix = {"x": xp, "y": yp}
    if on_right:
        r0 = d.values[right_values[0]]
        rq = find_quantity(style, r0.name, r0.label, spec["complex"] if np.iscomplexobj(r0.data) else None)
        rall = np.concatenate([np.ravel(lines[k][0]) for k in sorted(on_right)])
        runit = units[spec["values"].index(right_values[0])]
        rlabels = [lab for n, lab in zip(spec["values"], labels) if n in right_values]
        rtext = rlabels[0] if len(set(rlabels)) == 1 else "Value"
        rp, rshown, r_label, plain["right"] = _prefixed(rall, runit, rq, auto, rtext, style)
        prefix["right"] = rp
        rscale = view_scale(spec, "right_axes", "yscale") or ("log" if rq.scale == "log" else "linear")
        if rscale == "log":
            _check_log(rall, "the right-hand axis")
        right = {"lines": sorted(on_right), "yf": 1.0, "scale": rscale, "label": r_label,
                 "ylim": None if rq.vmin is None and rq.vmax is None else (rq.vmin, rq.vmax)}
    x_scale = view_scale(spec, "axes", "xscale") or "linear"
    y_scale = view_scale(spec, "axes", "yscale") or ("log" if quantity.scale == "log" else "linear")
    if x_scale == "log":
        _check_log(x_raw, f"the horizontal axis ({xa.label or xa.name})")
    if y_scale == "log":
        _check_log(yall.real if np.iscomplexobj(yall) else yall, "the vertical axis")
    ylim = None
    if quantity.vmin is not None or quantity.vmax is not None:
        ylim = (quantity.vmin, quantity.vmax)
    series_bar = None
    if series_mappable is not None:
        sm, sa = series_mappable
        series_bar = (sm, axis_label(sa.label, sa.unit, style.lbd.labels.unit_format))
    return CurveModel(
        xs=line_x, lines=[(np.asarray(y) if big is None else y, lab) for y, lab in lines], colors=series_colors,
        xf=1.0, yf=1.0, x_label=x_label, y_label=y_label, x_scale=x_scale, y_scale=y_scale,
        ylim=ylim, series_bar=series_bar, named=named, dashes=series_dashes,
        x_ticks=None if x_is_value else _element_ticks(xa, 1.0),
        y_ticks=None if y_scale == "log" else _category_ticks(d, spec, 1.0),
        units={"x": xunit, "y": yunit, **({"right": rshown} if right else {})},
        fixed={k: v for k, v in (("y", (quantity.vmin, quantity.vmax)), ("right", (rq.vmin, rq.vmax) if right else (None, None)))
               if v != (None, None)},
        whole=whole, ids=ids, right=right, not_chosen=not_chosen, prefix=prefix, plain=plain)


def draw_curves(fig: Figure, ax, model: CurveModel, d, spec, style: Style,
                data: Optional[List[Tuple[np.ndarray, np.ndarray]]] = None) -> List[Any]:
    """Draw a CurveModel; `data` replaces each line's (x, y), e.g. by a reduced copy. Returns the lines."""
    drawn = []
    right, rax = model.right, None
    if right is not None:                               # the right-hand axis (20.1): matplotlib's second Axes
        rax = ax.twinx()
        rax._lbd_right_of = ax
        ax.set_zorder(rax.get_zorder() + 1)             # the left axes in front: its legend over every curve
        ax.patch.set_visible(False)
        cycle = matplotlib.rcParams["axes.prop_cycle"].by_key().get("color") or ["C0"]
    ax._lbd_named_curves = model.named                 # _legend: named curves always get one
    for j, (y, lab) in enumerate(model.lines):
        kw = {"color": model.colors[j]} if model.colors is not None else {}
        if model.dashes is not None:
            kw["linestyle"] = model.dashes[j]
        target = ax
        if right is not None:                           # one colour cycle over both sides
            kw.setdefault("color", cycle[j % len(cycle)])
            if j in right["lines"]:
                target = rax
                kw.update(style.kw("right_lines"))
        x, y = (model.xs[j], y) if data is None else data[j]
        drawn += target.plot(x, y, label=lab, **kw)
    if rax is not None:
        rax.set_ylabel(right["label"])
        rax.set_yscale(right["scale"])
        if right["ylim"] is not None:
            rax.set_ylim(*right["ylim"])
        rax.grid(False, which="both")                   # the grid: the left axis' only
        if "right" in model.prefix:
            ticks.mark_prefix(rax.yaxis, model.prefix["right"], model.units.get("right", ""), model.plain.get("right"))
    ax.set_xlabel(model.x_label)
    ax.set_ylabel(model.y_label)
    ax.set_xscale(model.x_scale)
    ax.set_yscale(model.y_scale)
    _mark_axes(ax, model)
    if model.ylim is not None:
        ax.set_ylim(*model.ylim)
    _element_axis(ax.xaxis, model.x_ticks, spec)
    _element_axis(ax.yaxis, model.y_ticks)
    ax.margins(x=0)
    if rax is not None:                                 # the twin shares x: with its own margin, a right-axis
        rax.margins(x=0)                                # limit or tick list would widen x when it autoscales
    if model.series_bar is not None:
        _colorbar(fig, model.series_bar[0], ax, style, model.series_bar[1], spec=spec)
    else:
        _legend(ax, style)
    return drawn


def _mark_axes(ax, model) -> None:
    """The unit prefixes of a model's x and y axes on them (ticks.use_prefixes puts them on). A
    model of another plot type (a group map's) draws the numbers shown and has none."""
    prefix, units, plain = (getattr(model, k, None) or {} for k in ("prefix", "units", "plain"))
    for name, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
        if name in prefix:
            ticks.mark_prefix(axis, prefix[name], units.get(name, ""), plain.get(name))


def _map_norm(q: QuantityStyle, spec: Dict[str, Any]) -> mcolors.Normalize:
    """The colour norm of a map (file's numbers): the view's `mappable` (clim, norm) over the
    quantity's fixed scale (vmin, vmax, scale)."""
    m = spec.get("mappable") or {}
    lo, hi = m.get("clim") or (None, None)
    vmin = lo if lo is not None else q.vmin
    vmax = hi if hi is not None else q.vmax
    log = m.get("norm", q.scale) == "log"
    return mcolors.LogNorm(vmin=vmin, vmax=vmax) if log else mcolors.Normalize(vmin=vmin, vmax=vmax)


def prepare_map(d, spec, style: Style, big: Optional[Any] = None,
                zspan: Optional[Tuple[float, float]] = None) -> MapModel:
    """`big`: stands for the map when it is too big to read whole (LBD Viewer's
    summaries.BigMap): `big.range()` gives its lowest and highest drawn number; the model's `z`
    is then `big`, read part by part. `zspan`: the numbers the colour bar's unit prefix is chosen
    for, instead of this map's (LBD Viewer: the range of every slider position, so the prefix
    stays while the slider moves). A value on an axis group gives a groupmap.GroupMapModel."""
    d = flat(d)
    if _on_levels(d, spec["values"][0]):
        from . import groupmap

        return groupmap.prepare(d, spec, style, zspan)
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
    auto = style.lbd.labels.auto_prefix
    xq, yq = _axis_quantity(style, d, spec["x"]), _axis_quantity(style, d, spec["y"])
    xp, xunit, x_label, x_plain = _prefixed(x_raw, xa.unit, xq, auto, xa.label, style)
    yp, yunit, y_label, y_plain = _prefixed(y_raw, ya.unit, yq, auto, ya.label, style)
    # With fixed limits, the colour bar keeps the value's own unit so the limits read as entered.
    if zspan is not None:
        span = np.asarray(zspan, dtype=float)
    zp, zunit, z_label, z_plain = _prefixed(span, unit, q, auto and q.vmin is None and q.vmax is None, label, style)
    norm = _map_norm(q, spec)
    if isinstance(norm, mcolors.LogNorm):
        _check_log(np.asarray(span, dtype=float), f"the colour scale of {_label_of(d, name)}")
    x_scale = map_axis_scale(view_scale(spec, "axes", "xscale") or "linear", x_raw, "axes.xscale", xa)
    y_scale = map_axis_scale(view_scale(spec, "axes", "yscale") or "linear", y_raw, "axes.yscale", ya)
    mappable = spec.get("mappable") or {}
    return MapModel(
        x=x_raw, y=y_raw, z=z, xf=1.0, yf=1.0, zf=1.0, norm=norm,
        cmap=mappable.get("cmap") or q.cmap or style.rc("image.cmap"),
        x_label=x_label, y_label=y_label, z_label=z_label, x_scale=x_scale, y_scale=y_scale,
        x_ticks=_element_ticks(xa, 1.0), y_ticks=_element_ticks(ya, 1.0), z_ticks=_category_ticks(d, spec, 1.0),
        units={"x": xunit, "y": yunit, "color": zunit},
        fixed={"color": (q.vmin, q.vmax)} if (q.vmin, q.vmax) != (None, None) else {},
        prefix={"x": xp, "y": yp, "color": zp}, plain={"x": x_plain, "y": y_plain, "color": z_plain},
        alpha=mappable.get("alpha"))


def draw_map(fig: Figure, ax, model: MapModel, d, spec, style: Style, image: Optional[np.ndarray] = None):
    """Draw a MapModel. `image` replaces the cells by a picture of exactly the plot area's pixels
    (rows bottom to top, e.g. reduced by lbd.plot.reduce): it is placed on the axes box, whatever
    the limits and scales, so no pixel is resampled. Returns the drawn mappable."""
    from . import groupmap

    if isinstance(model, groupmap.GroupMapModel) and image is None:
        return groupmap.draw(fig, ax, model, d, spec, style)
    alpha = {"alpha": model.alpha} if getattr(model, "alpha", None) is not None else {}
    if image is None:
        mappable = ax.pcolormesh(model.x, model.y, model.z, shading="nearest", norm=model.norm,
                                 cmap=model.cmap, rasterized=True, **alpha)
    else:
        mappable = ax.imshow(image, extent=(0, 1, 0, 1), transform=ax.transAxes, origin="lower",
                             interpolation="nearest", aspect="auto", norm=model.norm, cmap=model.cmap, **alpha)
    ax.set_xlabel(model.x_label)
    ax.set_ylabel(model.y_label)
    ax.set_xscale(model.x_scale)
    ax.set_yscale(model.y_scale)
    _mark_axes(ax, model)
    _element_axis(ax.xaxis, model.x_ticks, spec)
    _element_axis(ax.yaxis, model.y_ticks)
    colour = (model.prefix["color"], model.units.get("color", ""), model.plain.get("color")) \
        if "color" in getattr(model, "prefix", {}) else None
    cb = _colorbar(fig, mappable, ax, style, model.z_label, spec=spec, prefix=colour)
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
                          "make the figure smaller (figure.figsize) or lower savefig.dpi")


def figure_bytes(fig: Figure, style: Style, fmt: str, display: bool, metadata: Dict[str, Any]) -> bytes:
    """Save a figure built with build_figure. `display` lowers the raster dpi for on-screen SVG."""
    fmt = check_format(fmt)
    buf = io.BytesIO()
    dpi = DISPLAY_RASTER_DPI if display and fmt == "svg" else style.dpi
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
    left) and what its axes span, in the file's numbers (as drawn, plan 28a D1): the Figure page turns a click into a data
    position (placing a call). None for 3D plots."""
    if ax is None or getattr(ax, "name", "") == "3d":
        return None
    p = ax.get_position()
    return {"box": [float(p.x0), float(1 - p.y1), float(p.width), float(p.height)],
            "xlim": [float(v) for v in ax.get_xlim()], "ylim": [float(v) for v in ax.get_ylim()],
            "xscale": ax.get_xscale(), "yscale": ax.get_yscale()}


def legend_movable(kind: str) -> bool:
    """Whether the Figure page may drag the legend of a plot type: not when the type sets its
    legend's position itself (bars: above them), as a drag would write a setting it refuses."""
    return "kwargs.legend.bbox_to_anchor" not in kinds.KINDS[kind].style_set_by_lbd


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
    loc = legend_corner(style)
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
    """Per axis a plot shows (x, y, right, color): `factor` (numbers shown per file number: the
    unit prefix of its tick labels), `unit` (as shown, with its prefix) and `fixed` (a quantity's
    fixed range, in the file's numbers, or None). The Figure page shows limits and ticks in these
    units and stores them as the file's numbers (`axes.xlim` …). Plot types without it: empty."""
    units = getattr(model, "units", None) or {}
    prefix = getattr(model, "prefix", None)
    if prefix:
        factors = dict(prefix)
    else:                                                # a plot type that still draws the numbers shown
        factors = {"x": getattr(model, "xf", None), "y": getattr(model, "yf", None),
                   "color": getattr(model, "zf", None), "right": (getattr(model, "right", None) or {}).get("yf")}
    out = {}
    for axis, unit in units.items():
        f = factors.get(axis)
        if f is not None:
            fixed = (getattr(model, "fixed", None) or {}).get(axis)
            out[axis] = {"factor": float(f), "unit": unit, "fixed": list(fixed) if fixed else None}
    return out


def render_dataset(d: "lbd.Dataset", spec: Optional[Dict[str, Any]], style: Style, fmt: str = "svg",
                   display: bool = False, creator: Optional[str] = None,
                   warn_unused: bool = True, figure: bool = True) -> Tuple[bytes, Dict[str, Any]]:
    """Render an in-memory (fully loaded) dataset. Returns (image bytes, resolved spec).
    `figure`: computed plots are refused (figure_spec); False only for Explore's own pictures."""
    d = flat(d)
    fmt = check_format(fmt)
    if figure:
        spec = figure_spec(d, spec)
    resolved = resolve_spec(d, spec, warn_unused=warn_unused)
    meta = metadata(fmt, d, creator)
    with RENDER_LOCK, _drawing(), _matplotlib_notes() as notes, _from_matplotlib_as_render_error():
        with matplotlib.rc_context(style.to_rcparams()):
            fig, ax = build_figure(d, resolved, style)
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
                box = legend_box(fig, ax, style) if legend_movable(resolved["kind"]) else None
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
    out._plot, out._plot_unknown, out._plot_older = None, {}, None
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
    header = file_header(path)
    if not saved:
        if figure:                                         # the saved view's refused settings: a note
            spec = figure_spec(header, spec, saved_view=header.plot if isinstance(header.plot, dict) else {})
        header = without_saved_view(header)

    with lbd.io._quiet(RenderWarning):  # the same checks run again below on the loaded data
        resolved = resolve_spec(header, figure_spec(header, spec) if figure else spec, warn_unused=warn_unused)
    names = needed_values(header, resolved)
    d = file_values(path, names, load)
    if not saved:
        d = without_saved_view(d)
    return render_dataset(d, spec, style, fmt, display, creator, warn_unused=warn_unused, figure=figure)


def file_header(path) -> "lbd.Dataset":
    """A file's header (`lbd.info`) with the values plugins keep in it (spec §1.10, named
    `<plugin-id>/<name>`): a figure plots them like the file's own values."""
    return lbd.io.with_plugin_values(lbd.info(path), path, data=False)


def file_values(path, names: Sequence[str], load: Optional[Any] = None, say: bool = False) -> "lbd.Dataset":
    """The file with the values `names` read (`load(path, names)`, by default `lbd.load`): the
    file's own by the reader, those plugins keep (`<plugin-id>/<name>`) from their part. A kept
    value that can't be shown is said by `file_header`, here only with `say`."""
    own = [n for n in names if "/" not in n]
    d = load(path, own) if load else lbd.load(path, values=own)
    with contextlib.nullcontext() if say else lbd.io._quiet(lbd.LBDWarning):
        return lbd.io.with_plugin_values(d, path, data=[n for n in names if "/" in n])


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
    creator = creator or f"LBD {lbd.io.VERSION_TEXT} (matplotlib {matplotlib.__version__})"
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

def units_text(units) -> str:
    """Several units in a message: "V, dBm, no unit"."""
    return ", ".join(sorted({u for u in units if u})) + (", no unit" if "" in set(units) else "")


def _fits_curve(d, name: str) -> Optional[str]:
    return None if len(d.values[name].shape) > 0 else f"'{name}' is a single number"


def _fits_map(d, name: str) -> Optional[str]:
    from . import groupmap

    v = d.values[name]
    if groupmap.levels(d, name):
        return groupmap.fits(d, name)
    swept = _swept(v)
    if len(v.shape) < 2:
        return (f"'{name}' is a single number; a heat map needs two axes" if not v.axes else
                f"'{name}' has one axis ({d.axes[v.axes[0]].label if v.axes[0] in d.axes else v.axes[0]}); a heat map needs two")
    if len(swept) < 2:
        fixed = [a for a in v.axes if a not in swept]
        return (f"a heat map needs 2 axes with more than one point; '{name}' has "
                f"{len(swept)} ({fixed} {'is' if len(fixed) == 1 else 'are'} a single point)")
    return None


kinds.register(kinds.Kind(
    "curve", "Curves", _fits_curve, _resolve_curve_or_map, prepare_curves, draw_curves,
    frozenset({"x", "series", "series_of", "select", "index", "right", "right_axes", "lines", "kwargs"}), sees=_curves_see))
kinds.register(kinds.Kind(
    "heatmap", "Heat map", _fits_map, _resolve_curve_or_map, prepare_map, draw_map,
    frozenset({"x", "y", "index", "mappable", "kwargs"})))
kinds.load_types()
# The kinds a view may ask for: "auto" and every registered type, read when used (a type
# registered later is in it)
KINDS = kinds.Names(lambda: ("auto", *kinds.KINDS))

from . import groupmap  # noqa: E402  (it uses this module; the session reaches its model through here)
