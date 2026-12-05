---
search:
  boost: 0.3
---
# Plot types

A new way to draw a file: listed in the **Plot type** menu of the Figure page (after LBD's own),
drawn in pictures and exports, and by `lp.plot` in a script after `lbd.plugins.use`. A file whose
saved view uses it records the plugin and its version, so the figure is the same wherever the
plugin is.

(The manifest part and the code on this page are included from LBD's test plugin: they are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:plot_types"
```

- `projection`: a matplotlib projection (`"polar"`), or `"module:AxesClass"` (registered with
  matplotlib's `register_projection` where the figure is drawn).
- `values`: which values it draws, checked by LBD before your code runs: `min` and `max` values,
  `swept_axes` (how many axes with more than one point each value has), `complex`: `"no"` (you get
  the numbers shown, after the view's complex form), `"allowed"` (complex values as stored),
  `"required"` (only complex values are offered).
- `set_by_plot_type`: the view's settings your drawing sets itself, each with why (as LBD's own
  types have): given, they are refused with the reason.
- `options`: its options, one JSON Schema each (see
  [Parameters and settings](../manifest.md)). Every option is saved with its value, the default
  included. A user sets them in Figure → **Data** (a form made from their JSON Schemas, while
  the plot type is chosen), in the view with **View as JSON…** (`"lbd": {"<plugin id>:<name>": {…}}`), or in a script
  (`lp.plot(path, "<plugin id>:<name>", lbd={"<plugin id>:<name>": {…}})` after `lbd.plugins.use`);
  without that, the defaults are used.

## The function

```python
def draw(ax, data, **options) -> None: ...
```

- `ax`: the matplotlib axes to draw on, made with your `projection`. Draw only on it: no new
  figures, no `pyplot`, no global matplotlib settings, no files. Colours, fonts and sizes come from
  the style (`matplotlib.rcParams`), so leave them to it.
- `data`: `lbd.plugins.PlotData`: each value drawn as a `Grid` (traces × points) by name, with the
  view's choices applied (slider positions, the series as traces, the chosen curves). The
  numbers are the file's, in stored units.
- `options`: the view's options for it, checked against your schemas, defaults filled in.

Axis labels are yours to write: LBD writes no axis labels and no unit prefix on a plugin's plot
type (it doesn't know what your axes show): label them from `data`, each `Grid`'s `xq` and `value`
(a `Quantity`: label and unit, the stored unit, e.g. "Hz", never "GHz"), and scale the numbers
yourself if you want a prefix. A label on an artist puts it in LBD's legend. LBD then applies the
view's settings (limits, title, a label the user set in the view, calls), in its usual order, so
what the user sets wins over yours.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/drawing.py:plot_type"
```

## What LBD does with it

- The viewer lists it from the manifest, without your code: the plot type menu, the values it
  can draw (and why not), the view's checks. Your code runs only in the plugin drawing worker: one
  process that loads the drawing parts of exactly the plugins a figure uses. Explore shows LBD's own
  plot types only; Library previews never load a plugin (such a file previews without its saved
  view).
- The saved view records `"kind": "<plugin id>:<name>"`, your options in `"lbd":
  {"<plugin id>:<name>": {…}}` and `"plugins": {"<plugin id>": "<version>"}`.
- A plugin that isn't here (not installed, turned off, not asked for in a script): said once,
  and the figure is drawn without the saved view; the file is not changed. Another version of
  it: drawn with the one here, said once.
- In a script:

<!-- no-check -->
```python
import lbd.plot as lp
import lbd.plugins

lbd.plugins.use("lbd-demo")     # the plugin installed in this Python: its drawing parts registered
fig = lp.plot("sweep.lbd")      # a saved view with lbd-demo's plot type draws as in the viewer
```

- Time limit: the whole figure is drawn within LBD's 60 s; longer, and it is stopped with
  "took too long". A crash or a time limit names every plugin loaded for that figure.

`examples/plugins/lbd-textdata` in LBD's repository has a plot type that stacks the values as areas (`drawing.py`, `stacked`).
