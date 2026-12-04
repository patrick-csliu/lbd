---
search:
  boost: 0.3
---
# Plugins: how they run, and the rules

This page says how LBD Viewer runs a plugin's code, what happens when it fails or takes too long,
and which rules LBD enforces while it runs. What a plugin adds and how it is found are in the
[overview](index.md); its manifest in [the manifest reference](manifest.md).

## Where the code runs

Never in the viewer's server, and never in LBD's own drawing and preview workers. LBD starts:

- **the plugin's own process**, on the first use of anything the plugin adds, one per plugin.
  Every call of that plugin runs there: a command, an analysis, a converter, a view's items. Long
  work (calls without a time limit: converters, exporters, commands, actions) runs in a second
  process of the same plugin, so a conversion never blocks Explore. Two plugins never share a
  process. A process without calls for 10 minutes ends; turning the plugin off ends its processes
  at once.
- **a drawing process** for a figure whose saved view uses a plugin's drawing parts (plot types,
  drawing additions, axis formats, plot options). It loads exactly the plugins the view names. A
  figure is one matplotlib drawing, so these plugins meet in one process: their drawing parts are
  functions with a fixed signature, never free code. Previews never load a plugin: such a file is
  previewed without its saved view.

LBD and the plugin's process exchange only JSON values and arrays (numpy), never Python objects
or code: a call goes in, its progress, log lines and warnings come out while it runs, then its
answer. Arrays up to 1 MB go through the pipe between the processes; bigger ones through shared
memory, which both processes read, so a large grid isn't copied through the pipe.

## A call and its context

A plugin's function gets its arguments by name, and a `Context` if it takes an argument `ctx`:
the plugin's settings (read-only; none for operations and analyses), an empty temporary folder for
this call (deleted after it), its cache folder (kept), progress, **Stop** and warnings. Outside
LBD a plugin's function is an ordinary function: a test can make the context itself.

```python
import lbd
from lbd.plugins import Cancelled, Context


def count_to(n, ctx):
    """A long command: reports how far it is, and stops when the user presses Stop."""
    for i in range(n):
        ctx.progress(i, n, f"step {i + 1} of {n}")       # raises Cancelled after Stop
    ctx.warn("counted without looking at any data")
    return n


said = []
ctx = Context(plugin_id="lbd-count", plugin_version="0.1.0", lbd_version=lbd.__version__,
              on_progress=lambda done, total, text: said.append(text), on_warn=said.append)
print(count_to(3, ctx), said)

stopped = Context(plugin_id="lbd-count", plugin_version="0.1.0", lbd_version=lbd.__version__,
                  cancelled=lambda: True)
try:
    count_to(3, stopped)
except Cancelled:
    print("stopped")
```

What it returns are JSON values (numbers, text, lists, dicts), numpy arrays and the types of
`lbd.plugins` (`Grid`, `Quantity`, `Number`, `Curve`, `Mark`). Anything else (a set, an open file,
an object of the plugin's own) is refused: "LBD Demo 0.1.0 (Lorentz fit) gave an answer LBD can't
take: the result['fit'] is a lbd_demo.Model …".

What a plugin prints goes into its log (standard output as Info, standard error as Warning), each
line with the call it belongs to; so do its own lines through `lbd.plugins.log`.

## Time limits

| Call | Limit | Over the limit |
|---|---|---|
| The first import of the plugin's module | 20 s | "LBD Demo 0.1.0 failed to load: importing Lorentz fit's code took longer than 20 s. Try again …" |
| An operation | 10 s (the manifest's `seconds`, at most 60) | "LBD Demo 0.1.0 (Lorentz fit) took longer than 10 s and was stopped. LBD is fine and your data is unchanged; try again with less data, or turn the plugin off in Settings → Plugins."; its process is ended, the next call starts a new one, and the crash question below is asked |
| An analysis | 30 s (`seconds`, at most 300) | the same |
| A plot type, a drawing part | 60 s | "Drawing the figure of sweep.lbd with LBD Demo 0.1.0 took longer than 60 s and was stopped. …" |
| A view's items, a status item, an inspector tab | 10 s | the same as an operation |
| A converter, exporter, command, action | none | runs in the plugin's second process until it ends or is stopped (**Stop**, below). It should report progress (`ctx.progress`) at least every 30 s: where LBD shows the call's progress, a call quiet for longer is said "LBD Demo hasn't reported progress for 30 s". While one runs, another of the same plugin is refused at once: "… is busy with other long work. Wait for it to end, or stop it, then try again." |

A call over its limit has its process ended: Python can't stop a function in the middle, and
ending the process always works. Ending a plugin's process (a time limit, **Stop**, turned off,
the viewer stops) also ends the programs it started (`subprocess`), and theirs.

## Stop

**Stop** (for a call the page made: `POST /api/plugins/{id}/stop` with the call's number, see
[the HTTP API](../http-api-plugins.md)) sets the call's cancel flag: the plugin's next
`ctx.progress()` or `ctx.check_cancel()` raises `lbd.plugins.Cancelled`. Let it pass (it is a
`BaseException`, so `except Exception` doesn't catch it by mistake). A call still running 5 s
after Stop has its process ended. Either way the call ends as *stopped*, not as a failure; so
does a call whose process LBD ended for its own reasons (a newer copy of the plugin, idle).
Converters and exporters, once LBD runs them, hand their output to LBD, which writes it under a
temporary name and renames it only after success, so a stopped one will leave nothing
half-written.

## When a plugin fails

Every failure is said as the plugin's, with its name, version and what it ran; its cause is *a
plugin*, never *a bug in LBD*:

| What happened | What you see |
|---|---|
| The plugin raised `PluginError` | its words: "LBD Demo 0.1.0 (Lorentz fit): fewer than 5 points in the fit range" |
| Another exception | "LBD Demo 0.1.0 (Lorentz fit) failed: ValueError: … It is a problem in the plugin, not in LBD or your data"; the traceback is in the plugin's log |
| Its process ended (a crash) | "LBD Demo 0.1.0 stopped unexpectedly while running Lorentz fit (exit code …). LBD is fine and your data is unchanged; try again, or turn the plugin off in Settings → Plugins.", and the question below |
| A time limit | as in [Time limits](#time-limits), and the question below |
| Its code can't be imported | "LBD Demo 0.1.0 failed to load: importing … failed: …" |

Warnings during a call (`ctx.warn`, `warnings.warn(..., PluginWarning)`, a library's warnings)
are kept with that call and shown with the plugin's name where its result is shown.

**The crash question.** After a crash or a time limit LBD asks "*LBD Demo stopped working*":
**Keep it on** or **Turn it off**, with **Don't ask again for this plugin**. A plugin whose
question is turned off this way still has its crashes counted and logged; the question comes back
when you undo it in Settings → Plugins. A crash in a drawing process names every plugin loaded
there, since any of them may be the cause.

## The data rules

- **Measured data never changes.** A plugin gets no writable handle to a data file: it hands
  results, LBD writes them (a new `.lbd` file, or the plugin's own part `/plugins/<plugin-id>/` of
  a file after you confirm).
- **The labels, the Library, views, presets and settings: an agreement.** LBD gives a plugin no
  way to change them, but the file watcher below doesn't watch LBD's settings and database
  folders: a plugin must not write there.

- **The file watcher.** Before a plugin's code is imported, its process watches what it does with
  files. A measurement file (`.lbd`, also one being measured, `.lbd.writing`, wherever it is) or
  anything in your data folders can't be changed:

  | What the plugin tries | You see |
  |---|---|
  | opening it for writing: `open` with `w`, `a`, `x` or `+`; `h5py.File` with `a`, `w`, `w-`, `x` or `r+`; below it `h5py.h5f.open` for writing and `h5py.h5f.create`; `lbd.open(path, "r+")` | "LBD Demo 0.1.0 tried to write into sweep.lbd. Plugins may not change measurement files; nothing was written. For the plugin's author: write scratch files in ctx.temp_dir (or ctx.cache_dir), and return results to LBD, which saves them once the user confirms." |
  | putting another file in its place: `shutil.copy`, `copy2`, `copyfile`; `os.replace` or `os.rename` over it; LBD's own `Dataset.save(path, overwrite=True)` (it writes a temporary file, then replaces); a hard or symbolic link with its name | "… tried to write into sweep.lbd. …" |
  | deleting it: `os.remove`, `os.unlink`, `Path.unlink` | "… tried to delete sweep.lbd. … nothing was deleted. …" |
  | renaming or moving it: `os.rename`, `os.replace`, `Path.rename`, `shutil.move` | "… tried to rename or move sweep.lbd. … nothing was moved. …" (`shutil.move` then copies it and can't delete it: "… tried to delete …") |
  | cutting it short: `os.truncate` | "… tried to cut short sweep.lbd. … nothing was changed. …" |
  | deleting a data folder, or a folder that holds one: `os.rmdir`, `os.removedirs`, `shutil.rmtree` | "… tried to delete the folder …. Plugins may not change your data folders; nothing was deleted. …" |

  A file in a data folder that isn't a measurement file is said as "files in your data folders".
  Each is refused before anything happens, with `lbd_viewer.plugin_worker.WriteRefused` (a
  `PermissionError`, so `except PermissionError` catches it; `lbd`'s own functions let it pass
  unchanged, so `lbd.open(path, "r+")` isn't said as a damaged file). A call that lets it pass
  ends with that sentence and "Its call (…) ended there". The plugin's log gets the details
  (which call, which function). A path is compared as written and as it really is on the
  disk, so a junction, a link or another spelling of a data folder is the same folder. Reading is
  allowed, and the plugin's own folders (its cache, a call's temporary folder) stay free: writing,
  renaming, cutting short and deleting there work.

  It is a tripwire for mistakes, not a lock. What it doesn't see:

  - code that writes files from C or another compiled language without Python's own functions:
    other libraries that open HDF5 files in C (PyTables, netCDF4), `ctypes` calls, a compiled
    extension of the plugin;
  - other programs the plugin starts (`subprocess`): they run without the watcher;
  - changes through a file opened earlier for reading only (there are none in Python's own
    functions, but compiled code can make them).
- **Internet only if declared** (`[declares] network`). A connection a plugin didn't declare is
  written in its log as a Warning, with the address.
- **Files it reads:** only those LBD hands it, unless it declares more (`[declares] files`). An
  agreement, not checked.
- **No plugin needs another**, for now: a plugin never calls, imports or reads another plugin
  (`requires_plugins` is refused).
