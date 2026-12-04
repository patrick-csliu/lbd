---
search:
  boost: 0.3
---
# File actions and actions on several files

A file action is in a file's right-click menu and in the selected file's actions box (the
Library). An action on several files is offered for the Library's selection, and in ☰ →
**Tools**. Files reach a plugin only through the one parameter LBD fills:
`x-lbd-kind = "file"` (a file action: that file) or `x-lbd-kind = "files"` (an action: the
selected files). Its other parameters are asked in a form first.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:file_action"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/commands.py:fit_file"
```

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:action"
```

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/commands.py:count_files"
```

The files are read-only for the plugin: its process refuses writing any `.lbd` file and anything
in a data folder ([the rules](../rules.md)).

## As a job

An action on several files is a [job](jobs.md) over them from its start: one item per file, each
with how it ended (`ctx.row(path, "done" | "skipped" | "failed", text)`). A file the plugin says
nothing about is done when the call worked.

## A summary file

A plugin hands results; LBD writes. `ctx.save_summary(rows, name)` asks LBD for a new `.lbd` file
with one row per file:

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/long_work.py:summarize"
```

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:summarize"
```

- `rows`: a list of dicts. `"file"` names one of the files the call was given (a row naming
  another file is refused); every other key is a value: a number, a `(value, error)` pair, an
  `lbd.plugins.Number` (its unit kept), or `None` (no value).
- LBD writes it once the call worked: `<name>.lbd` beside the first row's file (an automation's
  go into the folder chosen when it was turned on), never over another file (`<name> (2).lbd`).
- In it: an axis `file` whose elements are the files' names, a value per key (`<key>_error` beside
  it when errors were given), and metadata `made_by` (the plugin, its version, the contribution,
  its parameters, LBD's version, when) and `derived_from` (the files' names, paths and ids, as
  three lists in the axis's order).
- The page says where it was saved. Only commands, file actions, actions on several files and
  automations may ask for one.

## Time limit

None; **Stop** in Jobs ends a long one.
