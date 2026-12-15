---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# HTTP API: pages

For working on LBD itself: in the [HTTP API](http-api.md), the routes of the browser tabs showing the viewer, and the commands they receive.

Each browser tab showing the viewer is a *page*. The rules (one page per open file, delivery,
moving tabs) are in `viewer/src/lbd_viewer/pages.py`; these endpoints adapt them to HTTP. An
unknown or expired page is a 404 (a page then registers again); a refused rule (a file being
moved, a transfer already over or claimed, a move to a page that was closed) is a 409.

| Method and path | Body / query | Response |
|---|---|---|
| `POST /api/pages` | | `{page, number}`: a new page, with the lowest number no live page has (closed and expired pages free theirs). |
| `GET /api/pages` | | `{pages: [{page, number, files}]}`: the live pages and the files each has open (the same list `pages_changed` sends). |
| `GET /api/pages/{id}/next` | `?wait=` (0–30 s, default 25), `?after=` (default 0) | The long poll, which also keeps the page alive: the first command not handled yet, `{id, kind, data}`, or `{}` after `wait` seconds. `after` is the `id` of the last command the page handled: it and the ones before are confirmed and dropped. A command stays queued until confirmed, so if its answer got lost (the connection dropped), it comes again. A page is dropped 40 s after its last poll, or after 3 s *offline* unless it polls meanwhile. A page is offline from `POST /api/pages` until its first poll, and when its long poll's connection drops (the tab closed, even without `bye`). An offline page is not listed or sent files, so a page that registers but never listens never shows up as a target. |
| `POST /api/pages/poll` | `{pages: {id: after}, wait?}` | The long poll of all the pages of one browser (a browser opens at most six connections to the viewer, shared by its tabs; the web UI's pages choose a leader that polls for them all, `pages.ts`): `{commands: {id: {id, kind, data}}, gone: [id]}` as soon as one page has a command, or after `wait` seconds. Each page is polled as by `next` (`after` confirms, every page in it stays alive); `gone` are pages the viewer doesn't know (they register again). A newer poll of one of its pages ends this one at once; if its connection drops, every page in it is offline. |
| `POST /api/pages/{id}/ack/{command}` | | `{granted, elsewhere, busy, explore?}`: the page takes the files of an `open` command. It opens `granted`; `elsewhere` (`{path: page number}`) are open in another page; `busy` ones are being moved. `explore` (only when the command had it): files being measured, which the page opens in Explore; it doesn't own them, so it doesn't release them. |
| `POST /api/pages/{id}/focus` | | `{ok}`: the page was used; files from Explorer go to the page used last. |
| `POST /api/pages/{id}/bye` | | `{ok}`: the page is closing; its files are free at once. |
| `POST /api/pages/{id}/acquire` | `{path}` | `{path}` (its canonical spelling) if the page may open it, or `{path, owner}` if page `owner` has it open (then nothing changes). Only Figure acquires files: a file being measured (`name.lbd.writing`: measuring, measured elsewhere, silent, stopped or broken) never becomes a Figure file: 409 "<name> is a measurement that hasn't finished: open it in Explore. It can go to the Figure page once it has finished (a stopped one after Recover)." |
| `POST /api/pages/{id}/release` | `{path}` | `{ok}`: the page closed the file. |
| `POST /api/pages/show` | `{path}` | `{page}`: asks the page that has the file open to show it. 404 if no page has. |
| `POST /api/transfers` | `{page, paths, states, to}` | `{id, timeout}`: starts moving tabs from `page` to page `to`, or to a new page (`to: null`; the source opens `/?claim=<id>`). `states` are the tabs' unsaved settings. The files are locked until the move ends. 409 "that page was closed" if `to` is gone, and 409 (as acquire) if a path is a file being measured. |
| `POST /api/transfers/{id}/claim` | `{page}` | `{paths, states, from}`: the target takes the files and opens the tabs. |
| `POST /api/transfers/{id}/complete` | `{page}` | `{paths}`: the target has the tabs; the files are now its own, and the source gets `transfer_done`. Asking again (the answer got lost) gives the same answer. |
| `POST /api/transfers/{id}/cancel` | `{reason}` (optional) | `{ok}`; the source is told the `reason` (the page cancels when the new page it opened was closed). A move without `complete` in time (5 s; 15 s for a new browser tab), or whose target closes, is cancelled the same way: the source gets `transfer_cancelled` and keeps its tabs. |
| `POST /api/show` | `{urls, way?, forward_only?}` | `{shown, way}`: opens the viewer's own addresses (`http://127.0.0.1:<port>/…`; 400 for any other), each as a page, the way this viewer opens pages (`window`: LBD's own window, `browser-window`: a Chrome or Edge window, `tab`: a browser tab), or `way` this time. No `urls`: LBD's window comes to the front, or the viewer opens. `forward_only`: only bring a window forward (`shown: false` when there is none, as always for a browser tab). What `lbd-view` sends when a viewer already runs, and the page for "a new page" in LBD's own window. 409 for a viewer that doesn't open pages itself (not started by `lbd-view`). |
| `GET /api/open-in`, `PUT /api/open-in` | `{open_in}` (PUT) | `{open_in, opened_in, available}`: how pages open on this computer (Settings → General; kept in `this-computer.json` beside LBD's database, not in `settings.json`), the way this viewer uses, and for each way why it can't be used here (`null`: it can). The setting is used from the next start. |
| `POST /api/deliver` | `{files, dirs}` | `{delivered, shown, busy, unplaced}`: what `lbd-view file.lbd` sends to a running viewer. Files already open are shown in their page (`shown`); the others go to the page used last, which must take them within 3 s. `unplaced`: files no page took (the caller opens a browser tab for them); `busy`: files being moved. `dirs` are added to the folder list. Files being measured (`name.lbd.writing`) go in the `open` command's `explore` list, never in `paths`: the page opens them in Explore, whatever `open_data_in` says, and doesn't own them. A browser tab `lbd-view` opens for one has `?open=<path>&in=explore`. |

Commands a page receives (`kind`, `data`):

| Kind | Data | Sent when |
|---|---|---|
| `open` | `{paths, explore?}` | files were delivered; the page answers with `ack`. `explore` (only when there are some): files being measured, for Explore only |
| `show` | `{path}` | the file is wanted, and this page has it (`path: null`: just come forward) |
| `transfer` | `{id, from}` | another page moves tabs here; the page claims them |
| `transfer_done` | `{id, paths, to}` | this page's tabs arrived in page `to`; close them |
| `transfer_cancelled` | `{id, paths, reason}` | this page's move was cancelled; unlock the tabs |
| `pages_changed` | `{pages: [{page, number, files}]}` | the live pages changed: one opened, closed or lost its connection, or opened, closed or took files. The whole list; an older one still queued is replaced |
| `event` | `{event: "renamed", old, new}`, `{event: "trashed", path}`, `{event: "roots_changed"}`, `{event: "styles_changed"}`, `{event: "settings_changed"}`, `{event: "labels_changed", paths}`, `{event: "jobs_changed", revision}`, `{event: "plugins_changed", revision}`, `{event: "status_counts_changed", revision}` | a file was renamed or moved to the trash, or the folder list, the presets or the ⚙ settings (`open_files_in`, `open_data_in`, `theme`) changed, or labels changed (`paths`: the files given, or `null` for a label renamed or removed on every file), or a job started, ended or finished an item (`GET /api/jobs`; only the newest `jobs_changed` stays queued), or a plugin was added, removed, turned on or off (`GET /api/plugins`), or a count in a plugin's status item changed (`GET /api/plugins/status-counts`; only the newest stays queued) |

Next: [Explore](http-api-explore.md).
