---
search:
  boost: 0.3
---
# Places in the window

A plugin declares what it adds in its [manifest](manifest.md); LBD draws each part in LBD's own
look, after LBD's own items, and only while the plugin is on: turning a plugin off removes all
its parts at once, in every browser tab. A part whose content comes from the plugin calls its
function when it is shown; the function runs in the plugin's own process ([How they run, and the
rules](rules.md)). A failure is said where the part is, named by the plugin, with **Show in
Output** for that call's lines in the plugin's [log](log-and-debugging.md).

LBD asks a part's function only while the part is on screen (not for a hidden tab), asks once for
parts that ask the same, and asks again once, a second later, when the plugin was busy with
another call. What it shows of an answer is bounded: a list or a panel's facts show their first
200 rows and say how many more there are, a status item at most 80 characters and a message at
most 300 (the whole text in the tooltip). An answer larger than 256 KB is refused as the plugin's
failure: return what a person reads, not data.

The examples on this page are LBD's test plugin, `tests/plugins/lbd-demo`, which has one item in
every place. (They are included from its files: shown on the docs site, `uv run mkdocs serve`, not
in this page's source.)

## Files reach a plugin through a declared parameter

A command, a file action, an action on several files, a panel tab or an automation is handed a
file only through a parameter its manifest declares for it, never as an undeclared argument.
(Converters, readers and exporters get theirs by fixed argument names, `path`, or `target` with
`source`, `table` or `figure`: see [their pages](kinds/index.md); a Library column's extractor gets each file's header.)

| `x-lbd-kind` | Where | LBD fills it with |
|---|---|---|
| `"file"` | a file action, a panel tab | the path of the file it was chosen on (the right-clicked or selected file; the file open on the page) |
| `"file"` | an automation | the path of the new file in the watched folder |
| `"files"` | an action on several files, a command with `on = "selected_files"` | the paths of the selected files, as a list |

Each of these has at most one such parameter; an action on several files must have its
`"files"`, an automation its `"file"`; `lbd.plugins` refuses anything else when it reads the manifest. Every other parameter
is asked in a form before the call (drawn from its JSON Schema, each field showing its `default`;
**Run** or **Cancel**); a field left alone gets its default. Elsewhere a `"file"` parameter is typed in that
form like any other.

## A section in the Library

![The Library with LBD's test plugin on: its section in the left column, and its box under the selected file](img/plugin-library.png)

1. The plugin's section, after Needs attention (unfolded here).
2. The plugin's box under the selected file: its file actions (see [A file action](#a-file-action)).

For groups of files the plugin knows about: a fold in the Library's left column, after **Needs
attention**, drawn like it. It starts folded (out of the way); whether it is open is remembered in
the browser. Its rows are asked of the plugin when it is unfolded, and again when the plugins
change.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:library_section"
```

The function takes no files and returns a list of rows, each `{"label": …, "count": …, "detail":
…, "search": …}` (only `label` is needed; a plain value is a label). A row with `search` (one part
of the [Library's search](../../viewer/search.md), such as `tag:fitted`) filters the list as the
rows of Needs attention do: a click adds that part to the search and marks the row ✓, a second
click takes it out. A row without `search` is shown as text.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/views.py:groups"
```

## A file action

![A file's right-click menu with a plugin's file actions at its end](img/plugin-file-menu.png){ width="560" }

1. The plugin's entries, after LBD's own, behind a line.

For work on one file: an entry at the end of the file's right-click menu (in the Library and in
the Files view, after LBD's own entries, behind a line, its tooltip naming the plugin) and a
button in the selected file's box in the Library (one box per plugin, under the file's labels).
`suffixes` says which files it is offered on (none: `.lbd` files).

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:file_action"
```

The function gets the file's path in its `"file"` parameter and the form's values in the others,
by name. What it returns is said in a message named by the plugin (a text as it is, anything else
as JSON; `None`: "… is done.").

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/commands.py:fit_file"
```

Right-clicking `b.lbd` → **Fit this file…** → **Run** shows *LBD Demo: file action ran on b.lbd
(peak)*. A file action may name one of the plugin's converters (`converter = "…"`) instead of a
function: it is listed the same way (with no `suffixes` of its own, on the files the converter
takes) and opens **Convert to .lbd…** ([Converters](kinds/converters.md)).

## An action on several files

![☰ → Tools → LBD Demo: the test plugin's commands, actions and page](img/plugin-tools.png){ width="560" }

1. The plugin's submenu in **☰ → Tools**: its commands, its actions on the selected files, its
   pages and its settings.

For work on the selected files: with several files selected in the Library, a button in their box
(one box per plugin) and an entry at the end of their right-click menu; in **☰ → Tools →** *the
plugin* it works on the files selected in the Library (with none selected it says so, and isn't
called).

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:action"
```

The function gets every selected path in its `"files"` parameter (a list); it returns what is
said, as a file action does.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/commands.py:count_files"
```

Three selected files → **Count the selected files** shows *LBD Demo: 3 files*.

## A tab in the file panel

![Explore's file panel with the test plugin's tab](img/plugin-panel-tab.png)

1. The plugin's tab, after LBD's.
2. What its function returned, drawn by LBD as a table.

For facts about the open file: a tab in the file panel of Explore, Figure or both (`pages`),
after LBD's tabs. Its content is asked when the tab is shown, and again for another file or when
the plugins change; the tab shown last is shown again next time, and a plugin turned off takes
its tab away (the panel goes back to its first tab).

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:inspector_tab"
```

The function gets the open file's path if it declares a `"file"` parameter (a tab has no form, so
that is its only parameter). It returns pairs of name and value, drawn as a table; anything else
is shown as its text.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/views.py:inspector"
```

## Views in the side bars

![Explore with the test plugin's view open in the left bar, and its status item](img/plugin-side-bars.png)

1. The plugin's views in the left bar, below a line under LBD's **Files**.
2. Its view, open (here beside the page, as it prefers): the list its function returned.
3. Its [status item](#status-items).

The work pages (Library, Explore, Figure, and a plugin's own work page) have a left bar of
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
| `pages` | the work pages it is on: `"library"`, `"explore"`, `"figure"`, or the `name` of one of the plugin's own work pages (`"demo_page"`; see [Pages of its own](#pages-of-its-own)). Default: Explore and Figure. A bar with no view for the page is hidden |
| `prefers` | `"float"` (default: over the page) or `"push"` (beside it, the page makes room). In a window narrower than 1280 px every view floats; a right bar's view always floats. The user's pin in the view's header overrides it in a wide window |
| `icon` | an SVG or PNG in the package (a plain path with `/`, no `..`; at most 64 KB) for the bar; without one the bar shows the title's first letter |

The function returns a list. Each item is a text, or a table with `label` and optionally `count`
and `detail`:

```python
def runs(ctx=None):
    return [{"label": "Group A", "count": 41}, {"label": "Group B", "count": 128}]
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

![Jobs in the status bar with a plugin's long work running](img/plugin-jobs.png){ width="560" }

1. The plugin's job: its title, the plugin's name, how far it is and **Stop**.

A command, a file action or an action on selected files can run long (it gets its files as above). LBD lists such a call in
**Jobs** (the status bar) once it has run for a second, or as soon as it reports progress:

```python
def count_slowly(ctx=None):
    for i in range(20):
        ctx.progress(i, 20, f"step {i + 1} of 20")    # raises Cancelled after Stop
        ...
```

The job shows the contribution's title, the plugin's name, the progress and its words, and
**Stop**. Stop sets the call's cancel flag: the plugin's next `ctx.progress()`,
`ctx.check_cancel()` or `ctx.row()` raises `Cancelled`, and LBD ends the plugin's process if it goes on for 5 more
seconds. A failed job keeps the plugin's words, with **Show in Output**.

## Pages of its own

![The test plugin's own page with LBD's Files view and a file tab](img/plugin-page.png)

1. The page in the top bar, after LBD's pages.
2. LBD's **Files** view, listing the kinds of file the page names.
3. The page's own file tabs.
4. The page's content: its title, the file open on it, then the plugin's own screen
   ([sandboxed](kinds/own-screen.md)).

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
| `file_kinds` | what its Files view lists (default `["lbd"]`): `"lbd"`, `"style"`, `"image"`, and endings of the plugin's own, such as `".demo"` (a dot, then letters, digits, `.`, `_` or `-`; anything else is refused when the manifest is read) |
| `ui` | the page's own content: an HTML file in the package, shown sandboxed ([A plugin's own screen](kinds/own-screen.md)) |
| `opens` | `"page"` (default): in the top bar; `"window"`: a floating window, opened from ☰ → Tools → the plugin |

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
