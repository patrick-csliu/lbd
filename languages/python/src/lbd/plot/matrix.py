"""Matrix: cells with their numbers, for density and assignment matrices, covariance.

`read_grid` gives the numbers of a value on two axes, which may be the two dimensions inside a data
point; 3D bars show the same data. The other axes are fixed at `spec["index"]`, as on a map.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
import matplotlib.colors as mcolors
import numpy as np
from matplotlib.artist import Artist
from matplotlib.text import Text
from matplotlib.ticker import NullLocator

from lbd.io import YOUR_FILE, _warn

from . import render as r
from .kinds import Kind
from .style import Style
from .units import axis_label, mathsafe

MATRIX_NUMBERS = 32        # the numbers are drawn up to this many rows and columns (drawing them is slow)
RANGES = ("auto", "unit", "signed")
DIGITS = 3


@dataclass
class GridBlock:
    """One picture of the cells: the whole value, or its real or imaginary part."""

    title: str                  # "", "Re" or "Im"
    z: np.ndarray               # (rows, columns), as drawn: the file's numbers (plan 28a, D1)
    raw: np.ndarray             # the same, stored units (for numbers, row sums, tables)


@dataclass
class Grid:
    """The cells of a value, with what is needed to name them."""

    value: str
    row_axis: str
    col_axis: str
    row_labels: List[str]
    col_labels: List[str]
    blocks: List[GridBlock]     # one, or two for re_im (same shape, same factor)
    label: str
    unit: str                   # with the prefix, e.g. "S", "mV"
    raw_unit: str               # without it
    zf: float                   # drawn numbers per stored number, shared by the blocks: 1 (D1)
    row_unit: str = ""          # the unit the rows' and columns' texts are in, with its prefix
    col_unit: str = ""
    prefix: float = 1.0         # numbers shown per drawn number: the colours' unit prefix (D1)


def fits(d, name: str) -> Optional[str]:
    """None if `name` can be drawn as cells, otherwise why not. `d`: the flat view (`render.flat`)."""
    v = d.values[name]
    swept = r._swept(v)
    needs = "this needs two axes, or a matrix in each point"
    if sum(r._is_point(d, a) for a in v.axes) == 1:
        return f"'{name}' is a vector in each point; {needs}"
    if len(swept) < 2:
        return f"'{name}' has {'one axis' if swept else 'no axis'} with more than one point; {needs}"
    return None


def places(d, name: str, style: Style) -> Tuple[List[str], str]:
    """An axis's places as tick texts, and the unit they are written in: its `elements` (no unit),
    otherwise its numbers with the unit prefix an axis of them shows (plan 28a, D1): a Hz axis in
    GHz, a quantity's fixed `prefix` followed, never "4.5e+09"."""
    axis = d.axes[name]
    elements = getattr(axis, "elements", None)
    if elements is not None:
        return [mathsafe(e) for e in elements], ""
    numbers = np.asarray(axis.data, dtype=float)
    q = r._axis_quantity(style, d, name)
    factor, unit = r._unit_scale(numbers, axis.unit, q, style.lbd.labels.auto_prefix)
    return [t.replace("-", "−") for t in distinct_texts(numbers * factor)], unit


def distinct_texts(numbers) -> List[str]:
    """`numbers` as short texts that still tell different numbers apart: 4 significant figures
    (as before), more where two different neighbours would otherwise read the same (6.9905 and
    6.9910 GHz are "6.9905" and "6.991", not "6.991" twice). Equal numbers keep equal texts."""
    numbers = np.asarray(numbers, dtype=float)
    distinct = len(set(numbers.tolist()))
    for figures in range(4, 18):
        texts = [f"{v:.{figures}g}" for v in numbers]
        if len(set(texts)) == distinct:
            break
    return texts


def read_grid(d, spec, style: Style) -> Grid:
    """The cells of `spec["values"][0]`: rows on `spec["y"]`, columns on `spec["x"]`."""
    d = r.flat(d)
    name = spec["values"][0]
    v = d.values[name]
    why = fits(d, name)
    if why:
        raise r.RenderError(why)
    z = r._take(v, [spec["y"], spec["x"]], spec["index"])
    mode = spec["complex"]
    if mode == "re_im" and np.iscomplexobj(z):
        raws = [("Re", z.real), ("Im", z.imag)]
        label, unit = v.label, v.unit
    else:
        shown, label, unit = r.apply_complex(z, v.label, v.unit, "abs" if mode == "re_im" else mode, axis=1)
        raws = [("", shown)]
    q = r.find_quantity(style, name, v.label, mode if np.iscomplexobj(z) else None)
    auto = style.lbd.labels.auto_prefix and q.vmin is None and q.vmax is None
    zf, shown_unit = r._unit_scale(np.concatenate([np.ravel(a) for _, a in raws]), unit, q, auto)
    rows, row_unit = places(d, spec["y"], style)
    columns, col_unit = places(d, spec["x"], style)
    return Grid(value=name, row_axis=spec["y"], col_axis=spec["x"], row_labels=rows, col_labels=columns,
                blocks=[GridBlock(title, a, a) for title, a in raws], label=label, unit=shown_unit,
                raw_unit=unit, zf=1.0, row_unit=row_unit, col_unit=col_unit, prefix=zf)


def _whole_digits(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 9


OPTIONS = {
    "numbers": (lambda v: isinstance(v, bool), "numbers must be true or false"),
    "digits": (_whole_digits, "digits must be a whole number from 1 to 9"),
    "range": (lambda v: v in RANGES, f"range must be one of {RANGES}"),
    "row_sums": (lambda v: isinstance(v, bool), "row_sums must be true or false"),
}


def checked_options(d, out: Dict[str, Any], spec: Dict[str, Any], rules: Dict[str, Tuple[Any, str]]) -> None:
    """Check the plot type's own choices (the view's `lbd.<kind>`, in `out`) by `rules`
    ({choice: (check, text)}). Another type's are left alone: a panel keeps them for when it goes
    back. A wrong or unknown one raises when given, or from a saved view is dropped with a warning."""
    kind = out["kind"]
    own = r.own_choices(out, kind)
    given = r.own_choices(spec, kind)
    for key in list(own):
        if key not in rules:
            title = r.kinds.KINDS[kind].title
            text = (f"lbd.{kind}: {key!r} is not a choice of {title} "
                    f"({'its choices: ' + ', '.join(rules) if rules else 'it has no choices of its own'})")
        elif not rules[key][0](own[key]):
            text = f"lbd.{kind}: {rules[key][1]}, not {own[key]!r}"
        else:
            continue
        if key in given:
            raise r.RenderError(text)
        _warn(f"{r._where(d)}saved view: {text}; left out", r.RenderWarning, cause=YOUR_FILE, rule="1.5")
        del own[key]


def starting_axes(d, value) -> Tuple[str, str]:
    """(y, x) to start from: a data point's own two dimensions, otherwise the two shortest axes."""
    axes = r._swept(value)
    point = [a for a in axes if r._is_point(d, a)]
    if len(point) >= 2:
        return point[-2], point[-1]
    size = dict(zip(value.axes, value.shape))
    short = sorted(sorted(axes, key=lambda a: size[a])[:2], key=axes.index)
    return short[0], short[1]


def resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec) -> Dict[str, Any]:
    """Rows and columns are chosen like a map's axes: `y`, `x`; every other axis gets a slider."""
    first = d.values[values[0]]
    if len(values) > 1 and warn_unused:
        _warn(f"a {out['kind']} plot shows one value; {values[1:]} ignored", r.RenderWarning)
    out["values"] = values[:1]
    axes = list(first.axes)
    y_start, x_start = starting_axes(d, first)
    x = pick("x", lambda v: r._pick(v, axes, role="the columns"), x_start)
    rest = [a for a in axes if a != x]
    if spec.get("x") not in (None, "") and spec.get("y") in (None, "") and file_spec.get("y") == x:
        y = file_spec.get("x") if file_spec.get("x") in rest else (y_start if y_start != x else x_start)
    else:
        y = pick("y", lambda v: r._pick(v, rest, role="the rows"), y_start if y_start != x else x_start)
    out["x"], out["y"] = x, y
    if first.dtype.startswith("complex") and spec.get("complex") in (None, "") and not file_spec.get("complex"):
        out["complex"] = "re_im"
    checked_options(d, out, spec, OPTIONS)
    if warn_unused and spec.get("index"):
        drawn = [a for a in spec["index"] if a in (x, y) or a not in axes]
        if drawn:
            _warn(f"index for {drawn} is ignored: those axes are drawn, not sliced", r.RenderWarning)
    out["index"], out["slices"] = r._slices(d, [a for a in axes if a not in (x, y)], index_in, spec)
    return out


class CellNumbers(Artist):
    """The cells' numbers as one artist: drawn when a number fits its cell, and only those in view.

    Whether they fit is known only at drawing, after the layout, and changes with zooming."""

    def __init__(self, ax, texts: List[Text], chars: int, size_pt: float, cell: Tuple[float, float] = (1.0, 1.0),
                 room: str = "cells"):
        """`chars`: the longest text; `cell`: the room for it, in data units (height 0: no limit);
        `room`: what that room is, for the note when they don't fit ("cells", "bars")."""
        super().__init__()
        self.texts, self.chars, self.size_pt, self.cell, self.room = texts, chars, size_pt, cell, room
        self.say = False                                # a note when they don't fit: figures (build_figure)
        self.set_in_layout(False)
        self.set_zorder(3)
        ax.add_artist(self)
        for t in texts:
            t.set_figure(ax.figure)
            t.axes = ax
            t.set_transform(ax.transData)
            t.set_clip_path(ax.patch)

    def fit(self) -> bool:
        ax = self.axes
        box, (xa, xb), (ya, yb) = ax.get_window_extent(), ax.get_xlim(), ax.get_ylim()
        size = self.size_pt * ax.figure.dpi / 72
        wide = box.width / abs(xb - xa) * self.cell[0] >= self.chars * 0.6 * size
        return wide and (not self.cell[1] or box.height / abs(yb - ya) * self.cell[1] >= 1.2 * size)

    def draw(self, renderer) -> None:
        if not self.get_visible():
            return
        if not self.fit():
            # asked for and not drawn: said once in a figure (F-1421); Explore's panels change size
            # with the window, and zooming in brings them back, so there it stays quiet
            if self.say and not getattr(self, "_said", False):
                self._said = True
                _warn(f"The numbers don't fit the {self.room}, so they aren't shown: make the figure wider, "
                      "or show fewer digits", r.RenderWarning)
            return
        (xa, xb), (ya, yb) = sorted(self.axes.get_xlim()), sorted(self.axes.get_ylim())
        for t in self.texts:
            x, y = t.get_position()
            if xa <= x <= xb and ya <= y <= yb:
                t.draw(renderer)
        self.stale = False


@dataclass
class MatrixModel:
    """A matrix worked out from the data. Everything is drawn in one axes, cell (row i, column j)
    at x = j, y = rows - 1 - i, so row 0 is at the top while the limits still run low to high. Re
    and Im are side by side with an empty column between: `x` and `z` hold both."""

    grid: Grid
    x: np.ndarray               # each column's centre
    y: np.ndarray               # each row's centre, row 0 first
    z: np.ndarray               # (rows, columns), plot units; NaN in the gap
    starts: List[int]           # the first column of each block
    extent: Tuple[Tuple[float, float], Tuple[float, float]]
    zf: float
    norm: mcolors.Normalize
    cmap: str
    range: str                  # the colour range in use: "auto", "unit", "signed"
    x_label: str
    y_label: str
    z_label: str
    number_digits: int
    numbers: bool               # the numbers are wanted, and not too many
    note: Optional[str]         # why there are no numbers
    sums: Optional[np.ndarray] = None     # each row's sum in stored units, to show beside the row
    xf: float = 1.0
    yf: float = 1.0
    lines: Tuple = ()
    artists: Dict[str, Any] = field(default_factory=dict)    # what `draw` made
    # x and y are the cells' positions (no unit), for the Figure page (shown_axes; F-2200)
    units: Dict[str, str] = field(default_factory=lambda: {"x": "", "y": ""})


def starting_range(raw: np.ndarray, unit: str) -> str:
    """Numbers without a unit between 0 and 1, or −1 and 1, start on that fixed range, which makes
    matrices comparable. With a unit, 0 to 1 means nothing."""
    finite = raw[np.isfinite(raw)]
    if unit or not finite.size or finite.min() < -1 or finite.max() > 1:
        return "auto"
    return "signed" if finite.min() < 0 else "unit"


def colours(grid: Grid, q, chosen: Optional[str], style: Style) -> Tuple[mcolors.Normalize, str, str]:
    """(norm, colour map, range in use). A range set in the style for this quantity wins, as on a map."""
    raw = np.concatenate([np.ravel(b.raw) for b in grid.blocks]).astype(float)
    fixed = q.vmin is not None or q.vmax is not None
    use = "auto" if fixed else chosen or starting_range(raw, grid.unit)
    if use == "signed":
        return mcolors.Normalize(-grid.zf, grid.zf), q.cmap or style.lbd.matrix.cmap_signed, use
    if use == "unit":
        return mcolors.Normalize(0, grid.zf), q.cmap or style.rc("image.cmap"), use
    norm = r._norm(q, grid.zf)
    norm.autoscale_None(np.ma.masked_invalid(raw * grid.zf))
    return norm, q.cmap or style.rc("image.cmap"), use


def prepare(d, spec, style: Style, **kw) -> MatrixModel:
    d = r.flat(d)
    grid = read_grid(d, spec, style)
    options = r.own_choices(spec, spec["kind"])
    name, v = grid.value, d.values[grid.value]
    q = r.find_quantity(style, name, v.label, spec["complex"] if v.dtype.startswith("complex") else None)
    norm, cmap, use = colours(grid, q, options.get("range"), style)
    rows, columns = grid.blocks[0].z.shape
    pieces, starts = [], []
    for k, block in enumerate(grid.blocks):
        if k:
            pieces.append(np.full((rows, 1), np.nan))
        starts.append(sum(p.shape[1] for p in pieces))
        pieces.append(block.z)
    z = np.hstack(pieces)
    sums = None
    if options.get("row_sums"):
        if len(grid.blocks) > 1:
            _warn("row sums aren't shown for Re and Im: choose another complex mode", r.RenderWarning)
        else:
            sums = np.nansum(grid.blocks[0].raw, axis=1)
    many = rows > MATRIX_NUMBERS or columns > MATRIX_NUMBERS
    wanted = options.get("numbers", True)
    note = (f"Numbers are shown up to {MATRIX_NUMBERS} × {MATRIX_NUMBERS}; this has {rows} × {columns} cells."
            if many and wanted else None)
    xa, ya = d.axes[spec["x"]], d.axes[spec["y"]]
    return MatrixModel(
        grid=grid, x=np.arange(z.shape[1], dtype=float), y=rows - 1.0 - np.arange(rows), z=z, starts=starts,
        extent=((-0.5, z.shape[1] - 0.5 + (sums is not None)), (-0.5, rows - 0.5)), sums=sums, zf=grid.zf, norm=norm, cmap=cmap, range=use,
        x_label=axis_label(xa.label, grid.col_unit, style.lbd.labels.unit_format),
        y_label=axis_label(ya.label, grid.row_unit, style.lbd.labels.unit_format),
        z_label=axis_label(grid.label, grid.unit, style.lbd.labels.unit_format),
        number_digits=options.get("digits", DIGITS), numbers=wanted and not many, note=note)


def usual_length(texts: List[Text]) -> int:
    """The length to make room for: a rare long number may touch its neighbours, and doesn't hide all the others."""
    return int(np.percentile([len(t.get_text()) for t in texts], 90)) if texts else 1


def number_text(v: float, digits: int, largest: float) -> str:
    """A cell's number. Rounding noise (1e-17 beside 0.5) reads as 0."""
    if v == 0 or abs(v) < largest * 1e-12:
        return "0"
    return f"{v:.{digits}g}".replace("-", "−")


def text_colour(rgba) -> str:
    """Dark text on a light cell, light on a dark one (by the cell's luminance)."""
    red, green, blue = rgba[:3]
    return "black" if 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.45 else "white"


def _ticks(axis, places: np.ndarray, texts: List[str]) -> None:
    step = max(1, int(np.ceil(len(texts) / r.MAX_ELEMENT_TICKS)))
    axis.set_ticks(places[::step], texts[::step])
    axis.set_minor_locator(NullLocator())


def draw(fig, ax, m: MatrixModel, d, spec, style: Style):
    """Draw a MatrixModel; returns the mappable. A line between the cells, equal cells, row 0 on top."""
    rows, block_columns = m.grid.blocks[0].z.shape
    cells = style.kw("matrix_cells")
    if max(rows, block_columns) > MATRIX_NUMBERS:      # too many cells for lines between them
        for name in ("linewidth", "linewidths", "lw"):
            cells.pop(name, None)
        cells["linewidth"] = 0
    mappable = None
    for start, block in zip(m.starts, m.grid.blocks):
        mesh = ax.pcolormesh(start - 0.5 + np.arange(block_columns + 1), np.arange(rows + 1) - 0.5, block.z[::-1],
                             norm=m.norm, cmap=m.cmap, rasterized=max(rows, block_columns) > MATRIX_NUMBERS,
                             **cells)
        mappable = mappable or mesh
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(*m.extent[0])
    ax.set_ylim(*m.extent[1])
    ax.set_xlabel(m.x_label)
    ax.set_ylabel(m.y_label)
    ax.grid(False)
    _ticks(ax.xaxis, np.concatenate([s + np.arange(block_columns, dtype=float) for s in m.starts]),
           m.grid.col_labels * len(m.grid.blocks))
    _ticks(ax.yaxis, m.y, m.grid.row_labels)
    m.artists["titles"] = [ax.text(s + (block_columns - 1) / 2, 1.01, b.title, ha="center", va="bottom",
                                   transform=ax.get_xaxis_transform())
                           for s, b in zip(m.starts, m.grid.blocks) if b.title]
    if m.artists["titles"]:                              # the plot's title above Re / Im, not over them (F-1421)
        ax._lbd_title_room_pt = 1.4 * m.artists["titles"][0].get_fontsize()
    if m.numbers:
        m.artists["numbers"] = _numbers(ax, m, style)
    if m.sums is not None:
        m.artists["sums"] = _sums(ax, m, style)
        m.artists["titles"].append(ax.text(len(m.x), 1.01, "Σ", ha="center", va="bottom", transform=ax.get_xaxis_transform()))
    if m.note:
        _warn(m.note, r.RenderWarning)
    plain = axis_label(m.grid.label, m.grid.raw_unit, style.lbd.labels.unit_format)
    r._colorbar(fig, mappable, ax, style, m.z_label, beside=True, spec=spec, prefix=(m.grid.prefix, m.grid.unit, plain))
    return mappable


def _numbers(ax, m: MatrixModel, style: Style) -> CellNumbers:
    look = style.kw("matrix_numbers")
    size = _points(look.pop("fontsize", style.font_size))
    finite = m.z[np.isfinite(m.z)]
    largest = float(np.abs(finite).max()) * m.grid.prefix if finite.size else 0.0     # (as shown)
    cmap = matplotlib.colormaps[m.cmap]
    texts = []
    for i, y in enumerate(m.y):
        for j, x in enumerate(m.x):
            v = m.z[i, j]
            if np.isfinite(v):
                texts.append(Text(x, y, number_text(float(v) * m.grid.prefix, m.number_digits, largest), ha="center", va="center",
                                  color=text_colour(cmap(m.norm(v))), clip_on=True, **look, fontsize=size))
    return CellNumbers(ax, texts, usual_length(texts), size)


def _sums(ax, m: MatrixModel, style: Style) -> CellNumbers:
    """Each row's sum beside it, outside the colours, from the numbers before rounding."""
    look = style.kw("matrix_numbers")
    size = _points(look.pop("fontsize", style.font_size))
    shown = m.sums * m.zf * m.grid.prefix               # as the cells' numbers show them
    largest = float(np.abs(shown).max()) if shown.size else 0.0
    texts = [Text(len(m.x), y, number_text(float(v), m.number_digits, largest), ha="center", va="center",
                  clip_on=True, **look, fontsize=size) for y, v in zip(m.y, shown)]
    return CellNumbers(ax, texts, usual_length(texts), size)


def _points(size: Any) -> float:
    """A font size in pt (a name such as "small" is read with the current font size)."""
    from matplotlib.font_manager import FontProperties

    return float(FontProperties(size=size).get_size_in_points())


# What a matrix's drawing sets itself (plan 28a §3): the cells are equal squares at their places,
# named by the rows' and columns' ticks, and its colour bar is placed beside them by LBD (`cax=`)
CELLS_WHY = "the cells are equal squares at their places, with the rows' and columns' names as ticks"
PLACED_WHY = "LBD places its colour bar beside the equal cells itself, from kwargs.colorbar.fraction and pad"
SET_BY_LBD = {
    **{f"axes.{k}": CELLS_WHY for k in ("aspect", "adjustable", "box_aspect", "xlim", "ylim", "xticks", "yticks",
                                        "xticklabels", "yticklabels", "xscale", "yscale", "xmargin", "ymargin")},
    **{f"kwargs.colorbar.{k}": PLACED_WHY for k in ("shrink", "aspect", "anchor", "panchor", "location", "orientation")},
}
STYLE_SET_BY_LBD = {
    "rcparams.axes.grid": "a grid would run through the cells, so a matrix has none",
    **{f"kwargs.colorbar.{k}": PLACED_WHY for k in ("shrink", "aspect", "anchor", "panchor", "location", "orientation")},
}

KIND = Kind("matrix", "Matrix", fits, resolve, prepare, draw,
            frozenset({"x", "y", "index", "kwargs", "re_im"}), set_by_lbd=SET_BY_LBD, style_set_by_lbd=STYLE_SET_BY_LBD)
