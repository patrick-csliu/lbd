---
search:
  boost: 0.3
---
# Plugins: packaging and packages

How a finished plugin reaches other people: as a wheel (`.whl`, Python's own package file) or
as a bundle (`.lbdplugin`, the wheel together with the packages it needs). Both are added with
**Add a plugin…** in Settings → Plugins ([Adding a plugin](../../viewer/plugins.md#adding-a-plugin));
LBD has no shared list or store of plugins: plugins are passed around as files.

## The wheel

A plugin is a Python package, so its wheel is built as any package's:

```text
uv build --wheel           # or: python -m build --wheel
dist/lbd_hello-0.1.0-py3-none-any.whl
```

Its `pyproject.toml` names the manifest in the entry point `lbd.plugins`, as in
[Your first plugin](first-plugin.md); the wheel must contain the manifest (`lbd-plugin.toml`) in
the package next to the code, with the other files the manifest names (an icon, a page's `ui/`
files, a style preset). Hatchling, the build backend of LBD's template and examples, includes
every file in the package folder (`packages = ["src/<package>"]`). Setuptools includes only `.py`
files unless told otherwise:

```toml
[tool.setuptools.package-data]
lbd_hello = ["lbd-plugin.toml", "ui/*", "*.svg"]
```

`lbd plugin bundle` checks that the wheel holds the manifest ([Tools for plugin authors](tools.md)).
A plugin with compiled code has one wheel per Python and system
(its tags, e.g. `cp312-cp312-win_amd64` for LBD Viewer's Python 3.12); LBD refuses a wheel made
for another Python or system with the reason, naming its tags and this LBD's Python.

## The packages it needs

A plugin lists the packages it needs as any Python package does, in `pyproject.toml`. The
example plugin `examples/plugins/lbd-fit` in LBD's repository needs scipy:

```toml
[project]
name = "lbd-fit"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["scipy>=1.11"]
```

When the plugin is added, LBD works out which of them it lacks and shows them first, each with
its version and size, before anything is installed. They are then installed into the plugin's
own folder, `<local data>/plugins/<id>/<version>/`, next to the plugin; nothing is installed
anywhere else, and only the plugin's own processes, and the drawing process of a figure that uses
it, put that folder on their path (after LBD's own packages).

LBD's own packages are never replaced. LBD's packages (numpy, matplotlib, h5py and the others
LBD needs) are what the plugin gets, at LBD's versions:

- a listed package LBD has is not installed again; its version must fit what the plugin asks for;
- the packages to install are resolved with LBD's versions held as constraints, so a package the
  plugin needs can't bring another numpy either;
- a clash is refused with the names and the versions, e.g. *lbd-fit needs numpy<2, and LBD
  has numpy 2.3.1. LBD's own packages are never replaced; ask the plugin's author for a version
  that works with these.*

A package the plugin installs may not change the plugin's own files, nor bring a module of a name
LBD's program has (`yaml`, `json`, …): LBD's copy would be imported instead, so the plugin is
refused with the names. Requirements are by name and version only: a requirement given as a URL
or a file path is refused, the plugin's own and those of the packages it needs, at any depth.
Every package is installed only if its checksum matches the one shown when the plugin was added;
a package the index gives no checksum for is refused. What LBD installs is the plugin shown: after
installing, its folder must hold the plugin and the packages shown, and no other plugin (an
`lbd.plugins` entry point of another package), or nothing is added.

A **project folder** added with **Add a plugin…** gets its packages the same way, shown first, into
`<local data>/plugin-packages/<id>/` (nothing is written into the project); one that the Python LBD
runs with already has is used from there. They are installed when the folder is added: after you
list another package in `pyproject.toml`, remove the plugin and add its folder again (LBD names
the missing package until then). `--plugin-dev` installs nothing: it uses the Python LBD runs with.

So ask for a range, not one exact version (`scipy>=1.11`, not `scipy==1.11.2`), and don't pin
packages LBD has: write the lowest version you need. Only wheels are installed, never source
packages (building one would run its code while the plugin is added): a package with no wheel for
the user's Python and system is refused with the reason.

Missing packages are found and downloaded by [uv](https://docs.astral.sh/uv/), which LBD carries
with it, from the Python Package Index (or the index `uv`'s own environment variables name, such
as `UV_INDEX_URL`; those that would loosen LBD's versions or checksums, `UV_OVERRIDE`,
`UV_CONSTRAINT`, `UV_BUILD_CONSTRAINT`, `UV_EXCLUDE` and `UV_NO_VERIFY_HASHES`, are left out). In
the installed app, the first plugin that needs a download also has `uv`
fetch a Python of the app's version, once, into `<local data>/plugin-tools/`. Looking packages up
online can take a while; the dialog has **Stop**, which ends that dialog's reading (and only
it: another tab's reading goes on), after which nothing is added.

The installed app holds only the parts of its packages that LBD imports (some of matplotlib's or
Pillow's optional modules are not in it, for example), at LBD's versions: test a plugin with the
installed app, not only with a development install of LBD. A package the app holds only in part
(pyyaml's `yaml` without its `_yaml`, say) can't be listed by a plugin: it would bring modules the
app holds; the Add dialog says so when it reads the plugin, before anything is downloaded.

Drawing processes are shared by the plugins drawn in one figure, so their package folders are
on one path. Two plugins in one figure that installed different versions of a package are
refused with the names and versions (*… installed different versions of scipy (A has 1.10.0, B
has 1.14.1)*); so are two that bring a module of the same name from different packages (only one
of them would be imported). Either works on its own.

## The bundle: `.lbdplugin`

A bundle is a zip file holding wheels side by side at its top, and nothing else:

```text
lbd-fit-0.1.0.lbdplugin
├── lbd_fit-0.1.0-py3-none-any.whl                 the plugin (it has the lbd.plugins entry point)
├── scipy-1.14.1-cp312-cp312-win_amd64.whl         a package it needs, included
└── scipy-1.14.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
```

- Included packages work offline: a package the plugin needs whose wheel is in the bundle and
  fits the user's Python and system is installed from the bundle, never downloaded. Include one
  wheel per system you support; LBD picks the one that fits. A package missing from the bundle is
  downloaded as above.
- The plugin's own wheel too: a plugin with compiled code may come as one wheel per system, and
  LBD uses the one for the user's system. Two of the same plugin for that system are refused, and
  so is a bundle with none for it (the message names the systems it has).
- Several plugins in one bundle make a pack. Each plugin of a pack is added on its own (its own
  folder, its own packages) and turned on on its own; a pack is only plugins added together, and
  no plugin of it may count on another being there. One that can't be used is listed with the
  reason when the file is read, and not added. The others are added all together or not at all:
  if one of them fails while being added, none is.
- Checked before anything is written: an entry that isn't a wheel at the bundle's top, or a
  name that would land outside the folder it is unpacked into, refuses the whole bundle; each
  wheel's files must match the checksums in its `RECORD` and the zip's own checks (this finds a
  damaged file, not a changed one: whoever changes a file can change its `RECORD` too; trust comes
  from where the file came from). A wheel's metadata must name the package and version of its
  file name, and no other package's metadata may be in it. Names that would be one file on the
  user's computer (differing only in case, or in how an accented letter is written; on Windows,
  names or characters Windows doesn't allow) are refused, and so are paths longer than the
  computer allows, and a bundle that unpacks, all its wheels together, to more than 16 GB, or to
  more than LBD can write while leaving 200 MB free on the disk.

A folder holding such wheels (an unpacked bundle) is added the same way; its wheels are copied, the
folder stays as it is. A wheel's `.whl` may be in any capitals.

### Making a bundle

`lbd plugin bundle` makes the bundle from the plugin's project folder: it builds the plugin's
wheel and puts it in a `.lbdplugin` file; with `--include-deps` it also includes the wheels of the
packages the plugin needs, for use offline ([Tools for plugin authors](tools.md)):

```bash
lbd plugin bundle                     # in the plugin's project folder: the plugin's wheel alone
lbd plugin bundle --include-deps      # with the packages it needs, for offline use
```

By hand, a bundle is a zip of the wheels. The wheels of the packages it needs are fetched with
pip, one system at a time, always for LBD Viewer's Python, 3.12, whatever yours is
(`--python-version 3.12`; `--platform` for a system other than your own):

```text
uv build --wheel                                                   # the plugin: dist/lbd_fit-0.1.0-py3-none-any.whl
pip download "scipy>=1.11" --only-binary=:all: --no-deps --dest dist --python-version 3.12
pip download "scipy>=1.11" --only-binary=:all: --no-deps --dest dist --python-version 3.12 --platform manylinux2014_x86_64
```

(`--no-deps` leaves out what a package needs in turn: scipy needs only numpy, which LBD has; for a
package that needs others LBD lacks, download those too.) This script makes
the bundle from the folder of wheels:

```python
import zipfile
from pathlib import Path

wheels = sorted(Path("dist").glob("*.whl"))        # the plugin's wheel and those of its packages
with zipfile.ZipFile("lbd-fit-0.1.0.lbdplugin", "w", zipfile.ZIP_DEFLATED) as bundle:
    for wheel in wheels:
        bundle.write(wheel, wheel.name)            # at the top: no folders inside the bundle
```

## Versions and updates

LBD never updates a plugin by itself: an update is the user adding a newer version's file.

- A newer version replaces the older one. It is installed into its own folder
  (`<id>/<new version>/`) while the older stays. A newer version that can't be used (its
  manifest, its plugin API, a package clash) is refused, and the older one keeps working.
  Otherwise the older one's process ends and the newer one is listed, off; the older one's folder
  stays until the newer one has started: when it is turned on, LBD imports the modules of its
  functions in its own process. If the plugin fails there (its own error, a crash, an import
  refused or too slow), the older version is put back as it was (on if it was), the newer one is
  removed, its log says why, and the user is told to tell the plugin's author. If the check
  itself couldn't finish (the computer too busy to start the process, or it was stopped), that
  says nothing about the plugin: both versions stay, the older one as it was, and the user can
  turn the plugin on again to try once more.
- The older one is always the version that is on (or was last used), never merely the newest
  folder.
- Its settings are kept across the update (`<settings folder>/plugins/<id>.json`): a setting
  the new version no longer has is left out, and one whose value no longer fits falls back to its
  default. The updated plugin is off until the user turns it on again, as any plugin
  added.
- The same or an older version is refused with the reason; to go back, the user removes the
  plugin first.

Versions are compared by Python's rules (PEP 440): `1.10.0` is newer than `1.9.0`, and `2.0.0rc1`
older than `2.0.0`. See [Versions](versioning.md) for what a version change promises.

## Saved from LBD as a file

**Save as file…** on a plugin's card (Settings → **Plugins**) gives the plugin back as one bundle,
`<id>-<version>.lbdplugin`: a wheel of the plugin and a wheel of each package installed with it,
each made from the files in its folder in LBD's plugin folder. Every file is checked against its
package's `RECORD` first: a file changed since it was added stops the save, with its name. Files
the package didn't install (compiled `.pyc` files written while the plugin ran, its scripts) are
left out. So a user can send the exact plugin they used with their data, and whoever adds that
file gets the same files, offline. It is offered only for a plugin added from a file; a plugin
used from its project folder is built there (`uv build`).

## What removing keeps

**Remove…** in the plugin's card ends its process and deletes its folder in LBD's plugin folder:
every version, the packages installed there and its log. Its settings stay, so adding it again
brings them back, unless the user chooses *Remove them too*. On Windows a file of the plugin that
another program holds open for a moment (an antivirus scan) is waited for briefly. The folder is
first moved aside, into `<local data>/plugins/.removing/`, then deleted; what can't be deleted yet
waits there until LBD's next start. A version folder an update couldn't remove (a file of it still
open) is never used and is removed at LBD's next start too.

## Where it all is

| What | Where |
|---|---|
| A plugin added from a file, with its packages | `<local data>/plugins/<id>/<version>/` |
| The packages of an added project folder | `<local data>/plugin-packages/<id>/` |
| A plugin being added (removed when done) | `<local data>/plugin-staging/` |
| A removed plugin's folder, until it is deleted | `<local data>/plugins/.removing/` |
| `uv`'s downloads, and the installed app's Python for `uv` | `<local data>/plugin-tools/` |
| A plugin's settings | `<settings folder>/plugins/<id>.json` |

`<local data>` and `<settings folder>`: see
[Settings → Where things are stored](../../viewer/settings.md#where-things-are-stored).
