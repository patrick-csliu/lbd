---
search:
  boost: 0.3
---
# Plot types

A new way to draw a file: listed in the **Plot type** menu of the Figure page and of Explore (after
LBD's own), drawn in pictures and exports, and by `lp.plot` in a script after `lbd.plugins.use`. A
file whose saved view uses it records the plugin (its version, name and homepage), so the figure is
the same wherever the plugin is, and where it isn't, the file still draws (as your `fallback`) and
says where to get the plugin.

(The manifest part and the code on this page are included from LBD's test plugin: they are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:plot_types"
```

- `fallback` (required): one of LBD's own plot types (`curve`, `heatmap`, `matrix`, `bars`,
  `bars3d`, `histogram`, `scatter`). Where your plugin isn't, a saved view of your type is drawn as
  that type with the view's settings and the style, never blank; choose the one closest to yours.
- `explore_cursors` (default `false`): `true` says your axes are plain data axes, x the swept axis
  and y the value, in the file's numbers. Then Explore's cursors, Max, Min and Peak work on your
  type (see Explore below); otherwise its picture in Explore has none, and says so.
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
  process that loads the drawing parts of exactly the plugins a figure uses. Library previews never
  load a plugin (such a file previews without its saved view).
- The saved view records `"kind": "<plugin id>:<name>"`, your options in `"lbd":
  {"<plugin id>:<name>": {…}}` and the plugin in `"plugins"`: its version, name and homepage (from
  your `pyproject.toml`'s `[project.urls]` `Homepage`), and your type's title and fallback:
  `{"<plugin id>": {"version": "1.2.0", "name": "…", "homepage": "https://…", "parts":
  {"<plugin id>:<name>": {"title": "…", "fallback": "curve"}}}}`. (A view saved by plan 30's LBD
  holds only `{"<plugin id>": "<version>"}`; it is still read, and drawn without the saved view
  where the plugin isn't.)
- A plugin that isn't here (not installed, turned off, not asked for in a script): the figure is
  drawn as your `fallback` with the view's settings, marked *drawn as <type>: needs <plugin>* on
  the Figure page, and said once: "This view uses the plot type '<title>' of the plugin <name>
  <version> (not here). Get it from <homepage>, or ask whoever made the file." (without a
  homepage, only "Ask whoever made the file."). Your options stay in the view; the file is not
  changed. A file never makes LBD, or `lbd.plot`, load a plugin the user didn't add or turn on.
  Another version of it: drawn with the one here, said once.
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

## In Explore

Explore's **Plot type** menu lists your type after LBD's own, while your plugin is on. Each picture
is drawn by the plugin drawing worker, at the panel's size, with Explore's own look; Explore's
state (the panel's settings, its cursors) stays in LBD's database, never in the file.

- With `explore_cursors = true`: LBD reads the data as curves and draws the axes, their ticks and
  labels; your drawing fills the plot box at the same limits (zooming draws it again). Cursors snap
  to the stored points, and Max, Min and Peak search them, as on LBD's curves. Operations aren't
  offered on it.
- Without it: the picture is your whole figure. It has no cursors, zoom or Max/Min, and the panel
  says so.

The demo's second plot type has plain data axes:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:plot_types_cursors"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/drawing.py:plot_type_cursors"
```

`examples/plugins/lbd-textdata` in LBD's repository has a plot type that stacks the values as areas (`drawing.py`, `stacked`).
