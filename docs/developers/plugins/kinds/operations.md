---
search:
  boost: 0.3
---
# Kinds: operations

An operation changes the numbers Explore shows, like LBD's own (subtract the mean, d/dx, smooth):
it is listed in Explore's **Processing → + Add operation**, after LBD's own, on the plot types it
names. It runs in the plugin's own process on the grid Explore made of what the panel shows, and
gives a grid back; the operations below it work on that. Nothing is written to the file.

## The manifest part

```toml
[[contributions.operations]]
name = "add_offset"
title = "Demo offset"
help = "Every value plus a number"
function = "lbd_demo.explore_calls:add_offset"
along = ["x"]
offered_on = ["curve", "heatmap"]

  [contributions.operations.parameters.offset]
  type = "number"
  title = "Offset"
  x-lbd-unit-from = "value"
  default = 1.0
```

- `along`: `"x"` (each trace on its own, along the horizontal axis) or `"traces"` (across the
  traces: LBD turns the grid so the traces' coordinate is `x`); with both, the row offers the choice.
- `offered_on`: the plot types it is offered on. Explore runs operations on curves and maps
  (`"curve"`, `"heatmap"`). A step already in the list when the panel shows another plot type isn't
  run there: its row says so.
- `parameters`: a JSON Schema each ([the manifest](../manifest.md#parameters-and-settings)); the row
  draws its form from them, and LBD checks the values before every call.
- `input = "complex"`: an operation on the complex numbers as stored (below).

## The function

`function(grid, **parameters, [ctx]) -> Grid`: it gets an `lbd.plugins.Grid` (`a`: traces × points,
`x`, `value`, `xq`, `t`, `tq`) and, when it takes one, a `Context`: without settings here (anything
that changes the result is a parameter), but with `ctx.rng` and `ctx.seed` for an operation with
`random = true` ([the seed](seed.md)) and `ctx.check_cancel()`. It returns one with the same traces, or one trace (an average: the plot
becomes one curve), made with `grid.with_values(...)` (other numbers, a label, a unit) or
`grid.with_x(...)` (another horizontal axis):

```python
import numpy as np
from lbd.plugins import Grid, Quantity


def add_offset(grid: Grid, *, offset: float = 1.0) -> Grid:
    """Each value plus `offset` (the same unit)."""
    return grid.with_values(grid.a + offset, label=f"{grid.value.label} + offset")


grid = Grid(a=np.array([[1.0, 2.0, 3.0]]), x=np.array([0.0, 1.0, 2.0]),
            value=Quantity("v", "V"), xq=Quantity("time", "s"))
shown = add_offset(grid, offset=2.0)
print(shown.a, shown.value)      # [[3. 4. 5.]] Quantity(label='v + offset', unit='V')
```

### On the complex values

With `input = "complex"` it works as LBD's own Electrical delay and Rotation do: it is listed with
them, first in **+ Add operation** (only for a complex value), its rows come before the operations
on the values as shown, and it changes the complex numbers before the complex form (magnitude, dB,
phase …) makes numbers of them, so everything the panel shows from them (the plot, the cursors and
cuts, an analysis of the complex values) sees its numbers. It gets a `Grid` whose traces are the
lines of the value along the horizontal axis, complex, and returns them changed: as many, with the
same `x`. Its step has `"input": "complex"`. On a real value its row says it works on complex values
only; on a file too large to hold in memory (shown by parts) its row says it can't run.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:turn"
```

```python
import numpy as np
from lbd.plugins import Grid, Quantity


def turn(grid: Grid) -> Grid:
    """Each complex number times i (it gets them as stored, and returns them changed)."""
    return grid.with_values(grid.a * 1j)


grid = Grid(a=np.array([[1 + 2j, 3 + 0j]]), x=np.array([1.0, 2.0]),
            value=Quantity("response", ""), xq=Quantity("time", "s"))
print(turn(grid).a)          # [[-2.+1.j  0.+3.j]]
```

## What LBD does with it

- A step in the panel's list is `{"op": "<plugin id>:<name>", "plugin", "version", "params",
  "along", "on"}`: recorded with the plugin and its version, remembered with the panel (never in the
  file). An operation with `random = true` also has its `"seed"` in the step, chosen when it is
  added, so the plot shows the same numbers each time it is drawn ([the seed](seed.md)).
- The call has 10 seconds (`seconds` in the manifest, at most 60). A newer picture asked for while
  it runs (another operation, another parameter) stops it; only the newer picture is drawn.
- What it returns is checked before it is drawn: a `Grid` of as many traces (or one), of real numbers.
  Anything else is refused as the plugin's problem: its row is red with why, the operations below it
  aren't applied, and **Show in Output** opens that call's lines.
- A step whose plugin is off or not installed stays in the list, off, with why; the plot is drawn
  without it and the other operations still run.
- A figure's view may hold such a step (`steps`); a figure is drawn without plugins, so it says so
  and is drawn without that step.

## In an example plugin

`examples/plugins/lbd-fit` in LBD's repository subtracts a fitted background from each trace: a
constant, a line or a polynomial, fitted by least squares with the plugin's own fitting core,
leaving missing values missing. A trace it can't fit (fewer points than the polynomial needs) is
a `PluginError` naming that trace. (The parts included from the test plugin and the example are
shown on the docs site, `uv run mkdocs serve`, not in this page's source.)

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:subtract_background"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/explore.py:subtract_background"
```
