# lbd-textdata: an example plugin

Brings a plain text-table format into LBD: converting, opening, exporting back, listing and
watching for it, with a plot type and looks to go with it. It is an example of how a plugin adds
to LBD: it isn't part of LBD and isn't installed with it. LBD's developer docs (Plugins) say what
each part is; this plugin uses them together.

## The format

A text table (`.table.txt`):

```text
# text-table 1
# title: Example table
# created: 2026-01-02T03:04:05+00:00
# columns: time[s] level[V] count
0 1.5 3
0.5 2.5 4
1 4 nan
```

The first line is `# text-table 1`. `# title:` and `# created:` are optional; `# columns:` names
each column, with its unit in brackets. The first column is the axis, every other column a value
along it; `nan` marks a missing number. Other lines starting with `#` are comments. Reading and
writing it: `table.py`.

## Its parts

| Part (kind) | Where you find it | Code |
|---|---|---|
| A converter, **Text table** | a table's right-click menu → **Convert to .lbd…** (LBD's own, from the converter); the Library's status line → **Show…**; `lbd convert` | `formats.py: convert` |
| A reader | a table's right-click menu → **Open in Explore** (read-only, nothing written) | `formats.py: read` |
| An exporter, **Text table** | Figure → **Export**; Explore's Save as CSV dialog → **Other formats** | `formats.py: export` |
| A Library column, **Rows** | the Library: right-click the column titles → **From plugins** | `library.py: rows` |
| A plot type, **Stacked areas** | the Figure page's **Plot type** menu | `drawing.py: stacked` |
| An axis format, **Thousands separated (12,500)** | an axis's settings → **Labels** | `drawing.py: thousands` |
| A colour theme, **Paper** | Settings → General → **Colours** | the manifest only |
| A style preset, **Table: grid and marks** | the Styles page (`lbd-textdata.table`) | `styles/table.lbd.json` |
| Background automation, **Check each new text table** | Settings → Plugins → Text tables: turned on for a folder | `work.py: check_new_table` |
| An action on several files, **Table sizes of the selected files** | the Library's selection; ☰ → Tools | `work.py: table_sizes` |
| A file action, **Describe this table** | a table's right-click menu | `work.py: describe` |
| A page of its own, **Text tables** | the top bar: LBD's Files view lists tables beside data files | `ui/` |

A table converted to `.lbd` and exported again is the same text: the converter keeps the columns'
order in the metadata `text_table_columns` (a data file lists its values by name), and the
exporter writes each number as the shortest text that reads back as the same number.

## Try it

From LBD's repository, with a viewer that loads it from this folder (on for that run):

```bash
lbd-view --dev --plugin-dev examples/plugins/lbd-textdata
```

Write the table above into a file `example.table.txt` in one of your folders, then open the
**Text tables** page or right-click the file.

## Tests

`tests/test_lbd_textdata.py`: the table above converts to a `.lbd` file with known axes and
values; the exporter writes back the same text; the Library column shows 3 rows; and each part
works in a viewer. Run them with `uv run pytest examples/plugins/lbd-textdata/tests`.
