"""lbd-fit on a data file (its right-click menu, and the selected file's actions box): the fit kept
in the file's own part for this plugin (`/plugins/lbd-fit/`, written by LBD after you confirm
Explore's Keep in file…) proposed as metadata, which the Library can search and the plugin's status
item counts. The plugin never writes the file: it hands LBD what to write, and LBD asks first."""

from pathlib import Path

import numpy as np

import lbd
from lbd.plugins import MetaProposal, PluginError

from .models import MODELS, model


def model_title(name: str) -> str:
    """The title of a built-in model by its name; a user's script's model by its name as kept."""
    return model(name).title if name in MODELS else str(name)


# --8<-- [start:propose_metadata]
def propose_metadata(path, *, ctx=None):
    """A file action proposing metadata from the fit kept in the file: its model, how many curves
    were fitted, how many failed, and the lowest R². LBD shows each key old → new and writes only
    the keys the user ticks. A file without a kept fit gets a text saying so."""
    part = lbd.plugin_data(path, "lbd-fit")
    if part is None:                       # said, not an error: nothing to propose yet
        return (f"No fit is kept in {Path(path).name}, so there is no fit metadata to propose. Fit it in "
                "Explore (Processing → Analysis), then keep the results in the file.")
    if "r_squared" not in part:
        raise PluginError(f"the results lbd-fit keeps in {Path(path).name} hold no goodness of fit (r_squared); "
                          "fit it again in Explore and keep the new results in the file")
    r2 = np.atleast_1d(np.asarray(part["r_squared"], dtype=float))
    fitted = np.isfinite(r2)
    name = (part.get("from") or {}).get("parameters", {}).get("model", "")
    changes = {"fit/model": model_title(name) if name else "unknown",
               "fit/curves": int(r2.size), "fit/failed": int(r2.size - fitted.sum())}
    if fitted.any():
        changes["fit/lowest_r_squared"] = round(float(r2[fitted].min()), 6)
    return MetaProposal(file=path, changes=changes,
                        why=f"the fit kept in this file by lbd-fit {part.get('version', '')} ({part.get('written', '')})")
# --8<-- [end:propose_metadata]
