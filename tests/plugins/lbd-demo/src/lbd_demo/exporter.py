"""The demo's exporters (Figure → Export, and Explore's Save as CSV dialog). Each writes the path
LBD gives as `target` (a temporary name LBD renames once the export worked); nothing else.

- "Demo table" (`takes = "table"`): the numbers as shown, a line of column names, then one line
  per data point.
- "Demo value list" (`takes = "file"`): the data file's values, one per line, read from the file
  LBD names as `source` (read-only for a plugin)."""


# --8<-- [start:export]
def export(table, target, ctx=None):
    """`table`: {"columns": [{"name", "label", "unit"}, …], "rows": array (points × columns)}."""
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        out.write(",".join(c["name"] for c in table["columns"]) + "\n")
        for row in table["rows"]:
            out.write(",".join(f"{v:.6g}" for v in row) + "\n")
# --8<-- [end:export]


# --8<-- [start:value_list]
def value_list(source, target, ctx=None):
    """`source`: the data file's path. Its values' names and units, one per line."""
    import lbd

    header = lbd.info(source)                     # the header only: no data read
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        for name, v in header.values.items():
            out.write(f"{name} ({v.unit})\n" if v.unit else f"{name}\n")
# --8<-- [end:value_list]
