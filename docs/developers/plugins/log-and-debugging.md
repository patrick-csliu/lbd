---
search:
  boost: 0.3
---
# The plugin's log, and debugging

Every plugin has a log of its own. LBD writes it, so a plugin can't forget to: what each call was
asked, how long it took and how it ended, with the traceback of a failure; what the plugin printed;
and the plugin's own lines through `lbd.plugins.log`. The Output panel shows it as a view of its
own. How a plugin runs and fails: [How they run, and the rules](rules.md).

## The plugin's own lines: `lbd.plugins.log`

```python
import logging

import lbd
import numpy as np
from lbd.plugins import Context, PluginError, log


def peak(y, ctx):
    """An analysis: the index of the largest value."""
    log.debug("looking at %d points", len(y))           # written only with Write Debug or --plugin-dev
    if len(y) < 3:
        raise PluginError("fewer than 3 points; choose a wider range")
    i = int(np.argmax(y))
    log.info("peak at index %d", i)
    return i


# outside LBD (a test, a notebook) the lines go to Python's logging, the logger "lbd.plugins"
logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(name)s: %(message)s")
ctx = Context(plugin_id="lbd-peak", plugin_version="0.1.0", lbd_version=lbd.__version__)
print(peak(np.array([0.0, 2.0, 5.0, 1.0]), ctx))       # 2
```

The levels are LBD's, from the finest: `log.trace`, `log.debug`, `log.info`, `log.warning`,
`log.error`. A line is plain text; `%`-style arguments as in Python's `logging`. A warning in the
log is only for the log: to tell the user, use `ctx.warn(...)`, which LBD shows with the result
(and also writes in the log).

What the plugin prints goes into its log too: standard output as Info, standard error as Warning,
one line each.

## What LBD writes

The log is `plugin.log` in the plugin's own folder of LBD's local data,
`<local data>/plugins/<id>/plugin.log` (removed with the plugin), plain text in the same format as
LBD's own log. It holds at most 1 MB plus one older file (`plugin.log.1`).

```text
2026-12-04 14:03:11.180 INFO [LBD 3.2.0] [lbd-peak 0.1.0] [LBD] [call 17] asked: analyses/peak (Peak) with parameters range; array y (float64, (4001,)) on sweep.lbd
2026-12-04 14:03:11.204 INFO [LBD 3.2.0] [lbd-peak 0.1.0] [plugin] [call 17] peak at index 2210
2026-12-04 14:03:11.206 INFO [LBD 3.2.0] [lbd-peak 0.1.0] [LBD] [call 17] worked in 0.026 s
```

Each line: the time, the level, LBD's version, the plugin and its version, who wrote it (`[plugin]`:
the plugin itself; `[LBD]`: LBD about the plugin), the call it belongs to, and the text. A
traceback continues on indented lines below its line. LBD writes:

| When | Its line |
|---|---|
| a call is asked | `asked: <kind>/<name> (<title>)` with its parameters by name and its arrays by name, type and shape |
| it ends | `worked in … s` (and its warnings, one line each), `failed (<how>) after … s: <the message>` with the traceback, a time limit, or **Stop** |
| the plugin is added, turned on or off, removed | `added from …`, `turned on (…)`, `turned off` (also in LBD's own log) |
| it can't be used | `can't be used: <why>`, once per viewer start (also in LBD's own log) |
| the viewer starts with `--plugin-dev` | `loaded for development (--plugin-dev) from <folder>` |

LBD's own lines never hold data values: a call's parameters are named, not shown, and its arrays
only by type and shape. What a plugin writes itself is the plugin's responsibility: don't log
values of the user's data.

The call id ties the lines of one call together: the lines the plugin writes while a call runs
carry that call's id, also those written after **Stop** asked it to end. A line written between
calls (from a thread of the plugin's own) carries none.

## Debug and Trace: Write Debug

LBD writes a plugin's lines from Info up. Debug and Trace lines are written too:

- with **Write Debug** for that plugin: in the Output panel, on the plugin's view, **Levels** ▾ →
  **Write Debug** (kept in LBD's settings, `settings.json`'s `plugins` group, from then on);
- for the plugins given with `--plugin-dev` (only those: another plugin of the same viewer logs
  as usual).

The panel's **Levels** ▾ then chooses which of the written lines show.

## `--plugin-dev`: the log in the terminal

```bash
lbd plugin dev examples/plugins/lbd-hello
```

(or `lbd-view --plugin-dev examples/plugins/lbd-hello`; with scratch settings folders, in bash or
PowerShell: [Your first plugin](first-plugin.md#6-load-it-into-a-viewer)).

A viewer started with `--plugin-dev` also prints the lines of the plugins given there to the terminal it was started from, Debug and
Trace included, in the log's format (the lines of other plugins stay in their logs). A change to the plugin's code is used when its process starts again: turn
the plugin off and on (or wait for its process to end after 10 minutes without calls).

## In the Output panel

The [Output panel](../../viewer/output.md) (≣ **Output** in the status bar) has a view per plugin
with a log, named as the plugin, after *Your files and actions* and *LBD*; *All* mixes every log
by time. On a plugin's view:

- each line shows the plugin and its version, `[plugin]` or `[LBD]`, and `[call N]`: a click on the
  call shows only that call's lines (**Show every call** shows all again);
- after a plugin's failure, **Show in Output** opens the plugin's view on that call (the link is
  in the message about the failure, where the plugin's part is);
- the folder button opens the plugin's log folder, and **Report** writes the plugin's version into
  the text for its author.

The failure itself is also a line in LBD's own log (cause *a plugin*), seen in *All*.
