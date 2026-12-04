"""The text-table format, read and written: shared by the converter, the reader, the exporter, the
automation and the actions.

A text table (`.table.txt`) is plain text:

    # text-table 1
    # title: Example table
    # created: 2026-01-02T03:04:05+00:00
    # columns: time[s] level[V] count
    0 1.5 3
    0.5 2.5 4

- The first line is `# text-table 1`.
- `# title:` and `# created:` (an ISO 8601 time) are optional; `# columns:` is needed: one name per
  column, each with its unit in brackets if it has one. A name is a letter, then letters, digits
  or `_`. Other lines starting with `#` are comments.
- Every other line is a row: one number per column, separated by spaces or tabs (`nan` where a
  number is missing).
- The first column is the axis; every other column is a value along it.

In the .lbd file the columns' order is kept in the metadata `text_table_columns` (a data file lists
its values by name), so the table written back has its columns in the same order.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

FIRST_LINE = "# text-table 1"
DEFAULT_TITLE = "Text table"          # the title of a table without a `# title:` line
NAME = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)(?:\[([^\]]*)\])?$")


@dataclass
class Table:
    columns: List[Tuple[str, str]]            # (name, unit), the axis first
    rows: np.ndarray                          # rows × columns, float
    title: str = DEFAULT_TITLE
    created: Optional[str] = None


def parse(text: str, name: str = "the table") -> Table:
    """A table from its text; a mistake is said with the line it is on."""
    from lbd.plugins import PluginError

    lines = text.splitlines()
    if not lines or lines[0].strip() != FIRST_LINE:
        raise PluginError(f"{name} doesn't start with {FIRST_LINE!r}: it isn't a text table")
    title, created, columns, rows = DEFAULT_TITLE, None, None, []
    for k, line in enumerate(lines[1:], start=2):
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            key, sep, rest = line[1:].partition(":")
            key, rest = key.strip(), rest.strip()
            if sep and key == "title":
                title = rest or DEFAULT_TITLE
            elif sep and key == "created":
                created = rest or None
            elif sep and key == "columns":
                columns = _columns(rest, name, k)
            continue
        if columns is None:
            raise PluginError(f"{name}, line {k}: a row before the '# columns:' line; name the columns first")
        words = line.split()
        if len(words) != len(columns):
            raise PluginError(f"{name}, line {k}: {len(words)} numbers, but {len(columns)} columns are named")
        try:
            rows.append([float(w) for w in words])
        except ValueError:
            raise PluginError(f"{name}, line {k}: expected numbers (or nan), found {line!r}") from None
    if columns is None:
        raise PluginError(f"{name} has no '# columns:' line naming its columns")
    if not rows:
        raise PluginError(f"{name} has no rows of numbers")
    return Table(columns=columns, rows=np.array(rows, dtype=float), title=title, created=created)


def _columns(text: str, name: str, k: int) -> List[Tuple[str, str]]:
    from lbd.plugins import PluginError

    out = []
    for word in text.split():
        m = NAME.match(word)
        if m is None:
            raise PluginError(f"{name}, line {k}: {word!r} isn't a column name (a letter, then letters, digits or _, "
                              "and the unit in brackets: time[s])")
        out.append((m.group(1), m.group(2) or ""))
    if len(out) < 2:
        raise PluginError(f"{name}, line {k}: name at least two columns (the axis, then a value)")
    if len({n for n, _ in out}) != len(out):
        raise PluginError(f"{name}, line {k}: each column needs its own name")
    return out


def read(path) -> Table:
    path = Path(path)
    return parse(path.read_text(encoding="utf-8"), path.name)


def number(v: float) -> str:
    """A number as the table writes it: the shortest text that reads back as the same number
    (`1.5`, `3` for 3.0, `nan`)."""
    text = repr(float(v))
    return text[:-2] if text.endswith(".0") else text


def text(table: Table) -> str:
    """The table's text, in the order `parse` reads it."""
    lines = [FIRST_LINE, f"# title: {table.title}"]
    if table.created:
        lines.append(f"# created: {table.created}")
    lines.append("# columns: " + " ".join(f"{n}[{u}]" if u else n for n, u in table.columns))
    lines += [" ".join(number(v) for v in row) for row in table.rows]
    return "\n".join(lines) + "\n"


def dataset(table: Table):
    """The table as an lbd.Dataset: the first column an axis, each other a value along it."""
    import lbd

    d = lbd.Dataset(title=table.title, created=table.created)
    (axis, axis_unit), *values = table.columns
    d.add_axis(axis, table.rows[:, 0], unit=axis_unit)
    for k, (name, unit) in enumerate(values, start=1):
        d.add_value(name, table.rows[:, k], axes=axis, unit=unit)
    d.meta["text_table_columns"] = [name for name, _ in table.columns]
    return d


def of_file(path) -> Table:
    """The table of an .lbd file that has one axis and real values along it (as a converted table)."""
    import lbd
    from lbd.plugins import PluginError

    d = lbd.load(path)
    if len(d.axes) != 1:
        raise PluginError(f"{Path(path).name} has {len(d.axes)} axes; a text table has one (its first column)")
    (axis,) = d.axes.values()
    if axis.elements:
        raise PluginError(f"{Path(path).name}: its axis {axis.name} is a list of names; a text table's first column "
                          "holds numbers")
    columns, data = [(axis.name, axis.unit)], [np.asarray(axis.data, dtype=float)]
    order = list(d.meta.get("text_table_columns") or [])               # a converted table's own order
    for v in sorted(d.values.values(), key=lambda v: order.index(v.name) if v.name in order else len(order)):
        a = np.asarray(v.data)
        if np.iscomplexobj(a) or not np.issubdtype(a.dtype, np.number):
            raise PluginError(f"{Path(path).name}: the value {v.name} isn't made of real numbers; a text table holds "
                              "real numbers only")
        columns.append((v.name, v.unit))
        data.append(a.astype(float))
    if len(columns) < 2:
        raise PluginError(f"{Path(path).name} has no values; a text table needs at least one beside its axis")
    return Table(columns=columns, rows=np.column_stack(data), title=d.title or DEFAULT_TITLE, created=d.created)
