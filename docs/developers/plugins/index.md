---
search:
  boost: 0.3
---
# Plugins: overview

A plugin adds to LBD without changing LBD: a converter for another file format, an analysis in
Explore, a plot type, an exporter, a command, a view in a side bar. This page says what a plugin
is, how LBD finds it and what it may do. [Your first plugin](first-plugin.md) builds one step by
step; the keys of its manifest are in the [manifest reference](manifest.md); its versions in
[Versions](versioning.md).

!!! note "Where to start"
    [Your first plugin](first-plugin.md) makes a small plugin and loads it into a viewer. Then, in
    the order of this section: the [manifest reference](manifest.md); [every kind at a
    glance](kinds/index.md), each with a page of its own (its manifest part, its function, what
    LBD does with it, its time limit); the [places in the window](places.md); [the log, and
    debugging](log-and-debugging.md); [testing](testing.md) and the [tools for plugin
    authors](tools.md) (`lbd plugin new`, `check`, `dev`, `bundle`); [packaging](packaging.md),
    to share it as a file; [how plugins run, and the rules](rules.md); [versions](versioning.md).
    LBD Viewer's side of it: [the plugin routes of its HTTP API](../http-api-plugins.md).

## What a plugin is

A plugin is an ordinary Python package named `lbd-<name>`, with:

- a manifest, `lbd-plugin.toml`, inside the package: its id, name, the LBD it needs, what it
  declares about itself, its settings and everything it adds;
- an entry point in the group `lbd.plugins` that names the manifest
  (`lbd-demo = "lbd_demo:lbd-plugin.toml"`);
- the functions the manifest names (`function = "lbd_demo.analysis:peak_fit"`).

```text
lbd-demo/
├── pyproject.toml                name, version, licence, dependencies, the entry point
├── README.md
└── src/lbd_demo/
    ├── __init__.py               importing the package does nothing (no work at import)
    ├── lbd-plugin.toml           the manifest
    └── analysis.py, commands.py  the functions the manifest names
```

```toml
[project.entry-points."lbd.plugins"]
lbd-demo = "lbd_demo:lbd-plugin.toml"     # the plugin's id = its package : its manifest
```

The version, description, author and licence come from `pyproject.toml`; the manifest never
repeats them. LBD's test plugin `tests/plugins/lbd-demo` has an item of every kind. Three example
plugins are in LBD's repository, each with a README: `examples/plugins/lbd-hello` (one command
and one setting, built in [Your first plugin](first-plugin.md)), and two that use the kinds
together, with tests: `examples/plugins/lbd-peaks` (Explore: an operation, an analysis with a seed, a value form; error
bars on figures; results kept in a file; a metadata proposal; a package it needs, scipy) and
`examples/plugins/lbd-textdata` (a file format: converter, reader, exporter, Library column,
automation, actions, its own page; a plot type, an axis format, a theme and a style preset).

## Declare first, run later

Everything a plugin adds is read from its manifest, without running any of its code: the
menus, forms and places are known before the plugin is imported. Its code runs on first use (when
you start its command, add its analysis, pick its plot type) and never while LBD scans folders or
draws previews.

The same holds for finding plugins. LBD looks in three places, and never in your data folders:

| Where | How it gets there |
|---|---|
| The Python environment | `pip install lbd-fit` into the Python that runs LBD: a script's, or LBD Viewer's when it is installed as Python packages ([Without the app](../../getting-started/install.md#without-the-app-python-packages)) |
| LBD's plugin folder | added in the app: `<local data>/plugins/<id>/<version>/` |
| A development folder | `lbd-view --plugin-dev <folder>`: a plugin project, loaded from its source |

When one id is in several places, the first in this order is used: a development folder, then
LBD's plugin folder, then the Python environment. The others are listed with the reason, never
loaded.

Each plugin found is checked as far as possible without running it: the manifest (every key known,
every setting and parameter a valid schema), its id, the plugin API, the LBD and Python it needs.
One that fails is listed with the reason and never loaded. From Python:

```python
import lbd.plugins

for found in lbd.plugins.discover():
    print(found, found.source, found.error or "usable")
```

`discover()` imports no plugin. Its options: `environment=False` (not the packages installed in
this Python), `plugin_folder=` (LBD's plugin folder), `dev_folders=[…]` (development folders) and
`data_folders=[…]` (never searched, even when on `sys.path`; the current folder never is either).

## Where a plugin's code runs

- Never in the viewer's server, and never in LBD's own drawing and preview workers: a plugin
  can't break the built-in figures.
- In processes of its own, never shared with another plugin: one for its calls, and a second for
  its long work (converters, exporters, commands, actions), so a conversion never blocks Explore.
  Each starts on first use and ends after 10 minutes without work, or when you turn the plugin
  off. A crash or hang is that plugin's alone; turning it off ends its processes.
- A figure that uses a plugin's plot type is drawn in a separate drawing process that loads exactly
  the plugins the figure names.

Time limits, **Stop**, how failures are said and the file watcher: [How they run, and the
rules](rules.md).

A plugin is off until you turn it on, and a data file can name a plugin but never bring or turn
one on.

## What LBD draws from a plugin

A plugin never draws in LBD's window: it declares its parts in its manifest and LBD draws each one
in LBD's own look, after LBD's own items, only while the plugin is on (turned off, all its parts
go at once, in every browser tab). Where a part shows something of the plugin's, LBD calls its
function when the part is shown, and again when the plugins change, and draws what it returns:

| Place (manifest kind) | The function returns | LBD shows |
|---|---|---|
| a side bar's view (`views`), a Library section (`library_sections`) | a list of `{"label": …, "count": …, "detail": …}` (`count` and `detail` optional; a plain value is a label); a Library section's item may also have `"search"`, the Library search its row starts ([Places](places.md)) | one row per item |
| a tab of the file panel (`inspector_tabs`) | a list of `[name, value]` pairs | a two-column table |
| the status bar (`status_items`) | a short text | the text, with the item's `title` as its tip |
| ☰ → Tools (`commands`, `actions`), a file's actions (`file_actions`) | a text (or nothing) | a message named by the plugin |

A failure is said where the part is, naming the plugin, with **Show in Output** for its log.

## What a plugin may do

A plugin's code runs with your rights on your computer: Python can't seal it off. LBD says plainly
which rules it enforces, which it guards against mistakes, and which are agreements a plugin's
author makes. The same three lists are on the users' page ([What a plugin can and can't
do](../../viewer/plugins.md#what-a-plugin-can-and-cant-do)) and in detail in [the
rules](rules.md#the-data-rules).

LBD enforces:

- off until turned on; never found in a data folder; turned off when its files change after it
  was turned on (checked before its process starts and, while it runs, before its calls; its
  processes end at once);
- its own processes, never LBD's server or LBD's own drawing; the time limits of the kinds that
  have one (a call over it has its process ended; long work has none, **Stop** ends it);
- what LBD writes for a plugin: a plugin hands results, and LBD writes them, as new `.lbd` files
  (never over another file) or into the plugin's own part `/plugins/<plugin-id>/` of a file after
  the user confirms;
- a plugin's own page runs sandboxed in the browser: it can't fetch or connect (`fetch`,
  `XMLHttpRequest`, WebSocket), read LBD's page or load another site in its place;
- unknown manifest keys and invalid settings are refused, never ignored.

LBD guards against mistakes, but can't promise it against a plugin that sets out to get around it:

- the file watcher in the plugin's process refuses changing a measurement file (`.lbd`, and
  `.lbd.writing` being measured, wherever it is) or anything in your data folders (writing,
  deleting, moving, cutting short, linking; with `open`, `os`, `shutil` and `h5py`), and reading or
  changing LBD's own files (its settings, its database, the running viewer's token) or connecting
  to LBD Viewer itself. Compiled code and programs the plugin starts can get around it ([what it
  doesn't see](rules.md#the-data-rules)).

Agreements (the author's; checked where LBD can, not enforced):

- not changing the labels, the Library, saved views, presets or settings: LBD hands a plugin no
  way to change them, and the file watcher refuses LBD's own folders and connection, but compiled
  code could get around that;
- reading only the files LBD hands it, unless it declares more (`[declares] files`; not checked);
- using the internet only if it declares it (`[declares] network`); use without `uses = true` is
  logged as a warning, not stopped. The `hosts` it names are shown, not checked;
- a plugin never calls, imports or reads another plugin: no plugin needs another, for now
  (`requires_plugins` is refused);
- a plugin's own page sends nothing through WebRTC (the browser lets that through: no security
  header can refuse it).

## The names a plugin imports

A plugin imports only `lbd.plugins` (and the public names of `lbd` and `lbd.plot`):

| Name | What it is |
|---|---|
| `Grid`, `Quantity` | data as Explore shows it: traces × points, with labels and units |
| `PlotData` | what a drawing part gets: each value the view draws, as a `Grid` by name |
| `Analysis`, `Number`, `Curve`, `Mark` | an analysis's results: numbers, curves and marks LBD draws, and notes |
| `Output` | a converter's new file: a dataset LBD saves, with a suggested name |
| `FileResults`, `MetaProposal` | results to keep in a file, changes to its metadata: LBD writes them after the user confirms |
| `Count` | a counting rule a status item's function hands back: a title and a Library search, counted by LBD |
| `Context` | a call's settings (read-only), temporary and cache folders, progress, Stop, warnings, the seed |
| `PluginError` | a failure for the user to read; any other exception is a fault in the plugin |
| `PluginWarning`, `Cancelled` | a warning with the plugin's name; raised after Stop |
| `log` (a `PluginLog`) | the plugin's own lines in its log: `log.info(...)`, Trace to Error |

Every name, with its fields and methods: the [`lbd.plugins` reference](reference.md).

A plugin's function gets its data and parameters, and a `Context` if it asks for one:

```python
import numpy as np
from lbd.plugins import Analysis, Grid, Mark, Number, PluginError, Quantity


def mean_level(grid: Grid, *, skip_points: int = 0):
    """An analysis with `per_trace = true`: the mean of one trace, after its first points."""
    a = grid.a[0, skip_points:]
    if np.isfinite(a).sum() == 0:
        raise PluginError(f"no points left after skipping {skip_points}; skip fewer")
    mean = float(np.nanmean(a))
    return Analysis(numbers=[Number("mean", mean, unit=grid.value.unit)],
                    marks=[Mark(y=mean, label="mean")])


grid = Grid(a=np.array([[1.0, 2.0, 3.0]]), x=np.array([0.0, 1.0, 2.0]),
            value=Quantity("signal", "V"), xq=Quantity("time", "s"))
print(mean_level(grid, skip_points=1))
```

Its manifest part declares the number it returns, so LBD can make the results table first:

```toml
[[contributions.analyses]]
name = "mean_level"
title = "Mean level"
function = "lbd_example.analysis:mean_level"
per_trace = true
results = [{ name = "mean", title = "Mean", unit_from = "value" }]
parameters.skip_points = { type = "integer", title = "Points to skip", minimum = 0, default = 0 }
```

## In scripts: `lbd.plugins.use`

`import lbd` and `import lbd.plot` load no plugin. A file whose saved view uses a plugin's plot
type is drawn by `lp.plot` without it, and said once, until the script asks for that plugin:

<!-- no-check -->
```python
import lbd.plot as lp
import lbd.plugins

lbd.plugins.use("lbd-demo")        # the lbd-demo installed in this Python; checked first
fig = lp.plot("sweep.lbd")
```

(Not run by the docs check: it needs a plugin installed in the Python that runs it.)

`use` finds the plugin among the packages installed in the Python that runs the script (never in
LBD's plugin folder: that is the app's), checks it as the viewer does and loads the code of its
drawing parts (plot types, drawing additions, axis formats, plot options). It raises
`lbd.plugins.PluginUnavailable` with the reason when it can't. Its other contributions are plain
functions you may call yourself.

With the environment variable `LBD_NO_PLUGINS=1`, plugins are turned off in LBD's processes and
scripts: `use` refuses.

## Installing `lbd.plugins`

`lbd.plugins` is part of the `lbd` package; finding plugins and reading manifests needs the extra
`plugins` (pydantic, and `tomli` on Python 3.9 and 3.10). `lbd[plugins]` means the `lbd` package
with that extra; `lbd` isn't on PyPI, so it comes from LBD's own wheel, as below.

--8<-- "docs/developers/plugins/_get-the-tools.md"
