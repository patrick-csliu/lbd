---
search:
  boost: 0.3
---
# A plugin's own screen

A page (`[[contributions.pages]]`, see [Places in the window](../places.md)) shows the plugin's
own HTML: its `ui` file in the plugin's package, and the files beside it (scripts, styles,
pictures, fonts). `ui` is a plain path in the package, with `/`, ending in `.html` (no `..`, drive,
`\` or leading `/`; `lbd plugin check` says so). A page with `opens = "window"` is shown in a floating window, opened from ☰ →
**Tools** → the plugin's name.

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml:demo_window"
```

## Sandboxed

The screen is an `<iframe sandbox="allow-scripts">` from `/plugin-ui/<id>/<key>/<ui>` (the key
is new each time LBD starts, so other websites can't find out which plugins are on). It runs in an
origin of its own, so it can't read LBD's page, its token, its storage or cookies. Its answer's
security header (CSP) lets it:

- run scripts only from files in its own folder and LBD's `/plugin-ui/lbd-screen.js`; a script
  written into the HTML doesn't run;
- use styles from its folder (and inline styles), pictures from its folder or `data:`, fonts from
  its folder;
- connect nowhere: `fetch`, `XMLHttpRequest` and WebSocket are refused, to LBD's `/api/` too.

Only the files under the `ui` file's folder are served, only while the plugin is on.

The security header can't stop everything a page can do: a screen that loads another page in its
own place (a link, `location`) could carry what it was shown along, and WebRTC isn't refused. When
the page notices the screen left its own page, LBD closes the screen, says so once, and writes a
Warning in the plugin's [log](../log-and-debugging.md); **Open again** shows it afresh. So a
plugin with a screen is trusted like any other plugin: see [Internet](internet.md).

## Talking to LBD

LBD's script gives the screen `lbd`; each request answers with a Promise:

| Request | Answer |
|---|---|
| `lbd.call("kind/name", args)` | One of the same plugin's contributions a page calls (`commands`, `file_actions`, `actions`, `views`, `library_sections`, `inspector_tabs`, `status_items`, `analyses`; exporters, automations and converters only run from their own places), as the page calls it; a file it names must be in your folders, and is read-only for the call: `{value, warnings}` (and `saved`, `seed` when there are). A failure rejects, and LBD says it with **Show in Output**. Results to keep in a file and proposed metadata are asked in LBD's own dialog, as from a menu (never in the screen); the answer comes before anything is written. |
| `lbd.selection()` | `{files, file}`: the Library's selected files, and the file open on the page (or null). |
| `lbd.toast(text)` | A message in LBD's messages, with the plugin's name. |
| `lbd.theme()` | `{scheme, colors}`: `"light"` or `"dark"`, and LBD's colours (`bg`, `panel`, `text`, `muted`, `border`, `accent`, `accent-text`, `danger`, `warn`) as CSS values. |
| `lbd.on("theme", f)` | `f(theme)` when the theme changes. |

The demo's screen:

```html
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/ui/index.html"
```

```javascript
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/ui/screen.js"
```

LBD's script and the page talk over a channel the page hands the screen's document once it
loaded; LBD answers nothing else. At most 5 `lbd.call` and 5 `lbd.toast` a second are taken (more are
refused, said once).

`examples/plugins/lbd-textdata` in LBD's repository has a work page of its own whose Files view lists its kind of file beside data files
(`file_kinds = ["lbd", ".table.txt"]`), and whose screen describes the table open on it (`ui/`).
