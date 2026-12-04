---
search:
  boost: 0.3
---
# Plugins: places in the window

A plugin never draws its own buttons or menus. It **declares** what it adds in its
[manifest](manifest.md), and LBD draws each part in LBD's own look, at fixed places, after LBD's
own items, only while the plugin is on. Turning the plugin off removes all its parts at once.
A part whose content comes from the plugin (a view's list, a status item's text) calls the
plugin's function when it is shown, and again when the plugins change.

This page lists the places of the window's side bars, status bar and pages. Each manifest part
below is taken from LBD's test plugin (`tests/plugins/lbd-demo`).

## Views in the side bars

The **work pages** (Library, Explore, Figure, and a plugin's own work page) have a left bar of
icons, and a right bar when a plugin has a view for the page. A view is a list drawn by LBD from
what its function returns.

```toml
[[contributions.views]]
name = "runs"
title = "Demo runs"
side = "left"
pages = ["explore", "library"]
prefers = "push"
function = "lbd_demo.views:runs"
icon = "ui/runs.svg"
```

| Key | Means |
|---|---|
| `side` | `"left"` (default) or `"right"` |
| `pages` | the work pages it is on: `"library"`, `"explore"`, `"figure"` (default: Explore and Figure). A bar with no view for the page is hidden |
| `prefers` | `"float"` (default: over the page) or `"push"` (beside it, the page makes room). In a window narrower than 1280 px every view floats; a right bar's view always floats. The user's pin in the view's header overrides it in a wide window |
| `icon` | an SVG or PNG in the package (at most 64 KB) for the bar; without one the bar shows the title's first letter |

The function returns a list. Each item is a text, or a table with `label` and optionally `count`
and `detail`:

```python
def runs(ctx=None):
    return [{"label": "Cooldown 12", "count": 41}, {"label": "Cooldown 11", "count": 128}]
```

A view starts closed: the user opens it with its icon. One view is open at a time on each side; on
the left, a plugin's view takes the place of LBD's Files until the Files icon brings it back. The
icon's tooltip names the view and the plugin. A failure of the function is shown in the view,
naming the plugin, with **Show in Output**.

## Status items

An item in the status bar at the bottom of every page: the text its function returns.

```toml
[[contributions.status_items]]
name = "status"
function = "lbd_demo.views:status"
```

`title` (optional) is its tooltip. The function is called when the item is shown, when the plugins
change, and when one of the plugin's jobs starts or ends, so it can say how many are running. A
failure shows the plugin's name with ⚠; its tooltip says what happened, and a click shows the
plugin's log for that call in the Output panel.

## Long work in Jobs

A command, a file action or an action on selected files can run long. LBD lists such a call in
**Jobs** (the status bar) once it has run for a second, or as soon as it reports progress:

```python
def count_slowly(ctx=None):
    for i in range(20):
        ctx.progress(i, 20, f"step {i + 1} of 20")    # raises Cancelled after Stop
        ...
```

The job shows the contribution's title, the plugin's name, the progress and its words, and
**Stop**. Stop sets the call's cancel flag: the plugin's next `ctx.progress()` or
`ctx.check_cancel()` raises `Cancelled`, and LBD ends the plugin's process if it goes on for 5 more
seconds. A failed job keeps the plugin's words, with **Show in Output**.

## Pages of its own

A plugin can add a page to the top bar's right group (beside Styles and Language modules; in a
narrow window they fold into the **⋯** menu). Its pages are also in ☰ → Tools → the plugin.

```toml
[[contributions.pages]]
name = "demo_page"
title = "Demo page"
ui = "ui/index.html"
kind = "work"
files = true
file_kinds = ["lbd", "image", ".demo"]
```

| Key | Means |
|---|---|
| `kind` | `"work"` (default): a work page, with the left bar; `"settings"`: a settings-like page without it |
| `files` | `true`: LBD's **Files** view is in its left bar, and it has a row of file tabs |
| `file_kinds` | what its Files view lists (default `["lbd"]`): `"lbd"`, `"style"`, `"image"`, and endings of the plugin's own, such as `".demo"` |
| `ui` | the page's own content, shown sandboxed (a later version of LBD shows it; until then LBD shows the page's frame) |

A work page with `files = true` follows LBD's rules for files:

- Switching to it with no file open there opens **Files**, as Explore and Figure do.
- Its file tabs work as Figure's: a click shows a file in a preview tab, a double-click keeps it
  open; a tab's menu closes it or moves it to another browser tab. A file is open in one browser
  tab at a time, so its changes can't conflict.
- Every file list's **Open in …** offers the page for the files it lists.
- Without `"lbd"` in `file_kinds`, its Files view offers only **Folders** and its own **Recent**:
  the Library and Starred list data files.
- A file of its own kinds (an ending such as `.demo`) added to a folder shows when the folder is
  opened again: LBD watches folders for the kinds of file it knows.
- When its plugin is turned off, the page closes and its files are given back.
