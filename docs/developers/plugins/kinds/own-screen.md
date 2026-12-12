---
search:
  boost: 0.3
---
# A plugin's own screen

A page (`[[contributions.pages]]`, see [Places in the window](../places.md)) shows the plugin's
own HTML: its `ui` file in the plugin's package, and the files beside it (scripts, styles,
pictures, fonts). `ui` is a plain path in the package, with `/`, ending in `.html` (no `..`, drive,
`\` or leading `/`; `lbd plugin check` says so). A page with `opens = "window"` is shown in a
floating window: see [Windows](#windows) below.

(The manifest parts and code included on this page from LBD's test plugin or an example are shown
on the docs site, `uv run mkdocs serve`, not in this page's source.)

## Sandboxed

The screen is an `<iframe sandbox="allow-scripts">` from `/plugin-ui/<id>/<key>/<ui>` (the key
is new each time the screen is opened and serves only that plugin's files, so other websites
can't find out which plugins are on, and a screen can't load another plugin's). It runs in an
origin of its own, so it can't read LBD's page, its token, its storage or cookies. Its answer's
security header (CSP) lets it:

- run scripts only from files in its own folder and LBD's `/plugin-ui/lbd-screen.js`; a script
  written into the HTML doesn't run;
- use styles from its folder, LBD's `/plugin-ui/lbd-screen.css` (and inline styles), pictures from its folder or `data:`, fonts from
  its folder;
- connect nowhere: `fetch`, `XMLHttpRequest` and WebSocket are refused, to LBD's `/api/` too.

Only the files under the `ui` file's folder are served, only while the plugin is on.

Loading another site in the screen's place (a link, `location`) is refused by the browser: LBD's
own page lets a frame show only LBD's addresses. WebRTC isn't refused: that a plugin's own screen
sends nothing through WebRTC (the browser lets that through: no security header can refuse it) is
an agreement ([Internet](internet.md)).
A page the screen loads in its own place, one of the plugin's own included, never gets LBD's
channel: LBD hands it only to the document it served for that opening. When the page notices the
screen left its own page, LBD closes the screen, says so once, and writes a Warning in the
plugin's [log](../log-and-debugging.md); **Open again** shows it afresh. So a plugin with a screen
is trusted like any other plugin: see [Internet](internet.md).

## Talking to LBD

LBD's script gives the screen `lbd`; each request answers with a Promise:

| Request | Answer |
|---|---|
| `lbd.call("kind/name", args)` | One of the same plugin's contributions a page calls (`commands`, `file_actions`, `actions`, `views`, `inspector_tabs`, `status_items`; analyses, exporters, automations and converters only run from their own places, where LBD gives them their data, target or folder: called here, LBD refuses and says where), as the page calls it; a file it names must be in your folders, and is read-only for the call: `{value, warnings}` (and `saved`, `seed` when there are). A failure rejects, and LBD says it with **Show in Output**. Results to keep in a file and proposed metadata are asked in LBD's own dialog, as from a menu (never in the screen), which says they were asked by the plugin's own screen; the answer comes before anything is written. |
| `lbd.selection()` | `{files, file}`: the Library's selected files, and the file open on the page (or null). |
| `lbd.toast(text)` | A message in LBD's messages, as the plugin's: "<name> (plugin): <text>". |
| `lbd.theme()` | `{scheme, colors}`: `"light"` or `"dark"`, and LBD's colours (`bg`, `panel`, `text`, `muted`, `border`, `accent`, `accent-text`, `danger`, `warn`) as CSS values. |
| `lbd.on("theme", f)` | `f(theme)` when the theme changes. |
| `lbd.on("file", f)` | `f(path)` when another file is opened on the page (null: none is open). The file open at first: `lbd.selection()`. |
| `lbd.context()` | `{page, for, title, file}`: the page's name; in a window, what it was opened for (`for`, or null) and its own title; the file it is for, or the file open on the page (or null). |
| `lbd.openWindow(page, {for, title})` | Opens one of the same plugin's window pages, for `for` (a text, at most 200 characters; left out: a new copy) with its own `title` (at most 60 characters): `{opened: "new"}`, or `{opened: "front"}` when a copy for that `for` is open. Refused when the page isn't one of the plugin's window pages, or its `copies` are open (said to the user too). At most 5 a second. |
| `lbd.setTitle(text)` | In a window: its own words in its title bar ("Values · A"), at most 60 characters. Refused on a page. |

**LBD's look**, if you want it: `<link rel="stylesheet" href="/plugin-ui/lbd-screen.css">` gives plain
buttons, fields, tables and text LBD's look, light or dark, and follows the theme. LBD's colours are there
as `--lbd-bg`, `--lbd-panel`, `--lbd-text`, `--lbd-muted`, `--lbd-border`, `--lbd-accent`,
`--lbd-accent-text`, `--lbd-danger` and `--lbd-warn` for your own styles (set by LBD's script, with or
without the stylesheet).

The demo's screen:

```html
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/ui/index.html"
```

```javascript
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/ui/screen.js"
```

LBD's script and the page talk over a channel the page hands the screen's document once it
loaded; LBD answers nothing else. At most 5 `lbd.call` and 5 `lbd.toast` in any second are taken
(more are refused, said once), and at most 2 `lbd.call` wait for their answers at once (another
is refused at once: "wait for the earlier call"). A call the screen makes saves no files:
`ctx.save_summary` is refused there ("a plugin's screen can't save files; use its action or
command"), since nobody asked for it; the same contribution from its menu saves its summary.

## Windows

A page with `opens = "window"` is a floating window over LBD's pages. The user moves it by its
title bar and resizes it by its edges and corners (at least 240 × 160 pixels, at most the browser
window), minimises it to its title bar and maximises it to the whole browser window; a press anywhere
in it, its screen included, brings it to the front. With the keyboard: the title bar can be focused (Tab); the arrow keys move
it, Shift+arrows resize it. Esc doesn't close it: Esc belongs to the screen.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:demo_window"
```

| Key | Means |
|---|---|
| `size` | `[width, height]` it starts with, in pixels (default `[420, 360]`; 240 × 160 to 4000 × 4000) |
| `resizable` | `false`: a fixed size; the user only moves it (no maximise) |
| `copies` | how many windows of this page may be open at once: a whole number from 1, or `"any"` (default) |

**Copies.** Each window of the page is opened *for* something, a key: an image's name, a value's
name. Opening the page for the same key again brings that window to the front; without a key each
opening is a new window. With `copies = 2`, a third one brings the oldest to the front instead, and
LBD says "at most 2 … windows can be open at once". So one window per value needs no number: the
plugin opens one for each value.

**Who opens them.** The user from ☰ → **Tools** → the plugin, for the file open on the page (a new
window when none is open); the plugin's screen with `lbd.openWindow`; a command, file action or
action by returning `lbd.plugins.OpenWindow` (alone or in a list with other values; its message is
then not shown, the window says it). Each opens only its own plugin's windows; another kind of
contribution returning one is refused, as is a page that isn't a window page.

```python
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/commands.py:open_window"
```

**Kept.** Each window's place and size are kept per key in the browser (as LBD's panel sizes), so
it opens there again in any browser page; the windows open in a browser page when it is reloaded
open again where they were, each with its key and title. A plugin version with
another `size` starts its windows afresh. A window opened for a file closes when that file is
closed; the windows of a plugin turned off close.

`examples/plugins/lbd-textdata` in LBD's repository has a work page of its own whose Files view lists its kind of file beside data files
(`file_kinds = ["lbd", ".table.txt"]`) and opens on **Folders** (`files_list = "folders"`), where those files are, listing only the folders that hold some (`empty_folders = "hide"`), and whose screen describes the table open on it (`ui/`).
