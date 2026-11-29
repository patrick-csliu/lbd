"""lbd.plot.reduce: what large maps and curves look like on a screen with fewer pixels than data.

The traps are the ones the plot-engine comparison used: a single hot cell, a checkerboard, uneven
cells, a one-point spike, a gap. A slow brute-force reduction checks the fast one.
"""

import numpy as np
import pytest

from lbd.plot.reduce import (STATS, CurvePyramid, MapPyramid, ReduceError, cell_edges, grown, curve_levels, curve_minmax, in_view, map_levels,
                              nearest_point)


def pixels(lo, hi, n):
    return np.linspace(lo, hi, n + 1)


def noisy_map(n, seed=0):
    return np.random.default_rng(seed).uniform(-0.5, 0.5, (n, n))


# ---- maps ---------------------------------------------------------------------------------------


def test_a_single_hot_cell_survives_max_at_the_full_view():
    z = noisy_map(1001)
    z[700, 300] = 10                                     # row = y index, column = x index
    e = cell_edges(np.arange(1001.0))
    pyr = MapPyramid(z, e, e)
    r = pyr.raster(pixels(e[0], e[-1], 200), pixels(e[0], e[-1], 150), "max")
    assert r.reduced and r.level >= 1
    assert np.nanmax(r.image) == 10
    j, i = np.unravel_index(np.nanargmax(r.image), r.image.shape)
    assert abs(i - 300 / 1001 * 200) <= 1.5 and abs(j - 700 / 1001 * 150) <= 1.5
    assert "highest of" in r.note()
    # The mean is a different question ("what does it look like overall"): the cell is diluted.
    assert np.nanmax(pyr.raster(pixels(e[0], e[-1], 200), pixels(e[0], e[-1], 150), "mean").image) < 2


def test_a_checkerboard_makes_no_pattern_that_is_not_in_the_data():
    z = np.zeros((512, 512))
    z[100:132, 100:132] = np.where((np.add.outer(np.arange(32), np.arange(32)) % 2) == 1, 5.0, -15.0)
    e = cell_edges(np.arange(512.0))
    pyr = MapPyramid(z, e, e)
    view = (pixels(e[0], e[-1], 64), pixels(e[0], e[-1], 64))       # 8 cells per pixel
    inside = (slice(13, 16), slice(13, 16))                         # pixels fully over the board
    assert np.all(pyr.raster(*view, "max").image[inside] == 5)
    assert np.all(pyr.raster(*view, "min").image[inside] == -15)
    assert np.allclose(pyr.raster(*view, "mean").image[inside], -5)


def test_uneven_cells_keep_their_widths():
    x = np.array([1.0, 2, 4, 8, 16])
    y = np.array([10.0, 20, 30, 40])
    z = np.arange(5.0)[None, :] + 5 * np.arange(4.0)[:, None]
    xe, ye = cell_edges(x), cell_edges(y)                           # 0.5 1.5 3 6 12 20
    pyr = MapPyramid(z, xe, ye)
    px, py = pixels(0.5, 20, 390), pixels(5, 45, 400)
    r = pyr.raster(px, py, "max")
    assert not r.reduced and r.note() == "every cell shown"
    centres_x, centres_y = (px[:-1] + px[1:]) / 2, (py[:-1] + py[1:]) / 2
    col = np.searchsorted(xe, centres_x, side="right") - 1
    row = np.searchsorted(ye, centres_y, side="right") - 1
    assert np.array_equal(r.image, z[row][:, col])                  # each pixel: the cell under it
    assert r.image[np.searchsorted(centres_y, 30), np.searchsorted(centres_x, 10)] == 13


def test_zoomed_in_every_pixel_shows_the_exact_cell():
    z = noisy_map(300, seed=4)
    e = cell_edges(np.linspace(-1, 1, 300))
    pyr = MapPyramid(z, e, e)
    px, py = pixels(e[100], e[110], 500), pixels(e[50], e[53], 400)
    r = pyr.raster(px, py, "mean")
    cx = np.searchsorted(e, (px[:-1] + px[1:]) / 2, side="right") - 1
    cy = np.searchsorted(e, (py[:-1] + py[1:]) / 2, side="right") - 1
    assert r.level == 0 and np.array_equal(r.image, z[cy][:, cx])


def test_decreasing_axes_give_the_same_picture():
    z = noisy_map(200, seed=2)
    e = cell_edges(np.arange(200.0))
    up = MapPyramid(z, e, e).raster(pixels(0, 150, 40), pixels(20, 199, 30), "max").image
    down = MapPyramid(z[::-1, ::-1], e[::-1], e[::-1]).raster(pixels(0, 150, 40), pixels(20, 199, 30), "max").image
    assert np.array_equal(up, down)


def test_outside_the_map_is_empty():
    e = cell_edges(np.arange(10.0))
    r = MapPyramid(noisy_map(10), e, e).raster(pixels(100, 200, 5), pixels(0, 9, 5), "max")
    assert np.all(np.isnan(r.image))


def test_an_unsorted_axis_is_refused_with_a_reason():
    with pytest.raises(ReduceError, match="not sorted"):
        MapPyramid(np.zeros((2, 3)), np.array([0.0, 2, 1, 3]), np.array([0.0, 1, 2]))


def _brute(z, xe, ye, px, py, stat, level):
    """The pyramid's rule written out with loops: blocks of 2**level cells; a pixel narrower than
    the block under its centre shows that block (none when its centre is off the map), a wider one
    every block it overlaps."""
    s = 2 ** level
    ny, nx = z.shape
    bx = xe[np.minimum(np.arange(-(-nx // s) + 1) * s, nx)]
    by = ye[np.minimum(np.arange(-(-ny // s) + 1) * s, ny)]

    def blocks(be, lo, hi):
        c = (lo + hi) / 2
        k = np.searchsorted(be, c, side="right") - 1
        kc = min(max(k, 0), len(be) - 2)
        if hi - lo < be[kc + 1] - be[kc]:
            return [k] if 0 <= k < len(be) - 1 else []
        return [k for k in range(len(be) - 1) if be[k] < hi and be[k + 1] > lo]

    out = np.full((len(py) - 1, len(px) - 1), np.nan)
    for j in range(len(py) - 1):
        for i in range(len(px) - 1):
            vals = [z[b * s:(b + 1) * s, a * s:(a + 1) * s].ravel()
                    for b in blocks(by, py[j], py[j + 1]) for a in blocks(bx, px[i], px[i + 1])]
            v = np.concatenate(vals) if vals else np.array([])
            v = v[np.isfinite(v)]
            if v.size:
                out[j, i] = {"max": v.max, "min": v.min, "mean": v.mean}[stat]()
    return out


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("stat", ["max", "min", "mean"])
def test_the_fast_reduction_equals_brute_force(seed, stat):
    rng = np.random.default_rng(seed)
    ny, nx = rng.integers(70, 160, 2)
    z = rng.normal(size=(ny, nx))
    z[rng.random(z.shape) < 0.1] = np.nan                # missing cells are left out
    xe = np.cumsum(rng.uniform(0.2, 3, nx + 1))          # uneven cells
    ye = np.cumsum(rng.uniform(0.2, 3, ny + 1))
    pyr = MapPyramid(z, xe, ye, smallest=8)
    for _ in range(4):
        x0, x1 = np.sort(rng.uniform(xe[0] - 5, xe[-1] + 5, 2))
        y0, y1 = np.sort(rng.uniform(ye[0] - 5, ye[-1] + 5, 2))
        px, py = pixels(x0, x1, int(rng.integers(5, 40))), pixels(y0, y1, int(rng.integers(5, 40)))
        r = pyr.raster(px, py, stat)
        expected = _brute(z, xe, ye, px, py, stat, r.level)
        # max and min are exact at every level (float64, plan 23 F-201); a mean is added up in
        # another order: equal up to rounding.
        exact = stat != "mean"
        assert np.allclose(r.image, expected, equal_nan=True, rtol=0 if exact else 1e-6, atol=0 if exact else 1e-6)


# ---- curves -------------------------------------------------------------------------------------


def accuracy_curve():
    n = 1_000_000
    x = np.arange(n) / (n - 1)
    y = np.sin(2 * np.pi * 3 * x) + 0.02 * (np.random.default_rng(1).random(n) - 0.5)
    y[731234] = 5
    y[200000:200003] = -3
    y[500000:500100] = np.nan
    return x, y


def test_a_one_point_spike_and_a_short_dip_survive():
    x, y = accuracy_curve()
    [(xr, yr)], reduced = curve_minmax(x, [y], pixels(0, 1, 900))
    assert reduced and len(yr) <= 2 * 902
    assert np.nanmax(yr) == 5 and np.nanmin(yr) == -3
    assert abs(xr[np.nanargmax(yr)] - x[731234]) < 1 / 900          # in the right pixel column


def test_zoomed_in_the_stored_points_are_drawn_unchanged():
    x, y = accuracy_curve()
    lo, hi = x[500000 - 300], x[500100 + 300]
    [(xr, yr)], reduced = curve_minmax(x, [y], pixels(lo, hi, 900))
    assert not reduced
    assert np.array_equal(xr, x[500000 - 301:500100 + 302])
    assert np.isnan(yr).sum() == 100                                # the gap is still a gap


def test_a_column_of_missing_points_breaks_the_line():
    x = np.arange(10000.0)
    y = np.ones(10000)
    y[5000:5600] = np.nan
    [(xr, yr)], _ = curve_minmax(x, [y], pixels(0, 9999, 100))
    assert np.isnan(yr).any()


def test_many_curves_share_the_columns():
    x = np.linspace(4, 6, 10000)
    ys = [np.sin(x * k) for k in range(50)]
    ys[37][7000] = 3
    out, reduced = curve_minmax(x, ys, pixels(4, 6, 300))
    assert reduced and len(out) == 50
    assert np.nanmax(out[37][1]) == 3 and all(np.nanmax(o[1]) <= 1 for k, o in enumerate(out) if k != 37)


def test_decreasing_x_is_reduced_too():
    x = np.linspace(1, 0, 100000)
    y = np.zeros(100000)
    y[123] = 7
    [(xr, yr)], reduced = curve_minmax(x, [y], pixels(0, 1, 200))
    assert reduced and np.nanmax(yr) == 7 and np.all(np.diff(xr) >= 0)


def test_the_nearest_point_is_found_in_pixels():
    x = np.linspace(0, 10, 11)
    ys = [np.zeros(11), np.ones(11)]
    to_px = lambda xx, yy: (xx * 10, 100 - yy * 50)                 # noqa: E731 (a tiny mapping)
    assert nearest_point(x, ys, to_px, (31, 52)) == (1, 3)
    assert nearest_point(x, ys, to_px, (31, 99)) == (0, 3)
    assert nearest_point(x, ys, to_px, (500, 500)) is None


def test_an_unsorted_curve_is_thinned_in_stored_order_keeping_extremes():
    from lbd.plot.reduce import thin_in_order

    t = np.linspace(0, 40 * np.pi, 1_000_000)
    x, y = np.cos(t), np.sin(t) * np.linspace(0, 1, t.size)           # a spiral: x goes back and forth
    y[777_777] = 3
    xs, ys = thin_in_order(x, y, 2000)
    assert len(ys) <= 2002 and np.max(ys) == 3                       # the spike stays
    assert np.min(ys) == np.min(y)
    small_x, small_y = thin_in_order(x[:500], y[:500], 2000)
    assert np.array_equal(small_y, y[:500])                          # few points: unchanged


def test_the_curve_pyramid_keeps_spikes_and_matches_the_direct_reduction():
    from lbd.plot.reduce import CurvePyramid

    rng = np.random.default_rng(5)
    x = np.linspace(0, 1, 100_000)
    ys = rng.normal(size=(20, x.size))
    ys[7, 61_234] = 50
    ys[3, 20_000:20_050] = np.nan
    pyr = CurvePyramid(x, ys)
    for lo, hi, w in ((0, 1, 300), (0.6, 0.65, 400), (0.1, 0.9, 800)):
        px = pixels(lo, hi, w)
        fast, reduced = pyr.minmax(px)
        slow, _ = curve_minmax(x, list(ys), px)
        assert reduced
        # same overall extremes per curve (no point lost), and the spike in the same or next column
        for (fx, fy), (sx, sy) in zip(fast, slow):
            assert np.nanmax(fy) == np.nanmax(sy) and np.nanmin(fy) == np.nanmin(sy)
        if lo <= x[61_234] <= hi:
            col = lambda xs, ys_: np.searchsorted(px, xs[np.nanargmax(ys_)]) - 1   # noqa: E731
            assert abs(col(*fast[7]) - col(*slow[7])) <= 1
    zoomed, reduced = pyr.minmax(pixels(0.61233, 0.61236, 500))   # few points: stored points
    assert not reduced and np.nanmax(zoomed[7][1]) == 50


def strip_built(z, xe, ye, budget, smallest=64):
    """A pyramid made by map_levels from strips of rows (as for a map bigger than memory), its
    levels kept in a dict instead of on disk; and the strips read."""
    kept, reads = {}, []

    def read_rows(r0, r1):
        reads.append((r0, r1))
        return z[r0:r1]

    def store(k, r0, *arrays):
        if k not in kept:
            n = int(np.ceil(z.shape[0] / 2 ** k)), int(np.ceil(z.shape[1] / 2 ** k))
            kept[k] = [np.zeros(n, a.dtype) for a in arrays]
        for whole, part in zip(kept[k], arrays):
            whole[r0:r0 + part.shape[0]] = part

    def load(k, r0, r1):
        return tuple(a[r0:r1] for a in kept[k])

    top = map_levels(read_rows, z.shape, store, load, budget, smallest=smallest)
    return MapPyramid.from_levels(z, xe, ye, [kept[k] for k in range(1, top + 1)]), reads


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("stat", ["max", "min", "mean"])
def test_a_pyramid_built_strip_by_strip_equals_one_built_whole(seed, stat):
    """Strips of 4 rows (two levels each, then more passes from the stored level) make the same
    pyramid, at every level, as the whole map does."""
    rng = np.random.default_rng(seed)
    ny, nx = rng.integers(70, 160, 2)
    z = rng.normal(size=(ny, nx))
    z[rng.random(z.shape) < 0.1] = np.nan
    xe = np.cumsum(rng.uniform(0.2, 3, nx + 1))
    ye = np.cumsum(rng.uniform(0.2, 3, ny + 1))
    whole = MapPyramid(z, xe, ye, smallest=8)
    parts, reads = strip_built(z, xe, ye, budget=int(nx) * 40 * 4, smallest=8)
    assert len(parts.levels) == len(whole.levels) and max(r1 - r0 for r0, r1 in reads) == 4
    assert sorted(reads) == [(r, min(r + 4, ny)) for r in range(0, ny, 4)]      # each row read once
    levels = set()
    views = [(pixels(xe[0], xe[-1], 5), pixels(ye[0], ye[-1], 4))]          # all of it, few pixels
    for _ in range(6):
        x0, x1 = np.sort(rng.uniform(xe[0] - 5, xe[-1] + 5, 2))
        y0, y1 = np.sort(rng.uniform(ye[0] - 5, ye[-1] + 5, 2))
        views.append((pixels(x0, x1, int(rng.integers(3, 40))), pixels(y0, y1, int(rng.integers(3, 40)))))
    for px, py in views:
        a, b = whole.raster(px, py, stat), parts.raster(px, py, stat)
        levels.add(a.level)
        assert a.level == b.level
        np.testing.assert_allclose(b.image, a.image, rtol=1e-6, atol=1e-9, equal_nan=True)
    assert max(levels) >= 2                                   # coarse views were compared too


@pytest.mark.parametrize("stat", ["max", "mean"])
def test_a_strip_built_pyramid_of_a_decreasing_map_follows_the_rule(stat):
    """Decreasing axes: blocks are made in the file's order, so they start at the other end than
    MapPyramid's; still each pixel shows the blocks under it (brute force, on the map padded at
    its start so its blocks line up)."""
    rng = np.random.default_rng(7)
    ny, nx = 101, 133
    z = rng.normal(size=(ny, nx))
    xe, ye = np.cumsum(rng.uniform(0.2, 3, nx + 1))[::-1], np.cumsum(rng.uniform(0.2, 3, ny + 1))[::-1]
    parts, _ = strip_built(z, xe, ye, budget=nx * 40 * 4, smallest=8)
    views = [(pixels(xe[-1], xe[0], 5), pixels(ye[-1], ye[0], 4))]
    for _ in range(6):
        x0, x1 = np.sort(rng.uniform(xe[-1], xe[0], 2))
        y0, y1 = np.sort(rng.uniform(ye[-1], ye[0], 2))
        views.append((pixels(x0, x1, int(rng.integers(3, 30))), pixels(y0, y1, int(rng.integers(3, 30)))))
    levels = set()
    for px, py in views:
        r = parts.raster(px, py, stat)
        levels.add(r.level)
        s_ = 2 ** r.level
        padx, pady = -nx % s_, -ny % s_                 # in increasing order the last block is the short one
        zi = np.pad(z[::-1, ::-1], ((pady, 0), (padx, 0)), constant_values=np.nan)
        xi = np.r_[np.full(padx, xe[-1]), xe[::-1]]
        yi = np.r_[np.full(pady, ye[-1]), ye[::-1]]
        expected = _brute(zi, xi, yi, px, py, stat, r.level)
        np.testing.assert_allclose(r.image, expected, rtol=1e-6, atol=1e-6, equal_nan=True)
    assert max(levels) >= 2


@pytest.mark.parametrize("n", [5000, 4097, 777])
def test_a_curve_pyramid_built_stretch_by_stretch_equals_one_built_whole(n):
    """Stretches of 8 points (three levels each, then more passes from the stored level) make the
    same levels as the whole curves do, and the same pictures, zoomed out and in."""
    rng = np.random.default_rng(n)
    x = np.cumsum(rng.uniform(0.5, 2, n))
    ys = rng.normal(size=(3, n))
    ys[1, n // 3] = 40
    ys[2, 100:130] = np.nan
    whole = CurvePyramid(x, ys, smallest=16)
    kept, reads = {}, []

    def read_points(i0, i1):
        reads.append((i0, i1))
        return ys[:, i0:i1]

    def store(k, b0, lo, hi):
        if k not in kept:
            kept[k] = [np.zeros((3, whole.levels[k][0].shape[1])) for _ in range(2)]
        kept[k][0][:, b0:b0 + lo.shape[1]], kept[k][1][:, b0:b0 + hi.shape[1]] = lo, hi

    top = curve_levels(read_points, n, store, lambda k, b0, b1: (kept[k][0][:, b0:b1], kept[k][1][:, b0:b1]),
                       curves=3, budget=3 * 40 * 8, smallest=16)
    assert top == len(whole.levels) and max(i1 - i0 for i0, i1 in reads) == 8
    for k in range(top):
        np.testing.assert_array_equal(kept[k][0], whole.levels[k][0])
        np.testing.assert_array_equal(kept[k][1], whole.levels[k][1])
    parts = CurvePyramid.from_levels(x, ys, [tuple(kept[k]) for k in range(top)])
    for lo, hi, w in ((x[0], x[-1], 20), (x[n // 4], x[n // 2], 50), (x[200], x[230], 40)):
        pxe = np.linspace(lo, hi, w + 1)
        (a, ra), (b, rb) = whole.minmax(pxe), parts.minmax(pxe)
        assert ra == rb
        for (xa, ya), (xb, yb) in zip(a, b):
            np.testing.assert_array_equal(xa, xb)
            np.testing.assert_array_equal(ya, yb)
        assert parts.minmax(pxe, rows=[2])[0][0][1].tolist() == pytest.approx(b[2][1].tolist(), nan_ok=True)


# ---- dots on curves (16.39): one stored point per occupied pixel ----------------------------------


def _occupied_brute(x, y, xlim, ylim, w, h):
    """The first stored point of every occupied pixel, one point at a time."""
    seen, out = set(), []
    for i, (a, b) in enumerate(zip(x, y)):
        c, r = (a - xlim[0]) / (xlim[1] - xlim[0]) * w, (b - ylim[0]) / (ylim[1] - ylim[0]) * h
        if 0 <= c < w and 0 <= r < h and (int(c), int(r)) not in seen:
            seen.add((int(c), int(r)))
            out.append(i)
    return out


@pytest.mark.parametrize("seed", range(4))
def test_occupied_points_are_the_first_stored_point_of_every_occupied_pixel(seed):
    from lbd.plot.reduce import occupied_points

    rng = np.random.default_rng(seed)
    x = np.sort(rng.uniform(0, 1, 3000))
    y = np.cumsum(rng.normal(0, 0.05, x.size))
    y[rng.integers(0, x.size, 30)] = np.nan
    finite = y[np.isfinite(y)]
    mid = np.median(finite)                                           # views that cut the curve somewhere
    xlim = (rng.uniform(-0.2, 0.4), rng.uniform(0.6, 1.2))
    ylim = (rng.uniform(finite.min(), mid), rng.uniform(mid, finite.max()))
    w, h = int(rng.integers(5, 80)), int(rng.integers(5, 80))
    expected = _occupied_brute(x, y, xlim, ylim, w, h)
    other = y[::-1].copy()                                            # a second curve on the same x
    found = occupied_points(x, [y, other, y], xlim, ylim, w, h)
    assert expected and [f.tolist() for f in found] == [expected, _occupied_brute(x, other, xlim, ylim, w, h), expected]
    # only the stretch in view, increasing or decreasing: the same points
    part = in_view(x, *xlim)
    assert (part.start + occupied_points(x[part], [y[part]], xlim, ylim, w, h)[0]).tolist() == expected
    back = in_view(x[::-1], *xlim)
    assert x[::-1][back].min() == x[part].min() and x[::-1][back].max() == x[part].max()


def test_the_spike_and_dip_of_engine_test_1_have_dots():
    from lbd.plot.reduce import occupied_points

    x, y = accuracy_curve()
    y[200000:200003] = -3
    y[500000:500100] = np.nan
    [dots] = occupied_points(x, [y], (0, 1), (-3.5, 5.5), 900, 500)
    assert 731234 in dots and 200000 in dots                          # each the first point of its pixel
    assert not np.any((dots >= 500000) & (dots < 500100))             # none in the gap
    # one dot per occupied pixel: no two dots share a pixel, and every occupied pixel has one
    col = np.floor(x * 900).astype(int)
    row = np.floor((y + 3.5) / 9 * 500)
    ok = np.isfinite(row) & (col < 900)
    occupied = set(zip(col[ok], row[ok].astype(int)))
    assert len(set(zip(col[dots], row[dots].astype(int)))) == len(dots) == len(occupied)
    assert len(dots) < 5000                                           # not a million


def test_occupied_points_on_log_axes():
    from lbd.plot.reduce import occupied_points

    x = np.logspace(0, 4, 2000)
    y = np.logspace(-2, 2, 2000)
    y[600] = -1                                                       # not drawable on a log axis
    [dots] = occupied_points(x, [y], (10, 1000), (0.01, 100), 40, 40, x_log=True, y_log=True)
    # even in log10, the curve is a straight line through one pixel per column
    assert 600 not in dots
    assert len(dots) == 40 and np.all((x[dots] >= 10) & (x[dots] <= 1000))


def column_built(z, budget, smallest=64):
    """map_levels given columns too (20.8): the levels it stores, kept in a dict, and the strips read."""
    kept, reads = {}, []

    def read_cols(c0, c1):
        reads.append(("cols", c0, c1))
        return z[:, c0:c1]

    def read_rows(r0, r1):
        reads.append(("rows", r0, r1))
        return z[r0:r1]

    def store(k, start, *arrays, axis=0):
        if k not in kept:
            n = int(np.ceil(z.shape[0] / 2 ** k)), int(np.ceil(z.shape[1] / 2 ** k))
            kept[k] = [np.zeros(n, a.dtype) for a in arrays]
        for whole, part in zip(kept[k], arrays):
            if axis == 0:
                whole[start:start + part.shape[0]] = part
            else:
                whole[:, start:start + part.shape[1]] = part

    def load(k, a, b, axis=0):
        return tuple(x[a:b] if axis == 0 else x[:, a:b] for x in kept[k])

    top = map_levels(read_rows, z.shape, store, load, budget, smallest=smallest, read_cols=read_cols)
    return top, kept, reads


@pytest.mark.parametrize("shape", [(2, 300_001), (3, 40_000), (5, 1_000)])
def test_a_long_thin_map_is_read_in_strips_of_columns_with_the_same_pyramid(shape):
    """20.8: rows that are the long side: strips of columns, too long for two rows in the budget;
    every level equals the one made from the whole map."""
    rng = np.random.default_rng(shape[1])
    z = rng.normal(size=shape)
    z[rng.random(z.shape) < 0.05] = np.nan
    budget = shape[0] * 40 * 64                                     # two rows don't fit; 64 columns do
    top, kept, reads = column_built(z, budget)
    assert {r[0] for r in reads} == {"cols"} and max(c1 - c0 for _, c0, c1 in reads) <= 64
    whole = MapPyramid(z, np.arange(shape[1] + 1.0), np.arange(shape[0] + 1.0))
    assert top == len(whole.levels) - 1
    for k in range(1, top + 1):
        lv = whole.levels[k]
        vmax, vmin, vsum, count = kept[k]
        np.testing.assert_array_equal(vmax, lv.max)
        np.testing.assert_array_equal(vmin, lv.min)
        np.testing.assert_allclose(vsum, lv.sum, rtol=1e-12, atol=1e-9)
        np.testing.assert_array_equal(count, lv.count)


def test_ordinary_maps_are_still_read_in_strips_of_rows():
    z = np.random.default_rng(1).normal(size=(300, 200))
    _, _, reads = column_built(z, budget=200 * 40 * 8)
    assert {r[0] for r in reads} == {"rows"}


def test_a_map_too_long_both_ways_says_what_to_do():
    z = np.zeros((2, 100))
    with pytest.raises(ReduceError, match="two columns of 2 cells don't fit in the memory available"):
        column_built(z, budget=10)


# -- growing (a file being measured, 20.6) ----------------------------------------------------------

def test_grown_writes_in_place_once_it_has_room():
    a = grown(np.arange(3.0), 3, np.array([3.0, 4.0]))
    b = grown(a, 5, np.array([5.0]))
    np.testing.assert_array_equal(b, np.arange(6.0))
    assert np.shares_memory(a, b)                                   # no copy the second time
    c = grown(b, 2, np.array([9.0]))                                # from an earlier place: the rest goes
    np.testing.assert_array_equal(c, [0.0, 1.0, 9.0])
    m = grown(np.zeros((2, 3)), 3, np.ones((2, 2)), axis=1)         # along the last axis
    assert m.shape == (2, 5) and m[:, 3:].sum() == 4


@pytest.mark.parametrize("seed", range(3))
def test_curves_extended_in_pieces_equal_a_pyramid_of_all_the_points(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(5_000, 20_000))
    x = np.cumsum(rng.uniform(0.1, 1, n))
    y = rng.normal(size=(3, n))
    y[rng.random(y.shape) < 0.01] = np.nan
    first = int(rng.integers(1, 3000))
    pyr = CurvePyramid(x[:first], y[:, :first])
    cuts = np.sort(rng.integers(first, n, 6))
    for a, b in zip([first, *cuts], [*cuts, n]):
        pyr.extend(x[a:b], y[:, a:b])
    whole = CurvePyramid(x, y)
    np.testing.assert_array_equal(pyr.x, whole.x)
    np.testing.assert_array_equal(pyr.y, whole.y)
    assert len(pyr.levels) == len(whole.levels)
    for (lo, hi), (wlo, whi) in zip(pyr.levels, whole.levels):
        np.testing.assert_array_equal(lo, wlo)
        np.testing.assert_array_equal(hi, whi)
    pxe = np.linspace(x[0], x[-1], 301)
    (a, _), (b, _) = pyr.minmax(pxe), whole.minmax(pxe)
    for (xa, ya), (xb, yb) in zip(a, b):
        np.testing.assert_array_equal(xa, xb)
        np.testing.assert_array_equal(ya, yb)


def test_curves_extended_must_continue_their_x():
    pyr = CurvePyramid(np.arange(10.0), np.zeros((1, 10)))
    with pytest.raises(ReduceError, match="continue the increasing x"):
        pyr.extend([5.0], [[1.0]])


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("flip_x", [False, True])
def test_a_map_with_rows_appended_in_pieces_equals_a_pyramid_of_the_whole_map(seed, flip_x):
    rng = np.random.default_rng(seed)
    ny, nx = int(rng.integers(150, 400)), int(rng.integers(70, 200))
    z = rng.normal(size=(ny, nx))
    z[rng.random(z.shape) < 0.05] = np.nan
    xe = np.cumsum(rng.uniform(0.2, 3, nx + 1))
    if flip_x:
        xe = xe[::-1]
    ye = np.cumsum(rng.uniform(0.2, 3, ny + 1))
    first = int(rng.integers(1, 60))
    pyr = MapPyramid(z[:first], xe, ye[:first + 1], smallest=8)
    cuts = np.sort(rng.integers(first, ny, 5))
    for a, b in zip([first, *cuts], [*cuts, ny]):
        pyr.append_rows(z[a:b], ye[:b + 1])
    whole = MapPyramid(z, xe, ye, smallest=8)
    assert pyr.shape == whole.shape and len(pyr.levels) == len(whole.levels)
    for lv, wl in zip(pyr.levels, whole.levels):
        for name in ("max", "min", "sum", "count", "xe", "ye"):
            a, b = getattr(lv, name), getattr(wl, name)
            if b is None:
                assert a is None
            else:
                np.testing.assert_array_equal(a, b)
    for stat in STATS:
        px, py = pixels(min(xe), max(xe), 37), pixels(ye[0], ye[-1], 23)
        np.testing.assert_array_equal(pyr.raster(px, py, stat).image, whole.raster(px, py, stat).image)


def test_a_map_stored_upside_down_cant_grow():
    pyr = MapPyramid(np.zeros((3, 3)), np.arange(4.0), np.arange(4.0)[::-1])
    with pytest.raises(ReduceError, match="can't grow"):
        pyr.append_rows(np.zeros((1, 3)), np.arange(5.0)[::-1])


# ---- plan 23, F-201: max and min stay the stored numbers at every level ----------------------------

@pytest.mark.parametrize("make", [
    lambda rng: 5e9 + rng.normal(size=(513, 257)) * 2,             # on a large offset: float32 made it one colour
    lambda rng: rng.normal(size=(300, 200)),                       # plain numbers: float32 shows numbers not stored
    lambda rng: rng.choice([-1e300, 1e300, 1.0], size=(130, 70)),  # beyond float32: inf
])
def test_every_level_keeps_stored_maxima_and_minima(make):
    rng = np.random.default_rng(3)
    z = make(rng)
    z[17, 33] = z.max() + 1e-3 * abs(z.max())                      # a spike
    pyr = MapPyramid(z, np.arange(z.shape[1] + 1.0), np.arange(z.shape[0] + 1.0), smallest=8)
    stored = set(z.ravel().tolist())
    for level in pyr.levels[1:]:
        assert set(np.asarray(level.max).ravel().tolist()) <= stored
        assert set(np.asarray(level.min).ravel().tolist()) <= stored
    assert float(np.max(pyr.levels[-1].max)) == z.max() and float(np.min(pyr.levels[-1].min)) == z.min()


def test_a_strip_built_pyramid_keeps_stored_maxima_too():
    z = 5e9 + np.random.default_rng(4).normal(size=(200, 90))
    kept = {}

    def store(k, r0, vmax, vmin, vsum, count):
        kept.setdefault(k, []).append((vmax, vmin))

    def load(k, r0, r1):
        raise AssertionError("one pass is enough for this budget")

    map_levels(lambda r0, r1: z[r0:r1], z.shape, store, load, budget=1 << 30, smallest=8)
    stored = set(z.ravel().tolist())
    for parts in kept.values():
        for vmax, vmin in parts:
            assert set(vmax.ravel().tolist()) <= stored and set(vmin.ravel().tolist()) <= stored
