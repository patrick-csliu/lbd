"""LBD figure styles (style version 4): matplotlib's own settings, plus LBD's own choices.

    Style
    ├── rcparams      matplotlib's settings (rcParams), by matplotlib's name, in matplotlib's value
    ├── kwargs        arguments of the calls LBD makes (`scatter`, `colorbar`, `legend`, …), in the
    │                 calls' own argument names
    ├── lbd           LBD's own choices: the automatic legend, the unit format, the colour bar
    │                 shown, bar groups, the colour maps LBD picks from the data
    └── quantities    fixed scales per quantity (LBD's own)

A setting matplotlib has is stored as matplotlib's: its name, its shape, its value (plan 28a,
rule 1). `Style()` is LBD's built-in style; a (partial) style merges over it. LBD draws from
matplotlib's own defaults (`rcParamsDefault`) with the style's rcParams over them, so no
`matplotlibrc` of the computer and no style used earlier in the session reaches a figure.

Styles of an older LBD (style version 3 and before: `figure`, `axes`, `width_mm` …) are not read:
they are refused with a message saying so (`OlderStyleError`), never converted.
"""

from __future__ import annotations

import copy
import difflib
import functools
import inspect
import json
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Literal, Mapping, Optional, Tuple, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from typing_extensions import Annotated

import lbd
from lbd.io import _warn

from . import rcparams as rcp
from .rcparams import rcparam_problem  # noqa: F401 - part of this module's interface (LBD Viewer)
from .units import normalize_prefix

STYLE_VERSION = 4
STYLE_SUFFIX = ".lbd.json"
MM = rcp.MM
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"]
# The built-in colour cycle: Okabe-Ito (colour-blind safe), ordered so the first colours also
# differ in grey (black 0.00, blue 0.34, orange 0.64 lightness): figures stay readable in
# greyscale print. Yellow is left out (too light on white).
DEFAULT_COLORS = ["#000000", "#0072B2", "#E69F00", "#D55E00", "#56B4E9", "#009E73", "#CC79A7"]
# The places beside the plot (plan 28a, D4): matplotlib's figure legend's own `loc` values, the
# only ones `kwargs.legend.loc` takes (the rcParam `legend.loc` can't hold them).
LEGEND_OUTSIDE = ("outside right upper", "outside upper center")


class StyleError(ValueError):
    """A style has invalid settings, or a style file or preset can't be read.

    The message names the setting, e.g. `rcparams.font.size`, and for an unknown setting it
    suggests the closest known one. Drawing with a font that isn't installed is also a
    `StyleError`; its message lists the fonts that can be used instead.
    """

    cause = lbd.io.YOUR_ACTION      # a setting of yours (plan 30 §3d.2)


class OlderStyleError(StyleError):
    """A style made by an older LBD (style version 3 or before): it is not read.

    LBD 3 stores matplotlib's own settings (`rcparams`, `kwargs`); an older style's settings
    (`figure.width_mm` …) are not converted. Make the style again (LBD Viewer's Styles page,
    or `lp.PresetStore().save`).
    """


class StyleWarning(lbd.LBDWarning):
    """A style was used, but part of it was ignored.

    For example: a style stored in an `.lbd` file by a newer LBD has settings this version
    doesn't know, or a file's style was made by an older LBD and is not read.
    """

    cause = lbd.io.YOUR_ACTION      # unless the warning says otherwise (lbd.io._warn's cause=)


lbd.io.with_causes(StyleWarning)


def older_style_text(version: Any, where: str = "") -> str:
    """The words for a style of an older LBD, which is not read (plan 28a, D3)."""
    pre = f"{where}: " if where else ""
    made = f"style version {version}" if version is not None else "no style version"
    return (f"{pre}this style was made by an older LBD ({made}; this LBD reads version {STYLE_VERSION}) and is not "
            "read: older styles are not converted. Make it again in this LBD (Styles page, or lp.PresetStore().save)")


def is_older(data: Any) -> bool:
    """Whether a stored style (a dict) is of an older LBD: without `lbd_style`, or below 4."""
    if not isinstance(data, Mapping):
        return False
    v = data.get("lbd_style")
    return not (isinstance(v, int) and not isinstance(v, bool) and v >= STYLE_VERSION)


# ---- small checked types ----------------------------------------------------------------


def _color(v: str) -> str:
    import matplotlib.colors as mcolors

    if not mcolors.is_color_like(v):
        raise ValueError(f"{v!r} is not a colour; use a name ('black'), hex ('#0072B2') or 'none'")
    return v


def _cmap(v: str) -> str:
    import matplotlib

    if v not in matplotlib.colormaps:
        close = difflib.get_close_matches(v, list(matplotlib.colormaps), n=3)
        hint = f"; did you mean {', '.join(close)}?" if close else "; e.g. viridis, magma, cividis, RdBu_r"
        raise ValueError(f"unknown colour map {v!r}{hint}")
    return v


# `x-choices` in the schema: which list a form offers for the field (from the server)
Cmap = Annotated[str, AfterValidator(_cmap), Field(json_schema_extra={"x-choices": "cmap"})]


class _Model(BaseModel):
    # Unknown keys are errors (a typo must not vanish), and assignments are checked too. Numbers are
    # finite: NaN and infinity draw nothing sensible and aren't JSON.
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)

    def __setattr__(self, name: str, value: Any) -> None:
        try:
            super().__setattr__(name, value)
        except ValidationError as e:
            raise StyleError(f"invalid style: {_problems(e)}") from None


# ---- lbd: LBD's own choices ----------------------------------------------------------------


class LegendChoices(_Model):
    """When LBD shows the automatic legend (`lbd.legend`). Where it goes and how it looks are
    matplotlib's: `rcparams` `legend.*` and `kwargs.legend`."""
    show: Literal["automatic", "on", "off"] = Field(
        "automatic", description="automatic: with 2 entries up to Max entries; on: whenever there is an entry; "
                                 "off: never")
    max_entries: int = Field(6, ge=1, le=100, description="With Show automatic: no legend above this many entries")

    def shown_for(self, entries: int) -> bool:
        """Whether a plot with this many legend entries gets a legend (`show`, `max_entries`)."""
        if self.show == "off" or entries < 1:
            return False
        return self.show == "on" or 1 < entries <= self.max_entries


class LabelChoices(_Model):
    """How LBD writes the automatic axis labels (`lbd.labels`)."""
    unit_format: Literal["paren", "bracket", "slash"] = Field(
        "paren", description="'Frequency (GHz)', 'Frequency [GHz]' or 'Frequency / GHz'")
    auto_prefix: bool = Field(True, description="Automatic unit prefixes for base units, e.g. Hz -> GHz")


class RightAxisChoices(_Model):
    """The right-hand axis (`lbd.right_axis`), for values of a second unit."""
    match_color: bool = Field(True, description="With one curve on it: its axis line, ticks and label in that curve's colour")


class ColorbarChoices(_Model):
    """Whether LBD adds a colour bar (`lbd.colorbar`); its arguments are `kwargs.colorbar`."""
    visible: bool = Field(True, description="Show a colour bar beside heat maps and coloured points")


class BarsChoices(_Model):
    """Groups of bars (`lbd.bars`); the bars' look is `kwargs.bars`."""
    width: float = Field(0.8, gt=0, le=1, description="Width of a group of bars, as a part of the room for it")
    gap: float = Field(0.1, ge=0, lt=1, description="Gap between the bars of a group, as a part of a bar")


class Bars3dChoices(_Model):
    """3D bars (`lbd.bars3d`); their look is `kwargs.bars3d`, the view `kwargs.view_init`, the heights'
    colour map `image.cmap` (a figure's `mappable.cmap`, D9)."""
    width: float = Field(0.8, gt=0, le=1, description="Width of a bar, as a part of its cell")
    phase_cmap: Cmap = Field("twilight", description="Colour map of a phase: a cyclic one")


class MatrixChoices(_Model):
    """Matrices (`lbd.matrix`); the cells' look is `kwargs.matrix_cells`, the numbers' `kwargs.matrix_numbers`."""
    cmap_signed: Cmap = Field("RdBu_r", description="Colour map of the range -1 to 1, white at zero")


class LbdChoices(_Model):
    """LBD's own choices (`lbd`): only what matplotlib has no setting for (plan 28a, rule 2)."""
    legend: LegendChoices = Field(default_factory=LegendChoices, description="The automatic legend")
    labels: LabelChoices = Field(default_factory=LabelChoices, description="Automatic axis labels")
    right_axis: RightAxisChoices = Field(default_factory=RightAxisChoices, description="The right-hand axis")
    colorbar: ColorbarChoices = Field(default_factory=ColorbarChoices, description="The colour bar")
    bars: BarsChoices = Field(default_factory=BarsChoices, description="Groups of bars")
    bars3d: Bars3dChoices = Field(default_factory=Bars3dChoices, description="3D bars")
    matrix: MatrixChoices = Field(default_factory=MatrixChoices, description="Matrices")


class QuantityStyle(_Model):
    """Fixed scales for one quantity, so plots from different files can be compared.

    Used under `Style.quantities`, keyed by a value name, `<value name>.<complex mode>`
    (e.g. `signal.db`) or a value label. Limits are in the value's own unit.
    """
    vmin: Optional[float] = Field(None, description="Lower limit, in the value's own unit. Empty: automatic")
    vmax: Optional[float] = Field(None, description="Upper limit, in the value's own unit. Empty: automatic")
    cmap: Optional[Cmap] = Field(None, description="Colour map for this quantity. Empty: image.cmap")
    scale: Literal["linear", "log"] = Field("linear", description="Linear or logarithmic colour scale / vertical axis")
    prefix: Optional[str] = Field(
        None, description="Fixed unit prefix, e.g. M for MHz, m for mV, '' for none. Empty: automatic")

    @field_validator("prefix")
    @classmethod
    def _known_prefix(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else normalize_prefix(v)

    @model_validator(mode="after")
    def _limits(self) -> "QuantityStyle":
        if self.vmin is not None and self.vmax is not None and not self.vmin < self.vmax:
            raise ValueError(f"vmin ({self.vmin:g}) must be smaller than vmax ({self.vmax:g})")
        if self.scale == "log" and self.vmin is not None and self.vmin <= 0:
            raise ValueError("a log scale needs vmin > 0")
        return self


# ---- kwargs: arguments of the calls LBD makes --------------------------------------------

# Arguments that need Python objects or reach outside the figure (a `url` becomes a link in an
# exported SVG or PDF): refused in every call
OBJECT_ARGUMENTS = frozenset({"transform", "path_effects", "picker", "url", "gid", "prop", "handler_map",
                              "bbox_transform", "draggable", "agg_filter", "clip_path", "clip_box", "figure", "axes",
                              "animated", "mouseover", "in_layout", "title_fontproperties", "fontproperties",
                              "font_properties", "usetex", "colorizer", "data", "sketch_params", "hatch_linewidth", "urls"})
OBJECT_REASON = "needs a Python object or reaches outside the figure"
OBJECT_WHY = OBJECT_REASON + ", so a style can't hold it"
OBJECT_WHY_VIEW = OBJECT_REASON + ", so a view can't hold it"    # a view's calls and kwargs (28a recheck R-10)


def _setters(cls: type) -> Tuple[FrozenSet[str], Dict[str, str]]:
    """(the properties `cls.set` takes, alias -> full name)."""
    from matplotlib.artist import ArtistInspector

    insp = ArtistInspector(cls)
    aliases = {a: full for full, names in insp.aliasd.items() for a in names}
    return frozenset(insp.get_setters()), aliases


def _parameters(fn: Any) -> FrozenSet[str]:
    return frozenset(n for n, p in inspect.signature(fn).parameters.items()
                     if n != "self" and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD))


class CallRule:
    """One call LBD makes whose arguments a style can give (`kwargs.<name>`).

    `names()`: its argument names (the call's own and its artist's properties); `rc_groups`: an
    argument `<group><name>` that is an rcParam is refused, naming it (one home for a setting);
    `passed`: what LBD passes itself (the data, colours from the data, the label …); `only`: when
    given, the only arguments taken."""

    def __init__(self, name: str, what: str, call: str, signature: Any = None, artist: Optional[str] = None,
                 rc_groups: Tuple[str, ...] = (), passed: FrozenSet[str] = frozenset(),
                 only: Optional[FrozenSet[str]] = None, same: Optional[Dict[str, str]] = None):
        self.name, self.what, self.call = name, what, call
        self._signature, self._artist = signature, artist
        self.rc_groups, self.passed, self.only, self.same = rc_groups, passed, only, dict(same or {})

    @functools.cached_property
    def _artist_class(self) -> Optional[type]:
        if self._artist is None:
            return None
        import importlib

        module, _, cls = self._artist.rpartition(".")
        return getattr(importlib.import_module(module), cls)

    @functools.cached_property
    def _names(self) -> Tuple[FrozenSet[str], Dict[str, str]]:
        if self.only is not None:
            return self.only, {}
        names: set = set()
        aliases: Dict[str, str] = {}
        if self._signature is not None:
            import importlib

            module, _, attr = self._signature.rpartition(".")
            obj: Any = importlib.import_module(module.split(":")[0])
            for part in (module.split(":")[1].split(".") if ":" in module else []) + [attr]:
                obj = getattr(obj, part)
            names |= _parameters(obj)
        if self._artist_class is not None:
            setters, aliases = _setters(self._artist_class)
            names |= setters
        return frozenset(names), {**aliases, **self.same}

    def names(self) -> FrozenSet[str]:
        return self._names[0] - self.passed - OBJECT_ARGUMENTS

    def allowed(self) -> List[str]:
        """The arguments a style may give to this call."""
        return sorted(n for n in self.names() if self.problem(n) is None)

    def spellings(self, arg: str) -> FrozenSet[str]:
        """`arg` and the other names matplotlib takes for the same setting (aliases: `lw` …)."""
        aliases = self._names[1]
        full = aliases.get(arg, arg)
        return frozenset({full, *(a for a, f in aliases.items() if f == full)})

    def problem(self, arg: Any, holder: str = "a style") -> Optional[Tuple[str, bool]]:
        """(why `arg` can't be given in `holder` ("a style", "a view"), whether a newer LBD might take it), or None."""
        where = f"kwargs.{self.name}"
        if not isinstance(arg, str):
            return f"{where}: argument names are text, not {type(arg).__name__}", False
        names = self._names[0]
        same = self.spellings(arg)
        if same & OBJECT_ARGUMENTS:
            return f"{where}.{arg}: {OBJECT_REASON}, so {holder} can't hold it", False
        if same & self.passed:
            return f"{where}.{arg}: LBD passes it itself to {self.call} (from the data and the view)", False
        import matplotlib

        if not (self.name == "legend" and arg == "loc"):        # D4: only the places beside the plot
            for group in self.rc_groups:
                key = next((f"{group}{a}" for a in sorted(same) if f"{group}{a}" in matplotlib.rcParams), None)
                if key:
                    return f"{where}.{arg}: it is matplotlib's rcParam '{key}': set it in rcparams", False
        if not (same & names):
            close = difflib.get_close_matches(arg, sorted(self.names()), n=1)
            return (f"{where}.{arg}: {self.call} has no argument {arg!r}"
                    + (f"; did you mean {close[0]!r}?" if close else ""), True)
        return None

    def value_problem(self, arg: str, value: Any) -> Optional[str]:
        """Why `value` can't be the argument `arg` (a known one), or None."""
        where = f"kwargs.{self.name}.{arg}"
        if not rcp._finite(value) or not _json_like(value):
            return f"{where}: {value!r} isn't a value a style file can hold (text, a finite number, true/false, a list)"
        check = KWARG_CHECKS.get((self.name, arg)) or KWARG_CHECKS.get(("*", arg))
        if check is not None:
            why = check(value)
            if why:
                return f"{where}: {why}"
            return None
        if self._artist_class is not None and arg in _setters(self._artist_class)[0]:
            try:
                _dummy(self._artist_class).set(**{arg: value})
            except Exception as e:                       # matplotlib's own check of the value
                return f"{where}: {e}"
        return None


def _json_like(v: Any) -> bool:
    if v is None or isinstance(v, (bool, int, float, str)):
        return True
    if isinstance(v, (list, tuple)):
        return all(_json_like(x) for x in v)
    if isinstance(v, Mapping):
        return all(isinstance(k, str) and _json_like(x) for k, x in v.items())
    return False


def _dummy(cls: type) -> Any:
    """A throw-away artist of `cls`, to let matplotlib check a value (`artist.set`)."""
    import numpy as np

    name = cls.__name__
    if name == "Line2D":
        return cls([], [])
    if name == "Rectangle":
        return cls((0, 0), 1, 1)
    if name == "PathCollection":
        return cls([])
    if name == "Poly3DCollection":
        return cls([])
    if name == "QuadMesh":
        return cls(np.zeros((2, 2, 2)))
    return cls()


def _number_in(lo: Optional[float], hi: Optional[float], whole: bool = False, open_lo: bool = False):
    def check(v: Any) -> Optional[str]:
        kind = "a whole number" if whole else "a number"
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (whole and not float(v).is_integer()):
            return f"{kind}, not {v!r}"
        if lo is not None and (v <= lo if open_lo else v < lo):
            return f"{kind} {'above' if open_lo else 'from'} {lo:g}" + (f" to {hi:g}" if hi is not None else "") + f", not {v!r}"
        if hi is not None and v > hi:
            return f"{kind} up to {hi:g}, not {v!r}"
        return None
    return check


def _numbers(n: Tuple[int, ...], lo: float, hi: float):
    def check(v: Any) -> Optional[str]:
        if not isinstance(v, (list, tuple)) or len(v) not in n or any(
                isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi for x in v):
            return f"{' or '.join(str(k) for k in n)} numbers from {lo:g} to {hi:g}, not {v!r}"
        return None
    return check


def _choice(*choices: Any):
    def check(v: Any) -> Optional[str]:
        return None if v in choices else f"one of {', '.join(repr(c) for c in choices)}, not {v!r}"
    return check


def _bool(v: Any) -> Optional[str]:
    return None if isinstance(v, bool) else f"true or false, not {v!r}"


def _text(v: Any) -> Optional[str]:
    return None if isinstance(v, str) else f"text, not {v!r}"


def _colour_check(v: Any) -> Optional[str]:
    import matplotlib.colors as mcolors

    if isinstance(v, (list, tuple)) and v and not all(isinstance(x, (int, float)) for x in v):
        bad = [x for x in v if not mcolors.is_color_like(x)]
        return f"{bad[0]!r} is not a colour" if bad else None
    return None if mcolors.is_color_like(v) else f"{v!r} is not a colour; use a name ('black') or hex ('#0072B2')"


def _fontsize(v: Any) -> Optional[str]:
    if isinstance(v, str):
        return None if v in ("xx-small", "x-small", "small", "medium", "large", "x-large", "xx-large", "smaller",
                             "larger") else f"a size in pt or a name such as 'medium', not {v!r}"
    lo, hi = rcp.FONT_SIZE_PT
    return _number_in(lo, hi)(v)


def _legend_loc(v: Any) -> Optional[str]:
    # null: no figure legend, the axes legend at the rcParam legend.loc (a style over one that puts
    # the legend beside the plot puts it back inside this way)
    if v is None or v in LEGEND_OUTSIDE:
        return None
    return (f"only the places beside the plot: {' or '.join(repr(x) for x in LEGEND_OUTSIDE)} (matplotlib's "
            f"figure legend), or null for the place inside the plot given by the rcParam legend.loc; not {v!r}")


def _sizes(v: Any) -> Optional[str]:
    if isinstance(v, (list, tuple)):
        return next((w for w in (_number_in(0, 10_000)(x) for x in v) if w), None)
    return _number_in(0, 10_000)(v)


# Checks of argument values LBD gives a meaning or bounds to ("*": in every call). Others are
# checked by setting them on an artist of the call's kind (matplotlib's own check), or at drawing.
KWARG_CHECKS: Dict[Tuple[str, str], Any] = {
    ("*", "alpha"): _number_in(0, 1),
    ("*", "linewidth"): _number_in(0, 50), ("*", "linewidths"): _number_in(0, 50),
    ("*", "edgecolor"): _colour_check, ("*", "edgecolors"): _colour_check,
    ("*", "facecolor"): _colour_check, ("*", "facecolors"): _colour_check,
    ("*", "zorder"): _number_in(-1000, 1000),
    ("scatter", "s"): _sizes,
    ("legend", "loc"): _legend_loc,
    ("legend", "bbox_to_anchor"): _numbers((2, 4), -1, 2),
    ("legend", "ncols"): _number_in(1, 20, whole=True),
    ("legend", "title"): _text, ("legend", "title_fontsize"): _fontsize,
    ("legend", "markerfirst"): _bool, ("legend", "reverse"): _bool,
    ("legend", "mode"): _choice("expand", None), ("legend", "alignment"): _choice("center", "left", "right"),
    ("legend", "scatteryoffsets"): lambda v: None if isinstance(v, (list, tuple)) and 1 <= len(v) <= 10 and all(
        isinstance(x, (int, float)) and 0 <= x <= 1 for x in v) else f"1 to 10 numbers from 0 to 1, not {v!r}",
    ("legend", "labelcolor"): lambda v: None if v in ("linecolor", "markerfacecolor", "markeredgecolor") else _colour_check(v),
    ("colorbar", "fraction"): _number_in(0, 1, open_lo=True), ("colorbar", "pad"): _number_in(0, 1),
    ("colorbar", "shrink"): _number_in(0, 1, open_lo=True), ("colorbar", "aspect"): _number_in(0, 1000, open_lo=True),
    ("colorbar", "location"): _choice("left", "right", "top", "bottom"),
    ("colorbar", "orientation"): _choice("vertical", "horizontal"),
    ("colorbar", "extend"): _choice("neither", "both", "min", "max"),
    ("colorbar", "extendrect"): _bool, ("colorbar", "drawedges"): _bool,
    ("colorbar", "spacing"): _choice("uniform", "proportional"),
    ("colorbar", "ticklocation"): _choice("auto", "left", "right", "top", "bottom"),
    ("colorbar", "format"): _text,
    ("colorbar", "ticks"): lambda v: None if isinstance(v, (list, tuple)) and len(v) <= 100 and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in v) else f"a list of at most 100 numbers, not {v!r}",
    ("colorbar", "anchor"): lambda v: None if isinstance(v, str) else _numbers((2,), 0, 1)(v),
    ("colorbar", "panchor"): lambda v: None if isinstance(v, str) or v is False else _numbers((2,), 0, 1)(v),
    ("colorbar", "extendfrac"): lambda v: None if v in (None, "auto") else (
        _numbers((1, 2), 0, 1)(v) if isinstance(v, (list, tuple)) else _number_in(0, 1)(v)),
    ("view_init", "elev"): _number_in(-360, 360), ("view_init", "azim"): _number_in(-360, 360),
    ("view_init", "roll"): _number_in(-360, 360),
    ("matrix_numbers", "fontsize"): _fontsize,
    ("matrix_cells", "shading"): _choice("flat", "nearest", "auto"),
}

# The calls LBD makes, one name per look (the heat map's and the matrix's pcolormesh differ)
CALLS: Dict[str, CallRule] = {r.name: r for r in (
    CallRule("scatter", "the points of a scatter plot", "Axes.scatter", "matplotlib.axes:Axes.scatter",
             "matplotlib.collections.PathCollection", rc_groups=("scatter.",),
             passed=frozenset({"x", "y", "c", "color", "facecolor", "cmap", "norm", "vmin", "vmax", "label",
                               "rasterized", "offsets", "array", "plotnonfinite", "clim", "offset_transform",
                               "paths"}), same={"sizes": "s"}),
    CallRule("colorbar", "the colour bar", "Figure.colorbar",
             only=frozenset({"location", "orientation", "fraction", "shrink", "aspect", "pad", "anchor", "panchor",
                             "extend", "extendfrac", "extendrect", "spacing", "ticks", "format", "drawedges",
                             "ticklocation"})),
    CallRule("legend", "the legend", "Axes.legend / Figure.legend", "matplotlib.legend:Legend.__init__",
             rc_groups=("legend.",), passed=frozenset({"parent", "handles", "labels", "ncol"})),
    CallRule("right_lines", "the curves on the right-hand axis", "Axes.plot", artist="matplotlib.lines.Line2D",
             passed=frozenset({"xdata", "ydata", "data", "label", "color"})),
    CallRule("bars", "the bars", "Axes.bar", "matplotlib.axes:Axes.bar", "matplotlib.patches.Rectangle",
             passed=frozenset({"x", "height", "width", "bottom", "align", "color", "facecolor", "label", "tick_label",
                               "xerr", "yerr", "ecolor", "capsize", "error_kw", "xy", "bounds", "y", "angle"})),
    CallRule("bars3d", "the 3D bars", "Poly3DCollection", artist="mpl_toolkits.mplot3d.art3d.Poly3DCollection",
             passed=frozenset({"verts", "facecolors", "facecolor", "color", "label", "array", "cmap", "norm",
                               "offsets", "paths", "sort_zpos", "zsort", "clim"})),
    CallRule("matrix_cells", "a matrix's cells", "Axes.pcolormesh", "matplotlib.axes:Axes.pcolormesh",
             "matplotlib.collections.QuadMesh", rc_groups=("pcolor.", "pcolormesh."),
             passed=frozenset({"C", "X", "Y", "norm", "cmap", "vmin", "vmax", "label", "rasterized", "array",
                               "coordinates", "clim", "offsets", "paths", "facecolor"})),
    CallRule("matrix_numbers", "the numbers in a matrix's cells", "Text", artist="matplotlib.text.Text",
             passed=frozenset({"x", "y", "text", "s", "position", "color", "horizontalalignment",
                               "verticalalignment", "label", "clip_on"})),
    CallRule("view_init", "the 3D view", "Axes3D.view_init", only=frozenset({"elev", "azim", "roll"})),
)}


def kwarg_problems(kwargs: Any, prefix: str = "kwargs", holder: str = "a style") -> List[Tuple[Tuple[str, ...], str, bool]]:
    """Problems of a style's `kwargs` (or of a view's: `holder` "a view"): (path, message, whether a newer LBD might take it)."""
    if not isinstance(kwargs, Mapping):
        return [((prefix,), f"{prefix} must be an object of calls ({', '.join(CALLS)}), not {type(kwargs).__name__}",
                 False)]
    out: List[Tuple[Tuple[str, ...], str, bool]] = []
    for call, args in kwargs.items():
        rule = CALLS.get(call) if isinstance(call, str) else None
        if rule is None:
            close = difflib.get_close_matches(str(call), list(CALLS), n=1)
            out.append(((prefix, str(call)), f"{prefix}.{call}: LBD makes no call of that name (it makes "
                        f"{', '.join(CALLS)})" + (f"; did you mean {close[0]!r}?" if close else ""), True))
            continue
        if not isinstance(args, Mapping):
            out.append(((prefix, call), f"{prefix}.{call} must be an object of {rule.call}'s arguments, not "
                        f"{type(args).__name__}", False))
            continue
        seen: Dict[FrozenSet[str], str] = {}
        for arg, value in args.items():
            same = rule.spellings(arg) if isinstance(arg, str) else frozenset()
            if same and same in seen:
                out.append(((prefix, call, str(arg)), f"{prefix}.{call}: both {seen[same]!r} and {arg!r} are given; "
                            "they are the same setting: give one", False))
                continue
            if same:
                seen[same] = arg
            found = rule.problem(arg, holder)
            if found:
                out.append(((prefix, call, str(arg)), found[0], found[1]))
                continue
            why = rule.value_problem(arg, value)
            if why:
                out.append(((prefix, call, arg), why, True))
    return out


def rcparams_problems(rc: Any) -> List[Tuple[Tuple[str, ...], str, bool]]:
    """Problems of a style's `rcparams`: (path, message, whether a newer LBD or matplotlib might take it)."""
    if not isinstance(rc, Mapping):
        return [(("rcparams",), f"rcparams must be an object of matplotlib settings, not {type(rc).__name__}", False)]
    out = []
    for key, value in rc.items():
        why = rcp.rcparam_problem(key)
        if why:
            newer = isinstance(key, str) and rcp.rcparam_class(key).kind in ("unknown", "unclassified")
            out.append((("rcparams", str(key)), f"rcparams.{key}: {why}", newer))
            continue
        why = _cached_value_problem(key, value)
        if why:
            out.append((("rcparams", key), why, True))
    return out


def _cached_value_problem(key: str, value: Any) -> Optional[str]:
    try:
        text = json.dumps(value, sort_keys=True, allow_nan=True)
    except (TypeError, ValueError):
        return rcp.value_problem(key, value)
    return _value_problem_of_text(key, text, type(value).__name__)


@functools.lru_cache(maxsize=4096)
def _value_problem_of_text(key: str, text: str, kind: str) -> Optional[str]:   # noqa: ARG001 - part of the key
    return rcp.value_problem(key, json.loads(text))


def _raise_entry_problems(problems: List[Tuple[Tuple[str, ...], str, bool]]) -> None:
    if problems:
        raise ValueError("; ".join(p[1] for p in problems))


class _CheckedRcParams(dict):
    """A style's `rcparams`: each setting is checked when it is set (`s.rcparams["font.size"] = 9`)."""

    def __setitem__(self, key: Any, value: Any) -> None:
        problems = rcparams_problems({key: value})
        if problems:
            raise StyleError(problems[0][1])
        super().__setitem__(key, value)

    def update(self, *args: Any, **kwargs: Any) -> None:
        for k, v in dict(*args, **kwargs).items():
            self[k] = v

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key not in self:
            self[key] = default
        return self[key]

    def __deepcopy__(self, memo: Dict[int, Any]) -> "_CheckedRcParams":
        out = _CheckedRcParams()
        dict.update(out, copy.deepcopy(dict(self), memo))
        return out


class _CheckedCall(dict):
    """One call's arguments in a style's `kwargs`, checked when set."""

    def __init__(self, call: str, *args: Any):
        super().__init__(*args)
        self.call = call

    def __setitem__(self, key: Any, value: Any) -> None:
        problems = kwarg_problems({self.call: {key: value}})
        if problems:
            raise StyleError(problems[0][1])
        super().__setitem__(key, value)

    def update(self, *args: Any, **kwargs: Any) -> None:
        for k, v in dict(*args, **kwargs).items():
            self[k] = v

    def __deepcopy__(self, memo: Dict[int, Any]) -> "_CheckedCall":
        return _CheckedCall(self.call, copy.deepcopy(dict(self), memo))

    def __reduce__(self):
        return (_CheckedCall, (self.call, dict(self)))


class _CheckedKwargs(dict):
    """A style's `kwargs`: a call added later is checked too (`s.kwargs["legend"] = {...}`)."""

    def __setitem__(self, key: Any, value: Any) -> None:
        problems = kwarg_problems({key: value})
        if problems:
            raise StyleError(problems[0][1])
        super().__setitem__(key, _CheckedCall(key, value))

    def __deepcopy__(self, memo: Dict[int, Any]) -> "_CheckedKwargs":
        out = _CheckedKwargs()
        for k, v in self.items():
            dict.__setitem__(out, k, copy.deepcopy(v, memo))
        return out


def _checked_rcparams(v: Dict[str, Any]) -> Dict[str, Any]:
    _raise_entry_problems(rcparams_problems(v))
    out = _CheckedRcParams()
    dict.update(out, v)
    return out


def _checked_kwargs(v: Dict[str, Any]) -> Dict[str, Any]:
    _raise_entry_problems(kwarg_problems(v))
    out = _CheckedKwargs()
    for call, args in v.items():
        dict.__setitem__(out, call, _CheckedCall(call, args))
    return out


# ---- the built-in style ---------------------------------------------------------------------


def _cycle_text(colours: List[str]) -> str:
    return "cycler('color', [" + ", ".join(repr(c) for c in colours) + "])"


# LBD's built-in style (the `default` preset): every rcParam LBD cares about, with matching widths
# (plan 28a, D6, D7). Journal figures for APS and AIP: one column 85 × 64 mm, Arial 10 pt, 600 dpi.
BUILTIN_RCPARAMS: Dict[str, Any] = {
    "figure.figsize": [85 * MM, 64 * MM],
    "figure.facecolor": "white",
    "savefig.dpi": 600,
    "font.family": ["Arial"],
    "font.size": 10.0,
    "mathtext.fontset": "dejavusans",
    "axes.facecolor": "white",
    "axes.edgecolor": "black",
    "axes.linewidth": 0.6,
    "axes.spines.top": True,
    "axes.spines.right": True,
    "axes.spines.bottom": True,
    "axes.spines.left": True,
    "axes.titlesize": "medium",
    "axes.titleweight": "normal",
    "axes.titlepad": 4.0,
    "axes.labelsize": "medium",
    "axes.labelpad": 3.0,
    "axes.prop_cycle": _cycle_text(DEFAULT_COLORS),
    "axes.grid": False,
    "axes.grid.which": "major",
    "axes.formatter.useoffset": False,
    "axes.formatter.use_mathtext": True,
    "axes.unicode_minus": True,
    "grid.linewidth": 0.5,
    "grid.color": "#b0b0b0",
    "grid.alpha": 0.5,
    "grid.linestyle": "-",
    "legend.frameon": False,
    "legend.loc": "best",
    "legend.fontsize": "medium",
    "lines.linewidth": 1.0,
    "lines.linestyle": "-",
    "lines.marker": "None",
    "lines.markersize": 3.5,
    "scatter.marker": "o",
    "scatter.edgecolors": "none",
    "image.cmap": "viridis",
    **{f"{t}.{k}": v for t in ("xtick", "ytick") for k, v in (
        ("direction", "in"), ("major.size", 3.5), ("major.width", 0.6), ("labelsize", "medium"),
        ("minor.visible", True), ("minor.size", 2.0), ("minor.width", 0.5), ("color", "black"))},
    "xtick.top": True,
    "ytick.right": True,
}
BUILTIN_KWARGS: Dict[str, Dict[str, Any]] = {
    "scatter": {"s": 6.25, "alpha": 0.6, "linewidths": 0},      # s: an area in pt² (a 2.5 pt dot)
    "colorbar": {"fraction": 0.05, "pad": 0.03},
    "legend": {},
    "right_lines": {"linestyle": "--"},                         # readable in greyscale
    "bars": {"edgecolor": "black", "linewidth": 0},
    "bars3d": {"edgecolors": "#00000040", "linewidths": 0.3, "alpha": 1.0},
    "matrix_cells": {"edgecolors": "white", "linewidth": 0.5},
    "matrix_numbers": {},
    "view_init": {"elev": 35, "azim": -50},
}
BUILTIN_DESCRIPTION = ("Journal figure for APS and AIP (Physical Review, Applied Physics Letters, …): one column "
                       "85 × 64 mm, Arial 10 pt for all text, 600 dpi, every line ≥ 0.5 pt, colours that stay apart "
                       "in greyscale. For a two-column figure set figure.figsize to [6.693, 2.520] (170 mm wide).")


class Style(_Model):
    """A complete LBD figure style (style version 4).

    - `rcparams`: matplotlib's settings by matplotlib's name and value (`"font.size": 9`);
    - `kwargs`: arguments of the calls LBD makes (`kwargs.scatter.s`, `kwargs.colorbar.pad`);
    - `lbd`: LBD's own choices (the automatic legend, the unit format …);
    - `quantities`: fixed scales per quantity.

    `Style()` without arguments is LBD's built-in style. Get one with
    [`lbd.plot.load_style`][lbd.plot.load_style]; a dict merges over the built-in style.

    Settings are checked when they are set: `s.rcparams["font.size"] = 500` raises
    `StyleError`, and so does a setting that doesn't exist.

    Examples
    --------
    >>> s = lp.load_style("thesis")
    >>> s.rcparams["figure.figsize"] = [170 / 25.4, 64 / 25.4]
    >>> s.save("thesis-wide.lbd.json")
    """
    lbd_style: int = Field(STYLE_VERSION, ge=1, description="Style format version (4)")
    name: Optional[str] = Field(None, description="Name of the style (presets and style files)")
    # the built-in style says what it is (plan 33 item 2): a style that writes none reads this one,
    # as it reads every other setting it doesn't write
    description: str = Field(BUILTIN_DESCRIPTION, description="Free text, e.g. what the style is for")
    rcparams: Annotated[Dict[str, Any], AfterValidator(_checked_rcparams)] = Field(
        default_factory=lambda: copy.deepcopy(BUILTIN_RCPARAMS), validate_default=True,
        json_schema_extra={"x-map-of": "rcparam"},
        description="matplotlib's settings (rcParams), by matplotlib's name and value, e.g. {\"font.size\": 9}")
    kwargs: Annotated[Dict[str, Dict[str, Any]], AfterValidator(_checked_kwargs)] = Field(
        default_factory=lambda: copy.deepcopy(BUILTIN_KWARGS), validate_default=True,
        json_schema_extra={"x-map-of": "call"},
        description="Arguments of the calls LBD makes, by call: " + ", ".join(CALLS))
    lbd: LbdChoices = Field(default_factory=LbdChoices, description="LBD's own choices")
    # Key: value name, "<value name>.<complex mode>" (e.g. "signal.db"), or value label.
    quantities: Dict[str, QuantityStyle] = Field(
        default_factory=dict,
        description="Fixed scales per quantity. Key: value name, `<value>.<complex mode>` (e.g. `signal.db`), or label")

    @field_validator("lbd_style")
    @classmethod
    def _version(cls, v: int) -> int:
        if v < STYLE_VERSION:
            raise ValueError(older_style_text(v))
        if v > STYLE_VERSION:
            _warn(f"this style was made for a newer LBD (style version {v}, this LBD reads {STYLE_VERSION}); "
                  "settings it doesn't know are ignored", StyleWarning)
        return v

    # -- what the drawing reads

    def rc(self, key: str) -> Any:
        """The value of the rcParam `key` this style draws with, as matplotlib takes it: the
        style's, else LBD's fixed value or matplotlib's own default (`rcParamsDefault`)."""
        if key in self.rcparams:
            return rcp.checked_value(key, self.rcparams[key])
        return rcp.default_value(key)

    def kw(self, call: str) -> Dict[str, Any]:
        """A copy of the style's arguments of LBD's call `call` (`{}` when it gives none)."""
        if call not in CALLS:
            raise KeyError(f"LBD makes no call {call!r}; its calls: {', '.join(CALLS)}")
        return copy.deepcopy(dict(self.kwargs.get(call, {})))

    @property
    def colors(self) -> List[Any]:
        """The colours of the property cycle (`axes.prop_cycle`), in order."""
        value = self.rcparams.get("axes.prop_cycle")
        return list(rcp.cycle_colours(value if isinstance(value, str) else None))

    @property
    def figsize(self) -> Tuple[float, float]:
        """The figure's size in inches (`figure.figsize`)."""
        w, h = self.rc("figure.figsize")
        return float(w), float(h)

    @property
    def size_mm(self) -> Tuple[float, float]:
        """The figure's size in mm (from `figure.figsize`)."""
        w, h = self.figsize
        return round(w * 25.4, 9), round(h * 25.4, 9)      # 85 mm, not 84.99999999999999

    @property
    def dpi(self) -> float:
        """The resolution of exports (`savefig.dpi`)."""
        return float(self.rc("savefig.dpi"))

    @property
    def font_size(self) -> float:
        """The font size in pt (`font.size`)."""
        return float(self.rc("font.size"))

    def to_rcparams(self, check_font: bool = True) -> Dict[str, Any]:
        """The rcParams LBD draws with: matplotlib's own defaults, LBD's fixed settings (layout,
        fonts in exports), and this style's `rcparams` over them.

        Use it to draw your own figure the way LBD does:
        `with matplotlib.rc_context(s.to_rcparams()): ...` (or simply `with lp.use(s):`).

        Parameters
        ----------
        check_font : bool
            Check that the font (`font.family`) is installed (default). Without the check,
            matplotlib would quietly draw with another font.

        Returns
        -------
        dict
            rcParam name → value.

        Raises
        ------
        StyleError
            The font isn't installed on this computer; the message lists fonts that are.
        """
        if check_font:
            check_font_installed(self.rc("font.family"))
        return rcp.drawing_rcparams(dict(self.rcparams))

    # -- files

    def save(self, path: Union[str, Path]) -> Path:
        """Write the complete style as a `.lbd.json` style file.

        Use it to keep a style next to a paper's data or to send it to someone: the file works
        on any computer (`style="thesis.lbd.json"`) and can be imported in the viewer.

        Parameters
        ----------
        path : str or path-like
            Output file, normally `<name>.lbd.json`.

        Returns
        -------
        pathlib.Path
        """
        path = Path(path)
        path.write_text(json.dumps(self.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Style":
        """Read a `.lbd.json` style file. `lp.load_style(path)` does the same.

        Complete or partial files are accepted; missing settings take the built-in style's.
        Settings this version doesn't know (a file from a newer LBD, or a typo) are left out
        with a `StyleWarning`.

        Raises
        ------
        OlderStyleError
            The file was made by an older LBD (no `lbd_style` 4): it is not read.
        StyleError
            Unreadable file or invalid settings.

        Warns
        -----
        StyleWarning
            Unknown settings were left out.
        """
        data = read_style_file(path)
        if is_older(data):
            raise OlderStyleError(older_style_text(data.get("lbd_style"), Path(path).name))
        return from_dict(data, unknown="warn", where=Path(path).name)

    def to_mplstyle(self) -> str:
        """The style's `rcparams` in matplotlib's `.mplstyle` format.

        Use it to give the style to people without LBD: `plt.style.use("file.mplstyle")` gives
        the same size, fonts, frame, ticks, colours and line widths. The arguments of LBD's calls
        (`kwargs`), LBD's own choices (`lbd`) and the fixed scales (`quantities`) are not
        matplotlib settings and are left out.

        Returns
        -------
        str
            The file content.
        """
        return rcp.to_mplstyle(dict(self.rcparams), title=self.name or "LBD style",
                               left_out="LBD's call arguments (kwargs), its own choices (lbd) and fixed scales "
                                        "(quantities) are not matplotlib settings and are not included.")

    def diff(self) -> Dict[str, Any]:
        """Only the settings that differ from the built-in style (how presets are stored).

        Returns
        -------
        dict
        """
        return deep_diff(self.model_dump(mode="json"), Style().model_dump(mode="json"))


# ---- .mplstyle -------------------------------------------------------------------------------


def from_mplstyle(text: str, where: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """The settings of an `.mplstyle` file as a style (`{"lbd_style": 4, "rcparams": …}`), and the
    lines that can't be used, each naming its setting and why (refused, set by LBD, unknown,
    invalid). Text values become JSON values by the kind of matplotlib's check (lists, numbers,
    true/false; a legend place as the text "(x, y)")."""
    rc, problems = rcp.from_mplstyle(text)
    if where:
        problems = [f"{where}: {p}" for p in problems]
    return {"lbd_style": STYLE_VERSION, "rcparams": rc}, problems


# ---- helpers -------------------------------------------------------------------------------


def deep_merge(base: Dict[str, Any], over: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """A copy of `base` with `over` merged in. Nested dicts merge; other values replace."""
    out = copy.deepcopy(dict(base))
    for k, v in (over or {}).items():
        if isinstance(v, Mapping) and isinstance(out.get(k), Mapping):
            out[k] = deep_merge(dict(out[k]), v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def deep_diff(value: Dict[str, Any], base: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in value.items():
        b = base.get(k)
        if isinstance(v, Mapping) and isinstance(b, Mapping) and v and b:
            d = deep_diff(dict(v), dict(b))
            if d:
                out[k] = d
        elif v != b:
            out[k] = copy.deepcopy(v)
    return out


GENERIC_FAMILIES = ("serif", "sans-serif", "monospace", "cursive", "fantasy")
ALWAYS_AVAILABLE_FONTS = ("DejaVu Sans", "DejaVu Serif")   # ship with matplotlib


@functools.lru_cache(maxsize=None)
def _font_problem(family: str) -> Optional[str]:
    """None if `family` can be drawn, else the error message (cached: the font lookup is slow)."""
    if family in GENERIC_FAMILIES:
        return None
    from matplotlib import font_manager

    try:
        font_manager.findfont(font_manager.FontProperties(family=family), fallback_to_default=False)
        return None
    except ValueError:
        pass
    installed = sorted({f.name for f in font_manager.fontManager.ttflist})
    similar = [n for n in difflib.get_close_matches(family, installed, n=4, cutoff=0.5)
               if n not in ALWAYS_AVAILABLE_FONTS]
    return (f"rcparams.font.family: the font {family!r} is not installed on this computer. Install it, "
            f"or use a font that is: {', '.join(ALWAYS_AVAILABLE_FONTS)} (always available)"
            + (f"; similar installed fonts: {', '.join(similar)}" if similar else "")
            + f"; or a generic family: {', '.join(GENERIC_FAMILIES[:3])}.")


def check_font_installed(family: Union[str, List[str], Tuple[str, ...]]) -> None:
    """Raise StyleError, naming the fonts that can be used instead, when no font of `family` (a
    name, or matplotlib's list of names tried in turn) is installed."""
    names = [family] if isinstance(family, str) else list(family)
    if not names:
        raise StyleError("rcparams.font.family is empty; give a font, e.g. [\"Arial\"]")
    if any(_font_problem(n) is None for n in names):
        return
    raise StyleError(_font_problem(names[0]))


def _problem_list(e: ValidationError) -> List[Dict[str, str]]:
    """Each problem with the setting's path, for an editor to mark its place: [{path, message}]."""
    return [{"path": ".".join(str(p) for p in err["loc"]), "message": _message(err)} for err in e.errors()]


def _message(err: Mapping[str, Any]) -> str:
    msg = err["msg"]
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, "):]
    if err.get("type") == "extra_forbidden":
        msg = "unknown setting" + _suggestion(tuple(err["loc"]))
    return msg


def _fields_at(loc: Tuple[Any, ...]) -> List[str]:
    """The settings a model has at the place of `loc`'s last part (for a suggestion)."""
    model: Any = Style
    parts = list(loc[:-1])
    while parts:
        part = parts.pop(0)
        fields = getattr(model, "model_fields", {})
        if model is Style and part == "quantities":
            model = QuantityStyle               # a map of them: the next part is the quantity's key
            if parts:
                parts.pop(0)
            continue
        ann = fields[part].annotation if part in fields else None
        model = ann if isinstance(ann, type) and issubclass(ann, BaseModel) else None
        if model is None:
            return []
    return list(getattr(model, "model_fields", {}))


def _suggestion(loc: Tuple[Any, ...]) -> str:
    fields = _fields_at(loc)
    close = difflib.get_close_matches(str(loc[-1]), fields, n=1) if fields else []
    hint = f"; did you mean '{'.'.join(str(p) for p in loc[:-1] + (close[0],))}'?" if close else ""
    if len(loc) == 1 and loc[0] in OLDER_SECTIONS:
        hint += ("; it is a part of an older LBD's style (version 3), which is no longer read: matplotlib's own "
                 "settings now go in rcparams (e.g. \"figure.figsize\", \"font.size\")")
    return hint


OLDER_SECTIONS = ("figure",)     # the top-level part of a version-3 style this version doesn't have


def _problems(e: ValidationError) -> str:
    parts = []
    for err in e.errors():
        loc = ".".join(str(p) for p in err["loc"])
        msg = _message(err)
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts)


def _get_path(data: Any, path: Tuple[str, ...]) -> Any:
    for key in path:
        data = data[key]
    return data


def _set_path(data: Dict[str, Any], path: Tuple[str, ...], value: Any) -> None:
    for key in path[:-1]:
        data = data.setdefault(key, {})
    data[path[-1]] = copy.deepcopy(value)


def _pop_path(data: Dict[str, Any], path: Tuple[str, ...]) -> None:
    """Remove `path` from `data`, and the mappings it leaves empty."""
    parents = [data]
    for key in path[:-1]:
        parents.append(parents[-1][key])
    del parents[-1][path[-1]]
    for i in range(len(path) - 2, -1, -1):
        if parents[i + 1]:
            break
        del parents[i][path[i]]


def _given_leaf(data: Mapping[str, Any], err: Mapping[str, Any]) -> Optional[Tuple[str, ...]]:
    """The path of the setting in `data` a validation error is about, or None when the error
    isn't about one value `data` gives (e.g. about a whole section, or about the base). An
    unknown setting is about its whole value, a section too."""
    loc = tuple(err["loc"])
    path: List[str] = []
    node: Any = data
    for part in loc:
        if not (isinstance(node, Mapping) and isinstance(part, str) and part in node):
            break
        path.append(part)
        node = node[part]
    if not path:
        return None
    if err.get("type") == "extra_forbidden" and len(path) == len(loc):
        return tuple(path)
    if isinstance(node, Mapping):
        return None
    return tuple(path)


def entry_problems(data: Mapping[str, Any]) -> List[Tuple[Tuple[str, ...], str, bool]]:
    """Problems of a (partial) style's `rcparams` and `kwargs` entries: (path, message, whether a
    newer LBD or matplotlib might take it, so it is kept in a stored preset)."""
    out = []
    if "rcparams" in data:
        out += rcparams_problems(data["rcparams"])
    if "kwargs" in data:
        out += kwarg_problems(data["kwargs"])
    return out


def split_unusable(data: Mapping[str, Any], base: Optional[Dict[str, Any]] = None
                   ) -> Tuple[Style, Dict[str, Any], List[str]]:
    """Split a style read from a file or preset into what this LBD can use and what it can't.

    Returns (style, kept, problems): the complete Style made of the usable part merged over `base`
    (or the built-in style); `kept`, the part a newer LBD or matplotlib may use (settings this
    version doesn't know, values it can't take, `rcparams` this matplotlib doesn't have), in the
    shape of `data`, so a save can write it back unchanged; and one text per problem, naming the
    setting. Settings refused on purpose (a refused rcParam, an argument LBD passes itself) are
    left out and not kept. A problem that isn't about one value `data` gives (values that don't
    fit together, e.g. a fixed scale's vmin above its vmax) still raises StyleError.
    """
    style, kept, problems, _ = _split(data, base)
    return style, kept, problems


def _split(data: Mapping[str, Any], base: Optional[Dict[str, Any]]
           ) -> Tuple[Style, Dict[str, Any], List[str], Dict[str, Any]]:
    """`split_unusable`, and the usable part of `data` itself (last)."""
    problems: List[str] = []
    kept: Dict[str, Any] = {}
    usable = copy.deepcopy(dict(data))
    usable.pop("lbd_style", None)
    for path, msg, keep in entry_problems(usable):
        problems.append(msg)
        try:
            value = _get_path(usable, path)
        except (KeyError, TypeError):
            continue
        if keep:
            _set_path(kept, path, value)
        _pop_path(usable, path)
    start = base or Style().model_dump(mode="json")
    for _ in range(100):           # each round leaves out at least one value
        try:
            return Style.model_validate(deep_merge(start, usable)), kept, problems, usable
        except ValidationError as e:
            paths = []
            for err in e.errors():
                path = _given_leaf(usable, err)
                if path is None:
                    raise StyleError(f"invalid style: {_problems(e)}") from None
                if path not in paths:
                    paths.append(path)
                    problems.append(f"'{'.'.join(path)}' ({_get_path(usable, path)!r}: {_message(err)})")
            for path in paths:
                _set_path(kept, path, _get_path(usable, path))
                _pop_path(usable, path)
    raise StyleError("invalid style: too many settings this version can't use")  # pragma: no cover


def _only_unknown(data: Any, model: Any = None) -> Dict[str, Any]:  # noqa: ARG001 - the viewer's call shape
    """The part of a stored style a newer LBD or matplotlib may use and this one can't (kept by
    saves). `{}` when there is none, or when the style is invalid in a way that isn't about one value."""
    if not isinstance(data, Mapping):
        return {}
    try:
        return _split(data, None)[1]
    except StyleError:
        return {}


def _strip_unknown(data: Any, model: Any = None) -> Any:  # noqa: ARG001 - the viewer's call shape
    """The part of a stored style this LBD can use (without what `_only_unknown` keeps and
    without refused settings)."""
    if not isinstance(data, Mapping):
        return data
    try:
        return _split(data, None)[3]
    except StyleError:
        return dict(data)


def from_dict(data: Optional[Mapping[str, Any]], base: Optional[Dict[str, Any]] = None,
              unknown: str = "error", where: str = "") -> Style:
    """A complete Style from a (partial) dict, merged over `base` or the built-in style.

    unknown="error": a setting that doesn't exist, or a value it can't take, raises StyleError
    (direct input: a typo). Its `problems` list each one's path and message, for an editor.
    unknown="warn": such a setting is left out with a StyleWarning naming it (styles read from
    files and presets, which a newer LBD may have written); the value underneath is used.

    A dict with `lbd_style` below 4 is a style of an older LBD and raises OlderStyleError (a dict
    without `lbd_style` is taken as this version's: code that passes settings directly).
    """
    if unknown not in ("error", "warn"):
        raise ValueError("unknown must be 'error' or 'warn'")
    if data is None:
        data = {}
    if not isinstance(data, Mapping):
        raise StyleError(f"a style must be a JSON object (dict), not {type(data).__name__}")
    version = data.get("lbd_style")
    if version is not None and (isinstance(version, bool) or not isinstance(version, int)):
        raise StyleError(f"lbd_style is the style's version, a whole number (4), not {version!r}")
    if version is not None and version < STYLE_VERSION:
        raise OlderStyleError(older_style_text(version, where))
    base = base or Style().model_dump(mode="json")
    both = _both_legend_places(data, base)
    if both and unknown == "error":
        err = StyleError(f"invalid style: {both}")
        err.problems = [{"path": "kwargs.legend.loc", "message": both}]
        raise err
    data = _legend_place_over(data, base)
    if unknown == "warn":
        style, _, problems = split_unusable(data, base)
        if problems:
            _warn(f"{where + ': ' if where else ''}style setting(s) or values this version of LBD can't use "
                  f"(a newer LBD may have written them), ignored: {'; '.join(problems)}", StyleWarning)
        return style
    found = entry_problems(data)
    if found:
        err = StyleError(f"invalid style: {'; '.join(p[1] for p in found)}")
        err.problems = [{"path": ".".join(p[0]), "message": p[1]} for p in found]
        raise err
    merged = deep_merge(base, data)
    return validate(merged)


# ---- the legend's place: inside (the rcParam legend.loc) or beside the plot (kwargs.legend.loc, D4) ----


def _legend_places(data: Mapping[str, Any], base: Mapping[str, Any]) -> Tuple[bool, bool]:
    """Which places one layer (`data`, over `base`) gives the legend: (inside, beside). Inside: an
    rcParam `legend.loc` other than the one under it; beside: a `kwargs.legend.loc` other than null."""
    rc = _part(data, "rcparams")
    under = _part(base, "rcparams").get("legend.loc")
    inside = "legend.loc" in rc and rc["legend.loc"] != under
    beside = _part(_part(data, "kwargs"), "legend").get("loc") is not None
    return inside, beside


def _part(data: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    """`data[key]` when it is an object, else an empty one (a wrong type is said where it is checked)."""
    value = data.get(key)
    return value if isinstance(value, Mapping) else {}


def _both_legend_places(data: Mapping[str, Any], base: Mapping[str, Any]) -> Optional[str]:
    """D4: one style giving the legend a place inside the plot and one beside it is refused,
    naming both (a layer over another that puts it elsewhere is not "both": the upper one wins)."""
    inside, beside = _legend_places(data, base)
    if not (inside and beside):
        return None
    return (f"rcparams.legend.loc ({data['rcparams']['legend.loc']!r}, inside the plot) and kwargs.legend.loc "
            f"({data['kwargs']['legend']['loc']!r}, beside the plot) are both given; keep one: remove "
            "kwargs.legend.loc (or set it to null) for the place inside, or remove legend.loc for the place beside")


def _legend_place_over(data: Mapping[str, Any], base: Mapping[str, Any]) -> Mapping[str, Any]:
    """A layer that puts the legend inside the plot (`legend.loc`), over one that puts it beside the
    plot (`kwargs.legend.loc`), wins: `kwargs.legend.loc` becomes null in the merge (lane E's rule:
    null is "the axes legend at legend.loc"). A layer that puts it beside the plot wins by itself."""
    inside, beside = _legend_places(data, base)
    base_beside = _part(_part(base, "kwargs"), "legend").get("loc") is not None
    kwargs = data.get("kwargs", {})
    if not inside or beside or not base_beside or not isinstance(kwargs, Mapping):
        return data
    legend = kwargs.get("legend", {})
    if not isinstance(legend, Mapping) or "loc" in legend:
        return data
    if rcp.value_problem("legend.loc", data["rcparams"]["legend.loc"]):
        return data                                        # an unusable place: said where it is checked
    return {**data, "kwargs": {**kwargs, "legend": {**legend, "loc": None}}}


def validate(data: Dict[str, Any]) -> Style:
    """A Style from a complete dict; StyleError (naming the setting) if anything is invalid."""
    try:
        return Style.model_validate(data)
    except ValidationError as e:
        older = [err for err in e.errors() if tuple(err["loc"]) == ("lbd_style",)
                 and str(err["msg"]).startswith("Value error, ") and "older LBD" in err["msg"]]
        if older:
            raise OlderStyleError(_message(older[0])) from None
        err = StyleError(f"invalid style: {_problems(e)}")
        err.problems = _problem_list(e)
        raise err from None


def read_style_file(path: Union[str, Path]) -> Dict[str, Any]:
    """The JSON object in a style file; StyleError if it can't be read or isn't an object."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise StyleError(f"style file not found: {path}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise StyleError(f"{path.name} is not a valid style file (JSON): {e}") from None
    except OSError as e:
        raise StyleError(f"can't read the style file {path}: {e.strerror or e}") from None
    if not isinstance(data, dict):
        raise StyleError(f"{path.name}: a style file must contain a JSON object")
    return data


# ---- the catalogue (for the forms) ------------------------------------------------------------

# The common settings first, in LBD's words (plan 28a §6); every other one by search
COMMON_RCPARAMS: Dict[str, str] = {
    "figure.figsize": "Width and height", "font.family": "Font", "font.size": "Font size",
    "savefig.dpi": "Resolution of exports (dpi)", "lines.linewidth": "Line width", "lines.marker": "Markers",
    "lines.markersize": "Marker size", "axes.linewidth": "Frame width", "axes.edgecolor": "Frame colour",
    "axes.prop_cycle": "Colours", "axes.grid": "Grid", "xtick.direction": "Ticks in or out (x)",
    "ytick.direction": "Ticks in or out (y)", "legend.loc": "Legend place", "legend.frameon": "Legend frame",
    "legend.fontsize": "Legend text size", "image.cmap": "Colour map", "axes.titlesize": "Title size",
    "axes.labelsize": "Axis label size",
}


def kwargs_catalogue() -> List[Dict[str, Any]]:
    """Each call LBD makes whose arguments a style can give: its name, what it draws, the
    matplotlib call, its arguments (those a style may give), the built-in ones, and the rcParam
    groups that hold some of its settings instead."""
    return [{"call": r.name, "what": r.what, "matplotlib": r.call, "arguments": r.allowed(),
             "builtin": BUILTIN_KWARGS.get(r.name, {}), "rc_groups": [g.rstrip(".") for g in r.rc_groups]}
            for r in CALLS.values()]


def catalogue() -> Dict[str, Any]:
    """Everything a style form needs (plan 28a §6): every rcParam (`rcparams.rcparams_catalogue`,
    with the common ones marked in LBD's words), the calls' arguments (`kwargs_catalogue`), and
    the schema of LBD's own parts (`lbd`, `quantities`)."""
    rc = rcp.rcparams_catalogue(BUILTIN_RCPARAMS)
    for item in rc:
        if item["key"] in COMMON_RCPARAMS:
            item["common"] = COMMON_RCPARAMS[item["key"]]
    schema = Style.model_json_schema()
    return {"version": STYLE_VERSION, "rcparams": rc, "kwargs": kwargs_catalogue(),
            "lbd_schema": schema, "builtin": Style().model_dump(mode="json")}
