---
search:
  boost: 0.3
---
# Drawing additions

Something drawn on a figure after its data (marks, bands, error bars, notes), saved in the view's
`drawings` list with the plugin and its version. LBD has none of its own: the list is for plugins.

A user adds one in Figure → **Data** → **+ Add drawing…** (listed where the plot type shown is in
its `offered_on`), and sets its options in a form made from their JSON Schemas; or in the view
with **View as JSON…**, an entry in `"drawings"` (below), or in a script,
`lp.plot(path, drawings=[{"type": "<plugin id>:<name>", "options": {…}}])` after
`lbd.plugins.use`. **Save view** keeps it in the file.

(The manifest parts and the code on this page are included from LBD's test plugin and an example
plugin: they are shown on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:drawing_additions"
```

`offered_on` lists the plot types it is drawn on (LBD's names, e.g. `"curve"`); `options` are JSON
Schemas, as a plot type's.

## The function

```python
def draw(ax, data, **options) -> None: ...
```

`ax` is the plot's axes, `data` the view's values as `lbd.plugins.PlotData` (the numbers shown),
`options` the entry's options, checked and completed. A labelled artist joins the legend.

`data` holds only the values the view draws, as it draws them: not the file's other values.
`data.kept` is what your plugin keeps in the file (as `lbd.plugin_data` gives it), and `data.places`
says where each curve shown is on the value's other axes, so saved results can be drawn over the data.
Draw them only where they belong: `data.along` and `data.across` (the file's axes the points and the traces
lie along), `data.x` (what is horizontal), on a scatter plot `data.whole` (the axes all points of are
drawn; `data.axes` has their numbers), `data.right` (the values on the
right-hand axis) and `data.changed(key)` (the data isn't what the results in `data.kept[key]` were made from any more) say when not.
An addition can't read a value the figure doesn't show (say an uncertainty stored as
`<name>_error`); to draw one, the user adds that value to the figure, or your addition works from
the numbers shown (as the example below does).

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/drawing.py:drawing_addition"
```

## What LBD does with it

- A view's `drawings` is a list of `{"type": "<plugin id>:<name>", "options": {…}}`, drawn in list
  order after the view's lines and before its calls (LBD's order, `lbd.plot.render.build_figure`).
- Options are checked when the view is: a wrong one given is refused, naming it; in a saved view
  it is left out with a note.
- A plugin that isn't here: the entry is kept in the view (it comes back with the plugin) and said
  once; the words name its title, the plugin, its version and homepage ("This view uses the drawing addition '<title>'
  of the plugin <name> <version> (not here). Get it from <homepage>, or ask whoever made the file."),
  and the plot is drawn without it. The view's `plugins` records your plugin's version, name and
  homepage and the addition's title, so the words are right where your plugin has never been. Its code runs only where the figure is drawn (the plugin drawing worker, or
  a script after `lbd.plugins.use`).
- The Styles page's **Show every part** lists it (with its options' defaults), so a style's look
  can be seen with it; drawn in the preview only, never in the style.
- Time limit: within the figure's 60 s.

## In an example plugin

`examples/plugins/lbd-fit` draws the fit saved in the file over the data, **Saved fit**: its curves come
from the saved parameters, at the figure's slider positions. What doesn't belong on the figure (a fit
made along another axis, after operations, or on another form of complex values) is said in a warning, and
the data is drawn:

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:saved_fit"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/drawing.py:saved_fit"
```

`examples/plugins/lbd-fit` in LBD's repository draws a model curve: one of its built-in models
with the parameters the user writes in the options, across the x of the values shown, dashed. It
fits nothing (the plugin fits in Explore); it draws a model to compare with the data. A
`PluginError` it raises (here: parameters that don't fit the model, such as one missing) stops the
whole figure, which LBD says with the plugin's words.

```toml
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/lbd-plugin.toml:model_curve"
```

```python
--8<-- "examples/plugins/lbd-fit/src/lbd_fit/drawing.py:model_curve"
```
