---
search:
  boost: 0.3
---
# Tools for plugin authors

`lbd`'s command line has four tools for writing a plugin, and `lbd.plugins.testing` has what a
plugin's own tests need:

| Tool | What it does |
|---|---|
| [`lbd plugin new <id>`](#lbd-plugin-new) | makes a plugin project from LBD's template |
| [`lbd plugin check <folder>`](#lbd-plugin-check) | checks the plugin as LBD will use it, one line per check |
| [`lbd plugin dev <folder>`](#lbd-plugin-dev) | starts LBD Viewer with the plugin loaded from its folder |
| [`lbd plugin bundle <folder>`](#lbd-plugin-bundle) | makes one `.lbdplugin` file to pass around |
| [`lbd.plugins.testing`](#lbdpluginstesting) | the data LBD hands a plugin, and calls made as LBD makes them |

What they need:

--8<-- "docs/developers/plugins/_get-the-tools.md"

`lbd plugin <tool> --help` lists each tool's options. The `<folder>` of `dev` and `bundle` may be
left out: it is then the folder you are in.

## `lbd plugin new`

```bash
lbd plugin new lbd-peak-area                 # in the folder the project goes into
lbd plugin new lbd-peak-area --in projects --name "Peak area"
```

It makes the folder `lbd-peak-area` with a plugin that works as it is:

| File | What it holds |
|---|---|
| `pyproject.toml` | the package (`lbd-peak-area`, version 0.1.0) and the `lbd.plugins` entry point that names the manifest |
| `src/lbd_peak_area/lbd-plugin.toml` | the manifest: one analysis, its parameter, what the plugin declares |
| `src/lbd_peak_area/analysis.py` | the analysis: the mean and spread of a trace |
| `tests/test_lbd_peak_area.py` | three tests: two of the function itself, one through `lbd.plugins.testing.Plugin` |
| `README.md`, `.gitignore` | what to try next; what git leaves out |

The id is the package's name: `lbd-` and then lowercase words joined by `-`; the Python package is
the id with `_` (`lbd_peak_area`). The name LBD shows is made from the id unless `--name` gives
it; a name with `\`, `"` or a line break is refused (it is written into the project's files as it
is). The project needs the LBD it was made with or a newer one (`requires_lbd`), and the Pythons
LBD Viewer runs on (`requires-python`): a plugin runs in LBD Viewer's Python. A folder that exists
and holds files, or a file of that name, is never written into.

The made project passes `lbd plugin check` and its own tests (`python -m pytest tests` in the
project). From there, change the analysis or add contributions to the manifest
([The manifest](manifest.md), [Kinds of contributions](kinds/index.md)), and run `lbd plugin
check` after each change.

## `lbd plugin check`

```bash
lbd plugin check lbd-peak-area               # a project folder
lbd plugin check lbd-peak-area --sample data/run1.csv --timeout 20
lbd plugin check lbd-fit                     # a plugin installed in this Python, by its id
```

It checks the plugin as far as LBD can without a viewer and prints one line per check: `ok`,
`FAILED` with what went wrong, `skipped` with the reason, or `warning`. The exit status is 0 when
no check failed and 1 when one did, so it fits a CI job. A `warning` doesn't fail the check: an
installed copy of the plugin's package (an earlier `pip install .`) that LBD's process would import
instead of the project's source, because the project's folder comes after the installed packages;
it names both places and how to remove the copy (`pip uninstall`, or `pip install -e` the project):

```text
lbd plugin check: lbd-peak-area
  ok      manifest: lbd-plugin.toml read and checked; found through its project folder's pyproject.toml (as lbd-view --plugin-dev loads it)
  ok      requires_lbd: needs LBD >=3.2; this is LBD 3.2.0
  ok      package: lbd-peak-area 0.1.0, plugin API 1
  ok      packages: it lists none
  ok      import lbd_peak_area.analysis: 0.00 s, no side effects
  ok      analyses/mean: an Analysis with mean, spread (0.00 s)
The calls ran in a process of the plugin's own, as LBD Viewer runs them, with LBD's file watcher; LBD Viewer itself wasn't started.
0 failed, 6 ok, 0 skipped. (2 s)
```

In order, it checks:

1. The manifest, read as LBD Viewer reads it: every key known, each problem with its place in
   the file. The line says how it was found: through the project's `pyproject.toml`, or for an
   installed plugin through the package's file list (`RECORD`) or its folder.
2. `requires_lbd` against this LBD, and the package's plugin API. A plugin this LBD wouldn't
   load isn't called.
3. The packages it lists (`dependencies`), by LBD Viewer's own rules for adding a plugin: one
   LBD itself has in a version the plugin doesn't accept, or one given by its address
   (`pkg @ https://…`), fails, as LBD Viewer wouldn't add the plugin. LBD's versions are those of
   the installed LBD Viewer app when it is on this computer, otherwise this Python's.
4. The files the manifest names (an icon, a page): each in the package. A project folder needs
   its version written in `pyproject.toml` (`version = "0.1.0"`): one made at build time
   (`dynamic = ["version"]`) is read only from a built wheel, so `check`, `dev` and `bundle` say
   to write it there.
5. Importing each module the manifest names: at most 20 s, and with no side effects. An
   import that prints, writes or opens a file, connects to another computer, starts a program or
   a thread fails: importing should only define the module's names.
6. Each contribution, called in the plugin's own process as LBD Viewer calls it, on LBD's
   sample data: an operation or analysis gets a grid, a file action or exporter a sample `.lbd`
   file, a drawing part draws that file with `lbd.plot`, and so on. Its parameters get their
   defaults (or what LBD fills in: a file; for a range or point, where LBD's form starts it,
   `x-lbd-default`). What it answers is checked as LBD checks it
   (an analysis gives an `Analysis` with only the numbers its manifest declares, an operation a
   `Grid`, ...). A call also fails when:
    - it raises anything but a `PluginError`, or takes longer than its kind's time limit
      ([How they run](rules.md)), or its process ends;
    - LBD's file watcher refuses what it does: a write into a file it was given or that file's
      folder, as in LBD Viewer;
    - it connects to another computer and the manifest declares no internet use;
    - it is an operation or analysis and it looks at the plugin's settings (anything that
      changes a result is a parameter).
7. A converter's files, read in every programming language whose LBD module is there (with its
   program, for a language that needs one). This needs `lbd` run from an LBD source checkout
   (installed with `-e`, or LBD's own `uv sync`), where the languages' readers are: then each
   language's reader first reads LBD's own sample file, and one that can't (its program isn't
   installed, or doesn't start) is `skipped` with the reason, never failed. Each reading may take
   60 s. With `lbd` installed from its wheel the line is `skipped`, saying so (Python read the
   files already, in step 6). `--no-languages` leaves this out.

`check` really runs each part, once, with its parameters' defaults and copies of sample files in a
scratch folder: a command, action or automation that sends, deletes or starts something does so.
A part with a parameter that has no default (`default`, or for a range or point `x-lbd-default`)
is `skipped`, saying "needs" and the parameter: `check` never fills one in, not even with a
choice's first value. So give a parameter no default when a part shouldn't run unasked. As in
LBD Viewer, long work (a command, action, converter, exporter, file action or automation) has no
time limit and runs as long as it takes. `--timeout SECONDS` caps every call, long work too; a
call it ends fails with "stopped by --timeout", the limit LBD itself would give it, and what to
do.

A converter or reader needs a file of its own format: `check` takes every file in the project's
`tests/` folder (test data, say `tests/data/run1.csv`), and `--sample FILE` adds more. Without one,
its line is `skipped`, saying where to put one. A part that answers a `PluginError` on LBD's sample
file is called again with the plugin's own `.lbd` files (those in `tests/`, and a converter's
output), so an exporter for one kind of file is checked on that kind.

What a call does in LBD Viewer that `check` can't see: the Output log and the Jobs list. The
report's last lines say how the calls ran.

The same checks from Python, for a test of your own (`check` returns the report's lines):

```python
import tempfile
from pathlib import Path

from lbd.cli import main
from lbd.plugins.checking import FAILED, check

parent = Path(tempfile.mkdtemp())
main(["plugin", "new", "lbd-peak-area", "--in", str(parent)])      # lbd plugin new lbd-peak-area
project = parent / "lbd-peak-area"

lines = check(project, languages=False)
for line in lines:
    print(line)                                                     # as the command prints them
assert not [line for line in lines if line.status == FAILED]
```

LBD's own tests run `lbd plugin check` on LBD's test plugin and on every example plugin, in every
run.

## `lbd plugin dev`

```bash
lbd plugin dev lbd-peak-area                 # runs: lbd-view --plugin-dev lbd-peak-area
lbd plugin dev lbd-peak-area --port 8790 data
lbd plugin dev lbd-peak-area --dev           # port 8765, session code "dev"
```

It runs `lbd-view --plugin-dev <folder>`: a separate LBD Viewer with the plugin loaded from its
project folder. No installing; the plugin is on for that run and marked development, and its Debug
lines are printed in the terminal ([The log, and debugging](log-and-debugging.md)). The viewer
opens your browser at its own address (not with `--dev` or `--no-browser`), and `dev` prints that
address with its session code (with `--dev` too), to open it again. The folder comes first;
everything after it goes to `lbd-view` as it is (a data folder, `--port`, `--dev`,
`--no-browser`). A change to the plugin's code is used when its process starts again: turn the
plugin off and on in **Settings → Plugins**. `dev` ends when the viewer ends. When the plugin's
package is also installed elsewhere (a stale copy the plugin's process would import instead of the
source), the viewer says so at the start, as `check` does, in the plugin's log and the terminal.

The viewer uses your own settings, data folders and Library, unless you set `LBD_CONFIG_DIR` (and
`LBD_RUNTIME_DIR`) to scratch folders ([Your first plugin](first-plugin.md#6-load-it-into-a-viewer)):

- When another LBD Viewer is running on the same settings (whatever its `LBD_RUNTIME_DIR`), `dev`
  (and `lbd-view --plugin-dev` too) doesn't start one beside it (two viewers on one Library could
  both write its files and its database) and says so. Stop that viewer first (`lbd-view --stop`),
  or give this one scratch settings with `LBD_CONFIG_DIR`.
- When another LBD Viewer is running (on the same `LBD_RUNTIME_DIR`), the development viewer
  runs beside it and leaves it as the viewer files you double-click (and `lbd-view <file>`) go
  to; its first lines say so. With none running, the development viewer is that viewer until it
  ends.

`dev` uses LBD Viewer from this Python, else `lbd-view` on the PATH, else the app LBD's installer
put on this computer. Without any of them, it says so and how to get it: LBD's installer, or LBD's
two wheels installed with `uv tool install`
([Without the app: Python packages](../../getting-started/install.md#without-the-app-python-packages)).

## `lbd plugin bundle`

```bash
lbd plugin bundle lbd-peak-area              # dist/lbd-peak-area-0.1.0.lbdplugin in the project
lbd plugin bundle lbd-peak-area --include-deps
lbd plugin bundle lbd-peak-area --out shared/peak-area.lbdplugin
```

It makes the plugin's bundle: one `.lbdplugin` file that LBD Viewer adds with **Settings →
Plugins → Add a plugin…** ([Packaging](packaging.md)). Nothing is published anywhere: the file is
yours to pass on.

1. The project is read as LBD reads it; a manifest LBD can't use stops it, with the problem
   (`lbd plugin check` says more).
2. The plugin's wheel is built with `uv build` (or `python -m build` without uv) and checked: it
   holds the manifest its entry point names, with the project's version.
3. With `--include-deps`, the packages it lists in `pyproject.toml` (`dependencies`) are put in
   the bundle too, so it adds without the internet:
    - packages LBD itself has (numpy, matplotlib, h5py, ...) are left out first: LBD never
      replaces its own. One the plugin needs in a version LBD doesn't have stops the bundle, as
      LBD Viewer wouldn't add it. What LBD has is read from the LBD Viewer app installed on this
      computer (the list of packages it holds), never from the Python that runs the command: yours
      may hold packages the app doesn't;
    - without LBD Viewer installed here (or with one older than 3.2, which has no such list),
      what the app holds isn't known: every package it lists, and what those need, goes in the
      bundle but `lbd` itself, and it says so. LBD Viewer leaves out those it holds when the
      plugin is added, so the bundle still adds offline; it is only larger;
    - the versions of the rest, and of what they need, are chosen to fit LBD's own: the installed
      LBD Viewer app's, otherwise this Python's (the closest known);
    - they are downloaded as wheels for LBD Viewer's Python (3.12) on this computer's system.
      `--platform TAG` (repeatable, a pip platform tag such as `win_amd64`,
      `macosx_11_0_arm64` or `manylinux2014_x86_64`) adds wheels for other systems.

   It says which packages it left out and for which systems it downloaded. Downloading needs the
   internet and pip (this Python's, or run by uv).
4. The bundle is written as `dist/<id>-<version>.lbdplugin` in the project, or `--out` (a name
   ending in `.lbdplugin`).

Without `--include-deps`, a plugin that lists packages is still added: LBD Viewer downloads those
it doesn't have when it adds the plugin. A package with no wheel for a system the bundle was made
for is downloaded there instead.

## `lbd.plugins.testing`

A call in LBD Viewer runs in the plugin's own process: the arguments go there as JSON values and
arrays, and the answer comes back the same way ([How they run](rules.md)). `lbd.plugins.testing`
makes the same calls in a plugin's own tests, with the data LBD hands a plugin.

The data, the same numbers every time:

| Name | What it is |
|---|---|
| `curve()` | a `Grid` of one trace: a peak at 3 s, 201 points from 0 to 6 s, in V |
| `traces(n=3)` | `n` such traces, along a `Repeat` axis |
| `heatmap()` | 21 traces along a field in T, as a heatmap |
| `complex_traces(n=3, form="abs")` | complex values, with the complex form chosen in Explore |
| `sample_file(folder, name="sample.lbd")` | an `.lbd` file with a value of each shape (1-D, 2-D, complex, a map, a single number) |
| `context(plugin_id, plugin_version, *, settings, seed, temp_dir, cache_dir, on_summary)` | a `Context` made as LBD makes one; outside LBD, progress does nothing and warnings are Python warnings; `on_summary(rows, name)` gets each `ctx.save_summary` (without it, `save_summary` is refused) |

`Plugin(folder)` (a project folder with one plugin, or the id of a plugin installed in this
Python) starts the plugin's own process at its first call, and again after a crash or a time
limit. `with Plugin(...) as plugin:` ends it afterwards. `plugin.call("<kind>/<name>",
**arguments)` calls one contribution as LBD Viewer's worker does, with the same code:

- its parameters checked against the manifest (a wrong value raises `ValueError`; one not given
  gets the manifest's default); an analysis's grid cut to its `x-lbd-crop` ranges, and too few or
  too many points refused (`ValueError`), as Explore does;
- arrays arrive read-only, and a file given as a `Path` or as text arrives as text (a converter's
  or reader's `path` as a `Path`), as in LBD;
- the plugin's folder is last on `sys.path`, and LBD's file watcher runs: a write into a file the
  call was given, or into that file's folder, is refused (`Called.refused`);
- the plugin's settings in `ctx.settings`: its manifest's defaults, or `settings={...}`;
  operations and analyses get none;
- `seed=` for a contribution that declares `random = true` (default 1);
- importing its module may take 20 s (`IMPORT_LIMIT`), then the kind's time limit starts
  (`limit=` seconds to change it). Long work (a command, action, converter, exporter, file action
  or automation) has no limit, as in LBD Viewer;
- a converter's or reader's datasets written as `.lbd` files by LBD's writer and read back. They
  are removed when the `Plugin` ends; `Plugin(folder, out=folder)` keeps them there. A converter
  is called with its file as `path`, `plugin.call("converters/my_table",
  path=Path("tests/data/run1.csv"))`, and the answer's `files` are the `.lbd` files written.

It returns a `Called`: `value` (the answer, after the trip between the processes), `files`,
`warnings`, `lines` (its log lines and what it printed), `progress`, `rows`, `summaries` (what
`ctx.save_summary` asked for, not written: the way to test a summary file), `seconds`, and what
LBD looks at (`refused`, `settings_read`, `settings_file`, `hosts`, `programs`, `written`). A
`PluginError` the plugin raises is raised again with its words; any other failure raises
`CallFailed`, whose `kind` says how (`"fault"` with the plugin's `traceback`, `"load"`,
`"timeout"`, `"crash"`, `"cancelled"`, `"bad result"`: an answer LBD can't take, such as a set or a
masked array).

The plugin's process is started as a new Python, which imports the script that made the `Plugin`.
In a script (not a test), put the calls under `if __name__ == "__main__":`, or every process starts
them again.

```python
import tempfile
from pathlib import Path

import numpy as np
import pytest

from lbd.cli import main
from lbd.plugins.testing import Plugin, curve

parent = Path(tempfile.mkdtemp())
main(["plugin", "new", "lbd-peak-area", "--in", str(parent)])      # lbd plugin new lbd-peak-area
project = parent / "lbd-peak-area"

grid = curve()
with Plugin(project) as plugin:
    called = plugin.call("analyses/mean", grid=grid)
    with pytest.raises(ValueError, match="needs at least 2"):    # as Explore: too few points, not called
        plugin.call("analyses/mean", grid=curve().with_values(np.full((1, 201), np.nan)))

mean, spread = called.value.numbers
assert mean.name == "mean" and mean.unit == "V"
assert mean.value == pytest.approx(np.mean(grid.a[0]))
print(f"mean {mean.value:.4f} {mean.unit}, spread {spread.value:.4f} {spread.unit} ({called.seconds:.2f} s)")
```

Test the plugin's functions directly too: they are plain Python functions, and a direct call is
the quickest test ([Testing a plugin](testing.md)). The project `lbd plugin new` makes has both
kinds; so do the example plugins' tests (`examples/plugins/*/tests/` in LBD's repository).
