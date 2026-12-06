---
search:
  boost: 0.3
---
# File actions and actions on several files

A file action is in a file's right-click menu and under the selected file's **Actions** (the
Library). An action on several files is offered for the Library's selection, and in ☰ →
**Tools**. Files reach these actions only through the one parameter LBD fills:
`x-lbd-kind = "file"` (a file action: that file) or `x-lbd-kind = "files"` (an action: the
selected files). Its other parameters are asked in a form first. A file action is offered on `.lbd` files; with
`suffixes` (`suffixes = [".table.txt"]`), on files with those endings instead.

A file being measured (`.lbd.writing`) can be among the files: a file action without `suffixes`
is offered on one too, and an action on several files gets whatever is selected. Read it with
`lbd` as usual (it holds what was measured so far), or skip it with
`ctx.row(path, "skipped", "being measured")` ([Jobs](jobs.md)).

(The manifest parts and code on this page are included from LBD's test plugin: they are shown on
the docs site, `uv run mkdocs serve`, not in this page's source.)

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
  go into the folder chosen when it was turned on), never over another file (`<name> (2).lbd`),
  even one made meanwhile. LBD checks the name and rows again where it writes: a name with a
  folder, a drive, `..` or a name Windows keeps for itself (`CON`, `NUL`, …) is refused as a
  problem in the plugin, and so is a name with hidden characters (control or format characters,
  such as a right-to-left mark) or a summary of more than 10000 rows or 1000 values. When a call
  asks for several, each is written on its own; one that fails fails the call, which names those
  written. A call the plugin's own [screen](own-screen.md) makes can't save one.
- In it: an axis `file` whose elements are the files' names, a value per key (`<key>_error` beside
  it when errors were given), and `/meta/derived_from` in the layout of every file LBD writes for a
  plugin ([Where a file came from](../derived-from.md)): the plugin, its version, the contribution
  (`actions/summarize`), its parameters (the files LBD filled in left out), the files' names and
  LBD ids as lists in the axis's order, `errors` (each key → its `<key>_error`), when, and the
  program.
- The page says where it was saved. Only commands, file actions, actions on several files and
  automations may ask for one.

## Time limit

None; **Stop** in Jobs ends a long one.

`examples/plugins/lbd-textdata` in LBD's repository has an action on several files (`work.py`, `table_sizes`: one item per file, a file that
isn't a table skipped with why, and a summary file) and a file action on its own kind of file
(`describe`, with `suffixes`).
