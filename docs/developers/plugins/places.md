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

## A file action

![A file's right-click menu with a plugin's file actions at its end](img/plugin-file-menu.png){ width="560" }

1. The plugin's entries, after LBD's own, behind a line.

For work on one file: an entry at the end of the file's right-click menu (in the Library and in
the Files view, after LBD's own entries, behind a line, its tooltip naming the plugin) and a
small button on the Library's selected file's **Actions** line, under its head. The line has room for
a few: the ones the user starred, else the two used last; **All (N) ▾** lists every one by plugin
(plugins in the order of Settings → **Plugins**, each plugin's file actions in its manifest's
order). Buttons show the title without a closing "…"; keep titles short, they are never cut. `suffixes` says which files it is offered on (none: `.lbd` files).

![The Library with LBD's test plugin on: its actions under the selected file](img/plugin-library.png)

1. The selected file's **Actions**, with the plugin's file actions.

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
(peak)*. LBD offers **Convert to .lbd…** by itself, first in that menu and in **Actions**, on
every file a converter takes ([Converters](kinds/converters.md)); a file action that names a
converter (`converter = "…"`) is no longer needed.

## An action on several files

![☰ → Tools → LBD Demo: the test plugin's commands, actions and page](img/plugin-tools.png){ width="560" }

1. The plugin's submenu in **☰ → Tools ▸** *the plugin* **▸**: its commands, its actions on the
   selected files, its pages and its settings.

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

## A tab in the Inspector

![Explore's Inspector with the test plugin's tab](img/plugin-panel-tab.png)

1. The plugin's tab, after LBD's.
2. What its function returned, drawn by LBD as a table.

For facts about the open file: a tab in the Inspector of Explore, Figure or both (`pages`),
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

An item in the status bar at the bottom of every page. Its text is either made by LBD from its
counts (`text`) or the text its function returns. A click opens its box, a small box above the
item (▴ on the item while it is open; Esc, a click outside it or a second click closes it):

- its head: the item's `title` and the plugin;
- **Files in the Library:** its counts, one row each, with the number LBD counted; a click opens
  the Library with that search;
- the state its function gives: rows of name and value;
- its buttons: the plugin's own commands, file actions or pages, by their titles.

Each part shows only when it has rows. An item that counts the files not checked yet, hidden when
there are none, with a button that runs one of the plugin's commands:

```toml
[[contributions.commands]]
name = "check"
title = "Check the selected files"
function = "my_checks.work:check"
on = "selected_files"
parameters.files = { x-lbd-kind = "files", title = "Files" }

[[contributions.status_items]]
name = "checking"
title = "Checking"
text = "Not checked: {not_checked}"
hide_when_zero = "not_checked"
buttons = ["commands/check"]

  [[contributions.status_items.counts]]   # a title and a Library search: LBD counts the files
  name = "not_checked"
  title = "Not checked yet"
  search = "-tag:checked"
```

- `text`: the words in the bar, with one or more counts by name in braces (at most 80
  characters). Without it, the bar shows the text the function returns.
- `hide_when_zero`: one of its counts; the item is hidden while that count is known to be 0
  ("nothing to do"). While it isn't known (the Library still reading your folders after LBD
  starts, a count not whole), the item shows, with "…" or "?" for the count.
- `buttons`: `"commands/<name>"`, `"file_actions/<name>"` or `"pages/<name>"`, each one of the
  plugin's own parts. A command runs as from the ☰ menu (its form first, if it has parameters), a
  file action on the file selected in the Library, a page opens (or its floating window).
- `title`: the tooltip, and the head of the box.
- `refresh`: ask the function again every so many seconds, at least 10. Only while LBD's window is
  shown and the item is on screen; for a text that changes by itself. After a failure it isn't
  asked on the timer again until one of the times below.
- `function`: optional when `text` is given. It is called when the item is shown, when the
  plugin's settings are saved, when the plugins change, when one of the plugin's jobs starts or
  ends, and on `refresh`.

LBD's test plugin (`tests/plugins/lbd-demo` in LBD's repository) has an item with a function, counts,
buttons and `refresh = 60`, and a second one, shown only while its count isn't 0:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:status_item_hidden"
```

### Counts: LBD counts, the plugin never sees the files

A count is a title and a Library search, written as in the Library's search box
([Search](../../viewer/search.md)). LBD runs the search over the whole Library, shows how many
files it finds, and keeps the number current as files are added, changed, starred or labelled:
the same number the Library lists for that search. The plugin is never given the file list and
its code doesn't run for it. Until the Library has read your folders once after LBD starts, no
count is known (a count then could be too low): the bar shows "?", the box says *the Library is
still reading your folders*, and the counts follow when the read ends.

Counts come from two places:

- **The manifest**, `[[contributions.status_items.counts]]` as above: fixed, counted without
  running the plugin. Each has a `name`, which `text` and `hide_when_zero` use.
- **The function**, for counts that depend on the plugin's settings: `lbd.plugins.Count(title,
  search)` items in its answer, beside its state rows (plain `(name, value)` pairs). They are
  shown after the manifest's and change when the function is asked again.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/views.py:status"
```

A plugin's Library columns ([Library columns](kinds/library-columns.md)) are searched with
`col.<plugin-id>.<column>:`, so a count can find files by them: `Count("Fit quality below 0.9",
"col.lbd-fit.quality:<0.9")`. Results a plugin keeps in a file aren't searchable; a column, or
a metadata entry the plugin proposes, is.

A search with a mistake the Library would read as plain text (an unknown field, an unclosed
quote, a bad pattern) is refused: it isn't counted, and the plugin's card in Settings → Plugins
and its log say which count and why. `lbd plugin check` checks the manifest's searches, and those
of the `Count`s the function returns, the same way. A plugin has at most 20 counts in all.

LBD keeps the counts current after the Library changes, giving way to the user's own work: not
while it indexes folders, at most every 2 s, and a count with a `/pattern/` not while a search is
checking one. A count is never shown too low: when a pattern couldn't check every file in time
(or wasn't counted now), the count shows `?` in the bar and ⚠ in its box, the tooltip saying why,
and LBD counts it again after 30 s. Patterns are the slowest searches: a count narrowed by other
fields first (`date:`, `points:`) is checked on fewer files.

A function that fails shows the plugin's name with ⚠ in place of the item; its tooltip says what
happened, and a click shows the plugin's log for that call in the Output panel.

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

1. The page in the top bar, after Figure (a work page).
2. LBD's **Files** view, listing the kinds of file the page names.
3. The page's own file tabs.
4. The page's content: its title, the file open on it, then the plugin's own screen
   ([sandboxed](kinds/own-screen.md)).

A plugin can add a page to the top bar, behind a thin line after LBD's own pages, with the
tooltip *A page of* the plugin: a work page (`kind = "work"`) in the left group after Figure, a
settings-like page (`kind = "settings"`) in the right group after Styles and Language modules. In
a narrow window the plugins' pages fold into the **⋯** menu (Library, Explore and Figure never
do). Its pages are also in ☰ → Tools ▸ the plugin.

```toml
[[contributions.pages]]
name = "demo_page"
title = "Demo page"
ui = "ui/index.html"
kind = "work"
files = true
file_kinds = ["lbd", "image", ".demo.txt"]
files_list = "folders"
```

| Key | Means |
|---|---|
| `kind` | `"work"` (default): a work page, with the left bar; `"settings"`: a settings-like page without it |
| `files` | `true`: LBD's **Files** view is in its left bar, and it has a row of file tabs |
| `file_kinds` | what its Files view lists (default `["lbd"]`): `"lbd"`, `"style"`, `"image"`, and endings of the plugin's own, such as `".demo.txt"` (a dot, then letters, digits, `.`, `_` or `-`; anything else is refused when the manifest is read) |
| `files_list` | the list its Files view opens on the first time: `"library"` (default, the Library selection) or `"folders"`; after that the user's choice on the page is kept (in that browser tab) |
| `empty_folders` | its **Folders**: `"show"` (default) every folder, or `"hide"` the folders that hold none of its `file_kinds`, in them or below them |
| `ui` | the page's own content: an HTML file in the package, shown sandboxed ([A plugin's own screen](kinds/own-screen.md)) |
| `opens` | `"page"` (default): in the top bar; `"window"`: a floating window, opened from ☰ → Tools → the plugin |
| `size`, `resizable`, `copies` | a window's starting size, a fixed size, how many may be open at once ([Windows](kinds/own-screen.md#windows)) |

A work page with `files = true` follows LBD's rules for files:

- Switching to it with no file open there opens **Files**, as Explore and Figure do.
- Its file tabs work as Figure's: a click shows a file in a preview tab, a double-click keeps it
  open; a tab's menu closes it or moves it to another browser tab. A file is open in one browser
  tab at a time, so its changes can't conflict.
- Every file list's **Open in …** offers the page for the files it lists.
- Its lists follow `file_kinds`. The **Library selection** lists `.lbd` files only, always, and
  **Starred** the starred `.lbd` files (only data files have a star): both are offered when
  `file_kinds` has `"lbd"`. **Folders** and **Recent** list the page's kinds. Without `"lbd"` in
  `file_kinds`, its Files view offers only **Folders** and its own **Recent**, of its own kinds.
- With `files_list = "folders"` while **Folders** is off in Settings → **Files sidebar**, the Files
  view opens on what is offered, and LBD shows one line at its top: *This page lists its files in
  Folders, which is off: Settings → Files sidebar.*, with the way there. The line goes once
  Folders is on. LBD says it, so the page needs no code for it.
- With `empty_folders = "hide"`, LBD looks through the folders in the background, folder by folder,
  and a folder shows once a file of the page's kinds is found in it or below it; while LBD still
  looks, *Looking through folders…* stands at the tree's end. A folder LBD can't read (offline, no
  permission) shows, marked ⚠, rather than vanish, and so does one LBD doesn't look through: a link
  or a Windows junction below it is never followed (it may lead outside your folders), and a folder
  with more than 20,000 folders below it, or one that takes over 10 s, counts as too large to look
  through. The folders you added always show.
- A file of its own kinds (an ending such as `.demo.txt`) added to a folder shows when the folder is
  opened again: LBD watches folders for the kinds of file it knows. With `empty_folders = "hide"`,
  LBD looks again every ten seconds, so a folder that gets such a file shows by itself.
- When its plugin is turned off, the page closes and its files are given back.
