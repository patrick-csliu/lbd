"""lbd-textdata's work on files: a background automation (each new table in a watched folder), an
action on several files (a job, one item per file) and a file action describing one table. Each
reads only the files LBD hands it; what it makes is a summary file that LBD writes."""

from pathlib import Path

from lbd.plugins import PluginError

from . import table


def _table_of(path):
    """The table of a text table or of an .lbd file with one axis."""
    return table.read(path) if str(path).lower().endswith(".table.txt") else table.of_file(path)


# --8<-- [start:check_new_table]
def check_new_table(path, ctx=None):
    """An automation: each new text table in the watched folder is read, and its size kept in a
    summary file LBD writes into the output folder chosen when the automation was turned on."""
    t = table.read(path)
    name = Path(path).name
    ctx.save_summary([{"file": path, "rows": len(t.rows), "columns": len(t.columns)}], name=f"{name} (checked)")
    return f"{name}: {len(t.rows)} rows, {len(t.columns)} columns"
# --8<-- [end:check_new_table]


# --8<-- [start:table_sizes]
def table_sizes(paths, ctx=None):
    """An action on several files: the rows and columns of each, one item per file in Jobs, and a
    summary file of them all (LBD writes it beside the first file)."""
    rows = []
    for i, path in enumerate(paths):
        ctx.progress(i, len(paths), f"file {i + 1} of {len(paths)}")
        try:
            t = _table_of(path)
        except PluginError as e:
            ctx.row(path, "skipped", str(e))
            continue
        rows.append({"file": path, "rows": len(t.rows), "columns": len(t.columns)})
        ctx.row(path, "done", f"{len(t.rows)} rows, {len(t.columns)} columns")
    if rows:
        ctx.save_summary(rows, name="Table sizes")
    return f"{len(rows)} of {len(paths)} files are tables"
# --8<-- [end:table_sizes]


# --8<-- [start:describe]
def describe(path, ctx=None):
    """A file action on text tables (and its own page's button): a line about the table."""
    t = table.read(path)
    columns = ", ".join(f"{n} ({u})" if u else n for n, u in t.columns)
    return f"{t.title}: {len(t.rows)} rows; columns {columns}"
# --8<-- [end:describe]
