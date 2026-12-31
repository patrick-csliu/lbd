"""The saved view (`/plot@spec`, `"lbd_view": 2`): its keys, groups, checks and the leave-out rule.

    view
    ├── lbd_view       2 (the view's version, spec §1.5)
    ├── kind, values, x, y, series, series_of, color, index, all, complex, right, select
    │                  LBD's data choices (rule 2 of plan 28a)
    ├── steps          operations on the data, in order (lbd.plot.operations); LBD's pages never
    │                  put any here (Explore keeps its own), a plugin may
    ├── axes           matplotlib's Axes properties (`Axes.set`): title, xlabel, xlim, xscale …
    ├── right_axes     the right-hand axis' (its y ones)
    ├── mappable       the colours from the data: clim, norm, cmap, alpha
    ├── kwargs         arguments of LBD's calls over the style's: colorbar, view_init, set_box_aspect
    ├── lines          each curve's look: [{"value": …, "index"?: …, <Line2D property>: …}]
    ├── calls          matplotlib calls on the plot: [{"method": "axvline", "args": [7e9]}]
    ├── lbd            each plot type's own choices: {"matrix": {"numbers": true}}
    ├── drawings       drawings added to the plot, of types registered later (lbd.plot.additions):
    │                  [{"type": …, "options": {…}}]
    └── plugins        the plugins the view's parts come from: {"lbd-fit": {"version": "0.1.0", "name": …,
                       "homepage": …, "parts": {"lbd-fit:model_curve": {"title": …}}}}
                       (a plot type's part also has its "fallback"; plan 35. Plan 30's {"lbd-fit": "0.1.0"} is still read)

A setting matplotlib has is stored as matplotlib's: its name, its shape, its value (plan 28a,
rule 1). Numbers are the file's numbers (as stored, after the complex mode): `axes.xlim` of a
frequency axis is in Hz whatever unit prefix the axis shows (D1). One home for each setting: a
call doing a group's job is refused, naming the group.

This module checks one group at a time (each check returns the checked group or raises
RenderError naming the path); `lbd.plot.render.resolve_spec` puts a view together from them.
`view_paths.json` (shared with LBD Viewer's Figure page) holds the leave-out rule's classes.
"""

from __future__ import annotations

import difflib
import functools
import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Tuple

import lbd
from lbd.io import VIEW_VERSION  # noqa: F401 - part of this module's interface


class RenderError(ValueError):
    """The requested plot can't be made from this data (e.g. a heat map of a 1-D value, an unknown axis).

    The message says what is wrong and lists the valid choices.
    """

    cause = lbd.io.YOUR_ACTION      # the plot asked for (plan 30 §3d.2)


class RenderWarning(lbd.LBDWarning):
    """A plot was drawn, but a setting was ignored (it doesn't apply to this plot type, or the
    file's saved view refers to something that no longer exists).
    """

    cause = lbd.io.YOUR_ACTION      # unless the warning says otherwise (lbd.io._warn's cause=)


lbd.io.with_causes(RenderWarning)


# The view's keys: LBD's data choices (each plot type reads the ones it uses), then the groups.
DATA_KEYS = ("kind", "values", "x", "y", "series", "series_of", "color", "index", "all", "complex", "right", "select",
             "steps")
GROUPS = ("axes", "right_axes", "mappable", "kwargs", "lines", "calls", "lbd", "drawings")
# What the view records about itself: the plugins its parts come from (plan 30; plan 35: with name,
# homepage, the parts' titles and plot types' fallbacks, plot.plugin_parts.check_shape)
RECORDS = ("plugins",)
VIEW_KEYS = frozenset({"lbd_view", *DATA_KEYS, *GROUPS, *RECORDS})
# Keys every plot type takes (the others: Kind.applies). `steps` (operations): checked for every type, and
# refused where a figure doesn't draw them (lbd.plot.operations.check_view), never "not used".
EVERY_KIND = frozenset({"lbd_view", "kind", "values", "complex", "all", "axes", "calls", "lbd", "drawings", "steps",
                        *RECORDS})

SCALES = ("linear", "log")
SCALE_WHY = ("only 'linear' and 'log' (LBD's checks and the unit prefix on the tick labels exist for these two; "
             "matplotlib's other scales are not offered yet)")


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _text(v: Any) -> bool:
    return isinstance(v, str)


# ---- axes, right_axes: matplotlib's Axes properties ---------------------------------------

# Axes properties a view can't set, with why. The others (Axes.set's setters) are allowed.
AXES_REFUSED: Dict[str, str] = {
    **{k: "it needs a Python object or reaches outside the figure" for k in (
        "agg_filter", "axes_locator", "clip_box", "clip_on", "clip_path", "figure", "gid", "path_effects", "picker",
        "sketch_params", "transform", "url", "mouseover", "animated", "snap")},
    **{k: "LBD lays the figure out and draws it itself" for k in (
        "position", "subplotspec", "in_layout", "rasterized", "rasterization_zorder", "visible", "zorder", "label",
        "navigate", "navigate_mode", "forward_navigation_events")},
    "prop_cycle": "the colour cycle is the style's: rcparams axes.prop_cycle",
    "xbound": "one spelling for a setting: use axes.xlim", "ybound": "one spelling for a setting: use axes.ylim",
    "xinverted": "one spelling for a setting: axes.xlim from the higher number to the lower one",
    "yinverted": "one spelling for a setting: axes.ylim from the higher number to the lower one",
}
# What the right-hand axis takes: its own vertical axis; it shares the plot's horizontal axis and box
RIGHT_AXES_ALLOWED = frozenset({"ylabel", "ylim", "yscale", "yticks", "yticklabels", "ymargin", "autoscaley_on"})
MOST_TICKS = 1000                      # typed ticks on one axis


@functools.lru_cache(maxsize=1)
def axes_setters() -> Tuple[FrozenSet[str], Dict[str, str]]:
    """(the properties `Axes.set` takes, alias -> full name), from matplotlib (no copy kept)."""
    from matplotlib.artist import ArtistInspector
    from matplotlib.axes import Axes

    insp = ArtistInspector(Axes)
    aliases = {a: full for full, names in insp.aliasd.items() for a in names}
    return frozenset(insp.get_setters()), aliases


def axes_properties(right: bool = False) -> List[str]:
    """The properties a view's `axes` (or `right_axes`) takes."""
    setters, _ = axes_setters()
    names = [n for n in setters if n not in AXES_REFUSED]
    return sorted(n for n in names if not right or n in RIGHT_AXES_ALLOWED)


def _limits(v: Any) -> Optional[str]:
    if not (isinstance(v, (list, tuple)) and len(v) == 2 and all(x is None or _number(x) for x in v)):
        return f"[from, to]: numbers or null (automatic), not {v!r}"
    if None not in v and v[0] == v[1]:
        return f"from and to are the same ({v[0]})"
    return None


def _ticks(v: Any) -> Optional[str]:
    if not (isinstance(v, (list, tuple)) and all(_number(x) for x in v)):
        return f"a list of numbers (the file's numbers), not {v!r}"
    if len(v) > MOST_TICKS:
        return f"at most {MOST_TICKS} ticks, not {len(v)}"
    return None


def _texts(v: Any) -> Optional[str]:
    return None if isinstance(v, (list, tuple)) and all(_text(x) for x in v) else f"a list of texts, not {v!r}"


def _scale(v: Any) -> Optional[str]:
    return None if v in SCALES else f"{SCALE_WHY}, not {v!r}"


def _aspect(v: Any) -> Optional[str]:
    if v in ("auto", "equal") or (_number(v) and v > 0):
        return None
    return f"'auto', 'equal' or a number above 0 (the height of one unit of y over one of x), not {v!r}"


AXES_CHECKS: Dict[str, Callable[[Any], Optional[str]]] = {
    "xlim": _limits, "ylim": _limits, "xticks": _ticks, "yticks": _ticks,
    "xticklabels": _texts, "yticklabels": _texts, "xscale": _scale, "yscale": _scale,
    "title": lambda v: None if _text(v) else f"text, not {v!r}",
    "xlabel": lambda v: None if _text(v) else f"text, not {v!r}",
    "ylabel": lambda v: None if _text(v) else f"text, not {v!r}",
    "aspect": _aspect,
    "adjustable": lambda v: None if v in ("box", "datalim") else f"'box' or 'datalim', not {v!r}",
    "xmargin": lambda v: None if _number(v) and -0.5 < v <= 10 else f"a number above -0.5 (a part of the range), not {v!r}",
    "ymargin": lambda v: None if _number(v) and -0.5 < v <= 10 else f"a number above -0.5 (a part of the range), not {v!r}",
    "alpha": lambda v: None if _number(v) and 0 <= v <= 1 else f"a number from 0 to 1, not {v!r}",
    "box_aspect": lambda v: None if v is None or (_number(v) and v > 0) else f"a number above 0 or null, not {v!r}",
}


def _json_like(v: Any) -> bool:
    if v is None or isinstance(v, (bool, str)) or _number(v):
        return True
    if isinstance(v, (list, tuple)):
        return all(_json_like(x) for x in v)
    if isinstance(v, Mapping):
        return all(isinstance(k, str) and _json_like(x) for k, x in v.items())
    return False


def _matplotlib_check(props: Dict[str, Any], where: str) -> None:
    """Let matplotlib check the values LBD has no check of its own for (`Axes.set` on a throw-away
    figure), so a wrong one is refused here, naming it, not when the figure is drawn."""
    from matplotlib.figure import Figure

    for key, value in props.items():
        ax = Figure().add_subplot()
        try:
            ax.set(**{key: value})
        except Exception as e:                           # matplotlib's own words
            raise RenderError(f"{where}.{key}: {e}") from None


def check_axes(v: Any, where: str = "axes") -> Dict[str, Any]:
    """A view's `axes` (or `right_axes`, `where`): matplotlib's Axes properties, each checked."""
    right = where == "right_axes"
    if not isinstance(v, Mapping):
        raise RenderError(f"{where} must be an object of matplotlib's Axes properties, e.g. {{\"xlim\": [0, 1]}}, "
                          f"not {type(v).__name__}")
    setters, aliases = axes_setters()
    allowed = axes_properties(right)
    out: Dict[str, Any] = {}
    for key, value in v.items():
        path = f"{where}.{key}"
        if not isinstance(key, str):
            raise RenderError(f"{where}: property names are text, not {key!r}")
        if key in aliases:
            raise RenderError(f"{path}: one spelling for a setting: write it as {aliases[key]!r}")
        if key in AXES_REFUSED:
            raise RenderError(f"{path} can't be set in a view: {AXES_REFUSED[key]}")
        if right and key in setters and key not in RIGHT_AXES_ALLOWED:
            raise RenderError(f"{path}: the right-hand axis shares the plot's horizontal axis and box; set it in axes "
                              f"(right_axes takes {', '.join(allowed)})")
        if key not in setters:
            close = difflib.get_close_matches(key, allowed, n=1)
            raise RenderError(f"{path}: matplotlib's Axes has no property {key!r}"
                              + (f"; did you mean {close[0]!r}?" if close else ""))
        if not _json_like(value):
            raise RenderError(f"{path}: {value!r} isn't a value a view can hold (text, a number, true/false, a list)")
        check = AXES_CHECKS.get(key)
        why = check(value) if check else None
        if why:
            raise RenderError(f"{path}: {why}")
        out[key] = list(value) if isinstance(value, tuple) else value
    for axis in ("x", "y"):
        labels, at = out.get(f"{axis}ticklabels"), out.get(f"{axis}ticks")
        if labels is not None and (at is None or len(at) != len(labels)):
            raise RenderError(f"{where}.{axis}ticklabels: one text for each tick of {where}.{axis}ticks "
                              f"({'none given' if at is None else len(at)})")
    _matplotlib_check({k: val for k, val in out.items() if k not in AXES_CHECKS}, where)
    return out


# ---- mappable: the colours from the data -----------------------------------------------------

MAPPABLE_KEYS = ("clim", "norm", "cmap", "alpha")


def check_mappable(v: Any) -> Dict[str, Any]:
    """A view's `mappable`: `clim` (file's numbers), `norm` (linear, log), `cmap`, `alpha`. Nothing
    else: the other setters of a colour mesh or of points (array, offsets, sizes, colours) would
    replace the data."""
    import matplotlib

    if not isinstance(v, Mapping):
        raise RenderError(f"mappable must be an object like {{\"clim\": [-20, 0]}}, not {type(v).__name__}")
    out: Dict[str, Any] = {}
    for key, value in v.items():
        path = f"mappable.{key}"
        if key == "clim":
            why = _limits(value)
        elif key == "norm":
            why = None if value in SCALES else f"{SCALE_WHY}, not {value!r}"
        elif key == "cmap":
            why = None if isinstance(value, str) and value in matplotlib.colormaps else (
                f"unknown colour map {value!r}" + _close(value, list(matplotlib.colormaps)))
        elif key == "alpha":
            why = None if _number(value) and 0 <= value <= 1 else f"a number from 0 to 1, not {value!r}"
        else:
            raise RenderError(f"{path}: a view's mappable takes {', '.join(MAPPABLE_KEYS)} (the other settings of "
                              "the drawn colours would replace the data)")
        if why:
            raise RenderError(f"{path}: {why}")
        out[key] = list(value) if isinstance(value, tuple) else value
    if out.get("norm") == "log" and out.get("clim") and any(x is not None and x <= 0 for x in out["clim"]):
        raise RenderError(f"mappable.clim: a log norm shows only numbers above 0, not {out['clim']}")
    return out


def _close(name: Any, choices: List[str]) -> str:
    close = difflib.get_close_matches(str(name), choices, n=1)
    return f"; did you mean {close[0]!r}?" if close else ""


# ---- kwargs: arguments of LBD's calls, over the style's ------------------------------------

VIEW_CALLS = ("colorbar", "view_init", "set_box_aspect")


def check_kwargs(v: Any) -> Dict[str, Dict[str, Any]]:
    """A view's `kwargs`: the colour bar's (`fig.colorbar`, plus its `label`), the 3D view's
    (`view_init`: elev, azim, roll) and `set_box_aspect` (zoom, aspect). Over the style's."""
    from .style import CALLS, kwarg_problems

    if not isinstance(v, Mapping):
        raise RenderError(f"kwargs must be an object of calls ({', '.join(VIEW_CALLS)}), not {type(v).__name__}")
    out: Dict[str, Dict[str, Any]] = {}
    for call, args in v.items():
        path = f"kwargs.{call}"
        if call == "legend":
            raise RenderError(f"{path}: the legend is the style's (its kwargs.legend and rcparams legend.*), so every "
                              "figure drawn with the style has it alike")
        if call not in VIEW_CALLS:
            where = "the style's" if call in CALLS else "no call LBD makes"
            raise RenderError(f"{path}: {where}; a view's kwargs are {', '.join(VIEW_CALLS)}"
                              + ("" if call in CALLS else _close(call, list(VIEW_CALLS))))
        if not isinstance(args, Mapping):
            raise RenderError(f"{path} must be an object of the call's arguments, not {type(args).__name__}")
        args = dict(args)
        if call == "set_box_aspect":
            for key, value in args.items():
                if key == "zoom":
                    ok = _number(value) and 0 < value <= 10
                    why = f"a number above 0, up to 10, not {value!r}"
                elif key == "aspect":
                    ok = value is None or (isinstance(value, (list, tuple)) and len(value) == 3
                                           and all(_number(x) and x > 0 for x in value))
                    why = f"three numbers above 0 (x, y, z) or null (LBD's box from the data), not {value!r}"
                else:
                    raise RenderError(f"{path}.{key}: set_box_aspect takes zoom and aspect")
                if not ok:
                    raise RenderError(f"{path}.{key}: {why}")
        else:
            label = args.pop("label", None) if call == "colorbar" else None
            if label is not None and not _text(label):
                raise RenderError(f"{path}.label: text, not {label!r}")
            problems = kwarg_problems({call: args}, holder="a view")
            if problems:
                raise RenderError(problems[0][1])
            if label is not None:
                args["label"] = label
        out[call] = args
    return out


# ---- lines: each curve's look (Line2D properties) -------------------------------------------

# These would replace the data, break the figure or its file, or can't come from a JSON file:
LINE_REFUSED = frozenset({"data", "xdata", "ydata", "transform", "figure", "axes", "clip_box", "clip_on",
                          "clip_path", "path_effects", "agg_filter", "sketch_params", "picker", "pickradius",
                          "gid", "url", "animated", "mouseover", "in_layout", "rasterized", "snap", "visible",
                          "drawstyle", "ds", "markevery", "dash_joinstyle", "solid_joinstyle", "dashes"})


@functools.lru_cache(maxsize=1)
def line_properties() -> FrozenSet[str]:
    """Line2D's setter names (generated from matplotlib, no copy kept), less LINE_REFUSED."""
    from matplotlib.artist import ArtistInspector
    from matplotlib.lines import Line2D

    return frozenset(ArtistInspector(Line2D).get_setters()) - LINE_REFUSED


def check_lines(v: Any) -> List[Dict[str, Any]]:
    """`lines`: [{"value": name, "index"?: position on the series axis, <Line2D property>: …}].
    Aliases (c, lw, ls …) are written in full (one spelling)."""
    from matplotlib import cbook
    from matplotlib.lines import Line2D

    if not isinstance(v, list):
        raise RenderError(f"lines must be a list of records like {{\"value\": \"v\", \"color\": \"red\"}}, "
                          f"not {type(v).__name__}")
    out = []
    for i, rec in enumerate(v):
        where = f"lines[{i}]"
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
        allowed = line_properties()
        for k in props:
            if k in LINE_REFUSED:
                raise RenderError(f"{where}: '{k}' can't be set for a curve (it would replace the data, break the figure "
                                  "or its file, or needs a Python object)")
            if k not in allowed:
                raise RenderError(f"{where}: a curve has no property '{k}'{_close(k, sorted(allowed))}")
        out.append({"value": rec["value"], **({"index": index} if index is not None else {}), **props})
    return out


# ---- calls: matplotlib calls on the plot -----------------------------------------------------

# Where a call goes: matplotlib's objects of the plot. `axes` is the default.
TARGETS = ("axes", "xaxis", "yaxis", "right_axes", "colorbar", "legend")
_CALL_KEYS = {"method", "patch", "args", "kwargs", "on"}
# Methods that would wreck the plot or its file instead of drawing on it, per target (get_* only
# read, so they are refused as well: they would do nothing).
TARGET_BLOCKED: Dict[str, FrozenSet[str]] = {
    "axes": frozenset({"clear", "cla", "remove", "draw", "draw_artist", "redraw_in_frame", "set_position",
                       "set_subplotspec", "set_axes_locator", "set_figure", "set_visible"}),
    "xaxis": frozenset({"remove", "clear", "set_visible", "set_units", "set_converter"}),
    "yaxis": frozenset({"remove", "clear", "set_visible", "set_units", "set_converter"}),
    "colorbar": frozenset({"remove", "update_normal"}),
    "legend": frozenset({"remove", "set_visible"}),
}
TARGET_BLOCKED["right_axes"] = TARGET_BLOCKED["axes"]
# Calls that do a group's job, besides the generated `set_<property>` ones: (target, method) -> home
CALL_HOMES: Dict[Tuple[str, str], str] = {
    **{(t, m): "axes.xscale and axes.yscale" for t in ("axes", "right_axes") for m in ("semilogx", "semilogy", "loglog")},
    **{(t, "axis"): "axes.xlim, axes.ylim and axes.aspect" for t in ("axes", "right_axes")},
    **{(t, "margins"): "axes.xmargin and axes.ymargin" for t in ("axes", "right_axes")},
    **{(t, m): "axes.xlim and axes.ylim (from the higher number to the lower one)"
       for t in ("axes", "right_axes") for m in ("invert_xaxis", "invert_yaxis")},
    **{(t, "set"): "the axes group of the view" for t in ("axes", "right_axes")},
    **{(t, m): "the style's legend (kwargs.legend, rcparams legend.*)" for t in ("axes", "right_axes")
       for m in ("legend",)},
    **{(t, m): "right (the right-hand axis LBD makes)" for t in ("axes", "right_axes")
       for m in ("twinx", "twiny", "secondary_xaxis", "secondary_yaxis")},
    **{(t, "view_init"): "kwargs.view_init" for t in ("axes", "right_axes")},
    **{(t, "set_prop_cycle"): "the style's rcparams axes.prop_cycle" for t in ("axes", "right_axes")},
    **{(t, m): "axes.xlim and axes.ylim" for t in ("axes", "right_axes")
       for m in ("set_xbound", "set_ybound", "set_xinverted", "set_yinverted")},
    ("xaxis", "set_ticks"): "axes.xticks", ("yaxis", "set_ticks"): "axes.yticks",
    ("xaxis", "set_ticklabels"): "axes.xticklabels", ("yaxis", "set_ticklabels"): "axes.yticklabels",
    ("xaxis", "set_label_text"): "axes.xlabel", ("yaxis", "set_label_text"): "axes.ylabel",
    ("xaxis", "set_inverted"): "axes.xlim", ("yaxis", "set_inverted"): "axes.ylim",
    ("xaxis", "set_view_interval"): "axes.xlim", ("yaxis", "set_view_interval"): "axes.ylim",
    ("xaxis", "set_data_interval"): "axes.xlim", ("yaxis", "set_data_interval"): "axes.ylim",
    ("colorbar", "set_ticks"): "kwargs.colorbar.ticks", ("colorbar", "set_ticklabels"): "kwargs.colorbar.ticks",
    ("colorbar", "set_label"): "kwargs.colorbar.label", ("colorbar", "set_alpha"): "mappable.alpha",
    ("legend", "set_bbox_to_anchor"): "the style's kwargs.legend.bbox_to_anchor",
    ("legend", "set_loc"): "the style's rcparams legend.loc (or kwargs.legend.loc beside the plot)",
}


def call_home(target: str, name: str) -> Optional[str]:
    """The group (or setting) that does what method `name` on `target` does, or None."""
    home = CALL_HOMES.get((target, name))
    if home:
        return home
    if target in ("axes", "right_axes") and name.startswith("set_"):
        prop = name[4:]
        if prop in axes_setters()[0] and prop not in AXES_REFUSED:
            if target == "right_axes":
                return f"right_axes.{prop}" if prop in RIGHT_AXES_ALLOWED else f"axes.{prop}"
            return f"axes.{prop}"
    return None


def _refused(target: str, name: str) -> Optional[str]:
    """Why method `name` can't be called on `target`, or None."""
    if name in TARGET_BLOCKED.get(target, frozenset()) or name.startswith("get_"):
        return f"'{name}' can't be called in a view (it doesn't draw anything or would remove the plot)"
    home = call_home(target, name)
    if home:
        return f"'{name}' does what {home} does: set it there (one home for each setting)"
    return None


def _target_class(target: str, three_d: bool = False):
    """The matplotlib class of a target, for checking a method exists before drawing. `three_d`:
    the plot's axes are matplotlib's Axes3D (3D bars), which has methods of its own (text2D …)."""
    from matplotlib.axes import Axes
    from matplotlib.axis import XAxis, YAxis
    from matplotlib.colorbar import Colorbar
    from matplotlib.legend import Legend

    if three_d and target == "axes":
        from mpl_toolkits.mplot3d import Axes3D

        return Axes3D
    return {"axes": Axes, "right_axes": Axes, "xaxis": XAxis, "yaxis": YAxis, "colorbar": Colorbar,
            "legend": Legend}[target]


@functools.lru_cache(maxsize=None)
def _methods(target: str, three_d: bool = False) -> Tuple[str, ...]:
    cls = _target_class(target, three_d)
    return tuple(sorted(n for n in dir(cls) if not n.startswith("_") and callable(getattr(cls, n, None))))


@functools.lru_cache(maxsize=1)
def _patch_classes() -> Tuple[str, ...]:
    import matplotlib.patches as mpatches

    return tuple(sorted(n for n, c in vars(mpatches).items()
                        if isinstance(c, type) and issubclass(c, mpatches.Patch) and not n.startswith("_")))


def call_words() -> Dict[str, Any]:
    """The names an editor suggests in `calls`: the targets (`on`), each target's methods that may
    be called, and the patch classes."""
    return {"targets": list(TARGETS),
            "methods": {t: [n for n in _methods(t) if _refused(t, n) is None] for t in TARGETS},
            "patches": list(_patch_classes())}


def _has_key(v: Any, key: str) -> bool:
    """Whether an object anywhere in `v` has `key` (also inside a fontdict)."""
    if isinstance(v, dict):
        return key in v or any(_has_key(x, key) for x in v.values())
    return isinstance(v, (list, tuple)) and any(_has_key(x, key) for x in v)


def _check_call(item: Any, where: str, three_d: bool = False) -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise RenderError(f"{where} must be an object like {{\"method\": \"axvline\", \"args\": [7e9]}}, "
                          f"not {type(item).__name__}")
    if "mark" in item:
        raise RenderError(f"{where}: marks are gone; write the matplotlib call, e.g. {{\"method\": \"axvline\", "
                          "\"args\": [7e9], \"kwargs\": {\"linestyle\": \":\"}} (its numbers in the file's numbers)")
    extra = sorted(str(k) for k in item if k not in _CALL_KEYS)
    if extra:
        raise RenderError(f"{where}: unknown key(s) {extra}; use method or patch, args, kwargs, on")
    if ("method" in item) == ("patch" in item):
        raise RenderError(f"{where} needs exactly one of 'method' (a method of its target, e.g. axvline) "
                          "or 'patch' (a matplotlib.patches class, e.g. Rectangle)")
    if not isinstance(item.get("args", []), list):
        raise RenderError(f"{where}: args must be a list, not {type(item['args']).__name__}")
    if not isinstance(item.get("kwargs", {}), dict):
        raise RenderError(f"{where}: kwargs must be an object, not {type(item['kwargs']).__name__}")
    if not _json_like(item.get("args", [])) or not _json_like(item.get("kwargs", {})):
        raise RenderError(f"{where}: its arguments must be values a view can hold (text, numbers, true/false, lists, "
                          "objects)")
    if _has_key([item.get("args", []), item.get("kwargs", {})], "usetex"):
        raise RenderError(f"{where}: usetex runs the program LaTeX, so a view can't hold it; write formulas as "
                          "$x^2$ (matplotlib draws them itself)")
    from .style import OBJECT_ARGUMENTS, OBJECT_WHY_VIEW

    objects = sorted(k for k in item.get("kwargs", {}) if k in OBJECT_ARGUMENTS)
    if objects:
        raise RenderError(f"{where}: kwargs.{objects[0]} {OBJECT_WHY_VIEW}")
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
        methods = list(_methods(target, three_d))
        if name not in methods:
            raise RenderError(f"{where}: matplotlib's {_target_class(target, three_d).__name__} has no method {name!r}"
                              f"{_close(name, methods)}")
    else:
        if target not in ("axes", "right_axes"):
            raise RenderError(f"{where}: a patch is drawn on the axes (on: axes or right_axes)")
        name = item["patch"]
        if not isinstance(name, str):
            raise RenderError(f"{where}: patch must be text, not {type(name).__name__}")
        patches = list(_patch_classes())
        if name not in patches:
            raise RenderError(f"{where}: matplotlib.patches has no shape {name!r}{_close(name, patches)}")
    return dict(item)


def check_calls(v: Any, three_d: bool = False) -> List[Dict[str, Any]]:
    """`calls`: a list of {"method" or "patch", "args", "kwargs", "on"?}. `on`: the object the
    method is called on (TARGETS; `axes` by default). Checks that matplotlib has the method (or
    the patch class) and that no group does its job; the arguments are matplotlib's business and
    are checked when drawing. `three_d`: the plot's axes are Axes3D (3D bars). A wrong item
    raises; its `problems` name it."""
    if not isinstance(v, list):
        raise RenderError(f"calls must be a list, not {type(v).__name__}")
    out = []
    for i, item in enumerate(v):
        where = f"calls[{i}]"
        try:
            out.append(_check_call(item, where, three_d))
        except RenderError as e:
            e.problems = [{"path": where, "message": str(e)}]
            raise
    return out


# ---- lbd: each plot type's own choices -----------------------------------------------------

# The style's own choices (`lbd` of a style): never in a view, and the other way round (plan 28a §3)
STYLE_OWN = {"legend": None, "labels": None, "right_axis": None, "colorbar": None,
             "bars": ("width", "gap"), "bars3d": ("width", "phase_cmap"), "matrix": ("cmap_signed",)}


def check_own(v: Any, kinds: List[str]) -> Dict[str, Dict[str, Any]]:
    """A view's `lbd`: {plot type: its own choices}. Each plot type checks its own when it draws;
    here the shape, and that none is the style's."""
    if not isinstance(v, Mapping):
        raise RenderError(f"lbd must be an object of the plot types' own choices, e.g. {{\"matrix\": {{\"numbers\": "
                          f"true}}}}, not {type(v).__name__}")
    out: Dict[str, Dict[str, Any]] = {}
    for kind, own in v.items():
        path = f"lbd.{kind}"
        style_keys = STYLE_OWN.get(kind, ())
        if kind in STYLE_OWN and style_keys is None:
            raise RenderError(f"{path} is the style's (its lbd.{kind}), not a view's")
        if kind not in kinds:
            raise RenderError(f"{path}: no plot type {kind!r}; the view's lbd holds one object per plot type "
                              f"({', '.join(kinds)}){_close(kind, kinds)}")
        if not isinstance(own, Mapping):
            raise RenderError(f"{path} must be an object of the plot type's own choices, not {type(own).__name__}")
        theirs = sorted(k for k in own if k in (style_keys or ()))
        if theirs:
            raise RenderError(f"{path}.{theirs[0]} is the style's (its lbd.{kind}.{theirs[0]}), not a view's")
        if not _json_like(own):
            raise RenderError(f"{path}: its choices must be values a view can hold (text, numbers, true/false, lists)")
        out[kind] = dict(own)
    return out


# ---- the leave-out rule, by paths (view_paths.json) ----------------------------------------


@functools.lru_cache(maxsize=1)
def path_classes() -> Dict[str, List[str]]:
    """The leave-out rule's lists (`view_paths.json`, shared with the Figure page)."""
    data = json.loads((Path(__file__).with_name("view_paths.json")).read_text(encoding="utf-8"))
    return {k: list(data[k]) for k in ("kind_free", "plot_own", "one_complex_mode")}


def _listed(path: str, entries: List[str]) -> bool:
    """Whether `path` is one of `entries` or inside one ("right_axes" holds "right_axes.ylim")."""
    return any(path == e or path.startswith(e + ".") for e in entries)


def path_class(path: str) -> str:
    """'plot_own', 'kind_free' or 'kind_own' (a plot type's own data choice) for a view's path."""
    lists = path_classes()
    if _listed(path, lists["plot_own"]):
        return "plot_own"
    group = path.split(".", 1)[0]
    if _listed(path, lists["kind_free"]) or (group == "axes" and "." in path and "axes.*" in lists["kind_free"]):
        return "kind_free"
    return "kind_own"


def made_for_one_complex_mode(path: str) -> bool:
    return _listed(path, path_classes()["one_complex_mode"])


def paths(view: Mapping[str, Any]) -> List[str]:
    """Every path of a view the leave-out rule decides on: a data choice, a group's property (a
    call's argument in `kwargs`: 'kwargs.colorbar.ticks'), or a list group whole."""
    out = []
    for key, value in view.items():
        if key in ("axes", "right_axes", "mappable") and isinstance(value, Mapping):
            out += [f"{key}.{k}" for k in value]
        elif key == "kwargs" and isinstance(value, Mapping):
            for call, args in value.items():
                out += ([f"kwargs.{call}.{a}" for a in args] if isinstance(args, Mapping) and args else [f"kwargs.{call}"])
        else:
            out.append(key)
    return out


def without(view: Mapping[str, Any], drop: Callable[[str], bool]) -> Dict[str, Any]:
    """`view` without the paths `drop` says (a group left empty goes too)."""
    out: Dict[str, Any] = {}
    for key, value in view.items():
        if key in ("axes", "right_axes", "mappable") and isinstance(value, Mapping):
            kept = {k: v for k, v in value.items() if not drop(f"{key}.{k}")}
            if kept:
                out[key] = kept
        elif key == "kwargs" and isinstance(value, Mapping):
            calls = {}
            for call, args in value.items():
                if isinstance(args, Mapping) and args:
                    kept = {a: v for a, v in args.items() if not drop(f"kwargs.{call}.{a}")}
                    if kept:
                        calls[call] = kept
                elif not drop(f"kwargs.{call}"):
                    calls[call] = args
            if calls:
                out[key] = calls
        elif not drop(key):
            out[key] = value
    return out
