"""3D bars: the data of Matrix, a bar per cell. The classic picture of a density matrix.

Drawn by matplotlib, so the screen and an export are the same picture. Row 0 is at the back and
column 0 on the left, so that from the default angle it reads like the Matrix of the same data.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
import matplotlib.colors as mcolors
import matplotlib.layout_engine
import matplotlib.ticker
import numpy as np
from matplotlib.artist import Artist
from matplotlib.cm import ScalarMappable
from mpl_toolkits.mplot3d import proj3d
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from lbd.io import _warn

from . import matrix
from . import render as r
from . import ticks
from .kinds import Kind
from .style import Style
from .units import axis_label

MOST = 64                  # 3D bars show at most this many rows and columns: bars hide each other beyond
QUICK_ABOVE = 32 * 32      # with more bars, a quick picture is drawn while turning; fewer are quick anyway
# The six faces of a box of size 1, and how light each is: `bar3d` works this out for every bar, and
# with thousands of collections that is most of the time.
BOX = np.array([[(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
                [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], [(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)],
                [(0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)], [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]], dtype=float)
SHADE = np.array([0.45, 1.0, 0.75, 0.75, 0.6, 0.9])


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and bool(np.isfinite(v))


# 3D bars' own choices (the view's lbd.bars3d): none; the 3D view is matplotlib's own call arguments,
# kwargs.view_init (elev, azim, roll) and kwargs.set_box_aspect (zoom)
OPTIONS: dict = {}


def too_many(rows: int, columns: int) -> Optional[str]:
    if max(rows, columns) <= MOST:
        return None
    return f"3D bars show at most {MOST} × {MOST} cells; this has {rows} × {columns}. Use Matrix."


def fits(d, name: str) -> Optional[str]:
    """None if `name` can be drawn as 3D bars, otherwise why not. `d`: the flat view."""
    why = matrix.fits(d, name)
    if why:
        return why
    v = d.values[name]
    y, x = matrix.starting_axes(d, v)
    size = dict(zip(v.axes, v.shape))
    return too_many(size[y], size[x])


def resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec) -> Dict[str, Any]:
    out = matrix.resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec)
    matrix.checked_options(d, out, spec, OPTIONS)
    return out


@dataclass
class Panel:
    """One picture of bars: the whole value, or its real or imaginary part."""

    title: str                  # "", "Re" or "Im"
    height: np.ndarray          # (rows, columns), as drawn: the file's numbers (plan 28a, D1)
    raw: np.ndarray             # the same, stored units
    colour: Optional[np.ndarray] = None    # what the colours show, when it isn't the height


@dataclass
class Bars3dModel:
    grid: matrix.Grid
    panels: List[Panel]
    x: np.ndarray               # each column's centre
    y: np.ndarray               # each row's centre, row 0 first: at the back
    z: np.ndarray               # the first panel's heights
    zf: float
    zlim: Tuple[float, float]
    norm: mcolors.Normalize
    cmap: str
    x_label: str
    y_label: str
    z_label: str
    colour_label: Optional[str]            # the colour bar, when the colours aren't the heights
    elev: float
    azim: float
    zoom: float
    note: Optional[str]         # cells without a number
    sums: Optional[np.ndarray] = None      # (a matrix's row sums aren't shown here)
    z_prefix: float = 1.0       # numbers shown per drawn number on the height axis (its unit prefix, D1)
    z_plain: Optional[str] = None   # the heights' automatic label with the stored unit
    xf: float = 1.0
    yf: float = 1.0
    lines: Tuple = ()
    axes: List[Any] = field(default_factory=list)            # a 3D axes per panel
    bars: List[List[Any]] = field(default_factory=list)      # per panel, a collection per bar
    quick: List[Any] = field(default_factory=list)           # per panel, all bars in one collection


def _panels(d, spec, style: Style) -> Tuple[matrix.Grid, List[Panel]]:
    """Re and Im side by side (two panels), or one. `abs_phase`: height the magnitude, colour the phase."""
    if spec["complex"] == "abs_phase" and d.values[spec["values"][0]].dtype.startswith("complex"):
        g = matrix.read_grid(d, {**spec, "complex": "abs"}, style)
        phase = matrix.read_grid(d, {**spec, "complex": "phase"}, style).blocks[0].raw
        return g, [Panel("", g.blocks[0].z, g.blocks[0].raw, colour=phase)]
    g = matrix.read_grid(d, {**spec, "complex": "abs" if spec["complex"] == "abs_phase" else spec["complex"]}, style)
    return g, [Panel(b.title, b.z, b.raw) for b in g.blocks]


def prepare(d, spec, style: Style, **kw) -> Bars3dModel:
    d = r.flat(d)
    g, panels = _panels(d, spec, style)
    view = r.call_kwargs(spec, style, "view_init")
    zoom = r.call_kwargs(spec, style, "set_box_aspect").get("zoom", 1.0)
    rows, columns = panels[0].height.shape
    why = too_many(rows, columns)
    if why:
        raise r.RenderError(why)
    heights = np.concatenate([np.ravel(p.height) for p in panels]).astype(float)
    finite = heights[np.isfinite(heights)]
    low, high = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
    empty = int(np.isnan(heights).sum())
    zlim = (min(low, 0.0), max(high, 0.0))
    if zlim[0] == zlim[1]:
        zlim = (0.0, 1.0)
    v = d.values[g.value]
    q = r.find_quantity(style, g.value, v.label, spec["complex"] if v.dtype.startswith("complex") else None)
    xa, ya = d.axes[spec["x"]], d.axes[spec["y"]]
    phase = panels[0].colour is not None
    norm = mcolors.Normalize(-np.pi, np.pi) if phase else mcolors.Normalize(low, high if high > low else low + 1)
    cmap = style.lbd.bars3d.phase_cmap if phase else q.cmap or style.lbd.bars3d.cmap or style.rc("image.cmap")
    colour_label = axis_label(f"arg {v.label}", "rad", style.lbd.labels.unit_format) if phase else None
    return Bars3dModel(
        grid=g, panels=panels, x=np.arange(columns, dtype=float), y=rows - 1.0 - np.arange(rows), z=panels[0].height,
        zf=g.zf, zlim=zlim, norm=norm, cmap=cmap, colour_label=colour_label,
        x_label=axis_label(xa.label, g.col_unit, style.lbd.labels.unit_format),
        y_label=axis_label(ya.label, g.row_unit, style.lbd.labels.unit_format),
        z_label=axis_label(g.label, g.unit, style.lbd.labels.unit_format),
        z_prefix=g.prefix, z_plain=axis_label(g.label, g.raw_unit, style.lbd.labels.unit_format),
        elev=view.get("elev", 30), azim=view.get("azim", -60), zoom=zoom,
        note=f"{empty} cell{'s' * (empty != 1)} {'are' if empty != 1 else 'is'} empty" if empty else None)


def operated(m: Bars3dModel, raw: np.ndarray, factor: float, unit: str, label: str, z_label: str) -> Bars3dModel:
    """The same bars with other numbers (`raw` in stored units), for Explore's operations: drawn
    in the numbers shown (`factor` per stored number), so without a unit prefix of their own."""
    height = raw * factor
    finite = height[np.isfinite(height)]
    low, high = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
    grid = dataclasses.replace(m.grid, blocks=[matrix.GridBlock("", height, raw)], label=label, unit=unit, zf=factor,
                               prefix=1.0)
    return dataclasses.replace(m, grid=grid, panels=[Panel("", height, raw)], z=height, zf=factor, z_label=z_label,
                               zlim=(min(low, 0.0), max(high, 0.0) or 1.0), colour_label=None,
                               norm=mcolors.Normalize(low, high if high > low else low + 1), axes=[], bars=[], quick=[])


def stacked(fig, panels: int) -> bool:
    """Re and Im one above the other when the figure is narrower than twice its height: side by side
    each plot would get less than a square."""
    width, height = fig.get_size_inches()
    return panels > 1 and width < panels * height


def make_axes(fig, m: Bars3dModel):
    n = len(m.panels)
    rows, columns = (n, 1) if stacked(fig, n) else (1, n)
    m.axes = [fig.add_subplot(rows, columns, k + 1, projection="3d", computed_zorder=False) for k in range(n)]
    return m.axes[0]


def _ticks(places: np.ndarray, texts: List[str]) -> Tuple[np.ndarray, List[str]]:
    step = max(1, int(np.ceil(len(texts) / r.MAX_ELEMENT_TICKS)))
    return places[::step], texts[::step]


# ---- fitting the texts: measured at each drawing, as the angle and the size change what fits ----

TITLE_PADS = np.arange(0.0, 80.0, 0.5)     # the axis titles' distances tried, in matplotlib's 3D "points"


def _boxes(texts, renderer) -> np.ndarray:
    """The drawn boxes (x0, y0, x1, y1) of texts, in pixels."""
    return np.array([t.get_window_extent(renderer).extents for t in texts]).reshape(-1, 4)


def _clashes(a: np.ndarray, b: np.ndarray, gap: float) -> np.ndarray:
    """For each box of `a`, whether it comes closer than `gap` to a box of `b`."""
    if not len(a) or not len(b):
        return np.zeros(len(a), dtype=bool)
    apart = ((a[:, None, 2] + gap <= b[None, :, 0]) | (b[None, :, 2] + gap <= a[:, None, 0])
             | (a[:, None, 3] + gap <= b[None, :, 1]) | (b[None, :, 3] + gap <= a[:, None, 1]))
    return (~apart).any(axis=1)


def _tick_texts(axis, renderer) -> List[Any]:
    """The tick labels as they will be drawn: placing a 3D axis's ticks needs the drawing's projection."""
    axis.get_tightbbox(renderer)
    shown = [t.label1 for t in axis.get_major_ticks(len(axis.get_majorticklocs()))]
    return [t for t in shown if t.get_visible() and t.get_text().strip()]


def _thin(axis, places: np.ndarray, texts: Optional[List[str]], renderer, gap: float) -> None:
    """Every n-th tick label, the fewest left out so that none overlap. `texts` None: numbers."""
    axis.set_ticks(places, texts)
    boxes = _boxes(_tick_texts(axis, renderer), renderer)
    step = 1
    while step < len(boxes):
        kept = boxes[::step]
        if not any(_clashes(kept[k:k + 1], kept[k + 1:], gap).any() for k in range(len(kept) - 1)):
            break
        step += 1
    axis.set_ticks(places[::step], None if texts is None else texts[::step])


def _thin_numbers(axis, renderer, gap: float) -> None:
    """The height axis's usual numbers, every n-th of them when they overlap."""
    axis.set_major_locator(matplotlib.ticker.AutoLocator())
    low, high = sorted(axis.get_view_interval())
    places = np.array([v for v in axis.get_majorticklocs() if low <= v <= high])
    _thin(axis, places, None, renderer, gap)


def _place_title(axis, obstacles: np.ndarray, renderer, gap: float) -> np.ndarray:
    """The axis title just beyond the texts in its way. Its place moves in a straight line with
    `labelpad`, so two measurements give every place; the nearest one that is clear is taken."""
    if not axis.label.get_text():
        return np.empty((0, 4))
    places = []
    for pad in (TITLE_PADS[0], TITLE_PADS[-1]):
        axis.labelpad = pad
        axis.get_tightbbox(renderer)
        places.append(axis.label.get_window_extent(renderer).extents)
    near, far = places
    tried = near + np.outer((TITLE_PADS - TITLE_PADS[0]) / (TITLE_PADS[-1] - TITLE_PADS[0]), far - near)
    clear = ~_clashes(tried, obstacles, gap)
    axis.labelpad = TITLE_PADS[int(np.argmax(clear))] if clear.any() else TITLE_PADS[-1]
    axis.get_tightbbox(renderer)
    return _boxes([axis.label], renderer)


def fit_texts(m: Bars3dModel, style: Style, renderer) -> None:
    """Cell labels thinned until none overlap, the height numbers too, and each axis title placed
    beyond the labels in its way, as far as the style's label distance."""
    pt = renderer.points_to_pixels(1.0)
    gap = pt                                             # between two labels
    for a in m.axes:
        a.apply_aspect()                                 # where the axes will be drawn
        a.M = a.get_proj()                               # (the angle may have changed since the last drawing)
        a.invM = np.linalg.inv(a.M)
        _thin(a.xaxis, *_ticks(m.x, m.grid.col_labels), renderer, gap)
        _thin(a.yaxis, *_ticks(m.y, m.grid.row_labels), renderer, gap)
        _thin_numbers(a.zaxis, renderer, gap)
        obstacles = np.vstack([_boxes(_tick_texts(axis, renderer), renderer) for axis in (a.xaxis, a.yaxis, a.zaxis)])
        for name, axis in (("x", a.xaxis), ("y", a.yaxis)):
            title_gap = max(style.rc("axes.labelpad"), 1.0) * pt
            obstacles = np.vstack([obstacles, _place_title(axis, obstacles, renderer, title_gap)])


def _titles_in_layout(axis) -> None:
    """matplotlib leaves a 3D axis's title out of the figure's layout, so a title could be cut off at
    the figure's edge or run into the colour bar: here it counts."""
    whole = axis.get_tightbbox
    axis.get_tightbbox = lambda renderer=None, *, for_layout_only=False: whole(renderer)


class _Fit(Artist):
    """Fits the texts at each drawing (fit_texts), before anything is drawn. Under a layout engine
    the layout is worked out again for the fitted texts, and the texts fitted to the new places."""

    def __init__(self, m: Bars3dModel, style: Style):
        super().__init__()
        self.model, self.style = m, style
        self.set_zorder(-2)
        self.set_in_layout(False)

    def draw(self, renderer) -> None:
        fit_texts(self.model, self.style, renderer)
        engine = self.get_figure(root=True).get_layout_engine()
        if isinstance(engine, matplotlib.layout_engine.ConstrainedLayoutEngine):
            engine.execute(self.get_figure(root=True))
            fit_texts(self.model, self.style, renderer)


def _bar_colours(m: Bars3dModel, p: Panel) -> np.ndarray:
    cmap = matplotlib.colormaps[m.cmap]
    return cmap(m.norm(p.height if p.colour is None else p.colour))


def _draw_bars(ax, m: Bars3dModel, p: Panel, style: Style) -> List[Any]:
    """A collection per bar: whole bars can be put in order, one behind the other. `bar3d` alone
    sorts the faces of all bars by their mean depth, which can show a far side in front of a near bar."""
    width, look = style.lbd.bars3d.width, style.kw("bars3d")
    alpha = look.pop("alpha", 1.0)
    colours = _bar_colours(m, p)
    bars = []
    for i, y in enumerate(m.y):
        for j, x in enumerate(m.x):
            h = p.height[i, j]
            if np.isfinite(h):
                faces = BOX * (width, width, h) + (x - width / 2, y - width / 2, 0.0)
                shaded = np.c_[colours[i, j][None, :3] * SHADE[:, None], np.full(6, alpha)]
                bar = Poly3DCollection(faces, facecolors=shaded, **look)
                ax.add_collection3d(bar, autolim=False)
                bars.append(bar)
    return bars


def _quick_bars(ax, m: Bars3dModel, p: Panel, style: Style) -> Any:
    """All bars in one collection, for the moments of turning: quicker, its faces sorted one by one."""
    width = style.lbd.bars3d.width
    x, y = np.meshgrid(m.x, m.y)
    ok = np.isfinite(p.height)
    half = width / 2
    quick = ax.bar3d(x[ok] - half, y[ok] - half, np.zeros(int(ok.sum())), width, width, p.height[ok],
                     color=_bar_colours(m, p)[ok], edgecolor="none", alpha=style.kw("bars3d").get("alpha", 1.0))
    quick.set_visible(False)
    return quick


def order_bars(m: Bars3dModel) -> None:
    """Far bars first: bars don't overlap, so whole bars drawn far to near are always right."""
    for a, p, bars in zip(m.axes, m.panels, m.bars):
        x, y = np.meshgrid(m.x, m.y)
        ok = np.isfinite(p.height)
        depth = proj3d.proj_transform(x[ok], y[ok], np.zeros(x[ok].size), a.get_proj())[2]
        for rank, k in enumerate(np.argsort(-depth)):
            bars[k].set_zorder(rank + 1)


def set_draft(m: Bars3dModel, draft: bool) -> None:
    """The quick picture while turning, where there is one."""
    for bars, quick in zip(m.bars, m.quick):
        if quick is not None:
            quick.set_visible(draft)
            for bar in bars:
                bar.set_visible(not draft)


class _InOrder(Artist):
    """Puts the bars in order at each drawing, whatever the angle is by then, also for an export.
    It belongs to the figure and comes first, so the axes sort their bars after it."""

    def __init__(self, m: Bars3dModel):
        super().__init__()
        self.model = m
        self.set_zorder(-1)
        self.set_in_layout(False)

    def draw(self, renderer) -> None:
        order_bars(self.model)


def set_angle(fig, elev: float, azim: float, zoom: float) -> None:
    """Every panel of the figure at one angle and zoom."""
    for ax in fig.axes:
        if hasattr(ax, "view_init"):
            box = ax.get_box_aspect()
            ax.view_init(elev=elev, azim=azim)
            ax.set_box_aspect(box, zoom=zoom)


def draw(fig, ax, m: Bars3dModel, d, spec, style: Style):
    """Draw a Bars3dModel on the axes of `make_axes`; returns the colour scale."""
    if not m.axes:
        raise r.RenderError("3D bars need a figure of their own: leave out ax=")
    rows, columns = len(m.y), len(m.x)
    m.bars, m.quick = [], []
    one_above_other = m.axes[0].get_subplotspec().get_gridspec().nrows > 1
    for a, p in zip(m.axes, m.panels):
        m.bars.append(_draw_bars(a, m, p, style))
        m.quick.append(_quick_bars(a, m, p, style) if rows * columns > QUICK_ABOVE else None)
        if rows * columns > QUICK_ABOVE:
            a.set_rasterization_zorder(rows * columns + 2)     # in a vector file: one picture, not megabytes of faces
        a.set_xlim(-0.5, columns - 0.5)
        a.set_ylim(-0.5, rows - 0.5)
        a.set_zlim(*m.zlim)
        a.set_xticks(*_ticks(m.x, m.grid.col_labels))
        a.set_yticks(*_ticks(m.y, m.grid.row_labels))
        a.set_xlabel(m.x_label)
        a.set_ylabel(m.y_label)
        # the heights' unit prefix on the tick labels (D1; LBD's ticks leave 3D axes to this file)
        ticks.mark_prefix(a.zaxis, m.z_prefix, m.grid.unit, m.z_plain)
        ticks.use_prefix(a, a.zaxis, m.z_prefix)
        _titles_in_layout(a.xaxis)
        _titles_in_layout(a.yaxis)
        box = r.call_kwargs(spec, style, "set_box_aspect").get("aspect") or (columns, rows, 0.75 * max(rows, columns))
        a.set_box_aspect(tuple(box), zoom=m.zoom)        # LBD's box from the cells, unless an aspect is given
        a.view_init(elev=m.elev, azim=m.azim)
        corner = []                                      # texts in the axes' empty top left corner
        if p.title and one_above_other:
            corner.append(p.title)                       # (above the plot it would take height, which is short)
        elif p.title:
            a.set_title(p.title, loc="left")             # (the centre is the figure's own title)
        if m.colour_label or not style.lbd.colorbar.visible:     # the colour bar doesn't say the height
            corner.append(m.z_label)
        if corner:
            a.text2D(0.0, 1.0, "\n".join(corner), transform=a.transAxes, ha="left", va="top")
    fig.add_artist(_InOrder(m))
    fig.add_artist(_Fit(m, style))
    if m.note:
        _warn(m.note, r.RenderWarning)
    scale = ScalarMappable(norm=m.norm, cmap=m.cmap)
    heights = None if m.colour_label else (m.z_prefix, m.grid.unit, m.z_plain)    # the colours show the heights
    bar = r._colorbar(fig, scale, m.axes, style, m.colour_label or m.z_label, spec=spec, prefix=heights)
    for a in m.axes:
        a.set_anchor("C")                                # (a colour bar of several axes pushes them to its side)
    if bar is not None and m.colour_label and r.call_kwargs(spec, style, "colorbar").get("ticks") is None:
        bar.set_ticks([-np.pi, 0, np.pi], labels=["−π", "0", "π"])     # the phase, unless ticks are given
    return scale


# What 3D bars' drawing sets itself (plan 28a §3): the cells' places and names on x and y, the
# box from the cells (its zoom: kwargs.set_box_aspect), and the height axis from the data
CELLS_WHY = "the bars stand at the cells' places, with the rows' and columns' names as ticks"
SET_BY_LBD = {
    **{f"axes.{k}": CELLS_WHY for k in ("xlim", "ylim", "xticks", "yticks", "xticklabels", "yticklabels", "xscale",
                                        "yscale", "xmargin", "ymargin")},
    **{f"axes.{k}": "LBD makes the 3D box from the cells: its zoom and aspect are kwargs.set_box_aspect"
       for k in ("aspect", "adjustable", "box_aspect")},
}

def panels(ax, m: Bars3dModel) -> List[Any]:
    """The axes the view's `axes` group goes on: every panel (Re and Im), not only the first."""
    return list(m.axes) or [ax]


KIND = Kind("bars3d", "3D bars", fits, resolve, prepare, draw,
            frozenset({"x", "y", "index", "kwargs", "re_im", "abs_phase"}),
            make_axes=make_axes, set_by_lbd=SET_BY_LBD, three_d=True, panels=panels)
