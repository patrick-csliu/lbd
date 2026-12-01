"""The demo's exporter (Figure → Export → Demo table): the figure's numbers as a CSV table, written
to the path LBD gives (a temporary name LBD renames when it is complete)."""


def export(table=None, path=None, ctx=None):
    with open(path, "w", encoding="utf-8") as out:
        for row in table or []:
            out.write(",".join(str(v) for v in row) + "\n")
