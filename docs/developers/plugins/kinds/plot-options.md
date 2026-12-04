# Plot options

New options on LBD's own plot types: something more a curve or a heat map draws, set by the user
and saved in the view at `lbd.<plot type>.plugins."<plugin id>:<name>"`.

## The manifest

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:plot_options"
```

`kinds` names LBD's plot types it adds options to (a name this LBD doesn't have: said in LBD's log,
not offered); `options` are JSON Schemas.

## The function

```python
def draw(ax, data, **options) -> None: ...
```

It is called right after the plot type has drawn, before LBD's ticks and the view's settings, with
the view's values as `lbd.plugins.PlotData` and the options checked and completed.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/drawing.py:plot_option"
```

## What LBD does with it

- The options are checked when the view is: wrong ones given are refused, in a saved view left out
  with a note. A plot type that checks its own choices never sees them.
- A plugin that isn't here: kept in the view, said once, not drawn.
- The view's `plugins` records the plugin and its version.
- The Styles page's **Show every part** lists them (`plugin: <plugin id>:<name>`, linked to Help),
  drawn in the preview with their defaults where the sample's plot type is one of `kinds`.
- Time limit: within the figure's 60 s.
