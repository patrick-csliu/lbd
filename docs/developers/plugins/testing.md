---
search:
  boost: 0.3
---
# Testing a plugin

A plugin's functions are plain Python functions, so most of a plugin is tested with ordinary
tests, without a viewer. This page goes from the quickest check to the whole plugin in a viewer:

1. [the functions](#the-functions-in-plain-tests), called in a test with data you made;
2. [the manifest](#the-manifest), read as LBD reads it;
3. [`lbd plugin check`](#lbd-plugin-check): everything LBD can check, in one command, for your CI;
4. [`lbd.plugins.testing`](#lbdpluginstesting): a call made the way LBD's viewer makes it;
5. [in a viewer](#in-a-viewer), started on the plugin's folder.

The commands are described in full in [Tools for plugin authors](tools.md).

## The functions, in plain tests

Make the data a function gets (a `Grid`, a path, a `Context`) and check what it returns. Test with
known results: data whose answer you know, and a tolerance you can explain (a position within
half a sample step, say). Test the failures too: a `PluginError` is what the user reads, so check
its words.

```python
import numpy as np
import pytest

import lbd
from lbd.plugins import Analysis, Context, Grid, Number, PluginError, Quantity


def mean_level(grid: Grid, *, skip_points: int = 0) -> Analysis:
    """The plugin's analysis: the mean of the trace, after its first points."""
    a = grid.a[0, skip_points:]
    if a.size == 0:
        raise PluginError(f"no points left after skipping {skip_points}; skip fewer")
    return Analysis(numbers=[Number("mean", float(np.nanmean(a)), unit=grid.value.unit)])


def trace(y):
    return Grid(a=np.atleast_2d(y), x=np.arange(len(y), dtype=float),
                value=Quantity("signal", "V"), xq=Quantity("time", "s"))


def test_the_mean_of_a_known_trace():
    (mean,) = mean_level(trace([9.0, 1.0, 2.0, 3.0]), skip_points=1).numbers
    assert mean.name == "mean" and mean.unit == "V"
    assert mean.value == pytest.approx(2.0)


def test_too_many_skipped_points_are_said():
    with pytest.raises(PluginError, match="skip fewer"):
        mean_level(trace([1.0, 2.0]), skip_points=5)


test_the_mean_of_a_known_trace()
test_too_many_skipped_points_are_said()
print("passed")
```

A function that takes `ctx` gets a `Context` you make yourself. Give it the plugin's settings as
the user would set them, and catch what it reports: progress, warnings, and **Stop**
(`cancelled`). A part that declares `random = true` gets its numbers from `ctx.rng`; give the
context a `seed`, and the same seed must give the same numbers:

```python
import numpy as np

import lbd
from lbd.plugins import Cancelled, Context


def noisy_mean(values, ctx):
    """A part with random numbers (random = true): its numbers come from ctx.rng."""
    ctx.progress(0, 1, "adding noise")
    if len(values) < 3:
        ctx.warn("fewer than 3 values: the mean is rough")
    return float(np.mean(values + ctx.rng.normal(0.0, 0.1, len(values))))


def context(**kw):
    return Context(plugin_id="lbd-mini", plugin_version="0.1.0", lbd_version=lbd.__version__, **kw)


said = []
a = noisy_mean(np.array([1.0, 2.0]), context(seed=7, on_warn=said.append))
b = noisy_mean(np.array([1.0, 2.0]), context(seed=7))
assert a == b                                # the same seed: the same numbers
assert said == ["fewer than 3 values: the mean is rough"]

try:
    noisy_mean(np.array([1.0, 2.0, 3.0]), context(seed=7, cancelled=lambda: True))
except Cancelled:
    print("Stop ends it")                    # ctx.progress raised Cancelled
```

A part that saves a summary file (`ctx.save_summary`, for commands, file actions, actions and
automations) needs a context that takes it: `Context(..., on_summary=...)` is given the rows and
the name, as LBD writes them after the call (`lbd.plugins.testing.context` takes `on_summary`
too). Without it, `save_summary` is refused, as for the kinds that can't save one:

```python
import lbd
from lbd.plugins import Context


def widths(files, ctx):
    """A file action that saves one row per file in a summary file."""
    ctx.save_summary([{"file": f, "width": 0.5} for f in files], "widths")


saved = []
ctx = Context(plugin_id="lbd-mini", plugin_version="0.1.0", lbd_version=lbd.__version__,
              on_summary=lambda rows, name: saved.append((name, rows)))
widths(["run1.lbd", "run2.lbd"], ctx)
[(name, rows)] = saved
assert name == "widths" and [r["file"] for r in rows] == ["run1.lbd", "run2.lbd"]
```

Through `lbd.plugins.testing.Plugin`, the summaries a call saved are in `Called.summaries`
([Tools for plugin authors](tools.md#lbdpluginstesting)).

Import the plugin's code from its `src` folder in your tests (with `pip install -e .` in the
plugin's project, or `sys.path`), never from an installed copy that might be older.

## The manifest

`lbd.plugins.discover` finds a plugin in a project folder and checks it as LBD Viewer does,
without importing any of its code: the manifest (every key known, every setting and parameter
a valid schema), the id, the plugin API, the LBD and the Python it needs. A test that it is usable
catches a typo in the manifest before any viewer does:

```python
from pathlib import Path

import lbd.plugins

project = Path("lbd-mini")
(project / "src" / "lbd_mini").mkdir(parents=True, exist_ok=True)
(project / "pyproject.toml").write_text('''
[project]
name = "lbd-mini"
version = "0.1.0"
requires-python = ">=3.11"

[project.entry-points."lbd.plugins"]
lbd-mini = "lbd_mini:lbd-plugin.toml"
''', encoding="utf-8")
(project / "src" / "lbd_mini" / "__init__.py").write_text("", encoding="utf-8")
(project / "src" / "lbd_mini" / "lbd-plugin.toml").write_text('''
lbd_plugin_api = 1
id = "lbd-mini"
name = "Mini"
requires_lbd = ">=3.2"
declares = { network = { uses = false }, files = { reads = "given" }, extra = { writes = false } }

[[contributions.analyses]]
name = "mean_level"
title = "Mean level"
function = "lbd_mini.calls:mean_level"
results = [{ name = "mean", title = "Mean", unit_from = "value" }]
''', encoding="utf-8")

(found,) = lbd.plugins.discover(dev_folders=[project], environment=False)
assert found.error is None, found.error
print(found, found.source)                   # lbd-mini 0.1.0 development
```

`found.error` says what is wrong, each problem with its place in the file. Because nothing is
imported, this test passes even though `lbd_mini/calls.py` doesn't exist yet: a function the
manifest names that can't be imported is found by `lbd plugin check`, or when the part is first
used.

## `lbd plugin check`

`lbd plugin check <path>` checks a plugin as far as LBD can, and prints a plain report, one line
per check, with exit status 0 when every check passed and 1 when one failed, so it fits a CI job:

- the manifest, and which way it was found;
- `requires_lbd` against this LBD, and the packages it lists against LBD's own;
- that importing the plugin's modules has no side effects;
- each contribution called on LBD's own test data, the way LBD's viewer calls it, with LBD's file
  watcher;
- a converter's output read back by every language module of an LBD source checkout, when `lbd`
  runs from one (a language whose program isn't installed is reported as skipped, never as a
  failure; with `lbd` installed from its wheel only Python reads it, and the line says skipped);
- that analyses and operations don't read the plugin's settings (anything that changes a result
  is a parameter).

It really runs each part once, on copies of sample files: a command that sends or deletes
something does so. A part with a parameter that has no default is skipped ("needs" and the
parameter), never run with a value `check` made up: give such a parameter no default. As in LBD Viewer,
long work has no time limit; `--timeout SECONDS` caps every call.

LBD's own tests run it on LBD's test plugin and on every example plugin, in every run. Its options
and its report: [Tools for plugin authors](tools.md).

## `lbd.plugins.testing`

A call in LBD's viewer doesn't hand your function Python objects: the arguments go to the
plugin's own process as JSON values and arrays, and the answer comes back the same way
([How they run](rules.md#where-the-code-runs)). A result that works in a plain test can still be
refused there (a set, an object of the plugin's own, a masked array). `lbd.plugins.testing` gives
a plugin's tests what LBD uses:

- a `Context` made as LBD makes it;
- grids of fixed made-up numbers (the same in every run, so a test can compare exact results);
- a call helper that runs a contribution the way the viewer's worker does, with the same code: its
  parameters checked against the manifest, an analysis's grid cut as Explore cuts it, the JSON and
  arrays across a pipe (arrays arrive read-only), LBD's file watcher, the same time limits (long
  work has none), the result checked as LBD checks it.

So a plugin's tests match what LBD does. Its names and examples:
[Tools for plugin authors](tools.md).

## In a viewer

The last step is the plugin in LBD Viewer itself: its parts in their places, its forms, its log.

```bash
lbd plugin dev examples/plugins/lbd-hello        # the same as: lbd-view --plugin-dev examples/plugins/lbd-hello
```

`lbd plugin dev <folder>` starts a separate LBD Viewer that loads the plugin from its folder
(`lbd-view --plugin-dev <folder>`): no installing, the plugin on for that run, Debug and Trace
lines written and printed in the terminal ([The log, and debugging](log-and-debugging.md)). A
change to its code is used when its process starts again (turn the plugin off and on).

A test can drive such a viewer through its HTTP API: start it with `--dev` (port 8765, session code
`dev`) and scratch settings folders, call a part with `POST /api/plugins/<id>/call`, and read the
answer ([Your first plugin](first-plugin.md#6-load-it-into-a-viewer), the
[HTTP API's plugin routes](../http-api-plugins.md)). The example plugins' tests do this for each
of their parts.

Before you share it, try the plugin as a user gets it: built as a wheel or a bundle, added with
**Add a plugin…** in the installed app (whose Python and packages are LBD's, not your development
environment's). See [Packaging](packaging.md).

## What LBD's examples test

The example plugins in LBD's repository have tests to copy from:

- `examples/plugins/lbd-fit/tests/test_lbd_fit.py`: every built-in model recovering known
  parameters from data with noise (a fixed seed) within its reported errors, sweeps and maps,
  users' fit scripts (and broken ones said with their file and line).
- `examples/plugins/lbd-fit/tests/test_lbd_fit_in_lbd.py`: each part called directly, in the
  plugin's own process as LBD calls it, and in a viewer (the background subtracted keeping missing
  values, the model curve on a figure, the metadata proposed from a kept fit and written only after
  confirming, the fit scripts setting checked, the status item's counts).
- `examples/plugins/lbd-textdata/tests/test_lbd_textdata.py`: a table read and written back to
  the same text, a wrong table said with its line, `lbd convert` making a known file, and each
  part in a viewer (the converter, the reader, the Library column, the automation, the page).

LBD's own test plugin, `tests/plugins/lbd-demo`, has an item in every place, for LBD's tests only;
`tests/plugins/lbd-crash` fails on purpose (a crash, a hang), to test how LBD says a plugin's
failure.
