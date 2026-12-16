---
search:
  boost: 0.3
---
# Plugins: the manifest

A plugin's manifest, `lbd-plugin.toml`, is a TOML file inside its package. LBD reads it without
importing the plugin: it is everything LBD knows about the plugin until the plugin is first used.
The [overview](index.md) says what a plugin is; this page lists every key.

Rules that hold everywhere:

- Every key is known. An unknown key is refused with its place in the file, never ignored:
  `[[contributions.analyses]] 2: unknown key 'acepts'`. A typo can't silently drop a setting.
- No plugin needs another plugin, for now: `requires_plugins` is refused ("needing other plugins
  isn't supported yet").
- Version, description, author, licence and homepage come from `pyproject.toml`, never from here.
  The homepage (`[project.urls]` `Homepage`) says where to get the plugin: LBD shows it where a
  file needs the plugin and it isn't there.

(The examples included on this page, and the table of every key at its end, are shown on the docs
site, `uv run mkdocs serve`, not in this page's source.)

## An example

The manifest of `examples/plugins/lbd-hello` ([Your first plugin](first-plugin.md)): one setting
and one command.

```toml
--8<-- "examples/plugins/lbd-hello/src/lbd_hello/lbd-plugin.toml"
```

LBD's test plugin has an item of every kind: its manifest,
`tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml` in LBD's repository, is shown in full at
[the end of this page](#the-test-plugins-manifest).

## Ids and names

- The plugin's `id` is its package's name: `lbd-` and then lowercase letters and digits, words
  joined by `-`, the first character after `lbd-` a letter, 5 to 50 characters in all (`lbd-fit`,
  `lbd-text-data`). LBD's own names are refused: `lbd-viewer`, `lbd-plot`, `lbd-core` and every
  id starting with `lbd-plugin`.
- Its `name` is the name LBD shows, in plain words, at most 40 characters.
- A contribution's `name`, a setting's and a parameter's: lowercase letters, digits and `_`,
  starting with a letter, at most 40 characters (`line_fit`). A contribution's name is unique
  among the plugin's contributions of its kind.

## Parameters and settings

A setting (`[settings.<name>]`) and a contribution's parameter (`[contributions.<kind>.parameters.<name>]`,
`options` for drawing parts) is a JSON Schema (draft 2020-12), written in TOML. LBD draws its
form from it and hands the plugin only values the schema accepts. Every one has a `title` (at most
60 characters) and a type; `description` is its tip (at most 200). A setting also needs a
`default`. Names: as above.

| Keywords | For |
|---|---|
| `type` | `"number"`, `"integer"`, `"string"`, `"boolean"`, `"array"`, `"object"`, `"null"`, or a list of them |
| `title`, `description`, `default`, `examples`, `$comment`, `deprecated` | words and the starting value |
| `enum`, `const`, `oneOf`, `anyOf` | choices; `oneOf = [{ const = "a", title = "A" }, …]` gives each choice its words |
| `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf` | numbers |
| `minLength`, `maxLength`, `pattern`, `format` | text |
| `items`, `prefixItems`, `minItems`, `maxItems`, `uniqueItems` | lists |
| `properties`, `required`, `additionalProperties` | tables |

LBD's own keywords:

| Keyword | Values | Means |
|---|---|---|
| `x-lbd-kind` | `"range"`, `"point"`, `"file"`, `"files"`, `"constraints"`, `"described"` | a range of the data (two numbers, low and high, or nothing for all of it), a point (one number, from a cursor or typed), a file's path, a list of paths. In a file action and a panel tab, `"file"` is the file it is for; in an automation, `"file"` is the new file (it needs exactly one); in an action on several files (or a command with `on = "selected_files"`), `"files"` is the selected files. LBD fills them (one such parameter per contribution): for these kinds they are the only way files reach a plugin. Converters, readers and exporters get their files by fixed argument names instead (see their pages). Elsewhere a `"file"` is typed in the form. `"constraints"`: the numbers held and limited in the table of [an analysis with a tab](kinds/analyses.md#an-analysis-in-a-tab-of-its-own), and only there. `"described"`: the fields that analysis's `describe` function names for the settings chosen, `{name: value}`. The JSON type follows from it and may be left out |
| `x-lbd-unit-from` | `"x"`, `"value"`, `"t"` | the number has the unit of the data's x axis, its value or its traces' coordinate, and is shown with that unit's prefix |
| `x-lbd-unit` | a unit | a fixed unit (stored units: `"Hz"`, not `"GHz"`) |
| `x-lbd-default` | a range: `"all"`, `"view"`, `"cursors"`; a point: `"cursor1"` | where the field starts when the form opens |
| `x-lbd-advanced` | `true` | the field is folded under **More settings** |
| `x-lbd-show-when` | `{ <parameter> = <value> }`, or a list of values | the field is shown only while that parameter of the same form has that value (or one of them): a setting of one model isn't in the way of the others |
| `x-lbd-group` | text | a heading the field is shown under |
| `x-lbd-crop` | `true` | on an analysis's range: LBD cuts the data to the range before the call (the analysis gets only those points) |
| `x-lbd-choices-from` | the name of one of the plugin's settings | on a parameter that is a choice of texts (`type = "string"` with its own `oneOf` or `enum`, its default among them): the choice offers its own values, then each item of that setting, which must be a list of texts or files (a file by its file name). The call gets the item chosen (a file's path) and is checked against the choices as they are then. So an operation or an analysis, which gets no settings, can offer what the user listed in one, and its call says which it used |

Any other keyword (also `$ref`) is refused with its place. For example:

```toml
[settings.decimals]
type = "integer"
title = "Digits shown in results"
minimum = 1
maximum = 12
default = 4

[[contributions.analyses]]
name = "peak_fit"
title = "Demo peak fit"
function = "lbd_demo.analysis:peak_fit"

  [contributions.analyses.parameters.fit_range]
  x-lbd-kind = "range"
  title = "Fit range"
  x-lbd-unit-from = "x"
  x-lbd-default = "view"
```

A choice that offers what the user listed in a setting (`x-lbd-choices-from`): the form shows
**Line**, **Gaussian**, then one entry per file of **Your models**, by its file name.

```toml
[settings.models]
type = "array"
title = "Your models"
items = { x-lbd-kind = "file", title = "A model file" }
default = []

[[contributions.analyses]]
name = "fit"
title = "Fit"
function = "my_fit.explore:fit"
offered_on = ["curve"]

  [contributions.analyses.parameters.model]
  type = "string"
  title = "Model"
  x-lbd-choices-from = "models"
  oneOf = [{ const = "line", title = "Line" }, { const = "gaussian", title = "Gaussian" }]
  default = "line"
```

## Keys for a plugin's functions

Only the user gives keys. A file action or an action on several files that may have one says
`shortcut = true`; the user gives it a key in ☰ → **Keyboard shortcuts…**, with Ctrl or Alt (or
⌘ on macOS), so typing in a field never runs it. `lbd plugin check` refuses a key named in the
manifest (`shortcut = "Ctrl+K"`, `key`, `keys`) and `shortcut` on a command: ☰ → Tools is
on every page, and a key belongs to a page.

```toml
[[contributions.file_actions]]
name = "describe"
title = "Describe this table"
shortcut = true
function = "lbd_textdata.work:describe"
suffixes = [".table.txt"]
```

- The key works only on the pages where the function is offered: a file action's on the Library
  (its one selected file), Explore and Figure (the file open there); an action's on the Library
  (its selected files). There it runs the function as its menu entry does: the same form first,
  the same refusals, the same messages and Output.
- The keys are the user's settings, by plugin id and function, never the plugin's. While the
  plugin is off or removed its keys stay and do nothing. An update that takes `shortcut` away (or
  the function) drops the function's key, and LBD says so once, in Output.
- A plugin's own screen keeps its own keys inside its window; LBD doesn't list them.

## Checking a manifest

`lbd.plugins.read_manifest(path)` reads and checks a manifest without importing anything of the
plugin; every problem is listed at once, each with its place:

```python
from pathlib import Path

import lbd.plugins

Path("lbd-plugin.toml").write_text('''
lbd_plugin_api = 1
id = "lbd-mini"
name = "Mini"
requires_lbd = ">=3.2"
declares = { network = { uses = false }, files = { reads = "given" }, extra = { writes = false } }

[[contributions.commands]]
name = "hello"
title = "Say hello"
function = "lbd_mini.calls:hello"
acepts = "everything"
''', encoding="utf-8")

try:
    lbd.plugins.read_manifest("lbd-plugin.toml")
except lbd.plugins.ManifestError as e:
    print(e.problems)       # ["[[contributions.commands]] 1: unknown key 'acepts'"]
```

## Every key

Made from the models in `lbd/plugins/manifest.py`, so it is always the manifest LBD reads.

{{ manifest_reference() }}

## The test plugin's manifest

LBD's test plugin, `tests/plugins/lbd-demo`, has an item of every kind; LBD's own tests use it:

```toml
--8<-- "tests/plugins/lbd-demo/src/lbd_demo/lbd-plugin.toml"
```
