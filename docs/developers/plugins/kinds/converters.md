---
search:
  boost: 0.3
---
# Converters

A converter turns another program's data file into new `.lbd` files. The plugin reads, LBD
writes: the converter hands LBD datasets; LBD writes each under a temporary name, reads it back,
and only then gives it its name, never over another file. The source file is never changed.

In LBD Viewer it is **Convert to .lbd…**, which LBD offers by itself on every file a converter
takes (by its ending): in the file's right-click menu, under the Library's selected file
(**Actions**), in Explore's note of a file opened read-only, and on the Library's status line
("1 file can be converted to .lbd (Text tables). **Show…**", a list of those files).
From a terminal or a script it is [`lbd convert`](#lbd-convert).

## The manifest part

```toml
[[contributions.converters]]
name = "my_table"
title = "My text table"
suffixes = [".mytable.txt"]
signature = { starts_with = "# my-table" }
function = "lbd_mytable.converter:convert"
```

| Key | Meaning |
|---|---|
| `suffixes` | Required: the file endings it converts (case doesn't matter; the longest that fits is the file's ending). A converter takes files, not folders. |
| `signature` | How its files are recognised without running the plugin: `starts_with` (the file's first bytes, as text) and/or `hdf5_has` (paths an HDF5 file must contain). A file whose ending fits but whose start doesn't isn't offered. |
| `probe` | Optional: a quick check `"module:function"`, `probe(path) -> bool`, run when the conversion is asked (not in scans). It has 2 s; a slower one is said as "can't convert it: its check of the file took longer than 2 s". |
| `parameters` | Its parameters (JSON Schema per name): a form in **Convert to .lbd…**, `--set NAME=VALUE` for `lbd convert`. |
| `max_source_mb` | The largest file it takes; a larger one is said, not converted. |

A converter returns one new file or several per source as it likes; LBD writes each one it hands
back.

The Library uses `suffixes` and `signature` to list the files a converter takes, without running
plugin code (the signature only when the Library reads files' details).

A file action that names the converter instead of a function (`converter = "my_table"`) is no
longer needed: LBD's own **Convert to .lbd…** is offered on the same files. Such a file action is
still read, and adds nothing twice (where LBD's is offered, it isn't listed); `lbd plugin check`
says it can be removed.

## The function

`function(path, **parameters, [ctx])` gets the source file's path (a `pathlib.Path`), its
parameters, and a [`Context`](../index.md#the-names-a-plugin-imports) when it takes one. It
returns (or yields) `lbd.Dataset`s, or `lbd.plugins.Output(dataset, name="run 12")` to suggest
the new file's name. Say when the data was made with `lbd.Dataset(title=…,
created="2026-01-02T03:04:05+00:00")` (or `d.created = …`), from the source's own record of it;
without it, LBD uses the source file's modification time and says so. A function that yields reports progress with `ctx.progress(done, total)` and
lets **Stop** end it.

```python
from pathlib import Path

import lbd
from lbd.plugins import Output, PluginError


def convert(path, ctx=None):
    rows = []
    for k, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines()):
        if not line.strip() or line.startswith("#"):
            continue
        try:
            rows.append([float(x) for x in line.split()])
        except ValueError:
            raise PluginError(f"{Path(path).name}, line {k + 1}: expected numbers") from None
    if not rows:
        raise PluginError(f"{Path(path).name} has no rows of numbers")
    d = lbd.Dataset(title="My table")
    d.add_axis("time", [r[0] for r in rows], unit="s")
    d.add_value("signal", [r[1] for r in rows], axes="time", unit="V")
    return Output(d, name=Path(path).name.split(".")[0])


Path("run 3.mytable.txt").write_text("# my-table\n0 1.5\n1 2.5\n", encoding="utf-8")
out = convert(Path("run 3.mytable.txt"))
print(out.name, out.dataset["signal"].data)
```

What a converter hands back is checked, and a dataset LBD can't take fails that file, named by the
plugin: it must be new (no id, parent id or writer of its own; LBD gives it a new id), must not
set `derived_from` itself, and must read back as `.lbd`. A dataset without `created` gets the
source file's modification time, and LBD says so.

## What LBD does

- The new file's name is the suggested name, else the source's name without its ending, plus
  `.lbd`, next to the source (or in the folder asked). A name that is taken gets ` (2)`,
  ` (3)`, …: no file is ever overwritten. While it is written its name is
  `<name>.lbd.tmp-convert-…`, which the Library never lists.
- Where it came from is written into the new file's metadata (below).
- Converted before: a source an `.lbd` in the destination folder (or one the Library has
  indexed) was converted from is said: "run 3.mytable.txt was converted before, as 'run 3.lbd'",
  or "… from an earlier version of this file (it has changed since)". It is never converted again
  silently: the dialog has **Convert it again** per file, `lbd convert` has `--again`. Again means
  new files beside the earlier ones; labels set on the earlier ones aren't carried over.
- Time: a converter has no time limit; it runs as a job (status bar → **Jobs**: progress,
  **Stop**). Stop keeps the files already written and writes nothing of the file being converted.
- Failures: one file's failure fails that file only, with the plugin's words and
  **Show in Output** for its call.

## The note of where it came from

Every converted file has `/meta/derived_from`, the layout of every file LBD writes for a plugin
([Where a file came from](../derived-from.md)), ordinary metadata that every language module
reads. For a converted file: `contribution` is `"converters/<converter name>"`, `parameters` the
parameters used (JSON text), and the source is described by `files` (its name, no folder), `ids`
(`""`: it has no LBD id), `sha256`, `size` (bytes) and `modified` (its modification time), each a
list of one. A file converted before is found from `sha256` (the same file) and `files` (an earlier
version of it).

```python
import lbd
from lbd.plugins import derived
from lbd.plugins.converting import converted_note

d = lbd.Dataset(title="Converted")
d.add_axis("x", [0.0, 1.0])
d.add_value("y", [1.0, 2.0], axes="x")
source = {"file": "run 3.mytable.txt", "size": 1234, "sha256": "0" * 64, "modified": "2026-01-02T03:04:05+00:00"}
d.meta["derived_from"] = converted_note(source, "lbd-mytable:my_table", "1.0.0", {})
d.save("converted.lbd", overwrite=True)
note = lbd.load("converted.lbd").meta["derived_from"]
print(note["contribution"], derived.sources_of(note)[0]["file"])
```

## lbd convert

```text
lbd convert FILE... [--with PLUGIN:CONVERTER] [--to FOLDER] [--set NAME=VALUE]... [--again]
                    [--plugin-dev FOLDER]...
```

Converts as **Convert to .lbd…** does, with the plugins installed in that Python (the `lbd` wheel
with its `plugins` extra, [Installing `lbd.plugins`](../index.md#installing-lbdplugins), and the
plugin's package), in that process. `--with` chooses the converter when
several take a file; `--plugin-dev` also uses a plugin project folder (while writing one). It
prints one line per file (`run 3.mytable.txt -> run 3.lbd (lbd-mytable:my_table 0.1.0)`, or
`skipped: … converted before`). Exit status 0 when every file was converted or skipped as
converted before, 1 when one couldn't be, 2 for a wrong command. With `LBD_NO_PLUGINS=1` it
converts nothing.

## In an example plugin

`examples/plugins/lbd-textdata` in LBD's repository converts a text table; its reader, its exporter (which writes the same table back) and its
other parts share the code that reads and writes the format (`table.py`). (The two parts below are
included from the example's files: they are shown on the docs site, `uv run mkdocs serve`, not in
this page's source.)

```toml
--8<-- "examples/plugins/lbd-textdata/src/lbd_textdata/lbd-plugin.toml:converter"
```

```python
--8<-- "examples/plugins/lbd-textdata/src/lbd_textdata/formats.py:convert"
```

A data file lists its values by name, not in the order a converter added them; a format whose
order matters (as the columns of a table written back) keeps it in the metadata
(`text_table_columns` there).
