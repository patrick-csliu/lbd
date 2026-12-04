"""lbd-textdata on figures: a plot type and an axis format. LBD imports this module only where a
figure is drawn (its plugin drawing worker, or a script after `lbd.plugins.use("lbd-textdata")`)."""

import numpy as np


# --8<-- [start:stacked]
def stacked(ax, data, *, baseline="zero"):
    """A plot type: the values drawn stacked on each other as areas, over the first value's x (the
    table's first column). `baseline`: "zero" (from the axis up) or "centred" (around zero)."""
    first = data.first
    rows = [grid.a[0] for grid in data.values.values()]
    labels = [grid.value.label for grid in data.values.values()]
    ax.stackplot(first.x, np.nan_to_num(np.array(rows)), labels=labels,
                 baseline="sym" if baseline == "centred" else "zero", gid="lbd-textdata-stacked")
    ax.set_xlabel(f"{first.xq.label} ({first.xq.unit})" if first.xq.unit else first.xq.label)
# --8<-- [end:stacked]


# --8<-- [start:thousands]
def thousands(value):
    """An axis format: each tick's number with its thousands separated (12,500); a number that
    isn't whole keeps up to 6 significant digits."""
    if float(value).is_integer() and abs(value) < 1e15:
        return f"{int(value):,}"
    return f"{value:,.6g}"
# --8<-- [end:thousands]
