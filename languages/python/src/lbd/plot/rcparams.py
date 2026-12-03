"""matplotlib's own settings (rcParams) in an LBD style: which ones a style may set, their checks.

A style's `rcparams` part holds matplotlib settings by matplotlib's name, in matplotlib's value
(plan 28a, rule 1). Every rcParam of the supported matplotlib versions has a class here:

- **allowed**: a style may set it; matplotlib's own check, then LBD's bounds (`BOUNDS`);
- **refused**, with the reason: settings that could run programs or name files, settings of the
  program rather than the figure, global or computer-dependent ones, and the layout and export
  LBD controls itself;
- **set by LBD**: LBD sets it for every figure (`LBD_FIXED`).

A key matplotlib has that isn't classified here (a newer matplotlib) is refused, saying so; a test
fails while the installed matplotlib has such a key.

`axes.prop_cycle` is read by LBD before matplotlib (`cycler_problem`): matplotlib's own check of
a text such as `cycler('color', ['k']) * 100000000` runs for minutes and fills the memory of the
process that checks it (LBD Viewer checks styles in its server).

LBD draws from matplotlib's own defaults (`rcParamsDefault`), not from the computer's
`matplotlibrc` or a style used earlier in the session: `drawing_rcparams` is the base.
"""

from __future__ import annotations

import ast
import difflib
import functools
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MM = 1 / 25.4


@dataclass(frozen=True)
class RcClass:
    """The class of one rcParam: `kind` is "allowed", "refused", "set_by_lbd", "unclassified"
    or "unknown" (matplotlib has no such setting); `why` says why it isn't allowed."""
    kind: str
    why: str = ""
    category: str = ""          # for refused ones: program, global, layout, interactive


# ---- the classes ---------------------------------------------------------------------

PROGRAM = ("can't be set by a style: it could run programs or read and write files, or it is a setting of the "
           "program rather than of the figure")
GLOBAL = ("can't be set by a style: it depends on the computer or changes the program's dates for every figure, "
          "so the same file would draw differently elsewhere")
LAYOUT = ("can't be set by a style: LBD lays out and saves every figure itself, so that LBD Viewer's export, "
          "lp.save and a savefig give the same file")
INTERACTIVE = "can't be set by a style: it is for interactive windows only, which LBD's figures don't have"

# (key or group ending in ".", category, reason); checked after ALLOWED_KEYS
REFUSED: Tuple[Tuple[str, str, str], ...] = (
    ("figure.hooks", "program", PROGRAM + " (it names Python functions that run when a figure is made)"),
    ("text.usetex", "program", PROGRAM + " (it runs LaTeX)"),
    ("text.latex.", "program", PROGRAM + " (LaTeX)"),
    ("pgf.", "program", PROGRAM + " (LaTeX)"),
    ("animation.", "program", PROGRAM),
    ("backend", "program", PROGRAM),
    ("backend_fallback", "program", PROGRAM),
    ("interactive", "program", PROGRAM),
    ("toolbar", "program", PROGRAM),
    ("keymap.", "program", PROGRAM),
    ("webagg.", "program", PROGRAM),
    ("tk.", "program", PROGRAM),
    ("macosx.", "program", PROGRAM),
    ("_internal.", "program", PROGRAM),
    ("docstring.", "program", PROGRAM),
    ("path.effects", "program", PROGRAM + " (it takes Python objects)"),
    ("figure.raise_window", "program", PROGRAM),
    ("figure.max_open_warning", "program", PROGRAM),
    ("timezone", "global", GLOBAL),
    ("date.converter", "global", GLOBAL),
    ("date.epoch", "global", GLOBAL),
    ("axes.formatter.use_locale", "global", GLOBAL),
    ("figure.constrained_layout.", "layout", LAYOUT),
    ("figure.autolayout", "layout", LAYOUT),
    ("figure.subplot.", "layout", LAYOUT),
    ("figure.dpi", "layout", LAYOUT + "; the resolution of exports is savefig.dpi"),
    ("figure.frameon", "layout", LAYOUT + "; for a figure without its background set figure.facecolor to 'none'"),
    ("savefig.", "layout", LAYOUT + "; the resolution of exports is savefig.dpi"),
    ("svg.", "layout", LAYOUT),
    ("pdf.", "layout", LAYOUT),
    ("ps.", "layout", LAYOUT),
    ("axes3d.mouserotationstyle", "interactive", INTERACTIVE),
    ("axes3d.snap_rotation", "interactive", INTERACTIVE),
    ("axes3d.trackballborder", "interactive", INTERACTIVE),
    ("axes3d.trackballsize", "interactive", INTERACTIVE),
)
# Exceptions inside a refused group, allowed
ALLOWED_KEYS = frozenset({"savefig.dpi"})
# Groups (ending in ".") and single keys a style may set
ALLOWED: Tuple[str, ...] = (
    "font.", "mathtext.", "lines.", "markers.", "patch.", "hatch.", "axes.", "axes3d.", "polaraxes.", "xaxis.",
    "yaxis.", "xtick.", "ytick.", "grid.", "legend.", "image.", "contour.", "errorbar.", "boxplot.", "scatter.",
    "pcolor.", "pcolormesh.", "hist.", "date.autoformatter.", "date.interval_multiples",
    "figure.figsize", "figure.facecolor", "figure.edgecolor", "figure.labelsize", "figure.labelweight",
    "figure.titlesize", "figure.titleweight",
    "text.color", "text.antialiased", "text.hinting", "text.hinting_factor", "text.kerning_factor",
    "text.language", "text.parse_math",
    "path.simplify", "path.simplify_threshold", "path.snap", "path.sketch", "agg.path.chunksize",
)
# What LBD sets for every figure (not part of a style)
LBD_FIXED: Dict[str, Any] = {
    "figure.constrained_layout.use": True,   # LBD's layout: labels are never cut at the figure's edge
    "svg.fonttype": "path",                  # text as outlines: the same picture on every computer
    "pdf.fonttype": 42,                      # embedded TrueType fonts, as journals require
    "ps.fonttype": 42,
}
SET_BY_LBD_WHY = "LBD sets it for every figure: a style can't change it"


def _matches(key: str, pattern: str) -> bool:
    return key.startswith(pattern) if pattern.endswith(".") else key == pattern


@functools.lru_cache(maxsize=None)
def _pathlike(key: str) -> bool:
    import matplotlib

    return getattr(matplotlib.rcParams.validate.get(key), "__name__", "") == "_validate_pathlike"


@functools.lru_cache(maxsize=None)
def rcparam_class(key: str) -> RcClass:
    """The class of the rcParam `key` (see the module's docstring)."""
    import matplotlib

    if key not in matplotlib.rcParams:
        close = difflib.get_close_matches(key, list(matplotlib.rcParams), n=1)
        return RcClass("unknown", f"matplotlib {matplotlib.__version__} has no setting '{key}'"
                       + (f"; did you mean '{close[0]}'?" if close else ""))
    if key in LBD_FIXED:
        return RcClass("set_by_lbd", SET_BY_LBD_WHY)
    if _pathlike(key):
        return RcClass("refused", PROGRAM + " (it names a file or a program on the computer)", "program")
    if key in ALLOWED_KEYS:
        return RcClass("allowed")
    for pattern, category, why in REFUSED:
        if _matches(key, pattern):
            return RcClass("refused", why, category)
    if any(_matches(key, p) for p in ALLOWED):
        return RcClass("allowed")
    return RcClass("unclassified", f"this LBD doesn't know matplotlib's setting '{key}' yet (it is new in matplotlib "
                                   f"{matplotlib.__version__}), so a style can't set it")


def rcparam_problem(key: Any) -> Optional[str]:
    """Why `key` can't be set in a style's `rcparams`, or None."""
    if not isinstance(key, str):
        return f"rcparams keys are matplotlib setting names (text), not {type(key).__name__}"
    c = rcparam_class(key)
    return None if c.kind == "allowed" else c.why


# ---- axes.prop_cycle: read by LBD before matplotlib ------------------------------------

CYCLE_MOST = 100           # entries of a property cycle
CYCLE_TEXT_MOST = 20_000   # characters
CYCLE_HOW = ("write it as matplotlib's text, e.g. \"cycler('color', ['#000000', '#0072B2'])\": cycler(...) or "
             "concat(...) of written-out lists, joined with + or * between cyclers, repeated (2 * ...) or "
             "sliced ([::2])")


class _NotACycle(ValueError):
    pass


class _TooLong(_NotACycle):
    """More than CYCLE_MOST entries, found before matplotlib makes them."""


def _at_most(n: int) -> int:
    """`n` entries, or _TooLong: every step of a cycle's text is checked (a slice of a huge
    product would still make the product first)."""
    if n > CYCLE_MOST:
        raise _TooLong(f"the property cycle has {n:,} entries; at most {CYCLE_MOST}")
    return n


def _whole(node: ast.AST) -> Optional[int]:
    """A whole number written in the text (5, -1), or None."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _whole(node.operand)
        return None if inner is None else -inner
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    return None


def _literal_list(node: ast.AST, depth: int = 0) -> int:
    """The length of a written-out list (of texts, numbers, or such lists), else _NotACycle. A
    cycler's values may also be one text, a list of its letters: cycler('color', 'rgb')."""
    if depth == 0 and isinstance(node, ast.Constant) and isinstance(node.value, str):
        if len(node.value) > CYCLE_MOST:
            raise _NotACycle(f"a text of values has {len(node.value)} letters; at most {CYCLE_MOST}")
        return len(node.value)
    if not isinstance(node, (ast.List, ast.Tuple)):
        raise _NotACycle("a cycler's values must be a written-out list, e.g. ['#000000', '#0072B2']")
    if len(node.elts) > CYCLE_MOST:
        raise _NotACycle(f"a list has {len(node.elts)} entries; at most {CYCLE_MOST}")
    for e in node.elts:
        if isinstance(e, (ast.List, ast.Tuple)) and depth < 2:
            _literal_list(e, depth + 1)
        elif isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub) and isinstance(e.operand, ast.Constant) \
                and isinstance(e.operand.value, (int, float)):
            pass
        elif not (isinstance(e, ast.Constant) and isinstance(e.value, (str, int, float, bool, type(None)))):
            raise _NotACycle("a cycler's list may hold only texts and numbers")
    return len(node.elts)


def _cycle_length(node: ast.AST) -> int:
    """How many entries the cycle written as `node` has, without making it; _NotACycle for anything
    but cycler(...) and concat(...) of written-out lists, + and * between them, a whole number
    times one (repeated) and a slice of one ([1:], [::2])."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for times, other in ((node.left, node.right), (node.right, node.left)):
            n = _whole(times)
            if n is not None:
                if not 1 <= n <= CYCLE_MOST:
                    raise _NotACycle(f"a cycle can be repeated 1 to {CYCLE_MOST} times, not {n}")
                return _at_most(_cycle_length(other) * n)
        return _at_most(_cycle_length(node.left) * _cycle_length(node.right))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _cycle_length(node.left), _cycle_length(node.right)
        if a != b:
            raise _NotACycle(f"cyclers joined with + must be of the same length ({a} and {b})")
        return a
    if isinstance(node, ast.Subscript):
        part = node.slice
        if not isinstance(part, ast.Slice):
            raise _NotACycle("a cycle can be cut only with a slice, e.g. [1:] or [::2]")
        ends = [None if x is None else _whole(x) for x in (part.lower, part.upper, part.step)]
        if any(x is None and y is not None for x, y in zip(ends, (part.lower, part.upper, part.step))):
            raise _NotACycle("a slice of a cycle takes whole numbers, e.g. [1:] or [::2]")
        if ends[2] == 0:
            raise _NotACycle("a slice's step can't be 0")
        return len(range(_cycle_length(node.value))[slice(*ends)])
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("cycler", "concat"):
        if any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords):
            raise _NotACycle("* and ** can't be used inside cycler(...)")
        if node.func.id == "concat":
            if len(node.args) != 2 or node.keywords:
                raise _NotACycle("concat(...) takes two cyclers")
            return _at_most(_cycle_length(node.args[0]) + _cycle_length(node.args[1]))
        if node.keywords:
            if node.args:
                raise _NotACycle("give cycler('key', [...]) or cycler(key=[...]), not both")
            lengths = {_literal_list(k.value) for k in node.keywords}
            if len(lengths) > 1:
                raise _NotACycle("the lists in one cycler(...) must be of the same length")
            return lengths.pop()
        if len(node.args) == 2:
            key = node.args[0]
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                raise _NotACycle("a cycler's first argument is the property's name as text, e.g. 'color'")
            return _literal_list(node.args[1])
        if len(node.args) == 1:
            return _cycle_length(node.args[0])
        raise _NotACycle("cycler(...) takes a property's name and a list")
    raise _NotACycle("only cycler(...) and concat(...) can be used")


def cycler_problem(text: Any) -> Optional[str]:
    """Why `text` can't be an `axes.prop_cycle`, or None. LBD's own reading, before matplotlib's:
    only cycler(...) / concat(...) of written-out lists (or a text of letters), + and * between
    cyclers, a whole number times one (1 to CYCLE_MOST) and slices, at most CYCLE_MOST entries at
    every step; then matplotlib's check."""
    if not isinstance(text, str):
        return f"a property cycle is text; {CYCLE_HOW}"
    return _cycler_text_problem(text)


@functools.lru_cache(maxsize=256)
def _cycler_text_problem(text: str) -> Optional[str]:
    if len(text) > CYCLE_TEXT_MOST:
        return f"the property cycle is {len(text):,} characters long; at most {CYCLE_TEXT_MOST:,}"
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        return f"{text!r} can't be read ({e.msg}); {CYCLE_HOW}"
    try:
        n = _cycle_length(tree.body)
    except _TooLong as e:
        return str(e)
    except _NotACycle as e:
        return f"{text!r}: {e}; {CYCLE_HOW}"
    if n > CYCLE_MOST:
        return f"the property cycle has {n:,} entries; at most {CYCLE_MOST}"
    if n < 1:
        return "the property cycle is empty; give at least one entry"
    import matplotlib

    try:
        cycle = matplotlib.rcParams.validate["axes.prop_cycle"](text)
    except (ValueError, TypeError) as e:
        return str(e)
    refs = [c for c in cycle.by_key().get("color", []) if isinstance(c, str) and re.fullmatch(r"C\d+", c)]
    if refs:
        return (f"{', '.join(repr(c) for c in refs)} refers to the colour cycle itself, so it can't be one of its "
                "colours; give the colour ('black', '#0072B2')")
    return None


def cycler_for_mplstyle(text: str) -> str:
    """The cycle's text with '#' left out of hex colours: in an .mplstyle file '#' starts a comment."""
    tree = ast.parse(text.strip(), mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and re.fullmatch(r"#[0-9a-fA-F]{3,8}", node.value):
            node.value = node.value[1:]
    return ast.unparse(tree)


# ---- axes.prop_cycle as a table of entries (plan 29, item 5) ---------------------------------
#
# Whatever way a cycle is written (cycler(...) + cycler(...), a product, 2 * ..., a slice,
# concat(...)), matplotlib makes it a list of entries, each with the same properties: the
# curves take them in turn. The forms show and edit that list; it is written back in one plain
# form, cycler('color', [...]) + cycler('linestyle', [...]) + …

# The properties a cycle may set (matplotlib's own list, `rcsetup._prop_validators`), each with its
# short name and the rcParam whose input and bounds a form uses for it ("" for none). A property a
# newer matplotlib adds is at worst a text column: `cycle_properties` lists every one it has.
CYCLE_PROPERTIES: Tuple[Tuple[str, str, str], ...] = (
    ("color", "c", "lines.color"), ("facecolor", "fc", "lines.color"), ("edgecolor", "ec", "lines.color"),
    ("markerfacecolor", "mfc", "lines.color"), ("markeredgecolor", "mec", "lines.color"),
    ("linestyle", "ls", "lines.linestyle"), ("linewidth", "lw", "lines.linewidth"),
    ("dashes", "", "lines.dashed_pattern"), ("capstyle", "", ""), ("joinstyle", "", ""),
    ("marker", "", "lines.marker"), ("markersize", "ms", "lines.markersize"),
    ("markeredgewidth", "mew", "lines.markeredgewidth"), ("fillstyle", "", "markers.fillstyle"),
    ("markevery", "", ""), ("alpha", "", ""), ("hatch", "", ""),
)
# The rcParam whose value a new column's cells take (+ Property), where it is another one than the
# input's (a face colour is a patch's), and the value they take where no rcParam fits
CYCLE_FILL = {"color": "lines.color", "facecolor": "patch.facecolor", "edgecolor": "patch.edgecolor",
              "markerfacecolor": "lines.markerfacecolor", "markeredgecolor": "lines.markeredgecolor",
              "capstyle": "lines.solid_capstyle", "joinstyle": "lines.solid_joinstyle"}
CYCLE_FILL_VALUE = {"alpha": 1.0, "hatch": "/", "markevery": None}
# Inputs of the properties with no rcParam of their own
CYCLE_INPUTS = {
    "capstyle": {"kind": "choice", "choices": ["butt", "round", "projecting"]},
    "joinstyle": {"kind": "choice", "choices": ["miter", "round", "bevel"]},
    "alpha": {"kind": "number", "bounds": [0.0, 1.0]},
}


def _cell_json(v: Any) -> Any:
    """A cycle's value as JSON: tuples as lists, matplotlib's named styles (CapStyle) as text."""
    import enum

    if isinstance(v, enum.Enum):
        return v.value
    if isinstance(v, (list, tuple)):
        return [_cell_json(x) for x in v]
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):     # a numpy number
        return v.item()
    return v


def _cell_python(v: Any) -> Any:
    """A JSON value as the Python literal a cycle's text holds (lists as tuples: (0, (1, 1)))."""
    return tuple(_cell_python(x) for x in v) if isinstance(v, list) else v


def _long_names() -> Dict[str, str]:
    """Every name a cycle's property may be given by, to its long name (c → color)."""
    from matplotlib import rcsetup

    names = {p: p for p in rcsetup._prop_validators}
    names.update(rcsetup._prop_aliases)
    return names


@functools.lru_cache(maxsize=1)
def cycle_properties() -> List[Dict[str, Any]]:
    """The properties a cycle may set, for the forms: the long and short name, the input (the
    kind of value, its choices and bounds: those of the rcParam named, else its own), and what a
    new column's cells take (`fill`: an rcParam, whose value the form takes from the style, and
    `default` where that value can't be a cycle's)."""
    from matplotlib import rcsetup

    known = {p: (short, rc) for p, short, rc in CYCLE_PROPERTIES}
    out = []
    for prop in [p for p, _, _ in CYCLE_PROPERTIES] + sorted(set(rcsetup._prop_validators) - set(known)):
        short, rc = known.get(prop, ("", ""))
        item: Dict[str, Any] = {"prop": prop, "short": short, "rcparam": rc}
        if prop in CYCLE_INPUTS:
            item.update(CYCLE_INPUTS[prop])
        elif rc:
            item.update(_validator_kind(rc))
            bounds = _bounds(rc)
            if bounds:
                item["bounds"] = bounds
        else:
            item["kind"] = "text"
        fill = CYCLE_FILL.get(prop, rc)
        default = _json_default(default_value(fill)) if fill else CYCLE_FILL_VALUE.get(prop, "")
        if fill and cycle_table(f"cycler({prop!r}, [{_cell_python(default)!r}])")["problem"]:
            fill, default = "", CYCLE_FILL_VALUE.get(prop, "#000000")        # e.g. 'auto', 'C0'
        item["fill"] = fill
        item["default"] = default
        out.append(item)
    return out


def cycle_table(text: Optional[str]) -> Dict[str, Any]:
    """A cycle's text as a table, read by matplotlib itself: `props` (long names, in the order
    written), `entries` (one {prop: value} per entry, in the order the curves take them) and
    `problem` (why the text can't be a cycle; then no entries). None: matplotlib's default cycle."""
    import matplotlib

    if text is None:
        cycle = matplotlib.rcParamsDefault["axes.prop_cycle"]
    else:
        why = cycler_problem(text)
        if why:
            return {"props": [], "entries": [], "problem": why}
        cycle = _cycle(text)
    entries = [{k: _cell_json(v) for k, v in e.items()} for e in cycle]
    return {"props": list(entries[0]) if entries else [], "entries": entries, "problem": None}


def _cell_problem(i: int, prop: str, value: Any) -> Optional[str]:
    """Why `value` can't be entry `i`'s `prop`: matplotlib's check, then the bounds of the rcParam
    of that property (LBD's, as in the form), or None."""
    import matplotlib
    from matplotlib import rcsetup

    where = f"entry {i + 1}, {prop}"
    v = _cell_python(value)
    if not (_json_value(value) and _finite(value)):
        return f"{where}: {value!r} isn't a value a style file can hold"
    try:
        rcsetup._prop_validators[prop]([v])
    except (ValueError, TypeError) as e:
        return f"{where}: {e}"
    if prop == "alpha" and not 0 <= float(v) <= 1:
        return f"{where}: from 0 to 1, not {value!r}"
    rc = next((r for p, _, r in CYCLE_PROPERTIES if p == prop), "")
    if rc and prop not in ("color", "facecolor", "edgecolor", "markerfacecolor", "markeredgecolor"):
        try:
            why = bounds_problem(rc, matplotlib.rcParams.validate[rc](v), value)
        except (ValueError, TypeError):
            why = None                                    # matplotlib's cycle check took it
        if why:
            return f"{where}: {why.split(': ', 1)[1]}"
    return None


def cycle_text(props: Any, entries: Any) -> Dict[str, Any]:
    """The text of a cycle given as a table (`cycle_table`'s `props` and `entries`), in the plain
    form: cycler('color', [...]) for colours only (the built-in cycle's text), else one
    cycler(...) per property joined with +. Checked by LBD and matplotlib, and read back: it must
    give the same table. {text, problem, cell}: on a problem no text, and `cell` names the entry
    ({entry, prop}) where one is to blame."""
    def refused(why: str, cell: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {"text": None, "problem": why, "cell": cell}

    if not isinstance(props, list) or not props:
        return refused("A cycle needs at least one property")
    if not isinstance(entries, list) or not entries:
        return refused("A cycle needs at least one entry")
    if len(entries) > CYCLE_MOST:
        return refused(f"the property cycle has {len(entries):,} entries; at most {CYCLE_MOST}")
    names = _long_names()
    seen: Dict[str, str] = {}
    for p in props:
        if not isinstance(p, str) or p not in names:
            return refused(f"a cycle has no property {p!r}; it takes {', '.join(sorted(set(names.values())))}")
        if names[p] in seen:
            return refused(f"{p!r} and {seen[names[p]]!r} are the same property ({names[p]}): give it once")
        seen[names[p]] = p
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or set(e) != set(props):
            return refused(f"entry {i + 1} must give a value for each property ({', '.join(props)})",
                           {"entry": i, "prop": None})
        for p in props:
            why = _cell_problem(i, names[p], e[p])
            if why:
                return refused(why, {"entry": i, "prop": p})
    text = " + ".join(f"cycler({names[p]!r}, [{', '.join(repr(_cell_python(e[p])) for e in entries)}])"
                      for p in props)
    why = cycler_problem(text)
    if why:
        return refused(why)
    back = cycle_table(text)
    long = [names[p] for p in props]
    if back["props"] != long:
        return refused(f"matplotlib reads the properties back as {back['props']}, not {long}")
    for i, (e, b) in enumerate(zip(entries, back["entries"])):
        for p in props:
            if _cell_json(_cell_python(e[p])) != b[names[p]]:
                return refused(f"entry {i + 1}, {p}: matplotlib reads {e[p]!r} as {b[names[p]]!r}; give that",
                               {"entry": i, "prop": p})
    return {"text": text, "problem": None, "cell": None}


# ---- LBD's bounds ------------------------------------------------------------------------

FONT_SIZE_KEYS = ("font.size", "axes.labelsize", "axes.titlesize", "xtick.labelsize", "ytick.labelsize",
                  "legend.fontsize", "legend.title_fontsize", "figure.labelsize", "figure.titlesize")
FONT_SIZE_PT = (3.0, 60.0)
FIGURE_SIZE_MM = (10.0, 1000.0)
DPI = (50, 2400)
COUNTS: Dict[str, Tuple[int, int]] = {      # whole numbers, with their bounds
    "legend.numpoints": (1, 10), "legend.scatterpoints": (1, 10), "image.lut": (2, 4096),
    "agg.path.chunksize": (0, 100_000), "axes.formatter.min_exponent": (0, 30),
    "axes.formatter.offset_threshold": (1, 30),
}
MINOR_NDIVS = (0, 10)
DASH_PT = (0.05, 100.0)          # each length of a dash pattern (in line widths, matplotlib's unit)
DASH_MOST = 16                   # numbers in a dash pattern
DASH_PATTERN_KEYS = ("lines.dashed_pattern", "lines.dashdot_pattern", "lines.dotted_pattern")
# Widths, lengths and distances (28a recheck R-12): (the keys' endings, lowest, highest, what it is).
# A width of 1e6 pt drew a black picture; these are far beyond any figure's and match the forms'.
SIZES: Tuple[Tuple[Tuple[str, ...], float, float, str], ...] = (
    (("linewidth", "markeredgewidth", "tick.major.width", "tick.minor.width"), 0.0, 50.0, "a line width in pt"),
    (("markersize", "tick.major.size", "tick.minor.size", "errorbar.capsize"), 0.0, 100.0, "a length in pt"),
    (("axes.labelpad", "axes.titlepad", "tick.major.pad", "tick.minor.pad"), -100.0, 100.0, "a distance in pt"),
    (("legend.borderpad", "legend.labelspacing", "legend.handlelength", "legend.handleheight",
      "legend.handletextpad", "legend.borderaxespad", "legend.columnspacing"), -20.0, 20.0,
     "a distance in font sizes"),
)


def size_bounds(key: str) -> Optional[Tuple[float, float, str]]:
    """LBD's (lowest, highest, what it is) for a width, length or distance rcParam, or None."""
    return next(((lo, hi, what) for ends, lo, hi, what in SIZES if key.endswith(ends)), None)


def _finite(value: Any) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, (list, tuple)):
        return all(_finite(v) for v in value)
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    return True


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _dashes_problem(key: str, seq: Any) -> Optional[str]:
    seq = list(seq)
    if not 1 <= len(seq) <= DASH_MOST:
        return f"rcparams.{key}: a dash pattern has 1 to {DASH_MOST} lengths, not {len(seq)}"
    lo, hi = DASH_PT
    if any(not (lo <= float(x) <= hi) for x in seq):
        return f"rcparams.{key}: each length of a dash pattern must be from {lo:g} to {hi:g}, not {seq}"
    return None


def bounds_problem(key: str, checked: Any, given: Any) -> Optional[str]:
    """LBD's bounds for a value matplotlib's check has taken (`checked`, as matplotlib made it)."""
    if key in FONT_SIZE_KEYS and _number(checked):
        lo, hi = FONT_SIZE_PT
        if not lo <= checked <= hi:
            return f"rcparams.{key}: a font size is from {lo:g} to {hi:g} pt, not {given!r}"
    sized = size_bounds(key)
    if sized and _number(checked):
        lo, hi, what = sized
        if not lo <= checked <= hi:
            return f"rcparams.{key}: {what}, from {lo:g} to {hi:g}, not {given!r}"
    if key == "figure.figsize":
        lo, hi = FIGURE_SIZE_MM
        if len(checked) != 2 or any(not (lo * MM <= v <= hi * MM) for v in checked):
            return (f"rcparams.{key}: [width, height] in inches, each from {lo * MM:.3g} to {hi * MM:.3g} "
                    f"({lo:g} to {hi:g} mm), not {given!r}")
    if key == "savefig.dpi":
        lo, hi = DPI
        if not _number(given):
            return f"rcparams.{key}: a number of dots per inch, from {lo} to {hi}, not {given!r}"
        if not lo <= checked <= hi:
            return f"rcparams.{key}: from {lo} to {hi} dots per inch, not {given!r}"
    if key in COUNTS:
        lo, hi = COUNTS[key]
        if not lo <= checked <= hi:
            return f"rcparams.{key}: a whole number from {lo} to {hi}, not {given!r}"
    if key.endswith(".minor.ndivs") and checked != "auto":
        lo, hi = MINOR_NDIVS
        if not lo <= checked <= hi:
            return f"rcparams.{key}: 'auto' or a whole number from {lo} to {hi}, not {given!r}"
    if key in DASH_PATTERN_KEYS:
        return _dashes_problem(key, checked)
    if key.endswith("linestyle") and isinstance(checked, tuple) and len(checked) == 2 and checked[1] is not None:
        return _dashes_problem(key, checked[1])
    if key == "axes.formatter.limits" and any(not -30 <= v <= 30 for v in checked):
        return f"rcparams.{key}: two whole numbers from -30 to 30, not {given!r}"
    if key == "hist.bins" and isinstance(checked, (list, tuple)) and len(checked) > 10_000:
        return f"rcparams.{key}: at most 10000 bin edges"
    if key == "hist.bins" and _number(checked) and not 1 <= checked <= 10_000:
        return f"rcparams.{key}: from 1 to 10000 bins, not {given!r}"
    return None


def cmap_problem(key: str, checked: Any) -> Optional[str]:
    """A colour map's name that matplotlib doesn't have, said when the style is checked: matplotlib's
    own check of `image.cmap` takes any text and only drawing a map fails on it."""
    import matplotlib

    if _validator_kind(key)["kind"] != "cmap" or not isinstance(checked, str) or checked in matplotlib.colormaps:
        return None
    close = difflib.get_close_matches(checked, list(matplotlib.colormaps), n=3)
    hint = f"did you mean {', '.join(close)}?" if close else "e.g. viridis, magma, cividis, RdBu_r"
    return (f"rcparams.{key}: matplotlib has no colour map {checked!r}; use one of matplotlib's colour maps "
            f"({hint})")


def value_problem(key: str, value: Any) -> Optional[str]:
    """Why `value` can't be the rcParam `key` (an allowed key), or None: a JSON value, LBD's own
    reading of a property cycle, matplotlib's check, then LBD's bounds."""
    import matplotlib

    if key == "axes.prop_cycle":
        why = cycler_problem(value)
        return f"rcparams.{key}: {why}" if why else None
    if not _finite(value):
        return f"rcparams.{key}: {value!r} isn't a number that can be drawn (or saved as JSON)"
    if not _json_value(value):
        return f"rcparams.{key}: {value!r} isn't a value a style file can hold (text, a number, true/false or a list)"
    try:
        checked = matplotlib.rcParams.validate[key](value)
    except (ValueError, TypeError, KeyError) as e:
        return f"rcparams.{key}: {e}"
    why = cmap_problem(key, checked)
    if why:
        return why
    try:
        return bounds_problem(key, checked, value)
    except (TypeError, ValueError):
        return f"rcparams.{key}: {value!r} isn't a value LBD can check"


def _json_value(v: Any) -> bool:
    if v is None or isinstance(v, (bool, int, float, str)):
        return True
    if isinstance(v, (list, tuple)):
        return all(_json_value(x) for x in v)
    return False


def checked_value(key: str, value: Any) -> Any:
    """The value as matplotlib takes it (after `value_problem` found none)."""
    import matplotlib

    if key == "axes.prop_cycle" and isinstance(value, str):
        return _cycle(value)
    return matplotlib.rcParams.validate[key](value)


@functools.lru_cache(maxsize=64)
def cycle_colours(text: Optional[str]) -> Tuple[Any, ...]:
    """The colours of a property cycle's text (None: matplotlib's default cycle), in order;
    matplotlib's default colours when the cycle has none."""
    import matplotlib

    cycle = _cycle(text) if text is not None else matplotlib.rcParamsDefault["axes.prop_cycle"]
    found = cycle.by_key().get("color")
    return tuple(found) if found else tuple(matplotlib.rcParamsDefault["axes.prop_cycle"].by_key()["color"])


@functools.lru_cache(maxsize=64)
def _cycle(text: str) -> Any:
    import matplotlib

    return matplotlib.rcParams.validate["axes.prop_cycle"](text)


# ---- drawing from matplotlib's defaults -------------------------------------------------


# Left as the session has them: the ids in an SVG file (a caller may fix them to compare files);
# they change nothing in the picture
FROM_THE_SESSION = ("svg.hashsalt", "svg.id")


@functools.lru_cache(maxsize=1)
def _drawing_base() -> Dict[str, Any]:
    import matplotlib

    base = {k: v for k, v in matplotlib.rcParamsDefault.items()
            if not (rcparam_class(k).category == "program" or k == "backend" or k in FROM_THE_SESSION)}
    base.update(LBD_FIXED)
    return base


def drawing_rcparams(style_rcparams: Dict[str, Any]) -> Dict[str, Any]:
    """The rcParams LBD draws with: matplotlib's defaults (never the computer's `matplotlibrc` or
    a style used earlier in the session), LBD's fixed settings, and the style's over them.
    The program's own settings (backend, key maps, …) are left as they are."""
    rc = dict(_drawing_base())
    rc.update(style_rcparams)
    return rc


def default_value(key: str) -> Any:
    """matplotlib's own default of `key` (LBD's fixed value for those LBD sets)."""
    import matplotlib

    return LBD_FIXED[key] if key in LBD_FIXED else matplotlib.rcParamsDefault[key]


# ---- .mplstyle ---------------------------------------------------------------------------


def _mpl_text(key: str, v: Any) -> str:
    if key == "axes.prop_cycle":
        return cycler_for_mplstyle(v)
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, (list, tuple)):
        if key == "legend.loc":
            return f"({', '.join(_mpl_text('', x) for x in v)})"
        if key.endswith("linestyle"):
            return repr(tuple(v))
        return ", ".join(_mpl_text(key, x) for x in v)
    if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}", v):
        return v[1:]                     # '#' starts a comment in .mplstyle files
    if v is None:
        return "None"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def to_mplstyle(rcparams: Dict[str, Any], title: str = "LBD style", left_out: str = "") -> str:
    """`rcparams` as the text of an `.mplstyle` file (for `plt.style.use`)."""
    lines = [f"# {title}", "# Exported from LBD. Use with: plt.style.use('this-file.mplstyle')"]
    if left_out:
        lines.append(f"# {left_out}")
    lines.append("")
    for k in sorted(rcparams):
        lines.append(f"{k}: {_mpl_text(k, rcparams[k])}")
    return "\n".join(lines) + "\n"


def _json_from_checked(key: str, text: str, checked: Any) -> Any:
    """A JSON value for an rcParam read from an .mplstyle file: lists, numbers, booleans; texts
    stay texts (colours, cycles, a legend place written as "(x, y)")."""
    import enum

    if key in ("axes.prop_cycle", "legend.loc") or isinstance(checked, str):
        return text if key in ("axes.prop_cycle", "legend.loc") else checked
    if isinstance(checked, enum.Enum):
        return str(checked.value)
    if isinstance(checked, bool) or checked is None or _number(checked):
        return checked
    if isinstance(checked, (list, tuple)):
        return json.loads(json.dumps(checked, default=str))
    return text


def from_mplstyle(text: str) -> Tuple[Dict[str, Any], List[str]]:
    """The settings of an `.mplstyle` file's text as a style's `rcparams` (JSON values), and one
    text per line that can't be used (refused or set by LBD, unknown, an invalid value), naming it."""
    import matplotlib
    from matplotlib import cbook

    out: Dict[str, Any] = {}
    problems: List[str] = []
    for n, raw in enumerate(text.splitlines(), start=1):
        try:
            line = cbook._strip_comment(raw)
        except ValueError as e:
            problems.append(f"line {n}: {e}")
            continue
        if not line:
            continue
        key, sep, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if not sep or not key:
            problems.append(f"line {n}: {raw.strip()!r} isn't 'setting: value'")
            continue
        if val.startswith('"') and val.endswith('"') and len(val) >= 2:
            val = val[1:-1]
        why = rcparam_problem(key)
        if why:
            problems.append(f"line {n}: rcparams.{key}: {why}")      # named: the reason alone doesn't say which
            continue
        if key == "axes.prop_cycle":
            why = cycler_problem(val)
            if why:
                problems.append(f"line {n}: rcparams.{key}: {why}")
                continue
            out[key] = val
            continue
        try:
            checked = matplotlib.rcParams.validate[key](val)
        except (ValueError, TypeError) as e:
            problems.append(f"line {n}: rcparams.{key}: {e}")
            continue
        value = _json_from_checked(key, val, checked)
        why = value_problem(key, value)
        if why:
            problems.append(f"line {n}: {why}")
            continue
        out[key] = value
    return out, problems


# ---- the catalogue (for the forms) -------------------------------------------------------


def _json_default(v: Any) -> Any:
    import enum

    from cycler import Cycler

    if isinstance(v, Cycler):
        return repr(v)
    if isinstance(v, enum.Enum):
        return str(v.value)
    if isinstance(v, (list, tuple)):
        return [_json_default(x) for x in v]
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    return str(v)


def _validator_kind(key: str) -> Dict[str, Any]:
    """What kind of value matplotlib's check of `key` takes, for a form's input."""
    import matplotlib

    validator = matplotlib.rcParams.validate[key]
    name = getattr(validator, "__name__", type(validator).__name__)
    valid = getattr(validator, "valid", None)
    if isinstance(valid, dict):
        return {"kind": "choice", "choices": sorted(set(valid.values()), key=str)}
    kinds = {
        "validate_bool": "bool", "validate_float": "number", "validate_float_or_None": "number_or_none",
        "validate_int": "integer", "validate_int_or_None": "integer_or_none", "validate_color": "color",
        "validate_color_or_auto": "color", "validate_color_or_inherit": "color", "_validate_color_or_None": "color",
        "_validate_color_or_edge": "color", "_validate_color_or_linecolor": "color", "validate_fontsize": "fontsize",
        "validate_fontsize_None": "fontsize", "validate_fontweight": "fontweight", "validate_strlist": "text_list",
        "validate_floatlist": "number_list", "validate_intlist": "integer_list", "validate_cycler": "cycler",
        "_validate_cmap": "cmap", "_validate_marker": "marker", "_validate_linestyle": "linestyle",
        "_validate_linestyle_or_None": "linestyle", "validate_str": "text", "validate_str_or_None": "text",
        "validate_dpi": "number",
    }
    return {"kind": kinds.get(name, "text")}


@functools.lru_cache(maxsize=1)
def matplotlibrc_help() -> Dict[str, str]:
    """Each rcParam's help, from the comments of matplotlib's own `matplotlibrc` template. Without
    the template (a matplotlib installed without its data files) it says so once, and the forms
    show LBD's own help, or `NO_TEMPLATE_HELP` (28a recheck R-13)."""
    import matplotlib

    from lbd.io import THE_COMPUTER, LBDWarning, _warn

    path = os.path.join(matplotlib.get_data_path(), "matplotlibrc")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        _warn(f"matplotlib's settings template {path} can't be read ({e.strerror or e}), so the style settings "
              "show only LBD's own help; reinstall matplotlib (pip install --force-reinstall matplotlib) to get "
              "matplotlib's help back", LBDWarning, cause=THE_COMPUTER)
        return {}
    out: Dict[str, str] = {}
    current: Optional[str] = None
    entry = re.compile(r"^#([A-Za-z_][A-Za-z0-9_.\-]*)\s*:(.*)$")
    for line in lines:
        m = entry.match(line)
        if m:
            current = m.group(1)
            _, _, comment = m.group(2).partition(" # ")
            out[current] = comment.strip()
            continue
        stripped = line.strip()
        if current and stripped.startswith("#") and not stripped.startswith("##") and line.startswith(" "):
            out[current] = (out[current] + " " + stripped.lstrip("#").strip()).strip()
            continue
        current = None
    return out


@functools.lru_cache(maxsize=1)
def lbd_help() -> Dict[str, str]:
    """LBD's own help words (`rcparams_help.json` beside this module), for the rcParams that
    matplotlib's `matplotlibrc` template gives none."""
    data = json.loads(Path(__file__).with_name("rcparams_help.json").read_text(encoding="utf-8"))
    return dict(data["help"])


def rcparam_help(key: str) -> str:
    """The help of the rcParam `key`: matplotlib's own words (its `matplotlibrc` template), else
    LBD's (`lbd_help`); "" when neither has any (a test checks every allowed rcParam has help).
    Without matplotlib's template, a setting LBD has no words for says why it has none."""
    template = matplotlibrc_help()
    found = template.get(key) or lbd_help().get(key, "")
    return found or ("" if template else NO_TEMPLATE_HELP)


NO_TEMPLATE_HELP = ("No help here: matplotlib's settings template (matplotlibrc) is missing from this "
                    "installation; see matplotlib's documentation of rcParams")


def rcparams_catalogue(builtin: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every rcParam of this matplotlib, for the forms: its key and group, the kind of value
    (from matplotlib's check), matplotlib's default, LBD's built-in value (where the built-in
    style sets it), its class (allowed, refused, set by LBD) with the reason, and its help
    (`rcparam_help`: matplotlib's `matplotlibrc` template, else LBD's own words)."""
    import matplotlib

    out = []
    for key in sorted(matplotlib.rcParams):
        if key == "backend":
            default: Any = None
        else:
            default = _json_default(default_value(key))
        c = rcparam_class(key)
        item: Dict[str, Any] = {
            "key": key, "group": key.split(".")[0], **_validator_kind(key), "default": default,
            "class": c.kind, "help": rcparam_help(key),
        }
        if c.why:
            item["why"] = c.why
        if key in builtin:
            item["builtin"] = builtin[key]
        bounds = _bounds(key)
        if bounds:
            item["bounds"] = bounds
        out.append(item)
    return out


def _bounds(key: str) -> Optional[List[float]]:
    """LBD's [lowest, highest] of a number rcParam, for a form's input, or None."""
    if key in FONT_SIZE_KEYS:
        return list(FONT_SIZE_PT)
    if key in COUNTS:
        return list(COUNTS[key])
    if key == "savefig.dpi":
        return list(DPI)
    if key == "figure.figsize":
        return [FIGURE_SIZE_MM[0] * MM, FIGURE_SIZE_MM[1] * MM]
    if key.endswith(".minor.ndivs"):
        return list(MINOR_NDIVS)
    sized = size_bounds(key)
    return list(sized[:2]) if sized else None
