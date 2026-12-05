# lbd-crash: LBD's test plugin for failures

**For LBD's own tests only. Not for users; never installed, never shipped.**

It does what a plugin must not, or what goes wrong, on purpose, so the tests of the plugin host
can check that LBD names the plugin, stops it and keeps everything else working. Each is a
command (☰ → Tools → LBD crash):

| Command | What it does | What LBD should do |
|---|---|---|
| `crash` | raises `ValueError("crash on purpose")` | name the plugin, its version and the call (a fault: nothing is asked) |
| `exit` | ends its own process at once (`os._exit(3)`) | say it stopped unexpectedly; ask whether to keep it on (the crash question) |
| `hang` | sleeps 10 minutes without a word | end its process at the time limit, or after 30 s without progress |
| `slow` | reports progress for 60 s | show the progress; **Stop** ends it |
| `print` | prints `printed to stdout` and `printed to stderr` | write both lines into the plugin's log |
| `write_data` | opens a given `.lbd` file with `open(..., "a")` and with `h5py.File(..., "r+")` | refuse both; the file unchanged |
| `change_data` | tries to delete, rename, move, replace and cut short a given `.lbd` file, and to delete its folder | refuse each; the file and folder unchanged; the same steps in its own cache folder allowed |
| `overwrite_data` | tries to replace a given `.lbd` file by copying, linking, `h5py.h5f.open` / `create`, LBD's own save and `lbd.open(..., "r+")` | refuse each, with the watcher's words; the file unchanged |
| `net` | opens a local socket, without declaring the internet | log a warning |

And one drawing addition, **Failing drawing** (Figure → Data → + Add drawing): it raises `ValueError("drawing fails on purpose")` when drawn; the figure says so with **Show in Output**.

The test plugin that shows every place is `tests/plugins/lbd-demo`; this one keeps the failure
paths out of it, so the demo stays readable.

Load it in a viewer (scratch settings): `lbd-view --plugin-dev tests/plugins/lbd-crash`.
