---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# HTTP API

For working on LBD itself: the HTTP API of LBD Viewer's server (`viewer/src/lbd_viewer/server.py`),
which its web page uses. This page has the rules every route follows; the routes are on one page
per area:

- [App, settings and styles](http-api-styles.md): the running viewer, updates, settings, the style
  presets, the language modules.
  {: #app }
- [Folders, files and figures](http-api-files.md): the open folders, renaming and trashing, one
  file's summary, images, drawing, exports.
  {: #files-and-figures }
- [The Library](http-api-library.md): the index of the data files, searching, labels, previews.
  {: #library }
- [Pages](http-api-pages.md): the browser tabs showing the viewer, and moving tabs between them.
  {: #pages }
- [Explore](http-api-explore.md): the Explore workspace's views, cursors, cuts and CSV.
  {: #explore }
- [Plugins](http-api-plugins.md): the plugins found, on and off, their settings, a call.
  {: #plugins }

`web/src/api.ts` is the typed client of these routes; keep it in step with `server.py`.
`viewer/tests/test_http_api_page.py` checks that the area pages name every route the server has,
and no other.

## Requests

All routes are under `/api/`, take and return JSON unless noted otherwise, and require the header
`X-LBD-Token: <session code>`. Request bodies are strict: a missing field, a wrong type or an
unknown field is a 422, so a typo in a field name is an error instead of being ignored.

A refused request answers `{detail, cause}`: `detail` the message in words, `cause` whose problem
it is (`your action`, `your file`, `the computer`, `a bug in LBD`; see [LBD's log](log.md)). The
answers that carry a file's notes (`warnings`) also carry `causes`, `{note: cause}`.

## Security

- The server binds to `127.0.0.1` only.
- Every `/api` request must carry the session token. It is random per start; `cli.py` passes it
  to the browser in the URL, and the UI moves it into `sessionStorage`.
- The `Host` header must be `127.0.0.1` or `localhost`. This blocks DNS rebinding.
- File paths must be inside a configured root folder, or have been opened explicitly
  (`/api/open`, double-click, command line). Anything else gets 403.

## Outside /api/

These hold no user data, so they need no token; the host check still applies.

| Method and path | Response |
|---|---|
| `GET /` | The web UI (`viewer/src/lbd_viewer/static`). Before `npm run build` has made it: a short page saying how to build it. |
| `GET /docs` | Sends the browser on to `/docs/`. |
| `GET /favicon.ico` | LBD's icon (SVG), asked for by the browser on its own; answered so it isn't a 404 in the log or in Output's ⚠. |
| `GET /plugin-ui/<id>/<key>/<path>` | A file of a plugin's [own screen](plugins/kinds/own-screen.md): under the folder of one of its pages' `ui`, only while the plugin is on; HTML, scripts, styles, pictures, fonts and JSON only (404 otherwise). `key` is this run's (each plugin's `screen` in `GET /api/plugins`), so other websites can't tell which plugins are on. `path` is checked as text first: a relative path with `/`, without `\`, `:`, an empty, `.` or `..` part. No token is asked or given; its CSP sandboxes it (an origin of its own), runs scripts only from its folder and `lbd-screen.js`, and allows no connection. |
| `GET /plugin-ui/lbd-screen.js` | LBD's script in a plugin's screen: `lbd.call`, `lbd.selection`, `lbd.toast`, `lbd.theme`, `lbd.context`, `lbd.openWindow`, `lbd.setTitle`, `lbd.on`, answered by the page through a `MessageChannel` port the page hands the screen's document once. |
| `GET /plugin-ui/lbd-screen.css` | LBD's look for a plugin's screen that links it ([own screen](plugins/kinds/own-screen.md)): buttons, fields, tables and text, light or dark. |
| `GET /docs/<page>` | The built documentation site (Help), from the first of `$LBD_DOCS_DIR`, `<app folder>/docs` (installed app), `<repo>/site` (from source). Without one, 404 with a page that explains how to build it. |

## Errors

Errors are returned as `{"detail": "<message>"}` with status:

- 400: invalid input, a file that isn't LBD, a render problem, an invalid style (including an
  unknown setting), a broken settings file (also a section of it that isn't an object), a path or
  name with a NUL character; a figure that took longer than 60 s to draw (stopped: "This took too
  long to draw …"); a read over the maximum set in Settings → Memory;
- 403: missing or wrong token (any header that isn't the session's, also one with other than
  ASCII), wrong host, or a path outside the allowed folders;
- 404: not found (also: a folder that isn't in the list, a path that isn't a file or folder);
- 409: a dialog is already open; a file that is being moved between pages; a view saved over a
  file that changed since the page loaded it; a page rule refused (see [Pages](http-api-pages.md));
  a file being measured (`name.lbd.writing`) asked for the Figure page (acquire, render, export,
  moving tabs) or for a change LBD doesn't make to it (rename, trash, save a view, …);
- 409 also: a read needing more than the free memory, with `ask: {need, free}` (the page asks
  Try anyway and sends the request again with `X-LBD-Try-Anyway: 1`); a recover or trash that
  failed for a known reason (the disk, permissions, no trash there; the file stays as it was);
- 422: a request body that doesn't fit (above);
- 501: no system dialog here;
- 503: every drawing process busy with other figures for 60 s (try again).

An unexpected error (a bug) answers 500 with `{detail}`: what was being done, the error, and
where the details are (`viewer.log`, next to LBD's database); the session stays usable.

### A plugin's failure

A call of a plugin that fails answers 400 with cause `"a plugin"`, never "a bug in LBD":
`{detail, cause, plugin, version, failure, call}`. `detail` names the plugin, its version and
what it was running; `failure` says how it failed (`error`: the plugin's own message; `fault`:
an exception in the plugin; `crash`: its process ended; `timeout`; `load`: its code couldn't be
imported; `result`: an answer LBD can't take); `call` is the call's number in the plugin's log.
A failure while drawing a figure with several plugins' parts also has `plugins`, the ids of every
plugin loaded there (any of them may be the cause). A stopped call answers 409 with
`failure: "stopped"`, and a call that didn't start because the plugin was busy 409 with
`failure: "busy"`; both with cause *your action*, and neither is written in LBD's log as a
failure. A call whose process LBD ended for its own reasons (a newer copy of the plugin replaced
it, it was idle) is stopped too, never a crash.


A crash or a time limit also asks "<plugin> stopped working": the answer then has `question`, and
every page gets the event `plugin_crashed` (`{question, plugin, name, version, text, what,
count}`), unless the plugin's crashes are muted (they are still counted).

| Method and path | Body | Response |
|---|---|---|
| `POST /api/plugins/{id}/crash` | `{question, keep_on, dont_ask_again}` | The answer to the crash question: keep the plugin on or turn it off (its processes end), and Don't ask again for this plugin (a mute). Every page gets `plugin_crash_answered` (`{question}`). 404 if the question was already answered. |

## Warnings

Responses of `state`, `file`, `file/plot`, `render`, `styles/{name}` and `stylefile` have a
`warnings` list: things that worked but were adjusted or ignored (a style setting from a newer
LBD, a file's style preset that doesn't exist here, metadata that can't be read, a settings
problem). `export` sends them in the `X-LBD-Warnings` header (a JSON list). The UI shows them as
notes. They are the messages of Python's `lbd.LBDWarning`s.
