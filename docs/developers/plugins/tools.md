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

They come with the `lbd` package and its `plugins` extra (`pip install "lbd[plugins]"`,
[Installing `lbd.plugins`](index.md#installing-lbdplugins)); `dev` also needs LBD Viewer. `lbd
plugin <tool> --help` lists each tool's options. The `<folder>` of `dev` and `bundle` may be left out: it
is then the folder you are in.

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
| `tests/test_lbd_peak_area.py` | three tests with `lbd.plugins.testing` |
| `README.md`, `.gitignore` | what to try next; what git leaves out |

The id is the package's name: `lbd-` and then lowercase words joined by `-`; the Python package is
the id with `_` (`lbd_peak_area`). The name LBD shows is made from the id unless `--name` gives
it. The project needs the LBD it was made with or a newer one (`requires_lbd`). A folder that
exists and holds files is never written into.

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
`FAILED` with what went wrong, or `skipped` with the reason. The exit status is 0 when no check
failed and 1 when one did, so it fits a CI job:

```text
lbd plugin check: lbd-peak-area
  ok      manifest: lbd-plugin.toml read and checked; found through its project folder's pyproject.toml (as lbd-view --plugin-dev loads it)
  ok      requires_lbd: needs LBD >=3.2; this is LBD 3.2.0
  ok      package: lbd-peak-area 0.1.0, plugin API 1
  ok      import lbd_peak_area.analysis: 0.00 s, no side effects
  ok      analyses/mean: an Analysis with mean, spread (0.00 s)
The calls ran in a process of the plugin's own, as LBD Viewer runs them; LBD Viewer's worker itself wasn't started (its file watcher isn't here: the files given were compared afterwards).
0 failed, 5 ok, 0 skipped. (2 s)
```

In order, it checks:

1. **The manifest**, read as LBD Viewer reads it: every key known, each problem with its place in
   the file. The line says how it was found: through the project's `pyproject.toml`, or for an
   installed plugin through the package's file list (`RECORD`) or its folder.
2. **`requires_lbd`** against this LBD, and the package's plugin API. A plugin this LBD wouldn't
   load isn't called.
3. **The files the manifest names** (an icon, a page): each in the package.
4. **Importing each module** the manifest names: at most 20 s, and with no side effects. An
   import that prints, writes or opens a file, connects to another computer, starts a program or
   a thread fails: importing should only define the module's names.
5. **Each contribution, called** in the plugin's own process as LBD Viewer calls it, on LBD's
   sample data: an operation or analysis gets a grid, a file action or exporter a sample `.lbd`
   file, a drawing part draws that file with `lbd.plot`, and so on. Its parameters get their
   defaults (or what LBD fills in: a file, a range). What it answers is checked as LBD checks it
   (an analysis gives an `Analysis` with only the numbers its manifest declares, an operation a
   `Grid`, ...). A call also fails when:
    - it raises anything but a `PluginError`, or takes longer than its kind's time limit
      ([How they run](rules.md)), or its process ends;
    - it changes or removes the file it was given;
    - it connects to another computer and the manifest declares no internet use;
    - it is an operation or analysis and it looks at the plugin's settings (anything that
      changes a result is a parameter).
6. **A converter's or reader's files, read in every programming language** whose LBD module is
   there (with its program, for MATLAB or Julia) in an LBD source checkout. A language that isn't
   installed is skipped, never failed. `--no-languages` leaves this out.

A converter or reader needs a file of its own format: `check` takes every file in the project's
`tests/` folder (test data, say `tests/data/run1.csv`), and `--sample FILE` adds more. Without one,
its line is `skipped`, saying where to put one. A part that answers a `PluginError` on LBD's sample
file is called again with the plugin's own `.lbd` files (those in `tests/`, and a converter's
output), so an exporter for one kind of file is checked on that kind.

What a call does in LBD Viewer that `check` can't see: its file watcher, the Output log and the
Jobs list. `check` compares the files it gave instead, and the report says so in its last lines.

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
lbd plugin dev lbd-peak-area                 # the same as: lbd-view --plugin-dev lbd-peak-area
lbd plugin dev lbd-peak-area --port 8790 data
```

It starts a separate LBD Viewer with the plugin loaded from its project folder: no installing, the
plugin on for that run and marked development, its Debug lines printed in the terminal
([The log, and debugging](log-and-debugging.md)). Options after the folder go to `lbd-view` (a
data folder, a port). A change to the plugin's code is used when its process starts again: turn
the plugin off and on in **Settings → Plugins**.

Without LBD Viewer in this Python, nor `lbd-view` on the PATH, `dev` says so and how to get it
(LBD's installer, or `pip install lbd-viewer` in that Python).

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
3. With `--include-deps`, the packages it lists in `pyproject.toml` (`dependencies`) are
   downloaded as wheels for this computer's system and Python version, and put in the bundle too,
   so it adds without the internet. Packages LBD itself has (numpy, matplotlib, h5py, ...) are
   left out: LBD never replaces its own. Downloading needs the internet and pip (this Python's,
   or run by uv).
4. The bundle is written as `dist/<id>-<version>.lbdplugin` in the project, or `--out`.

Without `--include-deps`, a plugin that lists packages is still added: LBD Viewer downloads those
it doesn't have when it adds the plugin. A bundle with `--include-deps` is for this computer's
kind of system and Python; for another kind, make the bundle there.

## `lbd.plugins.testing`

A call in LBD Viewer runs in the plugin's own process: the arguments go there as JSON values and
arrays, and the answer comes back the same way ([How they run](rules.md)). `lbd.plugins.testing`
makes the same calls in a plugin's own tests, with the data LBD hands a plugin.

**The data**, the same numbers every time:

| Name | What it is |
|---|---|
| `curve()` | a `Grid` of one trace: a peak at 3 s, 201 points from 0 to 6 s, in V |
| `traces(n=3)` | `n` such traces, along a `Repeat` axis |
| `heatmap()` | 21 traces along a field in T, as a heatmap |
| `complex_traces(n=3, form="abs")` | complex values, with the complex form chosen in Explore |
| `sample_file(folder, name="sample.lbd")` | an `.lbd` file with a value of each shape (1-D, 2-D, complex, a map, a single number) |
| `context(plugin_id, plugin_version, *, settings, seed, temp_dir, cache_dir)` | a `Context` made as LBD makes one; outside LBD, progress does nothing and warnings are Python warnings |

**`Plugin(folder)`** (a project folder, or the id of a plugin installed in this Python) starts the
plugin's own process at its first call, and again after a crash or a time limit. `with Plugin(...)
as plugin:` ends it afterwards. `plugin.call("<kind>/<name>", **arguments)` calls one
contribution as LBD's worker does:

- its parameters checked against the manifest (a wrong value raises `ValueError`; one not given
  gets the manifest's default);
- the plugin's settings in `ctx.settings`: its manifest's defaults, or `settings={...}`;
  operations and analyses get none;
- `seed=` for a contribution that declares `random = true` (default 1);
- the kind's time limit (`limit=` seconds to change it);
- a converter's or reader's datasets written as `.lbd` files by LBD's writer and read back.

It returns a `Called`: `value` (the answer, after the trip between the processes), `files`,
`warnings`, `lines` (its log lines and what it printed), `progress`, `rows`, `seconds`, and what LBD
looks at (`settings_read`, `hosts`, `programs`, `written`). A `PluginError` the plugin raises is
raised again with its words; any other failure raises `CallFailed`, whose `kind` says how
(`"fault"` with the plugin's `traceback`, `"load"`, `"timeout"`, `"crash"`, `"bad result"`: an
answer LBD can't take, such as a set or a masked array).

```python
import tempfile
from pathlib import Path

import numpy as np
import pytest

from lbd.cli import main
from lbd.plugins import PluginError
from lbd.plugins.testing import Plugin, curve

parent = Path(tempfile.mkdtemp())
main(["plugin", "new", "lbd-peak-area", "--in", str(parent)])      # lbd plugin new lbd-peak-area
project = parent / "lbd-peak-area"

grid = curve()
with Plugin(project) as plugin:
    called = plugin.call("analyses/mean", grid=grid)
    with pytest.raises(PluginError, match="choose a wider range"):
        plugin.call("analyses/mean", grid=curve().with_values(np.full((1, 201), np.nan)))

mean, spread = called.value.numbers
assert mean.name == "mean" and mean.unit == "V"
assert mean.value == pytest.approx(np.mean(grid.a[0]))
print(f"mean {mean.value:.4f} {mean.unit}, spread {spread.value:.4f} {spread.unit} ({called.seconds:.2f} s)")
```

Test the plugin's functions directly too: they are plain Python functions, and a direct call is
the quickest test ([Testing a plugin](testing.md)). The project `lbd plugin new` makes has both
kinds; so do the example plugins' tests (`examples/plugins/*/tests/` in LBD's repository).
