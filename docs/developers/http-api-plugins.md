---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# HTTP API: plugins

For working on LBD itself: in the [HTTP API](http-api.md), the routes of the viewer's
[plugins](plugins/index.md) (`plugin_state.py`). With `lbd-view --no-plugins` (or
`LBD_NO_PLUGINS=1`) the list is empty and every other route answers 409. Nothing is looked for
before the first request, and a plugin's code never runs in the viewer: a call runs in the
plugin's own process.

| Method and path | Body / query | Response |
|---|---|---|
| `GET /api/plugins` | | `{enabled, revision, plugins: [{id, name, version, source, plugin_dev, where, found_by, usable, error, on, changed, crashes, muted, metadata, manifest, others}]}`: one entry per plugin id, sorted. `source` is `development`, `folder` (LBD's plugin folder) or `environment` (installed in LBD's Python); `plugin_dev` true for a plugin given with `--plugin-dev` (on for that run). `error` says why it can't be used (it is listed, never loaded). `changed`: the files that turned it off because they changed since it was turned on. `manifest` is the manifest as read (`lbd/plugins/manifest.py`). `others`: the same id found in another place or version, not used, each with its reason. `revision` grows with each change; every page gets `{event: "plugins_changed", revision}` by the long poll. |
| `POST /api/plugins/add` | `{path}` | `{added: [id], revision}`: a plugin project folder (with its `pyproject.toml`) added as a development plugin, off until turned on and kept in `state.json`. 404 if the path doesn't exist, 400 for a file or a folder that isn't a plugin project, 409 if it is added already. |
| `POST /api/plugins/{id}/on` | | `{on: true, revision}`. The checksums of its files are kept with it (a changed file turns it off at the next start). 409 for a plugin that can't be used, with the reason. |
| `POST /api/plugins/{id}/off` | | `{on: false, revision}`; its process ends. A `--plugin-dev` plugin is off for this run only. |
| `GET /api/plugins/{id}/settings` | | `{values, notes, schema}`: every setting's value (stored in `<config>/plugins/<id>.json`, else its default); `notes` say which stored values were set aside and why (the plugin changed its settings); `schema` is the manifest's `[settings]`. |
| `PUT /api/plugins/{id}/settings` | `{values}` | The same answer; `values` holds some or all settings, the others keep theirs. 400 with `problems` (each naming its setting) for a wrong value or an unknown setting; nothing is saved then. |
| `POST /api/plugins/{id}/call` | `{kind, name, args?}` | `{result}`: one of the plugin's contributions (`kind` as in the manifest, `commands`; `name` its name) called with its parameters `args`, in the plugin's own process. Parameters are checked against the manifest (400 with `problems`), a missing one gets its default. Settings go with every call except operations and analyses. 409 when the plugin is off, 404 for an unknown plugin or contribution. A failure of the plugin answers with cause *a plugin*. |
| `DELETE /api/plugins/{id}` | | `{removed, revision}`: an added development folder is forgotten (the folder stays); a plugin in LBD's plugin folder is deleted from it, with its log. Its settings stay. 409 for a `--plugin-dev` plugin or one installed in LBD's Python (the answer says how to remove it). |
