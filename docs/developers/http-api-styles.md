---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# HTTP API: app, settings and styles

For working on LBD itself: in the [HTTP API](http-api.md), the routes of the running viewer, its settings, the style presets and the language modules.

## App and settings

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/ping` | | `{app: "lbd-viewer", version, pid}`. Used by `cli.py` to detect a running viewer. |
| `POST /api/heartbeat` | | `{ok: true}`. Tabs call it every 10 s; the server stops after `--idle-exit` seconds without one. |
| `GET /api/updates` | `claim` | The check for a new version (`updates.py`): `{current, latest, url, checked_at, newer, never_for, checking, automatic, install_command, remind}`. With `claim=true`, `remind` is true for the first page that asks after a real start, once, when a newer version is due a reminder. |
| `POST /api/updates/check` | | Asks GitHub now; the same answer, or 502 with the reason ("no connection to GitHub …"). |
| `POST /api/updates/remind` | `{choice}` | The reminder's answer: `later`, `install` (both: not again today) or `never` (not for this version). |
| `POST /api/stop` | | `{stopping: true, pid}`: the server stops gently (labels waiting are written first). Only from this computer (403 otherwise); 409 for a viewer not started by `lbd-view`. Sent by `lbd-view --stop`, which the installers run. |
| `GET /api/state` | | `{version, version_shown, lbd_version, roots, default_style, styles, open_files_in, open_data_in, theme, first_start_done, check_updates, library, memory, measurements, explore, display, login, platform, config_dir, warnings, defaults, auto_units, explore_first_view}`: the settings (as `PUT /api/settings` sets them; `memory` also has this computer's `total_gb`, `reserve_now_gb` and `room_gb`), `defaults` (each Settings section's settings and their defaults, `{section: {"memory.maximum_gb": null, …}}`), `auto_units` (the units the plots' prefix rule scales, so the page writes numbers the same way) and `explore_first_view` (what Explore takes from a file's saved figure view, the first time only). `warnings` also lists folders that no longer exist, a default style that was deleted, and (once) a broken database that was put aside. |
| `POST /api/open` | `{path}` | `{path}` (resolved). Allows reading a file outside the roots. |
| `PUT /api/settings` | `{default_style?, open_files_in?, open_data_in?, theme?, first_start_done?, check_updates?, library?, memory?, measurements?, explore?, display?}` | Same as `GET /api/state`. The groups (`library`, `memory`, `measurements`, `explore`, `display`) take any of their settings and keep the others; each group's settings, defaults and allowed values are the `*_DEFAULTS` tables and the lists above them in `config.py` (one place, read by the Settings dialog too). Changing `library.read_headers` makes the index check the folders at once. `display.screens`: `{"1920x1080": {px_per_mm, physical}}`, the calibrations for "100% (print size)", per screen size as the browser reports it, found again by `physical` (its size in physical pixels) after a display-scaling change; a screen given `null` is forgotten, the others are kept. Every page gets `settings_changed`. 400 if nothing is given or a value is invalid. |
| `GET /api/screen` | | `{width_mm, height_mm, width_px, height_px, source: "system"}`: the primary screen's physical size (and its size in pixels, so the page offers it only on that screen) as the operating system reports it (Windows `GetDeviceCaps`, macOS `CGDisplayScreenSize`, Linux `xrandr`), the starting value of the calibration in ⚙ → Display; `null` when the system can't say (the reason is logged) or reports no real size. |
| `GET /api/settings/file` | | A `.lbd-settings.json` file: `{lbd_settings: 1, lbd, written, settings: {key: value}, default_preset, presets: {name: style}}`, LBD's settings and presets without what belongs to one computer (folders, memory, screens, plugins). |
| `POST /api/settings/file` | `{content, settings?, presets?}` | Takes such a file's text: `{settings: [{key, now, new}], presets: [{name, as}], same, refused, default_preset}`, what was taken. With neither `settings` nor `presets`: what would be, and nothing is changed. 400 for another file. |
| `POST /api/settings/reset` | `{section}` | One section of the Settings dialog back to its defaults (a key of `SETTINGS_SECTIONS` in `config.py`: `general`, `library`, `sidebar`, `memory`, `measurements`, `explore`, `display`). Same as `GET /api/state`. 400 for an unknown section. |
| `GET /api/summaries` | | `{making: [{path, what, fraction, seconds, need, free}], count, bytes}`: the summaries of large data being made now (`summaries.py`: how far each is, the bytes the data would need and the bytes free, the reason it is summarised), and how many are open and their size on disk. |
| `POST /api/summaries/cancel` | `{path}` | `{ok}`: stops making that file's summary; the request waiting for it answers 400 with `again: true` (the page offers Try again). 404 if none is being made. |
| `GET /api/output` | `view`, `after`, `wait` | LBD's log (`log.py`, plan 30): `{views: [{id, name, causes}], lines: [{id, time, level, version, cause, text, detail}], version, file}`. `view` is one of the views (`files`: Your files and actions; `lbd`; a plugin's id; `all`), each a filter of the lines by cause; `after` a line's `id` gives only newer lines; `wait` (seconds, at most 25) makes it a long poll that answers when a line is written. 400 for an unknown view. Plugins (`plugin_log.py`): each plugin with a log adds a view `{id, name, causes: ["a plugin"], plugin, debug, development}` before `all` (none with `--no-plugins`); its lines (its own `plugin.log`, mixed into `all` by time) also have `plugin`, `plugin_version`, `who` (`plugin` or `LBD`) and `call` (the call's id or null). |
| `POST /api/output` | `{level, cause, where?, text}` | `{ok}`: a message the page showed (a plot's floating note) written in the log; `level` `Info`, `Warning` or `Error`, `cause` one of `lbd.io.CAUSES`. 400 for an unknown cause. |
| `POST /api/output/folder` | `plugin?` | `{ok}`: the log's folder opened in the file manager, the log selected; with `plugin` (its id) that plugin's log. 404 for a plugin without a log. |
| `PUT /api/output/debug` | `{plugin, on}` | `{debug: [plugin ids]}`: **Write Debug** for a plugin on or off (its Debug and Trace lines written into its log; kept in `settings.json`'s `plugins` group). 400 for a wrong body or id, 409 with `--no-plugins`. |
| `POST /api/output/report` | `{path, message}` | `{text}`: **Report it** for a *your file* message: the message, the file's structure (names, shapes, types, units; never its data, metadata values or title), LBD's and Python's versions and the system. 403 for a file outside your folders. |

## Styles

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/styles` | | `[{name, builtin, customized, default, renamed_from, plugin?, title?}]`; `default` first, then alphabetical; `renamed_from`: each preset's old names (a page showing an old name finds the new one); `plugin` and `title`: a plugin's preset, the plugin's name and the title its manifest gives (pages show the title, the name as its tooltip) |
| `GET /api/fonts` | | `{installed, generic}`: the font families installed on this computer (sorted) and the generic ones; the Styles page offers these |
| `GET /api/style-defaults` | | `{defaults, schema}`: the built-in style and the JSON schema of `Style` (LBD's own parts; the forms use `/api/style-catalogue`) |
| `GET /api/style-preview` | | `{samples: [{name, title, shows}]}`: the built-in sample figures of the Styles page's preview (`lbd.plot.samples`) |
| `POST /api/style-preview` | `{sample, style?}` | `{svg, spec, size_mm, warnings}` as `/api/render`: the sample drawn with `style` (over the built-in values). 400 with the reason for an unknown sample (the message lists them) or an invalid style. |
| `GET /api/style-catalogue` | | What the style forms show (`lbd.plot.style.catalogue()`): `{version, rcparams: [{key, group, kind, choices?, default, class, why?, help, builtin?, bounds?, common?}], kwargs: [{call, what, matplotlib, arguments, builtin, rc_groups}], lbd_schema, builtin, kinds: [{name, title, set_by_lbd, style_set_by_lbd}], cycle: [{prop, short, rcparam, kind, choices?, bounds?, fill, default}]}`: every rcParam of this matplotlib (allowed, refused or set by LBD, with why), the calls' arguments, the schema of LBD's own parts, what each plot type sets itself (`Kind.set_by_lbd` view paths, `Kind.style_set_by_lbd` style paths, each `{path: why}`; the forms mark those fields), and the properties a property cycle may set (`lbd.plot.rcparams.cycle_properties`: the input of each, from the rcParam `rcparam` where one fits; a new column takes the style's `fill` rcParam, else `default`) |
| `POST /api/style/cycle` | `{text}` | `{props, entries, problem, colours, plain}`: a property cycle's text (`axes.prop_cycle`, any way matplotlib takes it; `null`: matplotlib's default) as matplotlib makes it, a list of entries: `props` the long names in the order written, `entries` one `{prop: value}` per entry (tuples as lists), `colours` what `C0`, `C1` … stand for, `plain` the text the table is written as (`cycle-text`). A text that can't be a cycle: `problem` says why, no entries. |
| `POST /api/style/cycle-text` | `{props, entries}` | `{text, problem, cell}`: the table written as text in one plain form (`cycler('color', [...])`, more properties joined with `+`), checked by LBD and matplotlib and read back equal. A value that can't be: `problem` says why, `cell` `{entry, prop}` where, no text. |
| `GET /api/older-styles` | | `{older: [{name, text}]}`: the preset files an older LBD made (style version 3 or before): not read, not converted; `DELETE /api/styles/{name}` deletes one |
| `GET /api/editor/words` | | What the JSON windows suggest: `{targets, methods: {target: [names]}, patches, axes, right_axes, lines, mappable, view_kwargs, rcparams, style_kwargs, cmaps, markers, prefixes}` (the calls' targets and the methods that may be called on each; the properties of the view's groups; the rcParams a style may set and each style call's arguments). |
| `POST /api/check/style` | `{style}` | `{ok: true}`, or 400 with `problems: [{path, message}]` (e.g. `rcparams.font.sise`): a (partial) style checked as Apply uses it. |
| `POST /api/check/calls` | `{calls}` | `{ok: true}`, or 400 with `problems` (`calls[2]`): a view's calls checked as Apply uses them. |
| `GET /api/styles/{name}` | | `{name, preset, known, kept, resolved, renamed_from, version, builtin, customized, warnings}`: `preset` holds only the stored differences; `known` is the part this LBD can edit and `kept` what a newer LBD wrote that this one can't use (shown read-only, kept by save and export); `renamed_from`: the preset's old names; `resolved` is complete |
| `GET /api/styles/{name}/files` | | `{files: [{path, folder, name, mtime, writing, style_name, group, problem, version}]}`: the Library's files saved with this preset (their `style_name`, or one of its old names), newest first; `group` compares the file's saved style with this preset: `"same"` settings or `"other"` (`problem`: why it couldn't be compared) |
| `GET /api/styles/{name}/files/differences` | | `{groups: [{group, differences, problem, paths}]}`: the same files grouped by what updating changes; `differences` `[{setting, file, computer}]` (empty: the same settings; null: not compared, `problem` says why); the same settings first |
| `POST /api/styles/{name}/files` | `{paths, versions?}` | `{job}`: a job in `/api/jobs` (one item per path) that saves this preset whole into each file's `/plot` `style_base` (and `style_name`); data, plot settings and the file's own style untouched; a file being measured, not writable, saved with another preset since, or changed since its `versions` entry (by path, from the GET) is a failed item with why; Stop keeps the files done |
| `PUT /api/styles/{name}` | `{preset, if_version?, new?}` | Same as GET. `if_version`: the version the page loaded (409 if another tab or program saved since); `new`: only if no style of that name exists (409 otherwise). Settings in `kept` are put back. 400 for invalid names, invalid values or a fixed scale (`quantities`) with an empty name. |
| `POST /api/styles/{name}/rename` | `{name}` | The styles list. Writes the preset under the new name, moves the default style to it if it was this one, then removes the old name; the preset remembers its old names (`renamed_from`). |
| `POST /api/styles/{name}/duplicate` | `{name, preset?}` | Same as GET of the copy. A new preset holding what `{name}` holds, the settings kept from a newer LBD included; `preset` (the Styles page's form, unsaved changes too) replaces the stored settings this LBD knows. 404 if `{name}` doesn't exist; 409 if a style of the new name exists; 400 for an invalid name or values. |
| `GET /api/styles/{rest:path}`, `PUT /api/styles/{rest:path}`, `POST /api/styles/{rest:path}`, `DELETE /api/styles/{rest:path}` | | One route, after all the others (`style_not_routed`): any style URL no route above takes, e.g. a name with `/` (sent as `%2F`). 400 with the name rule; 405 for a valid name used with a wrong method. |
| `GET /api/styles/{name}/export` | `?format=lbd` or `mpl` | The complete style as a `<name>.lbd.json` file, or matplotlib's `<name>.mplstyle`, as a download |
| `POST /api/styles/import` | `{name, content, overwrite?, format?}` | Same as GET of the new preset. `content` is the style file's JSON (object or text); with `format: "mpl"`, an `.mplstyle` file's text (its rcParams; the lines LBD can't use are in `warnings`, by name). 400 for bad JSON, invalid values, a style of an older LBD, or an existing name without `overwrite`. |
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

Next: [Folders, files and figures](http-api-files.md).
