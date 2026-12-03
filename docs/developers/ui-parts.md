---
# Help search (plan 25, decision d): developer pages rank below the user pages for a user's words.
search:
  boost: 0.3
---
# UI parts

For working on LBD Viewer's web UI. A part that does the same job as one already in the viewer is
that part, with the same look on every page; a page passes only what is its own (its main
action, its texts), never its own style. The shared parts live in `viewer/web/src/ui/`, their look
in `ui/ui.css`.

| Job | Part | Used for |
|---|---|---|
| A file's head: title, path, status, the page's buttons | `FileHead` | Explore, Figure, a picture, a style file, the Library's selected file (with its star, `lead`) and "N files selected" (no `path`) |
| A file's path, with a copy button | `PathLine` | every file head, the Library's selected file |
| A column title's edge that changes its width (drag, ← → when focused: this column only; with Shift: with its neighbour; double-click: its own width; the rule in `columnWidths.ts`) | `ColumnResizer` + `dragBorder` | the Library's list, the Files sidebar's columns |
| A section of a page's controls that folds | `Fold kind="card"` + `useFolds` | Explore's and Figure's controls |
| A file's panel at the right, at the bottom when narrow, with tabs | `SidePanel` + `useSidePanel`, `usePanelPlace` | the inspector of Explore and Figure |
| A part of one list that folds | `Fold kind="tree"`, or `FoldMark` and `FoldCount` in a list's own heading | a file's Values and Axes, the Library sidebar, Styles' groups |
| Remove one item of a list | `RemoveButton` | colours, cursors, annotations, operations |
| Close a window, dialog or panel | `CloseButton` | dialogs, floating windows |
| A box that narrows a list as you type ("Find …") | `FilterBox` | settings, labels, metadata, folders |
| Something didn't happen (red) | `Problem` | "This plot can't be shown", a refused value |
| Done, but look at this (yellow); a list folds when long | `Warning` | a plot's notes, a style's notes |
| Done, or information | `Note` | |
| One paragraph of text that grows while edited | `GrowingText` (and `useFitToText`) | a style's Description; the Library's search box |
| A form of settings described by a JSON Schema | `SchemaForm` (its fields: `SchemaControl`, `SchemaGroup`; inputs `NumberInput`, `TextInput`, `PairInput`) | the Styles form's LBD choices and fixed scales, a plugin's parameters and settings |

The Library's search box (`SearchBox`) is a search language with suggestions and marks: its own
part, using `useFitToText`.

## SchemaForm

`SchemaForm.tsx` draws a form from a JSON Schema (draft 2020-12): the Styles form's fields, taken
out so that every form of settings uses the same ones. What a schema node is drawn as is decided in
`schemaFields.ts` (`fieldOf`, tested in plain Node by `viewer/web/tests/schemaFields.test.mjs`):

| Schema | Field |
|---|---|
| `type: boolean` | yes / no |
| `enum: [...]` | a choice of its values |
| `type: number` or `integer` (`minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`) | a number, refused with the range when outside it |
| `type: string` | a text (`x-choices: cmap` or `marker` offers that list) |
| `type: string`, `x-lbd-kind: file` | a file's path |
| `type: array`, `x-lbd-kind: range` | two numbers: from, to (or the `prefixItems`' titles) |
| `type: array`, `x-lbd-kind: point` | two numbers: x, y |
| `type: array` | a list, each item its own field, with + Add and remove |
| `type: object` with `properties` | a group that folds |
| anything else | its value written as JSON, with why it has no field of its own |

LBD's keywords beside JSON Schema's: `x-lbd-kind` (`range`, `point`, `file`; any other value is
shown as JSON with why) and `x-lbd-unit-from: <name>`, the name whose unit a number is in: the form's
`unitOf(name)` gives that unit, shown beside the number. A node that may be null (`anyOf` or
`oneOf` with `{"type": "null"}`, or a type list with `"null"`) has an auto box; null is automatic.
`$ref` into `$defs` is followed; `title`, `description` and `default` give the field's name, its
help line and what an empty field takes.

The value a form edits holds only what was set: a field emptied is left out and takes the default
(in the Styles form, the layer below), shown as the placeholder or the first choice.

`tests/scripts/test_ui_parts.py` checks that no page defines one of these parts again and that no
button's text is a lone "?" (help links are `HelpLink`, `help.tsx`).
