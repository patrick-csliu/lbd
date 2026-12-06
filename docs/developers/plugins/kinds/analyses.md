---
search:
  boost: 0.3
---
# Kinds: analyses

An analysis works out numbers from what an Explore panel shows: a fit, a peak search, a mean. It
has a card under Explore's **Processing → Analysis** (only on the plot types it names; without a
plugin that offers one, there is no Analysis block). **Run** sends the data as shown (after the
panel's operations) to the plugin's own process; the results come in a table, a row per trace as
each is done, and its curves and marks are drawn on the plot in the trace's colour. **Copy** gives
the table as text; **Save as .lbd** writes it as a new file (LBD writes it, never the plugin).
LBD fits nothing itself: the maths is the plugin's.

## The manifest part

```toml
[[contributions.analyses]]
name = "peak_fit"
title = "Demo peak fit"
function = "lbd_demo.analysis:peak_fit"
per_trace = true
offered_on = ["curve", "heatmap"]
min_points = 6
results = [
  { name = "centre", title = "Centre", unit_from = "x" },
  { name = "width", title = "Width", unit_from = "x" },
]

  [contributions.analyses.parameters.fit_range]
  x-lbd-kind = "range"
  title = "Fit range"
  x-lbd-unit-from = "x"
  x-lbd-default = "view"
  x-lbd-crop = true

  [contributions.analyses.parameters.background]
  type = "string"
  title = "Background"
  oneOf = [{ const = "constant", title = "Constant" }, { const = "linear", title = "Linear" }]
  default = "constant"
```

- `per_trace = true`: one call per trace shown (its grid has one trace), a row each; otherwise one
  call with every trace shown, one row.
- `results`: the numbers it returns, in the table's order: `unit_from` the data's (`"x"`, `"value"`,
  `"t"`, `"1/x"`, `"x/value"`, `"value/x"`) or a fixed `unit`. A name like `center_{k}` with
  `count_from = "<parameter>"` makes as many columns as that whole-number parameter says
  (`center_1`, `center_2` …; `{k}` also in its `title`); the function returns each of them.
  `results = "from_function"` instead: the function names them in each answer (below).
- `x-lbd-kind = "range"` with `x-lbd-crop = true`: LBD cuts the data to that range before the
  call, so the function gets only those points. `x-lbd-default` fills the range when it is left
  empty: `"view"` (the panel's horizontal range), `"cursors"` (between the two cursors), `"all"`.
  A point with `x-lbd-default = "cursor1"` starts at cursor 1.
- `min_points`, `max_points`: a row with fewer or more points isn't sent; it says why instead.
- `traces = "cursor1"`: only the trace cursor 1 is on. `max_traces` limits a call with every trace.
- `input = "complex"`: it gets the complex numbers as stored (after the complex operations) and the
  form the panel shows in `grid.form`; `accepts` lists the forms it works on (empty: all), and
  **Run** on another form says which to choose. With the default `input = "shown"`, it gets the
  numbers as shown.
- `along = ["traces"]`: it works across the traces (LBD turns the grid: `grid.x` is the traces'
  coordinate, and a row is one point of the horizontal axis).
- `values`: numbers it works out on the data's own points, each a value of its own (below):
  `name`, `title`, its unit (`unit_from`, `"value"` when not given, or a fixed `unit`) and
  `over_data = true` to have it drawn dashed over the data. A name is used once among `results`
  and `values`.

## The function

`function(grid, **parameters, [ctx]) -> Analysis`: it gets an `lbd.plugins.Grid` (and a `Context`
if it takes `ctx`: for `ctx.rng` with `random = true`, and `ctx.check_cancel()` in a long row) and
returns an
`lbd.plugins.Analysis` of `numbers` (`Number(name, value, error=None, unit="", fixed=False)`, each
a declared result; `fixed=True` marks a number it was given, not worked out), `summary` (a few
`Number`s about the answer as a whole, shown below the table, e.g. how well a model fits),
`curves` (`Curve(x, y, label)`, at most 100 000 points; complex `y` only with
`input = "complex"`, drawn in the form shown), `marks` (`Mark(x=None, y=None, label="")`, at most
1000: only `x` is a vertical line, only `y` a horizontal line, both a point; give at least one) and
`notes` (words for the row). A `PluginError` is that row's error; the other rows go on.

```python
import numpy as np
from lbd.plugins import Analysis, Curve, Grid, Mark, Number, PluginError, Quantity


def peak_fit(grid: Grid, fit_range=None, background="constant") -> Analysis:
    x, y = grid.x, grid.a[0]
    ok = np.isfinite(y)
    if ok.sum() < 6:
        raise PluginError(f"{int(ok.sum())} points in the fit range; this fit needs at least 6")
    k = int(np.argmax(np.where(ok, y, -np.inf)))
    centre, top = float(x[k]), float(y[k])
    width = float(np.max(x) - np.min(x)) / 10
    step = float(np.max(x) - np.min(x)) / max(len(x) - 1, 1)
    bell = top * np.exp(-(((x - centre) / width) ** 2))
    return Analysis(numbers=[Number("centre", centre, error=step / 10, unit=grid.xq.unit),
                             Number("width", width, error=width / 100, unit=grid.xq.unit)],
                    curves=[Curve(x, bell, label="peak")],
                    marks=[Mark(x=centre, label="centre")])


t = np.linspace(0.0, 2.0, 201)
trace = Grid(a=(np.exp(-((t - 1.0) / 0.1) ** 2))[None, :], x=t,
             value=Quantity("signal", "V"), xq=Quantity("time", "s"))
result = peak_fit(trace)
print(result.numbers[0])     # Number(name='centre', value=1.0, error=0.001, unit='s')
```

(LBD's test plugin's `peak_fit` is this one: a stand-in whose results a test can know.)

## What LBD does with it

- Where its curves and marks are drawn (dashed, in the trace's colour; **Hide on plot** takes
  them away):

| Plot | Along x | Across the traces |
|---|---|---|
| curves | each row's curves and marks over its trace | not drawn (their x is the traces' axis): the card says so |
| map | each row's marks at its row (a ridge of points), its curves in the cut above the map through cursor 1's row | each row's marks up its column, its curves in the cut beside the map through cursor 1's column |

- Each call has 30 seconds (`seconds` in the manifest, at most 300). The card shows the rows done of
  all, with **Stop**: no new row starts, the call running is stopped, and the rows done stay.
- What a call returns is checked: an `Analysis`; only declared numbers, each once; units as
  declared; curves and marks within their limits. Anything else makes that row's error, said as the
  plugin's problem with **Show in Output** for its call. A process that crashes ends the run.
- With `random = true`, a run has one seed for all its rows, shown beside its progress and saved
  by **Save as .lbd** ([the seed](seed.md)).
- The panel remembers the analysis last run, with its plugin, version and form (never in the file).
  If its plugin is off or not installed, the card says so instead of running it.
- **Save as .lbd** writes a new file next to the data (`<file> – <title>.lbd`, or where the Save
  dialog says; never over a file): the traces' axis and the data's `x`, `data` (what was analysed),
  each result as a value along the traces (NaN where a row failed) with its error as a value of its
  own, the first curve of each row when they share their `x` (`curve` over `curve_x`), the source's
  id as `parent_id` and its metadata as `meta.source_meta`. `meta.derived_from` says where it came
  from, in the layout of every file LBD writes for a plugin ([Where a file came from](../derived-from.md)):
  the plugin, `contribution` `analyses/<name>`, the parameters, the source in `files` and `ids`,
  `errors` (each result's name → the name of the value holding its error), and `steps`: what made
  the numbers analysed (the value and its form shown, the panel's operations that are on, a
  plugin's with its plugin and version, its equations), then the analysis.

Every language reads such a file as any other `.lbd` file; the cross-language checks read one
(`tests/crosslang/README.md`, "Derived result fixture definition").

## Values on the data's points, and results over the swept axes

A fit gives more than numbers: the model computed on the data's points, the residuals. An
analysis declares such values in its manifest and returns them in `Analysis.values`, one number per
point it was given (`(points,)` per trace; the grid's `(traces, points)` without `per_trace`; NaN
where it has none). With a range LBD crops to, they are given for the points it got, and LBD puts
them back in place (NaN outside the range).

```python
import numpy as np
from lbd.plugins import Analysis, Grid, Number, Quantity


def line_fit(grid: Grid) -> Analysis:
    x, y = grid.x, grid.a[0]
    ok = np.isfinite(y)
    slope, offset = np.polyfit(x[ok], y[ok], 1)
    line = slope * x + offset
    return Analysis(numbers=[Number("slope", slope), Number("offset", offset)],
                    values={"line": line, "residuals": np.where(ok, y - line, np.nan)})


t = np.linspace(0.0, 1.0, 11)
trace = Grid(a=(2 * t + 1)[None, :], x=t, value=Quantity("signal", "V"), xq=Quantity("time", "s"))
result = line_fit(trace)
print(round(result.numbers[0].value, 6), float(np.nanmax(np.abs(result.values["residuals"]))) < 1e-9)  # 2.0 True
```

When a run ends, LBD places its values and its results on the file's axes, as values named
`<plugin-id>/<name>` (a result's error, where it gave one, as `<name>_error`):

- a declared value over the axes of the value analysed: a panel of it shows the model alone, or
  the residuals, with the cursors, cuts and read-outs of any value;
- a result over those axes without the horizontal one (per trace) or without the traces' too
  (one call for all traces): over the traces' axis a curve, over two swept axes a map;
- with sliders, the card's **At every slider position** runs the analysis at each position (the
  same traces at each, the panel's operations and complex form applied there too), so its results
  hold every swept axis; at most 1000 positions and 20 000 rows. The table shows the rows at the
  positions shown, and only they are drawn; **Copy** has them all, each saying where, and
  **Save as .lbd** writes the placed values over the file's axes.

The card then offers a button per declared value, **Show <value's title> alone** (so a value's
`title` should read well there: "the fitted curve", "the residuals"), and **Plot this parameter**
for each result over swept axes; each opens a panel of the file's Explore tab. A result placed
with its error (each `Number`'s `error`) has a value `<name>_error` beside it; opened as curves, the
result is drawn with that error as error bars (in its colour; a curve of more than 2000 points
without them), and over two axes, as a map, the error is a value of its own. These values stay in the viewer's
memory until it stops or the analysis runs again on that file, and only Explore shows them.
They can be placed only when the panel shows one value on the file's own fixed axes, as stored
along x (no operation changed the horizontal axis, no value drawn against another); otherwise the
card says why and the results stay in the table.

**Keep in file…** (for a plugin whose manifest declares `extra = { writes = true }`) proposes
them as the plugin's results in the data file, each a value over the file's axes
([Results kept in the file](results-in-the-file.md)): asked first, written by LBD, replacing the
plugin's earlier results there. Kept, they are listed and plotted like the file's own values, on
the Figure page and by `lbd.plot` too. LBD's test plugin's straight line does all of this (shown
on the docs site):

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:line_fit"
```

## Results the function names

What a fit returns depends on the model chosen: a line has a slope and an offset, a peak a centre,
a width and a height, and a model a user writes has parameters nobody knows in advance. Such an
analysis says `results = "from_function"` in its manifest instead of a list, and its function
names its results in each answer:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:poly_fit"
```

```python
import numpy as np
from lbd.plugins import Analysis, Grid, Number, Quantity


def poly_fit(grid: Grid, degree: int = 2, hold_c0: bool = False) -> Analysis:
    x, y = grid.x, grid.a[0]
    first = 1 if hold_c0 else 0
    powers = np.vander(x, degree + 1, increasing=True)[:, first:]
    coef, *_ = np.linalg.lstsq(powers, y, rcond=None)
    numbers = [Number("c0", 0.0, unit=grid.value.unit, fixed=True)] if hold_c0 else []
    numbers += [Number(f"c{k}", float(coef[k - first])) for k in range(first, degree + 1)]
    r2 = 1 - np.sum((y - powers @ coef) ** 2) / np.sum((y - y.mean()) ** 2)
    return Analysis(numbers=numbers, summary=[Number("r_squared", float(r2))])


t = np.linspace(0.0, 1.0, 11)
trace = Grid(a=(3 * t**2 + 1)[None, :], x=t, value=Quantity("signal", "V"), xq=Quantity("time", "s"))
result = poly_fit(trace, hold_c0=True)
print([n.name for n in result.numbers], round(result.summary[0].value, 2))   # ['c0', 'c1', 'c2'] 0.84  (held at 0, c0 can't take the offset)
```

Each answer gives, per result, an `lbd.plugins.Number`: `name`, `value`, and optionally `error`
(one standard deviation), `unit` (in stored units) and `fixed=True` for a number it was given
rather than worked out (a parameter held fixed). LBD makes the table from the run's first answer;
it shows one line per result (name, value ± error, unit, *fixed*, and **Plot this parameter** for
a result over swept axes) for one row: in a sweep the curve at cursor 1 (with no cursor yet, the
first row, said so), every row's table folded under **All rows (N)**. Below it come the `summary`
numbers and the points used. Every result is placed over the swept axes as a declared one is
(above), so **Plot this parameter** and **Keep in file…** work per result.

What LBD refuses, as the plugin's problem in that row (and `lbd plugin check` too):

- a name that isn't a name: lowercase letters, digits and `_`, starting with a letter, at most 40
  characters (as declared names); a name given twice; a name of one of its `values`;
- more than 100 results, or more than 20 `summary` numbers;
- an answer whose names differ from the run's first answer (another trace, another slider
  position), or that gives a result in another unit: every answer of a run names the same results
  in the same units. Run it again with other parameters for other results.

`lbd plugin check` calls it once with its sample data and checks the answer's shape. Declared
results (a list) work as before; `summary` and `fixed` are for them too.

## In an example plugin

`examples/plugins/lbd-fit` in LBD's repository fits models to the data: **Fit a curve**, one row
per trace (or, with **At every slider position**, every curve of a sweep), and **Fit a map as an
image**, all a map's points together. Its results are the chosen model's parameters, named by the
function (`results = "from_function"`): a line's slope and intercept, a Gaussian's amplitude,
centre, sigma and offset, or the parameters of a model the user wrote in a fit script. A parameter
held fixed is marked so; R² and the reduced χ² are its `summary`; the model on the data's points
(`fit`, drawn dashed over the data) and the residuals are its `values`. Its errors come from the
fit's covariance, scaled by how far the points scatter around the fit (scipy's
`absolute_sigma=False`: the data hold no errors of their own). With **Refits for the
errors**, the errors are the spread of fits of points drawn again at random, from LBD's seed
(`random = true`). (The two parts below are included from the example: shown on the docs site,
`uv run mkdocs serve`, not in this page's source.)

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:fit_curve"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/explore.py:fit_curve"
```

Its **Model** offers the built-in models, then each of the user's fit scripts listed in the
plugin's setting (`x-lbd-choices-from = "scripts"`, see [the manifest](../manifest.md)): an
analysis gets no settings, so the script chosen reaches it as the call's `model` (its path), and is
kept with the results. **Fit a map as an image** offers them too:

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:fit_map"
```

A model with N ≥ 3 coordinates (the user's scripts may have them) has no Explore entry: a panel
shows curves and maps. Such a fit runs from Python, `lbd_fit.fit(model, coords, values)`
(the example's README).

A trace it can't fit (too few points, a fit that doesn't converge) is that row's error, saying why;
the other rows go on. Its tests (`tests/test_lbd_fit_in_lbd.py`) fit a known peak within its
errors, get the same errors from the same seed, and run, keep and propose a fit in a viewer.
