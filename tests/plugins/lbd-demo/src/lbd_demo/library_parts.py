"""The demo's Library parts (plan 30e, 3d): columns made by an extractor, results kept in a file
(`/plugins/lbd-demo/`), and a metadata proposal. Each gives fixed results the tests compare."""

import numpy as np

import lbd
from lbd.plugins import FileResults, MetaProposal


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


# --8<-- [start:results]
def keep_results(path, ctx=None):
    """A file action whose results LBD keeps in the file, in /plugins/lbd-demo/, once the user
    confirms (the manifest declares extra = { writes = true })."""
    header = lbd.info(path)                                # axes and metadata; no value is read
    return FileResults(
        file=path,
        results={
            "values": len(header.values),                  # a number: an attribute
            "names": list(header.values),                  # a list of texts (the names): an attribute
            "steps": np.arange(3.0),                       # an array: a dataset
            "check": {"passed": True},                     # a dict: a group
        },
        text=f"the names of its {len(header.values)} values",
    )
# --8<-- [end:results]


# --8<-- [start:proposal]
def propose_meta(path, ctx=None):
    """A file action proposing metadata: LBD shows each key old → new and writes the ticked ones."""
    header = lbd.info(path)
    return MetaProposal(
        file=path,
        changes={
            "value_count": len(header.values),
            "demo/checked": "yes",                         # a nested key: /meta/demo, entry checked
        },
        why="the number of values, counted by LBD Demo",
    )
# --8<-- [end:proposal]
