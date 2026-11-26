---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# HTTP API

All endpoints are under `/api/`, take and return JSON unless noted otherwise, and require the
header `X-LBD-Token: <session code>`.

**Security model**

- The server binds to `127.0.0.1` only.
- Every `/api` request must carry the session token. It is random per start; `cli.py` passes it
  to the browser in the URL, and the UI moves it into `sessionStorage`.
- The `Host` header must be `127.0.0.1` or `localhost`. This blocks DNS rebinding.
- File paths must be inside a configured root folder, or have been opened explicitly
  (`/api/open`, double-click, command line). Anything else gets 403.
- Outside `/api/` the server only serves the web UI (`/`) and the documentation (`/docs/`).
  Neither holds user data, so they need no token; the host check still applies.

**Documentation.** `GET /docs/...` serves the built documentation site from the first of:
`$LBD_DOCS_DIR`, `<app folder>/docs` (installed app), `<repo>/site` (from source). Without
one, it answers 404 with a page that explains how to build it.

**Errors** are returned as `{"detail": "<message>"}` with status:
- 400: invalid input, a file that isn't LBD, a render problem, an invalid style (including an
  unknown setting), a broken settings file (also a section of it that isn't an object), a path or
  name with a NUL character; a figure that took longer than 60 s to draw (stopped: "This took too
  long to draw …"); a read over the maximum set in Settings → Memory;
- 403: missing or wrong token (any header that isn't the session's, also one with other than
  ASCII), wrong host, or a path outside the allowed folders;
- 404: not found (also: a folder that isn't in the list, a path that isn't a file or folder);
- 409: a dialog is already open; a file that is being moved between pages; a view saved over a
  file that changed since the page loaded it; a page rule refused (see [Pages](#pages)); a file
  being measured (`name.lbd.writing`) asked for the Figure page (acquire, render, export, moving
  tabs) or for a change LBD doesn't make to it (rename, trash, save a view, …);
- 409 also: a read needing more than the free memory, with `ask: {need, free}` (the page asks
  Try anyway and sends the request again with `X-LBD-Try-Anyway: 1`); a recover or trash that
  failed for a known reason (the disk, permissions, no trash there; the file stays as it was);
- 501: no system dialog here;
- 503: every drawing process busy with other figures for 60 s (try again);
- 422: a request body with a missing field, a wrong type or an **unknown field** (bodies are
  strict, so a typo in a field name is an error instead of being ignored).

**Warnings.** Responses of `state`, `file`, `file/plot`, `render`, `styles/{name}` and
`stylefile` have a `warnings` list: things that worked but were adjusted or ignored (a style
setting from a newer LBD, a file's style preset that doesn't exist here, metadata that can't be
read, a settings problem). `export` sends them in the `X-LBD-Warnings` header (a JSON list). The
UI shows them as notes. They are the messages of Python's `lbd.LBDWarning`s.

An unexpected error (a bug) answers 500 with `{detail}`: what was being done, the error, and
where the details are (`viewer.log`, next to LBD's database); the session stays usable.

## App

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/ping` | | `{app: "lbd-viewer", version, pid}`. Used by `cli.py` to detect a running viewer. |
| `POST /api/heartbeat` | | `{ok: true}`. Tabs call it every 10 s; the server stops after `--idle-exit` seconds without one. |
| `GET /api/updates` | `claim` | The check for a new version (`updates.py`): `{current, latest, url, checked_at, newer, never_for, checking, automatic, install_command, remind}`. With `claim=true`, `remind` is true for the first page that asks after a real start, once, when a newer version is due a reminder. |
| `POST /api/updates/check` | | Asks GitHub now; the same answer, or 502 with the reason ("no connection to GitHub …"). |
| `POST /api/updates/remind` | `{choice}` | The reminder's answer: `later`, `install` (both: not again today) or `never` (not for this version). |
| `POST /api/stop` | | `{stopping: true, pid}`: the server stops gently (labels waiting are written first). Only from this computer (403 otherwise); 409 for a viewer not started by `lbd-view`. Sent by `lbd-view --stop`, which the installers run. |
| `GET /api/state` | | `{version, lbd_version, roots, default_style, open_files_in, open_data_in, theme, library, styles, platform, config_dir, first_start_done, check_updates, warnings}`. `library`: `{read_headers, notice_seen, columns}` (the Library's settings, see `PUT /api/settings`). `warnings` also lists folders that no longer exist, a default style that was deleted, and (once) a broken database that was put aside. |
| `POST /api/open` | `{path}` | `{path}` (resolved). Allows reading a file outside the roots. |
| `PUT /api/settings` | `{default_style?, open_files_in?, open_data_in?, theme?, library?, display?, first_start_done?, check_updates?}` | Same as `GET /api/state`. `library`: any of `read_headers` (bool: read each data file's header for the Library's index; off: names, sizes and file dates only), `notice_seen` (bool: set when the first start's questions are answered; kept so older settings files read), `columns` (the list's columns in their order, from `name`, `date`, `sweep`, `values`, `folder`, `size`, `file`, `modified`, `star`, `project`, `users`, `tags`, `comment`, `copies`), `column_widths` (`{column: px}` for columns whose width was dragged, 24–2000); changing `read_headers` makes the index check the folders at once. `open_files_in`: `"viewer"` (files from Explorer / Finder go to the open page) or `"browser-tab"`. `open_data_in`: the workspace data files from Explorer / Finder open in, `"explore"` or `"figure"`. `theme`: `"system"` (follow the operating system), `"light"` or `"dark"`. `first_start_done`
(bool): the first start's questions were answered; `check_updates` (bool): check online for new
versions (`null` in `GET /api/state` until asked). `display`: `{screens: {"1920x1080": {px_per_mm: 4.3, physical: "2400x1350"}}}`, the
calibrations for "100% (print size)": each screen's physical pixels per mm (0.5–100) under its size
as the browser reports it, with its size in physical pixels (CSS size × pixel ratio), by which it
is found again after a display-scaling change (an older plain number still reads); a screen given
`null` is forgotten, others are kept (merged).
Every page gets `settings_changed` for these. 400 if none is given or a value is invalid. |
| `GET /api/screen` | | `{width_mm, height_mm, width_px, height_px, source: "system"}`: the primary screen's physical size (and its size in pixels, so the page offers it only on that screen) as the operating system reports it (Windows `GetDeviceCaps`, macOS `CGDisplayScreenSize`, Linux `xrandr`), the starting value of the calibration in ⚙ → Display; `null` when the system can't say (the reason is logged) or reports no real size. |
| `POST /api/settings/reset` | `{section}` | One section of the Settings dialog back to its defaults (`general`, `display`, `library`, `sidebar`, `memory`, `measurements`; the settings in each are `SETTINGS_SECTIONS` in `config.py`). Same as `GET /api/state`, whose `defaults` gives each section's settings and their defaults (`{section: {"memory.maximum_gb": null, …}}`). 400 for an unknown section. |
| `GET /api/summaries` | | `{making: [{path, what, fraction, seconds, need, free}], count, bytes}`: the summaries of large data being made now (`summaries.py`: how far each is, the bytes the data would need and the bytes free, the reason it is summarised), and how many are open and their size on disk. |
| `POST /api/summaries/cancel` | `{path}` | `{ok}`: stops making that file's summary; the request waiting for it answers 400 with `again: true` (the page offers Try again). 404 if none is being made. |

## Folders

| Method and path | Body / query | Response |
|---|---|---|
| `POST /api/roots` | `{path}` | `{roots}`. 400 if not a folder. |
| `GET /api/roots/summary` | `?path=` | What removing that open folder changes, asked first: `{files, labelled, labels_only_here: {project, users, tags}, pages, inside}`: its files in the Library, those with labels, the labels no file elsewhere has, the browser tabs showing a file in it, and open folders inside it (which stay). 404 if the folder isn't in the list. |
| `DELETE /api/roots` | `?path=` | `{roots}`. 404 if the folder isn't in the list. |
| `POST /api/pick-folder` | | `{path}` from the native folder dialog, `null` if cancelled. 501 without a dialog, 409 if one is already open. |
| `GET /api/list` | `?path=` | `{path, dirs: [name], files: [{name, type, size, mtime}], errors: [{name, error}], signature}`: direct children only; `signature` changes whenever the listing does (see `/api/changes`); `type` is `lbd`, `style` (`.lbd.json`) or `image`; other files and skipped folders are left out; entries that can't be read (permissions, broken links) are in `errors`. |
| `POST /api/changes` | `{files: [path], dirs: [path]}` | `{files: {path: version}, dirs: {path: signature}, errors: {path: reason}}`: what changed on disk, asked every 2 s by each visible page for the files it shows and the folders it lists (`web/src/watch.ts`). A file's `version` is the one `/api/file` returns (modification time and size), a folder's `signature` the one `/api/list` returns; `null` when it is gone. Only sizes and times are read; no file is opened. A path that isn't allowed is in `errors`, never left out. |
| `GET /api/search` | `?root=&q=` | `{root, query, results: [{path, rel, type, size, mtime}], truncated, errors: [{path, error}]}`: recursive, case-insensitive substring of the relative path, up to 500 results; folders or files that couldn't be read are in `errors`. 404 if `root` isn't a folder. |
| `POST /api/reveal` | `{path}` | `{ok}`. Opens the system file manager with the file selected (a folder: opens it). |
| `POST /api/file/rename` | `{path, name}` | `{path}`: the new path, in the same folder. Only data, style and image files. 400 for a folder, another kind of file, a name with `/` or `\`, or a changed extension; 409 if the name exists or the file is being moved between pages; 404 if the file is missing. Every page gets a `renamed` event. |
| `POST /api/file/recover` | `{path}` | `{path}`: the `.lbd` file made (`lbd.recover`) from a file whose measurement stopped before finishing (`name.lbd.writing`). 400 for another file; 409 while it is still being written, or when it couldn't be done (the reason; nothing changed). Every page gets a `renamed` event. |
| `POST /api/file/repair` | `{path}` | `{path}`: repairs a finished `.lbd` file HDF5 still marks as open for writing (a program stopped while changing it) with `lbd.recover`: a copy, the mark cleared, checked, put in the file's place. 409 with lbd's words when it is refused (open in another program, changed during the repair, nothing to repair, not enough room) — nothing is replaced then — and for a file being written (Recover is for those); 400 for another kind of file. |
| `GET /api/file/network` | `?path=` | `{network}`: whether the file's folder is on a network drive (`library_watch.on_network_drive`; false when it can't be told). The page's question before Move to Recycle Bin then says there may be no Recycle Bin there, so the file may be deleted for good. |
| `POST /api/file/trash` | `{path}` | `{ok}`. Moves the file to the Recycle Bin / Trash (`send2trash`); never deletes permanently. 400, 404 and 409 as rename; 409 also if the system has no trash for it (the file stays). Every page gets a `trashed` event. |

## Library

The index of the data files under the open folders (`library.py`, `library.sqlite` next to
`catalog.sqlite`): read in the background, from the first library request on: every open folder
at start, every 7 minutes and at once after `POST/DELETE /api/roots` or a change of
`library.read_headers`; between those, the folders the system's notifications say changed
(`library_watch.py`, `watchdog`), and folders on a network drive or without notifications on a
timer (60 s, 10 s). A path outside the open folders is a 403. Besides one row per file, the
index keeps each file's values and axes (`items`: kind, name, label, unit) and metadata entries
(`meta`: the key with nested keys joined by `.`, its text, and its number and unit as the file
states them, also scaled to the unit's base: `12 mK` → 0.012 K) for the search's fields. An index
made by another LBD version (its schema) is deleted and built again from the files; labels are
kept, since they live in the label files and the data files.

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/library/list` | `?folder=&q=&date=&sort=&order=&offset=&limit=&project=&tags=&users=&starred=&conflicts=&paths=` | `{rows, total, generation, problems}`: one page of the data files under `folder` (absent: every open folder) matching the search text `q`, in the syntax of [Searching the Library](../viewer/search.md) (words, `"phrases"`, `-` / `NOT`, `OR`, brackets, `field:value`, comparisons, `/patterns/`; case-insensitive; with `read_headers` off only names, sizes and file dates are known). The separate filters older pages send are joined to it by AND, with the meaning they always had: `date` (the day starts with `2026`, `2026-03`, `2026-03-14`), `project` (and the projects inside it), `tags` / `users` (repeatable: any of them, each with its sub-labels), `starred`, `conflicts`. `paths` (repeatable): only among these files, e.g. the Files sidebar's Recent list (a file outside the open folders isn't indexed, so it isn't found). `problems`: `[{start, end, message, as_text}]`, the mistakes in `q` (as `parse` gives them) and, when `/patterns/` took longer than 2 s, how many files weren't checked (they are left out). `sort`: `name` (title, else file name), `date`, `sweep`, `values`, `folder`, `size`, `file`, `modified`; `order`: `asc` / `desc` (default `date`, `desc`); `limit` up to 1000. A row: `{path, root, folder, name, size, mtime, read, title, description, created, day, date_from_file, sweep, points, value_names, error}`: `created` as written in the file, `day` its date in the file's own time zone (`date_from_file`: from the file's modification time, when `created` is missing, unreadable or not read), `sweep` e.g. `"401×31"` (axes with more than one point; `points` their product), `error` why the file can't be read (it stays listed). 400 for an unknown `sort`. |
| `GET /api/library/facets` | `?folder=&q=&date=&project=&tags=&users=&starred=&conflicts=` | `{dates: {YYYY: {MM: {DD: count}}}, folders: [{path, name, count, children}], total, projects, users, tags, starred, conflicts, missing, generation}` (`projects` / `users` / `tags`: `[{label, name, count, children}]`): for the search `list` would make, each box counted without its own field (its top-level parts: the date tree without `date:`, the tags without `tag:`, `starred` without `is:starred`, `conflicts` without `is:conflict`; a part inside `OR` or brackets narrows every box), the tree of each open folder with the number of data files below each folder, and `total`, the files under all open folders (a folder opened inside another counted once). |
| `GET /api/library/parse` | `?q=` | `{parts, problems}`: the search text read by the Library's rules (`search.py`), so the page never re-implements them. `parts`: every term in text order, `{text, start, end, field, key?, op, values, negated, regex, top, chip}`: `field` is `null` for a plain word, phrase or pattern and `meta.<key>` for one metadata entry (`key`: its parts); `op` is `:`, `>`, `>=`, `<`, `<=` or `..` (a range: `values` = [from, to], `*` for an open end); `top`: joined to the rest by AND at the top level (not inside `OR` or brackets); `chip`: the part in plain words (`tag: paper or draft`, `without user: alex`, `points > 1000`). `problems`: `{start, end, message, as_text}`, the mistakes with their place in the text; `as_text: true`: that part is searched as plain text. A label typed that no file has (`tag:papr`) is a problem too, with `as_text: false` and the closest label ("no tag 'papr' — did you mean paper? (no file has it)"): it matches nothing. |
| `GET /api/library/suggest` | `?q=&at=` | `{from, to, items: [{insert, label, kind, detail}]}`: suggestions for the part of `q` at the cursor `at` (default: the end); `q[from:to]` is replaced by an item's `insert`. `kind`: `field` (field names, as letters are typed), `tag` / `user` / `project` (the labels in use, after `tag:` …), `value` / `axis` / `unit` (names and units in the index; `value` also an entry's values after `meta.<key>:`), `meta_key` (after `meta.`), `word` (after `is:` / `has:` / `no:`); `detail` e.g. `12 files`. Most used first, at most 20. |
| `POST /api/library/text` | `{folder?, date?, project?, tags?, users?, starred?, conflicts?, q?, sort?, order?}` | `{q}`: a page's Library filters stored before plan 22 as one search text with the same meaning (`in:"…" date:… project:"…" tag:"a","b" user:"…" is:starred is:conflict` and the words; labels quoted: that label and those under it). `sort` / `order` are accepted and not part of the search. |
| `GET /api/library/file` | `?path=` | The file's summary, as `GET /api/file`, plus `warnings`; from the index, or read now when it isn't indexed, changed, or wasn't read (`read_headers` off). 404 if missing; the reading error (e.g. a damaged file) as with `/api/file`. |
| `POST /api/library/labels` | `{paths, star?, project?, comment?, add_tags, remove_tags, add_users, remove_users}` | `{notes}`. Changes the labels of these files and of their identical copies (`project: ""` removes it), in the folders' label files (`labels.py`); a mistyped label (an empty part, `a//b`), a read-only folder or a busy label file: 409 with the reason. |
| `POST /api/library/labels/create` | `{kind, label, root?}` | `{notes}`: keeps a label no file has yet (a new project before its first measurement) in the labels of the open folder `root` (the first, when absent). `kind`: `project`, `users` or `tags` (422 otherwise); a mistyped label: 409 with the reason. |
| `POST /api/library/labels/rename` | `{kind, old, new, dry?}` | `{files, notes}`: `old` and every label under it become `new/…` on every file, a rename or a move into another group; `files` how many files have it. `dry`: only count them, nothing written. 409 for a move into itself or a folder that can't be written (the reason). |
| `POST /api/library/labels/remove` | `{kind, label, dry?}` | `{files, notes}`: takes `label` and those under it off every file; `dry` as for rename. |
| `GET /api/library/same` | `?path=` | `{id, conflict, size, mtime, others: [{path, size, mtime, title, differs, newer}]}`: the other files with this file's id; `differs` in words (`title`, `description`, `date (created)`, `metadata`, `values or their sizes`, `axes`, `the data itself`) when they are a conflict. |
| `POST /api/library/resolve` | `{path, action}` | `{notes}`. `new_id`: writes a new id into this file (its old one as `parent_id`), only if it is unchanged since indexed and not open elsewhere (else 409, nothing written); `same`: remembered in the label files, the conflict cleared until one of them changes; `trash`: as `/api/file/trash`. |
| `POST /api/library/duplicate` | `{path, labels}` | `{path, notes}`: a copy next to the file (`name (copy).lbd`, `(copy 2)` …; never replaces a file) with a new id and the original's as `parent_id`; with `labels`, the labels too. |
| `POST /api/library/give-ids` | `{paths}` | `{notes}`: writes an id into each of these files that has none. |
| `GET /api/library/missing` / `POST` | — / `{entry, path?}` | `{missing: [{folder, id, name, created, star, project, users, tags, comment}]}`: labels whose file can't be found. `POST` points an entry to a file (`path`) or discards it (no `path`). |
| `GET /api/library/preview` | `?path=&now=` | The file's preview (`previews.py`): a WebP picture with header `X-LBD-Preview` = `{source: "chosen", chosen_at, changed_since}` or `{source: "automatic", drawn_at, changed_since}` (`changed_since`: the file changed after the picture was made); without a picture, JSON `{state: "drawing" \| "off" \| "error", reason}`. Not drawn yet (and previews not off): asked for, first with `now=true` (the selected file), else after it. |
| `POST /api/library/preview/want` | `{paths, now}` | Draw these previews soon: `now` (Show preview) even with previews off; else as rows near the selection (not when off). |
| `POST /api/library/preview/update` | `{paths, replace_chosen?}` | `{updated, chosen}`: **Update preview**: drops these files' automatic pictures and draws them again now (a kept picture is otherwise never redrawn when its file changes). Files with a picture chosen in Explore keep it and are listed in `chosen`, unless `replace_chosen` (the page always sends it: Update preview replaces those too). |
| `POST /api/library/preview/choose` | `{path, panels: [{spec, settings, stat, view}], grid: [rows, columns], preset?}` | `{chosen_at, warnings}`: Explore's **Use as Library picture**: draws its panels once and keeps only the picture as the file's chosen preview (`catalog.sqlite`, under the file's id so identical copies share it, else its path); 422 with the reason if it can't be drawn. `DELETE ?path=` forgets it (`{forgotten}`) and draws the automatic one again. |
| `DELETE /api/library/preview/choose` | `?path=` | `{forgotten}`: forgets the picture chosen in Explore (`0` if there was none) and draws the automatic one again, of the file as it is now. |
| `GET /api/library/preview/cache` / `POST /api/library/preview/clear` | | `{count, bytes}` of the automatic pictures / `{freed}`: deletes them (chosen ones are kept). |
| `POST /api/library/left-behind/trash` | `{paths}` | `{trashed, skipped: [{path, reason}]}`: moves those of `paths` that are files left behind (as in the status' `left_behind`, each checked again now) to the Recycle Bin / Trash; anything else, or a file that can't be moved, is skipped with the reason and stays. |
| `POST /api/library/check` | | `{new, changed, gone, moved: [{from, to}], errors: [{path, error}], folders}`: **Check folders now**. Checks every open folder now (after a check that is running), and gives the data files it found new, changed (another version), gone and moved or renamed, together with what checks that finished meanwhile found; `errors`: the folders and files that couldn't be read; `folders`: how many open folders were checked. |
| `GET /api/library/status` | | `{indexing, done, total, errors, scans, watching, generation, notes, previews: {drawn, total, drawing, mode}, left_behind: {count, bytes, files: [{path, folder, size}], folders: [{folder, count, bytes}]}}` (`left_behind`: files left after a program stopped in the open folders, as the last checks saw them: `*.lbd.tmp-*`, `*.lbd.finishing`, `.lbd-library.json.tmp-*` and a `*.lbd.live` without its `.lbd.writing`, over an hour old; only listed, never removed by the viewer itself) (`watching`: `[{path, how: "notifications" | "timed", every, reason, network}]`, how each open folder is watched, `network`: on a network drive; `notes`: about labels, e.g. a merged sync conflict copy; given once): progress of the current check (`done` of `total` files to read), folders that couldn't be read, and `generation`, which changes whenever the index does (the page then asks for its rows again). |

## Pages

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
| `POST /api/transfers` | `{page, paths, states, to}` | `{id, timeout}`: starts moving tabs from `page` to page `to`, or to a new browser tab (`to: null`; the source opens `/?claim=<id>`). `states` are the tabs' unsaved settings. The files are locked until the move ends. 409 "that page was closed" if `to` is gone, and 409 (as acquire) if a path is a file being measured. |
| `POST /api/transfers/{id}/claim` | `{page}` | `{paths, states, from}`: the target takes the files and opens the tabs. |
| `POST /api/transfers/{id}/complete` | `{page}` | `{paths}`: the target has the tabs; the files are now its own, and the source gets `transfer_done`. Asking again (the answer got lost) gives the same answer. |
| `POST /api/transfers/{id}/cancel` | `{reason}` (optional) | `{ok}`; the source is told the `reason` (the page cancels when the new browser tab it opened was closed). A move without `complete` in time (5 s; 15 s for a new browser tab), or whose target closes, is cancelled the same way: the source gets `transfer_cancelled` and keeps its tabs. |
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
| `event` | `{event: "renamed", old, new}`, `{event: "trashed", path}`, `{event: "roots_changed"}`, `{event: "styles_changed"}`, `{event: "settings_changed"}`, `{event: "labels_changed", paths}` | a file was renamed or moved to the trash, or the folder list, the presets or the ⚙ settings (`open_files_in`, `open_data_in`, `theme`) changed, or labels changed (`paths`: the files given, or `null` for a label renamed or removed on every file) |

## Images (view only)

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/image/info` | `?path=` | `{path, name, file_size, modified, format, width, height, mode, bit_depth, frames, dpi, size_mm, text, note}`. `text` holds PNG text chunks, EXIF basics, or SVG size/metadata. |
| `GET /api/image` | `?path=` | Bytes a browser can show. PNG/JPEG/GIF/WebP/SVG as they are; TIFF and BMP converted to PNG (16-bit images contrast-stretched). SVG is sent with `Content-Security-Policy: script-src 'none'`. |

## Files and figures

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/file` | `?path=` | File summary: `{path, name, title, description, created, writer, recovered_by, lbd_version, read_by: {version, format}, size, axes: [{name, unit, label, length, dtype, min, max}], values: [{name, unit, label, axes, shape, dtype, complex, text?}], meta, plot, style, style_name, matplotlib, version}` (`recovered_by`: the program that recovered the file, or `null`; `read_by`: this viewer's version and the newest format it reads; `text`: a single number (no axes) as shown, with a unit prefix, e.g. `"21 µs"`; `matplotlib`: the version that last wrote the saved view, or `null`; `version`: the file's modification time and size, for `if_version`). In `meta`, arrays over 50 elements become `{array, shape, dtype, preview}` and complex numbers become strings. |
| `GET /api/axis` | `?path=&name=` | `{name, label, unit, values}`: every value of a numeric axis (missing points are `null`), e.g. to go to the point nearest a typed value. 404 for an unknown axis, 400 for a non-numeric one. |
| `POST /api/kinds` | `{path, spec?}` | `{kinds: [{name, title, why, explore, values, refused}]}`: the plot types for this file, from its header (no data is read). `why`: why it can't draw the first value of `spec.values` (or the file's first), `null` when it can; `values`: the values it can draw; `refused`: `{value: why}` for the others; `explore`: whether Explore shows it. |
| `PUT /api/file/plot` | `{path, spec?, style?, style_name?, if_version?, style_from?}` | The updated file summary. Keys present in the body are set; `null` removes the entry; absent keys are kept. Saving a view (`spec`) also saves the look whole: `style_name` the preset in use (`null` or a name missing here: the default preset) and `style_base` that preset complete; the file's own `style_base` is kept when the page drew with it (the same `style_name`, `style_from` not `"computer"`); `spec: null` with `style_name: null` removes `style_base` too; 400 if none is given or the spec has unknown keys; 400 with the reason, before the file is touched, if the view (spec and style) can't be drawn. Answer keys sent back with the spec (`shown`, `frame`, `drawn_curves`, `along`, …) are left out. Calls `lbd.set_plot`. With `if_version`, 409 if the file changed since (another program wrote it); without it, the file is overwritten. 409 also while the file is being moved between pages. |
| `POST /api/render` | `{path, spec?, preset?, style?, style_file?}` | `{svg, spec, preset, size_mm: [w, h], warnings, style_saved, style_differences}`. Without `preset`, a file's `style_base` (its complete saved style) is drawn (`style_saved`: true), and `style_differences` lists `{setting, file, computer}` where the preset of that name here differs. An unknown `preset` is a 400; an older file's `style_name` that doesn't exist falls back to the default with a warning. Plot settings that don't apply to the chosen plot type are ignored without a warning here, because the UI keeps them while switching types. `spec` in the response is the resolved [plot spec](../styles/plot-settings.md), plus `slices: [{axis, index, length, label, unit, value}]`. `preset` names the preset used; `style` holds unsaved UI changes; `style_file` (a `.lbd.json` inside a root) replaces the preset, for previews. 409 for a file being measured (it opens in Explore; see acquire). |
| `POST /api/export/save` | as export | Renders, then shows the system "Save as" dialog on this computer (data file's folder, default name filled in) and writes the file there: `{path, warnings}`, `path` is `null` if cancelled. Render errors come before the dialog. 400 if the chosen name has another extension (nothing saved); 501 without a dialog (the UI then uses `/api/export`); 409 if another dialog is open. |
| `POST /api/export` | as render, plus `format`: `svg`, `pdf`, `png` or `jpg` | The file bytes as a download, with `Content-Disposition: attachment; filename="<file>_<values>.<fmt>"`, and `X-LBD-Warnings` when there are warnings. 409 for a file being measured, as render (also for `/api/export/save`, before any dialog). |
| `POST /api/pick-save` | `{path, name, fmt, title?}` | `{path}`: the system's Save dialog, in the data file's folder with `name` filled in; `null` if cancelled. `fmt`: `csv`, `png` or `lbd` (400 otherwise). The path chosen may then be written by `file-csv`, `explore/export-csv`, `save-picture` or `save-cut` (the dialog asked before replacing a file), never over a data file (400). 501 without a dialog, 409 if one is open. |
| `POST /api/save-picture` | `?path=`, the PNG as the body | `{path}`: writes a picture made in the page to a path chosen with `pick-save` (403 for any other path). 400 with the reason if it can't be written. |
| `POST /api/file-csv` | `{file, group?, layout?, rows_are?, path?}` | The whole file as CSV: one group of values (those on the same axes), as stored. Without `path`: `{path, groups: [{key, label, rows}], group, columns, estimate, error, options, left_out}` (a file name next to the data, the size and warnings; `error` why the layout can't be written). With `path`: starts writing in the background, `{job, paths}` (progress from `/api/exports`). `layout`: `rows` (default) or `matrix` (`rows_are` `t` or `x`). 400 for a file of single numbers only; the target as for `explore/export-csv`. |
| `GET /api/exports` | | `{jobs: [{id, path, what, fraction, seconds, paths, state, error}]}`: CSV files being written and those finished in the last minutes; `state`: `writing`, `done`, `cancelled` or `failed` (with `error`). |
| `POST /api/exports/cancel` | `{job}` | `{ok}`: stops writing; the file it was to replace stays as it was. 404 if it isn't being written any more. |
| `GET /api/live` | `?path=&value=` | The state of a file being measured (`live.py`): `{state, computer, since, progress}`; `state`: `measuring` (here), `elsewhere` (on another computer, as its heartbeat says), `silent` (no sign lately), `stopped` or `gone`; `progress`: the parts of the progress line as steady text, of `value` (else the value with the most points). 400 for a file that isn't `name.lbd.writing`. |

## Explore

The Explore workspace's views (`explore.py`): a session per Explore tab keeps the file's data,
its reductions to the screen (`lbd.plot.reduce`) and a matplotlib figure the size of the panel.
Sessions close with their tab, after 10 minutes unused, and beyond 12 at once (the least
recently used); an unknown session is a 404 and the UI opens a new one.

| Method and path | Body / query | Response |
|---|---|---|
| `POST /api/explore` | `{path, spec?, preset?, width, height, dpr?}` | `{session, spec, kind, preset, full: [[x0, x1], [y0, y1]], warnings}`. `width`/`height`: the panel in CSS pixels (at least 50); `dpr`: the screen's pixel ratio (1–2). `spec` as for render (every plot type). `spec` in the response is resolved, with `slices`; a value used as x adds `along`, the axis its points run along. |
| `POST /api/explore/{session}/spec` | `{spec}` | As opening: other plot settings, drawn by the same session (the data already read is kept). |
| `POST /api/explore/{session}/extend` | `{version}` | A file being measured has a new version: the session reads only its new rows (along the outer, growing axis) and keeps its settings: `{extended, full, warnings}`. `extended` false (a summarised plot, operations or equations, an axis group, data read by part, another change): open the file again. |
| `POST /api/explore/{session}/render` | `{xlim?, ylim?, stat?, format?, settings?, width?, height?, dpr?}` | The picture: raw RGBA pixels (`format: "raw"`, default) or PNG. The `X-LBD-Frame` header (JSON) has `{format, width, height, dpr, plot: [left, top, width, height], xlim, ylim, xscale, yscale, full, note, reduced, stat, ms: {wait, reduce, draw, encode}, notes}`: the plot area in the picture's pixels and its limits map pixels to data. `xlim`/`ylim` absent: all the data. `stat` (`max`, `min`, `mean`): what a pixel shows when it covers several map cells; `note` says how the data was reduced. `settings`: how the data is shown: `select` `{axis: [positions]}` (the traces drawn, or the map's rows; left-out rows stay empty), `cmap`, `invert`, `xscale`/`yscale`/`cscale` (`linear`, `log`), `clim` `[from, to]` (`null`: from the data), `ops` (a list of operations, `operations.py`: `{op, along?, on?, n?, bins?, method?, sigma?}` (`smooth`: `method` `mean`, `gaussian` with `sigma` in points, or `median` with an odd `n`) with `op` one of `subtract_mean`, `normalize`, `derivative`, `smooth`, `subtract_first`, `subtract_previous`, `average`, `std`, `fft`, `histogram`, with `along`: `x` or `traces`; first, on complex values: `delay` `{tau}` (s), `rotation` `{phi}` (degrees), `auto_rotate`, `iq_histogram` `{bins}`), `ops_on` (`false`: all off, equations too), `equations` (`{x?, y?, z?}`: formulas applied after the operations, `equations.py`); `notes` mention chosen positions that no longer exist. `ops` in the header is `{notes, applied, equations, names, shows?, unit?, one_to_one?}`: per operation `null` (applied), `"off"`, or why it can't apply; per equation field `{error}` (left out) or `{note}` (e.g. points without a value); `names`: `[{name, means}]`, what each name in an equation stands for (stored units). Cursor read-outs then carry `stored` (the stored value behind a shown point, while `one_to_one`). Every picture's header also has `hidden` (notes on what the scales hide, e.g. points ≤ 0 on a log axis, or a log scale kept linear) and `empty` (why nothing can be shown, or `null`), and `sync` `{x, y}`: what panels must share to follow each other's zoom (the horizontal axis' label as drawn; the vertical unit, or a map's vertical axis label). Curves of values with two units are drawn with a right-hand axis (`explore.py` `_units_apart`); a third unit is a 400. Cursor table rows then carry their own `unit`. A new `width`/`height` redraws the same view at that size. |
| `POST /api/explore/{session}/pick` | `{x, y}` (pixels of the last picture) | `{pick}`: the stored point (curves) or cell (maps) there, from the full data, or `null`. A point: `{kind: "point", trace, label, value_name, index, x: {axis, value, unit, label}, y, y_unit, series?, shown, at, line}` (`y` as plotted: complex modes applied; `line`: the trace as drawn, in pixels, for highlighting). A cell: `{kind: "cell", index, x, y, value, value_unit, shown, rect}`. |
| `POST /api/explore/{session}/cursors` | `{cursors: [{x, y, trace?, free?, step?}], type?, xlim, ylim, width, height, cuts?, lines?}` | Everything the page draws for one cursor state (`reading.py`): `{type, factors: {x, y, z}, cursors: [...], cuts?}`. One or two cursors, positions in plot units; `type`: `cross` (default), `vertical`, `horizontal`. Each is snapped to the stored data (curves: the nearest point on screen, given the view `xlim`/`ylim` and plot area `width` × `height`; with `trace`, on that trace; maps: the cell), unless `free`. `step` `[along x, along y or traces]` moves by stored points. Each cursor: `{x, y, free, trace?, label?, index: {axis: i}, items: [{role, name, label, unit, value, index?}], table?, line?, cell?}`; `items` are the numbers as stored (values as plotted); `table` (vertical, curves): every visible trace's value at that x; `line`: the trace as drawn (plot units). `cuts` (maps): `{row?, column?}`, each `{pos, z, range, fixed, index}` through cursor 1, reduced to the plot area's pixels. `factors`: plot units per stored unit. |
| `POST /api/explore/{session}/find` | `{what, xlim, ylim, trace?}` | `{x, y, trace?}`: the stored point (curves; of `trace`, else of every visible trace, within `xlim`) or cell (maps, within the rectangle) with the highest (`max`) or lowest (`min`) value, or farthest from the median (`peak`). 400 when nothing is stored there. |
| `POST /api/explore/{session}/histogram` | `{settings?}` | Maps: the shown cells counted, `{edges, counts, lowest, highest, auto, log, cells}` in plot units (`auto`: the range without 0.5 % at each end; `log`: log-spaced bins of the positive cells on a log colour scale). `settings` as for render, applied first. |
| `POST /api/explore/{session}/calculate` | `{what, index, xlim, trace?}` | `{value, unit}`: for operation `index` (a `delay` or `rotation`), the τ (s) or φ (°) that straightens the data in `xlim` (plot units) of `trace` (else all shown traces), with the complex operations above it applied. 400 with too few points. |
| `POST /api/explore/{session}/save-cut` | `{which, index, trace?, path?}` | `which`: `row` or `column` (maps; through the cell at `index`) or `trace` (curves). Without `path`: `{path}`, a suggested new file next to the data file. With `path`: writes the cut (stored data along the kept axis; metadata `cut_from`, `cut_index`, `cut_at`, `source_meta`) and returns `{path}`; refuses an existing file. |
| `POST /api/explore/export-csv` | `{sessions, numbers?, zoomed?, views?, layout?, rows_are?, names?, cuts?, path?}` | What the panels show, as CSV. `sessions`: the panels' sessions (the first is the one asked from); `numbers`: `shown`, `stored` or `both`; `zoomed` with `views` (`{xlim, ylim}` per session): only the zoomed range; `cuts`: per session a cut `{which, index, trace}` saved instead of the panel. Without `path`: `{path, options, estimate, error, left_out, columns}` (a file name next to the data, which choices are possible and why not, the size and warnings, the panels that can't share one table). With `path`: `{job, paths}`, written in the background (`/api/exports`). A target outside the open folders and not next to the data is a 403 unless chosen in `pick-save`; an existing file or a name not ending in `.csv` is a 400; a name another save is writing now: 400 "… is being saved already". |
| `DELETE /api/explore/{session}` | | `{ok}`. A request still using a closed session gets 404, like an unknown one. |
| `GET /api/explore/remembered` | `?path=` | `{state, note}`: the Explore view remembered for the file in LBD's database (`catalog.py`; never in the file). `state` is `{version: 2, panels: [{id, spec, settings, stat, view, cursors, …}], active, layout, sync: {x, y, sliders}}`; a record from before panels (no `version`) is upgraded to one panel (`catalog.upgrade`). Panels that no longer fit the file (an axis or value they use is gone or changed) are left out and named in `note`; none left: `state: null` with a `note`. |
| `PUT /api/explore/remembered` | `{path, state}` | `{ok}`. The last save wins. Renaming a file (`/api/file/rename`) keeps its remembered view. |
| `DELETE /api/explore/remembered` | `?path=` | `{ok}`: forgets it. |

## Styles

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/styles` | | `[{name, builtin, customized, default, renamed_from}]`; `default` first, then alphabetical; `renamed_from`: each preset's old names (a page showing an old name finds the new one) |
| `GET /api/fonts` | | `{installed, generic}`: the font families installed on this computer (sorted) and the generic ones; the Styles page offers these |
| `GET /api/style-defaults` | | `{defaults, schema}`: the built-in defaults and the JSON schema of `Style` |
| `GET /api/style-preview` | | `{samples: [{name, title, shows}]}`: the built-in sample figures of the Styles page's preview (`lbd.plot.samples`) |
| `POST /api/style-preview` | `{sample, style?}` | `{svg, spec, size_mm, warnings}` as `/api/render`: the sample drawn with `style` (over the built-in values). 400 with the reason for an unknown sample (the message lists them) or an invalid style. |
| `GET /api/editor/words` | | What the JSON windows suggest: `{targets, methods: {target: [names]}, patches, marks, rcparams}` (annotation targets and the methods that may be called on each; matplotlib settings a style's `rcparams` may set). |
| `POST /api/check/style` | `{style}` | `{ok: true}`, or 400 with `problems: [{path, message}]` (e.g. `figure.font.sise_pt`): a (partial) style checked as Apply uses it. |
| `POST /api/check/annotations` | `{annotations}` | `{ok: true}`, or 400 with `problems` (`annotations[2]`). |
| `GET /api/styles/{name}` | | `{name, preset, known, kept, resolved, renamed_from, version, builtin, customized, warnings}`: `preset` holds only the stored differences; `known` is the part this LBD can edit and `kept` what a newer LBD wrote that this one can't use (shown read-only, kept by save and export); `renamed_from`: the preset's old names; `resolved` is complete |
| `GET /api/styles/{name}/files` | | `{files: [{path, folder, name, mtime, writing}]}`: the Library's files saved with this preset (their `style_name`, or one of its old names), newest first |
| `POST /api/styles/{name}/files` | `{paths}` | `{updated, skipped: [{path, reason}]}`: saves this preset whole into each file's `/plot` `style_base` (and `style_name`); data, plot settings and the file's own style untouched; files being measured or not writable skipped |
| `PUT /api/styles/{name}` | `{preset, if_version?, new?}` | Same as GET. `if_version`: the version the page loaded (409 if another tab or program saved since); `new`: only if no style of that name exists (409 otherwise). Settings in `kept` are put back. 400 for invalid names, invalid values or a fixed scale (`quantities`) with an empty name. |
| `POST /api/styles/{name}/rename` | `{name}` | The styles list. Writes the preset under the new name, moves the default style to it if it was this one, then removes the old name; the preset remembers its old names (`renamed_from`). |
| `POST /api/styles/{name}/duplicate` | `{name, preset?}` | Same as GET of the copy. A new preset holding what `{name}` holds, the settings kept from a newer LBD included; `preset` (the Styles page's form, unsaved changes too) replaces the stored settings this LBD knows. 404 if `{name}` doesn't exist; 409 if a style of the new name exists; 400 for an invalid name or values. |
| `POST /api/styles/{rest}` | | Any style URL no route above takes, with any method (e.g. a name with `/`, sent as `%2F`): 400 with the name rule; 405 for a valid name used with a wrong method. |
| `GET /api/styles/{name}/export` | `?format=lbd` or `mpl` | The complete style as a `<name>.lbd.json` file, or matplotlib's `<name>.mplstyle`, as a download |
| `POST /api/styles/import` | `{name, content, overwrite?}` | Same as GET of the new preset. `content` is the style file's JSON (object or text). 400 for bad JSON, invalid values, or an existing name without `overwrite`. |
| `GET /api/stylefile` | `?path=` | `{path, name, description, resolved, size, warnings}`: a `.lbd.json` file inside a root, fully resolved; settings it has that this version doesn't know are ignored with a warning |
| `DELETE /api/styles/{name}` | | The list. Deletes a user preset, or resets a customized built-in one; 400 for an unchanged built-in one. |

## Language modules

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/sdk` | | `{version, lbd_version, bundled, sdk_dir, languages: {python, matlab, julia}}`. Each language: `{name, folder, available, requirements, install: [{label, code}], check, upgrade, uninstall, example, notes}` |
| `POST /api/sdk/reveal` | `?lang=` | `{folder}`. Opens that language's folder. |

When the viewer runs from the source tree (`bundled: false`), the commands point at the source
folders. In an installed viewer they point at `<install dir>/sdk`. `LBD_SDK_DIR` overrides the
location.
