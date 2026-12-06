"""lbd-fit in Explore: an operation (subtracting a fitted background) and a value form (|value|²).
Each runs in the plugin's own process on what Explore hands it, and hands numbers back; LBD draws
them and keeps the file as it is."""

import numpy as np

from lbd.plugins import PluginError

from .engine import FitError, fit_curve
from .models import model


# --8<-- [start:subtract_background]
def subtract_background(grid, *, degree=1):
    """An operation: each trace minus a polynomial of `degree` fitted to it by least squares
    (0: its mean, 1: a line, 2 to 5: a polynomial). Missing values stay missing and are left out
    of the fit."""
    out = np.array(grid.a, dtype=float)
    for i, row in enumerate(out):
        ok = np.isfinite(row) & np.isfinite(grid.x)
        if not ok.any():
            continue                                               # nothing to fit: left as it is
        if degree == 0:
            out[i] = row - np.mean(row[ok])
            continue
        background = model("line") if degree == 1 else model("polynomial", degree=degree)
        try:
            fitted = fit_curve(background, grid.x, row).fitted
        except FitError as e:
            where = f"trace {grid.labels[i]}" if grid.labels else f"trace {i + 1}"
            raise PluginError(f"{where}: {e}") from None
        out[i] = row - fitted
    return grid.with_values(out, label=f"{grid.value.label} − background")
# --8<-- [end:subtract_background]


# --8<-- [start:magnitude_squared]
def magnitude_squared(z, *, axis=0):
    """A value form: |z|² of complex numbers (each number on its own: `axis` isn't needed)."""
    return np.abs(z) ** 2
# --8<-- [end:magnitude_squared]
