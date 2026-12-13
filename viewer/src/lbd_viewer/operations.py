"""Operations on the data the Explore view shows: the Explore glue. The operations themselves
(their one list, the maths, the checks) are `lbd.plot.operations`; this module says which plot
type offers which (OFFERED), turns an Explore session's plot into a grid and back, and serves the
list to the page (`/api/operations`, `descriptors`).

They are a viewing tool: the viewer computes them from the full data and remembers the list with
the Explore view in its database, never in the file (docs/viewer/explore.md, "Operations").
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from lbd.plot.operations import (  # noqa: F401 - the operations, as the viewer's modules use them
    ALONG, CORRECTIONS, OPERATIONS, SMOOTH_METHODS, BadOps, Grid, Operation, OpError, Param, Quantity, Result,
    Shown, _principal_angle, _Turned, _turn, average, calculate, check, complex_data, derivative, fft, histogram,
    iq_grid, normalize, run, scale_0_1, shown, smooth, std, subtract_first, subtract_mean, subtract_previous, title, traces_of,
)
from lbd.plot import operations as plot_ops

# Which operations each plot type offers (16.50), by its Explore name (kinds.Interaction.name);
# the page shows exactly these. A type not listed offers none.
EVERY = list(OPERATIONS)
OFFERED: Dict[str, List[str]] = {
    "curve": EVERY,
    "heatmap": EVERY,
    "groupmap": [],                                     # a variable sweep's map
    "matrix": ["subtract_mean", "normalize", "scale_0_1"],
    "bars": ["subtract_mean", "normalize", "scale_0_1"],
    "bars3d": ["subtract_mean", "normalize", "scale_0_1"],
    # on the numbers, before they are counted
    "histogram": ["delay", "rotation", "auto_rotate", "subtract_mean", "normalize", "scale_0_1", "derivative", "smooth"],
    # on the points (16.8): rotation on the I/Q pair, the mean per axis
    "scatter": ["rotation", "auto_rotate", "subtract_mean"],
}
PLUGIN_KINDS = ("curve", "heatmap")     # where a plugin's operation runs (on the grid: plan 30, 3a)
KIND_TITLES = {"curve": "Curves", "heatmap": "Heat map", "groupmap": "a variable sweep's map", "matrix": "Matrix",
               "bars": "Bars", "bars3d": "3D bars", "histogram": "Histogram", "scatter": "Scatter"}


def descriptors() -> List[Dict[str, Any]]:
    """The one list of operations as the page reads it (`/api/operations`): each one's name,
    title, tip, group ("complex": on the complex values, first in a list; "values"), the ways it
    runs (`along`), its parameters (type, default, title, unit, range, choices) and the Explore
    plot types that offer it (`kinds`)."""
    return [{**d, "kinds": [k for k, names in OFFERED.items() if d["name"] in names]} for d in plot_ops.descriptors()]


def offered_only(kind: str, ops: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[int, str]]:
    """The operations with those this plot type doesn't offer turned off (a saved view made on
    another type), and a note for each of them by its place: "left out: Smooth (not offered on
    Bars)"."""
    offered = OFFERED.get(kind, [])
    out, left = [], {}
    for i, op in enumerate(ops):
        if op["op"] in offered or (plot_ops.is_plugin_step(op) and kind in PLUGIN_KINDS):   # a plugin's: on the grid
            out.append(op)
        else:
            out.append({**op, "on": False})
            left[i] = f"left out: {title(op['op'])} (not offered on {KIND_TITLES.get(kind, kind)})"
    return out, left


# -- from a session's plot to a grid, and back ------------------------------------------------------

def grid_of(s, chosen: Optional[set]) -> Grid:
    """The session's plot before operations (its base model), as a grid in stored units. Traces
    left out of the selection are empty (NaN), so operations across traces skip them."""
    g = plot_ops.grid_of_model(s.base_model, s.data, s.spec, s.base_kind)
    if chosen is not None:
        if s.base_kind == "heatmap":
            g.a[[j for j in range(g.a.shape[0]) if j not in chosen], :] = float("nan")
        else:
            series = s.spec.get("series")
            per = len(s.data.axes[series].data) if series else 1
            for k in range(g.a.shape[0]):
                if k % per not in chosen:
                    g.a[k] = float("nan")
    return g


def model_of(s, base: Grid, g: Grid) -> Tuple[Any, Shown]:
    """The plot model that draws grid `g` in the session's plot (lbd.plot.operations.model_of)."""
    return plot_ops.model_of(s.base_model, s.base_kind, base, g, s.style.lbd.labels.unit_format)
