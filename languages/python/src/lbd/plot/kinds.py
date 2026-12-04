"""The plot types: one `Kind` each, in a registry, so a new type is one file.

`render.py` registers curve and heatmap when it is imported, then `load_types()` adds the
types with a file of their own. A file ends with `KIND = Kind(...)`, or `KIND = None` while it has
nothing to offer. A type registered later (`register`, e.g. by a plugin) is a type like these:
every list of types (`render.KINDS`, Explore's, the viewer's `/api/kinds`) is read from `KINDS`
when it is used (`Names`), never copied at import. This module imports nothing from `render.py`.
"""

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple


def _plain_axes(fig: Any, model: Any) -> Any:
    return fig.add_subplot()


def _nothing_more(spec: Dict[str, Any]) -> List[str]:
    return []


def _one_panel(ax: Any, model: Any) -> List[Any]:
    return [ax]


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

    `set_by_lbd`: the view's settings this type's drawing sets itself (plan 28a §3), {path or
    group: why}, e.g. {"axes.xlim": "the cells' places"}: given, refused ("set by LBD for …"); in
    a saved view, left out with a note (`set_by_lbd_problems`). `style_set_by_lbd`: the same for
    the style's settings ("rcparams.axes.grid", "kwargs.legend.loc"): a style is for every plot
    type, so these aren't refused; the forms mark them, and the drawing says so where it
    matters (a bars legend's place). `legend(fig, ax, model, style)`:
    the type's own legend (§5 step 6), made after the calls so that a labelled call joins it;
    None: LBD's automatic legend. `after_view(fig, ax, model, spec, style)`: what the type draws
    once the view's groups and calls are on (it needs the final limits). `three_d`: its axes are
    matplotlib's Axes3D, so the view's calls are checked against Axes3D's methods.
    `panels(ax, model)`: every axes the view's `axes` group goes on (3D bars of Re and Im: two).

    `sees(d)`: the view of the dataset this type draws (None: the flat view, one axis per
    dimension): curves see a variable sweep on its real axes, scatter a vector's elements as values.
    `named_in_sees`: the values asked for are named in that view (scatter's `bloch.x`), so it is
    taken before they are checked. `in_figures`: False for a type that is computed (it counts the
    values: Histogram), which figures don't draw (Explore does).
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
    set_by_lbd: Mapping[str, str] = field(default_factory=dict)
    style_set_by_lbd: Mapping[str, str] = field(default_factory=dict)
    legend: Optional[Callable[[Any, Any, Any, Any], None]] = None
    after_view: Optional[Callable[..., None]] = None
    three_d: bool = False
    panels: Callable[[Any, Any], List[Any]] = _one_panel
    sees: Optional[Callable[[Any], Any]] = None
    named_in_sees: bool = False
    in_figures: bool = True


@dataclass(frozen=True)
class PlotOption:
    """Options on plot type `kind` declared by another part (`owner`, e.g. a plugin's id), stored in
    a view at `lbd.<kind>.plugins.<owner>`. `check(options)`: the options checked and completed
    (raise ValueError or TypeError saying what is wrong); `draw(fig, ax, model, d, spec, style,
    options)`: right after the type has drawn, before LBD's ticks and the view's groups."""

    owner: str
    kind: str
    title: str
    check: Callable[[Dict[str, Any]], Dict[str, Any]]
    draw: Callable[..., None]


PLOT_OPTIONS: Dict[Tuple[str, str], PlotOption] = {}


def register_option(option: PlotOption) -> None:
    """Add options on a registered plot type (one set per type and owner)."""
    if option.kind not in KINDS:
        raise ValueError(f"no plot type {option.kind!r} to add options to; the types: {', '.join(KINDS)}")
    if (option.kind, option.owner) in PLOT_OPTIONS:
        raise ValueError(f"options of {option.owner!r} on plot type {option.kind!r} are registered twice")
    PLOT_OPTIONS[(option.kind, option.owner)] = option


def listed_options() -> List[Dict[str, Any]]:
    """The plot options for the page: owner, title and the plot type each is for."""
    return [{"name": o.owner, "title": o.title, "kinds": [o.kind]} for o in list(PLOT_OPTIONS.values())]


def set_by_lbd_problems(kind: Kind, paths: List[str]) -> List[Tuple[str, str]]:
    """(path, message) for each of a view's `paths` that `kind` sets itself (Kind.set_by_lbd); an
    entry for a whole group ("right_axes") covers its paths."""
    out = []
    for path in paths:
        for entry, why in kind.set_by_lbd.items():
            if path == entry or path.startswith(entry + "."):
                out.append((path, f"{path} is set by LBD for {kind.title}: {why}"))
                break
    return out


KINDS: Dict[str, Kind] = {}


class Names(Sequence):
    """A list of names worked out each time it is read (`names()`), so a type registered after
    import is in it. It reads like the tuple it gives (`in`, `[0]`, `==`, its repr in messages)."""

    def __init__(self, names: Callable[[], Tuple[str, ...]]):
        self.names = names

    def __getitem__(self, i: Any) -> Any:
        return self.names()[i]

    def __len__(self) -> int:
        return len(self.names())

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def __contains__(self, name: object) -> bool:
        return name in self.names()

    def __eq__(self, other: object) -> bool:
        return tuple(self) == (tuple(other) if isinstance(other, (tuple, list, Names)) else other)

    def __hash__(self) -> int:
        return hash(tuple(self))

    def __repr__(self) -> str:
        return repr(self.names())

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
