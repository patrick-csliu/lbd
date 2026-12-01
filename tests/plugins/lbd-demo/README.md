# lbd-demo: LBD's test plugin

**For LBD's own tests only. Not for users; never installed, never shipped.**

It is not useful on purpose: it puts one item in **every place a plugin can use** (plan 30), so the
tests (and a developer looking at the viewer) can check that each place works and looks right:
the ☰ menu's Tools, the left and right side bars, the Library's section and selected-file box, a
file's right-click menu, Explore's analyses and inspector tab, Figure's export, the status bar and
jobs, Settings → Plugins with its settings form, a converter, a theme.

- `src/lbd_demo/lbd-plugin.toml`: the manifest (what it adds and declares). LBD reads it without
  importing the plugin's code.
- `src/lbd_demo/*.py`: the functions behind each item; each returns fixed, made-up results.

How it is used (once plugin support exists, plan 30):

- Tests load it from this folder with the development-plugin mode and check every place.
- To see it in a viewer: `lbd-view --plugin-dev tests/plugins/lbd-demo` (scratch settings, the mock
  data).

Until then, the viewer's layout experiment (branch `plugin-design`) uses a stand-in written in the
page (`viewer/web/src/plugins/demoPlugin.ts`), with the same items.

When a new place for plugins is added to LBD, add one item for it here.
