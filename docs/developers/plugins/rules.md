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

- processes of the plugin's own (one for its calls, one for its long work), on the first use of
  anything the plugin adds. Every call of that plugin runs in the first: a command, an analysis, a
  view's items. Long work (calls without a time limit: converters, exporters, commands, file
  actions, actions on several files, automations) runs in the second, so a conversion never
  blocks Explore. Two plugins never share a process. A process without calls for 10 minutes ends; turning the plugin off ends its processes
  at once, and so does a change of its files (it is turned off; see the
  [overview](index.md)).
- a drawing process for a figure whose saved view uses a plugin's drawing parts (plot types,
  drawing additions, axis formats, plot options). It loads exactly the plugins the view names. A
  figure is one matplotlib drawing, so these plugins meet in one process: their drawing parts are
  functions with a fixed signature, never free code. Previews never load a plugin: such a file is
  previewed without its saved view.

LBD and the plugin's process exchange only JSON values and arrays (numpy), never Python objects
or code: a call goes in, its progress, log lines and warnings come out while it runs, then its
answer. Arrays up to 1 MB go through the pipe between the processes; bigger ones through shared
memory, which both processes read, so a large grid isn't copied through the pipe. A masked array
is refused (its mask would be lost): fill it (`a.filled(np.nan)`) or pass the mask as an array of
its own.

No Python worker processes, for now: a plugin's process ends with LBD and takes everything it
started along, so Python doesn't let it start Python worker processes of its own:
`multiprocessing` (`Process`, `Pool`) and `concurrent.futures.ProcessPoolExecutor` are refused
with "LBD Demo 0.1.0 tried to start a Python worker process (multiprocessing,
ProcessPoolExecutor). Plugins can't start Python worker processes for now; nothing was started.
For the plugin's author: use threads (threading, concurrent.futures.ThreadPoolExecutor), or do the
work in one call." Threads work (numpy and most compiled libraries let other threads run while
they compute), and so do other programs (`subprocess`).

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
`lbd.plugins` (`Grid`, `Quantity`, `Number`, `Curve`, `Mark`, `Analysis`, `FileResults`,
`MetaProposal`, `Count`; a converter's `lbd.Dataset` or `Output`). Anything else (a set, an open file,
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
| A reader | 60 s | the same as an operation |
| A view's items, a status item, an Inspector tab, a value form, a Library column's extractor | 10 s | the same as an operation |
| A converter, exporter, command, file action, action on several files, automation | none | runs in the plugin's second process until it ends or is stopped (**Stop**, below). It should report progress (`ctx.progress`) at least every 30 s: where LBD shows the call's progress, a call quiet for longer is said "LBD Demo hasn't reported progress for 30 s" and goes on (the same in `lbd.plugins.testing` and `lbd plugin check`). While one runs, another of the same plugin is refused at once: "… is busy with other long work. Wait for it to end, or stop it, then try again." |

A call over its limit has its process ended: Python can't stop a function in the middle, and
ending the process always works. Ending a plugin's process (a time limit, **Stop**, turned off,
the viewer stops) also ends the programs it started (`subprocess`), and theirs. On Windows that
includes a program started by a launcher that ended at once (the plugin's process is in a job
object, whose processes all end with it). On macOS and Linux a program that leaves its parent
this way (a launcher that ends at once, a program that makes itself a daemon) may go on running.

## Stop

**Stop** (for a call the page made: `POST /api/plugins/{id}/stop` with the call's number, see
[the HTTP API](../http-api-plugins.md)) sets the call's cancel flag: the plugin's next
`ctx.progress()`, `ctx.check_cancel()` or `ctx.row()` raises `lbd.plugins.Cancelled`. Let it pass (it is a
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

One failure is not the plugin's: when LBD can't start the plugin's process at all (it ends, or
takes longer than 60 s, before any of the plugin's code ran), you see "LBD couldn't start a
process for LBD Demo 0.1.0 …", with the cause *the computer*, and no crash question.

Warnings during a call (`ctx.warn`, `warnings.warn(..., PluginWarning)`, a library's warnings)
are kept with that call and shown with the plugin's name where its result is shown.

Drawing parts (plot types, drawing additions, axis formats, plot options) are said the same way:
a `PluginError` in its words ("Fit 0.1.0: give centre, sigma, offset too …"), another
exception as "… failed while drawing: ValueError: … It is a problem in the plugin, not in LBD or
your data", and their warnings beside the figure. A drawing addition that has nothing to draw here
(no saved result, made along another axis) says so with `warnings.warn(text, PluginNote)`: the
Figure page shows those words in that drawing's own box, as a plain note, not as a warning about
the figure. Every picture or export drawn with a plugin's
part is a call in that plugin's log (asked, warnings, worked or failed with the traceback); when a
figure uses parts of several plugins, it is in each of their logs.

The crash question: after a crash or a time limit LBD asks "*LBD Demo stopped working*":
**Keep it on** or **Turn it off**, with **Don't ask again for this plugin**. A plugin whose
question is turned off this way still has its crashes counted and logged; the question comes back
when you undo it in Settings → Plugins. A crash in a drawing process names every plugin loaded
there, since any of them may be the cause.

## The data rules

What LBD enforces, what it guards against mistakes and what is the author's agreement, in detail:
the same three lists as in the [overview](index.md#what-a-plugin-may-do) and on the users' page
([What a plugin can and can't do](../../viewer/plugins.md#what-a-plugin-can-and-cant-do)).

### Enforced

- Off until turned on; never found in a data folder; turned off when its files change after it
  was turned on ([the overview](index.md#declare-first-run-later)).
- Its own processes, never LBD's server or LBD's own drawing; the time limits of the kinds that
  have one ([Time limits](#time-limits)).
- Measured data: LBD hands a plugin paths and data, never a file opened for writing; the plugin
  hands results and LBD writes them (a new `.lbd` file, never over another file, or the plugin's
  own part `/plugins/<plugin-id>/` of a file after you confirm). That a plugin doesn't change a
  data file itself, and doesn't confirm for you through LBD's own connection, is guarded by the
  file watcher below: against mistakes, not a lock.
- A plugin's own page runs sandboxed in the browser: it can't fetch or connect (`fetch`,
  `XMLHttpRequest`, WebSocket), read LBD's page or load another site in its place
  ([Its own screen](kinds/own-screen.md)).
- Unknown manifest keys and invalid settings are refused, never ignored.

### Guarded against mistakes

- The file watcher. Before a plugin's code is imported, its process watches what it does with
  files. A measurement file (`.lbd`, also one being measured, `.lbd.writing`, wherever it is) or
  anything in your data folders can't be changed:

  | What the plugin tries | You see |
  |---|---|
  | opening it for writing: `open` with `w`, `a`, `x` or `+`; `h5py.File` with `a`, `w`, `w-`, `x` or `r+`; below it `h5py.h5f.open` for writing and `h5py.h5f.create`; `lbd.open(path, "r+")` | "LBD Demo 0.1.0 tried to write into sweep.lbd. Plugins may not change measurement files; nothing was written. For the plugin's author: write scratch files in ctx.temp_dir (or ctx.cache_dir), and return results to LBD, which saves them once the user confirms." |
  | putting another file in its place: `shutil.copy`, `copy2`, `copyfile`; `os.replace` or `os.rename` over it; LBD's own `Dataset.save(path, overwrite=True)` (it writes a temporary file, then replaces); a new link (hard or symbolic) made with its name | "… tried to write into sweep.lbd. …" |
  | a hard link to it, anywhere (`os.link`; writing the link would change the file) | "… tried to make a hard link to sweep.lbd. … nothing was linked. …" |
  | deleting it: `os.remove`, `os.unlink`, `Path.unlink`; on Windows opening it to be deleted when closed (`os.O_TEMPORARY`) | "… tried to delete sweep.lbd. … nothing was deleted. …" |
  | renaming or moving it: `os.rename`, `os.replace`, `Path.rename`, `shutil.move` | "… tried to rename or move sweep.lbd. … nothing was moved. …" (`shutil.move` then copies it and can't delete it: "… tried to delete …") |
  | cutting it short: `os.truncate` | "… tried to cut short sweep.lbd. … nothing was changed. …" |
  | changing its permissions or times: `os.chmod` (a read-only file would keep LBD from writing its labels into it), `os.utime` | "… tried to change the permissions of sweep.lbd. …", "… tried to change the times of sweep.lbd. …" |
  | making a folder in a data folder: `os.mkdir`, `os.makedirs`, `Path.mkdir` (one that is there already is no change) | "… tried to make the folder …. Plugins may not change your data folders; nothing was made. …" |
  | deleting a data folder, or a folder that holds one: `os.rmdir`, `os.removedirs`, `shutil.rmtree` | "… tried to delete the folder …. Plugins may not change your data folders; nothing was deleted. …" |
  | renaming or moving a folder that holds a measurement file, outside your data folders too | "… tried to rename or move run. Plugins may not change measurement files (the folder holds some); …" |
  | a temporary file or folder in a data folder: `tempfile.mkstemp`, `NamedTemporaryFile`, `TemporaryFile`, `mkdtemp` with `dir=` a data folder | "… tried to write into tmpab12cd34. …", once: no other name is tried |
  | the other files HDF5 opens for a call: the split driver's two files (`name` with `meta_ext` and `raw_ext`), a family driver's members, a dataset's external storage (`create_dataset(..., external=…)`, also when such a dataset is written), a virtual dataset's sources, an external link's file (HDF5 opens it for writing through a file open for writing) | "… tried to write into sweep.lbd. …" |
  | through an external link already in a file open for writing (made earlier, or copied in): changing a dataset, an attribute, deleting, making, moving or resizing anything by a name that goes through the link, or in an object reached through it (reading through it works: LBD opens the linked file read-only) | "… tried to write into sweep.lbd. …" |
  | h5py's log driver (it writes a log file it names), and the split or family driver below `h5py.File` | "… opened an HDF5 file with h5py's log driver (it writes a log file of its own), which opens files LBD can't check; nothing was opened. …" |

  A file in a data folder that isn't a measurement file is said as "files in your data folders".
  Each is refused before anything happens, with `lbd.plugins.watch.WriteRefused` (a
  `PermissionError`, so `except PermissionError` catches it; `lbd`'s own functions let it pass
  unchanged, so `lbd.open(path, "r+")` isn't said as a damaged file). A call that lets it pass
  ends with that sentence and "Its call (…) ended there". The plugin's log gets the details
  (which call, which function). A path is compared as written and as it really is on the
  disk, and by the file's identity on its disk (the target and every folder above it), so a
  junction, a link, a share of this computer (`\\localhost\C$\…`), an 8.3 name, an earlier hard
  link of a file a call is given or another spelling of a data folder is the same; a named stream
  (`file.txt:notes`) is its file. Deleting, renaming or moving a link or a junction itself changes
  only the link, so that is judged by where the link is. Reading is allowed, and the plugin's own
  folders (its cache, a call's temporary folder) stay free: writing, renaming, cutting short and
  deleting there work. What a call is given is read-only in both of the plugin's processes (its
  long work and its other calls) while the call runs, and what it could write ends with it.

  A call refused 1000 times ends there: "LBD Demo 0.1.0 was refused 1000 changes of measured data
  or of LBD's own files in one call, so LBD ended the call; nothing was changed. …"
  (`RefusedTooOften`, not an `Exception`, so a loop that catches everything and tries again ends
  too). The first 50 refusals of a call are said one by one and the rest in one line (between
  calls, refusals of a thread the plugin left running are lines of its log, read as they come,
  the first 50 one by one and the rest counted when the next call starts); a warning
  said more than 10 times in one call is kept 10 times, the last with "(and 17000 more like it)".
  What the file watcher refused in a call, and what LBD wrote into a data file for a plugin (its
  results, metadata you ticked, results you removed), are also written in LBD's own log, which a
  plugin's lines never fill. There they are LBD's records (`[a plugin] [record lbd-x]` in
  `viewer.log`, `[LBD] [record lbd-x]` for results LBD removed as you asked, naming the plugin):
  the Output panel shows them once, from the plugin's log, and counts them once. So is a plugin's
  drawing parts left out (they couldn't be offered). Once the plugin is removed with its log, or
  when its log couldn't be written, Output shows LBD's line instead: never neither.

- LBD's own files and connection. The same watcher refuses reading or changing LBD's own files:
  its settings folder, its local data folder (the database, the plugins' folders and logs, other
  plugins' caches), the record of the running viewer (`server.json`, with the token that lets a
  program act as you in LBD Viewer) and `lbd plugin dev`'s address file. A viewer with scratch
  settings (`LBD_CONFIG_DIR`, `LBD_RUNTIME_DIR`) may run beside your own viewer, so LBD's default
  settings, local data and runtime folders are refused too, wherever this viewer's are:
  "LBD Demo 0.1.0 tried to read server.json. Plugins may not read or change LBD's own files (its
  settings, its database, the plugins' folders and the record of the running viewer); nothing was
  read. For the plugin's author: a plugin gets its settings as ctx.settings; keep its own files in
  ctx.cache_dir." The plugin's own code folder, cache and temporary folder stay its own, and what
  `lbd.plot` reads there can be read: the style presets (`styles`) and the settings file, which
  names your default preset. A connection from the plugin's process to LBD Viewer's own port, or
  to the port of any other LBD Viewer running on this computer (found, when the plugin connects, by
  its record in this viewer's or the default runtime folder, or by its mark for these settings or
  for LBD's default settings), is refused: "… tried to connect to LBD Viewer itself
  (127.0.0.1:8765). Plugins may not use LBD's own connection, which acts as you; nothing was
  sent. …". So the plugin's process can't confirm
  its own results or metadata changes, nor change labels, saved views, settings or another
  plugin's part, through LBD's connection. A plugin's drawing parts run in LBD's own drawing
  processes, where LBD reads its settings to draw: there the running viewers' records and ports
  are refused, and with scratch settings LBD's default settings and local data folders too.

  Both are a tripwire for mistakes, not a lock. What they don't see:

  - code that writes files from C or another compiled language without Python's own functions:
    other libraries that open HDF5 files in C (PyTables, netCDF4), `sqlite3` (making or changing
    a database file in a data folder), `ctypes` calls, a compiled extension of the plugin;
  - on macOS and Linux, a file opened by a name relative to an open folder
    (`os.open(name, flags, dir_fd=fd)`; deleting, renaming or making a folder that way is seen);
  - a hard link to a measurement file outside your data folders made before the plugin ran:
    writing it is writing that file, but under another name the watcher can't know (a file a call
    is given is known by its identity, so all its names are refused);
  - other programs the plugin starts (`subprocess`, `os.system`): they run without the watcher
    (Python worker processes can't be started at all, see [Where the code runs](#where-the-code-runs));
  - changes through a file opened earlier for reading only (there are none in Python's own
    functions, but compiled code can make them);
  - code that changes or works around the watcher itself: it binds its checks when it starts, so
    replacing the methods of `lbd.plugins.watch.Watch` doesn't reach it, but code that finds the
    watcher in memory can; h5py's low-level calls (`h5py.h5o.open` through an external link
    already in a file open for writing opens the linked file for writing; `DatasetID.write` and
    `AttrID.write` then change it, and so do external storage and links in a file the plugin wrote
    byte by byte);
  - LBD's token read some other way (compiled code, another program, the memory of LBD's
    process) and connections made from compiled code;
  - a folder renamed or moved outside your data folders that holds a measurement file only after
    its first 5000 entries (the watcher looks no further).

### Agreements

- The labels, the Library, views, presets and settings: LBD hands a plugin no way to change them,
  and the file watcher above refuses its process LBD's own folders and connection; compiled code
  could still get around that, so a plugin must not try.
- Internet only if declared (`[declares] network`): an agreement. A connection of a plugin
  without `uses = true` is let through and written in its log as a Warning, with the address. The
  `hosts` a plugin names are shown on its card, not checked: a connection to another host isn't
  noticed.
- Files it reads: only those LBD hands it, unless it declares more (`[declares] files`). An
  agreement, not checked.
- No plugin needs another, for now: a plugin never calls, imports or reads another plugin
  (`requires_plugins` is refused).
- A plugin's own page sends nothing through WebRTC (the browser lets that through: no security
  header can refuse it).
