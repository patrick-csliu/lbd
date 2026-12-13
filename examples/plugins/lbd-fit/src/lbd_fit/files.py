"""lbd-fit on a data file (its right-click menu, and the selected file's Actions): the fits kept in the
file's own part for this plugin (`/plugins/lbd-fit/<value>/`, written by LBD when you choose **Save in
file** in Explore's Fit tab) proposed as metadata, which the Library can search and the plugin's status
item counts. Save in file offers the same at once; this is for a file whose metadata was left out then.
The plugin never writes the file: it hands LBD what to write, and LBD asks first."""

import json
from pathlib import Path

import numpy as np

import lbd
from lbd.plugins import MetaProposal


# --8<-- [start:propose_metadata]
def propose_metadata(path, *, ctx=None):
    """A file action proposing metadata from the last fit saved in the file, as Save in file does: what it is
    of, its model, how many curves it holds and how many have no result or need a look, and its numbers (of a
    sweep: the lowest and highest). LBD shows each key old → new and
    writes only the keys the user ticks. A file without a saved fit gets a text saying so."""
    name = Path(path).name
    fits = [g for g in (lbd.plugin_data(path, "lbd-fit") or {}).values() if isinstance(g, dict) and "state" in g]
    if not fits:                           # said, not an error: nothing to propose yet
        return (f"No fit is saved in {name}, so there is no fit metadata to propose. Fit it in Explore "
                "(the Inspector's Fit tab), then Save in file.")
    last = max(fits, key=lambda g: str(g.get("written", "")))
    origin = last["from"] if isinstance(last["from"], dict) else json.loads(last["from"])
    state = np.atleast_1d(last["state"])
    along = ", ".join(a for a in (origin.get("along"), origin.get("across")) if a)
    changes = {"fit/value": origin["value"], "fit/along": along, "fit/model": last.get("model", "unknown"), "fit/curves": int(state.size),
               "fit/to_check": int((state == 1).sum()), "fit/failed": int((state == 2).sum())}
    for name in (c["name"] for c in origin.get("columns", []) if c["name"] in last):
        numbers = np.atleast_1d(np.asarray(last[name], dtype=float))
        numbers = numbers[np.isfinite(numbers)]
        if np.ndim(last[name]) == 0 and numbers.size:
            changes[f"fit/{name}"] = float(numbers[0])
        elif numbers.size:
            changes[f"fit/{name}_min"], changes[f"fit/{name}_max"] = float(numbers.min()), float(numbers.max())
    return MetaProposal(file=path, changes=changes, why=f"{last.get('label', 'the fit')}, saved {last.get('written', '')}")
# --8<-- [end:propose_metadata]
