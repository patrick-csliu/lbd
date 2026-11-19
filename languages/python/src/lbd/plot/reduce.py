"""Reduce large data to what a screen can show, without losing what matters (the Explore view).

A screen pixel shows one colour. When a map has more cells than the plot has pixels, or a curve
more points than pixel columns, each pixel stands for several stored numbers and something must
choose between them. Drawing programs choose silently (usually an average, which can hide a
single hot cell). Here the choice is made on purpose and reported:

- maps (`MapPyramid`): the max, min or mean of the cells under each pixel. A pyramid of blocks of
  2x2, 4x4, ... cells, made once, keeps this fast at every zoom; max and min stay exact (the max
  of maxima is the max).
- curves (`curve_minmax`): the smallest and largest value in each pixel column, so a spike of one
  point stays visible.

A file being measured grows (20.6): `CurvePyramid.extend` and `MapPyramid.append_rows` add the
new points or rows, making only each level's last block and the new ones, in buffers that grow in
place (`grown`), so an update costs what the new data costs, not the whole file.

Zoomed in, when cells are bigger than pixels, nothing is reduced: each pixel shows the cell under
its centre. Values read off the screen (clicks, cursors) must come from the full data, not from
these pictures.

A map or curves bigger than memory (plan 6d) get their pyramid built part by part (`map_levels`:
strips of rows, or of columns when the rows are the long side; `curve_levels`: stretches of
points) and kept on disk; `from_levels` reads from it, and from the file itself when zoomed in,
only the part in view.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Tuple

import numpy as np

STATS = ("max", "min", "mean")


class ReduceError(ValueError):
    """The data can't be reduced as asked (e.g. a map axis that isn't monotonic)."""


class _Room(np.ndarray):
    """A buffer with room to grow (made by `grown`); the arrays handed out are views of its start."""


def grown(a: np.ndarray, start: int, more: np.ndarray, axis: int = 0) -> np.ndarray:
    """`a` up to `start` along `axis` (0 or the last), then `more`: a view of a buffer with room,
    written in place when `a` is already such a view with room enough (the cost follows `more`,
    not `a`), else copied into a new buffer with room for as much again. Another view of the same
    buffer sees the part from `start` on change: hand the result on, not `a`."""
    a, more = np.asarray(a), np.asarray(more)
    ax = axis % a.ndim
    end = start + more.shape[ax]
    root = a
    while isinstance(root.base, np.ndarray):
        root = root.base
    fits = (isinstance(root, _Room) and root.dtype == np.result_type(a.dtype, more.dtype)
            and root.strides == a.strides and root.shape[ax] >= end
            and a.__array_interface__["data"][0] == root.__array_interface__["data"][0]
            and all(n == m for i, (n, m) in enumerate(zip(root.shape, a.shape)) if i != ax))
    if not fits:
        shape = list(a.shape)
        shape[ax] = max(2 * end, 1024)
        root = _Room(tuple(shape), dtype=np.result_type(a.dtype, more.dtype))
        keep = [slice(None)] * a.ndim
        keep[ax] = slice(0, start)
        root[tuple(keep)] = a[tuple(keep)]
    put = [slice(None)] * a.ndim
    put[ax] = slice(start, end)
    root[tuple(put)] = more
    out = [slice(None)] * a.ndim
    out[ax] = slice(0, end)
    return root[tuple(out)].view(np.ndarray)


def cell_edges(centres: np.ndarray) -> np.ndarray:
    """Cell edges for cell centres: halfway between neighbours, the outer cells mirrored.

    The same edges matplotlib's pcolormesh(shading="nearest") uses, so the Explore view and the
    figure put every cell in the same place."""
    c = np.asarray(centres, dtype=float)
    if c.size == 1:
        return np.array([c[0] - 0.5, c[0] + 0.5])
    mid = (c[:-1] + c[1:]) / 2
    return np.concatenate([[c[0] - (mid[0] - c[0])], mid, [c[-1] + (c[-1] - mid[-1])]])


@dataclass
class Raster:
    """A map reduced to the pixels of a plot area: `image` has one value per pixel (rows bottom to
    top, NaN where no cell is), `level` the pyramid level used (blocks of 2**level cells a side),
    and `cells_per_pixel` how many stored cells one pixel stands for along x and y (below 1:
    zoomed in, every cell shown)."""

    image: np.ndarray
    level: int
    cells_per_pixel: Tuple[float, float]
    stat: str

    @property
    def reduced(self) -> bool:
        return max(self.cells_per_pixel) > 1

    def note(self) -> str:
        cx, cy = self.cells_per_pixel
        if not self.reduced:
            return "every cell shown"
        what = {"mean": "average", "max": "highest", "min": "lowest"}.get(self.stat, self.stat)
        return f"{what} of {max(cx, 1):.3g}×{max(cy, 1):.3g} cells per pixel"


class _Level:
    def __init__(self, vmax, vmin, vsum, count, xe, ye):
        self.max, self.min, self.sum, self.count, self.xe, self.ye = vmax, vmin, vsum, count, xe, ye


def _halve(a: np.ndarray, fill, ufunc) -> np.ndarray:
    """Combine 2x2 blocks with `ufunc` (odd sizes padded with `fill`)."""
    ny, nx = a.shape
    if ny % 2 or nx % 2:
        a = np.pad(a, ((0, ny % 2), (0, nx % 2)), constant_values=fill)
    a = a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2)
    return ufunc.reduce(ufunc.reduce(a, axis=3), axis=1)


def _monotonic(edges: np.ndarray, what: str) -> bool:
    """True when increasing, False when decreasing; anything else can't be drawn as a map."""
    d = np.diff(edges)
    if np.all(d > 0):
        return True
    if np.all(d < 0):
        return False
    raise ReduceError(f"the map's {what} axis is not sorted (its values go up and down); "
                      "the Explore view needs sorted axes to place the cells")


class MapPyramid:
    """A map's cells, and blocks of 2x2, 4x4, ... of them, for fast reduction to any view.

    `z` has rows along y and columns along x; `x_edges` / `y_edges` are the cell edges (see
    cell_edges), increasing or decreasing. Missing cells are NaN and are left out of every block.
    """

    def __init__(self, z: np.ndarray, x_edges: np.ndarray, y_edges: np.ndarray, smallest: int = 64):
        z = np.asarray(z, dtype=float)
        xe, ye = np.asarray(x_edges, dtype=float), np.asarray(y_edges, dtype=float)
        if z.shape != (len(ye) - 1, len(xe) - 1):
            raise ReduceError(f"a map of {z.shape[0]}×{z.shape[1]} cells needs {z.shape[1] + 1} x edges and "
                              f"{z.shape[0] + 1} y edges, not {len(xe)} and {len(ye)}")
        self.flipped = (not _monotonic(xe, "horizontal"), not _monotonic(ye, "vertical"))
        if self.flipped[0]:                              # stored in increasing order from here on
            xe, z = xe[::-1], z[:, ::-1]
        if self.flipped[1]:
            ye, z = ye[::-1], z[::-1, :]
        self.shape = z.shape
        self.smallest = smallest
        self.lazy = False                                # in memory: any level is read at once
        # Level 0 is the map itself; its sum and count are made per view, from the visible part only.
        self.levels: List[_Level] = [_Level(z, z, None, None, xe, ye)]
        vmax, vmin = z, z
        vsum, count = np.nan_to_num(z), np.isfinite(z).astype(np.int32)
        while max(vmax.shape) > smallest:
            step = 2 ** len(self.levels)
            vmax = _halve(vmax, np.nan, np.fmax).astype(np.float32)
            vmin = _halve(vmin, np.nan, np.fmin).astype(np.float32)
            vsum = _halve(vsum, 0.0, np.add)
            count = _halve(count, 0, np.add)
            ny, nx = vmax.shape
            self.levels.append(_Level(vmax, vmin, vsum, count,
                                      xe[np.minimum(np.arange(nx + 1) * step, len(xe) - 1)],
                                      ye[np.minimum(np.arange(ny + 1) * step, len(ye) - 1)]))

    @classmethod
    def from_levels(cls, z: Any, x_edges: np.ndarray, y_edges: np.ndarray, levels: Sequence[Sequence[Any]]) -> "MapPyramid":
        """A pyramid read when needed: `z` (the map) and every level's arrays give `[rows, cols]`
        (two slices) as numpy arrays, e.g. HDF5 datasets; `levels[k]` = (max, min, sum, count) of
        level k + 1 in the map's own order, as made by `map_levels`. A view reads only what it
        shows: about two blocks per pixel each way."""
        xe, ye = np.asarray(x_edges, dtype=float), np.asarray(y_edges, dtype=float)
        if tuple(z.shape) != (len(ye) - 1, len(xe) - 1):
            raise ReduceError(f"a map of {z.shape[0]}×{z.shape[1]} cells needs {z.shape[1] + 1} x edges and "
                              f"{z.shape[0] + 1} y edges, not {len(xe)} and {len(ye)}")
        fx, fy = not _monotonic(xe, "horizontal"), not _monotonic(ye, "vertical")

        def seen(a: Any) -> Any:                         # stored in increasing order from here on
            return _Flipped(a, fx, fy) if fx or fy else a

        def order(e: np.ndarray, flip: bool) -> np.ndarray:
            return e[::-1] if flip else e

        self = cls.__new__(cls)
        self.shape = tuple(z.shape)
        self.lazy = True                                 # read from a file: a view reads a bounded part
        self.levels = [_Level(seen(z), seen(z), None, None, order(xe, fx), order(ye, fy))]
        for k, (vmax, vmin, vsum, count) in enumerate(levels, start=1):
            ny, nx = vmax.shape
            step = 2 ** k
            lxe = xe[np.minimum(np.arange(nx + 1) * step, len(xe) - 1)]
            lye = ye[np.minimum(np.arange(ny + 1) * step, len(ye) - 1)]
            self.levels.append(_Level(seen(vmax), seen(vmin), seen(vsum), seen(count), order(lxe, fx), order(lye, fy)))
        return self

    def append_rows(self, rows: np.ndarray, y_edges: Sequence[float]) -> None:
        """Rows added after the last (a file being measured, 20.6): `rows` (k, columns, in the
        map's own order), `y_edges` all the map's cell edges now (increasing). Only the last row
        of blocks of each level and the new ones are made: the cost follows the new rows. The
        same pyramid as one made from the whole map (ReduceError: a map stored upside down, or
        one read from a file, can't grow: make it again)."""
        rows = np.atleast_2d(np.asarray(rows, dtype=float))
        ye = np.asarray(y_edges, dtype=float)
        ny0, nx = self.shape
        if self.lazy or self.flipped[1]:
            raise ReduceError("this map's pyramid can't grow (read from a file, or its rows stored upside down)")
        if rows.shape[1] != nx or len(ye) != ny0 + rows.shape[0] + 1:
            raise ReduceError(f"rows of {nx} cells and {ny0 + rows.shape[0] + 1} y edges are needed, not "
                              f"{rows.shape[1]} cells and {len(ye)} edges")
        if not _monotonic(ye, "vertical"):
            raise ReduceError("the map's y edges must stay increasing as rows are added")
        if self.flipped[0]:
            rows = rows[:, ::-1]
        z = grown(self.levels[0].max, ny0, rows)
        self.shape = z.shape
        self.levels[0] = _Level(z, z, None, None, self.levels[0].xe, ye)
        for k in range(1, len(self.levels)):
            step = 2 ** k
            j0 = ny0 // step                             # the first row of blocks to make again
            if k == 1:
                part = z[2 * j0:]
                vmax = vmin = part
                vsum, count = np.nan_to_num(part), np.isfinite(part).astype(np.int32)
            else:
                b = self.levels[k - 1]
                vmax, vmin, vsum, count = b.max[2 * j0:], b.min[2 * j0:], b.sum[2 * j0:], b.count[2 * j0:]
            lv = self.levels[k]
            made = (_halve(vmax, np.nan, np.fmax).astype(np.float32), _halve(vmin, np.nan, np.fmin).astype(np.float32),
                    _halve(vsum, 0.0, np.add), _halve(count, 0, np.add))
            arrays = [grown(old, j0, new) for old, new in zip((lv.max, lv.min, lv.sum, lv.count), made)]
            nyk = arrays[0].shape[0]
            self.levels[k] = _Level(*arrays, lv.xe, ye[np.minimum(np.arange(nyk + 1) * step, len(ye) - 1)])
        self._more_levels()

    def _more_levels(self) -> None:
        """Levels on top while the coarsest still has more blocks than `smallest` (as __init__)."""
        xe, ye = self.levels[0].xe, self.levels[0].ye
        while max(self.levels[-1].max.shape) > self.smallest:
            k = len(self.levels)
            step = 2 ** k
            b = self.levels[-1]
            if k == 1:
                z = b.max
                vmax = vmin = z
                vsum, count = np.nan_to_num(z), np.isfinite(z).astype(np.int32)
            else:
                vmax, vmin, vsum, count = b.max, b.min, b.sum, b.count
            vmax = _halve(vmax, np.nan, np.fmax).astype(np.float32)
            vmin = _halve(vmin, np.nan, np.fmin).astype(np.float32)
            vsum, count = _halve(vsum, 0.0, np.add), _halve(count, 0, np.add)
            ny, nx = vmax.shape
            self.levels.append(_Level(vmax, vmin, vsum, count, xe[np.minimum(np.arange(nx + 1) * step, len(xe) - 1)],
                                      ye[np.minimum(np.arange(ny + 1) * step, len(ye) - 1)]))

    def raster(self, px_x_edges: Sequence[float], px_y_edges: Sequence[float], stat: str = "max") -> Raster:
        """The map as seen through a plot area whose pixel boundaries are at these data values
        (W+1 x edges left to right, H+1 y edges bottom to top, both increasing).

        Each pixel gets the `stat` of the cells it covers; a pixel smaller than a cell gets the
        cell under its centre. Blocks from the pyramid are used where a pixel covers many cells.
        """
        if stat not in STATS:
            raise ReduceError(f"unknown reduction {stat!r}; use one of {', '.join(STATS)}")
        pxe, pye = np.asarray(px_x_edges, dtype=float), np.asarray(px_y_edges, dtype=float)
        if len(pxe) < 2 or len(pye) < 2 or np.any(np.diff(pxe) <= 0) or np.any(np.diff(pye) <= 0):
            raise ReduceError("pixel edges must be increasing, at least one pixel each way")
        full = self.levels[0]
        cx = _cells_in(full.xe, pxe[0], pxe[-1]) / (len(pxe) - 1)
        cy = _cells_in(full.ye, pye[0], pye[-1]) / (len(pye) - 1)
        level = int(np.clip(np.floor(np.log2(max(min(cx, cy), 1))), 0, len(self.levels) - 1))
        lv = self.levels[level]
        x0, x1, xa, xb = _ranges(lv.xe, pxe)
        y0, y1, ya, yb = _ranges(lv.ye, pye)
        # Read from a file (a summary), a long thin map seen whole would need far more cells than
        # pixels at the level its short side asks for (two rows of millions of cells): coarser
        # levels until the part read is at most 16 cells per pixel (20.8)
        most = 16 * (len(pxe) - 1) * (len(pye) - 1)
        while self.lazy and level + 1 < len(self.levels) and (x1 - x0 + 1) * (y1 - y0 + 1) > most:
            level += 1
            lv = self.levels[level]
            x0, x1, xa, xb = _ranges(lv.xe, pxe)
            y0, y1, ya, yb = _ranges(lv.ye, pye)
        image = np.full((len(pye) - 1, len(pxe) - 1), np.nan)
        if x0 > x1 or y0 > y1:                          # the view shows none of the map
            return Raster(image, level, (cx, cy), stat)
        rows, cols = slice(y0, y1 + 1), slice(x0, x1 + 1)
        if stat == "mean":
            if lv.sum is None:                           # level 0: from the visible cells
                part = lv.max[rows, cols]
                vsum, count = np.nan_to_num(part), np.isfinite(part).astype(np.int32)
            else:
                vsum, count = lv.sum[rows, cols], lv.count[rows, cols]
            s = _reduce2d(vsum, np.add, 0.0, xa - x0, xb - x0, ya - y0, yb - y0)
            n = _reduce2d(count, np.add, 0, xa - x0, xb - x0, ya - y0, yb - y0)
            with np.errstate(invalid="ignore", divide="ignore"):
                image = np.where(n > 0, s / np.maximum(n, 1), np.nan)
        else:
            src = (lv.max if stat == "max" else lv.min)[rows, cols].astype(float)
            image = _reduce2d(src, np.fmax if stat == "max" else np.fmin, np.nan,
                              xa - x0, xb - x0, ya - y0, yb - y0)
        empty = (xa < 0)[None, :] | (ya < 0)[:, None]
        image[empty] = np.nan
        return Raster(image, level, (cx, cy), stat)


class _Flipped:
    """A 2-D array-like seen with its columns (fx) and/or rows (fy) reversed; takes [rows, cols]
    as two slices (what MapPyramid.raster asks)."""

    def __init__(self, a: Any, fx: bool, fy: bool):
        self.a, self.fx, self.fy = a, fx, fy
        self.shape = tuple(a.shape)

    def __getitem__(self, key: Tuple[slice, slice]) -> np.ndarray:
        rows, cols = key
        r = _flip_slice(rows, self.shape[0]) if self.fy else rows
        c = _flip_slice(cols, self.shape[1]) if self.fx else cols
        part = np.asarray(self.a[r, c])
        return part[::-1 if self.fy else 1, ::-1 if self.fx else 1]


def _flip_slice(s: slice, n: int) -> slice:
    start, stop, step = s.indices(n)
    if step != 1:
        raise ReduceError("a flipped map takes ranges of rows and columns")
    stop = max(start, stop)
    return slice(n - stop, n - start)


def map_levels(read_rows: Callable[[int, int], np.ndarray], shape: Tuple[int, int],
               store: Callable[..., None],
               load: Callable[..., Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
               budget: int, smallest: int = 64, progress: Optional[Callable[[float], None]] = None,
               read_cols: Optional[Callable[[int, int], np.ndarray]] = None) -> int:
    """Make levels 1, 2, … of a map's pyramid (as MapPyramid does) without holding the map:
    strips of rows are read one at a time, each made into its part of as many levels as fit.

    `read_rows(r0, r1)`: rows r0 … r1-1 of the map (as drawn: NaN for missing cells).
    `store(level, r0, max, min, sum, count)`: keep these rows of a level, from row r0.
    `load(level, r0, r1)`: rows of a level stored before, as (max, min, sum, count): the next
    levels are made from it when the first strips couldn't hold them all.
    `budget`: bytes a strip and its work may take. `progress(fraction)` is called after each
    strip of the map (it may raise to stop). Returns the number of levels made.

    `read_cols(c0, c1)`: columns c0 … c1-1 (every row; rows × those columns). Given, and the rows
    are the long side (more columns than rows: a long thin map, 20.8), the map is read in strips
    of columns instead; the pyramid is the same. `store` and `load` are then called with
    `axis=1` and a column start (their arrays still rows × columns)."""
    ny, nx = shape
    if read_cols is not None and nx > ny:
        # the same work on the turned map: a level of the turned map is the level turned
        def read_turned(c0: int, c1: int) -> np.ndarray:
            return np.asarray(read_cols(c0, c1)).T

        def store_turned(k: int, c0: int, *arrays: np.ndarray) -> None:
            store(k, c0, *(a.T for a in arrays), axis=1)

        def load_turned(k: int, c0: int, c1: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
            return tuple(a.T for a in load(k, c0, c1, axis=1))     # type: ignore[return-value]

        return _map_levels(read_turned, (nx, ny), store_turned, load_turned, budget, smallest, progress, "columns")
    return _map_levels(read_rows, shape, store, load, budget, smallest, progress, "rows")


def _map_levels(read_rows, shape, store, load, budget, smallest, progress, strips: str) -> int:
    """map_levels by strips of rows (`strips`: what they are, for the message)."""
    ny, nx = shape
    sizes = [(ny, nx)]
    while max(sizes[-1]) > smallest:
        h, w = sizes[-1]
        sizes.append(((h + 1) // 2, (w + 1) // 2))
    top = len(sizes) - 1
    done = 0
    while done < top:
        h, w = sizes[done]
        per_row = w * 40                               # the strip as float, its four sums, temporaries
        most = max(int(np.log2(max(budget // per_row, 1))), 0)
        if most < 1:
            raise ReduceError(f"two {strips} of {w} cells don't fit in the memory available; "
                              "free some memory or set a larger maximum in Settings")
        last = min(done + most, top)
        rows = 2 ** (last - done)
        for r0 in range(0, h, rows):
            r1 = min(r0 + rows, h)
            if done == 0:
                z = np.asarray(read_rows(r0, r1), dtype=float)
                vmax = vmin = z
                vsum, count = np.nan_to_num(z), np.isfinite(z).astype(np.int32)
            else:
                vmax, vmin, vsum, count = load(done, r0, r1)
            for k in range(done + 1, last + 1):
                vmax = _halve(vmax, np.nan, np.fmax).astype(np.float32)
                vmin = _halve(vmin, np.nan, np.fmin).astype(np.float32)
                vsum = _halve(vsum, 0.0, np.add)
                count = _halve(count, 0, np.add)
                store(k, r0 >> (k - done), vmax, vmin, vsum, count)
            if done == 0 and progress is not None:
                progress(r1 / h)
        done = last
    return top


def _cells_in(edges: np.ndarray, lo: float, hi: float) -> float:
    """How many cells (fractionally) lie between lo and hi."""
    idx = np.interp([lo, hi], edges, np.arange(len(edges)), left=0, right=len(edges) - 1)
    return float(idx[1] - idx[0])


def _ranges(edges: np.ndarray, pix: np.ndarray):
    """For each pixel (between consecutive `pix` values): the first and last cell it shows.

    A pixel narrower than the cells there shows the one cell under its centre; a wider pixel shows
    every cell it overlaps. Pixels outside the map get -1. Also returns the overall first and last
    cell used (first > last when none)."""
    n = len(edges) - 1
    lo, hi = pix[:-1], pix[1:]
    centre = np.searchsorted(edges, (lo + hi) / 2, side="right") - 1
    first = np.searchsorted(edges, lo, side="right") - 1
    last = np.searchsorted(edges, hi, side="left") - 1
    first, last = np.clip(first, 0, n - 1), np.clip(last, 0, n - 1)
    # A pixel narrower than the cell under its centre shows that cell (so cell borders stay sharp
    # when zoomed in); a wider one shows every cell it overlaps.
    c = np.clip(centre, 0, n - 1)
    narrow = (hi - lo) < (edges[c + 1] - edges[c])
    a = np.where(narrow, centre, first)
    b = np.where(narrow, centre, last)
    outside = (hi <= edges[0]) | (lo >= edges[-1]) | (narrow & ((centre < 0) | (centre >= n)))
    a, b = np.where(outside, -1, a), np.where(outside, -1, b)
    used = a >= 0
    if not used.any():
        return 1, 0, a, b
    return int(a[used].min()), int(b[used].max()), a, b


def _reduce1d(arr: np.ndarray, ufunc, fill, a: np.ndarray, b: np.ndarray, axis: int) -> np.ndarray:
    """ufunc over arr[a[k] : b[k]+1] along `axis`, for every pixel k (-1: no cell; those results
    are discarded by the caller).

    Pixels come in order, so the ranges only overlap where two pixels share the cell on their
    border: pixel k is the segment from a[k] up to the next pixel's first cell, plus its last
    cell b[k] when the next pixel starts there too."""
    n = arr.shape[axis]
    out = np.full(_shape_with(arr.shape, axis, len(a)), fill, dtype=np.result_type(arr, type(fill)))
    used = np.flatnonzero(a >= 0)        # the pixels over the map: one run (the map is one piece)
    if not used.size:
        return out
    starts, ends = a[used], b[used]
    segments = ufunc.reduceat(arr, starts, axis=axis)
    nxt = np.append(starts[1:], n)
    # The last cell is the next pixel's first. (When both pixels start at the same cell, reduceat
    # already returned just that cell.)
    shared = (ends >= nxt) & (nxt > starts)
    if shared.any():
        extra = np.take(arr, np.minimum(ends, n - 1), axis=axis)
        mask = _expand(shared, arr.ndim, axis)
        segments = np.where(mask, ufunc(segments, extra), segments)
    # Rare, with uneven cells: the next pixel shows only the cell under its centre and skips a
    # narrow cell, which the segment would wrongly include. Those pixels are done one by one.
    for k in np.flatnonzero(nxt > ends + 1):
        part = np.take(arr, np.arange(starts[k], ends[k] + 1), axis=axis)
        idx = [slice(None)] * arr.ndim
        idx[axis] = k
        segments[tuple(idx)] = ufunc.reduce(part, axis=axis)
    idx = [slice(None)] * arr.ndim
    idx[axis] = used
    out[tuple(idx)] = segments
    return out


def _shape_with(shape, axis, size):
    s = list(shape)
    s[axis] = size
    return tuple(s)


def _expand(v: np.ndarray, ndim: int, axis: int) -> np.ndarray:
    s = [1] * ndim
    s[axis] = len(v)
    return v.reshape(s)


def _reduce2d(arr, ufunc, fill, xa, xb, ya, yb) -> np.ndarray:
    cols = _reduce1d(arr, ufunc, fill, xa, xb, axis=1)
    return _reduce1d(cols, ufunc, fill, ya, yb, axis=0)


def curve_minmax(x: np.ndarray, ys: Sequence[np.ndarray], px_x_edges: Sequence[float],
                 pass_through: float = 2.0) -> Tuple[List[Tuple[np.ndarray, np.ndarray]], bool]:
    """Curves reduced to the pixel columns of a plot area (W+1 increasing x edges).

    Returns one (x, y) per curve and whether anything was reduced. Each pixel column with more
    than one point keeps its smallest and largest value (drawn at the column's centre), so spikes
    stay; a column with only missing points breaks the line, as the gap does. When a curve has at
    most `pass_through` points per column in view, its stored points in view (and one beyond each
    side) are returned unchanged. `x` must be sorted (increasing or decreasing).
    """
    x = np.asarray(x, dtype=float)
    pxe = np.asarray(px_x_edges, dtype=float)
    w = len(pxe) - 1
    if x.size > 1 and not (np.all(np.diff(x) >= 0) or np.all(np.diff(x) <= 0)):
        return [(x, np.asarray(y, dtype=float)) for y in ys], False     # unsorted x: drawn as stored
    flip = x.size > 1 and x[0] > x[-1]
    xs = x[::-1] if flip else x
    i0 = max(int(np.searchsorted(xs, pxe[0], side="left")) - 1, 0)
    i1 = min(int(np.searchsorted(xs, pxe[-1], side="right")) + 1, xs.size)
    out, reduced = [], False
    if i1 - i0 <= pass_through * w:
        for y in ys:
            yv = np.asarray(y, dtype=float)
            yv = yv[::-1] if flip else yv
            out.append((xs[i0:i1], yv[i0:i1]))
        return out, False
    xv = xs[i0:i1]
    col = np.clip(np.searchsorted(pxe, xv, side="right") - 1, -1, w)
    starts = np.flatnonzero(np.r_[True, col[1:] != col[:-1]])
    ids = col[starts]
    centres = np.where((ids >= 0) & (ids < w), (pxe[np.clip(ids, 0, w - 1)] + pxe[np.clip(ids + 1, 0, w)]) / 2,
                       xv[starts])                     # the points just outside keep their own x
    xx = np.repeat(centres, 2)
    # all curves at once (one row each): one reduceat instead of one per curve
    yv = np.stack([np.asarray(y, dtype=float) for y in ys])
    yv = (yv[:, ::-1] if flip else yv)[:, i0:i1]
    lo = np.fmin.reduceat(yv, starts, axis=1)
    hi = np.fmax.reduceat(yv, starts, axis=1)
    yy = np.empty((len(ys), 2 * len(starts)))
    yy[:, 0::2], yy[:, 1::2] = lo, hi
    out = [(xx, row) for row in yy]
    return out, len(out) > 0


def in_view(x: np.ndarray, lo: float, hi: float) -> slice:
    """The stretch of a sorted x (increasing or decreasing, no missing points) between lo and hi."""
    x = np.asarray(x, dtype=float)
    if x.size > 1 and x[0] > x[-1]:                     # decreasing: count from the end
        a = x.size - int(np.searchsorted(x[::-1], hi, side="right"))
        b = x.size - int(np.searchsorted(x[::-1], lo, side="left"))
        return slice(a, b)
    return slice(int(np.searchsorted(x, lo, side="left")), int(np.searchsorted(x, hi, side="right")))


def occupied_points(x: np.ndarray, ys: Sequence[np.ndarray], xlim: Sequence[float], ylim: Sequence[float],
                    width: int, height: int, x_log: bool = False, y_log: bool = False) -> List[np.ndarray]:
    """The stored points to draw as dots on curves: for each pixel of a width × height picture of
    xlim × ylim that holds at least one stored point of a curve, the first of them (in stored order).

    Returns, per curve of `ys` (all on `x`), the indices of its dots, increasing. Dots in one pixel
    would land on each other, so this looks the same as a dot on every point, and every dot is a
    real stored point (a spike of one point keeps its dot). Pixel column 0 starts at xlim[0], row 0
    at ylim[0]; on a log axis the pixels are even in log10. Points outside the picture, missing
    (NaN) or not positive on a log axis have no pixel. For long sorted curves, pass only the
    stretch in view (`in_view`)."""
    x = np.asarray(x, dtype=float)

    def pixels(v: np.ndarray, lim: Sequence[float], size: int, log: bool) -> np.ndarray:
        if log:
            with np.errstate(divide="ignore", invalid="ignore"):
                v, lim = np.log10(np.where(v > 0, v, np.nan)), np.log10(np.asarray(lim, dtype=float))
        return (v - lim[0]) * (size / (lim[1] - lim[0]))

    col = pixels(x, xlim, width, x_log)
    in_columns = (col >= 0) & (col < width)                       # NaN: never
    col = np.where(in_columns, col, 0).astype(np.int64) * height
    # Per pixel, the first point's position; one table for all curves, emptied after each curve
    # (only where it was written), so many short curves cost no more than one long one.
    empty = np.iinfo(np.int64).max
    firsts = np.full(width * height, empty, dtype=np.int64)
    out = []
    for y in ys:
        row = pixels(np.asarray(y, dtype=float), ylim, height, y_log)
        inside = np.flatnonzero(in_columns & (row >= 0) & (row < height))
        pixel = col[inside] + row[inside].astype(np.int64)
        order = np.arange(inside.size)
        np.minimum.at(firsts, pixel, order)
        out.append(inside[firsts[pixel] == order])                # each point that is first in its pixel
        firsts[pixel] = empty
    return out


def nearest_point(x: np.ndarray, ys: Sequence[np.ndarray], to_px, click: Tuple[float, float],
                  max_px: float = 12.0) -> Optional[Tuple[int, int]]:
    """The stored point nearest to a click, in screen pixels: (curve, index), or None when no
    point is within `max_px`. `to_px(x, y)` maps data to pixels (arrays in, (px, py) out)."""
    x = np.asarray(x, dtype=float)
    best, best_d = None, max_px ** 2
    for k, y in enumerate(ys):
        px, py = to_px(x, np.asarray(y, dtype=float))
        d = (px - click[0]) ** 2 + (py - click[1]) ** 2
        d = np.where(np.isfinite(d), d, np.inf)
        i = int(np.argmin(d))
        if d[i] < best_d:
            best, best_d = (k, i), float(d[i])
    return best


def thin_in_order(x: np.ndarray, y: np.ndarray, n_out: int) -> Tuple[np.ndarray, np.ndarray]:
    """A curve whose x isn't sorted (e.g. one value against another), cut to about `n_out` points
    in stored order: each block of consecutive points keeps its lowest and highest y, in the order
    they were stored. For drawing only; picks read the full data."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    n = y.size
    block = max(1, -(-2 * n // max(n_out, 2)))         # ceil(n / (n_out / 2))
    if block == 1:
        return x, y
    pad = (-n) % block
    yp = np.concatenate([y, np.full(pad, np.nan)]).reshape(-1, block)
    ok = np.isfinite(yp).any(axis=1)
    lo = np.where(ok, np.nanargmin(np.where(np.isfinite(yp), yp, np.inf), axis=1), 0)
    hi = np.where(ok, np.nanargmax(np.where(np.isfinite(yp), yp, -np.inf), axis=1), 0)
    first, second = np.minimum(lo, hi), np.maximum(lo, hi)
    starts = np.arange(yp.shape[0]) * block
    idx = np.stack([starts + first, starts + second], axis=1).ravel()
    idx = idx[np.repeat(ok, 2)]
    return x[idx], y[idx]


class CurvePyramid:
    """Curves that share one sorted x, with the min and max of blocks of 2, 4, 8, ... points made
    once, so reducing a view to pixel columns reads about two blocks per column instead of every
    point (curve_minmax on 1000 curves of 10 000 points: ~50 ms; from the pyramid: a few ms).

    `x` increasing (n,), `ys` (curves, n). Blocks never mix points of different columns by more
    than a block, and a block is at most half a pixel column wide, so peaks stay in their column
    or the next (as with MapPyramid); zoomed in, the stored points are used as they are.

    Level i holds blocks of 2^(i+1) points: block b is points b·2^(i+1) … (b+1)·2^(i+1) − 1 (the
    last one may be shorter). Only the blocks' min and max are kept; their x range comes from `x`
    when a view needs it, for the blocks near the view only."""

    def __init__(self, x: np.ndarray, ys: np.ndarray, smallest: int = 256):
        x = np.asarray(x, dtype=float)
        y = np.atleast_2d(np.asarray(ys, dtype=float))
        self.x, self.y = x, y
        self.smallest = smallest
        self.lazy = False
        self.levels: List[Tuple[Any, Any]] = []                      # (lo, hi): (curves, blocks) each
        lo, hi = y, y
        while lo.shape[1] > smallest:
            lo, hi = _pair(lo, np.fmin), _pair(hi, np.fmax)
            self.levels.append((lo, hi))

    @classmethod
    def from_levels(cls, x: np.ndarray, ys: Any, levels: Sequence[Tuple[Any, Any]]) -> "CurvePyramid":
        """A pyramid read when needed: `ys` (curves × points) and every level's lo and hi give
        `[:, i0:i1]` as numpy arrays (e.g. HDF5 datasets), as made by `curve_levels`. A view reads
        about four blocks per pixel column, or the points in view when zoomed in."""
        self = cls.__new__(cls)
        self.x, self.y, self.levels = np.asarray(x, dtype=float), ys, list(levels)
        self.lazy = True
        return self

    def extend(self, x_new: Sequence[float], ys_new: Any) -> None:
        """Points added after the last of every curve (a file being measured, 20.6): `x_new`
        (k,) continuing to increase, `ys_new` (curves, k). Only each level's last block and the
        new ones are made: the cost follows the new points. The same pyramid as one made from
        all the points (ReduceError: one read from a file can't grow; make it again)."""
        xn = np.asarray(x_new, dtype=float)
        yn = np.asarray(ys_new, dtype=float).reshape(self.y.shape[0], -1)
        if self.lazy:
            raise ReduceError("a pyramid read from a file can't grow; make it again")
        if yn.shape[1] != xn.size:
            raise ReduceError(f"{xn.size} new x need {xn.size} new points per curve, not {yn.shape[1]}")
        if not xn.size:
            return
        if (self.x.size and not xn[0] > self.x[-1]) or np.any(np.diff(xn) <= 0):
            raise ReduceError("the points added must continue the increasing x")
        n0 = self.x.size
        self.x = grown(self.x, n0, xn)
        self.y = grown(self.y, n0, yn, axis=1)
        levels: List[Tuple[Any, Any]] = []
        for i, (lo, hi) in enumerate(self.levels):
            b0 = n0 // 2 ** (i + 1)                      # the first block to make again
            src_lo, src_hi = (self.y, self.y) if i == 0 else levels[i - 1]
            lo = grown(lo, b0, _pair(src_lo[:, 2 * b0:], np.fmin), axis=1)
            hi = grown(hi, b0, _pair(src_hi[:, 2 * b0:], np.fmax), axis=1)
            levels.append((lo, hi))
        while (levels[-1][0] if levels else self.y).shape[1] > self.smallest:
            lo, hi = levels[-1] if levels else (self.y, self.y)
            levels.append((_pair(lo, np.fmin), _pair(hi, np.fmax)))
        self.levels = levels

    def _level(self, pxe: np.ndarray) -> Optional[int]:
        """The coarsest level with at least two blocks per pixel column in view (None: zoomed in so
        far that the stored points are drawn)."""
        w = len(pxe) - 1
        visible = int(np.searchsorted(self.x, pxe[-1], side="right") - np.searchsorted(self.x, pxe[0], side="left"))
        level = None
        for i in range(len(self.levels)):
            if visible / 2 ** (i + 1) >= 2 * w:
                level = i
        return level

    def _blocks(self, pxe: np.ndarray, level: int, rows: Optional[Sequence[int]] = None):
        """The blocks of a level in view, grouped by pixel column: (column of each group, its
        middle x, min, max) — min and max (curves, groups)."""
        w = len(pxe) - 1
        n, step = self.x.size, 2 ** (level + 1)
        lo, hi = self.levels[level]
        nb = lo.shape[1]
        # Only blocks near the view: those before p0 // step end before the view, those after
        # p1 // step start after it (two blocks' margin, as the middle of a block decides).
        p0 = int(np.searchsorted(self.x, pxe[0], side="left"))
        p1 = int(np.searchsorted(self.x, pxe[-1], side="right"))
        b0, b1 = max(p0 // step - 2, 0), min(p1 // step + 3, nb)
        b = np.arange(b0, b1)
        mid = (self.x[b * step] + self.x[np.minimum((b + 1) * step, n) - 1]) / 2   # a block belongs to its middle's column
        i0 = max(int(np.searchsorted(mid, pxe[0], side="left")) - 1, 0)
        i1 = min(int(np.searchsorted(mid, pxe[-1], side="right")) + 1, mid.size)
        mid = mid[i0:i1]
        lo_v, hi_v = np.asarray(lo[:, b0 + i0:b0 + i1], dtype=float), np.asarray(hi[:, b0 + i0:b0 + i1], dtype=float)
        if rows is not None:
            lo_v, hi_v = lo_v[list(rows)], hi_v[list(rows)]
        col = np.clip(np.searchsorted(pxe, mid, side="right") - 1, -1, w)
        starts = np.flatnonzero(np.r_[True, col[1:] != col[:-1]])
        return col[starts], mid[starts], np.fmin.reduceat(lo_v, starts, axis=1), np.fmax.reduceat(hi_v, starts, axis=1)

    def spans(self, px_x_edges: Sequence[float]) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        """For each curve and pixel column: its lowest and highest value there, (curves, columns)
        each (NaN where it has none); None when zoomed in so far that the stored points should be
        drawn instead (see minmax)."""
        pxe = np.asarray(px_x_edges, dtype=float)
        w = len(pxe) - 1
        level = self._level(pxe)
        if level is None:
            return None
        cols, _, lo_c, hi_c = self._blocks(pxe, level)
        lo = np.full((lo_c.shape[0], w), np.nan)
        hi = np.full((lo_c.shape[0], w), np.nan)
        inside = (cols >= 0) & (cols < w)
        lo[:, cols[inside]], hi[:, cols[inside]] = lo_c[:, inside], hi_c[:, inside]
        return lo, hi

    def minmax(self, px_x_edges: Sequence[float], rows: Optional[Sequence[int]] = None
               ) -> Tuple[List[Tuple[np.ndarray, np.ndarray]], bool]:
        """As curve_minmax(x, ys, px_x_edges) (of the curves `rows`, default all), from the
        coarsest level with at least two blocks per pixel column in view."""
        pxe = np.asarray(px_x_edges, dtype=float)
        w = len(pxe) - 1
        level = self._level(pxe)
        if level is None:                                # the points in view (and one beyond each side)
            i0 = max(int(np.searchsorted(self.x, pxe[0], side="left")) - 1, 0)
            i1 = min(int(np.searchsorted(self.x, pxe[-1], side="right")) + 1, self.x.size)
            part = np.asarray(self.y[:, i0:i1], dtype=float)
            part = part if rows is None else part[list(rows)]
            return curve_minmax(self.x[i0:i1], list(part), pxe)
        ids, mid, lo_c, hi_c = self._blocks(pxe, level, rows)
        centres = np.where((ids >= 0) & (ids < w), (pxe[np.clip(ids, 0, w - 1)] + pxe[np.clip(ids + 1, 0, w)]) / 2, mid)
        xx = np.repeat(centres, 2)
        yy = np.empty((lo_c.shape[0], 2 * len(ids)))
        yy[:, 0::2], yy[:, 1::2] = lo_c, hi_c
        return [(xx, row) for row in yy], True


def _pair(a: np.ndarray, ufunc) -> np.ndarray:
    """Neighbouring points (columns) combined two by two with `ufunc`; an odd last one stays alone."""
    n = a.shape[1] // 2 * 2
    return np.concatenate([ufunc(a[:, :n:2], a[:, 1:n:2]), a[:, n:]], axis=1)


def curve_levels(read_points: Callable[[int, int], np.ndarray], n: int,
                 store: Callable[[int, int, np.ndarray, np.ndarray], None],
                 load: Callable[[int, int, int], Tuple[np.ndarray, np.ndarray]],
                 curves: int, budget: int, smallest: int = 256,
                 progress: Optional[Callable[[float], None]] = None) -> int:
    """Make the levels of a CurvePyramid without holding the curves: stretches of points are
    read one at a time, each made into its part of as many levels as fit.

    `read_points(i0, i1)`: points i0 … i1-1 of every curve, (curves, i1 − i0), as drawn.
    `store(level, b0, lo, hi)`: keep these blocks of a level, from block b0.
    `load(level, b0, b1)`: blocks of a level stored before, (lo, hi): the next levels are made
    from it when the first stretches couldn't hold them all.
    `budget`: bytes a stretch and its work may take; `progress(fraction)` after each stretch of
    the curves (it may raise to stop). Returns the number of levels made."""
    sizes = [n]
    while sizes[-1] > smallest:
        sizes.append((sizes[-1] + 1) // 2)
    top = len(sizes) - 1                                 # levels 0 … top-1
    done = 0                                             # levels made: the next is made from level done-1
    while done < top:
        size = sizes[done]
        per_point = max(curves, 1) * 40
        most = max(int(np.log2(max(budget // per_point, 1))), 0)
        if most < 1:
            raise ReduceError(f"two points of {curves} curves don't fit in the memory available; "
                              "free some memory or set a larger maximum in Settings")
        last = min(done + most, top)
        span = 2 ** (last - done)
        for p0 in range(0, size, span):
            p1 = min(p0 + span, size)
            if done == 0:
                lo = hi = np.atleast_2d(np.asarray(read_points(p0, p1), dtype=float))
            else:
                lo, hi = load(done - 1, p0, p1)
            for k in range(done, last):
                lo, hi = _pair(lo, np.fmin), _pair(hi, np.fmax)
                store(k, p0 >> (k - done + 1), lo, hi)
            if done == 0 and progress is not None:
                progress(p1 / size)
        done = last
    return top
