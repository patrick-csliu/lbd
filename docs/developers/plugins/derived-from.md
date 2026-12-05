---
search:
  boost: 0.3
---
# Where a file came from

Every file LBD writes from a plugin's results says where it came from, in one layout, whatever made
it: a converted file (**Convert to .lbd…**, `lbd convert`), an analysis's results (Explore →
**Analysis** → **Save as .lbd**), a summary of several files (`ctx.save_summary` from a command, an
action or an automation). The plugin never writes it: LBD does, in the new file's metadata, as
`/meta/derived_from`.

It is ordinary metadata (the format's metadata rules, spec §1.4), so every language module reads it
as it reads any metadata. The cross-language checks read one of each shape in every language
(`tests/crosslang/README.md`: "Derived result fixture definition", "Converted file definition").

## The layout

| Key | Holds |
|---|---|
| `layout` | `1`: this layout |
| `plugin`, `plugin_version` | the plugin that made the results, and its version |
| `contribution` | which of its parts, `"<kind>/<name>"` as in its manifest: `converters/my_table`, `analyses/peak_fit`, `actions/summarize` |
| `parameters` | the parameters it was called with, as JSON text (the files LBD filled in are in `files` instead) |
| `files` | the sources' file names, never their folders: one entry per source, in order |
| `ids` | each source's LBD id, in the order of `files` (`""` for a file that isn't `.lbd`) |
| `sha256`, `size`, `modified` | a converter's source only: its SHA-256 (hex), size in bytes and modification time (ISO 8601 with its UTC offset), in the order of `files`. LBD tells a file converted before by them; a summary of files that aren't `.lbd` (`ctx.save_summary`) has only `files` and `ids` |
| `steps` | analyses only: what made the numbers analysed, as JSON text (below) |
| `errors` | when results have errors: a group, each result value's name → the name of the value holding its error |
| `seed` | for a part that declares `random = true`: the seed of its random numbers ([the seed](kinds/seed.md)) |
| `made` | when the file was made (UTC, ISO 8601 with milliseconds and `Z`) |
| `lbd` | the program that wrote it (`python lbd 3.2.0 (LBD Viewer 3.2.0)`, or `(lbd convert)`) |

The sources are lists even when there is one, so a reader never needs two cases. An analysis's file
also has the source's id as its `parent_id`, and the source's metadata as `meta.source_meta`.

Steps (analyses): a list, in the order they were applied: the value and its complex form shown
(`{"value": "response", "form": "db"}`), each operation that applied (a plugin's with its `plugin`,
`version`, `params`, and its `seed` when it declares `random = true`), the equations that applied,
then the analysis (`analysis`, `plugin`, `version`, `parameters`, `along`, `form`, `rows`,
`stopped`, and its `seed` when it declares `random = true`). An operation that was on but didn't
apply (its plugin off or missing, a failure) and an equation with an error made nothing shown, so
they aren't listed. `rows` has one entry per row of results, in order: `trace` (the trace's place
in the data analysed; `null` for an analysis of all traces at once), `at` (the trace as shown),
`points` (the points it was given), `error` (`null`, or why it has no results) and, for
`random = true`, the row's `seed`.

## Reading it

```python
import json

import lbd
from lbd.plugins import derived

d = lbd.Dataset(title="Summary")
d.add_axis("file", elements=["a.lbd", "b.lbd"])
d.add_value("rows", [3.0, 4.0], axes="file")
d.meta["derived_from"] = derived.note(
    plugin="lbd-demo", plugin_version="0.1.0", contribution="actions/summarize", parameters={"limit": 2},
    sources=[{"file": "a.lbd", "id": ""}, {"file": "b.lbd", "id": ""}])
d.save("summary.lbd", overwrite=True)

note = lbd.load("summary.lbd").meta["derived_from"]
print(note["contribution"], note["files"], json.loads(note["parameters"]))
for source in derived.sources_of(note):        # one dict per source
    print(source["file"], source["id"] or "(no LBD id)")
```

`lbd.plugins.derived` is how LBD writes it (`note`), and gives the sources back one by one
(`sources_of`) and a file's note (`note_of`). A plugin hands back results and never sets
`derived_from` itself: a converter's dataset that has it is refused.
