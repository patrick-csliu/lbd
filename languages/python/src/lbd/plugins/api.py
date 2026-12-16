"""The names a plugin imports: `from lbd.plugins import Grid, Context, PluginError, ...`.

A plugin uses only these (and the public names of `lbd` and `lbd.plot`); never `lbd_viewer` or a
name starting with `_`. They are the plugin API `lbd_plugin_api = 1`: kept working for at least 12
months and one major LBD release after a new API number appears.

- Data handed to a plugin: `Grid` (traces × points, as Explore shows them) with its `Quantity`s.
- What a plugin hands back: `Analysis` (an analysis's results: `Number`s, `Curve`s, `Mark`s and
  notes), a `Grid` (an operation's), `Output` (a converter's new file), `FileResults` (results to
  keep in a file) and `MetaProposal` (changes to a file's metadata). LBD draws and writes them, the
  last two after the user confirms; a plugin never writes a measurement file. `Count`: a counting
  rule a status item's function hands back (a title and a Library search LBD counts).
  `OpenWindow`: a command or file action asks LBD to open one of the plugin's window pages.
- `Context`: what a call gets besides its data: the plugin's settings (read-only), a temporary
  and a cache folder, progress and Stop, warnings.
- `PluginError`: a failure the user should read ("fewer than 3 points in the fit range"); any
  other exception is a fault in the plugin and is reported as one. `PluginWarning`: a warning
  shown with the plugin's name. `Cancelled`: raised by `Context.progress` after **Stop**.
- `log`: the plugin's own lines in its log (Trace, Debug, Info, Warning, Error).

Importing this module imports nothing heavy (no matplotlib, no plugin): it is the first thing a
plugin's worker loads.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

from lbd.io import A_PLUGIN

import numpy as np

TRACE = 5                                   # below Debug, as VS Code's Trace
logging.addLevelName(TRACE, "TRACE")


class PluginError(Exception):
    """A failure for the user to read, raised by a plugin: its text is shown as it is, with the
    plugin's name and version. Write what happened and what to do ("fewer than 3 points in the fit
    range; widen the range"). Any other exception is reported as a fault in the plugin."""

    cause = A_PLUGIN


class PluginWarning(UserWarning):
    """A warning from a plugin, shown with the plugin's name (`Context.warn` raises none: it
    records one). Library warnings during a call are recorded the same way."""

    cause = A_PLUGIN


class PluginNote(PluginWarning):
    """A plain note about one drawing addition, not a warning about the figure: the Figure page
    shows it in that drawing's own box, e.g. "made along y: drawn when y is the horizontal axis".
    Raised with `warnings.warn(text, PluginNote)` while drawing. Elsewhere (an export, an older
    LBD) it is shown as a PluginWarning, which it is too."""


class Cancelled(BaseException):
    """Raised by `Context.progress` and `Context.check_cancel` after the user pressed **Stop**.
    Let it pass: it is a BaseException (as KeyboardInterrupt), so `except Exception` in a plugin
    doesn't stop it by mistake. LBD ends the plugin's process if the call goes on for 5 s more."""


@dataclass(frozen=True)
class Quantity:
    """What a number is: its label and unit (stored units, no prefix: "Hz", not "GHz")."""
    label: str
    unit: str = ""


@dataclass(frozen=True)
class Grid:
    """Data as Explore shows it: traces × points.

    - `a`: the values, shape (traces, points); float, or complex if the contribution asks for it.
    - `x`: the points' coordinate, shape (points,).
    - `t`: the traces' coordinate (a series axis, a map's y), shape (traces,), or None.
    - `value`, `xq`, `tq`: what `a`, `x` and `t` are (`tq` None without `t`).
    - `labels`: one per trace.
    - `kind`: the plot type it comes from ("curve", "heatmap", ...).
    - `form`: for complex values, the value form Explore shows ("abs", "db", "phase", …: the
      names of `lbd.plot.value_forms`); None for real values. A contribution with
      `input = "complex"` gets the complex numbers in `a` and can make what is shown with
      `lbd.plot.value_forms.apply(a, label, unit, form)`.
    - `at`: for an analysis, where these data are on the value's other axes, {axis name: its number
      there} in stored units: the trace's own place (with `per_trace`) and the sliders'. Only axes
      of numbers; empty for an operation.

    A plugin always works along `x`: for work across traces LBD turns the grid before and after
    the call.
    """
    a: np.ndarray
    x: np.ndarray
    value: Quantity
    xq: Quantity
    t: Optional[np.ndarray] = None
    tq: Optional[Quantity] = None
    labels: Tuple[str, ...] = ()
    kind: str = "curve"
    form: Optional[str] = None
    at: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self):
        a, x = np.asarray(self.a), np.asarray(self.x)
        if a.ndim != 2:
            raise ValueError(f"Grid.a should have 2 dimensions (traces, points), not {a.ndim}")
        if x.shape != (a.shape[1],):
            raise ValueError(f"Grid.x should have one number per point ({a.shape[1]}), not shape {x.shape}")
        if self.t is not None and np.shape(self.t) != (a.shape[0],):
            raise ValueError(f"Grid.t should have one number per trace ({a.shape[0]}), not shape {np.shape(self.t)}")
        if self.labels and len(self.labels) != a.shape[0]:
            raise ValueError(f"Grid.labels should have one label per trace ({a.shape[0]}), not {len(self.labels)}")
        object.__setattr__(self, "a", a)
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "labels", tuple(self.labels))

    @property
    def traces(self) -> int:
        """How many traces (rows of `a`)."""
        return int(self.a.shape[0])

    def with_values(self, a, label: Optional[str] = None, unit: Optional[str] = None) -> "Grid":
        """The same grid with new values (same shape), and optionally a new label or unit."""
        a = np.asarray(a)
        if a.shape != self.a.shape:
            raise ValueError(f"with_values: new values should have the shape {self.a.shape}, not {a.shape}")
        q = Quantity(self.value.label if label is None else label, self.value.unit if unit is None else unit)
        return replace(self, a=a, value=q)

    def with_x(self, x, quantity: Quantity) -> "Grid":
        """The same grid with a new x coordinate (one number per point) and what it is."""
        return replace(self, x=np.asarray(x), xq=quantity)


@dataclass(frozen=True)
class PlotData:
    """What a plugin's drawing part gets (a plot type, a drawing addition, a plot option): each value
    the view draws, as a `Grid` by value name, in the view's order, with the view's choices applied
    (the slider positions, the chosen curves). `kind` is the plot type drawn.

    The numbers are the file's (stored units). A plot type that takes complex values (`values.complex`
    "allowed" or "required") gets them as stored; every other part gets the numbers shown (the view's
    complex form applied). A value drawn against another value (a variable sweep's x) has the first
    trace's x as `Grid.x`.

    `kept`: what the plugin keeps in the file drawn (its own part, as `lbd.plugin_data` gives it; read
    when first looked at), empty where there is none (a style's sample, a dataset never saved).
    `along`: the file's axis the points lie on, and `places`: for each value, one `{axis: position}` per
    trace, its place on each of the value's other axes in the file's order. So numbers kept over those
    axes are looked up as `numbers[tuple(place.values())]`, whatever sliders and curves are shown.
    `across`: the file's axis the traces lie along (a map's vertical one), or None;
    `x`: what is horizontal (`along`, or a value drawn against another); `right`: the values on the
    right-hand axis (`ax` is the left one). `changed(key)`: True when the data the results in `kept[key]` were
    made from (their `from` names the value and has its checksum), or an axis of it, isn't that any more.
    `axes`: {axis name: its data} of the values' axes, the first value's first, in its order.
    `whole`: on a scatter plot, the axes every point of which is drawn (its `places` hold the others, the
    sliders), and `color` the one that gives the colours, if an axis does."""
    values: Mapping[str, Grid]
    kind: str = "curve"
    kept: Mapping[str, Any] = field(default_factory=dict)
    along: Optional[str] = None
    places: Mapping[str, Tuple[Mapping[str, int], ...]] = field(default_factory=dict)
    across: Optional[str] = None
    x: Optional[str] = None
    right: Tuple[str, ...] = ()
    changed: Callable[[str], bool] = lambda name: False
    axes: Mapping[str, np.ndarray] = field(default_factory=dict)
    whole: Tuple[str, ...] = ()
    color: Optional[str] = None

    @property
    def first(self) -> Grid:
        """The first value's grid."""
        return next(iter(self.values.values()))


@dataclass(frozen=True)
class Number:
    """One number of an analysis's results: its `name` (declared in the manifest, or, with
    `results = "from_function"`, chosen by the function), its value, optionally its error (one
    standard deviation), its unit (stored units) and `fixed`: True for a number the analysis was
    given rather than worked out (a fit parameter held fixed; the table marks it). NaN is allowed,
    with a note saying why. `on = "x"`: it is a place on the data's horizontal axis (a peak's
    centre), so LBD draws it over a map of the data. `title`: what LBD calls it ("R²"); empty: its
    name. `derived`: True for a number worked out from the others (a quality factor from a width): it
    can't be held or limited, and the curve is drawn without it."""
    name: str
    value: float
    error: Optional[float] = None
    unit: str = ""
    fixed: bool = False
    on: Optional[str] = None
    title: str = ""
    derived: bool = False


@dataclass(frozen=True)
class Curve:
    """A curve LBD draws over the data (e.g. a fit), in the data's stored units: x and y of equal
    length."""
    x: np.ndarray
    y: np.ndarray
    label: str = ""

    def __post_init__(self):
        x, y = np.asarray(self.x), np.asarray(self.y)
        if x.ndim != 1 or x.shape != y.shape:
            raise ValueError(f"Curve: x and y should be lists of equal length, not shapes {x.shape} and {y.shape}")
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)


@dataclass(frozen=True)
class Mark:
    """A mark LBD draws over the data: a vertical line (only `x`), a horizontal line (only `y`) or
    a point (both)."""
    x: Optional[float] = None
    y: Optional[float] = None
    label: str = ""

    def __post_init__(self):
        if self.x is None and self.y is None:
            raise ValueError("Mark: give x, y or both")


@dataclass(frozen=True)
class Analysis:
    """What an analysis returns: its `numbers` (each a declared result, with its error), `curves`
    and `marks` LBD draws over the data, `values` and `notes` (a few words each: "the width is less
    than two points: poorly resolved"). A per-trace analysis returns one for its trace.

    `values`: {name: numbers} for each value the manifest declares (`values = [...]`): numbers the
    analysis worked out on the data's own points (a model computed there, the residuals), one per
    point of the grid it was given: shape `(points,)` for a per-trace analysis, else the grid's
    `(traces, points)`. NaN where it has none. LBD places them on the file's axes, so Explore shows
    each as its own panel (and one with `over_data = true` dashed over the data), plots each result
    over the swept axes, and **Keep in file** keeps them all in the file's part for the plugin.

    `summary`: a few `Number`s about the answer as a whole (how well a model fits, e.g. R² and
    reduced χ²), shown below the results table. Each has a name (lowercase, as result names);
    its error, unit and `fixed` are optional.

    With `results = "from_function"` in the manifest, `numbers` names the results itself: LBD makes
    the table from the first answer, and every later answer of the run (another trace, another
    slider position) names the same results in the same units.

    `about`: {word: text}, what made the numbers, for people: {"model": "Lorentzian", "formula":
    "offset + amplitude / (1 + …)"}. An analysis with a `tab` shows it and LBD keeps it with the
    results; its first text names them ("Fit of S21: Lorentzian").

    `doubts`: why this answer should be looked at before it is used, in a few words each ("the
    centre is outside the data"); empty for a good one. LBD marks such a curve."""
    numbers: Sequence[Number] = ()
    curves: Sequence[Curve] = ()
    marks: Sequence[Mark] = ()
    notes: Sequence[str] = ()
    values: Mapping[str, Any] = field(default_factory=dict)
    summary: Sequence[Number] = ()
    about: Mapping[str, str] = field(default_factory=dict)
    doubts: Sequence[str] = ()


@dataclass(frozen=True)
class Described:
    """What an analysis with a tab needs for the settings chosen now (its `describe` function): a model the
    user wrote has settings of its own, or is of complex numbers.

    - `fields`: {name: JSON Schema}, further fields of its form. What is set there reaches the analysis in
      its parameter of the kind `"described"`, {name: value}.
    - `input`: `"shown"`, the numbers as shown, or `"complex"`, the complex values as stored. Its curves
      are complex then, and LBD draws them in whatever form the plot shows.
    - `at`: True when its `curve` takes `at`, {axis name: one number per curve}, where each curve is on the
      value's other axes."""
    fields: Mapping[str, Any] = field(default_factory=dict)
    input: str = "shown"
    at: bool = False


@dataclass(frozen=True)
class Output:
    """A converter's new file: an `lbd.Dataset` LBD saves, with a suggested name ("run 12")."""
    dataset: Any
    name: Optional[str] = None


@dataclass(frozen=True)
class FileResults:
    """Results to keep in a data file, in its part `/plugins/<plugin-id>/` (spec §1.10): returned
    by a call that was given the file (a file action, an action on selected files). LBD shows what
    will be written; only after the user confirms does it write them, replacing the plugin's
    earlier results in that file. The file's data, metadata, labels and saved views stay as they are.

    - `file`: the path of the file (one the call was given).
    - `results`: {name: value}: a number, a text, a list of numbers or of texts (kept as
      attributes, as metadata is), a numpy array (a dataset), a `DataValue` (numbers over the
      file's axes, plotted like its values; at the top or in a group directly below it), or a dict of the same (a group).
    - `text`: a few words saying what they are ("3 peaks found"), shown when asking.

    The plugin's manifest must declare `extra = { writes = true }`."""
    file: str
    results: Mapping[str, Any]
    text: str = ""


@dataclass(frozen=True)
class DataValue:
    """A result kept in a data file as data: numbers over the file's own axes, in
    `FileResults.results`. LBD writes it as a value of the file format (spec §1.3: a dataset with
    `axes`, `unit` and `label`) in the plugin's part, so every page of LBD and `lbd.plot` plot it
    like the file's own values, named `<plugin-id>/<name>`: a parameter over the swept axes as a
    curve or a map, a computed curve over the data. Other programs read it with the plugin-data
    function, as every result.

    - `data`: one number per point of `axes` (shape: their lengths, in that order); a single
      number with `axes` empty.
    - `axes`: names of the file's fixed axes (not an axis group's), outer to inner.
    - `unit`, `label`: as a value's (stored units: "Hz", not "GHz").
    - `error_of`: the name of the result beside it whose errors these are: drawn as its error bars,
      not listed as a value of its own.
    - `role`: `"summary"` (how good the results are) or `"state"` (how each point ended: 0 good, 1 to
      look at, 2 no result); empty: a result."""
    data: Any
    axes: Sequence[str] = ()
    unit: str = ""
    label: str = ""
    error_of: str = ""
    role: str = ""

    def __post_init__(self):
        a = np.asarray(self.data)
        axes = (self.axes,) if isinstance(self.axes, str) else tuple(self.axes)
        if a.dtype.kind not in "biufc":
            raise ValueError(f"DataValue: the data should be numbers, not {a.dtype}")
        if a.ndim != len(axes):
            raise ValueError(f"DataValue: {a.ndim} dimension(s) of data for {len(axes)} axes ({', '.join(axes) or 'none'})")
        if not all(isinstance(n, str) and n for n in axes) or len(set(axes)) != len(axes):
            raise ValueError(f"DataValue: the axes should be the names of the file's axes, each once, not {list(axes)}")
        object.__setattr__(self, "data", a)
        object.__setattr__(self, "axes", axes)


@dataclass(frozen=True)
class MetaProposal:
    """Changes to a data file's metadata (`/meta`) that the plugin proposes: returned by a call
    that was given the file. LBD shows each key old → new with a tick box; only the keys the user
    ticks are written, by LBD. A file changed since the call is refused, with the reason.

    - `file`: the path of the file (one the call was given).
    - `changes`: {key: new value}; a nested key is written with `/` (`"run/temperature"`). A value is
      a number, a text, a boolean or a list of numbers or of texts, as metadata holds.
    - `why`: a few words saying why, shown when asking."""
    file: str
    changes: Mapping[str, Any]
    why: str = ""


@dataclass(frozen=True)
class OpenWindow:
    """Open one of the plugin's own window pages (`opens = "window"`): returned by a command or a
    file action, alone or in a list with other values. LBD opens the window when the call has
    answered.

    - `page`: the name of one of this plugin's pages with `opens = "window"`.
    - `key`: what this copy is for (an image's name, a value's name): opening the same page for the
      same key again brings that copy to the front instead of opening another. Without a key, each
      opening is a new copy. The page's `copies` limits how many are open at once.
    - `title`: the copy's own words in its title bar ("Values · A"), at most 60 characters.

    The window's screen gets the key, the title and the file through `lbd.context()`.

        def show_values(ctx, path):
            return [OpenWindow("values", key=name, title=name) for name in ("A", "B")]
    """
    page: str
    key: Optional[str] = None
    title: str = ""

    def __post_init__(self):
        if not isinstance(self.page, str) or not self.page:
            raise ValueError(f"OpenWindow: page should be the name of one of the plugin's window pages, not {self.page!r}")
        if self.key is not None and (not isinstance(self.key, str) or len(self.key) > 200):
            raise ValueError(f"OpenWindow: key should be a text of at most 200 characters (or None), not {self.key!r}")
        if not isinstance(self.title, str) or len(self.title) > 60:
            raise ValueError(f"OpenWindow: title should be a text of at most 60 characters, not {self.title!r}")


@dataclass(frozen=True)
class Count:
    """A counting rule, in the answer of a status item's function (beside its text rows, plain
    `(name, value)` pairs): a `title` and a Library `search`, written as in the Library's search
    box. LBD runs the search over the whole Library, shows the number of files it finds beside
    the title in the item's box, and keeps it current as files change; a click opens the Library
    with that search. The plugin never sees the files. For rules that depend on the plugin's
    settings; fixed rules are written in the manifest (`[[contributions.status_items.counts]]`).
    A plugin has at most 20 rules in all.

        def checking(ctx):
            limit = ctx.settings.get("limit", 10)
            return [Count(f"More than {limit} points", f"points:>{limit}"), ("Limit", limit)]
    """
    title: str
    search: str

    def __post_init__(self):
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title) > 60:
            raise ValueError(f"Count: the title should be a few words (1 to 60 characters), not {self.title!r}")
        if not isinstance(self.search, str) or not self.search.strip() or len(self.search) > 200:
            raise ValueError(f"Count: the search should be a Library search (1 to 200 characters), not {self.search!r}")


class Context:
    """What a call gets besides its data. LBD makes it; a plugin only reads it and calls its methods.

    - `settings`: the plugin's settings (read-only; empty for operations and analyses: anything
      that changes a result is a parameter, so it is recorded with the result).
    - `temp_dir`: an empty folder for this call, deleted after it. `cache_dir`: kept between calls.
    - `lbd_version`, `plugin_id`, `plugin_version`.
    - `rng` and `seed`: random numbers that can be made again (`random = true` in the manifest).
    """

    def __init__(self, *, plugin_id: str, plugin_version: str, lbd_version: str,
                 settings: Optional[Mapping[str, Any]] = None, temp_dir: Optional[Path] = None,
                 cache_dir: Optional[Path] = None,
                 on_progress: Optional[Callable[[float, float, str], None]] = None,
                 on_warn: Optional[Callable[[str], None]] = None,
                 cancelled: Optional[Callable[[], bool]] = None,
                 on_row: Optional[Callable[[str, str, str], None]] = None,
                 on_summary: Optional[Callable[[list, str], None]] = None,
                 seed: Optional[int] = None):
        self.plugin_id = plugin_id
        self.plugin_version = plugin_version
        self.lbd_version = lbd_version
        self.settings: Mapping[str, Any] = MappingProxyType(dict(settings or {}))
        self.temp_dir = Path(temp_dir) if temp_dir is not None else None
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._on_progress = on_progress
        self._on_warn = on_warn
        self._cancelled = cancelled
        self._on_row = on_row
        self._on_summary = on_summary
        self.seed: Optional[int] = seed
        self._rng: Any = None

    @property
    def rng(self) -> "np.random.Generator":
        """A random generator (`numpy.random.Generator`) seeded with `ctx.seed`, for a contribution
        that declares `random = true`. LBD chooses the seed (or takes the one asked for) and records
        it with the results, so the same data, parameters and seed give the same numbers again.
        Use it instead of `numpy.random` and `random`, whose numbers can't be made again."""
        if self.seed is None:
            raise RuntimeError(f"{self.plugin_id}: ctx.rng is only given to a contribution that declares "
                               f"random = true in its manifest (LBD then records the seed with its results)")
        if self._rng is None:
            self._rng = np.random.default_rng(self.seed)
        return self._rng

    def row(self, item: str, status: str = "done", text: str = "") -> None:
        """Long work on several items (the selected files, say): how one item ended, shown in the
        status bar's **Jobs** as that item's result. `item`: a file's path as LBD gave it (or a
        name of the plugin's own: then it is added to the job's items); `status`: "done",
        "skipped" or "failed"; `text`: a few words (what it found, why it was skipped or failed).
        Raises `Cancelled` after **Stop**. Outside LBD's viewer (a script, a test) it does
        nothing."""
        if status not in ("done", "skipped", "failed"):
            raise ValueError(f"ctx.row: status should be 'done', 'skipped' or 'failed', not {status!r}")
        self.check_cancel()
        if self._on_row is not None:
            self._on_row(str(item), status, str(text))

    def save_summary(self, rows: Any, name: str = "summary") -> None:
        """Ask LBD to write a summary `.lbd` file once the call has worked: one row per file, e.g.
        `[{"file": path, "width": 0.52, "height": (3.1, 0.2)}, …]`. `file` is one of the files the
        call was given; every other key is a number, a (value, error) pair, a `Number` (with its
        unit) or None (not known for that file). Each key becomes a value over an axis `file`
        whose elements are the files' names. LBD writes the new file, `<name>.lbd`, never over
        another file: beside the first row's file, or, for an automation, into the folder chosen
        for its output. For commands, file actions, actions on selected files and automations."""
        rows = _summary_rows(rows)
        if not isinstance(name, str) or not name.strip() or any(c in name for c in r'\/:*?"<>|'):
            raise ValueError(f"ctx.save_summary: name should be a file name without folder or ending, not {name!r}")
        if self._on_summary is None:
            raise RuntimeError(f"{self.plugin_id}: ctx.save_summary is only for commands, file actions, actions on "
                               f"selected files and automations")
        self._on_summary(rows, name.strip())

    def check_cancel(self) -> None:
        """Raise `Cancelled` if the user pressed **Stop**. Call it now and then in long work."""
        if self._cancelled is not None and self._cancelled():
            raise Cancelled(f"{self.plugin_id}: stopped")

    def progress(self, done: float, total: float = 1.0, text: str = "") -> None:
        """Say how far the work is (`done` of `total`, and a few words); raises `Cancelled` after
        **Stop**. Long work (converters, exporters, actions) reports at least every 30 s."""
        self.check_cancel()
        if self._on_progress is not None:
            self._on_progress(float(done), float(total), str(text))

    def warn(self, text: str) -> None:
        """Record a warning shown with the plugin's name (in a per-trace analysis: in that row).
        The call goes on."""
        if self._on_warn is not None:
            self._on_warn(str(text))
        else:
            import warnings

            warnings.warn(f"{self.plugin_id} {self.plugin_version}: {text}", PluginWarning, stacklevel=2)


def _summary_rows(rows: Any) -> list:
    """A summary's rows (`Context.save_summary`), checked: a list of dicts, each with `file` (text)
    and numbers, (value, error) pairs, `Number`s or None. Raises ValueError saying which row and
    key is wrong."""
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("ctx.save_summary: rows should be a non-empty list of dicts, one per file")
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("file"), str):
            raise ValueError(f"ctx.save_summary: row {i + 1} should be a dict with 'file' (the file's path)")
        for key, v in row.items():
            if key == "file":
                continue
            if not isinstance(key, str) or not key or key.startswith(("_", "$")):
                raise ValueError(f"ctx.save_summary: row {i + 1}: {key!r} isn't a name for a value")
            pair = isinstance(v, (tuple, list)) and len(v) == 2 and all(_number(x) or x is None for x in v)
            if not (v is None or _number(v) or pair or isinstance(v, Number)):
                raise ValueError(f"ctx.save_summary: row {i + 1}, {key!r}: give a number, a (value, error) pair, "
                                 f"a Number or None, not {type(v).__name__}")
        out.append(dict(row))
    return out


def _number(v: Any) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool)


class PluginLog:
    """The plugin's own lines in its log: `log.info("fitted 12 rows")`. Levels Trace, Debug, Info,
    Warning, Error; Info and up are written, Debug and Trace when turned on for the plugin
    (or with `lbd-view --plugin-dev`). In the plugin's worker LBD writes each line into the
    plugin's log with the call it belongs to; in a script they go to Python's `logging` (the
    logger "lbd.plugins")."""

    def __init__(self, name: str = "lbd.plugins"):
        self._logger = logging.getLogger(name)

    def _line(self, level: int, text: str, *args: Any) -> None:
        self._logger.log(level, text, *args)

    def trace(self, text: str, *args: Any) -> None:
        """A Trace line (the finest detail)."""
        self._line(TRACE, text, *args)

    def debug(self, text: str, *args: Any) -> None:
        """A Debug line."""
        self._line(logging.DEBUG, text, *args)

    def info(self, text: str, *args: Any) -> None:
        """An Info line."""
        self._line(logging.INFO, text, *args)

    def warning(self, text: str, *args: Any) -> None:
        """A Warning line (in the log only; `Context.warn` also shows it to the user)."""
        self._line(logging.WARNING, text, *args)

    def error(self, text: str, *args: Any) -> None:
        """An Error line."""
        self._line(logging.ERROR, text, *args)


log = PluginLog()
