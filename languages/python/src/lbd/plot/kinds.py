"""The plot types: one `Kind` each, in a registry, so a new type is one file.

`render.py` registers curve and heatmap when it is imported, then `load_types()` adds the
types with a file of their own. A file ends with `KIND = Kind(...)`, or `KIND = None` while it has
nothing to offer. This module imports nothing from `render.py`.
"""

import dataclasses
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional


def _plain_axes(fig: Any, model: Any) -> Any:
    return fig.add_subplot()


def _nothing_more(spec: Dict[str, Any]) -> List[str]:
    return []


@dataclass(frozen=True)
class Kind:
    """A plot type.

    `fits(d, value_name)`: None if it can draw that value, otherwise the reason, for the user.
    `d` may be header-only (`lbd.info`), with one axis per dimension (`render.flat`).
    `resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec)`: finishes a resolved
    spec (see `render.resolve_spec`). `prepare(d, spec, style, **kw)` gives the model, and
    `draw(fig, ax, model, d, spec, style)` draws it, on the axes from `make_axes(fig, model)`.
    `applies`: the spec keys it uses, besides those of every type. `needs(spec)`: values to read
    besides `spec["values"]`.
    """

    name: str
    title: str
    fits: Callable[[Any, str], Optional[str]]
    resolve: Callable[..., Dict[str, Any]]
    prepare: Callable[..., Any]
    draw: Callable[..., Any]
    applies: frozenset = frozenset()
    needs: Callable[[Dict[str, Any]], List[str]] = _nothing_more
    make_axes: Callable[[Any, Any], Any] = _plain_axes


KINDS: Dict[str, Kind] = {}

# A value whose data point is more than one number (format 3.0): the plot types that mean something
# for it (plan 19, 19.16): a vector's elements as curves against the sweep, as bars at one sweep
# point, or one element against another (scatter); a matrix as a matrix, as 3D bars, or each entry
# as a curve. Three or more dimensions: none (read them with lbd.load).
FOR_DATA_POINTS = {1: ("curve", "bars", "scatter"), 2: ("matrix", "bars3d", "curve")}
POINT_NAMES = {1: "a vector", 2: "a matrix"}


def data_point_reason(d: Any, name: str, kind: str) -> Optional[str]:
    """Why plot type `kind` isn't offered for value `name` because of its data point, or None."""
    v = d.values[name]
    n = len(getattr(v, "point_shape", ()) or ())
    if n == 0:
        return None
    if n not in FOR_DATA_POINTS:
        return (f"'{name}' holds data points with {n} dimensions, which can't be shown in a plot; "
                "read them with lbd.load")
    if kind in FOR_DATA_POINTS[n]:
        return None
    offered = ", ".join(KINDS[k].title if k in KINDS else k for k in FOR_DATA_POINTS[n])
    title = KINDS[kind].title if kind in KINDS else kind
    return f"{title} isn't offered for a value whose data point is {POINT_NAMES[n]} ('{name}'); it can be shown as: {offered}"


def register(kind: Kind) -> None:
    """Add a plot type; its `fits` also says no for a data point it isn't offered for."""
    if kind.name in KINDS:
        raise ValueError(f"the plot type {kind.name!r} is registered twice")
    own = kind.fits

    def fits(d: Any, name: str) -> Optional[str]:
        return data_point_reason(d, name, kind.name) or own(d, name)

    KINDS[kind.name] = dataclasses.replace(kind, fits=fits)


def load_types() -> None:
    """Add the types that have a file of their own. (Plain imports, so a packaged app has them.)"""
    from . import bars, bars3d, histogram, matrix, scatter

    for module in (matrix, bars, bars3d, histogram, scatter):
        if module.KIND is not None:
            register(module.KIND)
