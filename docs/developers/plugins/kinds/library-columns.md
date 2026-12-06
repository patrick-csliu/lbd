---
search:
  boost: 0.3
---
# Library columns (extractors)

An extractor adds columns to the Library's list, made from what the Library already knows of
each file: its header (title, description, date, id, metadata, and the names, labels, units and
sizes of its axes and values). Nothing is read from the file itself, so a long list stays quick
and a file in cloud storage isn't downloaded. The user shows a column like LBD's own: right-click
the column titles, then tick it under **From plugins**. The list sorts by it, and the search finds
by it.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:extractor"
```

| Key | Meaning |
|---|---|
| `name`, `title`, `function` | as every contribution ([The manifest](../manifest.md)) |
| `columns` | the columns it fills: each a `name` (lowercase letters, digits and `_`), a `title` (the column's heading) and an optional `unit` (a number's unit, used by the search) |

A column's id is `plugins.<plugin-id>.<name>`, e.g. `plugins.lbd-demo.values`: the setting uses
it; the search field is `col.<plugin-id>.<name>:`. Two extractors of one plugin should not fill a column of the same name
(the first one's is used).

## The function

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/library_parts.py:extract"
```

It is called with `files`, a list of headers (and `ctx`, if it takes one: the plugin's settings,
as other calls), and returns one value per file, in the same order: a dict `{column: value}`, or
`None` for a file it has nothing for. A value is a number (`int`, `float`; `True`/`False` show as
yes and no), a text, or `None` (no value). A column left out of a dict has no value for that file.

Each header is a dict:

| Key | Holds |
|---|---|
| `path`, `name` | the file's path and name |
| `title`, `description`, `created`, `id` | as the file states them (`created` ISO text or `None`; `id` the measurement's id or `None`) |
| `meta` | its metadata, nested dicts as in the file (a metadata array too large for the Library's index is left out) |
| `axes` | `[{name, label, unit, length}]` |
| `values` | `[{name, label, unit, axes, shape, complex}]` |

The function needs nothing of LBD to be tried: a test calls it with headers written by hand,
such as `counts([{"title": "run 3", "values": [{"name": "signal"}]}])`.

## What LBD does with it

- Only while a column is shown: an extractor is called only when one of its columns is shown
  in the Library, in the plugin's own process, for up to 50 files a call.
- Kept per file version: the values are kept in the Library's index with the file's version
  and the plugin's version: a file is asked about again when it changes or the plugin is updated,
  never otherwise. Rebuilding the Library makes them again.
- Files being measured (`.lbd.writing`) and files that can't be read are left out.
- Search: `col.<plugin-id>.<column>:` compares a column's values as `meta.<key>:` does
  ([Searching the Library](../../../viewer/search.md#columns-from-plugins)): `col.lbd-demo.values:>2`. A number
  carries the column's `unit`; a text like `"12 ms"` is a number with its unit.
- Failures are said: a call that fails (its `PluginError`, a fault, a time limit) or returns
  something else than one value per file marks those files: their cell shows ⚠ with the
  plugin's words, and the plugin's log has the call ([The log, and debugging](../log-and-debugging.md)).
  They are asked again when the file or the plugin changes.
- A plugin that is off or gone: its columns aren't shown, and the Library says once which and
  why. The choice is kept: the columns come back when the plugin is on again.

## Time limit

10 s per call (of up to 50 files): about 0.2 s per file. An extractor computes from the header; it
reads no files.

## In an example plugin

`examples/plugins/lbd-textdata` in LBD's repository shows each table's number of rows: the length of a file's one axis, from the header alone.

```python
--8<-- "examples/plugins/lbd-textdata/src/lbd_textdata/library.py:rows"
```
