---
search:
  boost: 0.3
---
# Your first plugin

This page builds the smallest plugin that has each part, `lbd-hello`, and loads it into a viewer
from its folder. The finished plugin is in LBD's repository, `examples/plugins/lbd-hello`; every
file shown here is taken from there. What a plugin is and what it may do: the
[overview](index.md).

`lbd-hello` adds one command, `hello`, that answers `Hello, world!`. The name it greets is its
one setting, `name`. Each call writes a line into the plugin's log. And it declares internet
use, to show how a declaration looks (it opens no connection).

## Before you start

--8<-- "docs/developers/plugins/_get-the-tools.md"

- The example's files: `examples/plugins/lbd-hello` in LBD's repository. The commands below are
  run from the repository's folder; with a plugin of your own, give its folder instead.

!!! note "In the window, and from a script"
    In the viewer, the command is in ☰ → **Tools**, and the plugin with its setting in
    **Settings** → **Plugins**. This page tries each step through the viewer's HTTP API, so every
    step can be checked from a script.

## 1. The folder

A plugin is a Python package named `lbd-<name>`. Its project folder:

```text
lbd-hello/
├── pyproject.toml               the package: name, version, the entry point
├── README.md
└── src/lbd_hello/
    ├── __init__.py              a docstring only: importing the package does nothing
    ├── lbd-plugin.toml          the manifest
    └── commands.py              the command's function
```

To start a plugin of your own, `lbd plugin new <id>` makes such a project folder for you: the
package, the manifest, one analysis, tests and a README, ready to change
([Tools for plugin authors](tools.md)). This page writes each file by hand, to show what each is
for.

## 2. The package: `pyproject.toml`

An ordinary Python project. Two things make it an LBD plugin: its name starts with `lbd-`, and
its entry point in the group `lbd.plugins` names the manifest, `<package>:<file>`. The entry
point's name is the plugin's id, the same as the package's name.

```toml
--8<-- "examples/plugins/lbd-hello/pyproject.toml"
```

(This file, and the manifest and code below, are included from the example: they are shown on the
docs site, `uv run mkdocs serve`, not in this page's source.)

The version, description and licence are written here only; the manifest never repeats them.

## 3. The manifest: `lbd-plugin.toml`

Everything the plugin adds and declares. LBD reads it without importing the plugin, so the
command, its setting and the declaration are known before any of its code runs. Every key: the
[manifest reference](manifest.md).

```toml
--8<-- "examples/plugins/lbd-hello/src/lbd_hello/lbd-plugin.toml"
```

- `[declares]`: what the plugin says about itself, shown before it is turned on: here that it uses
  the internet (and why), reads only the files LBD hands it, and keeps nothing in measurement
  files. Use of the internet that isn't declared is noticed and written as a warning in its log.
- `[settings.name]`: a setting is a JSON Schema with a `default`. LBD checks every value against
  it; a wrong one is refused, naming the setting.
- `[[contributions.commands]]`: one table per command. `function` is `"module:function"`, imported
  in the plugin's own process the first time the command is used.

## 4. The code: `commands.py`

```python
--8<-- "examples/plugins/lbd-hello/src/lbd_hello/commands.py"
```

- The function gets a `Context`, `ctx`: the plugin's settings (read-only) are in `ctx.settings`,
  each with its stored value or its default.
- `log` from `lbd.plugins` writes the plugin's own lines into its log (`log.info`, `log.warning`,
  …). What the plugin prints goes into its log too.
- It imports only `lbd.plugins` (and may import `lbd`, `lbd.plot` and its own packages), never
  `lbd_viewer`.

A plugin's function is a plain function, so it is tried and tested in Python without a viewer.
From the plugin's folder:

<!-- no-check -->
```python
import sys

sys.path.insert(0, "src")                     # the plugin's source, as the viewer loads it

import lbd
from lbd.plugins import Context
from lbd_hello.commands import hello

ctx = Context(plugin_id="lbd-hello", plugin_version="0.1.0", lbd_version=lbd.__version__,
              settings={"name": "Ada"})
print(hello(ctx))                             # Hello, Ada!
```

(Not run by the docs check: it runs in the plugin's folder.)

## 5. Check it

LBD checks a plugin as far as it can without running it: the manifest (every key known, every
setting a valid schema), the id, the plugin API, the LBD and Python it needs. From the folder that
holds `lbd-hello`:

<!-- no-check -->
```python
import lbd.plugins

for found in lbd.plugins.discover(dev_folders=["lbd-hello"], environment=False):
    print(found, found.error or "usable")     # lbd-hello 0.1.0 usable
```

(Not run by the docs check: it needs the plugin's folder.) A problem is said with its place in the
file, e.g. `[settings.name]: missing 'default' (a setting always has a value)`.

`lbd plugin check` goes further: it also imports the plugin's code (which must do nothing on
import) and calls each contribution the way LBD's viewer does, and prints one line per check, with
exit status 1 when one failed:

```bash
lbd plugin check examples/plugins/lbd-hello
```

What it checks, and how to test a plugin beyond it: [Testing a plugin](testing.md),
[Tools for plugin authors](tools.md).

## 6. Load it into a viewer

`--plugin-dev` loads a plugin project from its source: no installing, and a change to its code is
used when its process starts again. Such a plugin is on for that run and marked as a development
plugin; give `--plugin-dev` again for more folders. It always starts a new viewer, beside one you
may have running: that one stays the viewer files you double-click go to, and the new one's first
lines say so. With the same settings it would also share your Library, so neither `lbd plugin dev`
nor `lbd-view --plugin-dev` starts it then: stop your viewer first, or use scratch settings as below.

The simplest way is `lbd plugin dev` ([Tools for plugin authors](tools.md)), which runs
`lbd-view --plugin-dev <folder>` for you:

```bash
lbd plugin dev examples/plugins/lbd-hello
```

That viewer uses your own settings, data folders and Library, at an address of its own (a free
port), and opens it in your browser; `lbd plugin dev` prints the address, with its session code.
Options after the folder go to `lbd-view`, such as `--no-browser` (no browser opened).

For the script below, start it with `--dev` (port 8765, session code `dev`, it doesn't stop by
itself), and give it scratch folders for its settings and state, so it doesn't touch your own:

```bash
LBD_CONFIG_DIR=scratch/config LBD_RUNTIME_DIR=scratch/run \
  lbd plugin dev examples/plugins/lbd-hello --dev
```

In PowerShell (Windows; the variables last until the window closes, so a later `lbd-view` in it
uses the scratch folders too):

```text
$env:LBD_CONFIG_DIR = "scratch\config"; $env:LBD_RUNTIME_DIR = "scratch\run"
lbd plugin dev examples/plugins/lbd-hello --dev
```

(`lbd-view --dev --plugin-dev examples/plugins/lbd-hello` does the same without `lbd plugin`.)

The viewer lists it (`GET /api/plugins`), and the command is called with `POST
/api/plugins/lbd-hello/call` (the [HTTP API's plugin routes](../http-api-plugins.md)). From Python,
while that viewer runs:

<!-- no-check -->
```python
import json
import urllib.request

def ask(method, path, body=None):
    request = urllib.request.Request(f"http://127.0.0.1:8765{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-LBD-Token": "dev", "Content-Type": "application/json"})
    with urllib.request.urlopen(request) as answer:
        return json.load(answer)

print(ask("POST", "/api/plugins/lbd-hello/call", {"kind": "commands", "name": "hello"}))
# its result holds "Hello, world!"
ask("PUT", "/api/plugins/lbd-hello/settings", {"values": {"name": "Ada"}})
print(ask("POST", "/api/plugins/lbd-hello/call", {"kind": "commands", "name": "hello"}))
# its result holds "Hello, Ada!"
```

(Not run by the docs check: it needs the viewer started with `--dev` above.) The command ran in the plugin's own
process, not in the viewer; the plugin's log has `said hello to world` and `said hello to Ada`.
A setting that doesn't fit is refused: `{"values": {"name": ""}}` answers 400 with
`name should have at least 1 character`.

In the viewer's window the same command is **☰ → Tools → Hello → Say hello**: its answer shows as
a message named by the plugin; Settings → Plugins has its card, and its own page in Settings (the
**Plugins** group of the list) has its setting.

## 7. Added, not developed

A plugin you don't work on is added once and stays: in the window with Settings → Plugins →
**Add a plugin…** (its project folder, or a wheel or bundle made from it: [Packaging](packaging.md)),
from a script with `POST /api/plugins/add`, or installed as a package into LBD's Python. Such a
plugin is off until you turn it on (its card's **On**, or `POST /api/plugins/lbd-hello/on`), and
stays on at the next start. If one of its files changes
after it was turned on (for an added folder: its `pyproject.toml` and the package with the
manifest), LBD turns it off and lists the changed files: when it next looks for plugins, and
before it starts the plugin's process. Turn it on again if the change is yours. A plugin given with
`--plugin-dev` is never checked this way: its files change while you write it. A folder in one of
your data folders is never added or loaded: LBD never takes code from a data folder.


Where things are kept, per computer:

| What | Where |
|---|---|
| Which plugins are on, their crash counts | `<local data>/plugins/state.json` |
| A plugin's settings | `<settings folder>/plugins/<id>.json` |
| Plugins added to LBD's plugin folder | `<local data>/plugins/<id>/<version>/` |
| A plugin's log ([The log, and debugging](log-and-debugging.md)) | `<local data>/plugins/<id>/plugin.log` |

`<local data>` is the folder of LBD's database, `<settings folder>` that of `settings.json`: see
[Settings → Where things are stored](../../viewer/settings.md#where-things-are-stored).

To check that a problem comes from a plugin, start the viewer with `--no-plugins`: no plugin is
looked for, listed or run. Like `--plugin-dev`, it isn't started while another viewer runs on the
same settings: stop that one first (`lbd-view --stop`), or use scratch settings.

## Next

- What else a plugin can add: [every kind at a glance](kinds/index.md), and where each shows:
  [Places in the window](places.md).
- Every key of the manifest: [the manifest reference](manifest.md).
- What went wrong in a call: [The log, and debugging](log-and-debugging.md).
- Tests for it: [Testing a plugin](testing.md); sharing it: [Packaging](packaging.md).
