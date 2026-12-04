"""lbd-peaks on a data file (its right-click menu, and the selected file's actions box): the peaks
of the file's first value, kept in the file's own part for plugins (`/plugins/lbd-peaks/`), or
proposed as metadata. The plugin never writes the file: it hands LBD what to write, and LBD asks
the user first."""

import numpy as np

import lbd
from lbd.plugins import FileResults, MetaProposal, PluginError

from . import finding


def peaks_of_file(path, *, prominence: float = 0.1):
    """Every peak of the file's first value with numbers along an axis, along its last axis, trace by
    trace (complex values: their magnitude). A single number (a value without axes) has no peaks
    and is passed over. Returns (value name, axis name, x unit, value unit, rows), each row (trace
    index, Peak)."""
    d = lbd.load(path)
    name = next((n for n, v in d.values.items()
                 if v.axes and np.issubdtype(np.asarray(v.data).dtype, np.number)), None)
    if name is None:
        raise PluginError(f"{d.title or 'this file'} has no value of numbers along an axis to search for peaks "
                          "(single numbers have none)")
    v = d.values[name]
    data = np.asarray(v.data)
    if np.iscomplexobj(data):
        data = np.abs(data)
    along = v.axes[-1]
    axis = d.axes[along]
    x = np.arange(len(axis.data), dtype=float) if axis.elements else np.asarray(axis.data, dtype=float)
    rows = []
    for t, trace in enumerate(data.reshape(-1, data.shape[-1])):
        rows += [(t, p) for p in finding.find(x, trace, prominence=prominence)]
    return name, along, ("" if axis.elements else axis.unit), v.unit, rows


# --8<-- [start:keep_peaks]
def keep_peaks(path, *, prominence: float = 0.1, ctx=None):
    """A file action whose results LBD keeps in the file, in /plugins/lbd-peaks/, once the user
    confirms (the manifest declares extra = { writes = true })."""
    name, along, x_unit, unit, rows = peaks_of_file(path, prominence=prominence)
    if not rows:
        raise PluginError(f"no peaks in {name} with a prominence of at least {prominence:g} of its span; "
                          "nothing to keep. Try a smaller prominence.")
    return FileResults(
        file=path,
        results={
            "value": name,                                               # texts and numbers: attributes
            "along": along,
            "prominence": prominence,
            "trace": np.array([t for t, _ in rows], dtype=np.int64),      # arrays: datasets
            "position": np.array([p.position for _, p in rows]),
            "height": np.array([p.height for _, p in rows]),
            "width": np.array([p.width for _, p in rows]),
            "units": {"position": x_unit, "height": unit, "width": x_unit},   # a dict: a group
        },
        text=f"{len(rows)} peaks of {name} along {along}",
    )
# --8<-- [end:keep_peaks]


# --8<-- [start:propose_metadata]
def propose_metadata(path, *, prominence: float = 0.1, ctx=None):
    """A file action proposing metadata: how many peaks the first value has, and where the highest
    is. LBD shows each key old → new and writes only the keys the user ticks."""
    name, along, x_unit, unit, rows = peaks_of_file(path, prominence=prominence)
    changes = {"peaks/count": len(rows), "peaks/value": name}
    if rows:
        top = max((p for _, p in rows), key=lambda p: p.height)
        changes["peaks/highest_at"] = top.position
        changes["peaks/highest_at_unit"] = x_unit
    return MetaProposal(file=path, changes=changes,
                        why=f"peaks of {name} along {along}, found by lbd-peaks (prominence {prominence:g})")
# --8<-- [end:propose_metadata]
