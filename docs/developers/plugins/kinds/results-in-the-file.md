---
search:
  boost: 0.3
---
# Results kept in the file

A file action (or an action on selected files) may hand back results to keep in the data file,
in its part `/plugins/<plugin-id>/` (the file format's [§1.10](../../../format.md)). The plugin
never writes the file: it returns `lbd.plugins.FileResults`, LBD shows what will be written, and
only after the user confirms does LBD write it. Everything else in the file (its data, metadata,
labels and saved views) stays as it is.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

Only what the user starts can propose: a command, a file action or an action. A display part (a
side bar view, a status item, a panel tab, an analysis, …) that hands one back fails, with the
plugin's name and version, and nothing is proposed or written.

## The manifest part

The plugin declares that it asks for this, and offers a file action as usual:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:file_results"
```

with, in `[declares]`, `extra = { writes = true }`. Without it, LBD refuses the results and says
so (Settings → Plugins shows the declaration: **Data files: asks LBD to save its results into
them**).

## The function

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/library_parts.py:results"
```

`FileResults(file, results, text)`:

| Field | Holds |
|---|---|
| `file` | the path of the file: one the call was given (its parameter with `x-lbd-kind = "file"` or `"files"`) |
| `results` | `{name: value}`: a number, a text or a list of numbers or of texts (kept as attributes, as metadata is; at most 64 KB each), a numpy array of numbers (a dataset; complex and boolean arrays as the format stores them), or a dict of the same (a group) |
| `text` | a few words saying what they are, shown when asking |

Names follow the file format's rule for names (a letter, then letters, digits or `_`). `plugin`,
`version`, `written` and `from` are LBD's own attributes of the part and can't be a result's name.
A call may return one `FileResults`, or a list holding some (one per file, for an action on
several files) beside its other answer.

## What LBD does with it

- Asks first: The page shows the plugin, the file and what will be written (*2 numbers,
  1 list, 1 group, 1 array of 3 numbers*), and says when earlier results of the plugin are
  replaced. **Keep** writes; **Cancel** writes nothing.
- Checks before asking: the file is one the call was given, in the open folders, a finished
  `.lbd` file (a file being measured, `.lbd.writing`, is never written), every name and value
  storable. Anything else is refused with the plugin's name and the reason, also in its log.
- Writes the part whole, replacing the plugin's earlier one, with the attributes `plugin`,
  `version`, `written` (UTC with milliseconds and `Z`) and `from` (JSON: the contribution and its
  parameters). It writes as every edit of a finished file (Settings → Library → **Edit data
  files**: in place, or copy and swap), and only if the file is still the version the call saw: a
  file changed meanwhile is refused (*changed since it was shown; nothing was written*). A refusal
  that may pass (the file open in another program) keeps the results waiting, so the user can
  confirm again.
- Not measured data: no request to change measured data is needed and no `edited` entry is
  added (the format's §7.1).
- Shown and removable: the file's details list each plugin's part (**Plugins' results**: the
  plugin, its version, what the part holds, when it was written) with **Remove**, which deletes
  only that part.
- The log of the plugin records each write and removal.

A script reads the part with the Python module's plugin-data function (`lbd.plugin_data`); LBD
readers otherwise ignore `/plugins`, and writers keep it.

`examples/plugins/lbd-peaks` in LBD's repository keeps the peaks of a file's first value in the file (`files.py`, `keep_peaks`).
