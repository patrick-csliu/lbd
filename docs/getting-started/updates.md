# Updates and older versions

How LBD Viewer tells you about a new version, how to go back to an older one, and which versions
read which files. To upgrade to a new version, run the [one command](install.md#lbd-viewer-one-command)
again or the new installer ([Install](install.md)); for the modules, see
[Language modules](language-modules.md).

## Updates

LBD Viewer tells you when a new version is out, if you allow it (asked at the
[first start](first-start.md); Settings → About → **Check for new versions online**). It never
downloads or installs anything by itself.

When it checks
:   At most once a day, when the viewer starts, while **Check for new versions online** is on (a
    viewer left open overnight doesn't check again). **Check now** in Settings → About asks at
    once, also when it is off. It asks GitHub in the background for the latest published release
    (`api.github.com/repos/patrick-csliu/lbd/releases/latest`), waiting at most 5 seconds.

What it sends
:   Only that request, with the program's name and version (`User-Agent: LBD-Viewer/<version>`);
    nothing about your computer, you or your files. It uses the system's proxy settings. Without
    internet the automatic check is quiet and tries again at the next start.

What it shows
:   Settings → About shows what the last check found: *"LBD X is available"* with a link to its
    release page, the one-line install command for your system, and **Check now**, which says
    why when it fails (no connection, a proxy, an unexpected answer).

The reminder
:   On the first start of a day when a newer version is known, one viewer page (only one, when
    several are open) asks: **Remind later** (again at a start on a later day), **Install…**
    (opens Settings → About) or **Never remind** (not for this version; the next new version
    reminds again, and Settings → About always shows it).

The last check and your choice are kept in the settings (`settings.json`, `updates`).

## Going back to an older version

A new version replaces the old one; no two versions are installed side by side. The Windows and
Linux installers refuse to put an older version over a newer one, with a message such as *"LBD
Viewer 2.1.0 is installed, newer than this installer (2.0.0)"*. To go back: uninstall the newer
version first ([Install](install.md) says how on each system), then run the older installer. A
disk image on macOS can't refuse; the older app says so once, at its first start, and carries on.

Your settings and Library stay when you uninstall, and the older version uses them as far as it
can:

- Settings: it reads the settings it knows. Since 2.0.0, settings only a newer version knows are
  kept when an older one saves, so going forward again finds them. Versions before 2.0.0 write
  only their own settings: after changing a setting there, the newer version's other settings
  (Library, memory, Explore, …) are back to their defaults.
- The Library's index is built again by a version that uses another kind of index.
- LBD's database (remembered Explore views, chosen previews): one made by a newer version is put
  aside (`catalog.broken-<time>.sqlite`) and a new one started, and the viewer says so.
- Labels are in the data files and the Library's label files, not in the program.

## Versions

The viewer and every language module of one release share one version number; install the
modules from the same release as your viewer (its Language modules page shows the version). Each
file records the format version it needs, the lowest that holds its content
([Concepts](concepts.md)). The modules handle files from other versions like this:

- Files from older versions are always readable.
- Files with a newer minor format version are read, with a warning.
- Files with a newer major format version are refused, with a message to update.

Use the same LBD version on every computer that changes the same files: an older version can drop
what it doesn't know when it saves a file ([Several computers](several-computers.md)).
