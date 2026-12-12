---
search:
  boost: 0.3
---
# Readers

A reader opens another program's data file in Explore read-only, without converting it. The
plugin reads the file and hands LBD one dataset; LBD keeps its own copy of it in its own folder
and shows that. Nothing is written to the file or next to it, and nothing is saved from it: a cut
or the numbers are saved from a converted `.lbd` file (see [Converters](converters.md)).

## The manifest part

```toml
[[contributions.readers]]
name = "my_table"
title = "My text table"
suffixes = [".mytable.txt"]
signature = { starts_with = "# my-table" }
function = "lbd_mytable.reader:read"
```

| Key | Meaning |
|---|---|
| `suffixes` | The file endings it reads (case doesn't matter). |
| `signature` | How its files are recognised without running the plugin: `starts_with` and/or `hdf5_has`, as for [converters](converters.md#the-manifest-part). A file whose ending fits but whose start doesn't is not opened. |

A file a reader of a plugin that is on takes has **Open in Explore** in its right-click menu
where the file is listed: in a plugin page's Files view when its `file_kinds` names the ending
(`file_kinds = ["lbd", ".mytable.txt"]`).

## The function

`function(path, [ctx])` gets the file's path (a `pathlib.Path`) and returns one `lbd.Dataset`,
new (no id or writer of its own), as a converter's. A converter and a reader of the same format
usually share their reading code:

```python
from pathlib import Path

import lbd


def read(path, ctx=None):
    rows = [line.split() for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
    d = lbd.Dataset(title="My table")
    d.add_axis("time", [float(r[0]) for r in rows], unit="s")
    d.add_value("signal", [float(r[1]) for r in rows], axes="time", unit="V")
    return d


Path("run 3.mytable.txt").write_text("# my-table\n0 1.5\n1 2.5\n", encoding="utf-8")
print(read(Path("run 3.mytable.txt"))["signal"].data)
```

## What LBD does

- It runs the reader in the plugin's process, with 60 s; a failure is said as the plugin's, with
  **Show in Output**.
- It keeps the dataset as an `.lbd` file in LBD's own folder (the 20 newest are kept), by the
  file's version: the file is read again when it changes.
- The file opens in Explore, whichever way it is opened; Figure draws `.lbd` files only.
- Explore says in the file's head that it is shown read-only and through which plugin, and refuses to save a
  cut or the numbers from it ("convert it to .lbd first").
- The Library doesn't list such a file as data; its index holds only `.lbd` files.

`examples/plugins/lbd-textdata` in LBD's repository has a reader beside its converter, sharing their reading code (`formats.py`, `read`).
