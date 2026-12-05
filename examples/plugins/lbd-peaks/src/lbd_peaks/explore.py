"""lbd-peaks in Explore: an operation (smoothing), an analysis (finding peaks) and a value form
(|value|²). Each runs in the plugin's own process on what Explore hands it, and hands numbers back;
LBD draws them and keeps the file as it is."""

import numpy as np
from scipy.signal import savgol_filter     # at the top: loaded with the plugin, not in its first call

from lbd.plugins import Analysis, Curve, Mark, Number, PluginError, log

from . import finding


# --8<-- [start:smooth]
def smooth(grid, *, window=11, order=2):
    """An operation: each trace smoothed with a Savitzky–Golay filter (a polynomial of `order`
    fitted to each `window` points). Missing values stay missing; the points between them are
    smoothed as if the gaps were bridged by straight lines."""
    if window % 2 == 0:
        raise PluginError(f"the window should be an odd number of points (3, 5, 7 …), not {window}")
    if order >= window:
        raise PluginError(f"the order ({order}) should be smaller than the window ({window} points)")
    if grid.a.shape[1] < window:
        raise PluginError(f"the traces have {grid.a.shape[1]} points, fewer than the window ({window}); "
                          "choose a smaller window")
    out = np.array(grid.a, dtype=float)
    index = np.arange(out.shape[1], dtype=float)
    for row in out:
        ok = np.isfinite(row)
        if ok.sum() < 2:
            continue                                          # nothing to smooth: left as it is
        bridged = np.interp(index, index[ok], row[ok])
        row[ok] = savgol_filter(bridged, window, order)[ok]
    return grid.with_values(out)
# --8<-- [end:smooth]


# --8<-- [start:find_peaks]
def find_peaks(grid, *, search_range=None, peaks=1, prominence=0.1, look_for="peaks", resamples=20, ctx=None):
    """An analysis (one call per trace): the `peaks` most prominent peaks (or dips) of the trace,
    each with its position, height and width at half height, without fitting. Their errors come
    from searching again with `resamples` sets of random noise of the trace's own noise level
    (`ctx.rng`: LBD records the seed, so the same seed gives the same errors). `grid` is an
    `lbd.plugins.Grid` with one trace, cut to `search_range` by LBD (`x-lbd-crop`); it returns an
    `lbd.plugins.Analysis`."""
    x, y = grid.x, grid.a[0]
    found = finding.find(x, y, prominence=prominence, look_for=look_for, count=peaks)
    errors = finding.spread(x, y, found, ctx.rng, resamples=resamples, prominence=prominence,
                            look_for=look_for, check=ctx.check_cancel)
    numbers, marks, curves, notes = [], [], [], []
    for k in range(1, peaks + 1):
        if k <= len(found):
            p, (dp, dh, dw) = found[k - 1], errors[k - 1]
            numbers += [Number(f"position_{k}", p.position, error=dp, unit=grid.xq.unit),
                        Number(f"height_{k}", p.height, error=dh, unit=grid.value.unit),
                        Number(f"width_{k}", p.width, error=dw, unit=grid.xq.unit)]
            marks.append(Mark(x=p.position, y=p.height, label=f"{look_for[:-1]} {k}"))
            curves.append(Curve([p.left, p.right], [p.level, p.level], label=f"width {k}"))
        else:
            numbers += [Number(f"{name}_{k}", float("nan"), unit=unit)
                        for name, unit in (("position", grid.xq.unit), ("height", grid.value.unit),
                                           ("width", grid.xq.unit))]
    if len(found) < peaks:
        notes.append(f"{len(found)} of {peaks} {look_for} found with a prominence of at least "
                     f"{prominence:g} of the trace's span")
    log.debug("trace %s: %d %s", grid.labels[0] if grid.labels else "", len(found), look_for)
    return Analysis(numbers=numbers, marks=marks, curves=curves, notes=notes)
# --8<-- [end:find_peaks]


# --8<-- [start:magnitude_squared]
def magnitude_squared(z, *, axis=0):
    """A value form: |z|² of complex numbers (each number on its own: `axis` isn't needed)."""
    return np.abs(z) ** 2
# --8<-- [end:magnitude_squared]
