"""lbd-textdata in the Library: a column with the number of rows of each file's table."""


# --8<-- [start:rows]
def rows(files, ctx=None):
    """An extractor: one dict per file, from its header only (nothing is read from the file). A
    file with one axis (a table: its rows are the axis's points) gets its row count; any other
    file has no value in the column."""
    return [{"rows": f["axes"][0]["length"]} if len(f["axes"]) == 1 else None for f in files]
# --8<-- [end:rows]
