---
search:
  boost: 0.3
---
# Axis formats

Another way to write an axis's tick numbers (angles, dates and times, names). Chosen per axis in
the axis settings' **Labels** and saved in the view at `lbd.<plot type>.axis_formats`, e.g.
`{"x": "lbd-demo:degrees"}`.

(The manifest part and the code on this page are included from LBD's test plugin: they are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:axis_formats"
```

## The function

```python
def format(value: float) -> str: ...
```

It gets each tick's number as stored in the file (Hz, not GHz) and returns its text. An axis with
another format than LBD's shows its label with the stored unit.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/drawing.py:axis_format"
```

## What LBD does with it

- It is put on the axis after LBD's ticks and unit prefix, before the view's settings and calls (a
  call's own formatter still wins).
- A plugin that isn't here: kept in the view and said once; the words name its title, the plugin, its version and homepage ("This view uses the axis format '<title>'
  of the plugin <name> <version> (not here). Get it from <homepage>, or ask whoever made the file."),
  and the axis shows LBD's numbers. Your homepage comes from `[project.urls]` `Homepage` in your
  `pyproject.toml`.
- An axis format has no options: the view stores only the format's name.
- Time limit: within the figure's 60 s.

`examples/plugins/lbd-textdata` in LBD's repository writes tick numbers with their thousands separated (`drawing.py`, `thousands`).
