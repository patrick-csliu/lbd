"""Explore sessions: interactive views of a data file, drawn by matplotlib.

The Explore view is the figure engine (lbd.plot) made interactive. Each open Explore tab has a
session here that keeps, between requests:

- the file's data and the plot worked out from it (`prepare_curves` / `prepare_map`, the same
  code the figures use, so both look the same);
- the data reduced to the screen (lbd.plot.reduce): a pyramid for maps, min/max per pixel column
  for curves. matplotlib only ever gets about one value per pixel, so it never averages anything
  away, and a redraw stays fast however big the file is;
- one matplotlib figure the size of the browser's panel. Its layout is frozen after the first
  drawing, so the plot area doesn't move while zooming.

A render answers with the picture's pixels and the mapping between pixels and data, so the browser
can draw cursors and markers on top without asking again. Values the user picks are read from the
full data, never from the picture.

Renders share lbd.plot's RENDER_LOCK: matplotlib's settings are global.
"""

from __future__ import annotations

import io
import copy
import dataclasses
import functools
import json
import math
import re
import secrets
import threading
import time
import warnings
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import matplotlib
import matplotlib.colors as mcolors
import matplotlib.ticker
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

import lbd
from lbd.plot import render as rnd
from lbd.plot import scatter as scatter_mod
from lbd.plot import ticks as lbd_ticks
from lbd.plot.reduce import (STATS, CurvePyramid, MapPyramid, ReduceError, cell_edges, curve_minmax, grown, in_view,
                              occupied_points, thin_in_order)
from lbd.plot.style import Style, from_dict
from lbd.plot.units import prefix_scale

from . import crange as crange_mod, equations, hearing, kinds, log, memory, plugin_values, summaries
from .config import LOOKS_DEFAULTS
from . import operations as ops_mod

# The plot types Explore shows: those with an Explore class (lbd_viewer.kinds), read when used
KINDS = rnd.kinds.Names(lambda: tuple(k for k in tuple(rnd.kinds.KINDS) if k in kinds.interactions()))
# What Explore takes from a file's saved figure view (`/plot` spec), only the first time it opens a
# file it remembers nothing for (plan 20.2): the data choices and the scales, by the view's paths
# (lbd.plot.view). Never the figure's style, labels, calls, limits or looks. One list, served to
# the page (/api/state "explore_first_view").
FIRST_VIEW_KEYS = ("values", "kind", "complex", "x", "y", "series", "index", "all", "color", "axes.xscale",
                   "axes.yscale")
# A panel's plot is a view of lbd.plot (plan 28a §4): the data choices, each plot type's own choices
# in `lbd.<kind>` (a panel keeps every type's, each type reads its own), Equal axes as
# `axes.aspect` "equal" with `axes.adjustable` "datalim". The log scales and colours are Explore's
# view settings (`apply`). Explore's looks (Display: Grid, Show points) are matplotlib settings
# over Explore's style (plan 28a §6): `LOOKS` names each look's rcParam. A panel's own are its view
# settings' `rcparams`; under them, the looks Settings → Explore starts each plot type with
# (config.LOOKS_DEFAULTS: on there is on; off is the style's), then Explore's built-in style.
LOOKS = {"grid": "axes.grid", "points": "lines.marker"}
POINT = "."                                     # lines.marker for Show points: a small dot, as on the Figure page
NO_MARKER = ("None", "none", "", " ")           # lines.marker values that draw no marker
# The keys of a view remembered by an LBD before plan 28a (Explore's own state then): such a view
# starts afresh (`older_view`).
OLDER_KEYS = ("options", "x_scale", "y_scale", "right_scale", "limits")


def explore_style() -> Style:
    """Explore's own look (plan 20.2): LBD's built-in style, the same for every file and computer;
    never a preset, a style file or a file's own style. Explore's settings (point size, grid and
    points to start with) come on top."""
    return Style()
UNSORTED_LIMIT = 200_000   # a curve with unsorted x and more points than this is thinned for drawing
# Above this many curves on screen, they are painted into one picture with Pillow (paint_lines)
# instead of drawn line by line: matplotlib needs ~0.7 ms per line, so 1000 curves would take most
# of a second; Pillow paints them in a few tens of milliseconds (without antialiasing).
RASTER_ABOVE = 30
ERROR_BARS_MAX = 2000      # points of a curve with error bars (an analysis's result, plan 35 §9); more: none
# Show points (16.39): finding the dots reads every stored point in view. Measured on 1000 traces
# of 10 000 points: about 100 ms more per picture at 1.6 million points in view, 380 ms at all
# 10 million (one curve of 1 million: 25 ms). Above this many points in view the dots are left
# out, with a note, so a picture stays quick.
DOTS_LIMIT = 1_500_000
# Tick labels the layout makes room for, so zooming (more digits) never needs a new layout.
WIDEST_TICK = "\u22128.888888"
# A colour bar's tick labels (its range changes with the data, not with zooming), and the part of
# the last x tick label that hangs over the plot's right edge (half of a label this wide).
COLORBAR_TICK = "\u22128888"
OVERHANG_TICK = "\u221288.88"
MAX_DPR = 2.0
MAX_LIMIT = 1e300          # view limits beyond this: matplotlib's transforms overflow (F-602)
PICK_RADIUS_PX = 12.0
FORMATS = ("raw", "png")
# Colour maps offered in the Explore view: perceptually even ones, a diverging one for signed data,
# a cyclic one for phases. Any matplotlib colour map name is accepted.
CMAPS = ("viridis", "plasma", "magma", "cividis", "gray", "RdBu", "twilight")


class ExploreError(ValueError):
    """A request the Explore view can't do; the message says what to do instead."""

    cause = lbd.io.YOUR_ACTION      # plan 30 §3d.2


class AskFirst(ExploreError):
    """Reading this needs more than the free memory (and no maximum is set): the page asks
    "Try anyway" / "Cancel" first (memory.need, plan 20, 20.7 and 20.9)."""

    cause = lbd.io.THE_COMPUTER      # plan 30 §3d.2

    def __init__(self, message: str, need: int, free: int):
        super().__init__(message)
        self.need, self.free = need, free


class ExploreClosed(ExploreError):
    """The session was closed (unused for a while, or its page moved on) while a request used it."""


def paint_lines(lines, colors: np.ndarray, width: int, height: int, thickness: float,
                dots: Optional[Sequence[Tuple[np.ndarray, np.ndarray]]] = None, dot_size: int = 2) -> np.ndarray:
    """Paint polylines into an RGBA picture (height × width), in order, later lines on top.

    `lines`: (px, py) per line in pixels of the picture (x to the right, y down), NaN breaking a
    line; `colors`: RGBA (0-255) per line. Uses Pillow's line drawing (C, no antialiasing).
    `dots` (Show points, 16.39): (px, py) per line, each a square of `dot_size` pixels in the
    line's colour, painted over the lines, later lines' dots on top."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    w = max(1, int(round(thickness)))
    for (px, py), color in zip(lines, colors):
        ok = np.isfinite(px) & np.isfinite(py)
        # each unbroken stretch is one polyline
        bounds = np.flatnonzero(np.diff(np.r_[False, ok, False].astype(np.int8)))
        fill = tuple(int(c) for c in color)
        for a, b in zip(bounds[0::2], bounds[1::2]):
            pts = np.column_stack([px[a:b], py[a:b]]).ravel()
            if b - a == 1:                                 # a single point: a dot
                pts = np.r_[pts, pts]
            draw.line(pts.tolist(), fill=fill, width=w)
    out = np.array(img)
    if dots:
        _paint_dots(out, dots, colors, dot_size)
    return out


def _paint_dots(out: np.ndarray, dots: Sequence[Tuple[np.ndarray, np.ndarray]], colors: np.ndarray, size: int) -> None:
    """Paint squares of `size` pixels around the dots of each line into `out` (height × width ×
    4), in the line's colour; where dots of several lines meet, the later line's. All lines at
    once with numpy: Pillow would take a call per pixel of the square and line."""
    height, width = out.shape[:2]
    counts = [len(px) for px, _ in dots]
    if not sum(counts):
        return
    line = np.repeat(np.arange(len(dots)), counts)
    # each dot's top-left pixel (px - pad/2 rounded down), on a grid with room for squares that
    # start above or left of the picture: shifted by pad, so dots in the picture never round below 0
    pad = size - 1
    left = (np.concatenate([px for px, _ in dots]) + pad / 2).astype(np.int64)
    top = (np.concatenate([py for _, py in dots]) + pad / 2).astype(np.int64)
    ok = (left >= 0) & (left < width + pad) & (top >= 0) & (top < height + pad)
    corner = np.full((height + pad, width + pad), -1, dtype=np.int64)   # the last line with a dot there
    np.maximum.at(corner.reshape(-1), top[ok] * (width + pad) + left[ok], line[ok])
    # a pixel shows the last line of the dots whose square covers it: its corner up to size-1 pixels up and left
    owner = np.full((height, width), -1, dtype=np.int64)
    for i in range(size):
        for j in range(size):
            np.maximum(owner, corner[pad - j:pad - j + height, pad - i:pad - i + width], out=owner)
    painted = owner >= 0
    out[painted] = colors[owner[painted]]


def _checked_dpr(dpr: Any) -> float:
    """The screen's device pixel ratio, from 1 to MAX_DPR (F-603: not a number is refused)."""
    try:
        v = float(dpr)
    except (TypeError, ValueError):
        v = float("nan")
    if not np.isfinite(v):
        raise ExploreError(f"the screen's pixel ratio must be a number, not {dpr!r}")
    return float(min(max(v, 1.0), MAX_DPR))


def _checked_index(header: Any, spec: Dict[str, Any]) -> Dict[str, Any]:
    """`spec` with every slider position on its axis (F-603: past the end was a 500). A negative
    position counts from the end, as everywhere else (`-1` is the last point: F-1002); it is
    given back as the position it means."""
    index = spec.get("index") or {}
    if not isinstance(index, dict):
        raise ExploreError("the slider positions are given as {axis: position}")
    out = {}
    for a, i in index.items():
        if a not in header.axes:
            out[a] = i
            continue                                  # not this file's: resolve_spec says so
        n = len(header.axes[a].data)
        if isinstance(i, bool) or not isinstance(i, int) or not -n <= i < n:
            raise ExploreError(f"the slider position {i!r} is outside the axis '{a}' (0 … {n - 1}, or −1 for the last)")
        out[a] = i % n
    return {**spec, "index": out} if "index" in spec and spec["index"] is not None else spec


def _is_sorted(x: np.ndarray) -> bool:
    """Increasing or decreasing (missing points aside): what curve_minmax needs."""
    f = x[np.isfinite(x)]
    if f.size < 2:
        return True
    d = np.diff(f)
    return bool(np.all(d >= 0) or np.all(d <= 0))


def _data_range(arrays) -> Tuple[float, float]:
    """The lowest and highest finite number of `arrays`; (inf, -inf) when there is none."""
    lo, hi = np.inf, -np.inf
    for a in arrays:
        a = np.asarray(a, dtype=float)
        f = a[np.isfinite(a)]
        if f.size:
            lo, hi = min(lo, float(f.min())), max(hi, float(f.max()))
    return lo, hi


def _finite_range(arrays) -> Tuple[float, float]:
    """`_data_range`, widened to show something: 0 … 1 without numbers, ± 0.5 around one."""
    lo, hi = _data_range(arrays)
    if not np.isfinite(lo):
        return 0.0, 1.0
    return (lo - 0.5, hi + 0.5) if lo == hi else (lo, hi)


def full_text(label: Any) -> str:
    """A label's whole text, also when the layout shortened it to fit (`_shorten`); a text set
    anew since then (another plot) is taken as it is."""
    shown = label.get_text()
    return label._lbd_full if getattr(label, "_lbd_shown", None) == shown and hasattr(label, "_lbd_full") else shown


def _locked(method):
    """Run a session's step under the session's own lock (16.22): a change of the plot
    (`set_spec`) and a picture or read-out never overlap, so a step never sees the new kind with
    the old plot. The session lock is always taken before lbd.plot's RENDER_LOCK."""
    @functools.wraps(method)
    def run(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return run


class ExploreSession:
    """One Explore tab's view of a file. Create with `open_session`; all drawing happens in
    `render`, under the render lock. Every step that reads or changes the session holds
    `self.lock` (an RLock: the server holds it across several steps of one request)."""

    def __init__(self, path: Path, version: str, spec: Dict[str, Any], style: Style,
                 width: int, height: int, dpr: float, saved_view: bool = True, summarise: bool = True,
                 bare: bool = False, looks: Optional[Callable[[], Dict[str, Dict[str, bool]]]] = None,
                 point_px: Optional[Callable[[], int]] = None, view_keys: Optional[Tuple[str, ...]] = None):
        """`saved_view` False: the file's saved figure view (/plot) is not used at all (the
        Library's automatic previews, plan 8c, depend on the data only). `summarise` False: a
        map bigger than memory is refused instead of summarised (previews, drawn in the
        background, never start reading a whole large file). `bare` True: only the data, filling
        the picture: no axes, tick labels, axis labels, colour bar, legend or second axis (the
        Library's previews: a thumbnail of the data, small and the same for every file)."""
        if width < 50 or height < 50:
            raise ExploreError(f"the plot area is too small ({width}×{height} px); make the window larger")
        self.lock = threading.RLock()
        self.id = secrets.token_urlsafe(9)
        self.path, self.version, self.base_style = path, version, style
        self.style = style                            # with the looks over it (_set_looks)
        self.own_looks: Dict[str, Any] = {}           # the panel's own looks (its view settings' rcparams)
        self._styles: Dict[str, Style] = {}
        self.saved_view = saved_view
        # Explore takes only these of the file's saved view (FIRST_VIEW_KEYS: the data choices):
        # never its title, labels, annotations or looks (F-615). None: all of it (previews)
        self.view_keys = view_keys
        self.summarise = summarise
        self.looks = looks                            # Settings → Explore: look options a plot starts with (18.2)
        self.point_px = point_px                      # Settings → Explore: Size of points, CSS pixels (19, 3c)
        self.bare = bare
        self._memory_said = False                     # the low-memory note: told once per session
        self._notes: List[str] = []
        self.last_used = time.monotonic()
        # axes are read whole (20.7: never by part), twice here: the memory rule asks first when
        # they don't fit in the free memory (a preview never asks: it says so)
        try:
            with memory.whole(2 * memory.axes_bytes(path), f"reading the axes of {Path(path).name} whole"):
                # with the values plugins keep in the file or made here (plugin_values.py, plan 35 §9)
                self.header = self._read(plugin_values.header(path, lbd.info(path)))
                # the file's data as read (flat view); `self.data` is what the plot kind draws from it
                # (curves: a variable sweep on its real axes, 16.41)
                self.flat_data = self._read(plugin_values.header(path, lbd.load(path, values=[])))
        except AskFirst as e:
            if summarise:
                raise
            raise ExploreError(f"the axes of this file need about {memory.size_text(e.need)}, too much for a preview; "
                               "open it in Explore") from None
        self.data = self.flat_data
        self.dpr = _checked_dpr(dpr)
        dpi = 96 * self.dpr                           # 1 CSS pixel = 1/96 inch, as in browsers
        self.fig = Figure(figsize=(width / 96, height / 96), dpi=dpi)
        FigureCanvasAgg(self.fig)
        self.set_spec(spec)

    @_locked
    def set_spec(self, spec: Dict[str, Any]) -> None:
        """Show other plot settings (values, kind, axes, slices, complex mode). The data already
        read is kept; values not read yet are read now. Settings that can't be shown leave the plot
        as it was: what is drawn and what the read-outs take always belong together."""
        before = {k: self.__dict__[k] for k in self._PLOT_STATE if k in self.__dict__}
        try:
            self._set_spec(spec)
        except BaseException:
            for k in self._PLOT_STATE:
                self.__dict__.pop(k, None)
            self.__dict__.update(before)
            raise

    # what set_spec changes before the new plot is ready
    _PLOT_STATE = ("asked", "spec", "base_kind", "data", "flat_data", "zspan", "base_model", "error_bars",
                   "style", "looks_now", "points", "raw_model", "complex_key", "model", "ops_key", "ops_result",
                   "ops_shown", "ops_list", "eq_legend", "eq_state", "settings")

    def _set_spec(self, spec: Dict[str, Any]) -> None:
        spec = _checked_index(self.header, spec)
        self.asked = dict(spec)                      # as asked (a resolved spec leaves out e.g. series "none")
        held = self._summaries()                      # let go once the new plot is set up (20.19)
        self._newer_made()
        older = [k for k in OLDER_KEYS if k in spec]
        if older:
            raise ExploreError(f"this plot's settings were made by an older LBD (they hold {', '.join(older)}), "
                               "which this LBD doesn't read: close the panel and add it again")
        with hearing.leave_out(rnd.RenderWarning):    # the same checks run again on the loaded data
            resolved = rnd.resolve_spec(self.header, spec, warn_unused=False)
        needed = rnd.needed_values(self.header, resolved)
        partners = self._error_partners(resolved)                 # an analysis's result: its error too
        needed = list(needed) + [e for e in partners.values() if e not in needed]
        loaded = [n for n, v in self.flat_data.values.items() if v.data is not None]
        if not set(needed) <= set(loaded):
            # whole if they fit in the memory available, else read by part (plan 6d, memory.py)
            names = sorted(set(needed) | set(loaded))
            self.flat_data = self._read(plugin_values.with_values(
                memory.load_values(self.path, plugin_values.own(names), self.version), self.path, names))
        new = rnd.resolve_spec(self.flat_data, spec, warn_unused=False)
        if new["kind"] not in KINDS:
            raise ExploreError(f"Explore can't show {rnd.kinds.KINDS[new['kind']].title} plots yet; use the Figure page")
        # a plugin's type with plain data axes is read as curves (kinds/plugin_types.py, plan 35)
        base = getattr(kinds.interactions().get(new["kind"]), "base", None) or new["kind"]
        self.data = rnd.for_kind(self.flat_data, base)
        self.spec, self.base_kind = new, base
        self._set_looks()
        # A map with more cells (curves with more points) than the memory available holds is shown
        # from its summary, made once (and kept on disk) by reading the file part by part
        # (summaries.py, plan 6d).
        big = None
        try:
            if self.base_kind == "curve":
                big = self._big_curves(new)
            elif self.base_kind == "heatmap":
                v = self.data.values[new["values"][0]]
                shape = (len(self.data.axes[new["y"]].data), len(self.data.axes[new["x"]].data))
                if new["y"] in v.axes and new["x"] in v.axes and summaries.too_big(shape):
                    if not self.summarise:
                        raise ExploreError(f"this map has {shape[0]:,} × {shape[1]:,} cells, too many for a preview; "
                                           "open it in Explore (it is prepared each time it is opened)")
                    big = summaries.shared().summarise(
                        self.path, self.version, summaries.BigMap(v, new["x"], new["y"], new["index"], new["complex"]))
        except summaries.NothingToShrink:
            # a summary would be as large as the data (or can't show this, 20.9): draw the data
            # itself, read whole
            big = None
            if not all(isinstance(self.flat_data.values[n].data, np.ndarray) for n in needed):
                with memory.whole(0, "reading this data whole"):
                    names = sorted(set(needed) | set(loaded))
                    self.flat_data = self._read(plugin_values.with_values(
                        lbd.load(self.path, values=plugin_values.own(names)), self.path, names))
            self.data = rnd.for_kind(self.flat_data, base)
        if big is not None:
            self._note_memory(big)
        # The plot as prepared from the data; operations (view setting "ops") draw a model made
        # from it (operations.py), the base model stays for the stored values.
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
            self._check_open()
            if self.base_kind == "curve":
                self.base_model = rnd.prepare_curves(self.data, self.spec, self.style, big=big, whole_span=True, two_axes=True)
            elif self.base_kind != "heatmap":
                self.base_model = kinds.interactions()[self.base_kind].prepare(self)
            else:
                # colours from every slider position (crange.py): the colour bar's prefix from
                # that range too, so it stays while the slider moves
                now = getattr(self, "settings", None) or {}
                whole = crange_mod.peek(self, now) if now.get("crange") == "all" else None
                self.zspan = (whole.lo, whole.hi) if whole is not None and np.isfinite(whole.lo) else None
                self.base_model = rnd.prepare_map(self.data, self.spec, self.style, big=big, zspan=self.zspan)
                if isinstance(self.base_model, rnd.groupmap.GroupMapModel) and summaries.too_big((self.base_model.z.size, 1)):
                    raise ExploreError("too many points to draw as a map; show it as curves, or save a part")
        self.error_bars = self._error_lines(partners) if self.base_kind == "curve" and big is None else []
        for v in self.data.values.values():           # a value read by part: the next slider positions
            if isinstance(v.data, memory.Cached):
                v.data.read_ahead()
        self.raw_model = self.base_model                 # the file's data: read-outs' stored values
        self.complex_key: Optional[str] = None
        self.model = self.base_model
        self.ops_key: Optional[str] = None
        self.ops_result: Optional[ops_mod.Result] = None
        self.ops_shown: Optional[ops_mod.Shown] = None
        self.ops_list: List[Dict[str, Any]] = []
        self.eq_legend: Optional[List[Dict[str, str]]] = None
        self.eq_state: Dict[str, Dict[str, str]] = {}
        self.settings: Dict[str, Any] = {}               # view settings (apply), reset with the plot
        self._build()
        for big in held:                                 # the summaries the old plot showed: gone unless shown again
            big.close()

    def _newer_made(self) -> None:
        """The values an analysis made here (plugin_values.py) as they are now: a newer run's
        replace the ones read before (read again when drawn)."""
        for name, v in plugin_values.made().of(self.path).items():
            for d in (self.header, self.flat_data):
                old = d.values.get(name)
                if old is None or old.data is not None and old.data is not v.data:
                    d.values[name] = lbd.Value(name, None, list(v.axes), unit=v.unit, label=v.label,
                                               shape=tuple(v.shape), dtype=v.dtype)

    def _summaries(self) -> List[Any]:
        """The summarised map or curves this view shows (each holds a lease on its summary)."""
        out = []
        for model in {id(m): m for m in (getattr(self, "base_model", None), getattr(self, "model", None))}.values():
            if isinstance(getattr(model, "z", None), summaries.BigMap):
                out.append(model.z)
            lines = getattr(model, "lines", None)
            if lines and isinstance(lines[0][0], summaries.BigTrace):
                out.append(lines[0][0].curves)
        return out

    @_locked
    def extend(self, version: str) -> bool:
        """A file being measured grew (plan 19, 19.15 step 2): read only its new rows, add them to
        the data held here and draw again, with the same settings, instead of opening the file
        anew. True when done (or nothing new); False when this case isn't handled here (the
        page opens the file again): a summarised plot, an axis group, operations or equations,
        data read by part, or a change other than rows added along the outer axis."""
        if version == self.version:
            return True
        if not str(self.path).lower().endswith(lbd.io.WRITING_SUFFIX) or self.base_kind not in ("curve", "heatmap"):
            return False
        if self.summarised or self.ops_list or (self.settings or {}).get("equations"):
            return False
        d = self.flat_data
        real = getattr(d, "_unflat", d)
        loaded = {n: v for n, v in d.values.items() if v.data is not None}
        if real.groups or not loaded or any(not isinstance(v.data, np.ndarray) or v.measured is not None
                                            or not v.axes for v in loaded.values()):
            return False
        grow = {v.axes[0] for v in loaded.values()}
        if len(grow) != 1:
            return False
        axis = grow.pop()
        start = len(d.axes[axis].data)
        # Rows not filled yet (F-600): a value made at its planned size is filled in place, its
        # rows never grow; the rows from the first one not complete at the last read are read
        # again with the new ones.
        redo = self._first_unfilled(loaded, start)
        got = lbd.io._read_grown(self.path, axis, loaded, redo)
        if got is None:
            return False
        rows, new = got
        k = start - redo
        if not np.array_equal(rows[:k], np.asarray(d.axes[axis].data)[redo:start], equal_nan=True):
            return False                                  # the axis changed: not rows filled in
        refilled = {name: arr[:k] for name, arr in new.items()
                    if not np.array_equal(arr[:k], loaded[name].data[redo:start], equal_nan=True)}
        rows, new = rows[k:], {name: arr[k:] for name, arr in new.items()}
        if refilled:
            for name, part in refilled.items():           # a copy: a model may share the old array
                whole = np.array(loaded[name].data)
                whole[redo:start] = part
                loaded[name] = dataclasses.replace(loaded[name], data=whole)
        if len(rows) or refilled:
            n = start + len(rows)

            # (grown in place: the cost follows the new rows, not the file, 20.6)
            ax = grown(np.asarray(d.axes[axis].data), start, rows)
            data = {name: grown(v.data, start, new[name]) for name, v in loaded.items() if name in new}
            for view in (self.flat_data, self.header):
                view.axes[axis] = dataclasses.replace(view.axes[axis], data=ax)
                for name, v in view.values.items():
                    if v.axes and v.axes[0] == axis:
                        view.values[name] = dataclasses.replace(v, data=data.get(name, v.data), shape=(n, *tuple(v.shape)[1:]))
            settings = dict(self.settings or {})
            self.version = version
            if refilled or not self._append(axis, start, rows, new):     # else everything prepared again
                self.set_spec(self.asked)
                if settings:
                    self.apply(settings)
        self._filled_to = self._first_unfilled(
            {name: v for name, v in self.flat_data.values.items() if name in loaded}, len(self.flat_data.axes[axis].data))
        self.version = version
        return True

    def _first_unfilled(self, values: Dict[str, Any], n: int) -> int:
        """The first row (along the axis that grows) in which one of `values` still has a point
        not measured (NaN), or `n` when every row is complete. Only rows after the ones found
        complete before are looked at (`_filled_to`), so the cost follows the new rows."""
        first = n
        since = min(getattr(self, "_filled_to", 0), n)
        for v in values.values():
            a = v.data
            if first <= since:                           # (no row before it is left to look at)
                break
            if not isinstance(a, np.ndarray) or a.dtype.kind not in "fc" or a.shape[0] <= since:
                continue
            bad = ~np.isfinite(a[since:first].reshape(min(first, a.shape[0]) - since, -1)).all(axis=1)
            if bad.any():
                first = since + int(np.argmax(bad))
        return first

    def _append(self, axis: str, start: int, rows: np.ndarray, new: Dict[str, np.ndarray]) -> bool:
        """The rows just added (extend) added to the plot as drawn, without preparing all of it
        again (20.6): their part of the model made alone, the lines or the map and their
        pyramids grown in place, the limits widened. The cost follows the new rows. False when
        that isn't the same picture as preparing it all (the caller does that): curves not along
        the growing axis, a map whose rows aren't it, another unit prefix for the whole, a log
        scale, chosen rows, a colour range typed or from every slice, two units."""
        m, settings = self.base_model, self.settings or {}
        if self.model is not m or self.kind != self.base_kind or getattr(m, "units_apart", None):
            return False
        if self.ax.get_xscale() != "linear" or self.ax.get_yscale() != "linear":
            return False
        sub = copy.copy(self.data)                       # the new rows only
        sub.axes = {**self.data.axes, axis: dataclasses.replace(self.data.axes[axis], data=rows)}
        sub.values = {name: (dataclasses.replace(v, data=new[name], shape=(len(rows), *tuple(v.shape)[1:]))
                             if name in new else v) for name, v in self.data.values.items()}
        same = ("prefix", "x_label", "y_label", "x_ticks", "y_ticks")
        try:
            with hearing.leave_out(rnd.RenderWarning), rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
                # its warnings were said when the plot was made
                if self.base_kind == "curve":
                    if self.spec.get("x") != axis or self.spec.get("along", axis) != axis or any(
                            rnd.curve_axes(self.spec, n)[0] != axis for n in self.spec["values"]):
                        return False
                    nm = rnd.prepare_curves(sub, self.spec, self.style, whole_span=True, two_axes=True)
                    if (any(getattr(nm, k) is not None or getattr(m, k) is not None for k in ("x_ticks", "y_ticks"))
                            or any(getattr(nm, k) != getattr(m, k) for k in same if k not in ("x_ticks", "y_ticks"))
                            or [lab for _, lab in nm.lines] != [lab for _, lab in m.lines]
                            or getattr(self._units_apart(nm), "units_apart", None)):
                        return False
                    return self._append_curves(m, nm)
                if self.spec.get("y") != axis or settings.get("select") or settings.get("crange") == "all" \
                        or settings.get("cscale") == "log" or any(v is not None for v in settings.get("clim") or []) \
                        or getattr(self, "style_fixed", False) or self.zspan is not None or not isinstance(m, rnd.MapModel):
                    return False
                nm = rnd.prepare_map(sub, self.spec, self.style, zspan=self.zspan)
                if (not isinstance(nm, rnd.MapModel) or nm.z_label != m.z_label or nm.z_ticks is not None
                        or m.z_ticks is not None or any(getattr(nm, k) is not None for k in ("x_ticks", "y_ticks"))
                        or any(getattr(nm, k) != getattr(m, k) for k in same if k not in ("x_ticks", "y_ticks"))
                        or not np.array_equal(nm.x, m.x)):
                    return False
                return self._append_map(m, nm)
        except (rnd.RenderError, ReduceError, ValueError, KeyError):
            return False                                 # prepared whole instead, which says what is wrong

    def _append_curves(self, m: "rnd.CurveModel", nm: "rnd.CurveModel") -> bool:
        if len(self.x_groups) != 1 or not self.x_groups[0][2] or not all(x is m.xs[0] for x in m.xs):
            return False
        x_old, ks, _ = self.x_groups[0]
        xn = np.asarray(nm.xs[0], dtype=float)
        if not (np.all(np.isfinite(xn)) and np.all(np.diff(xn) > 0) and (x_old.size == 0 or xn[0] > x_old[-1])):
            return False
        n0 = x_old.size
        x = grown(np.asarray(m.xs[0], dtype=float), n0, xn)
        lines = [(grown(np.asarray(y, dtype=float), n0, np.asarray(ny, dtype=float)), lab)
                 for (y, lab), (ny, _) in zip(m.lines, nm.lines)]
        whole = m.whole if nm.whole is None or m.whole is None else (min(m.whole[0], nm.whole[0]), max(m.whole[1], nm.whole[1]))
        # the lowest and highest of the lines shown: worked out once, then from the new points;
        # the data's own span is kept (F-605: not the ± 0.5 shown around a single point)
        shown = [k for k, v in enumerate(self.visible) if v] or list(range(len(m.lines)))
        span = getattr(self, "_live_span", None)
        if span is None or span[0] != shown:
            span = (shown, _data_range([m.lines[k][0] for k in shown]))
        lo, hi = _data_range([np.asarray(nm.lines[k][0], dtype=float) for k in shown])
        data_span = (min(span[1][0], lo), max(span[1][1], hi))
        self._live_span = (shown, data_span)
        y_span = _finite_range([np.asarray(data_span)]) if np.isfinite(data_span[0]) else (0.0, 1.0)
        pyr = self.pyramids.pop(id(m.xs[0]), None)
        if pyr is not None:
            pyr.extend(xn, np.stack([np.asarray(ny, dtype=float) for ny, _ in nm.lines]))
        self.base_model = self.raw_model = self.model = dataclasses.replace(m, xs=[x] * len(lines), lines=lines, whole=whole)
        self.x_groups = [(x, ks, True)]
        if pyr is None and len(ks) > 0 and x.size > 4096 and x[0] < x[-1] and (len(ks) > 1 or self._growing()):
            pyr = CurvePyramid(x, np.stack([lines[k][0] for k in ks]))       # now long enough: made once
        if pyr is not None:
            self.pyramids[id(x)] = pyr
        ylim = m.ylim if m.ylim and None not in m.ylim else self._padded(y_span)
        if whole is not None and self._slider_moves() and not (m.ylim and None not in m.ylim):
            ylim = self._padded(whole, False)
        self._widened(((float(x[0]), float(x[-1])), ylim))
        return True

    def _append_map(self, m: "rnd.MapModel", nm: "rnd.MapModel") -> bool:
        if self.pyramid.flipped[1] or len(nm.y) == 0:
            return len(nm.y) == 0
        y = grown(np.asarray(m.y, dtype=float), len(m.y), np.asarray(nm.y, dtype=float))
        ye = cell_edges(y)
        self.pyramid.append_rows(nm.z, ye)               # checks before it changes anything
        z = self.pyramid.levels[0].max                   # the map itself, grown (shared with the pyramid)
        if self.pyramid.flipped[0]:
            z = z[:, ::-1]
        finite = nm.z[np.isfinite(nm.z)]
        if finite.size:                                  # the colours from all the data, as drawn whole
            m.norm.vmin = float(finite.min()) if m.norm.vmin is None else min(m.norm.vmin, float(finite.min()))
            m.norm.vmax = float(finite.max()) if m.norm.vmax is None else max(m.norm.vmax, float(finite.max()))
        self.base_model = self.raw_model = self.model = dataclasses.replace(m, y=y, z=z)
        self.y_edges = np.sort(ye)
        self.image.set_norm(m.norm)
        if self.image.colorbar is not None:
            self.image.colorbar.update_normal(self.image)
        self._widened(((float(self.x_edges[0]), float(self.x_edges[-1])), (float(self.y_edges[0]), float(self.y_edges[-1]))))
        return True

    def _widened(self, full: Tuple[Tuple[float, float], Tuple[float, float]]) -> None:
        """The limits that show all the data now, laid out as `_build` does."""
        self.full = full
        self.ax.set_xlim(*full[0])
        self.ax.set_ylim(*full[1])
        self.view.lay_out()
        self.last_lines = None

    def _growing(self) -> bool:
        """A file being measured: a single long curve gets a pyramid too, so an update costs what
        the new points cost (20.6)."""
        return str(self.path).lower().endswith(lbd.io.WRITING_SUFFIX)

    def _note_memory(self, big: Any) -> None:
        """Data shown from its summary only because the computer's memory is short now (it would
        fit in what the computer has): say so once, with what to do."""
        if self._memory_said:
            return
        m = memory.shared().memory
        try:
            total, available = m._system()
        except Exception:                               # psutil missing or failing: nothing to tell
            return
        is_map = isinstance(big, summaries.BigMap)
        cells = int(np.prod(big.shape)) if is_map else big.traces * big.points
        need = cells * summaries.BYTES_PER_CELL
        what, each = ("this map is", "cell") if is_map else ("these curves are", "point")
        left = m.under_maximum()
        if left is not None and need > left and need <= m.free():
            # the user's own maximum is the cause, not the computer (F-606): closing programs won't help
            self._memory_said = True
            self._notes.append(log.Said(
                f"{what[:1].upper()}{what[1:]} shown from a summary: it needs about {memory.size_text(need)}, "
                f"more than the maximum set for LBD in Settings → Memory ({memory.size_text(m.maximum or 0)}). "
                f"Set a larger maximum there and open the file again to see every {each}.", lbd.io.YOUR_ACTION))
            return
        if need > total - m.reserve():
            return                                      # larger than the computer: summarised anyway
        self._memory_said = True
        self._notes.append(log.Said(
            f"This computer has little free memory ({available / memory.GB:.1f} GB free): {what} "
            f"shown from a summary. Close other programs and open the file again to see every {each}.", lbd.io.THE_COMPUTER))

    def looks_below(self) -> Dict[str, Any]:
        """The looks this plot type starts with, by rcParam (the values a panel's own go over):
        those Settings → Explore turns on for it (18.2), else Explore's style's. Only the looks
        the type offers (config.LOOKS_DEFAULTS)."""
        offered = LOOKS_DEFAULTS.get(self.base_kind, {})
        on = (self.looks().get(self.base_kind) or {}) if self.looks is not None else {}
        out: Dict[str, Any] = {}
        if "grid" in offered:
            out[LOOKS["grid"]] = True if on.get("grid") else bool(self.base_style.rc(LOOKS["grid"]))
        if "points" in offered:
            out[LOOKS["points"]] = POINT if on.get("points") else self.base_style.rc(LOOKS["points"])
        return out

    def _set_looks(self) -> None:
        """The looks as drawn now: the panel's own over `looks_below`, for the looks this plot type
        offers (a panel keeps its own of the others for them). Grid is matplotlib's `axes.grid` in
        the style the figure is drawn with; Show points (`lines.marker`) Explore draws itself, one
        dot per pixel that holds stored points (`_dots`): its lines are reduced to pixel columns."""
        below = self.looks_below()
        self.looks_now = {**below, **{k: v for k, v in self.own_looks.items() if k in below}}
        grid = self.looks_now.get(LOOKS["grid"], self.base_style.rc(LOOKS["grid"]))
        key = json.dumps(grid)
        if key not in self._styles:
            self._styles[key] = (self.base_style if grid == self.base_style.rc(LOOKS["grid"]) else
                                 from_dict({"rcparams": {LOOKS["grid"]: grid}}, base=self.base_style.model_dump(mode="json")))
        self.style = self._styles[key]
        self.points = self.looks_now.get(LOOKS["points"], "None") not in NO_MARKER

    @staticmethod
    def checked_looks(looks: Any) -> Dict[str, Any]:
        """A panel's own looks (its view settings' `rcparams`), checked: {rcParam: value} of
        Explore's looks only."""
        if looks is None:
            return {}
        if not isinstance(looks, dict):
            raise ExploreError("a panel's looks are given as {rcParam: value}, e.g. {\"axes.grid\": true}")
        for key, value in looks.items():
            if key not in LOOKS.values():
                raise ExploreError(f"'{key}' isn't one of Explore's looks: they are {', '.join(LOOKS.values())} "
                                   "(Grid, Show points)")
            if key == LOOKS["grid"] and not isinstance(value, bool):
                raise ExploreError(f"{key} is true or false, not {value!r}")
            if key == LOOKS["points"] and not isinstance(value, str):
                raise ExploreError(f"{key} is a marker, \"{POINT}\" or \"None\", not {value!r}")
        return dict(looks)

    @_locked
    def take_notes(self) -> List[str]:
        """Notes for the user not told yet (each once)."""
        out, self._notes = self._notes, []
        return out + self.view.notes()

    def _big_curves(self, spec: Dict[str, Any]) -> Optional[summaries.BigCurves]:
        """The curves of `spec` from their summary when their points don't fit in the memory
        available (None when they do); what such curves can't be shown as is refused, saying why."""
        along, series = spec.get("along", spec["x"]), spec.get("series")
        points = len(self.data.axes[along].data)
        traces = (len(self.data.axes[series].data) if series else 1) * len(spec["values"])
        if not summaries.too_big((traces, points)):
            return None
        what = f"these curves have {traces:,} × {points:,} points, more than the memory available"
        if not self.summarise:
            raise ExploreError(f"{what}: too many for a preview; open the file in Explore (they are prepared "
                               "each time it is opened)")
        if spec["x"] in self.data.values:
            raise ExploreError(f"{what}; show them against an axis, not against a value")
        form = rnd.value_forms.FORMS.get(spec["complex"])      # one worked out on whole traces: not from a summary
        whole = ("several values in one plot" if len(spec["values"]) > 1 else
                 "an unwrapped phase" if spec["complex"] in ("phase_unwrap", "phase_deg_unwrap") else
                 f"the form {form.title}" if form is not None and form.along else None)
        if whole:
            # not drawn from a summary (20.9): read whole and drawn from memory, the memory rule
            # asking first when they won't fit (not again once they are read)
            if not all(isinstance(self.data.values[n].data, np.ndarray) for n in spec["values"]):
                memory.need(traces * points * summaries.BYTES_PER_CELL,
                            f"{whole} reads these curves whole ({traces:,} × {points:,} points), which")
            raise summaries.NothingToShrink()
        x = np.asarray(self.data.axes[along].data, dtype=float)
        if not (np.all(np.isfinite(x)) and np.all(np.diff(x) > 0)):
            raise ExploreError(f"{what}; they can be shown only along an increasing axis without gaps, and "
                               f"'{along}' isn't one")
        v = self.data.values[spec["values"][0]]
        return summaries.shared().summarise(
            self.path, self.version, summaries.BigCurves(v, along, series, spec["index"], spec["complex"]))

    def _read(self, d: "lbd.Dataset") -> "lbd.Dataset":
        d = rnd.flat(d)                     # one axis per dimension, a data point's too
        if not self.saved_view:
            d.plot = None
        elif self.view_keys is not None and isinstance(d.plot, dict):
            d.plot = rnd.views.without(d.plot, lambda p: p not in self.view_keys and p != "lbd_view")
        return d

    def _build(self) -> None:
        """Set the figure up for `self.model` (the base model, or the one after operations)."""
        self.view = kinds.for_session(self)
        self.kind = self.view.kind
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
            self._check_open()
            self.fig.clear()
            self.fig.set_layout_engine("constrained")
            self.ax = self.view.make_axes()
            # a legend of many names takes at most half the plot's height, else it is left out without a
            # note: the Curves shown list has the names, and a cursor says whose curve it is (plan 45)
            self.ax._lbd_legend_room = (0.65, 0.45)
            self.visible = [True] * (len(self.model.lines) if self.kind == "curve" else 0)
            self.view.setup()
            self.base_scales = (self.ax.get_xscale(), self.ax.get_yscale())
            self.full = self._full_view()
            self.ax.set_xlim(*self.full[0])
            self.ax.set_ylim(*self.full[1])
            self.view.lay_out()
        self.highlight: Optional[int] = None
        self.last_lines: Optional[List[Tuple[np.ndarray, np.ndarray]]] = None

    def _lay_out(self) -> None:
        """Place the plot box from the picture's size and the style only (16.37): the margins
        make room for the widest tick labels zooming can bring (WIDEST_TICK), the axis labels,
        the title, a legend above the plot, a colour bar and a right-hand axis, all measured from
        their font sizes, never from what is drawn now. The same size gives the same box, whatever came before (another
        size, another value, another slider step), and no step needs a new layout. A label too
        long for its room is shortened with "…". Call under the render lock."""
        if self.bare:
            self._bare_out()
            return
        from matplotlib.axes._secondary_axes import SecondaryAxis
        from matplotlib.font_manager import FontProperties

        fig, ax = self.fig, self.ax
        fig.set_layout_engine("none")
        r = fig.canvas.get_renderer()
        W, H = fig.bbox.width, fig.bbox.height
        px = fig.dpi / 72                                 # pixels per point
        family = matplotlib.rcParams["font.family"]

        def size_of(text: str, points: float) -> Tuple[float, float]:
            w, h, _ = r.get_text_width_height_descent(text, FontProperties(family=family, size=points), ismath=False)
            return w, h

        def ticks(axis) -> Tuple[float, float, float]:
            """(tick label size in points, room outside the frame for tick and pad in pixels)."""
            t = axis.get_major_ticks()[0] if axis.get_major_ticks() else None
            labelsize = t.label1.get_fontsize() if t else matplotlib.rcParams["font.size"]
            length = t.tick1line.get_markersize() if t else 3.5
            pad = t.get_pad() if t else 3.5
            outward = matplotlib.rcParams[f"{axis.axis_name}tick.direction"] in ("out", "inout")
            return labelsize, (length if outward else 0) * px + pad * px, length

        def label_room(label) -> float:
            if not label.get_visible() or not label.get_text():
                return 0.0
            lines = label.get_text().count("\n") + 1
            return size_of("Mg", label.get_fontsize())[1] * 1.2 * lines

        edge = 3 * self.dpr
        xsize, xout, _ = ticks(ax.xaxis)
        ysize, yout, _ = ticks(ax.yaxis)
        xtick_w, xtick_h = size_of(WIDEST_TICK, xsize)
        ytick_w, ytick_h = size_of(WIDEST_TICK, ysize)
        names_x, names_y, over = self._names_room(W, H, xsize, ysize, size_of)    # an axis of named points (plan 45)
        xtick_h, ytick_w = max(xtick_h, names_x), max(ytick_w, names_y)
        xlabel, ylabel = ax.xaxis.label, ax.yaxis.label
        left = edge + ytick_w + yout + (label_room(ylabel) + ax.yaxis.labelpad * px if label_room(ylabel) else 0)
        left = max(left, edge + over)                     # the first slanted name reaches out to the left
        bottom = edge + xtick_h + xout + (label_room(xlabel) + ax.xaxis.labelpad * px if label_room(xlabel) else 0)
        title = label_room(ax.title)
        top = edge + max(self._legend_above() + (title + matplotlib.rcParams["axes.titlepad"] * px if title else 0),
                         ytick_h * 1.2)
        right = edge + size_of(OVERHANG_TICK, xsize)[0] / 2   # the last x tick label hangs over the frame

        # what stands to the right of the plot: a right-hand axis, a colour bar (its own axes, or
        # inside the plot's as matrices have it)
        cb_style = self.style.kw("colorbar")
        beside: List[Any] = []
        for other in [*ax.child_axes, *(a for a in fig.axes if a is not ax and a not in ax.child_axes)]:
            if isinstance(other, SecondaryAxis):
                size, out, _ = ticks(other.yaxis)
                right += size_of(WIDEST_TICK, size)[0] + out
                if label_room(other.yaxis.label):
                    right += label_room(other.yaxis.label) + other.yaxis.labelpad * px
            elif hasattr(other, "_colorbar"):
                size, out, _ = ticks(other.yaxis)
                bar_w = cb_style.get("fraction", rnd.COLORBAR_FRACTION) * W * 0.6   # as matplotlib's fraction gives
                gap = cb_style.get("pad", rnd.COLORBAR_PAD) * W * 0.6
                room = gap + bar_w + size_of(COLORBAR_TICK, size)[0] + out
                if label_room(other.yaxis.label):
                    room += label_room(other.yaxis.label) + other.yaxis.labelpad * px
                right += room
                if other not in ax.child_axes:            # its own axes: placed beside the plot below
                    beside.append((other, gap, bar_w))

        x0, y0 = left / W, bottom / H
        w, h = max(W - left - right, W * 0.2) / W, max(H - bottom - top, H * 0.2) / H
        ax.set_position([x0, y0, w, h])
        for other, gap, bar_w in beside:
            other.set_box_aspect(None)                    # as tall as the plot (matplotlib's own: 20:1)
            other.set_position([x0 + w + gap / W, y0, bar_w / W, h])

        # labels longer than their room are shortened, never cut off at the picture's edge
        self._shorten(xlabel, w * W, size_of)
        self._shorten(ylabel, h * H, size_of)
        self._shorten(ax.title, W - 2 * edge, size_of)
        for other in fig.axes:
            if hasattr(other, "_colorbar"):
                self._shorten(other.yaxis.label, h * H, size_of)

    def _names_room(self, W: float, H: float, xsize: float, ysize: float, size_of: Any) -> Tuple[float, float, float]:
        """An axis of named points: its names put on for this size (slanted under the plot where they
        don't fit side by side, `render.names_fit`; longer than their room, shortened with "…").
        Returns the height they need under the plot, the width beside it, and how far a slanted
        one reaches to the left of its point, in pixels; zeros without names."""
        def short(text: str, size: float, room: float) -> str:
            if size_of(text, size)[0] <= room:
                return text
            n = len(text)
            while n > 1 and size_of(text[:n].rstrip() + "…", size)[0] > room:
                n -= 1
            return text[:n].rstrip() + "…"

        below = beside = over = 0.0
        for axis, size, room in ((self.ax.xaxis, xsize, 0.3 * H), (self.ax.yaxis, ysize, 0.3 * W)):
            whole = getattr(axis, "_lbd_names", None)
            if whole is None:
                continue
            limits = axis.get_view_interval().copy()
            inverted = axis.get_inverted()
            rnd._element_axis(axis, whole)
            tilt = math.radians(rnd.NAMES_SLANT) if axis.get_majorticklabels() and axis.get_majorticklabels()[0].get_rotation() else 0.0
            texts = [t.get_text() for t in axis.get_majorticklabels()]
            longest = room / math.sin(tilt) if tilt else (room if axis.axis_name == "y" else W)
            texts = [short(t, size, longest) for t in texts]
            for label, text in zip(axis.get_majorticklabels(), texts):
                label.set_text(text)
            axis.set_major_formatter(matplotlib.ticker.FixedFormatter(texts))
            axis.set_view_interval(*limits, ignore=True)
            axis.set_inverted(inverted)
            widths = [size_of(t, size)[0] for t in texts] or [0.0]
            height = size_of("Mg", size)[1]
            if axis.axis_name == "y":
                beside = max(widths)
            elif tilt:
                below = max(widths) * math.sin(tilt) + height * math.cos(tilt)
                over = widths[0] * math.cos(tilt)
        return below, beside, over

    def _legend_above(self) -> float:
        """How far a legend that stands above the plot box (Bars': they fill the plot) reaches
        over it, in pixels; 0 for a legend inside the plot, or none."""
        legend = self.ax.get_legend()
        if legend is None or not legend.get_visible():
            return 0.0
        box, top = legend.get_window_extent(self.fig.canvas.get_renderer()), self.ax.bbox.y1
        return float(box.y1 - top) if box.y0 >= top - 1 else 0.0

    @staticmethod
    def _shorten(label: Any, room: float, size_of: Any) -> None:
        """A label wider than `room` pixels gets "…" in place of its end. Its whole text is kept
        (`full_text`): every layout starts from it, so a label shortened at a small size is whole
        again at a larger one, and what the label means (sync_keys) never changes."""
        text = full_text(label)
        label._lbd_full = text
        label.set_text(text)
        label._lbd_shown = text
        if not text or not label.get_visible() or size_of(text, label.get_fontsize())[0] <= room:
            return
        lo, hi = 0, len(text)
        while lo < hi:                                   # the longest start that fits with "…"
            mid = (lo + hi + 1) // 2
            if size_of(text[:mid].rstrip() + "…", label.get_fontsize())[0] <= room:
                lo = mid
            else:
                hi = mid - 1
        label.set_text(text[:lo].rstrip() + "…")
        label._lbd_shown = label.get_text()

    def _bare_out(self) -> None:
        """Only the data, over the whole picture (`bare`). Call under the render lock."""
        image = getattr(self, "image", None) if self.kind == "heatmap" else None
        if image is not None and image.colorbar is not None:
            image.colorbar.remove()
        legend = self.ax.get_legend()
        if legend is not None:
            legend.remove()
        for child in list(self.ax.child_axes):            # a second y axis (values of two units)
            child.remove()
        self.ax.set_title("")
        self.ax.set_axis_off()
        self.fig.set_layout_engine("none")
        self.ax.set_position([0, 0, 1, 1])

    # -- setup

    def _units_apart(self, m: "rnd.CurveModel") -> "rnd.CurveModel":
        """Values of two units in one plot (plan 4): the second unit's curves get a right-hand
        axis. They are drawn moved onto the left axis (so zooming, picking and cursors work on
        one axis) and the right axis shows their own numbers, with their own unit prefix (D1). The
        model returned carries `units_apart`: per line (scale, offset) with drawn = stored × scale +
        offset (the left unit's lines: as stored), the right axis' lines, label, prefix and mapping;
        None when the plot has one unit. A third unit can't be
        shown (an ExploreError says to use another panel). Operations and equations give one
        quantity (no unit), so they show one axis."""
        log = getattr(self, "units_log", False)
        done = getattr(m, "units_apart", None)
        if done:
            if done["log"] == log:
                return m                                 # already worked out for this model and scale
            m = done["base"]                             # Log y changed: worked out again
        values = self.spec["values"]
        operated = self.ops_result is not None and self.ops_result.applied > 0
        if len(values) < 2 or not m.ids or len(m.ids) != len(m.lines) or operated:
            return m
        of_line = [name for name, _ in m.ids]            # one or more curves of each value (plan 45)
        unit_of = {v: self._plotted_unit(v) for v in values}
        units = [unit_of[name] for name in of_line]
        distinct = list(dict.fromkeys(units))
        if len(distinct) < 2:
            return m
        if len(distinct) > 2:
            raise ExploreError(f"these values have three units ({', '.join(u or 'no unit' for u in distinct)}); a panel "
                               "shows two (left and right axis): show the third value in another panel")
        stored = [np.asarray(y, dtype=float) for y, _ in m.lines]
        groups = [[k for k, u in enumerate(units) if u == g] for g in distinct]
        prefixes, names = [], []
        for g, unit in zip(groups, distinct):
            allv = np.concatenate([stored[k] for k in g])
            f, shown_unit = prefix_scale(allv[np.isfinite(allv)], unit, "auto", warn=False)
            prefixes.append((f, shown_unit))
            shown = dict.fromkeys(of_line[k] for k in g)
            names.append(", ".join(ops_mod.plot_ops.plotted_quantity(self.data, v, self.spec["complex"]).label for v in shown))
        (f1, u1), (f2, u2) = prefixes
        left = np.concatenate([stored[k] for k in groups[0]])
        right = np.concatenate([stored[k] for k in groups[1]])
        left, right = left[np.isfinite(left)], right[np.isfinite(right)]
        a, b = 1.0, 0.0
        if left.size and right.size:
            if log and left.min() > 0 and right.min() > 0:   # a log scale: the middles (geometric) line up
                a = float(np.sqrt(left.min() * left.max()) / np.sqrt(right.min() * right.max()))
            else:                                        # each side fills the height: the right's range over the left's (16.52)
                span_l, span_r = np.ptp(left) or 1.0, np.ptp(right) or 1.0
                a = float(span_l / span_r)
                b = float(left.min() - a * right.min())
        per_line = [(1.0, 0.0) if k in groups[0] else (a, b) for k in range(len(m.lines))]
        lines = [(stored[k] * sc + off, label) for k, ((_, label), (sc, off)) in enumerate(zip(m.lines, per_line))]

        def label(name: str, unit: str) -> str:
            return f"{name} ({unit})" if unit else name

        out = dataclasses.replace(m, lines=lines, ylim=None, y_label=label(names[0], u1),
                                  prefix={**m.prefix, "y": f1}, units={**m.units, "y": u1},
                                  plain={**m.plain, "y": label(names[0], distinct[0])})
        # the right axis shows the second unit's own numbers, with their own prefix (D1)
        out.units_apart = {"per_line": per_line, "right": groups[1], "a": a, "b": b, "log": log, "base": m,
                           "label": label(names[1], u2), "prefix": (f2, u2, label(names[1], distinct[1]))}
        return out

    def _error_partners(self, spec: Dict[str, Any]) -> Dict[str, str]:
        """Each value shown as curves that is an analysis's result with its error (plan 35 §9,
        review A4): `<plugin>/<name>` beside `<plugin>/<name>_error`, the pair LBD itself makes
        from a plugin's answer (placed in Explore, or kept in the file), over the same axes and in
        the same unit, real numbers. {value: its error}; its error is drawn as error bars."""
        if spec.get("kind") != "curve":
            return {}
        out = {}
        for name in spec.get("values") or []:
            v, e = self.header.values.get(name), self.header.values.get(f"{name}_error")
            if "/" in name and v is not None and e is not None and list(e.axes) == list(v.axes) and e.unit == v.unit                     and "complex" not in str(v.dtype) and "complex" not in str(e.dtype):
                out[name] = f"{name}_error"
        return out

    def _error_lines(self, partners: Dict[str, str]) -> List[Optional[np.ndarray]]:
        """Each curve's error (the base model's lines, in their order), or None: the error value's
        numbers taken as the curve's own (the same axes, the same slider position)."""
        m, spec = self.base_model, self.spec
        if not partners or not m.ids:
            return []
        out: List[Optional[np.ndarray]] = []
        for name, j in m.ids:
            e = partners.get(name)
            if e is None:
                out.append(None)
                continue
            along, series = rnd.curve_axes(spec, name)
            keep = [along] + ([series] if series else [])
            arr = np.asarray(rnd._take(self.data.values[e], keep, spec["index"]), dtype=float)
            out.append(arr[:, j] if j is not None else arr)
        return out

    def _bar_ends(self, shown: Sequence[int]) -> List[np.ndarray]:
        """The ends of the error bars drawn on these curves (for the limits that show them)."""
        if not getattr(self, "error_artists", None):
            return []
        out = []
        for k in shown:
            if k < len(self.error_artists) and self.error_artists[k] is not None:
                y, e = self.model.lines[k][0], self.error_bars[k]
                out += [np.asarray(y) - e, np.asarray(y) + e]
        return out

    def _plotted_unit(self, name: str) -> str:
        """A value's unit as plotted (after the complex mode: dB, rad …)."""
        v = self.data.values[name]
        probe = np.array([1 + 1j]) if np.iscomplexobj(v.data) else np.array([1.0])
        return rnd.apply_complex(probe, v.label or v.name, v.unit, self.spec["complex"])[2]

    def _setup_curves(self):
        m = self.model
        # Lines that share one x (x is an axis) are reduced and picked together; with a value as x
        # each line has its own. Unsorted x (e.g. one value against another) is drawn as stored.
        groups: Dict[int, Tuple[np.ndarray, List[int]]] = {}
        for k, x in enumerate(m.xs):
            groups.setdefault(id(x), (np.asarray(x, dtype=float), []))[1].append(k)
        self.x_groups = [(x, ks, _is_sorted(x)) for x, ks in groups.values()]
        # Many curves on one sorted x without gaps in x: min/max blocks made once (CurvePyramid)
        if self.summarised:                              # one x, every trace: from the summary
            x = self.x_groups[0][0]
            self.pyramids = {id(x): summaries.curve_pyramid(m.lines[0][0].curves, x)}
        else:
            self.pyramids = {id(x): CurvePyramid(x, np.stack([m.lines[k][0] for k in ks]))
                             for x, ks, ok in self.x_groups if ok and (len(ks) > 1 or self._growing()) and x.size > 4096
                             and np.all(np.isfinite(x)) and x[0] < x[-1]}
        # One vertical axis: the traces are named in the list and when clicked, so the figure's
        # colour bar for many series (a second axis) is left out here.
        m.series_bar = None
        # Show points: the lines are drawn with its marker (lines.marker), so the legend shows it;
        # the lines here are reduced to pixel columns, so their dots come from the stored points
        # instead (_dots): painted into the picture of many curves, or drawn as square markers
        # (dot_artists) on few curves.
        marker = {LOOKS["points"]: self.looks_now[LOOKS["points"]]} if self.points else {}
        with matplotlib.rc_context(marker):
            self.lines = rnd.draw_curves(self.fig, self.ax, m, self.data, self.spec, self.style,
                                         data=[(x[:0], y[:0]) for x, (y, _) in zip(m.xs, m.lines)])
        self.dots_note = ""
        self.dot_artists = []
        if self.points:
            for artist in self.lines:
                artist.set_marker("None")
                self.dot_artists += self.ax.plot([], [], linestyle="None", marker="s", markeredgewidth=0,
                                                 color=artist.get_color(), antialiased=False, transform=self.ax.transAxes,
                                                 zorder=artist.get_zorder(), label="_dots")
        # Many curves are drawn as one picture over the plot area (see render).
        with warnings.catch_warnings():              # (its 0 … 1 is of the axes' area, no limit of a log axis)
            warnings.filterwarnings("ignore", "Attempt to set non-positive", UserWarning)
            self.line_image = self.ax.imshow(np.zeros((1, 1, 4), np.uint8), extent=(0, 1, 0, 1), transform=self.ax.transAxes,
                                             interpolation="nearest", aspect="auto", zorder=2, visible=False)
        self.line_colors = np.array([[*mcolors.to_rgba_array(a.get_color())[0][:3] * 255, 255] for a in self.lines],
                                    dtype=np.uint8).reshape(-1, 4)
        apart = getattr(m, "units_apart", None)
        if apart:
            a, b = apart["a"], apart["b"]
            right = self.ax.secondary_yaxis("right", functions=(lambda d: (d - b) / a, lambda r: r * a + b))
            lbd_ticks.mark_prefix(right.yaxis, *apart["prefix"])      # put on with the others (render)
            right.set_ylabel(apart["label"])
            if len(m.lines) == len(self.spec["values"]):  # one curve each: the right axis in its curve's colour
                colour = self.lines[apart["right"][0]].get_color()
                right.yaxis.label.set_color(colour)
                right.tick_params(colors=colour)
                for k in apart["right"]:
                    self.lines[k].set_linestyle("--")
                self._legend_of_shown()
        # An analysis's result with its error (review A4): error bars in its colour, drawn from the
        # stored points (few: one per fitted curve), shown with their curve
        self.error_artists: List[Any] = []
        bars = self.error_bars if m is self.base_model else []
        for k, yerr in enumerate(bars):
            x, (y, _) = m.xs[k], m.lines[k]
            if yerr is None or np.size(y) > ERROR_BARS_MAX or np.shape(yerr) != np.shape(y):
                self.error_artists.append(None)
                continue
            self.error_artists.append(self.ax.errorbar(x, y, yerr=yerr, fmt="none", ecolor=self.lines[k].get_color(),
                                                       zorder=self.lines[k].get_zorder(), label="_errors"))
        ys = [np.asarray(self._y_range(range(len(m.lines))))] if self.summarised else [y for y, _ in m.lines]
        ys += self._bar_ends(range(len(m.lines)))
        self.full = (_finite_range([x for x, _, _ in self.x_groups]), m.ylim if m.ylim and None not in m.ylim
                     else self._padded(_finite_range(ys)))

    @property
    def summarised(self) -> bool:
        """The map or the curves are shown from their summary (too big for memory, summaries.py)."""
        if self.kind == "heatmap":
            return isinstance(self.model.z, summaries.BigMap)
        lines = getattr(self.model, "lines", None)
        return bool(lines) and isinstance(lines[0][0], summaries.BigTrace)

    def _y_range(self, traces: Sequence[int]) -> Tuple[float, float]:
        """Summarised curves: the lowest and highest value of these traces (plot units, exact)."""
        return self.model.lines[0][0].curves.range(traces)

    def _finite_z(self) -> np.ndarray:
        """The map's numbers (finite ones); of a summarised map, its blocks' means (approximate)
        with its lowest and highest number."""
        if self.summarised:                              # the lowest and highest are exact
            return np.concatenate([summaries.histogram_cells(self.model.z)[0], self.model.z.range()])
        z = self.model.z
        return z[np.isfinite(z)]

    def _setup_map(self):
        m = self.model
        xe, ye = cell_edges(m.x), cell_edges(m.y)
        try:
            self._rows_drawn: Optional[set] = None        # rows chosen on a summarised map (_apply_map)
            if isinstance(m.z, summaries.BigMap):
                self.pyramid = summaries.pyramid(m.z, xe, ye)
            else:
                self.pyramid = MapPyramid(m.z, xe, ye)
        except ValueError as e:
            raise ExploreError(str(e)) from e
        self.x_edges, self.y_edges = np.sort(xe), np.sort(ye)
        # colour limits from all the data, not the view (a summarised map: its lowest and highest)
        whole = np.asarray(m.z.range()) if isinstance(m.z, summaries.BigMap) else m.z
        self.style_fixed = m.norm.vmin is not None or m.norm.vmax is not None   # the style's own colour range
        m.norm.autoscale_None(np.ma.masked_invalid(whole))
        self.image = rnd.draw_map(self.fig, self.ax, m, self.data, self.spec, self.style,
                                  image=np.full((2, 2), np.nan))
        self.full = ((float(self.x_edges[0]), float(self.x_edges[-1])), (float(self.y_edges[0]), float(self.y_edges[-1])))

    @staticmethod
    def _padded(r: Tuple[float, float], log: bool = False) -> Tuple[float, float]:
        """matplotlib's default margin of 5 %, on a log axis in decades."""
        if log:
            a, b = np.log10(r[0]), np.log10(r[1])
            pad = (b - a) * 0.05
            return 10 ** (a - pad), 10 ** (b + pad)
        pad = (r[1] - r[0]) * 0.05
        return r[0] - pad, r[1] + pad

    # -- view settings: how the same data is shown (never written into the file)

    @_locked
    def apply(self, settings: Optional[Dict[str, Any]]) -> List[str]:
        """Show the data with these view settings; returns notes for the user.

        `select` {axis: [positions]}: which traces are drawn (curves: along the series axis) or
        make the map (its vertical axis; left-out rows stay empty, so every row keeps its place).
        `cmap` and `invert`: the map's colour map. `xscale`, `yscale`, `cscale`: "linear" or "log".
        `clim` [from, to]: the colour range (None: from the data). `crange` "all" (a map with a
        slider): that range from every slider position (crange.py), "slice" (or missing): from
        the slice shown. `side_bins` (a scatter plot): its side histograms' bins, a number from
        2 to 100 on both sides, or "auto"/missing. `rcparams`: the panel's own looks, by
        matplotlib's name ({"axes.grid": true, "lines.marker": "."}: Grid, Show points; LOOKS).
        Missing settings keep the plot's own (Explore's style and the looks Settings → Explore
        starts the plot type with)."""
        settings = dict(settings or {})
        try:
            # operations this plot type doesn't offer (a saved view made on another) are left out (16.50)
            if settings.get("ops"):
                settings["ops"], self.left_out = ops_mod.offered_only(self.view.name, ops_mod.check(settings["ops"], plugins=True))
            else:
                self.left_out = {}
        except ops_mod.BadOps as e:
            raise ExploreError(str(e)) from None
        plugins_now = self._plugins_key(settings.get("ops") or [])     # a plugin turned on or off: again (30e #5)
        if (settings == self.settings and plugins_now == getattr(self, "plugins_seen", None)
                and (getattr(self, "crange_info", None) or {}).get("state") != "working"):
            return []                                    # (a range of every slice still coming: again)
        self.plugins_seen = plugins_now
        if settings.get("crange", "slice") not in ("slice", "all"):
            raise ExploreError(f"crange must be 'slice' or 'all', not {settings['crange']!r}")
        try:                                             # a scatter plot's side histograms (plan 26 item 6)
            scatter_mod.check_side_bins(settings.get("side_bins") or "auto")
        except ValueError as e:
            raise ExploreError(str(e)) from None
        for key in ("xscale", "yscale", "cscale"):
            if settings.get(key, "linear") not in ("linear", "log"):
                raise ExploreError(f"{key} must be 'linear' or 'log', not {settings[key]!r}")
        cmap = settings.get("cmap")
        if cmap is not None and cmap not in matplotlib.colormaps:
            raise ExploreError(f"unknown colour map {cmap!r}; for example {', '.join(CMAPS)}")
        own_looks = self.checked_looks(settings.get("rcparams"))
        if own_looks != self.own_looks:                  # Grid, Show points: the figure set up again with them
            self.own_looks = own_looks
            self._set_looks()
            self._build()
            self.settings = {}                           # a new figure: every setting again
        clim = settings.get("clim") or [None, None]
        if (not isinstance(clim, (list, tuple)) or len(clim) != 2
                or any(v is not None and not isinstance(v, (int, float)) for v in clim)):
            raise ExploreError("the colour range must be two numbers (or empty for automatic)")
        if None not in clim and clim[0] >= clim[1]:
            raise ExploreError("the colour range needs 'from' lower than 'to'")
        if self.base_kind == "heatmap":
            # every slider position's range newly known (or no longer wanted): the map again, with
            # the colour bar's unit prefix chosen for it (set_spec)
            whole = crange_mod.peek(self, settings) if settings.get("crange") == "all" else None
            span = (whole.lo, whole.hi) if whole is not None and np.isfinite(whole.lo) else None
            if span != getattr(self, "zspan", None):
                self.settings = settings
                self.set_spec(dict(self.asked))
                self.settings = {}                       # every setting again, on the new map
        notes: List[str] = []
        axis = self.spec.get("series") if self.base_kind == "curve" else self.spec.get("y")
        axes = self._trace_axes() if self.base_kind == "curve" else [axis]
        select = settings.get("select") or {}
        if not isinstance(select, dict) or not all(isinstance(p, list) for p in select.values()):
            raise ExploreError("the chosen traces are given as {axis: [positions]}")
        chosen: Optional[set] = None
        self.chosen_by: Dict[str, set] = {}                # per series axis (plan 43: values of their own)
        for name, positions in select.items():
            if name not in axes:
                where = "the series axis" if self.base_kind == "curve" else "the map's vertical axis"
                listed = " or ".join(f"'{a}'" for a in axes if a) or "none"
                raise ExploreError(f"traces can be chosen along {where} ({listed}) only, not '{name}'")
            if any(isinstance(i, bool) or not isinstance(i, int) for i in positions):
                raise ExploreError(f"the chosen positions of '{name}' are whole numbers (0, 1, 2 …)")
            n = len(self.data.axes[name].data)
            kept = [i for i in positions if 0 <= i < n]
            if len(kept) < len(positions):
                notes.append(f"{len(positions) - len(kept)} chosen positions of '{name}' no longer exist; left out")
            self.chosen_by[name] = set(kept)
            if name == axis and not self._own_traces():
                chosen = set(kept)
        try:
            op_list = ops_mod.check(settings.get("ops"), plugins=True)
            if settings.get("ops_on") is False:          # the section's switch: all off, the list kept
                op_list = [{**op, "on": False} for op in op_list]
            eqs = settings.get("equations") or {}
            if not isinstance(eqs, dict) or any(k not in ("x", "y", "z") or not isinstance(v, str) for k, v in eqs.items()):
                raise ExploreError("equations are {x, y, z}: text each")
            if settings.get("ops_on") is False:          # off with the operations
                eqs = {}
            changed = self._apply_ops(op_list, chosen, {k: v for k, v in eqs.items() if v.strip()})
        except ops_mod.BadOps as e:
            raise ExploreError(str(e)) from None
        if changed:
            self.settings = {}                           # a new figure: every setting again
        apart = getattr(self.model, "units_apart", None) if self.kind == "curve" else None
        if apart and (settings.get("yscale", self.base_scales[1]) == "log") != apart["log"]:
            # a right-hand axis is placed one way on a linear scale and another on a log one (16.52)
            self.units_log = not apart["log"]
            self.model = apart["base"]
            self._build()
            self.settings = {}
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
            self._check_open()
            self.log_refused: List[str] = []
            self.view.apply(settings, chosen, clim)
            for key, which, base in (("xscale", "horizontal", self.base_scales[0]),
                                     ("yscale", "vertical", self.base_scales[1])):
                want = settings.get(key, base)
                if not (self.view.log_x if key == "xscale" else self.view.log_y):
                    want = "linear"                      # the plot type offers no log scale there
                if want == "log" and not self._has_positive(which):
                    want = "linear"                      # nothing could be drawn on a log axis
                    self.log_refused.append(f"The {which} axis has no value above 0, so it stays linear.")
                if want != (self.ax.get_xscale if key == "xscale" else self.ax.get_yscale)():
                    (self.ax.set_xscale if key == "xscale" else self.ax.set_yscale)(want)    # (this resets the ticks)
            self.full = self._full_view()
        self.settings = settings
        return notes

    @_locked
    def clim_shown(self) -> Optional[List[float]]:
        """A map's colour range as drawn (the numbers on its colour bar), or None: the page sends it
        back as a fixed range while the panel keeps its view (Follow the data off, plan 19, 19.13)."""
        if self.kind != "heatmap" or getattr(self, "image", None) is None:
            return None
        lo, hi = self.image.norm.vmin, self.image.norm.vmax
        if lo is None or hi is None or not (np.isfinite(lo) and np.isfinite(hi)):
            return None
        return [float(lo), float(hi)]

    def crange_state(self) -> Optional[Dict[str, Any]]:
        """For the page: a map with sliders, its colour range's source ("slice" or "all") and,
        while every slice's range is worked out, how far ("working", fraction) or why it failed."""
        if self.kind != "heatmap" or not crange_mod.sliders(self):
            return None
        info = getattr(self, "crange_info", None)
        out: Dict[str, Any] = {"from": self.settings.get("crange", "slice")}
        if info:
            out.update(info)
        return out

    def _has_positive(self, which: str) -> bool:
        """Whether the data shown has a value above 0 along this axis (else a log scale shows nothing)."""
        if self.kind not in ("curve", "heatmap"):
            return self.view.has_positive(which)
        m = self.model
        if self.kind == "curve":
            shown = [k for k, v in enumerate(self.visible) if v]
            if self.summarised and which != "horizontal":
                arrays = [np.asarray(self._y_range(shown))]
            else:
                arrays = [m.xs[k] if which == "horizontal" else m.lines[k][0] for k in shown]
        else:
            arrays = [m.x if which == "horizontal" else m.y]
        with np.errstate(invalid="ignore"):
            return any(bool(np.any(np.isfinite(v := np.asarray(a, dtype=float)) & (v > 0))) for a in arrays)

    @_locked
    def hidden(self) -> Tuple[List[str], Optional[str]]:
        """What the scales hide (points ≤ 0 on a log scale, …), and why nothing is shown when
        nothing can be: notes the page keeps on screen. Worked out once per model and scales."""
        done = self.ops_result
        left_out = list(getattr(done.grid, "notes", ())) if done is not None and done.applied and done.grid is not None else []
        if self.kind not in ("curve", "heatmap"):
            notes, empty = self.view.hidden()
            return [*left_out, *notes], empty
        key = (id(self.model), tuple(self.visible), self.ax.get_xscale(), self.ax.get_yscale(),
               self.settings.get("cscale"), tuple(getattr(self, "log_refused", [])), tuple(left_out))
        if key == getattr(self, "_hidden_key", None):
            return self._hidden_value
        notes = [*left_out, *getattr(self, "log_refused", [])]
        if self.kind == "curve" and self.ops_result is not None and self.ops_result.applied:
            shared = ops_mod.plot_ops.units_note(self.ops_result.grid)
            notes += [shared] if shared else []
        m, empty = self.model, None
        xlog, ylog = self.ax.get_xscale() == "log", self.ax.get_yscale() == "log"
        with np.errstate(invalid="ignore"):
            if self.kind == "curve":
                shown = [k for k, v in enumerate(self.visible) if v]
                if self.summarised:                      # their lowest and highest value say enough
                    lo, hi = self._y_range(shown) if shown else (np.nan, np.nan)
                    if not np.isfinite([lo, hi]).any():
                        empty = self._why_empty("point")
                    if ylog and lo <= 0:
                        notes.append("Points ≤ 0 aren't shown on the log vertical axis.")
                    if xlog and (n := int((m.xs[0] <= 0).sum())):        # the axis is in memory
                        notes.append(f"{n} point{'s' * (n != 1)} of each trace at x ≤ 0 aren't shown on the log "
                                     "horizontal axis.")
                # stops at the first trace with a value: cheap however many points there are
                elif not any(np.isfinite(np.asarray(m.lines[k][0], dtype=float)).any() for k in shown):
                    empty = self._why_empty("point")
                if (xlog or ylog) and not self.summarised:   # counting what a log scale hides: only then
                    pairs = [(np.asarray(m.xs[k], dtype=float), np.asarray(m.lines[k][0], dtype=float)) for k in shown]
                    ok = [np.isfinite(x) & np.isfinite(y) for x, y in pairs]
                    if xlog and (n := sum(int(((x <= 0) & o).sum()) for (x, _), o in zip(pairs, ok))):
                        notes.append(f"{n} point{'s' * (n != 1)} at x ≤ 0 aren't shown on the log horizontal axis.")
                    if ylog and (n := sum(int(((y <= 0) & o).sum()) for (_, y), o in zip(pairs, ok))):
                        notes.append(f"{n} point{'s' * (n != 1)} ≤ 0 aren't shown on the log vertical axis.")
            elif self.summarised:                        # its lowest and highest number say enough
                if not np.isfinite(m.z.range()).any():
                    empty = self._why_empty("cell")
                if self.settings.get("cscale") == "log" and m.z.range()[0] <= 0:
                    notes.append("Cells ≤ 0 aren't shown on the log colour scale.")
            else:
                z = np.asarray(m.z, dtype=float)
                finite = np.isfinite(z)
                if not finite.any():
                    empty = self._why_empty("cell")
                if xlog and (n := int((np.asarray(m.x) <= 0).sum())):
                    notes.append(f"{n} column{'s' * (n != 1)} at x ≤ 0 aren't shown on the log horizontal axis.")
                if ylog and (n := int((np.asarray(m.y) <= 0).sum())):
                    notes.append(f"{n} row{'s' * (n != 1)} at y ≤ 0 aren't shown on the log vertical axis.")
                if self.settings.get("cscale") == "log" and (n := int(((z <= 0) & finite).sum())):
                    notes.append(f"{n} cell{'s' * (n != 1)} ≤ 0 aren't shown on the log colour scale.")
        self._hidden_key, self._hidden_value = key, (notes, empty)
        return notes, empty

    def _why_empty(self, what: str) -> str:
        r = self.ops_result
        if any(not on for on in (getattr(self, "chosen_by", None) or {}).values()) and (
                self.kind != "curve" or not any(self.visible)):
            return "No row is ticked." if self.kind == "heatmap" else "No curve is ticked."
        if r is not None and r.applied:
            return (f"Nothing to show: no {what} of '{r.grid.value.label}' has a value. The operations made "
                    "it so (e.g. Normalize of a constant trace); change them, or turn them off for the stored data.")
        return f"Nothing to show: no {what} of the data shown has a value (they are all missing)."

    def _curves_apart(self) -> Optional[str]:
        """Why the curves can't be one grid for operations (values along other axes of other lengths), or None."""
        if self.base_kind != "curve" or self.base_model is None:
            return None
        sizes = {np.size(y) for y, _ in self.base_model.lines}
        return "these curves have different lengths; operations need traces of one length" if len(sizes) > 1 else None

    def _legend_of_shown(self) -> None:
        """The legend made again from the curves shown (their colours and line styles as now): a
        curve that isn't ticked isn't named (plan 45). Call under the render lock."""
        if self.bare or self.kind != "curve":
            return
        labels = [label for _, label in self.model.lines]
        for artist, label, shown in zip(self.lines, labels, self.visible):
            artist.set_label(label if shown else f"_{label}")     # matplotlib leaves out "_…"
        try:
            rnd._legend(self.ax, self.style)
        finally:
            for artist, label in zip(self.lines, labels):
                artist.set_label(label)

    def _trace_axes(self) -> List[str]:
        """The series axes of the plotted values (curves): one, or each value's own (plan 43)."""
        return list(dict.fromkeys(a for a in (rnd.curve_axes(self.spec, n)[1] for n in self.spec["values"]) if a))

    def _own_traces(self) -> bool:
        """Whether the values' curves are chosen along series axes of their own (plan 43), so the
        operations work on every curve and the panel shows the chosen ones."""
        return self.base_kind == "curve" and (len(self._trace_axes()) > 1 or any(
            rnd.curve_axes(self.spec, n)[1] != self.spec.get("series") for n in self.spec["values"]))

    def _apply_curves(self, chosen: Optional[set]) -> None:
        axis = self.spec.get("series") if self.base_kind == "curve" else self.spec.get("y")
        per = len(self.data.axes[axis].data) if axis else 1
        was = list(self.visible)
        same = self.base_kind == "curve" and len(self.model.lines) == len(self.base_model.lines)
        by = getattr(self, "chosen_by", {}) or {}
        if same and self._own_traces() and self.base_model.ids:
            # each curve by its own value's series axis and position
            self.visible = [j is None or rnd.curve_axes(self.spec, n)[1] not in by or j in by[rnd.curve_axes(self.spec, n)[1]]
                            for n, j in self.base_model.ids]
        else:
            if not same:
                per, chosen = 1, None                    # other traces after an operation: all shown
            self.visible = [chosen is None or k % per in chosen for k in range(len(self.model.lines))]
        for artist, shown in zip(self.lines, self.visible):
            artist.set_visible(shown)
        if self.visible != was:
            self._legend_of_shown()

    def _apply_ops(self, ops: List[Dict[str, Any]], chosen: Optional[set], eqs: Dict[str, str]) -> bool:
        """Run the operations (on the chosen traces), then the equations, when any of them or the
        choice changed; True when the figure was set up again for another model."""
        self.eq_given = dict(eqs)                         # the equations asked for (kept across plot types, 20.15)
        if not self.view.operations or not self._takes_equations():
            eqs = {}                                     # not used here: marked (ops_info), never an error
        if any(op["on"] for op in ops) and not self.view.operations:
            # a plot type without operations (20.15): the stored data is drawn, each operation
            # that is on is marked with why, the list kept for the other plot types
            self.ops_list, self.ops_key, self.ops_shown = ops, None, None
            self.ops_result = ops_mod.Result(None, [self.view.no_operations if op["on"] else "off" for op in ops], 0)
            self.eq_state = {}
            if self.model is not self.base_model:
                self.model = self.base_model
                self._build()
                return True
            return False
        if self.view.operations in ("shape", "points"):
            return self.view.apply_ops(ops, eqs)
        if self.view.operations == "before":             # the type runs them itself, on its numbers
            self.ops_list = ops
            return False
        # a plugin turned on or off or updated changes what its steps give (review 30e #5)
        key = json.dumps([ops, sorted(chosen) if chosen is not None else None, eqs, self._plugins_key(ops)])
        if key == self.ops_key:
            return False
        self.ops_key, self.ops_list = None, ops
        self.plugin_failures, self.plugin_skipped = {}, []      # plan 30, 3a: of the plugins' steps
        self._apply_complex(ops)
        model, result, shown = self.base_model, None, None
        self.eq_state: Dict[str, Dict[str, str]] = {}
        if any(op["on"] for op in ops) or eqs:
            m = self.base_model     # 20.9: all of a summarised value read (the memory rule asks first); drawn from memory
            big = (m.z if isinstance(getattr(m, "z", None), summaries.BigMap) else
                   m.lines[0][0].curves if getattr(m, "lines", None) and isinstance(m.lines[0][0], summaries.BigTrace)
                   else None)
            if big is not None:
                cells = int(np.prod(big.shape)) if isinstance(big, summaries.BigMap) else big.traces * big.points
                on = [w for w, used in (("operations", any(op["on"] for op in ops)), ("equations", bool(eqs))) if used]
                memory.need(cells * summaries.BYTES_PER_CELL,
                            f"{' and '.join(on)} on data shown from a summary read all of it ({cells:,} numbers), which")
            base = ops_mod.grid_of(self, chosen)
            iq = next((op for op in ops if op["op"] == "iq_histogram" and op["on"]), None)
            start = base
            if iq is not None:
                try:
                    start = ops_mod.iq_grid(self.complex_data, self.spec, self.base_kind, chosen, iq["bins"])
                except ops_mod.OpError as e:
                    result = ops_mod.without_iq(base, ops, iq, str(e))
            if result is None:
                steps = self._plugin_steps()             # plan 30, 3a: a plugin's steps, in its process
                result = ops_mod.run(start, ops, iq_done=start is not base, plugin=steps)
                self.plugin_failures = {i: steps.failures[id(op)] for i, op in enumerate(ops) if id(op) in steps.failures}
                self.plugin_skipped = [i for i, (op, note) in enumerate(zip(ops, result.notes))
                                       if ops_mod.plot_ops.is_plugin_step(op) and note and note.startswith("not run: ")]
            if not any(np.dtype(self.data.values[n].dtype).kind == "c" for n in self.spec["values"]):
                # F-607: kept from a complex value; on a real one they change nothing, and say so
                result = ops_mod.Result(result.grid, [
                    "on complex values only: this value is real" if note is None and op["on"]
                    and op["op"] in ("delay", "rotation", "auto_rotate") else note
                    for op, note in zip(ops, result.notes)], result.applied)
            before = result.grid if result.applied else base
            self.eq_legend = equations.names_of(self, before, arrays=False)[1]
            if eqs:
                after, self.eq_state, _ = equations.apply(self, before, eqs)
                done = sum(1 for f in eqs if f in self.eq_state and "error" not in self.eq_state[f])
                if done:
                    result = ops_mod.Result(after, result.notes, result.applied + done)
            if result.applied:
                model, shown = ops_mod.model_of(self, base, result.grid)
        else:
            self.eq_legend = None                        # worked out when asked for (ops_info)
        self.ops_result, self.ops_shown = result, shown
        if model is self.model:
            self.ops_key = key
            return False
        self.model = model
        self._build()
        self.ops_key = key
        return True

    def _per_value(self) -> int:
        series = self.spec.get("series")
        return len(self.data.axes[series].data) if series else 1

    def _apply_complex(self, ops: List[Dict[str, Any]]) -> None:
        """Delay, rotation, auto-rotate, and a plugin's operations on the complex values (plan 30e):
        the plot prepared again from the corrected complex values (only when they changed); then
        the other operations start from it. A plugin's step that fails stops the complex ones there
        (its row says why, as `operations.run` says for the rows below it)."""
        is_plugin = ops_mod.plot_ops.is_complex_plugin_step
        cx = [op for op in ops if (op["op"] in ("delay", "rotation", "auto_rotate") or is_plugin(op)) and op["on"]]
        key = json.dumps([cx, self._plugins_key(cx)])
        if key == self.complex_key:
            return
        data = self.data
        if any(is_plugin(op) for op in cx):
            from .plugin_explore import step_key

            outcomes: Dict[str, Optional[Exception]] = {}
            runner, batch = self._plugin_steps(), []
            for op in cx:
                if not is_plugin(op):
                    batch.append(op)
                    continue
                data, batch = ops_mod.complex_data(data, self.spec, batch), []
                try:
                    data = runner.apply_complex(data, self.spec, op)
                    outcomes[step_key(op)] = None
                except ops_mod.plot_ops.StepSkipped as e:
                    outcomes[step_key(op)] = e
                except ops_mod.OpError as e:            # its row says why; the complex ones after it aren't applied
                    outcomes[step_key(op)] = e
                    break
            self.complex_outcomes = outcomes
            cx = batch
        self.complex_key = key
        self.complex_data = ops_mod.complex_data(data, self.spec, cx)
        if self.complex_data is self.data:
            self.base_model = self.raw_model
            return
        prepare = rnd.prepare_curves if self.base_kind == "curve" else rnd.prepare_map
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()), hearing.leave_out(rnd.RenderWarning):
            # the same data, warned about at opening
            self._check_open()
            self.base_model = prepare(self.complex_data, self.spec, self.style)

    @_locked
    def calculate(self, what: str, index: int, xlim: Sequence[float], trace: Optional[int]) -> Dict[str, Any]:
        """Delay or rotation for operation `index` from the data in x range `xlim` (the file's numbers) of
        cursor 1's trace (or all shown traces); see operations.calculate."""
        ops = self.ops_list
        if not 0 <= index < len(ops) or ops[index]["op"] != what:
            raise ExploreError(f"operation {index + 1} is not a {what}")
        if self.base_kind == "scatter":                  # the points shown (16.8)
            return self.view.calculate(what, index)
        traces = None
        if trace is not None and self.base_kind == "curve":
            traces = [int(trace) % self._per_value()]
        data, above = self._complex_above(ops, index)
        try:
            out = ops_mod.calculate(data, self.spec, self.base_kind, above + [ops[index]], len(above), what,
                                    list(xlim), traces)
        except ops_mod.BadOps as e:
            raise ExploreError(str(e)) from None
        return out

    def _complex_above(self, ops: List[Dict[str, Any]], index: int) -> Tuple[Any, List[Dict[str, Any]]]:
        """The data Calculate works from for operation `index`: the complex values as the steps
        above it make them, as `_apply_complex` does, a plugin's steps on the complex values
        included (review 30e #1). Returns (the data after the last plugin step, LBD's steps after
        it, which `operations.calculate` applies). A plugin step above that is off or missing is
        left out, as the picture leaves it out; one that fails is said: Calculate can't work from
        the data shown then."""
        is_plugin = ops_mod.plot_ops.is_complex_plugin_step
        above = [op for op in ops[:index] if op["on"]]
        if not any(is_plugin(op) for op in above):
            return self.data, list(ops[:index])
        data, batch, runner = self.data, [], self._plugin_steps()
        for k, op in enumerate(ops[:index]):
            if not op["on"]:
                continue
            if not is_plugin(op):
                batch.append(op)
                continue
            data, batch = ops_mod.complex_data(data, self.spec, batch), []
            try:
                data = runner.apply_complex(data, self.spec, op)
            except ops_mod.plot_ops.StepSkipped:
                continue                                 # left out, as the picture leaves it out
            except ops_mod.OpError as e:
                raise ExploreError(f"Calculate works from the data the operations above make, and operation {k + 1} "
                                   f"can't apply ({e}): change it or turn it off first") from None
        return data, batch

    def _takes_equations(self) -> bool:
        """Whether this plot type uses equations: curves, maps and the histogram (on its numbers,
        before they are counted) do; Matrix, Bars, 3D bars, Scatter don't."""
        return self.view.operations in (True, "before")

    @_locked
    def ops_info(self) -> Dict[str, Any]:
        """For the page: each operation's state (None: applied, "off", or why not), each equation
        field's (error or note), what is shown, the names equations can use (the legend), and
        which operations this plot type offers (16.50)."""
        info = self._ops_info()
        left = getattr(self, "left_out", {})
        if left:
            info["notes"] = [left.get(i, n) for i, n in enumerate(info["notes"])]
        info["offered"] = ops_mod.OFFERED.get(self.view.name, [])
        title = ops_mod.KIND_TITLES.get(self.view.name, self.view.name)
        if not info["offered"]:
            # a plot type that takes none: one line at the top of Processing (20.15)
            info["none_here"] = f"{title} doesn't take operations: the list is kept for the other plot types"
        given = getattr(self, "eq_given", {})
        if given and not self._takes_equations():
            info["equations"] = {f: {"error": f"Equations aren't used on {title}: kept for the other plot types"}
                                 for f in given}
        return info

    def _ops_info(self) -> Dict[str, Any]:
        if self.view.operations == "before":
            return self.view.ops_info()
        r = self.ops_result
        apart = None                                     # why equations can't be used on these curves
        if getattr(self, "eq_legend", None) is None and not self.summarised and self.view.operations is True:
            # the legend of the plain plot
            try:
                self.eq_legend = equations.names_of(self, ops_mod.grid_of(self, None), arrays=False)[1]
            except ops_mod.BadOps as e:                  # (curves of different lengths: values along other axes, plan 43)
                self.eq_legend, apart = [], str(e)
        info: Dict[str, Any] = {"notes": r.notes if r else ["off"] * len(self.ops_list), "applied": r.applied if r else 0,
                                "equations": getattr(self, "eq_state", {}), "names": self.eq_legend}
        if getattr(self, "plugin_failures", None):       # plan 30, 3a: a plugin's failed step (Show in Output)
            info["plugin_failures"] = {str(i): f for i, f in self.plugin_failures.items()}
        if getattr(self, "plugin_skipped", None):        # its plugin off or missing: the row off, with why
            info["plugin_skipped"] = list(self.plugin_skipped)
        if apart is not None or (self.eq_legend == [] and self._curves_apart()):
            info["names_note"] = (f"Operations and equations can't be used on these curves: {apart or self._curves_apart()}. "
                                  "Show the values with curves of one length (in a panel of their own).")
        if self.summarised:                              # no legend: equations aren't used on a summary
            info["names_note"] = ("Equations need the full data, and this plot is shown from a summary "
                                  "(the data is larger than the memory LBD may use now: the free memory, "
                                  "or the maximum set in Settings → Memory).")
        if r is not None and r.applied and self.ops_shown is not None:
            info["shows"] = r.grid.value.label
            info["unit"] = self.ops_shown.value_unit
            info["one_to_one"] = r.grid.one_to_one
        return info

    # -- plan 30, 3a: plugins in Explore (plugin_explore.py). `plugins` (set by the server: a
    #    function giving the viewer's plugins) is asked for only when a plugin's step runs.

    def user_file(self) -> Path:
        """The user's file (a plugin's log names it): for a file a plugin's reader opened
        (`read_only`, plan 30e), the original, not LBD's copy that `path` is."""
        foreign = getattr(self, "read_only", None)
        return foreign.path if foreign is not None else self.path

    def _plugin_steps(self) -> Any:
        """What runs a plugin's step of the operations (in the plugin's process); the call running
        now is `plugin_call`, so a newer picture can stop it (plugin_explore.stop_running)."""
        from .plugin_explore import StepRunner

        getter = getattr(self, "plugins", None)

        def on_call(call: Optional[int]) -> None:
            self.plugin_call = call
        return StepRunner(lambda: getter() if getter is not None else None, str(self.user_file()), on_call,
                          getattr(self, "complex_outcomes", None), kind=self.view.name)

    def _plugins_key(self, ops: List[Dict[str, Any]]) -> Any:
        """What, besides the steps, a plugin's step's outcome depends on (review 30e #5): the
        plugins' state (a plugin turned on or off, updated, found: the plugins' `revision`) and the
        plot type (a step offered on another one is left out). None without a plugin step."""
        if not any(ops_mod.plot_ops.is_plugin_step(op) for op in ops):
            return None
        getter = getattr(self, "plugins", None)
        plugins = getter() if getter is not None else None
        return [getattr(plugins, "enabled", None), getattr(plugins, "revision", None), self.view.name]

    def chosen_traces(self) -> Optional[set]:
        """The traces chosen in the panel (its `select`), or None for all."""
        axis = self.spec.get("series") if self.base_kind == "curve" else self.spec.get("y")
        positions = ((self.settings or {}).get("select") or {}).get(axis)
        if not axis or positions is None:
            return None
        n = len(self.data.axes[axis].data)
        return {i for i in positions if isinstance(i, int) and 0 <= i < n}

    def grid_shown_base(self, chosen: Optional[set]) -> Any:
        """The panel's data before operations, as a grid (traces left out: empty)."""
        return ops_mod.grid_of(self, chosen)

    def grid_shown(self, chosen: Optional[set]) -> Any:
        """The panel's data as shown: after the operations and equations that applied."""
        r = self.ops_result
        if r is not None and r.applied and r.grid is not None:
            return r.grid
        return self.grid_shown_base(chosen)

    def steps_shown(self) -> List[Dict[str, Any]]:
        """What made the numbers shown, as a record: the value form, the operations that applied,
        the equations that applied (for a saved result's `derived_from.steps`). A step that is on
        but didn't apply (its plugin off, a failure, "an operation above can't apply") and an
        equation with an error made nothing shown, so they aren't recorded (review 30e #4)."""
        out: List[Dict[str, Any]] = [{"value": self.spec["values"][0], "form": self.spec.get("complex")}]
        if (self.settings or {}).get("ops_on") is not False:
            r, left = self.ops_result, getattr(self, "left_out", {}) or {}
            notes = r.notes if r is not None else []
            out += [dict(op) for i, op in enumerate(self.ops_list)
                    if op.get("on", True) and i not in left and i < len(notes) and notes[i] is None]
            state = getattr(self, "eq_state", {}) or {}
            eqs = {k: v for k, v in ((self.settings or {}).get("equations") or {}).items()
                   if v and v.strip() and k in state and "error" not in state[k]}
            if eqs:
                out.append({"equations": eqs})
        return out

    def steps_complex(self) -> List[Dict[str, Any]]:
        """What made the complex numbers the panel works from, as `steps_shown`: the value (in no form), and the
        operations on complex values that applied; those on the numbers as shown come after them."""
        of_complex = [s for s in self.steps_shown()[1:] if s.get("op") in ops_mod.CORRECTIONS or ops_mod.plot_ops.is_complex_plugin_step(s)]
        return [{"value": self.spec["values"][0], "form": None}, *of_complex]

    def axis_names(self, base: bool = False) -> Tuple[Optional[str], Optional[str]]:
        """The names of the horizontal axis and of the traces' axis in the file, or None where the
        operations made another quantity of it (`base`: before the operations on the numbers as shown)."""
        shown = self.ops_shown if (not base and self.ops_result is not None and self.ops_result.applied) else None
        x = self.spec.get("x") if self.base_kind == "heatmap" else self.spec.get("along", self.spec.get("x"))
        t = self.spec.get("y") if self.base_kind == "heatmap" else self.spec.get("series")
        if shown is not None and shown.x_changed:
            x = None
        if shown is not None and shown.t_changed:
            t = None
        return x, t

    def trace_colors(self) -> List[str]:
        """Each curve's colour (an analysis's curves are drawn in their trace's), or [] for a map."""
        from matplotlib.colors import to_hex

        try:
            return [to_hex(line.get_color()) for line in getattr(self, "lines", [])] if self.kind == "curve" else []
        except (ValueError, TypeError, AttributeError):
            return []

    def _apply_map(self, settings: Dict[str, Any], chosen: Optional[set], clim) -> None:
        old = (self.settings.get("select") or {}).get(self.spec.get("y"))
        if self.summarised:
            # chosen rows of a map shown from its summary (20.9): the whole map read (the memory
            # rule: asked first when it won't fit) and drawn from memory; all rows: the summary
            if chosen != getattr(self, "_rows_drawn", None):
                big = self.model.z
                if chosen is None:
                    self.pyramid = summaries.pyramid(big, cell_edges(self.model.x), cell_edges(self.model.y))
                else:
                    memory.need(int(np.prod(big.shape)) * summaries.BYTES_PER_CELL,
                                f"choosing rows of this map ({big.shape[0]:,} × {big.shape[1]:,} cells, shown from a "
                                "summary) reads all of it, which")
                    z = np.array(big, dtype=float)
                    z[[j for j in range(z.shape[0]) if j not in chosen], :] = np.nan
                    self.pyramid = MapPyramid(z, cell_edges(self.model.x), cell_edges(self.model.y))
                self._rows_drawn = chosen
        elif ((None if old is None else set(old)) != chosen or not hasattr(self, "pyramid")):
            z = self.model.z
            if chosen is not None:                       # left-out rows are empty, in their place
                z = z.copy()
                z[[j for j in range(z.shape[0]) if j not in chosen], :] = np.nan
            self.pyramid = MapPyramid(z, cell_edges(self.model.x), cell_edges(self.model.y))
        self._apply_colours(settings, clim)

    def _apply_colours(self, settings: Dict[str, Any], clim) -> None:
        """The colour map, its limits and scale, on the picture and the colour bar."""
        name = settings.get("cmap") or self.model.cmap
        if settings.get("invert"):
            name = name[:-2] if name.endswith("_r") else name + "_r"
        self.image.set_cmap(name)
        # every slider position's range (crange "all"): unless both ends are typed or the style
        # fixes its own; until it is worked out, this slice's (meta["crange"] says how far)
        whole, self.crange_info = None, None
        if settings.get("crange") == "all" and None in clim and not getattr(self, "style_fixed", False):
            whole, self.crange_info = crange_mod.get(self, settings)
            if whole is not None and np.isfinite(whole.lo) and (whole.lo, whole.hi) != getattr(self, "zspan", None):
                # ready just now: once more, for the colour bar's unit prefix (apply, set_spec)
                self.crange_info = {"state": "working", "fraction": 1.0, "slices": whole.slices, "error": None}
        if "cscale" in settings or any(v is not None for v in clim) or whole is not None:
            log = settings.get("cscale") == "log"
            z = self._finite_z()
            if log:
                z = z[z > 0]
            lo = clim[0] if clim[0] is not None else (float(z.min()) if z.size else 1.0)
            hi = clim[1] if clim[1] is not None else (float(z.max()) if z.size else 10.0)
            if whole is not None:
                wlo, whi = crange_mod.norm_limits(whole, log)
                if wlo is not None:
                    lo = clim[0] if clim[0] is not None else wlo
                    hi = clim[1] if clim[1] is not None else whi
            if log and not z.size:
                log = False                              # nothing above 0: a log scale would show nothing
                self.log_refused.append("The map has no value above 0, so the colour scale stays linear.")
                z = self._finite_z()
                lo = clim[0] if clim[0] is not None else (float(z.min()) if z.size else 0.0)
                hi = clim[1] if clim[1] is not None else (float(z.max()) if z.size else 1.0)
            if log and lo <= 0:
                raise ExploreError("a log colour scale needs a range above 0")
            norm = mcolors.LogNorm(lo, hi) if log else mcolors.Normalize(lo, hi)
        else:
            norm = self.model.norm                       # the style's (and the data's) own
        self.image.set_norm(norm)
        if self.image.colorbar is not None:
            self.image.colorbar.update_normal(self.image)

    def _full_view(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        """The limits that show all the data drawn now (the chosen traces; on a log axis the
        positive part only). While a slider chooses what is drawn, all of it means every slider
        position (16.49): the limits stay the same while the slider moves, so steps compare."""
        (x0, x1), (y0, y1) = self.view.limits()
        whole = getattr(self.model, "whole", None)
        if whole is None or self.model is not self.base_model or not self._slider_moves():
            return (x0, x1), (y0, y1)
        linear = self.ax.get_xscale() == "linear", self.ax.get_yscale() == "linear"
        if self.kind == "curve" and linear[1] and not (self.model.ylim and None not in self.model.ylim):
            y0, y1 = self._padded(whole, False)          # padded as each step's own limits are
        elif self.kind == "scatter":
            if linear[0]:
                x0, x1 = self._padded(whole[0], False)
            if linear[1] and not (self.model.ylim and None not in self.model.ylim):
                y0, y1 = self._padded(whole[1], False)
        return (x0, x1), (y0, y1)

    def _slider_moves(self) -> bool:
        """Whether a slider chooses what is drawn: an axis with more than one position that isn't
        drawn along (x, series) nor shown whole (All)."""
        drawn = {self.spec.get("x"), self.spec.get("along"), self.spec.get("series"), *(self.spec.get("all") or []),
                 *(a for c in (self.spec.get("curves_of") or {}).values() for a in c.values())}
        return any(a not in drawn and a in self.data.axes and len(self.data.axes[a].data) > 1
                   for a in (self.spec.get("index") or {}))

    @staticmethod
    def _range(arrays: Sequence[Any], log: bool) -> Tuple[float, float]:
        arrays = [np.asarray(a, dtype=float) for a in arrays]
        if log:
            arrays = [a[a > 0] for a in arrays]
        lo, hi = _finite_range(arrays)
        if log and lo <= 0:                              # one value (or none): a decade around it
            return (hi / 10, hi * 10) if hi > 0 else (0.1, 10.0)
        return lo, hi

    def _map_limits(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        xlog, ylog = self.ax.get_xscale() == "log", self.ax.get_yscale() == "log"
        return (self._range([self.x_edges], xlog), self._range([self.y_edges], ylog))

    def _curve_limits(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        xlog, ylog = self.ax.get_xscale() == "log", self.ax.get_yscale() == "log"
        rng = self._range
        shown = [k for k, v in enumerate(self.visible) if v] or list(range(len(self.model.lines)))
        x = rng([self.model.xs[k] for k in shown], xlog)
        m = self.model
        if m.ylim and None not in m.ylim and not ylog:
            return x, m.ylim
        if self.summarised:
            return x, self._padded(rng([np.asarray(self._y_range(shown))], ylog), ylog)
        return x, self._padded(rng([m.lines[k][0] for k in shown] + self._bar_ends(shown), ylog), ylog)

    # -- drawing

    def _fast_picture(self, pxe: np.ndarray, w: int, h: int, draft: bool) -> bool:
        """Many curves on one x, reduced to pixel columns by their pyramid: drawn straight from
        each column's lowest and highest value (no lists of points). False when this doesn't
        apply (few curves, several x, or zoomed in to the stored points)."""
        shown = [k for k, v in enumerate(self.visible) if v]
        if len(shown) <= RASTER_ABOVE or len(self.x_groups) != 1 or id(self.x_groups[0][0]) not in self.pyramids:
            return False
        spans = self.pyramids[id(self.x_groups[0][0])].spans(pxe)
        if spans is None:
            return False
        lo, hi = spans
        ys, yl = self.ax.get_yscale(), self.ax.get_ylim()

        def rows(v):                                      # data -> pixel rows (y down)
            f = (lambda a: np.log10(np.where(a > 0, a, np.nan))) if ys == "log" else (lambda a: a)
            a, b = f(np.asarray(yl, dtype=float))
            return h - (f(v) - a) / (b - a) * h

        scale = 0.5 if draft else 1.0
        width = self.lines[shown[0]].get_linewidth() * self.fig.dpi / 72 * scale
        # each column's lowest and highest value, joined column to column: as the curves look
        xx = np.repeat(np.arange(w) + 0.5, 2)
        yy = np.empty((len(shown), 2 * w))
        yy[:, 0::2], yy[:, 1::2] = rows(lo[shown]), rows(hi[shown])
        dots, size = self._dots(shown, w, h, scale)
        self.line_image.set_data(paint_lines([(xx, y) for y in yy], self.line_colors[shown], w, h, width, dots, size))
        self.line_image.set_visible(True)
        for artist in self.lines + self.dot_artists:
            artist.set_visible(False)
        # what was drawn, for highlighting a picked curve: per column its lowest and highest value
        self.spans = (np.repeat((pxe[:-1] + pxe[1:]) / 2, 2), lo, hi)
        self.last_lines = None
        return True

    def _drawn(self, k: int) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        """Curve k as drawn in the last picture (x, y in plot units), for highlighting it."""
        if getattr(self, "spans", None) is not None:
            xx, lo, hi = self.spans
            yy = np.empty(xx.size)
            yy[0::2], yy[1::2] = lo[k], hi[k]
            return xx, yy
        return self.last_lines[k] if self.last_lines is not None else None

    def _group(self, x: np.ndarray) -> List[int]:
        return next(ks for gx, ks, _ in self.x_groups if gx is x)

    def _plain_tick_numbers(self) -> None:
        """Tick numbers as plain text, not math text: they look the same, but every new label
        (each zoom step makes some) would otherwise be parsed as math, ~50 ms per picture. Log
        axes keep their math text (10 to a power), whose few labels repeat."""
        from matplotlib.ticker import ScalarFormatter

        for ax in [*self.fig.axes, *(c for a in self.fig.axes for c in a.child_axes)]:
            for axis in (ax.xaxis, ax.yaxis):
                f = axis.get_major_formatter()
                f = getattr(f, "plain", f)            # LBD's log labels: plain numbers over less than a decade
                if isinstance(f, ScalarFormatter) and f.get_useMathText():
                    f.set_useMathText(False)

    def _raster(self, lines, shown: List[int], w: int, h: int, scale: float = 1.0) -> None:
        """Draw the curves `shown` into one picture of the plot area (w × h pixels; `scale`: its
        pixels per screen pixel, below 1 for a draft), in their colours, later curves on top, as
        matplotlib would draw them (without antialiasing)."""
        def to_px(v, lim, scale, size):
            f = (lambda a: np.log10(np.where(a > 0, a, np.nan))) if scale == "log" else (lambda a: a)
            a, b = f(np.asarray(lim, dtype=float))
            return (f(np.asarray(v, dtype=float)) - a) / (b - a) * size

        xs, ys = self.ax.get_xscale(), self.ax.get_yscale()
        xl, yl = self.ax.get_xlim(), self.ax.get_ylim()
        width = (self.lines[shown[0]].get_linewidth() * self.fig.dpi / 72 if shown else 1.0) * scale
        px = [(to_px(lines[k][0], xl, xs, w), h - to_px(lines[k][1], yl, ys, h)) for k in shown]
        dots, size = self._dots(shown, w, h, scale)
        self.line_image.set_data(paint_lines(px, self.line_colors[shown], w, h, width, dots, size))

    def _dots(self, shown: List[int], w: int, h: int, scale: float
              ) -> Tuple[Optional[List[Tuple[np.ndarray, np.ndarray]]], int]:
        """Show points (16.39): per shown curve, its dots in pixels of a w × h picture of the
        current limits (x to the right, y down): one real stored point per occupied pixel
        (lbd.plot.reduce.occupied_points); and a dot's side in pixels (`scale` < 1 in a draft).
        None when points are off, or (with a note) when more than DOTS_LIMIT stored points are
        in view.

        A dot's side is Settings → Explore → Size of points: 3 (small) or 4 (large) screen pixels,
        times the screen's pixel ratio (3 when no setting is given). Where a curve has
        more than two points per pixel column (its line is reduced), the dots would only make the
        line heavier: they shrink to the line's width."""
        self.dots_note = ""
        lw = self.lines[shown[0]].get_linewidth() * self.fig.dpi / 72 if shown else 1.0
        px = self.point_px() if self.point_px else 3
        size = max(1, int(round(px * self.dpr * scale)))
        if not self.points:
            return None, size
        xl, yl = self.ax.get_xlim(), self.ax.get_ylim()
        xlog, ylog = self.ax.get_xscale() == "log", self.ax.get_yscale() == "log"
        # the curves on one x together, and the stretch in view: all of x unless it is sorted without gaps
        on = set(shown)
        groups = []
        for x, ks, is_sorted in self.x_groups:
            ks = [k for k in ks if k in on]
            if ks:
                is_sorted = is_sorted and bool(np.all(np.isfinite(x)))
                groups.append((x, ks, in_view(x, min(xl), max(xl)) if is_sorted else slice(0, x.size), is_sorted))
        many = sum(len(ks) * (part.stop - part.start) for _, ks, part, _ in groups)
        if many > DOTS_LIMIT:
            self.dots_note = (f"points not shown: {many / 1e6:.1f} million stored points in view, more than "
                              f"{DOTS_LIMIT / 1e6:g} million; zoom in or show fewer curves to see them")
            return None, size
        across = [part.stop - part.start if is_sorted else int(np.count_nonzero((x >= min(xl)) & (x <= max(xl))))
                  for x, _, part, is_sorted in groups]     # a curve's points in view
        if across and max(across) > 2 * self._plot_area()[2]:      # per column of the screen, also in a draft
            size = max(1, int(round(lw * scale)))

        def to_px(v, lim, log, size):
            f = (lambda a: np.log10(np.where(a > 0, a, np.nan))) if log else (lambda a: a)
            a, b = f(np.asarray(lim, dtype=float))
            return (f(v) - a) / (b - a) * size

        dots: Dict[int, Tuple[np.ndarray, np.ndarray]] = {}
        for x, ks, part, _ in groups:
            if self.summarised:                           # read from the file: the points in view only
                try:
                    ys = np.asarray(self.pyramids[id(x)].y[ks, part], dtype=float)
                except ExploreError as e:                 # more than the memory available holds
                    self.dots_note = f"points not shown: {e}"
                    return None, size
            else:
                ys = np.stack([np.asarray(self.model.lines[k][0][part], dtype=float) for k in ks])
            xv = x[part]
            found = occupied_points(xv, ys, xl, yl, w, h, xlog, ylog)
            # every curve's dots at once, then split per curve
            idx = np.concatenate(found)
            row = np.repeat(np.arange(len(ks)), [len(f) for f in found])
            px, py = to_px(xv[idx], xl, xlog, w), h - to_px(ys[row, idx], yl, ylog, h)
            ends = np.cumsum([len(f) for f in found])[:-1]
            dots.update(zip(ks, zip(np.split(px, ends), np.split(py, ends))))
        return [dots[k] for k in shown], size

    def _plot_area(self) -> Tuple[int, int, int, int]:
        """The axes' box in image pixels: left, top, width, height (top-left origin)."""
        bb = self.ax.get_window_extent()
        h = int(round(self.fig.bbox.height))
        left, right = int(round(bb.x0)), int(round(bb.x1))
        top, bottom = h - int(round(bb.y1)), h - int(round(bb.y0))
        return left, top, max(right - left, 1), max(bottom - top, 1)

    def _spills(self) -> bool:
        """Whether some text of the last drawing sticks out of the picture. Only the plot's tick
        labels and multipliers change while zooming; they were just measured by the drawing."""
        r = self.fig.canvas.get_renderer()
        box = self.fig.bbox
        a = self.ax
        texts = [a.xaxis.get_offset_text(), a.yaxis.get_offset_text()]
        for labels, locs, (lo, hi) in ((a.get_xticklabels(), a.get_xticks(), sorted(a.get_xlim())),
                                       (a.get_yticklabels(), a.get_yticks(), sorted(a.get_ylim()))):
            # only the ticks drawn: matplotlib also keeps labels for ticks just outside the view
            texts += [t for t, v in zip(labels, locs) if lo <= v <= hi]
        for t in texts:
            if not t.get_visible() or not t.get_text():
                continue
            tb = t.get_window_extent(r)
            # a few pixels over the edge are harmless (antialiased glyph edges, the top tick label)
            if tb.x0 < box.x0 - 4 or tb.y0 < box.y0 - 4 or tb.x1 > box.x1 + 4 or tb.y1 > box.y1 + 4:
                return True
        return False

    def _pixel_edges(self, w: int, h: int) -> Tuple[np.ndarray, np.ndarray]:
        """Data values at the pixel boundaries of the plot area (x left to right, y bottom to top)."""
        bb = self.ax.get_window_extent()
        inv = self.ax.transData.inverted()
        xs = np.linspace(bb.x0, bb.x1, w + 1)
        ys = np.linspace(bb.y0, bb.y1, h + 1)
        xe = inv.transform(np.column_stack([xs, np.full_like(xs, bb.y0)]))[:, 0]
        ye = inv.transform(np.column_stack([np.full_like(ys, bb.x0), ys]))[:, 1]
        return xe, ye

    @_locked
    def resize(self, width: int, height: int, dpr: float) -> None:
        """Draw for a panel of a new size from now on (the data and its reductions are kept)."""
        if width < 50 or height < 50:
            raise ExploreError(f"the plot area is too small ({width}×{height} px); make the window larger")
        dpr = _checked_dpr(dpr)
        self._check_open()
        w, h = self.fig.get_size_inches()
        if (round(w * 96), round(h * 96), self.dpr) == (width, height, dpr):
            return
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
            self._check_open()
            self.dpr = dpr
            self.fig.set_dpi(96 * dpr)
            self.fig.set_size_inches(width / 96, height / 96)
            self.ax.set_xlim(*self.full[0])
            self.ax.set_ylim(*self.full[1])
            self.view.lay_out()

    def _curve_picture(self, pxe: np.ndarray, draft: bool, w: int, h: int) -> Tuple[str, bool]:
        """The curves for these pixel edges: (the note, whether they are reduced)."""
        if self._fast_picture(pxe, w, h, draft):
            return "lowest and highest point per pixel column" + (f"; {self.dots_note}" if self.dots_note else ""), True
        full_w = self._plot_area()[2]
        self.spans = None
        ys = [y for y, _ in self.model.lines]
        lines: List[Tuple[np.ndarray, np.ndarray]] = [None] * len(ys)   # type: ignore[list-item]
        reduced = unsorted = thinned = False
        for x, ks, is_sorted in self.x_groups:
            for k in ks:                         # left-out traces: nothing to draw
                lines[k] = (x[:0], ys[k][:0])
            ks = [k for k in ks if self.visible[k]]
            if not ks:
                continue
            if is_sorted and id(x) in self.pyramids and len(ks) == len(self._group(x)):
                out, red = self.pyramids[id(x)].minmax(pxe)
                reduced |= red
            elif self.summarised:                # some traces of summarised curves
                out, red = self.pyramids[id(x)].minmax(pxe, rows=ks)
                reduced |= red
            elif is_sorted:
                out, red = curve_minmax(x, [ys[k] for k in ks], pxe)
                reduced |= red
            else:
                unsorted = True
                if x.size > UNSORTED_LIMIT:              # thinned in stored order (drawing only)
                    out = [thin_in_order(x, ys[k], 4 * full_w) for k in ks]
                    thinned = True
                else:
                    out = [(x, ys[k]) for k in ks]
            for k, xy in zip(ks, out):
                lines[k] = xy
        shown = [k for k, v in enumerate(self.visible) if v]
        as_picture = len(shown) > RASTER_ABOVE
        for k, (artist, (x, y)) in enumerate(zip(self.lines, lines)):
            artist.set_data(x, y)
            artist.set_visible(self.visible[k] and not as_picture)
        for k, bars in enumerate(getattr(self, "error_artists", [])):
            for part in bars.get_children() if bars is not None else ():
                part.set_visible(self.visible[k] and not as_picture)
        self.line_image.set_visible(as_picture)
        if as_picture:
            self._raster(lines, shown, w, h, 0.5 if draft else 1.0)
            for artist in self.dot_artists:
                artist.set_visible(False)
        else:
            # Show points on lines drawn by matplotlib: square markers at the dots, placed in
            # the plot box (0 to 1), always sharp (a draft's pixels are only coarser for the lines)
            dots, size = self._dots(shown, w, h, 1.0)
            for k, artist in enumerate(self.dot_artists):
                artist.set_visible(dots is not None and self.visible[k])
            for k, (px, py) in zip(shown, dots or []):
                self.dot_artists[k].set_data(px / w, 1 - py / h)
                self.dot_artists[k].set_markersize(size * 72 / self.fig.dpi)
        self.last_lines = lines
        note = "lowest and highest point per pixel column" if reduced else "every point shown"
        if unsorted:
            note += ("; x is not sorted: drawn in stored order, thinned to the lowest and highest "
                     "point of each stretch" if thinned else "; x is not sorted: drawn as stored")
        return note + (f"; {self.dots_note}" if self.dots_note else ""), reduced

    @_locked
    def render(self, xlim: Optional[Tuple[float, float]], ylim: Optional[Tuple[float, float]],
               stat: str = "max", fmt: str = "raw", draft: bool = False,
               _again: bool = False, show_data: bool = True) -> Tuple[bytes, Dict[str, Any]]:
        """A picture of a view. `draft` (while the user zooms or pans): the data is reduced to half
        the pixels each way, which is about four times less work; the axes and text are drawn as
        always, so the picture is complete and its axes match its data. The sharp picture follows
        when the user stops. `show_data` False: everything but the data itself (curves, points, error bars, a
        map's colours); all else, what cursors read and later pictures included, is as with it."""
        if stat not in STATS:
            raise ExploreError(f"unknown reduction {stat!r}; use one of {', '.join(STATS)}")
        if fmt not in FORMATS:
            raise ExploreError(f"unknown picture format {fmt!r}; use one of {', '.join(FORMATS)}")
        typed = {"x": bool(xlim), "y": bool(ylim)}
        xlim = tuple(xlim) if xlim else self._drawable(self.full[0], "x")
        ylim = tuple(ylim) if ylim else self._drawable(self.full[1], "y")
        for lim, name in ((xlim, "x"), (ylim, "y")):
            if not (np.isfinite(lim[0]) and np.isfinite(lim[1]) and lim[0] < lim[1]):
                raise ExploreError(f"the {name} range {lim} is not valid: it needs two numbers, lowest first")
            if typed[name] and max(abs(lim[0]), abs(lim[1])) > MAX_LIMIT:   # F-602: the drawing can't work with these
                raise ExploreError(f"the {name} range {lim[0]:g} … {lim[1]:g} is too large to draw: "
                                   f"type limits between −{MAX_LIMIT:g} and {MAX_LIMIT:g}")
        t0 = time.perf_counter()
        before = getattr(self.view, "before_picture", None)
        if before is not None:                            # a plugin's picture: drawn by its worker, out of the lock
            before(xlim, ylim)
        with rnd.RENDER_LOCK, matplotlib.rc_context(self.style.to_rcparams()):
            self._check_open()
            t1 = time.perf_counter()
            self.last_used = time.monotonic()
            self.view.frame(xlim, ylim)
            asked = (list(xlim), list(ylim))              # before equal axes widen it (16.49)
            xlim, ylim = self.view.shown_limits(xlim, ylim)
            left, top, w, h = self._plot_area()
            dw, dh = (max(w // 2, 1), max(h // 2, 1)) if draft else (w, h)
            pxe, pye = self._pixel_edges(dw, dh)
            note, reduced = self.view.picture(pxe, pye, stat, draft, dw, dh)
            t2 = time.perf_counter()
            # LBD's ticks (plan 28 item 16): again here, since a new scale or colour norm puts
            # matplotlib's own back
            lbd_ticks.use_lbd_ticks(self.fig.axes)
            lbd_ticks.use_prefixes(self.fig.axes)     # the unit prefix on the tick labels (28a D1), after them
            self._plain_tick_numbers()                # (the formatters they put on, too)
            left_out = [] if show_data else [a for a in self._data_artists() if a.get_visible()]
            for artist in left_out:
                artist.set_visible(False)
            try:
                self.fig.canvas.draw()                # (the layout never changes here: 16.37)
            finally:
                for artist in left_out:
                    artist.set_visible(True)
            rgba = np.asarray(self.fig.canvas.buffer_rgba())
            t3 = time.perf_counter()
        height, width = rgba.shape[:2]
        hidden, empty = self.hidden()
        if fmt == "png":
            from PIL import Image

            buf = io.BytesIO()
            Image.fromarray(rgba).save(buf, format="png", compress_level=1)
            body = buf.getvalue()
        else:
            body = rgba.tobytes()
        t4 = time.perf_counter()
        meta = {
            "format": fmt, "width": width, "height": height, "dpr": self.dpr,
            "plot": [left, top, w, h], "xlim": list(xlim), "ylim": list(ylim), "asked": asked,
            "xscale": self.ax.get_xscale(), "yscale": self.ax.get_yscale(),
            "full": [list(self._drawable(self.full[0], "x")), list(self._drawable(self.full[1], "y"))],
            "data": show_data, "note": note, "reduced": reduced, "stat": stat, "draft": draft, "ops": self.ops_info(),
            "hidden": hidden, "empty": empty, "sync": self.sync_keys(), "shown": self.shown_units(),
            # the axes' labels as drawn (the unit with its prefix): what the page names an axis by
            "labels": {"x": full_text(self.ax.xaxis.label), "y": full_text(self.ax.yaxis.label)},
            "right": self.view.right_axis(),
            "crange": self.crange_state(), "clim_shown": self.clim_shown(), "strips": self.view.strips, **self.view.meta(),
            "ms": {"wait": round((t1 - t0) * 1000, 1), "reduce": round((t2 - t1) * 1000, 1),
                   "draw": round((t3 - t2) * 1000, 1), "encode": round((t4 - t3) * 1000, 1)},
        }
        return body, meta

    def _data_artists(self) -> List[Any]:
        """What draws the data of curves, a map or a scatter plot (nothing for the other plot types: no results are
        drawn over them)."""
        if self.kind == "scatter":
            return [*self.ax.collections, *self.ax.images]
        if self.kind == "heatmap":
            return [self.image]
        if self.kind != "curve":
            return []
        bars = [part for b in getattr(self, "error_artists", []) if b is not None for part in b.get_children()]
        return [*self.lines, *self.dot_artists, *bars, self.line_image]

    def data_labels(self) -> List[str]:
        """Each value drawn, named as its axis or colour bar names it: the complex mode's label
        and unit from the plot's own function (`|S21| (dB)`, F-1223), so Open in Figure's dialog
        says what the plot says."""
        out = []
        for name in self.spec.get("values") or []:
            v = self.data.values.get(name)
            if v is None:
                continue
            label, unit = v.label or name, v.unit or ""
            # (a plot type's own complex modes, such as a matrix's Re and Im blocks, keep the label)
            if str(getattr(v, "dtype", "")).startswith("complex") and self.spec.get("complex") in rnd.COMPLEX_MODES:
                _, label, unit = rnd.apply_complex(np.array([1 + 1j]), label, unit, self.spec["complex"])
            out.append(f"{label} ({unit})" if unit else label)
        return out

    @staticmethod
    def _drawable(lim: Tuple[float, float], name: str) -> Tuple[float, float]:
        """All of an axis, as far as it can be drawn (F-1506): the margin around numbers near
        ±MAX_LIMIT is cut at it. Numbers beyond it can't be drawn: said in the data's words (the
        typed-limits check is for limits the user typed)."""
        if not (np.isfinite(lim[0]) and np.isfinite(lim[1])):
            return lim                                   # (said by the range check)
        lo, hi = max(lim[0], -MAX_LIMIT), min(lim[1], MAX_LIMIT)
        if lo < hi and (lo - lim[0]) + (lim[1] - hi) <= 0.1 * (lim[1] / 2 - lim[0] / 2) * 2:
            return lo, hi                                # at most the margin cut
        reach = lim[1] if abs(lim[1]) >= abs(lim[0]) else lim[0]
        raise ExploreError(f"the numbers along {name} reach about {reach:.2g}, too large to draw (at most "
                           f"±{MAX_LIMIT:g}): show them scaled by an equation in Processing, for example "
                           f"{name} = {name} / 1e10")

    def shown_units(self) -> Dict[str, Dict[str, Any]]:
        """Per axis (x, y; a map's colour too): the unit its tick labels show and `factor`, the
        numbers shown per file number (1e-9: GHz of Hz; plan 28a, D1). The picture's limits are
        the file's numbers; the page's typed limits and colour range show them × factor, as the
        axes do. An axis without a prefix: factor 1."""
        prefix, units = (getattr(self.model, k, None) or {} for k in ("prefix", "units"))
        names = ("x", "y", "color") if self.kind == "heatmap" else ("x", "y")
        return {a: {"factor": float(prefix.get(a, 1.0)), "unit": units.get(a, "")} for a in names}

    def sync_keys(self) -> Dict[str, str]:
        """What panels must share to follow each other's zoom (plan 4): the horizontal axis (its
        label: an equation or an FFT changes it), and the vertical axis (maps: its label; curves:
        its unit), each with the stored unit: the numbers drawn are the file's, so two panels whose
        prefixes differ show the same numbers (plan 28a, D1)."""
        if not self.view.syncs:
            return {}
        plain = getattr(self.model, "plain", None) or {}
        xlabel = plain.get("x") or full_text(self.ax.xaxis.label)
        ylabel = plain.get("y") or full_text(self.ax.yaxis.label)
        if self.kind == "heatmap":
            y = ylabel
        else:
            m = re.search(r"\(([^()]*)\)\s*$", ylabel)
            y = m.group(1) if m else ""
        return {"x": xlabel, "y": y}

    # -- picking

    def _to_px(self, x: np.ndarray, y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Data (plot units) to image pixels, top-left origin."""
        pts = self.ax.transData.transform(np.column_stack([np.ravel(x), np.ravel(y)]))
        return pts[:, 0], self.fig.bbox.height - pts[:, 1]

    @_locked
    def pick(self, px: float, py: float) -> Optional[Dict[str, Any]]:
        """The stored point (curves) or cell (maps) at image pixel (px, py), from the full data."""
        self.last_used = time.monotonic()
        with rnd.RENDER_LOCK:
            self._check_open()
            return self.view.pick(px, py)

    def _pick_cell(self, xd: float, yd: float) -> Optional[Dict[str, Any]]:
        m = self.model
        i = self._cell(m.x, xd)
        j = self._cell(m.y, yd)
        if i is None or j is None:
            return None
        xe, ye = cell_edges(m.x), cell_edges(m.y)
        x0, x1 = sorted((xe[i], xe[i + 1]))
        y0, y1 = sorted((ye[j], ye[j + 1]))
        pxs, pys = self._to_px(np.array([x0, x1]), np.array([y0, y1]))
        value = m.z[j, i]
        return {"kind": "cell", "index": {self.spec["x"]: int(i), self.spec["y"]: int(j)},
                "x": self._stored(self.spec["x"], i), "y": self._stored(self.spec["y"], j),
                "value": None if not np.isfinite(value) else float(value),
                "value_unit": self.data.values[self.spec["values"][0]].unit,
                "shown": {"x": float(m.x[i]), "y": float(m.y[j]), "value": None if not np.isfinite(value) else float(value)},
                "rect": [float(min(pxs)), float(min(pys)), float(abs(pxs[1] - pxs[0])), float(abs(pys[1] - pys[0]))]}

    @staticmethod
    def _cell(centres: np.ndarray, v: float) -> Optional[int]:
        e = cell_edges(centres)
        inc = e[0] < e[-1]
        es = e if inc else e[::-1]
        k = int(np.searchsorted(es, v, side="right")) - 1
        if not 0 <= k < len(centres):
            return None
        return k if inc else len(centres) - 1 - k

    def _stored(self, axis: str, i: int) -> Dict[str, Any]:
        a = self.data.axes[axis]
        return {"axis": axis, "value": float(np.asarray(a.data, dtype=float)[i]), "unit": a.unit, "label": a.label}

    def _near(self, x: np.ndarray, is_sorted: bool, px: float) -> np.ndarray:
        """Indices of the points of x that may be within the pick radius of pixel column px."""
        if not is_sorted or x.size < 2:
            return np.arange(x.size)
        xl, _ = self.ax.transData.inverted().transform([(px - PICK_RADIUS_PX, 0)])[0]
        xr, _ = self.ax.transData.inverted().transform([(px + PICK_RADIUS_PX, 0)])[0]
        lo, hi = sorted((xl, xr))
        inc = x[0] <= x[-1]
        xs = x if inc else x[::-1]
        a = max(int(np.searchsorted(xs, lo, side="left")) - 1, 0)
        b = min(int(np.searchsorted(xs, hi, side="right")) + 1, x.size)
        return np.arange(a, b) if inc else (x.size - 1 - np.arange(a, b))

    def _pick_curve(self, px: float, py: float) -> Optional[Dict[str, Any]]:
        m = self.model
        best = None                                   # (distance², line, point index, x px, y px)
        for x, ks, is_sorted in self.x_groups:
            ks = [k for k in ks if self.visible[k]]      # only the traces drawn can be picked
            idx = self._near(x, is_sorted, px)
            if not ks:
                continue
            if not idx.size:
                continue
            ys = np.stack([np.asarray(m.lines[k][0][idx], dtype=float) for k in ks])   # lines × points
            xpx, ypx = self._to_px(np.broadcast_to(x[idx], ys.shape), ys)
            xpx, ypx = xpx.reshape(ys.shape), ypx.reshape(ys.shape)
            d = np.where(np.isfinite(ys), (xpx - px) ** 2 + (ypx - py) ** 2, np.inf)
            r, n = np.unravel_index(int(np.argmin(d)), d.shape)
            if best is None or d[r, n] < best[0]:
                best = (float(d[r, n]), ks[r], int(idx[n]), float(xpx[r, n]), float(ypx[r, n]))
        if best is None or best[0] > PICK_RADIUS_PX ** 2:
            return None
        _, k, i, at_x, at_y = best
        y_shown = float(m.lines[k][0][i])
        x_shown = float(m.xs[k][i])
        # The lines are: for each plotted value, one per step of its series axis (or just one).
        if m.ids and len(m.ids) == len(m.lines):
            name, j_own = m.ids[k]
        else:
            series = self.spec.get("series")
            per_value = len(self.data.axes[series].data) if series else 1
            name = self.spec["values"][min(k // per_value, len(self.spec["values"]) - 1)]
            j_own = k % per_value if series else None
        along, series = rnd.curve_axes(self.spec, name)
        if self.spec["x"] in self.data.values:        # a value as x: its stored number at this point
            xv = self.data.values[self.spec["x"]]
            x_stored = {"axis": xv.name, "value": x_shown, "unit": xv.unit, "label": xv.label}
        else:
            x_stored = self._stored(along, i)
        out = {"kind": "point", "trace": int(k), "label": m.lines[k][1], "value_name": name,
               "index": {along: i}, "x": x_stored,
               "y": y_shown, "y_unit": self.data.values[name].unit,
               "shown": {"x": x_shown, "y": y_shown}, "at": [at_x, at_y]}
        if series and j_own is not None:
            j = int(j_own)
            out["index"][series] = j
            out["series"] = self._stored(series, j)
        drawn = self._drawn(k)
        if drawn is not None:
            lx, ly = drawn
            hx, hy = self._to_px(lx, ly)
            out["line"] = [[float(a), float(b)] if np.isfinite(b) else None for a, b in zip(hx, hy)]
        return out

    def _check_open(self) -> None:
        if self.fig is None:
            raise ExploreClosed("this Explore view was closed on the server (unused for a while, or the "
                                "viewer restarted); it reopens by itself")

    def close(self):
        """Free the figure (and a summarised map's summary file); a request still using the
        session then gets ExploreClosed."""
        with self.lock, rnd.RENDER_LOCK:
            self.fig = None
            for big in self._summaries():               # deleted when no other view shows it (20.19)
                big.close()


class Sessions:
    """The open Explore sessions, by id. Old ones are closed after `idle` seconds without use,
    and at most `limit` are open (each holds a file's data and a figure; each panel of a file is
    one session, so a few files with four panels each fit). A closed one reopens when used."""

    def __init__(self, limit: int = 24, idle: float = 600.0):
        self.limit, self.idle = limit, idle
        self._by_id: Dict[str, ExploreSession] = {}
        self._lock = threading.Lock()

    def add(self, s: ExploreSession) -> None:
        with self._lock:
            self._expire()
            oldest = None
            if len(self._by_id) >= self.limit:
                oldest = min(self._by_id.values(), key=lambda v: v.last_used)
                del self._by_id[oldest.id]
            self._by_id[s.id] = s
        if oldest is not None:
            oldest.close()

    def get(self, sid: str) -> ExploreSession:
        with self._lock:
            self._expire()
            s = self._by_id.get(sid)
        if s is None:
            raise KeyError(sid)
        return s

    def close(self, sid: str) -> None:
        with self._lock:
            s = self._by_id.pop(sid, None)
        if s is not None:
            s.close()

    def paths(self) -> List[Path]:
        """The files the open sessions read (for a foreign file: LBD's copy of it)."""
        with self._lock:
            return [s.path for s in self._by_id.values()]

    def _expire(self) -> None:
        """Close sessions unused for `idle` seconds; closed in a thread of their own, since one may
        be busy drawing (its lock), and nobody should wait for that while holding this list's lock."""
        now = time.monotonic()
        gone = [self._by_id.pop(k) for k, v in list(self._by_id.items()) if now - v.last_used > self.idle]
        if gone:
            threading.Thread(target=lambda: [s.close() for s in gone], daemon=True).start()

    def __len__(self) -> int:
        return len(self._by_id)


def older_view(state: Any) -> bool:
    """Whether a remembered Explore view was made by an LBD before plan 28a: a panel's plot has
    keys of Explore's own state then (OLDER_KEYS). This LBD doesn't read it: it starts afresh."""
    panels = state.get("panels") if isinstance(state, dict) else None
    if not isinstance(panels, list):                 # an older record of one panel: its spec at the top
        panels = [state] if isinstance(state, dict) else []
    return any(isinstance(p, dict) and isinstance(p.get("spec"), dict) and any(k in p["spec"] for k in OLDER_KEYS)
               for p in panels)


def within_axes(state: Dict[str, Any], lengths: Dict[str, int]) -> Tuple[Dict[str, Any], List[str]]:
    """A remembered view (upgraded: panels) with every slider position and chosen trace or row
    inside the file's axes as they are now (F-608: a file rewritten with a shorter axis): a
    slider past the end goes to the last position, chosen positions past it are dropped. Returns
    the view and a note per axis that changed."""
    said: Dict[str, str] = {}
    panels = []
    for p in state.get("panels") or []:
        spec, settings = dict(p.get("spec") or {}), dict(p.get("settings") or {})
        index = dict(spec.get("index") or {})
        for a, i in list(index.items()):
            n = lengths.get(a)
            if n and isinstance(i, int) and i >= n:
                index[a] = n - 1
                said[a] = f"'{a}' now has {n} point{'s' * (n != 1)}: its slider is at the last one"
        if index != (spec.get("index") or {}):
            spec["index"] = index
        select = settings.get("select")
        if isinstance(select, dict):
            fitted = {}
            for a, at in select.items():
                n = lengths.get(a)
                if n and isinstance(at, list) and any(isinstance(k, int) and k >= n for k in at):
                    at = [k for k in at if not (isinstance(k, int) and k >= n)]
                    said.setdefault(a, f"'{a}' now has {n} point{'s' * (n != 1)}: "
                                       "the positions chosen past its end are left out")
                fitted[a] = at
            settings["select"] = fitted
        panels.append({**p, "spec": spec, "settings": settings})
    return {**state, "panels": panels}, list(said.values())
