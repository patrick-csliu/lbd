"""The demo's converter: a text file starting with '# demo-table 1', then columns of numbers, into
a dataset LBD saves as a new .lbd file (the plugin never writes the file itself)."""


def convert(path=None, ctx=None):
    import numpy as np

    rows = [line.split() for line in open(path, encoding="utf-8") if line.strip() and not line.startswith("#")]
    table = np.array(rows, dtype=float)
    return {"axes": {"x": table[:, 0]}, "values": {"y": (table[:, 1], ["x"])}, "title": "Demo table"}
