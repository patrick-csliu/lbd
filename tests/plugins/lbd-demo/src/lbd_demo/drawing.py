"""The demo's drawing parts (plan 30, 3c): a plot type, a drawing addition, an axis format and plot
options on LBD's curves. Each draws something fixed a test can find (its `gid`), from the numbers LBD
hands it. LBD imports this module only where a figure is drawn: in a script after
`lbd.plugins.use("lbd-demo")`, and in the viewer's plugin drawing worker."""

import numpy as np


# --8<-- [start:plot_type]
def polar(ax, data, *, unit_circle=False):
    """A plot type: each trace of each value on a polar axes (its projection is "polar", set in the
    manifest), the angle of each number against its magnitude. Complex values come as stored."""
    for grid in data.values.values():
        for row, label in zip(grid.a, grid.labels):
            ax.plot(np.angle(row), np.abs(row), label=label, gid="lbd-demo-polar")
    if unit_circle:
        theta = np.linspace(0, 2 * np.pi, 181)
        ax.plot(theta, np.ones_like(theta), linestyle=":", gid="lbd-demo-unit-circle")
# --8<-- [end:plot_type]


# --8<-- [start:plot_type_cursors]
def steps(ax, data):
    """A plot type on plain data axes (its manifest says `explore_cursors = true`): each trace as
    steps, x the swept axis, y the value, both in the file's numbers."""
    for grid in data.values.values():
        for row, label in zip(grid.a, grid.labels):
            ax.step(grid.x, row, where="mid", label=label, gid="lbd-demo-steps")
    first = data.first
    ax.set_xlabel(f"{first.xq.label} ({first.xq.unit})" if first.xq.unit else first.xq.label)
    ax.set_ylabel(f"{first.value.label} ({first.value.unit})" if first.value.unit else first.value.label)
# --8<-- [end:plot_type_cursors]


# --8<-- [start:drawing_addition]
def mean_line(ax, data, *, label="Mean"):
    """A drawing addition: a horizontal line at the mean of the first value's first trace (the
    numbers as shown), with a label for the legend."""
    first = data.first
    ax.axhline(float(np.nanmean(first.a[0])), linestyle="--", label=label or None, gid="lbd-demo-mean")
# --8<-- [end:drawing_addition]


# --8<-- [start:axis_format]
def degrees(value):
    """An axis format: each tick's number (the file's number) written with a degree sign."""
    return f"{value:g}°"
# --8<-- [end:axis_format]


# --8<-- [start:plot_option]
def baseline(ax, data, *, level=0.0):
    """Plot options on LBD's curves: a thin line at `level` (in the vertical axis' stored unit)."""
    ax.axhline(level, linewidth=0.8, gid="lbd-demo-baseline")
# --8<-- [end:plot_option]
