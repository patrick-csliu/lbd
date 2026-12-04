"""lbd-textdata's file parts: a converter (a text table into a new .lbd file), a reader (a text
table opened read-only in Explore) and an exporter (an .lbd file written back as a text table).
The plugin reads and hands LBD datasets; LBD writes every .lbd file, and renames the exporter's
file into place once it is written."""

from pathlib import Path

from lbd.plugins import Output

from . import table


# --8<-- [start:convert]
def convert(path, ctx=None):
    """A converter: the table as a dataset, with the table's name (without its ending) suggested
    for the new file."""
    ctx.progress(0, 1, "reading the table")
    return Output(table.dataset(table.read(path)), name=Path(path).name[: -len(".table.txt")])
# --8<-- [end:convert]


# --8<-- [start:read]
def read(path, ctx=None):
    """A reader: the same dataset, which LBD shows read-only in Explore (nothing is written)."""
    return table.dataset(table.read(path))
# --8<-- [end:read]


# --8<-- [start:export]
def export(source, target, ctx=None):
    """An exporter (`takes = "file"`): the data file `source` written as a text table at `target`.
    A table converted to .lbd and exported again is the same text."""
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        out.write(table.text(table.of_file(source)))
# --8<-- [end:export]
