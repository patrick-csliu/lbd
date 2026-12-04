# lbd-demo: LBD's test plugin

**For LBD's own tests only. Not for users; never installed, never shipped.**

It is not useful on purpose: it puts one item in **every place a plugin can use** (plan 30), so the
tests (and a developer looking at the viewer) can check that each place works and looks right:
the ☰ menu's Tools (commands, an action on several selected files), the left and right side bars,
the Library's section and selected-file box, a file's right-click menu, Explore's analyses, the
file panel's tab on Explore and Figure, Figure's export, the status bar and jobs, Settings →
Plugins with its settings form, a page of its own, a converter and a reader (of a made-up text
table, `# demo-table 1` then rows of time and signal, `*.demo.txt` / `*.demo`), a theme (Settings →
General → Colours), a plot type, a drawing addition, an axis format, plot options on curves and a
style preset (`lbd-demo.print`, `src/lbd_demo/styles/`). Each item's function
returns a fixed text naming its place (the command: "LBD Demo: command ran"; the status item:
"Demo: 0 jobs"), so a test can see which place called it.

- `src/lbd_demo/lbd-plugin.toml`: the manifest (what it adds and declares). LBD reads it without
  importing the plugin's code.
- `src/lbd_demo/*.py`: the functions behind each item; each returns fixed, made-up results.

How it is used:

- `lbd.plugins` finds it without importing it: as a development folder
  (`lbd.plugins.discover(dev_folders=["tests/plugins/lbd-demo"])`), and the tests also install a
  copy into a scratch folder to find it by its entry point and in LBD's plugin folder
  (`languages/python/tests/test_plugins_discovery.py`). Never `pip install` it into an environment
  you use, and never run `uv` inside this folder (uv would take it for the project and install it).
- To see it in a viewer: `lbd-view --plugin-dev tests/plugins/lbd-demo` (scratch settings, the
  mock data). The viewer's browser tests load it the same way (the `demo_viewer` fixture of
  `viewer/tests/e2e/conftest.py`).
- The failure paths (crash, hang, printing, writing into a data file) are in the second test plugin,
  `tests/plugins/lbd-crash`, so this one stays readable.

**When a new place for plugins is added to LBD, add one item for it here** (its manifest part and
its function), so every place is checked with this plugin.
