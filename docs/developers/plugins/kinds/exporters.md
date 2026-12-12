---
search:
  boost: 0.3
---
# Exporters

An exporter writes a file format LBD doesn't have. Its button is in Figure → **Export** (with several of plugins, in **More formats ▾**), after
LBD's own formats, and in Explore's Save as CSV dialog under **Other formats**.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## The manifest part

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:value_list"
```

- `suffix`: the format's ending, with its dot. The Save dialog suggests the data file's name
  with it.
- `takes`: what the function is handed besides `target`:
    - `"file"`: `source`, the data file's path. It is read-only for the plugin: its process
      refuses writing, renaming or deleting it, whatever kind of file it is.
    - `"table"`: `table`, the numbers as shown, one data point per row:
      `{"columns": [{"name", "label", "unit"}, …], "rows": array (points × columns), "comments": [...]}`.
    - `"figure"`: `figure`, the figure as shown, as SVG text.
- `parameters`: asked in a form before the Save dialog, as for any contribution.

## The function

`export(target, <source | table | figure>, **parameters, [ctx])`. It gets `ctx` when it takes one. It writes the file at `target`
and nothing else:

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/exporter.py:value_list"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/exporter.py:export"
```

## What LBD does

1. It makes the data ready first, so its errors show before any dialog.
2. The system's Save dialog asks where. A data file (`.lbd`, `.lbd.writing`, or the file
   exported) is never a target; nor is a name with another ending.
3. `target` is a temporary name beside the chosen file (`.<name>.<random>.part`). The plugin may
   write that file even in a data folder, and no other file there.
4. Once the call worked, LBD renames the temporary file to the chosen name. A file that is
   replaced is replaced whole or not at all. A failed or stopped export leaves nothing behind;
   an exporter that wrote nothing is said as the plugin's problem.

A long export is listed in [Jobs](jobs.md).

## Time limit

None (an export may be large); **Stop** in Jobs ends it.

## In an example plugin

`examples/plugins/lbd-textdata` in LBD's repository writes a data file back as a text table (`takes = "file"`); a table converted to `.lbd` and
exported again is the same text:

```toml
--8<-- "examples/plugins/lbd-textdata/src/lbd_textdata/lbd-plugin.toml:exporter"
```

```python
--8<-- "examples/plugins/lbd-textdata/src/lbd_textdata/formats.py:export"
```
