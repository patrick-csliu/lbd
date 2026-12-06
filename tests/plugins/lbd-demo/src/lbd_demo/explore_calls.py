"""The demo's calls in Explore besides its peak fit (lane p30-3a of plan 30): an operation, a value
form and an analysis of complex values. Each gives results a test can know exactly.

- `add_offset` (Processing → + Add operation): every value plus `offset`;
- `turn` (Processing → + Add operation, on the complex values as stored): every complex number
  times i (a quarter turn), before the complex form makes numbers of them;
- `magnitude_squared` (Complex values list): |z|²;
- `mean_point` (Processing → Analysis, on complex values as stored): the mean of the trace's
  complex numbers, as its real and imaginary parts, and a flat complex curve at that mean.
- `slow_count` (Processing → Analysis): one row per trace after a short wait, to see the progress
  and Stop on a large map.
- `column_max` (Processing → Analysis, on maps, across the traces): per column of the map, where
  along the traces its largest value is (a mark there), and half the column as a curve;
- `noisy_mean` (Processing → Analysis, `random = true`): the trace's mean plus one number from
  `ctx.rng`, so the same seed gives the same result.
- `line_fit` (Processing → Analysis): the straight line through each trace (least squares): its
  slope and offset with their errors, and as values on the trace's points the line and the
  residuals (data − line).
"""

import time

import numpy as np

from lbd.plugins import Analysis, Curve, Grid, Mark, Number


def add_offset(grid: Grid, *, offset: float = 1.0) -> Grid:
    """Each value plus `offset` (the same unit)."""
    return grid.with_values(grid.a + offset, label=f"{grid.value.label} + offset")


def turn(grid: Grid) -> Grid:
    """Each complex number times i (`input = "complex"`: it gets them as stored, and returns them changed)."""
    return grid.with_values(grid.a * 1j)


def magnitude_squared(z: np.ndarray, *, axis: int = 0) -> np.ndarray:
    """|z|² of complex numbers (each number on its own: `axis` isn't needed)."""
    return np.abs(z) ** 2


def mean_point(grid: Grid) -> Analysis:
    """The trace's complex mean (it gets the complex numbers as stored: `input = "complex"`)."""
    z = grid.a[0]
    m = complex(np.nanmean(z))
    return Analysis(numbers=[Number("re", m.real, unit=grid.value.unit), Number("im", m.imag, unit=grid.value.unit)],
                    curves=[Curve(grid.x, np.full(grid.x.shape, m), label="mean")],
                    notes=[f"shown as {grid.form}"])


def column_max(grid: Grid) -> Analysis:
    """Where along the traces a column's largest value is (`along = ["traces"]`: LBD turns the map,
    so `grid.x` is the traces' coordinate), a mark there, and half the column as a curve."""
    at = float(grid.x[int(np.nanargmax(grid.a[0]))])
    return Analysis(numbers=[Number("at", at, unit=grid.xq.unit)], marks=[Mark(x=at, label="largest")],
                    curves=[Curve(grid.x, grid.a[0] / 2, label="half")])


def noisy_mean(grid: Grid, *, ctx=None) -> Analysis:
    """The trace's mean plus a standard normal number from `ctx.rng` (its seed recorded by LBD)."""
    return Analysis(numbers=[Number("mean", float(np.nanmean(grid.a[0])) + float(ctx.rng.standard_normal()),
                                    unit=grid.value.unit)])


def slow_count(grid: Grid, *, wait: float = 0.01) -> Analysis:
    """The number of points of the trace with a value, after waiting `wait` seconds."""
    time.sleep(wait)
    return Analysis(numbers=[Number("points", float(np.isfinite(grid.a[0]).sum()))])


# --8<-- [start:line_fit]
def line_fit(grid: Grid) -> Analysis:
    """The straight line through the trace's points that have a value."""
    x, y = grid.x, grid.a[0]
    ok = np.isfinite(y)
    (slope, offset), cov = np.polyfit(x[ok], y[ok], 1, cov="unscaled" if ok.sum() < 4 else True)
    errors = np.sqrt(np.clip(np.diag(cov), 0, None))
    line = slope * x + offset
    return Analysis(numbers=[Number("slope", slope, error=errors[0]), Number("offset", offset, error=errors[1])],
                    values={"line": line, "residuals": np.where(ok, y - line, np.nan)})
# --8<-- [end:line_fit]
