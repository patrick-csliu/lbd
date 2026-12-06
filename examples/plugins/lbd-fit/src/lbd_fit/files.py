"""lbd-fit on a data file (its right-click menu, and the selected file's actions box): the fit kept
in the file's own part for this plugin (`/plugins/lbd-fit/`, written by LBD after you confirm
Explore's Keep in file…) proposed as metadata, which the Library can search and the plugin's status
item counts. The plugin never writes the file: it hands LBD what to write, and LBD asks first."""

from pathlib import Path

import numpy as np

import lbd
from lbd.plugins import MetaProposal

from .models import MODELS, model

#: What Keep in file keeps beside the fit's parameters: the values on the data's points.
VALUES = ("fit", "residuals")


def model_title(parameters: dict) -> str:
    """The fit's model as its form chose it: a built-in model's title, or your script's file name
    (the form gives a script by its path)."""
    name = parameters.get("model", "")
    if not name:
        return "unknown"
    return model(name).title if name in MODELS else Path(name).stem


def _numbers(v) -> bool:
    """A parameter kept in the part: an array of numbers, or a single number (a fit of one curve
    or of a map keeps each parameter as one number, which `lbd.plugin_data` reads as a number)."""
    if isinstance(v, np.ndarray):
        return v.dtype.kind in "iuf"
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool)


def parameters_kept(part: dict) -> dict:
    """The fit's parameters in a kept part: its numbers but the values and the errors."""
    return {k: np.asarray(v, dtype=float) for k, v in part.items()
            if _numbers(v) and k not in VALUES and not k.endswith("_error")}


# --8<-- [start:propose_metadata]
def propose_metadata(path, *, ctx=None):
    """A file action proposing metadata from the fit kept in the file: its model, how many curves
    it fitted and how many of them failed (every parameter missing there). LBD shows each key
    old → new and writes only the keys the user ticks. A file without a kept fit gets a text
    saying so."""
    name = Path(path).name
    part = lbd.plugin_data(path, "lbd-fit")
    if part is None:                       # said, not an error: nothing to propose yet
        return (f"No fit is kept in {name}, so there is no fit metadata to propose. Fit it in "
                "Explore (Processing → Analysis → Fit a curve), then Keep in file….")
    found = parameters_kept(part)
    if not found:
        return f"The part lbd-fit keeps in {name} holds no fit's parameters; fit it again and keep the new results."
    stacked = np.stack([np.atleast_1d(v) for v in found.values()])
    failed = np.all(np.isnan(stacked), axis=0)
    changes = {"fit/model": model_title((part.get("from") or {}).get("parameters") or {}),
               "fit/curves": int(failed.size), "fit/failed": int(failed.sum())}
    return MetaProposal(file=path, changes=changes,
                        why=f"the fit kept in this file by lbd-fit {part.get('version', '')} ({part.get('written', '')})")
# --8<-- [end:propose_metadata]
