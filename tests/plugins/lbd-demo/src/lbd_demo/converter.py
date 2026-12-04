"""The demo's converter: a text file starting with '# demo-table 1', then rows of two numbers
(a time in s and a signal in V), into a dataset LBD saves as a new .lbd file. The plugin never
writes the file itself: it hands LBD the dataset (plan 30e, 3b).

Fixed results, so tests compare exact values: the axis "time" (s) and the value "signal" (V) are
the table's columns as written; the title is "Demo table"; `created` is the time in the line
'# created <ISO time>' if the table has one (else LBD uses the file's own time, and says so); the
metadata holds the number of rows.
"""

from pathlib import Path


def read_table(path):
    """The table's rows, and its '# created' time or None (shared with the reader)."""
    import numpy as np

    from lbd.plugins import PluginError

    rows, created = [], None
    for k, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines()):
        line = line.strip()
        if line.startswith("# created "):
            created = line[len("# created "):].strip()
        if not line or line.startswith("#"):
            continue
        try:
            time, signal = (float(x) for x in line.split())
        except ValueError:
            raise PluginError(f"{Path(path).name}, line {k + 1}: expected two numbers (time and signal), "
                              f"found {line!r}") from None
        rows.append((time, signal))
    if not rows:
        raise PluginError(f"{Path(path).name} has no rows of numbers after its first line")
    return np.array(rows, dtype=float), created


def dataset(path):
    """The table as an lbd.Dataset (the converter and the reader hand it to LBD)."""
    import lbd

    table, created = read_table(path)
    d = lbd.Dataset(title="Demo table", created=created)
    d.add_axis("time", table[:, 0], unit="s", label="Time")
    d.add_value("signal", table[:, 1], axes="time", unit="V", label="Signal")
    d.meta["rows"] = int(len(table))
    return d


def convert(path, ctx=None):
    ctx.progress(0, 1, "reading the table")
    yield dataset(path)
