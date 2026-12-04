"""lbd-peaks on figures: a drawing addition, error bars. LBD imports this module only where a figure
is drawn (its plugin drawing worker, or a script after `lbd.plugins.use("lbd-peaks")`)."""

import warnings

import numpy as np

from lbd.plugins import PluginError


# --8<-- [start:error_bars]
def error_bars(ax, data, *, spread: str = "deviation", every: int = 1, label: str = "Mean ± spread"):
    """A drawing addition: the mean of the traces shown at each point, with error bars of their
    spread there: one standard deviation (`"deviation"`) or the standard error of the mean
    (`"error"`). `every`: a bar at every n-th point. The numbers are those the figure shows."""
    grid = data.first
    if grid.traces < 2:
        raise PluginError("error bars need two or more traces on the figure (they show the spread "
                          "across them); this figure shows one. Draw the traces as a series.")
    a = np.asarray(grid.a, dtype=float)
    n = np.sum(np.isfinite(a), axis=0)
    with warnings.catch_warnings(), np.errstate(invalid="ignore", divide="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)       # a point with no values: no bar (NaN)
        mean = np.nanmean(a, axis=0)
        sd = np.nanstd(a, axis=0, ddof=1)
        bar = sd / np.sqrt(n) if spread == "error" else sd
    keep = slice(None, None, max(1, int(every)))
    ax.errorbar(grid.x[keep], mean[keep], yerr=bar[keep], fmt="o", markersize=3, capsize=2,
                label=label or None, gid="lbd-peaks-error-bars")
# --8<-- [end:error_bars]
