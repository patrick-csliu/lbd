"""The names a plugin imports: `from lbd.plugins import Grid, Context, PluginError, ...`.

A plugin uses only these (and the public names of `lbd` and `lbd.plot`); never `lbd_viewer` or a
name starting with `_`. They are the plugin API `lbd_plugin_api = 1`: kept working for at least 12
months and one major LBD release after a new API number appears.

- Data handed to a plugin: `Grid` (traces × points, as Explore shows them) with its `Quantity`s.
- What a plugin hands back: `Number`, `Curve`, `Mark` (an analysis's results), `Output` (a
  converter's new file), `FileResults` (results to keep in a file) and `MetaProposal` (changes to
  a file's metadata). LBD draws and writes them, the last two after the user confirms; a plugin
  never writes a measurement file.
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
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Optional, Tuple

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
    trace's x as `Grid.x`."""
    values: Mapping[str, Grid]
    kind: str = "curve"

    @property
    def first(self) -> Grid:
        """The first value's grid."""
        return next(iter(self.values.values()))


@dataclass(frozen=True)
class Number:
    """One number of an analysis's results: its declared `name`, its value, optionally its error
    (one standard deviation) and unit (stored units). NaN is allowed, with a note saying why."""
    name: str
    value: float
    error: Optional[float] = None
    unit: str = ""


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
      attributes, as metadata is), a numpy array (a dataset), or a dict of the same (a group).
    - `text`: a few words saying what they are ("3 peaks found"), shown when asking.

    The plugin's manifest must declare `extra = { writes = true }`."""
    file: str
    results: Mapping[str, Any]
    text: str = ""


@dataclass(frozen=True)
class MetaProposal:
    """Changes to a data file's metadata (`/meta`) that the plugin proposes: returned by a call
    that was given the file. LBD shows each key old → new with a tick box; only the keys the user
    ticks are written, by LBD. A file changed since the call is refused, with the reason.

    - `file`: the path of the file (one the call was given).
    - `changes`: {key: new value}; a nested key is written with `/` (`"fridge/T_mxc"`). A value is
      a number, a text, a boolean or a list of numbers or of texts, as metadata holds.
    - `why`: a few words saying why, shown when asking."""
    file: str
    changes: Mapping[str, Any]
    why: str = ""


class Context:
    """What a call gets besides its data. LBD makes it; a plugin only reads it and calls its methods.

    - `settings`: the plugin's settings (read-only; empty for operations and analyses: anything
      that changes a result is a parameter, so it is recorded with the result).
    - `temp_dir`: an empty folder for this call, deleted after it. `cache_dir`: kept between calls.
    - `lbd_version`, `plugin_id`, `plugin_version`.
    """

    def __init__(self, *, plugin_id: str, plugin_version: str, lbd_version: str,
                 settings: Optional[Mapping[str, Any]] = None, temp_dir: Optional[Path] = None,
                 cache_dir: Optional[Path] = None,
                 on_progress: Optional[Callable[[float, float, str], None]] = None,
                 on_warn: Optional[Callable[[str], None]] = None,
                 cancelled: Optional[Callable[[], bool]] = None):
        self.plugin_id = plugin_id
        self.plugin_version = plugin_version
        self.lbd_version = lbd_version
        self.settings: Mapping[str, Any] = MappingProxyType(dict(settings or {}))
        self.temp_dir = Path(temp_dir) if temp_dir is not None else None
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._on_progress = on_progress
        self._on_warn = on_warn
        self._cancelled = cancelled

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
