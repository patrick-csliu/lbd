# Searching the Library

The search box of the [Library](library.md) (and **Search in these files…** in the
[Files sidebar](files-sidebar.md)) takes more than words: you can say
"this and that", "this without that", "either", search one field only, and compare numbers and
dates. The rules are the ones of GitHub's search bar, so they may already be familiar.

Case never matters: `Rabi`, `rabi` and `RABI` find the same files.

A long search stays readable: while the Library's box has the focus, a text longer than one line
wraps and the box grows downward over the list (the list doesn't move); a click elsewhere puts it
back on one line, ending in "…". A search is one line of text: Enter makes no new line.

## The rules

| Write | Finds files … | Example |
|---|---|---|
| words | with every word (inside the text: `res` finds "resonator") | `rabi 2026` |
| `"…"` | with these whole words, in this order (`\"` for a quote inside) | `"cool down"` |
| `-` or `NOT` | without it (also for a field or a bracket) | `-draft`, `NOT tag:paper` |
| `OR` | with either (uppercase; `or` is a plain word) | `rabi OR ramsey` |
| `( … )` | as one part, up to 5 levels | `(rabi OR ramsey) -tag:draft` |
| `field:value` | with that value in one field | `name:run42` |
| `field:a,b` | with any of the values | `tag:paper,draft` |
| `field:a field:b` | with all of them | `tag:paper tag:draft` |
| `>` `>=` `<` `<=` | a number, size or date compared | `points:>1000` |
| `a..b` | from a to b (`*` for no end) | `points:10..50`, `date:2026-01..*` |
| `/…/` | whose text matches a pattern (see [Patterns](#patterns)) | `name:/^run_0[3-5]/` |

`AND` may be written between parts, but a space means the same. `AND` binds before `OR`:
`a b OR c` is `(a b) OR c`.

## The fields

| Field | Searches | Example |
|---|---|---|
| (none) | everything: title, file name, description, value and axis names, labels and units, metadata keys and values, labels and comments | `rabi` |
| `name:` | the file name | `name:run42` |
| `title:`, `description:` (`desc:`) | the file's title, its description | `title:"T1 vs time"` |
| `folder:` | the folder path, any part of it | `folder:2026/03` |
| `in:` | one folder and the folders inside it (a full path; the folder tree writes it) | `in:"D:/Data/2026"` |
| `value:`, `axis:` | the names and labels of values, of axes | `value:signal -axis:time` |
| `unit:` | any value's or axis's unit | `unit:Hz` |
| `meta:` | metadata keys and values, as text | `meta:sample` |
| `meta.<key>:` | one metadata entry (see [Metadata](#metadata)) | `meta.sample:A12` |
| `col.<plugin-id>.<column>:` | one Library column from a plugin (see [Columns from plugins](#columns-from-plugins)) | `col.lbd-demo.values:>2` |
| `project:`, `user:`, `tag:` | labels (see [Labels](#labels)) | `tag:paper -user:alex` |
| `comment:` | the comment label | `comment:check` |
| `id:` / `from:` | the file's id / the files made from that id: the whole id, its start, or its end (the last 8 characters or more) | `from:9348c47b47da` |
| `date:` | the file's date, as the Library shows it | `date:2026-03`, `date:>=2026-01-15` |
| `points:` | the sweep's number of points | `points:>1000` |
| `size:` | the file's size, with B, KB, MB, GB or TB (1 KB = 1024 bytes, as the list shows sizes) | `size:>100MB` |
| `is:` | `starred`, `measuring` (being written, `.lbd.writing`), `copy` (has copies), `conflict` (copies that differ), `unreadable` (can't be read; `damaged` is the same), `stopped` (a measurement that stopped before finishing), `silent` (measured on another computer, no sign lately), `unread` (details not read: folders with "read details" off) | `is:starred -is:measuring` |
| `unreadable:` | why a file can't be read: `left-open` (HDF5 still marks it open: Recover or Repair), `cut-off` (it ends early), `newer` (needs a newer LBD), `nothing-measured`, `other` (any other reason) | `unreadable:cut-off,left-open` |
| `has:` / `no:` | `project`, `user`, `tag`, `comment`, `description`, `view` (a saved Figure view), `labels` (any label or a star) | `no:tag`, `has:view` |

A file whose details aren't read (the setting for cloud folders) is known only by its name, size
and dates: fields like `value:` or `meta.` don't find it, and `is:unread` lists those files.

*Ids:* the start of an id is the time the file was first saved, so files saved within the same
minute or so share their first 8 characters; the end of the id tells them apart. Write the whole
id or its last part (`9348c47b47da`); a start that several files share is said under the box
("4 files have an id starting with …: type more of it").

*Dates* are written `2026`, `2026-03`, `2026-03-14`, or with a time `2026-03-14T09:30`
(seconds and a zone may follow: `2026-03-14T09:30:00+01:00`; without a zone, this computer's).
A date is the whole stretch it names: `date:2026-03` is all of March, `date:>2026-03` is from
April on, `date:<=2026-03` up to the end of March.

*Sizes:* `size:10MB` is from 10 MB up to under 11 MB (the size as the list shows it, to the
digits you write); compare with `>` and `<` for more.

## Labels

`tag:pap` finds every tag that contains "pap" (paper, newspaper). With quotes, `tag:"paper"`
finds that tag and the tags under it (`paper/figure 2`), as a tick in the Tags box does. The same
holds for `project:` and `user:`. Quotes are needed for a label with a space: `tag:"to check"`.

## Metadata

`meta.<key>:` searches one metadata entry. Nested keys are joined by `.`: the entry `T_mxc` in
the group `fridge` is `meta.fridge.T_mxc`. A part of a key with a `.`, `:`, a space or `"` is
written in quotes: `meta."run id":42`, `meta.fridge."T mxc":<20mK`.

- `meta.sample:A12` finds entries whose text contains A12; `meta.sample:"A12"` the whole word;
  `meta.sample:*` every file that has the entry.
- A number compares with the entry's number: `meta.averages:>2`, `meta.run_id:42`.
- A date compares with an entry written as a date (`2026-01-15`, in ISO form):
  `meta.calibrated:>2026-01-01`. (A year alone, `2026`, is a number there.)

### Numbers with units

A number in the search may carry a unit with a prefix: `<50mK`, `>=2.5GHz`, `10..20dBm` (a
unit written on one side of a range is the other side's too).

- An entry has a unit only when the file says so, in its text: `"12 mK"` or `"0.012 K"`. LBD never
  guesses a unit from the key's name (`T_mK` holding 12 is a plain number).
- Prefixes are compared as LBD's axes use them: `meta.fridge.T_mxc:<50mK` finds `12 mK` and
  `0.012 K`, not `50 mK`. Only the units that take a prefix in LBD (Hz, s, V, A, W, K, m, …) are
  split this way; any other unit compares only with itself, so `dBm` never compares with `W`.
- An entry in another unit, or without a number (`"about 50 mK"`), isn't found by a comparison.
- A number without a unit compares with the entries' numbers as they are stored, whatever unit
  they have; the note under the box says so ("compared as plain numbers").
- A comparison with a unit that finds nothing says why when that is the unit: no entry of the key
  has a unit ("leave out mK to compare plain numbers"), or they are in another one ("no entry is
  in dBm (they are in K)").

## Columns from plugins

A column a plugin adds to the Library ([Plugins](plugins.md#columns-from-plugins)) is searched as
a metadata entry is: `col.<plugin-id>.<column>:`, e.g. `col.lbd-demo.values:>2` (`plugins.` in
place of `col.`, as written before, still works). Numbers
compare (with the column's unit, when it has one), text is found inside, `*` finds every file
with a value. Its values are made while the column is shown; the search finds by the values
last made, so they are still found after the column is hidden or its plugin is turned off or
removed (until the file changes), and a column never shown finds nothing.

## Patterns

A pattern between slashes is a regular expression (Python's), as a word or as the value of a
text field: `name:`, `title:`, `description:`, `folder:`, `value:`, `axis:`, `unit:`, `meta:`,
`meta.<key>:`, the labels and `comment:`. It is tried against each piece of text on its own (a
file name, each value name, each metadata entry), so `^` and `$` are the start and end of that
piece. A file name is tried with and without `.lbd` (or `.lbd.writing`), so `name:/shot$/` finds
`big_shot.lbd`.

| To find … | Write |
|---|---|
| names ending in "shot" | `name:/shot$/` |
| names starting with "run_" | `name:/^run_/` |
| run 3 to 5 | `name:/^run_0[3-5]/` |
| a value named shot_ and a number | `value:/^shot_\d+$/` |
| a sample A10 to A19 | `meta.sample:/^A1[0-9]$/` |
| names with a capital "True" only | `name:/(?-i)True/` |

Patterns ignore case unless they start with `(?-i)`. Write `\/` for a slash inside one. They are
checked after the rest of the search has narrowed the files, on the first 10 000 characters of
each piece of text. A pattern that takes more than 2 seconds stops, and the note says how many
files weren't checked (they aren't listed); one stuck on a single text (such as `(a+)+b` on a long
name) is stopped a moment later. Patterns are checked apart from the rest of the viewer, so other
pages and searches keep answering meanwhile.

## Examples by task

| Task | Search |
|---|---|
| files with a value named signal but without an axis named time | `value:signal -axis:time` |
| this month's runs with more than 1000 points | `date:2026-03 points:>1000` |
| files tagged paper or draft | `tag:paper,draft` |
| tagged paper and draft | `tag:paper tag:draft` |
| names ending in shot | `name:/shot$/` |
| starred, but not being measured | `is:starred -is:measuring` |
| files nobody labelled yet | `no:labels` |
| the files made from a file | `from:9348c47b47da` (the end of its id) |
| one of two samples, in one folder | `in:"D:/Data/2026" (meta.sample:A12 OR meta.sample:A13)` |
| files in either of two folders (as Ctrl+click in Folders writes it) | `in:"D:/Data/A" OR in:"D:/Data/B"` |
| one week of files | `date:2026-03-03..2026-03-09` |
| colder than 20 mK | `meta.fridge.T_mxc:<20mK` |

## Mistakes

A mistake is never ignored quietly: a note under the box says what is wrong and where, and that
part is searched as plain text, so the list still answers. For example:

- an unclosed quote, bracket or pattern (a quote inside a word, as in `abc"`, is read as a plain
  character; the words after it stay words);
- a field that doesn't exist: `valu:power` → "no field 'valu' — did you mean value:?";
- text where a number or date belongs: `points:many`, `date:yesterday`;
- a pattern Python can't read: `/run_0[3-/` (the note gives Python's reason);
- `OR` or `NOT` with nothing on one side, more than 5 levels of brackets;
- `in:` with a path that isn't a full one (`folder:` finds any part of a path).

Esc closes the suggestions; it never empties the box (**Clear all** under the Library's box does,
and the × of the Files sidebar's box).

A colon after something that isn't a field name, as in `12:30`, is plain text without a note.
No word is reserved: a field's name alone (`is`, `unreadable`, `tag`) or with a space before
the colon (`is :starred`) is searched as text, and so is text in quotes (`"is:x"`).

The [HTTP API](../developers/http-api-library.md) has the same rules for programs
(`GET /api/library/parse` gives a text's parts and mistakes).
