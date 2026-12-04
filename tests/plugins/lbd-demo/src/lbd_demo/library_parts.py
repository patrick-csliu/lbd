"""The demo's Library parts (plan 30e, 3d): columns made by an extractor, results kept in a file
(`/plugins/lbd-demo/`), and a metadata proposal. Each gives fixed results the tests compare."""

from pathlib import Path


# --8<-- [start:extract]
def counts(files, ctx=None):
    """An extractor: one dict per file, from its header only (nothing is read from the file).
    `files` is a list of headers: each has "name", "title", "meta", "axes", "values", …"""
    out = []
    for f in files:
        words = f["title"].split()
        out.append({
            "values": len(f["values"]),                    # a number: sorted and compared as one
            "first_word": words[0] if words else None,     # a text; None: no value
        })
    return out
# --8<-- [end:extract]
