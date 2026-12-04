---
search:
  boost: 0.3
---
# Places in the window

A plugin declares what it adds in its [manifest](manifest.md); LBD draws each part in LBD's own
look, after LBD's own items, and only while the plugin is on: **turning a plugin off removes all
its parts at once**, in every browser tab. A part whose content comes from the plugin calls its
function when it is shown; the function runs in the plugin's own process ([How they run, and the
rules](rules.md)). A failure is said where the part is, named by the plugin, with **Show in
Output** for that call's lines in the plugin's [log](log-and-debugging.md).

The examples on this page are LBD's test plugin, `tests/plugins/lbd-demo`, which has one item in
every place.

## Files reach a plugin through a declared parameter

A plugin is handed a file only through a parameter its manifest declares for it, never as an
undeclared argument:

| `x-lbd-kind` | Where | LBD fills it with |
|---|---|---|
| `"file"` | a file action, a panel tab | the path of the file it was chosen on (the right-clicked or selected file; the file open on the page) |
| `"files"` | an action on several files, a command with `on = "selected_files"` | the paths of the selected files, as a list |

Each of these has at most one such parameter, and an action on several files must have its
`"files"`; `lbd.plugins` refuses anything else when it reads the manifest. Every other parameter
is asked in a form before the call (drawn from its JSON Schema, each field showing its `default`;
**Run** or **Cancel**); a field left alone gets its default. Elsewhere a `"file"` parameter is typed in that
form like any other.

## A section in the Library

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
function: it is listed the same way.

## An action on several files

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
