"""Read and write LBD (.lbd) files. See spec/LBD-v1.md.

Invalid input raises `LBDError` (or `TypeError` for arguments of the wrong type); input that is
stored but changed or partly ignored (e.g. long double stored as float64) gives an `LBDWarning`.
Nothing is dropped or altered without one of the two.
"""

from __future__ import annotations

import contextlib
import contextvars
import copy
import difflib
import dataclasses
import datetime as _dt
import errno
import functools
import json
import os
import re
import sys
import time
import uuid as _uuid
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

import h5py
import numpy as np

from . import _crash, _labels
from ._labels import Labels

__version__ = "3.4.0.dev0"
FORMAT_VERSION = "3.0"         # the newest format this module reads and writes
# The version as people read it (plan 33 item 4): a development version is 3.1.1-dev, as in the
# viewer and the other languages, not Python's own spelling 3.1.1.dev0.
VERSION_TEXT = __version__.replace(".dev0", "-dev")
_program_note = ""             # set_program_note: the program using this module, when it names itself


def set_program_note(note: str) -> None:
    """Name the program using this module in what it writes into files (`writer`, `recovered_by`,
    an `edited` entry's `by`): LBD Viewer says `"LBD Viewer 3.1.1"`, and a file it saves says
    `"python lbd 3.1.1 (LBD Viewer 3.1.1)"`. "" names none (the default)."""
    global _program_note
    _program_note = note.strip()


def program_name() -> str:
    """This module as files name it: `python lbd <version>`, with the program using it after it in
    brackets when one was named (`set_program_note`)."""
    name = f"python lbd {VERSION_TEXT}"
    return f"{name} ({_program_note})" if _program_note else name
_GRID_VERSION = "1.2"          # what a file without an axis group is written as (spec §6)
_GROUP_VERSION = "2.0"         # a file with an axis group
_POINT_VERSION = "3.0"         # a file with a value whose data point has a shape (spec §1.3)
_LABELS_MINOR = {1: 3, 2: 1, 3: 0}   # the first minor version with /labels (spec §1.9), per major version
_CATEGORIES_MINOR = {1: 4, 2: 2, 3: 0}   # the first with a value's categories (spec §1.3)
_FORMAT_MAJOR = int(FORMAT_VERSION.split(".")[0])
_LATEST_MINOR = {1: 4, 2: 2, 3: 0}   # the newest minor version known, per major version

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,62}$")
_STR_DTYPE = h5py.string_dtype("utf-8")
_ALLOWED_DTYPES = (
    "float32", "float64",
    "int8", "int16", "int32", "int64",
    "uint8", "uint16", "uint32", "uint64",
    "complex64", "complex128",
    "bool",
)
# Arrays smaller than this are never compressed; chunking overhead isn't worth it.
_COMPRESS_MIN_SIZE = 1024
# The version of the saved views this LBD writes and reads (spec §1.5, plan 28a D3): every view
# written gets `"lbd_view": 2`; a view without it (or below 2) is an older one, never read.
VIEW_VERSION = 2
# The keys a saved view (plot spec) may have (see the "Plot settings" documentation page): LBD's
# data choices (with `steps`: operations a plugin put there), then matplotlib's groups (`axes`,
# `right_axes`, `mappable`, the arguments of LBD's calls `kwargs`, the curves' `lines`, matplotlib
# `calls`) and each plot type's own choices (`lbd`), drawings added (`drawings`), then what the view
# records: the plugins its parts come from (`plugins`, {id: version}).
PLOT_SPEC_KEYS = frozenset({"lbd_view", "kind", "values", "x", "y", "series", "series_of", "color", "index", "all", "complex",
                            "right", "select", "steps", "axes", "right_axes", "mappable", "kwargs", "lines",
                            "calls", "lbd", "drawings", "plugins"})
_INT64 = np.iinfo(np.int64)

PathLike = Union[str, "os.PathLike[str]"]
_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


# The cause of a message (plan 30 §3d.2): whose problem it is, set where the message is raised (the
# only place that knows). LBD Viewer files each message under its cause (its log, the Output panel).
YOUR_ACTION = "your action"        # a setting out of range, an argument that doesn't fit
YOUR_FILE = "your file"            # the file breaks a rule of the format (said with the rule: spec §…)
THE_COMPUTER = "the computer"      # disk full, a file open in another program, read-only, a folder missing
LBD_BUG = "a bug in LBD"           # anything not expected
A_PLUGIN = "a plugin"              # a plugin's failure (LBD Viewer's plugins)
CAUSES = (YOUR_ACTION, YOUR_FILE, THE_COMPUTER, LBD_BUG, A_PLUGIN)


def rule_words(rule: str) -> str:
    """The words a *your file* message ends with: the rule of the file format it breaks, so it can
    be checked ("the file format's rule: §1.1", spec/LBD-v1.md)."""
    return f"(the file format's rule: §{rule})"


def _with_rule(args: tuple, rule: Optional[str]) -> tuple:
    if rule is None or not args:
        return args
    return (f"{args[0]} {rule_words(rule)}",) + tuple(args[1:])


def cause_of(error: Any) -> str:
    """The cause of an error or of a warning's category (`CAUSES`): the one set where it was raised;
    anything that doesn't say is not expected, so *a bug in LBD*."""
    cause = getattr(error, "cause", None)
    return cause if cause in CAUSES else LBD_BUG


class LBDError(ValueError):
    """The file is not a valid LBD file, or the data can't be stored in one.

    Raised for invalid names, shapes or types, files that aren't LBD files or break the format
    rules, and metadata that can't be stored. Catch `LBDError` to handle `LBDVersionError` too.
    It is a `ValueError`, so `except ValueError` catches it as well.

    Its `cause` says whose problem it is: `"your file"` (the file breaks a rule of the format,
    named at the end of the message: `rule`, a section of the format's description) or
    `"your action"` (an argument or setting that doesn't fit); see `lbd.io.CAUSES`.
    """

    cause: Optional[str] = None      # every raise says (cause=…); a subclass may fix it
    rule: Optional[str] = None       # for "your file": the format's section the file breaks

    def __init__(self, *args: Any, cause: Optional[str] = None, rule: Optional[str] = None) -> None:
        super().__init__(*_with_rule(args, rule))
        if cause is not None:
            self.cause = cause
        if rule is not None:
            self.rule = rule


class LBDVersionError(LBDError):
    """The file was written with a newer, incompatible major format version.

    Update `lbd` to read it. (A newer *minor* version is read, with a warning.)
    """

    cause = YOUR_FILE


class LBDFileError(OSError, LBDError):
    """The file can't be read as HDF5: it is damaged or incomplete, or HDF5 marks it as open
    for writing. Both an `OSError` and an `LBDError`, so either `except` catches it."""

    # OSError keeps the arguments given to __new__, so the rule is added there too
    def __new__(cls, *args: Any, cause: Optional[str] = None, rule: Optional[str] = None) -> "LBDFileError":
        return super().__new__(cls, *_with_rule(args, rule))

    def __init__(self, *args: Any, cause: Optional[str] = None, rule: Optional[str] = None) -> None:
        OSError.__init__(self, *_with_rule(args, rule))
        if cause is not None:
            self.cause = cause
        if rule is not None:
            self.rule = rule


class LBDWarning(UserWarning):
    """Something was stored or read, but not exactly as given.

    Examples: a long-double array stored as float64, a file written by a newer minor format
    version, a saved view that isn't valid JSON. Every warning of LBD (also those of `lbd.plot`)
    is an `LBDWarning`, so one filter silences them all:

    >>> import warnings
    >>> warnings.simplefilter("ignore", lbd.LBDWarning)

    A warning's category also says its cause (`lbd.io.CAUSES`): `w.category.cause`.
    """

    cause: Optional[str] = None      # each warning says (lbd.io._warn's cause=…)


def with_causes(category: type) -> type:
    """Give a warning category one subclass per cause (`CAUSES`), as class attributes named after
    it (`RenderWarning.your_file`): the category a warning is raised with says its cause, and it
    travels with the warning (a hearing, a worker process). Each keeps its category's name and is
    a subclass of it, so a filter or `pytest.warns` for the category takes it as before."""
    kinds = {}
    for cause in CAUSES:
        slug = cause.replace(" ", "_").replace("LBD", "lbd")
        kinds[cause] = type(category.__name__, (category,), {
            "cause": cause, "_base": category, "__module__": category.__module__,
            "__qualname__": f"{category.__qualname__}.{slug}",
            "__doc__": f"{category.__name__} whose cause is {cause}."})
        setattr(category, slug, kinds[cause])
    category._caused_kinds = kinds
    return category


def caused(category: type, cause: str) -> type:
    """The subclass of a warning category (`with_causes`) that says `cause`."""
    base = category.__dict__.get("_base", category)
    kinds = base.__dict__.get("_caused_kinds")
    if kinds is None or cause not in kinds:
        raise ValueError(f"{category.__name__} has no kind for the cause {cause!r} (lbd.io.with_causes)")
    return kinds[cause]


with_causes(LBDWarning)


# Who hears LBD's warnings in this context (this thread, this task) before Python's warnings
# module does: a function (message, category) -> True when it took the warning. A program that
# serves several requests at once (LBD Viewer) gathers each request's own warnings this way;
# Python's `warnings.catch_warnings` is shared by every thread, so requests at once would get each
# other's. Unset (the default), every warning goes to Python's warnings module as usual.
_HEARING: "contextvars.ContextVar[Optional[Callable[[str, type], bool]]]" = contextvars.ContextVar(
    "lbd_hearing", default=None)


def _heard(message: str, category: type) -> bool:
    """Whether this context's hearing (`_HEARING`) took the warning; else it is for Python's
    warnings module."""
    hear = _HEARING.get()
    return hear is not None and hear(message, category)


@contextlib.contextmanager
def _quiet(category: type = LBDWarning, message: Optional[str] = None) -> Iterator[None]:
    """Leave out LBD's warnings of `category` (and, given, whose text matches the regular expression
    `message`) raised in this context inside the block; others go on as usual. Unlike Python's
    `warnings.catch_warnings`, whose filters every thread shares, this leaves out only this
    thread's: a program that serves several requests at once (LBD Viewer) loses none of another's."""
    outer = _HEARING.get()
    pattern = re.compile(message) if message else None

    def hear(text: str, cat: type) -> bool:
        if issubclass(cat, category) and (pattern is None or pattern.match(text)):
            return True
        return outer is not None and outer(text, cat)

    token = _HEARING.set(hear)
    try:
        yield
    finally:
        _HEARING.reset(token)


def _warn(message: str, category: type = LBDWarning, *, cause: Optional[str] = None,
          rule: Optional[str] = None) -> None:
    """Warn, attributing the warning to the first caller outside the lbd package (or give it to
    this context's hearing, `_HEARING`, when one is set and takes it). `cause` (`CAUSES`) is said
    by the category the warning gets (`caused`); `rule`, for *your file*, the format's section the
    file breaks, ends the message."""
    if cause is not None:
        category = caused(category, cause)
    if rule is not None:
        message = f"{message} {rule_words(rule)}"
    if _heard(message, category):
        return
    level, frame = 2, sys._getframe(1)   # stacklevel 2 = the caller of _warn
    while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(_PACKAGE_DIR):
        frame = frame.f_back
        level += 1
    warnings.warn(message, category, stacklevel=level)


def version() -> Dict[str, str]:
    """Package version and the LBD format version it reads and writes.

    Use it to check which `lbd` is installed, e.g. in a bug report, or to compare with the
    version LBD Viewer shows.

    Returns
    -------
    dict
        `{"package": "2.0.0", "lbd_version": "3.0"}`: the version of this module and the newest
        file format it reads and writes (a file is written with the lowest version its content
        needs).

    Examples
    --------
    >>> lbd.version()["lbd_version"]
    '3.0'
    """
    return {"package": VERSION_TEXT, "lbd_version": FORMAT_VERSION}   # 3.1.1-dev between releases, as MATLAB and Julia say it


@dataclass
class Axis:
    """A 1-D axis of a dataset: coordinates with a unit and a label.

    Created by [`Dataset.add_axis`][lbd.Dataset.add_axis]; `len(axis)` is the number of points.
    You normally read axes (`d.axes["freq"].data`) rather than create them directly; an `Axis`
    changed by hand is checked again when the dataset is saved.

    Attributes
    ----------
    name : str
        Axis name, e.g. `"freq"`.
    data : numpy.ndarray
        1-D coordinates (integer or floating point).
    unit : str
        Unit, `""` for dimensionless. Prefer base units (`"Hz"`, not `"GHz"`).
    label : str
        Display text used on plot axes, e.g. `"Frequency"`.
    elements : list of str or None
        A text for each position, in order (format 1.2): `["ground", "excited"]` for an axis
        swept over named states. `None`: the positions are known by their numbers.
    grows : bool
        An axis of unknown length (`add_axis(..., grows=True)`): [`write`][lbd.Dataset.write]
        adds its points. Not stored in the file (a saved file has the points written).
    group : str or None
        The axis group it belongs to (format 2.0), `None` for a fixed axis. An axis in a group
        holds one entry per point of its level: `data` is each point's coordinate.
    parent : numpy.ndarray or None
        For an axis in a group below its first: for each point, the index (from 0) of the
        point it belongs to in the level above. `None` for a fixed axis and a group's first.
    """

    name: str
    data: np.ndarray
    unit: str = ""
    label: str = ""
    elements: Optional[List[str]] = None
    grows: bool = False
    group: Optional[str] = None
    parent: Optional[np.ndarray] = None
    # Not part of a dataset: drawing code's flat view (`_flat_view`) makes an axis for each
    # dimension of a data point, marked with the value's name; the reader marks the old form's
    # axes (format 1.2 – 2.1, role "point") while it turns them into the value's data point.
    point_of: Optional[str] = field(default=None, repr=False, compare=False)

    def __len__(self) -> int:
        return len(self.data)


@dataclass
class Group:
    """An axis group (format 2.0): axes whose points are listed together, outer to inner, for a
    sweep whose inner points depend on the outer ones (B chosen per A). Only measured points
    are stored, level by level: see [`Axis`][lbd.Axis] `group` and `parent`.

    Attributes
    ----------
    name : str
        Group name, e.g. `"scan"`.
    order : list of str
        Its axes, outer to inner (the order they were added in).
    """

    name: str
    order: List[str] = field(default_factory=list)


@dataclass
class Value:
    """An N-D value of a dataset: a result measured over the sweep axes.

    Created by [`Dataset.add_value`][lbd.Dataset.add_value] or read from a file. Its array
    splits the same way every time: the sweep first (one dimension per entry of `dims`), then
    one data point (`point_shape`), so `data.shape == lengths of dims + point_shape`.

    Attributes
    ----------
    name : str
        Value name, e.g. `"S21"`.
    data : numpy.ndarray or None
        The array: 0-D for a scalar, `bool` for boolean values. `None` if the file was read
        without this value's data (see [`load`][lbd.load] with `values=`).
    axes : list of str
        What was swept: the sweep axes the value depends on, outer to inner (`d.axes[name]`
        holds each). Never the data point's dimensions.
    unit : str
        Unit, `""` for dimensionless.
    label : str
        Display text, e.g. `"|S21|"`.
    shape : tuple
        Array shape, available even when `data` is `None`.
    dtype : str
        LBD type name, e.g. `"complex128"` or `"bool"`.
    dims : list of tuple of str
        How the sweep part is stored: one tuple of axis names per sweep dimension of `data`,
        `[("power",), ("freq",)]` for a grid.
    point_shape : tuple
        The shape of one data point: `()` for one number, `(3,)` for a vector of 3, `(2, 2)`
        for a matrix (format 1.2).
    elements : list
        For each dimension of a data point, the text of each position, or `None` when it is
        known by number (format 1.2); `[]` when each data point is one number.
    point_labels : list
        For each dimension of a data point, a name (`["row", "column"]`), or `None`
        (format 3.0); `[]` when each data point is one number.
    categories : list of str or None
        What the value's numbers stand for (format 1.4 / 2.2 / 3.0): number k is
        `categories[k]`, e.g. `["ground", "excited"]` for a state read out per shot. `None`:
        the numbers mean themselves.
    measured : numpy.ndarray or None
        For an integer or boolean value filled piece by piece (`add_value` without data, then
        `write`): `True` where something was written. `None` for every other value (float and
        complex values use `NaN` for "not measured").
    """

    name: str
    data: Optional[np.ndarray]
    axes: List[str] = field(default_factory=list)
    unit: str = ""
    label: str = ""
    # Shape and dtype are kept even when the data itself was not loaded.
    shape: tuple = ()
    dtype: str = ""
    dims: List[tuple] = field(default_factory=list)
    point_shape: tuple = ()
    elements: List[Optional[List[str]]] = field(default_factory=list)
    point_labels: List[Optional[str]] = field(default_factory=list)
    measured: Optional[np.ndarray] = None
    categories: Optional[List[str]] = None
    # a file written by LBD 2.0 or older named the data point's dimensions (axes with role
    # "point"): their names and labels, kept for drawing code (saved views name them)
    _point: List[Axis] = field(default_factory=list, repr=False, compare=False)
    # read from the file's point_shape (format 3.0), not from role "point" axes
    _point_attr: bool = field(default=False, repr=False, compare=False)
    # the dataset it belongs to (for coords, rows, to_dense)
    _owner: Optional["Dataset"] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.dims:
            self.dims = [(a,) for a in self.axes]

    def coords(self) -> Dict[str, np.ndarray]:
        """Each point's coordinates: one array per axis, along its dimension of `data`.

        For a fixed axis, its coordinates (`d.axes[name].data`); for the points of an axis
        group, every point's coordinate on each axis down to it (following `parent`). A copy.

        Examples
        --------
        >>> f.coords()      # f on a group A → B: {"A": [1, 2, 2, 3, 3, 3], "B": [10, 10, 20, 15, 25, 35]}
        >>> plt.scatter(c["A"], c["B"], c=f.data)
        """
        from . import groups

        return groups.coords(self._dataset(), self)

    def rows(self, by: str) -> Iterator[tuple]:
        """The value row by row: one row per point of `by`'s level (per position of a fixed
        axis `by`), as `(key, row)`. The key is the coordinate, or the coordinates down to `by`
        as a tuple; the row is an `lbd.Dataset` with what lies inside it (a copy).

        Examples
        --------
        >>> for a, row in f.rows(by="A"):
        ...     plt.plot(row.axes["B"].data, row.values["f"].data, label=f"A = {a}")
        """
        from . import groups

        return groups.rows(self._dataset(), self, by)

    def to_dense(self, round: Optional[int] = None, rtol: Optional[float] = None,
                 atol: Optional[float] = None, limit: Optional[int] = 10 ** 8) -> "Dataset":
        """The value as a full rectangle: an `lbd.Dataset` with fixed axes only.

        A group stores only the measured points ("sparse"); this places them in the full
        rectangle ("dense"), like scipy's `toarray()` or pandas / xarray `unstack`. Each axis's
        ticks are the sorted distinct coordinates of this value's points; cells not measured
        hold `NaN` (for integers and booleans 0 / False, with `measured` marking the measured
        cells). It doesn't interpolate, and it is always a copy. For fixed axes only, it is a
        copy of the value with its axes.

        Parameters
        ----------
        round : int, optional
            Round coordinates to this many decimals (as `np.round`) before making the ticks:
            merges coordinates that differ only by rounding (`0.1 + 0.2` and `0.3`).
        rtol, atol : float, optional
            Merge coordinates as `np.isclose` would (`|a − b| <= atol + rtol·|b|`): sorted, a
            coordinate close to the first of the current tick joins it; the tick is their mean.
            Only what is given is used (`rtol=1e-9` alone has `atol=0`). Not with `round`.
        limit : int or None, optional
            Refuse a rectangle of more cells (default 10**8); `None`: no limit.

        Raises
        ------
        LBDError
            Too many cells; two points in one cell after merging (a result would be lost);
            `round` together with `rtol` / `atol`.

        Warns
        -----
        LBDWarning
            Coordinates that differ only by rounding became separate ticks (no option given).
        """
        from . import groups

        return groups.to_dense(self._dataset(), self, round=round, rtol=rtol, atol=atol, limit=limit)

    def _dataset(self) -> "Dataset":
        d = self._owner
        if d is None or d.values.get(self.name) is not self:
            raise LBDError(f"value '{self.name}' isn't part of a dataset (any more); use the dataset's form, "
                           f"e.g. d.to_dense('{self.name}')", cause=YOUR_ACTION)
        return d

    def _read(self, selection: Any = ()) -> np.ndarray:
        """Part of the data, the one way LBD reads a value's data (a file opened with lbd.open
        reads only this part)."""
        if self.data is None:
            raise LBDError(f"value '{self.name}' was not loaded; load the file without `values=`", cause=YOUR_ACTION)
        if isinstance(self.data, np.ndarray):
            return self.data[selection]
        if hasattr(self.data, "_source"):                # lazy.OnDisk
            return self.data[selection]
        return np.asarray(self.data)[selection]


class Dataset:
    """The content of one `.lbd` file: axes, values, metadata and an optional saved view.

    Build one and [`save`][lbd.Dataset.save] it, or get one from [`load`][lbd.load] or
    [`info`][lbd.info]. `d[name]` returns the value (or else the axis) with that name, and
    `name in d` tests whether it exists.

    A measurement is a set of **axes** (what was swept: power, frequency, time) and **values**
    measured on them (S21, a voltage trace). Add the axes first, then the values; every
    dimension of a value is tied to one axis, so plots and other languages know what each
    dimension means.

    Parameters
    ----------
    title : str, optional
        Short title, shown in LBD Viewer.
    description : str, optional
        Free text.

    Attributes
    ----------
    title, description : str
        Editable text.
    axes : dict of str to Axis
        Sweep axes by name (fixed axes, and the axes of axis groups). Add with `add_axis`.
    groups : dict of str to Group
        Axis groups by name (format 2.0): sweeps whose inner points depend on the outer ones.
        Add with `add_group`.
    values : dict of str to Value
        Values by name. Add with `add_value`.
    meta : dict
        Free metadata; nested dicts become groups. Allowed: str, int, float, complex, bool
        (stored as 0/1), numeric arrays, lists of str, nested dicts. `None` is refused at save.
    labels : Labels
        The file's labels: `star`, `project`, `users`, `tags`, `comment`, as LBD Viewer's
        Library shows them. Set one (`d.labels.star = True`, `d.labels.tags.add("calibration")`)
        or all (`d.labels = {"project": "Cooldown 7", "tags": ["calibration"]}`); each is
        checked at once. Stored in the file (format 1.3), so they go wherever the file goes.
    plot : dict or None
        Default view for LBD Viewer and `lbd.plot.plot`: a plot spec such as
        `{"kind": "heatmap", "complex": "db"}`.
    style : dict or None
        Style changes for this file only, e.g. `{"rcparams": {"font.size": 9}}`. A file's own
        style changes of an older LBD (without `"lbd_style": 4`) are not read: `style` is None
        and `style_older` is True.
    style_name : str or None
        Name of a style preset to use for this file.
    style_base : dict or None
        The complete style the figure was made with (every setting, LBD's built-in defaults
        included), so the file draws the same figure on any computer and with any later LBD;
        `style` is applied on top. Set it with [`set_style`][lbd.Dataset.set_style] (which also
        sets `style_name`); LBD Viewer's Save view writes it. One of an older LBD is not read:
        `style_base` is None and `style_base_older` is True.
    matplotlib : str or None
        The matplotlib version that last wrote the saved view (`plot`, `style`), e.g. `"3.11.2"`.
        Set by `save` and `lbd.set_plot` when matplotlib is installed; only informational (it
        tells which matplotlib the view's annotations were written for).
    created : str, datetime or None
        When the data was created (measured), as ISO-8601 text with a UTC offset, e.g.
        `"2026-10-13T16:09:00+08:00"`. Give it (here or in `Dataset(created=...)`) as a
        `datetime` or such a text; a time without an offset is taken in this computer's time
        zone. Not given: `save` fills in the time of the first save. A loaded file keeps its
        `created`, and saving it again keeps it; only a new value changes it.
    writer : str or None
        The program that wrote the file, e.g. `"python lbd 2.0.0"`. Set by `save`.
    id : str or None
        The measurement's identity, a UUID (version 7) written into the file at its first save,
        e.g. `"0192d4e2-7b3a-7c1e-9f2a-1c2b3d4e5f60"`. Read-only. Saving again to the same file
        keeps it; saving to another file gives the new file a new id (and `parent_id`); a file
        copied by the file system keeps it. LBD Viewer's Library uses it to recognise the same
        measurement in two places. `None` for a new dataset not saved yet, or a file written
        before format 1.1.
    parent_id : str or None
        The id of the file this one was made from (saved to another file, or `new_id`).
    lbd_version : str
        Format version of the file it was read from or last saved to (`"1.2"` for a new
        dataset: files without an axis group are written as 1.2).
    path : pathlib.Path or None
        Where the dataset was last loaded from or saved to.

    Raises
    ------
    TypeError
        `title` or `description` is not a string.
    LBDError
        `created` is not a date and time.

    Examples
    --------
    >>> d = lbd.Dataset(title="Resonator power sweep")
    >>> d.add_axis("power", p, unit="dBm", label="Power")
    >>> d.add_axis("freq", f, unit="Hz", label="Frequency")
    >>> d.add_value("S21", s21, axes=["power", "freq"])       # s21.shape == (len(p), len(f))
    >>> d.meta["T_mK"] = 12
    >>> d.save("sweep.lbd")
    """

    def __init__(self, title: str = "", description: str = "", created: Any = None):
        self._title = _check_text(title, "title")
        self._description = _check_text(description, "description")
        self._created: Any = None if created is None else _created_text(created)
        self.writer: Optional[str] = None
        self.lbd_version: str = _GRID_VERSION
        self.axes: Dict[str, Axis] = {}
        self.groups: Dict[str, Group] = {}
        self.values: Dict[str, Value] = {}
        self._meta = Meta()
        self._labels = Labels()
        self._plot: Optional[Dict[str, Any]] = None
        # Saved-view settings read from the file that this LBD doesn't know (another LBD wrote them):
        # kept and written back unchanged, never drawn (plan 20.17). Not part of `plot`.
        self._plot_unknown: Dict[str, Any] = {}
        # A saved view of an older LBD (no `lbd_view` 2) read from the file: not read (`plot` is None,
        # spec §1.5), written back unchanged until a new view replaces it
        self._plot_older: Optional[Dict[str, Any]] = None
        # /plot attributes this LBD doesn't know, as read (written back with the saved view, 20.17)
        self._plot_extras: Dict[str, Any] = {}
        self._style: Optional[Dict[str, Any]] = None
        self._style_name: Optional[str] = None
        self._style_base: Optional[Dict[str, Any]] = None
        # A file's own style changes and complete style of an older LBD (no `lbd_style` 4): not
        # read (`style`, `style_base` are None, spec §1.5), written back unchanged until replaced
        self._style_older: Optional[Dict[str, Any]] = None
        self._style_base_older: Optional[Dict[str, Any]] = None
        self.matplotlib: Optional[str] = None
        self.path: Optional[Path] = None
        self._id: Optional[str] = None
        self._parent_id: Optional[str] = None
        self._placeholders: Optional[set] = None   # lbd.Writer: names of values whose data is in the file
        self._room: Dict[Any, np.ndarray] = {}     # buffers with room for arrays that grow (groups.grown)
        self._lookups: Dict[str, Any] = {}         # each group level's points by coordinate (groups.lookup)
        self._source: Any = None                    # lbd.open: the file its values are read from (lazy._Source)
        # The parts of the file it was read from that this LBD doesn't know (/extra, other groups,
        # attributes): written back by a save (plan 23, F-102; rule 4). None for a new dataset.
        self._kept: Optional[Dict[str, Any]] = None
        self._file_version: Optional[str] = None    # the format version of the file it was read from / saved to
        self._created_read: Optional[str] = None    # `created` as the file had it (kept unchanged, spec §1.1)
        # The version of `path` as loaded or last saved (`_durable.file_version`): a save back to `path`
        # compares it, so a change made meanwhile is never replaced (spec §7.1, plan 24 decision 8).
        self._seen: Optional[tuple] = None
        # lbd.recover: the save keeps `writer` (the program that measured) and records this one as
        # `recovered_by` (spec §1.1, F-1224)
        self._recovering = False
        # (asked, saved): a save to `asked` went to `saved` ("name (2).lbd") because `asked` had
        # changed; later saves to `asked` go to `saved`, the dataset's own file now.
        self._saved_as: Optional[Tuple[Path, Path]] = None
        # The file's `edited` note (plan 31): each deliberate change of its measured data. Written by
        # every save from here, so a save to another name carries the current list.
        self._edited: List[Dict[str, Any]] = []
        self._recovered_by: Optional[str] = None    # the file's `recovered_by` (spec §1.1), as read

    @property
    def id(self) -> Optional[str]:
        """The measurement's identity (a UUID version 7), or None before the first save."""
        return self._id

    @property
    def parent_id(self) -> Optional[str]:
        """The id of the file this one was made from, or None."""
        return self._parent_id

    @property
    def edited(self) -> List[Dict[str, Any]]:
        """Each deliberate change of the file's measured data (read-only; a copy): a list of
        `{"when": ISO-8601 time, "by": the program, "changed": ["values/S21", ...]}`, oldest
        first. Empty for a file whose data was never changed after it was measured.

        Written by a save with `overwrite=True` that changed measured data, and by a write with
        [`lbd.open(..., "r+", overwrite=True)`][lbd.open] over measured points. Kept by every
        later save, also to another name (the data's history goes with it). Long lists keep the
        first 10 and the last 40 entries, with `{"more": n}` between them."""
        return copy.deepcopy(self._edited)

    @property
    def recovered_by(self) -> Optional[str]:
        """The program that made this file from a stopped measurement with
        [`lbd.recover`][lbd.recover] (spec §1.1; `writer` stays the program that measured), or
        None (read-only)."""
        return self._recovered_by

    # ---- settings, each checked when it is set (a mistake shows before measuring) ----------

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        self._title = _check_text(value, "title")

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        self._description = _check_text(value, "description")

    @property
    def created(self) -> Any:
        return self._created

    @created.setter
    def created(self, value: Any) -> None:
        if value is not None:
            _created_text(value)                       # refused now, not at the save
        self._created = value

    @property
    def meta(self) -> "Meta":
        return self._meta

    @meta.setter
    def meta(self, value: Mapping[str, Any]) -> None:
        if not isinstance(value, Mapping):
            raise LBDError(f"meta must be a dict, not {type(value).__name__}", cause=YOUR_ACTION)
        self._meta = Meta(value, as_read=self._meta._as_read)     # d.meta = dict(d.meta) keeps what was read

    @property
    def plot(self) -> Optional[Dict[str, Any]]:
        return self._plot

    @plot.setter
    def plot(self, value: Optional[Dict[str, Any]]) -> None:
        if value is not None:
            value = _stamped_view(value, "plot")
            _plot_json(value, "plot")
        else:
            self._plot_unknown = {}        # no saved view: nothing of it is kept
        self._plot_older = None            # a new view (or none) replaces an older one whole
        self._plot = value

    @property
    def plot_older(self) -> bool:
        """Whether the file holds a saved view of an older LBD (no `"lbd_view": 2`): it is not read,
        so `plot` is None and the file draws as having no saved view (spec §1.5). It stays in the
        file until a new view replaces it (`d.plot = {...}`)."""
        return self._plot_older is not None

    @property
    def style(self) -> Optional[Dict[str, Any]]:
        return self._style

    @style.setter
    def style(self, value: Optional[Dict[str, Any]]) -> None:
        if value is not None:
            value = _stamped_style(value, "style")
            _style_json(value, "style")
        self._style_older = None           # a new style (or none) replaces an older one whole
        self._style = value

    @property
    def style_older(self) -> bool:
        """Whether the file holds its own style changes of an older LBD (no `"lbd_style": 4`):
        they are not read, so `style` is None (spec §1.5). They stay in the file until `style`
        is set."""
        return self._style_older is not None

    @property
    def style_base_older(self) -> bool:
        """Whether the file holds a complete style of an older LBD (no `"lbd_style": 4`): it is
        not read, so `style_base` is None and LBD draws the file with the preset named by
        `style_name` (spec §1.5). It stays in the file until `style_base` is set (`set_style`)."""
        return self._style_base_older is not None

    @property
    def style_name(self) -> Optional[str]:
        return self._style_name

    @style_name.setter
    def style_name(self, value: Optional[str]) -> None:
        self._style_name = None if value is None else _check_style_name(value)

    @property
    def style_base(self) -> Optional[Dict[str, Any]]:
        return self._style_base

    @style_base.setter
    def style_base(self, value: Optional[Dict[str, Any]]) -> None:
        if value is not None:
            value = _stamped_style(value, "style_base")
            _style_json(value, "style_base")
        self._style_base_older = None      # a new complete style (or none) replaces an older one whole
        self._style_base = value

    def set_style(self, style: Any) -> None:
        """Make this dataset's figures with `style`, saved whole in the file.

        Sets `style_name` (the preset's or style file's name) and `style_base` (the style made
        complete: every setting, LBD's built-in defaults included). The file then draws the same
        figure on every computer, also where that preset is missing or different, and with
        later versions of LBD. `style` (this file's own changes) stays as it is.

        Parameters
        ----------
        style : str, path, dict or lbd.plot.Style
            A preset name, a style file, a dict of settings or a Style, as `lbd.plot.load_style`
            takes them. Needs the plotting extra (`pip install "lbd[plot]"`).

        Raises
        ------
        lbd.plot.StyleError
            Unknown preset, unreadable style file or invalid settings.

        Examples
        --------
        >>> d.set_style("thesis")
        >>> d.save("sweep.lbd")              # draws with this 'thesis' everywhere
        """
        from lbd.plot.api import complete_style      # needs matplotlib (the plotting extra)

        self.style_name, self.style_base = complete_style(style)

    @property
    def labels(self) -> Labels:
        """The file's labels (star, project, users, tags, comment); see [`Labels`][lbd.Labels]."""
        return self._labels

    @labels.setter
    def labels(self, value: Any) -> None:
        new = Labels.of(value, "labels")
        if isinstance(value, Labels):
            new.written = value.written
        else:
            new.written = _labels.now()      # also for None: the labels were removed now
        self._labels = new

    def add_tags(self, *tags: str) -> None:
        """Add tags to the file's labels: `d.add_tags("calibration", "Chip 3/Cooldown 7")`."""
        for t in tags:
            self._labels.tags.add(t)

    def new_id(self) -> str:
        """Make this a separate measurement: a new id, the old one becomes `parent_id`.

        Saving to another file does this by itself; use it when a dataset loaded from a file is
        meant to become a new measurement saved over that same file. Returns the new id.
        """
        if self._id is not None:
            self._parent_id = self._id
        self._id = new_uuid7()
        return self._id

    # ---- building -------------------------------------------------------

    def add_group(self, name: str) -> Group:
        """Add an axis group (format 2.0): a sweep whose inner points depend on the outer ones,
        e.g. B chosen per A, a different number of B for each A, adaptive points.

        Add its axes next, outer to inner, with `add_axis(name, group=...)`; their points come
        with [`write`][lbd.Dataset.write] (only measured points are stored). A file with a
        group is format 2.0, which LBD older than 2.0 can't read; use fixed axes when every
        combination of the axes is planned.

        Raises
        ------
        LBDError
            Invalid or already used name.

        Examples
        --------
        >>> d.add_group("scan")
        >>> d.add_axis("power", group="scan", unit="dBm")
        >>> d.add_axis("freq", group="scan", unit="Hz")     # frequencies chosen per power
        >>> d.add_value("S21", axes=["power", "freq"], dtype="complex128")
        """
        self._check_new_name(name)
        group = Group(name)
        self.groups[name] = group
        return group

    def add_axis(self, name: str, data: Any = None, unit: str = "", label: Optional[str] = None,
                 elements: Optional[Sequence[str]] = None, grows: bool = False,
                 group: Optional[str] = None) -> Axis:
        """Add a 1-D axis: the coordinates of one swept quantity.

        Add every axis before the values that use it.

        Parameters
        ----------
        name : str
            Axis name: starts with a letter, then letters, digits and `_` (at most 63), and not
            used by another axis or value.
        data : array_like, optional
            1-D, finite real numbers (integer or float; not bool or complex), at least one.
            Ranges and lists work. `float16` is stored as `float32`. May be left out when
            `elements` is given: the positions are then numbered 0, 1, 2 …
        unit : str, optional
            Unit, `""` for dimensionless. Prefer base units (`"Hz"`, not `"GHz"`): plots then
            choose a readable prefix.
        label : str, optional
            Display text for plot axes. Defaults to `name`.
        elements : list of str, optional
            A text for each position of the axis, in order, e.g. `["ground", "excited"]`: plots,
            cursors and sliders show them instead of the numbers (format 1.2).
        grows : bool, optional
            An axis of unknown length (a log, "until I stop it"): give no `data`;
            [`write`][lbd.Dataset.write] adds its points (`d.write(time=t, T=x)`). It must be the
            first axis of the values on it.
        group : str, optional
            Make it an axis of this axis group (`add_group`), after the group's axes added so
            far (outer to inner). Give no `data`: [`write`][lbd.Dataset.write] adds its points,
            by coordinate.

        Returns
        -------
        Axis
            The new axis.

        Raises
        ------
        LBDError
            Invalid or already used name; data not 1-D, empty, not real numeric, or containing
            NaN/inf; a masked array; neither `data` nor `elements`; `elements` of another length
            than the axis.
        TypeError
            `unit` or `label` is not a string; `elements` is not a list of strings.

        Warns
        -----
        LBDWarning
            The coordinates are neither increasing nor decreasing (heat maps of such an axis
            are drawn in the given order, which is rarely what you want), or long double data
            is stored as float64.

        Examples
        --------
        >>> d.add_axis("t", np.linspace(0, 1e-6, 201), unit="s", label="Time")
        >>> d.add_axis("state", elements=["ground", "excited"])        # numbered 0, 1
        >>> d.add_axis("time", unit="s", grows=True)                   # points added by write
        """
        self._check_new_name(name)
        unit = _check_text(unit, "unit")
        label = name if label is None else _check_text(label, "label")
        if group is not None:
            if group not in self.groups:
                raise LBDError(f"axis '{name}': there is no group '{group}'; add it first with add_group('{group}')", cause=YOUR_ACTION)
            if data is not None or elements is not None or grows:
                raise LBDError(f"axis '{name}' is in group '{group}': give no data, elements or grows; write adds "
                               "its points by coordinate", cause=YOUR_ACTION)
            g = self.groups[group]
            axis = Axis(name, np.empty(0, dtype=np.int64), unit=unit, label=label, group=group,
                        parent=None if not g.order else np.empty(0, dtype=np.int64))
            g.order.append(name)
            self.axes[name] = axis
            return axis
        if grows:
            if data is not None or elements is not None:
                raise LBDError(f"axis '{name}' grows: give no data or elements; write adds its points", cause=YOUR_ACTION)
            axis = Axis(name, np.empty(0), unit=unit, label=label, grows=True)
            self.axes[name] = axis
            return axis
        if data is None:
            if elements is None:
                raise LBDError(f"axis '{name}' needs its coordinates (data) or its elements", cause=YOUR_ACTION)
            data = np.arange(len(_check_elements(elements, None, f"axis '{name}'")))
        arr = _as_array(data, f"axis '{name}'")
        if arr.ndim != 1:
            raise LBDError(f"axis '{name}' must be 1-D, got shape {arr.shape}", cause=YOUR_ACTION)
        if arr.dtype.kind not in "iuf":
            raise LBDError(f"axis '{name}' must be real numeric (integer or float), got dtype {arr.dtype}", cause=YOUR_ACTION)
        if arr.size == 0:
            raise LBDError(f"axis '{name}' is empty; an axis needs at least one point", cause=YOUR_ACTION)
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
            raise LBDError(f"axis '{name}' contains NaN or inf; axis coordinates must be finite", cause=YOUR_ACTION)
        if arr.size > 2:
            steps = np.diff(arr.astype(float))
            if not (np.all(steps > 0) or np.all(steps < 0)):
                _warn(f"axis '{name}' is not strictly increasing or decreasing; plots draw its points "
                      "in the given order", cause=YOUR_ACTION)
        arr = _normalize_dtype(arr, f"axis '{name}'")
        if elements is not None:
            elements = _check_elements(elements, arr.size, f"axis '{name}'")
        axis = Axis(name, arr, unit=unit, label=label, elements=elements)
        self.axes[name] = axis
        return axis

    def add_value(
        self,
        name: str,
        data: Any = None,
        axes: Union[str, Sequence[str], None] = None,
        unit: str = "",
        label: Optional[str] = None,
        dtype: str = "auto",
        shape: Optional[Sequence[int]] = None,
        elements: Optional[Sequence[Any]] = None,
        point_labels: Optional[Sequence[Optional[str]]] = None,
        categories: Optional[Sequence[str]] = None,
    ) -> Value:
        """Add an N-D value whose dimensions are tied to existing axes.

        Each data point is one number, unless `shape` says otherwise: then `data`'s dimensions
        are the value's axes first, then the data point's (format 1.2).

        Parameters
        ----------
        name : str
            Value name (same rules as axis names).
        data : array_like, optional
            Numbers or booleans. A plain number makes a scalar value (no axes). Left out: the
            value is filled later by [`write`][lbd.Dataset.write] — every point starts as `NaN`
            (not measured yet), or for integers and booleans as 0 with `measured` False.
        axes : str or sequence of str, optional
            The axes the value depends on, outer to inner: a list (`["power", "freq"]`), one
            name (`"freq"`), a comma-separated string (`"power,freq"`), or `None` for a scalar.
            A fixed axis is one dimension of `data`. Axes of an axis group are one dimension
            together, the points of their level: the group's first axes in its order
            (`["A", "B"]` of a group A → B → C: one entry per (A, B) point), or the group's
            name for all of them. Each dimension's size must equal its axis length (its
            level's number of points).
        unit : str, optional
            Unit, `""` for dimensionless.
        label : str, optional
            Display text. Defaults to `name`.
        dtype : str, optional
            `"auto"` (default) keeps the type of `data`. Or store as one of `float32`,
            `float64`, `int8`…`int64`, `uint8`…`uint64`, `complex64`, `complex128`, `bool`.
            The conversion must not lose information: floats stored as integers must be whole
            numbers in range, integers must fit the smaller type, `bool` needs 0/1 data, and
            complex data needs a complex type.
        shape : tuple of int, optional
            The shape of one data point, like numpy: `(3,)` for a vector of 3, `(2, 2)` for a
            matrix. Default `()`: one number. `data`'s last dimensions must have this shape.
            The value describes its data point (`point_shape`, `elements`, `point_labels`);
            the file stores them on the value (format 3.0): only swept axes are axes.
        elements : list, optional
            The text of each position in a data point: one list for a vector
            (`["u", "v", "w"]`), one list per dimension for more (`[["I", "Q"], ["I", "Q"]]`;
            `None` leaves a dimension numbered).
        point_labels : list of str, optional
            A name for each dimension of a data point (`["row", "column"]`; `None` leaves one
            unnamed): plots say "Covariance row". Default: none.
        categories : list of str, optional
            What the value's numbers stand for: number k is `categories[k]` (`["ground",
            "excited"]`: 0 is ground, 1 excited). The data must be whole numbers 0 … n−1 (NaN
            for not measured). Plots, read-outs and tables show the names.

        Returns
        -------
        Value
            The new value.

        Raises
        ------
        LBDError
            Invalid or used name; number of axes and `shape` don't match `data.ndim`; unknown or
            repeated axis; a dimension's size differs from its axis length; the data point's
            shape differs from `shape`; `elements` or `point_labels` of the wrong length;
            non-numeric or masked data; unknown `dtype`; or a conversion to
            `dtype` that would change the numbers.
        TypeError
            `axes`, `unit`, `label` or `dtype` has the wrong type (e.g. a dict for `axes`).

        Warns
        -----
        LBDWarning
            Long double data stored as float64 / complex128.

        Examples
        --------
        >>> d.add_value("S21", s21, axes=["power", "freq"])
        >>> d.add_value("trace", v, axes="t", unit="V")
        >>> d.add_value("mask", v > 0.5, axes="t")                 # stored as bool
        >>> d.add_value("raw", counts, axes="t", dtype="float32")  # force a type
        >>> d.add_value("fit_Q", 12345.6)                          # scalar, no axes
        >>> d.add_value("bloch", b, axes="amp", shape=(3,), elements=["x", "y", "z"])   # (n_amp, 3)
        >>> d.add_value("cov", c, axes="amp", shape=(2, 2), elements=[["I", "Q"], ["I", "Q"]],
        ...             point_labels=["row", "column"])                              # (n_amp, 2, 2)
        """
        self._check_new_name(name)
        unit = _check_text(unit, "unit")
        label = name if label is None else _check_text(label, "label")
        if not isinstance(dtype, str):
            raise TypeError(f"dtype must be a string such as 'float32' or 'auto', not {type(dtype).__name__}")
        from . import groups

        dims = groups.dimensions(self, _axes_argument(axes), f"value '{name}'")
        axes_list = [a for dim in dims for a in dim]
        point = _check_shape(shape, name)
        measured = None
        placeholder = None
        if data is None:                      # filled later by write: "not measured yet"
            kind = "float64" if dtype == "auto" else dtype
            if kind not in _ALLOWED_DTYPES:
                raise LBDError(f"value '{name}': unknown dtype {dtype!r}; use one of {', '.join(_ALLOWED_DTYPES)}", cause=YOUR_ACTION)
            full = tuple(groups.dim_length(self, dim) for dim in dims) + point
            fill = np.nan if kind.startswith(("float", "complex")) else 0
            if kind not in ("float32", "float64", "complex64", "complex128"):
                measured = np.zeros(full, dtype=bool)
            if self._placeholders is not None:   # lbd.Writer: the data lives in the file
                placeholder = np.broadcast_to(np.array(fill, dtype=kind), full)
                measured = None if measured is None else np.broadcast_to(np.False_, full)
            else:
                data = np.full(full, fill, dtype=kind)
            dtype = "auto"
        arr = placeholder if placeholder is not None else _coerce_value(data, dtype, name)
        nd = len(dims)
        shown = [",".join(dim) if len(dim) > 1 else dim[0] for dim in dims]
        if nd + len(point) != arr.ndim:
            if nd < arr.ndim and not point:
                raise LBDError(
                    f"value '{name}' has {arr.ndim} dimension(s) but {nd} were given: {shown}; if each data "
                    f"point holds several numbers, say so with shape={tuple(arr.shape[nd:])}", cause=YOUR_ACTION)
            raise LBDError(
                f"value '{name}' has {arr.ndim} dimension(s) {tuple(arr.shape)}, but its axes {shown} "
                f"and shape={point} make {nd + len(point)}", cause=YOUR_ACTION)
        growing = [dim[0] for dim in dims if self.axes[dim[0]].grows]
        if growing and dims[0][0] != growing[0] or len(growing) > 1:
            raise LBDError(f"value '{name}': a growing axis must be its first axis, and only one "
                           f"(here {axes_list}, growing {growing})", cause=YOUR_ACTION)
        for i, dim in enumerate(dims):
            n = groups.dim_length(self, dim)
            if n != arr.shape[i]:
                hint = (f"; the value's axes come first, then the data point (e.g. use `.T`)"
                        if point and arr.shape[-len(point):] != point else "")
                if groups.is_group_dim(self, dim):
                    what = f"the level {shown[i]} of group '{self.axes[dim[0]].group}' has {n} points"
                else:
                    what = f"axis '{dim[0]}' has length {n}"
                raise LBDError(f"value '{name}': dimension {i} has size {arr.shape[i]} but {what}{hint}", cause=YOUR_ACTION)
        if point and tuple(arr.shape[nd:]) != point:
            raise LBDError(f"value '{name}': its data points have shape {tuple(arr.shape[nd:])}, "
                           f"not shape={point}", cause=YOUR_ACTION)
        named = _value_elements(elements, point, name)
        labels = _point_labels(point_labels, point, name)
        cats = None if categories is None else _check_categories(categories, None if placeholder is not None else arr, name)
        value = Value(name, arr, axes_list, unit=unit, label=label, shape=arr.shape, dtype=str(arr.dtype),
                      dims=dims, point_shape=point, elements=named, point_labels=labels, measured=measured,
                      categories=cats)
        value._owner = self
        self.values[name] = value
        if placeholder is not None:
            self._placeholders.add(name)
        return value

    def write(self, names: Optional[Mapping[str, Any]] = None, *, parent: Any = None, **more: Any) -> Any:
        """Put measured data into values made by `add_value`: a point, a trace, a whole map, or
        several values at once, at the place the axes say.

        Each name is an axis or a value (as keywords, or in the dict `names` for a name that
        can't be a keyword, e.g. `d.write({"if": 3}, S21=z)`):

        - a **fixed axis**: an index (`power=3`), or one of its elements (`state="excited"`);
        - a **growing axis** (`add_axis(..., grows=True)`): its coordinate (`time=12.5`), or an
          array of them, adding as many points;
        - an **axis of a group** (`add_axis(..., group=...)`): its coordinate, or an array of
          them for several points. The group's axes are given outer first (`A=3, B=25`); the
          same coordinates are the same point (found, or added). Coordinates are compared
          exactly; a new point that differs from one already there only by rounding gives a
          warning;
        - a **value**: its data, shaped as the value's dimensions that weren't given (and its
          data point, always whole), in order: a point is one number, a trace at `power=3` of
          `S21[power, freq]` is one number per frequency; n points of a group, n entries.

        Writing again to the same place replaces the data there. In a file opened with
        [`lbd.open(path, "r+")`][lbd.open] the data goes into the file at once, and measured data
        is write-once: writing into points never measured (NaN, or `measured` False) is
        allowed, writing over measured points is refused unless the file was opened with
        `overwrite=True` (then the file notes it in [`edited`][lbd.Dataset.edited]).

        Parameters
        ----------
        parent : int or array of int, optional
            Instead of the outer coordinates: the index of the outer point, as an earlier
            `write` returned it (`i = d.write(A=3)`, then `d.write(parent=i, B=25, f=x)`). No
            lookup, and exact even when coordinates are computed with rounding.

        Returns
        -------
        int, numpy.ndarray, dict or None
            When axes of a group are given: the index of the point at the deepest level given
            (an array for several points), for `parent=`. With several groups, a dict by
            group name. `None` when no group is involved.

        Raises
        ------
        LBDError
            An unknown name; no value (and no group point) given; a position out of range or an
            unknown element; a position for an axis a value doesn't lie on; a growing axis
            without its coordinate; an inner axis of a group without its outer ones (or
            `parent=`); NaN or inf as a coordinate; data of another shape than the place needs
            (the message says which); complex data for a real value, or numbers an integer or
            boolean value can't hold exactly.

        Warns
        -----
        LBDWarning
            A new point's coordinate differs from one already there (under the same outer
            point) only by rounding, e.g. 0.30000000000000004 next to 0.3.

        Examples
        --------
        >>> d.write(power=i, S21=trace)                    # a trace
        >>> d.write(power=i, freq=j, S21=z, T=t)           # a point, and T at power i
        >>> d.write(time=12.5, T=4.2)                      # a row of a growing axis
        >>> d.write(A=3, B=[15, 25, 35], f=[x1, x2, x3])   # 3 points of a group A → B
        >>> i = d.write(A=3)                               # an outer point, then under it:
        >>> d.write(parent=i, B=25, f=x)
        """
        if self._source is not None:
            from . import lazy

            lazy.check_change(self, "write")
        plan = self._plan_write(names, more, parent)
        if self._source is not None and (plan["grow"] is not None or plan["levels"]):
            raise LBDError(f"{self._source.path.name} is opened with lbd.open: write puts data at points that exist; "
                           "to add points (a growing axis, a group's new points) use lbd.load, or lbd.Writer", cause=YOUR_ACTION)
        self._apply_write(plan)
        return plan["result"]

    def _plan_write(self, names: Optional[Mapping[str, Any]], more: Mapping[str, Any],
                    parent: Any = None) -> Dict[str, Any]:
        """Check a write against the dataset's shapes; returns what to put where (data not
        needed: `lbd.Writer` uses the same plan). Nothing is changed."""
        from . import groups

        given: Dict[str, Any] = {}
        if names is not None:
            if not isinstance(names, Mapping):
                raise TypeError(f"write: the first argument must be a dict of names, not {type(names).__name__}")
            given.update(names)
        for k, v in more.items():
            if k in given:
                raise LBDError(f"write: '{k}' is given twice", cause=YOUR_ACTION)
            given[k] = v
        unknown = [k for k in given if k not in self.axes and k not in self.values]
        if unknown:
            raise LBDError(f"write: no axis or value named {unknown}; axes: {list(self.axes)}, values: {list(self.values)}", cause=YOUR_ACTION)
        values = {k: v for k, v in given.items() if k in self.values}
        positions = {k: v for k, v in given.items() if k in self.axes}
        in_groups = {a: x for a, x in positions.items() if self.axes[a].group is not None}
        if not values and not in_groups:
            raise LBDError("write: give at least one value with its data, e.g. write(power=3, S21=trace)", cause=YOUR_ACTION)
        if parent is not None and not in_groups:
            raise LBDError("write: parent= names an outer point of a group; give the next axes of that group with it, "
                           "e.g. write(parent=i, B=25, f=x)", cause=YOUR_ACTION)
        points = groups.plan_points(self, in_groups, parent) if in_groups else {}
        growing = [a for a in positions if self.axes[a].grows]
        if len(growing) > 1:
            raise LBDError(f"write: one growing axis at a time, not {growing}", cause=YOUR_ACTION)
        grow = None
        if growing:
            g = growing[0]
            coords = np.asarray(positions[g], dtype=float)
            if coords.ndim > 1 or not np.all(np.isfinite(coords)):
                raise LBDError(f"write: '{g}' takes a coordinate or a 1-D array of them, finite numbers", cause=YOUR_ACTION)
            grow = (g, coords)
        index_of: Dict[str, int] = {}
        for a, x in positions.items():
            if self.axes[a].grows or a in in_groups:
                continue
            index_of[a] = self._position(a, x)
        puts = []
        for name, data in values.items():
            v = self.values[name]
            for a in positions:
                if a not in v.axes:
                    raise LBDError(f"write: '{name}' doesn't lie on '{a}' (its axes: {v.axes})", cause=YOUR_ACTION)
            index, shape = [], []
            for dim in v.dims:
                a = dim[0]
                ax = self.axes[a]
                if groups.is_group_dim(self, dim):
                    p = points.get(ax.group)
                    if p is None:                          # every point of the level
                        index.append(slice(None))
                        shape.append(groups.dim_length(self, dim))
                        continue
                    if p["depth"] != dim[-1]:
                        missing = list(dim[dim.index(p["depth"]) + 1:])
                        raise LBDError(f"write: '{name}' lies on the points of {', '.join(dim)}: give {missing} too", cause=YOUR_ACTION)
                    index.append(p["index"])
                    if p["n"] is not None:
                        shape.append(p["n"])
                elif ax.grows:
                    if grow is None or grow[0] != a:
                        raise LBDError(f"write: '{name}' lies on the growing axis '{a}': give its coordinate "
                                       f"({a}=…), which adds a point", cause=YOUR_ACTION)
                    start, n = len(ax.data), grow[1].size
                    if grow[1].ndim == 0:
                        index.append(start)
                    else:
                        index.append(slice(start, start + n))
                        shape.append(n)
                elif a in index_of:
                    index.append(index_of[a])
                else:
                    index.append(slice(None))
                    shape.append(len(ax.data))
            index += [slice(None)] * len(v.point_shape)       # a data point is always given whole
            shape += list(v.point_shape)
            arr = np.asarray(data)
            if arr.shape != tuple(shape) and not (arr.size == 1 and shape == []):
                given_axes = [a for a in v.axes if a in positions]
                left = [",".join(dim) for dim in v.dims if not any(a in positions for a in dim)
                        or (groups.is_group_dim(self, dim) and points.get(self.axes[dim[0]].group, {}).get("n"))]
                left += [f"a data point of shape {v.point_shape}"] if v.point_shape else []
                raise LBDError(f"write: '{name}' at {given_axes or 'every place'} needs data of shape {tuple(shape)} "
                               f"({', '.join(left) or 'one number'}), not {arr.shape}", cause=YOUR_ACTION)
            puts.append((name, tuple(index), _check_fits(arr.reshape(shape) if arr.size == 1 and shape == [] else arr,
                                                         v.dtype, name)))
        levels = [(a, np.asarray(cs), None if self.axes[a].parent is None else np.asarray(ps, dtype=np.int64))
                  for p in points.values() for a, cs, ps in p["new"]]
        result = None
        if len(points) == 1:
            result = next(iter(points.values()))["index"]
        elif points:
            result = {g: p["index"] for g, p in points.items()}
        return {"grow": grow, "levels": levels, "puts": puts, "result": result}

    def _position(self, axis: str, x: Any) -> int:
        """An index of a fixed axis, from an index or one of its elements."""
        ax = self.axes[axis]
        n = len(ax.data)
        if isinstance(x, str):
            if ax.elements is None or x not in ax.elements:
                raise LBDError(f"write: '{axis}' has no element {x!r}"
                               + (f"; its elements: {ax.elements}" if ax.elements else "; give an index"), cause=YOUR_ACTION)
            return ax.elements.index(x)
        if isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)):
            raise LBDError(f"write: '{axis}' takes one position: an index (0 … {n - 1})"
                           + (" or one of its elements" if ax.elements else "") + f", not {x!r}", cause=YOUR_ACTION)
        if not -n <= int(x) < n:
            raise LBDError(f"write: index {int(x)} is out of range for '{axis}' (it has {n} points: 0 … {n - 1})", cause=YOUR_ACTION)
        return int(x) % n

    def _apply_write(self, plan: Dict[str, Any]) -> None:
        from . import groups

        if plan["grow"] is not None:
            g, coords = plan["grow"]
            k = max(coords.size, 1)
            ax = self.axes[g]
            ax.data = groups.grown(self, ("axis", g), np.asarray(ax.data), 0, k, np.atleast_1d(coords), coords.dtype)
            self._extend_values(g, k)
        self._grow_levels(plan)
        for a, coords, _ in plan.get("levels", ()):
            self._extend_values(a, len(coords))
        for name, index, arr in plan["puts"]:
            v = self.values[name]
            if v.data is None:
                raise LBDError(f"write: value '{name}' was not loaded; load the file without `values=`", cause=YOUR_ACTION)
            v.data[index] = arr
            if v.measured is not None:
                v.measured[index] = True

    def _grow_levels(self, plan: Dict[str, Any]) -> None:
        """Add a write's new group points to their levels (coordinates, parents, lookups);
        warn about a new point that differs from one already there only by rounding."""
        from . import groups

        near = []
        for a, coords, parents in plan.get("levels", ()):
            ax = self.axes[a]
            start, k = len(ax.data), len(coords)
            lk = self._lookups.get(a)
            ax.data = groups.grown(self, ("axis", a), np.asarray(ax.data), 0, k, coords, coords.dtype)
            if parents is not None:
                ax.parent = groups.grown(self, ("parent", a), np.asarray(ax.parent), 0, k, parents)
            if lk is not None and lk.n == start:
                for i, (c, p) in enumerate(zip(coords.tolist(), [-1] * k if parents is None else parents.tolist())):
                    other = lk.add(p, float(c), start + i)
                    if other is not None and coords.dtype.kind == "f":
                        near.append((a, c, other))
        if near:
            shown = "; ".join(f"{a} = {c!r} is a new point next to {o!r}" for a, c, o in near[:3])
            _warn(f"write: {shown}{' …' if len(near) > 3 else ''}. Coordinates are compared exactly: round the "
                  "coordinate, or write with parent= (the index write returned)", cause=YOUR_ACTION)

    def _extend_values(self, axis: str, k: int) -> None:
        """`k` points were added to `axis` (a growing axis, or a group's level): every value on
        it grows along that dimension, the new points not measured (NaN, or a `measured` mask)."""
        from . import groups

        for v in self.values.values():
            for pos, dim in enumerate(v.dims):
                if dim[-1] != axis:
                    continue
                if v.data is None:
                    raise LBDError(f"write: value '{v.name}' was not loaded", cause=YOUR_ACTION)
                if not v.dtype.startswith(("float", "complex")) and v.measured is None:
                    v.measured = np.ones(np.shape(v.data), dtype=bool)
                v.data = groups.grown(self, ("value", v.name), np.asarray(v.data), pos, k, groups.fill_for(v.dtype))
                if v.measured is not None:
                    v.measured = groups.grown(self, ("measured", v.name), np.asarray(v.measured), pos, k, False)
                v.shape = v.data.shape

    def _check_new_name(self, name: str) -> None:
        _check_name(name)
        if name in self.axes or name in self.values or name in self.groups:
            raise LBDError(f"name '{name}' is already used by an axis, group or value", cause=YOUR_ACTION)

    # ---- reading values on groups -----------------------------------------

    def coords(self, value: str) -> Dict[str, np.ndarray]:
        """Each point's coordinates of a value: as [`Value.coords`][lbd.Value.coords]."""
        return self._value(value).coords()

    def rows(self, value: str, by: str) -> Iterator[tuple]:
        """A value row by row: as [`Value.rows`][lbd.Value.rows]."""
        return self._value(value).rows(by)

    def to_dense(self, value: str, round: Optional[int] = None, rtol: Optional[float] = None,
                 atol: Optional[float] = None, limit: Optional[int] = 10 ** 8) -> "Dataset":
        """A value as a full rectangle: as [`Value.to_dense`][lbd.Value.to_dense]."""
        return self._value(value).to_dense(round=round, rtol=rtol, atol=atol, limit=limit)

    def _value(self, name: str) -> Value:
        if name not in self.values:
            raise KeyError(f"no value named {name!r}; values: {list(self.values)}")
        v = self.values[name]
        v._owner = self
        return v

    # ---- access ---------------------------------------------------------

    def close(self) -> None:
        """Close the file of a dataset opened with [`lbd.open`][lbd.open]: what was read stays
        usable; reading more is refused. Nothing to do for a loaded dataset."""
        if self._source is not None:
            self._source.close()

    def __enter__(self) -> "Dataset":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def __getitem__(self, name: str) -> Union[Axis, Value]:
        if name in self.values:
            return self.values[name]
        if name in self.axes:
            return self.axes[name]
        raise KeyError(f"no axis or value named {name!r}; values: {list(self.values)}, axes: {list(self.axes)}")

    def __contains__(self, name: object) -> bool:
        return name in self.values or name in self.axes

    def __repr__(self) -> str:
        lines = [f"<lbd.Dataset {self.title!r}>"]
        for g in self.groups.values():
            lines.append(f"  group {g.name}: {' → '.join(g.order)}")
        for a in self.axes.values():
            where = f" (group {a.group})" if a.group else ""
            lines.append(f"  axis  {a.name}[{len(a)}]{where} {a.unit}".rstrip())
        for v in self.values.values():
            dims = ",".join(v.axes)
            point = f" point {v.point_shape}" if v.point_shape else ""
            lines.append(f"  value {v.name}({dims}){point} {v.dtype} {v.unit}".rstrip())
        return "\n".join(lines)

    # ---- saving ---------------------------------------------------------

    def save(self, path: Optional[PathLike] = None, compression: Optional[str] = None,
             dry_run: bool = False, *, overwrite: bool = False) -> "SaveReport":
        """Write the dataset to an `.lbd` file.

        Everything is checked again first, also axes, values and attributes changed by hand
        after `add_axis` / `add_value`. The file is written under a temporary name
        (`~<name>.lbd.<pid>.tmp`), forced to the disk and then renamed, so LBD Viewer or another
        program never sees a half-written file, and a crash or a power cut leaves the old file or
        the new one, never half of one. If writing fails, the temporary file is removed and an existing file
        at `path` is left untouched. Sets `writer` and `path`, and `created` if it wasn't set
        (the time of this first save); a `created` that is set, also one read by `load`, is
        written unchanged. Gives the dataset its `id` at the first save; saving to another
        file than the one it was loaded from or last saved to gives a new `id`, the old one
        becoming `parent_id` (the new file is a new measurement made from that one).

        Parameters
        ----------
        path : str or path-like
            File to write. Use the `.lbd` extension (other extensions give a warning). An
            existing file is replaced when its measured data stays as it is (see `overwrite`),
            except the file this dataset was loaded from (or last saved to) when another
            program or LBD Viewer changed it since (its size, or its time and content): then
            both are kept, this one saved as `name (2).lbd` (the next free number) with a
            warning, and later saves to `path` go there too.
        compression : {None, "gzip"}, optional
            `"gzip"` compresses arrays of 1024 elements or more (lossless, level 4). All readers
            decompress transparently.
        dry_run : bool, optional
            Write nothing: the report's `problems` list what `check` finds, whether the
            folder exists, can be written and has room, and (a quick look, without reading
            the data) whether an existing file's axes or values would change.
        overwrite : bool, optional
            **Measured data is write-once.** Saving onto an existing file is refused (nothing
            is written, the file stays as it was) when it would change the file's measured
            data: a measured point's number (NaN equals NaN), a measured point made
            unmeasured, a value or axis removed, points dropped, an axis's coordinates, a
            value's `axes`, a group's order or its points' parents, a unit, an axis's
            `elements` or a value's `categories`. It is the same when another file happens to
            have that name. Allowed without `overwrite`: filling points never measured (NaN,
            or `measured` False), a new value, more points on an axis, and title,
            description, metadata, display names, saved view and labels. `overwrite=True`
            replaces the data, and the file notes it in [`edited`][lbd.Dataset.edited] (when,
            which program, what changed). It also replaces an existing file that can't be
            read as an LBD file. A save to a new name, `lbd.Writer(..., mode="w")` and
            `lbd.recover` don't need it.

        Returns
        -------
        SaveReport
            The path written (a `pathlib.Path`), with `left_out`: the settings left out.

        **A save never loses the data.** A setting that can't be stored (metadata changed by
        hand to `None`, a `plot` changed to have unknown keys) is left out with an
        `LBDWarning` naming it; everything else is saved, and its text is kept in the file's
        `/extra/not_saved`. Data that can't make a valid file (a value whose shape no longer
        matches its axes) is written as it is to `name.lbd.rescue`, and `LBDError` names that
        file: [`lbd.recover`][lbd.recover] reads it back. Use [`check`][lbd.Dataset.check]
        before measuring to see such problems early.

        Raises
        ------
        LBDError
            Data that can't make a valid file (kept in `name.lbd.rescue`), a value read
            without its data, an invalid `compression`. The save would change an existing
            file's measured data: "sweep.lbd already holds measured data, and this save would
            change it (values/S21; axes/power). Save to a new name, e.g. d.save("sweep
            fixed.lbd"), or if you mean to replace the measured data: d.save("sweep.lbd",
            overwrite=True)". An existing file that isn't an LBD file ("… exists and can't be
            read as an LBD file; overwrite=True replaces it"), or that HDF5 marks as open for
            writing ([`lbd.recover`][lbd.recover] repairs it).
        LBDFileError
            (an `OSError` and an `LBDError`) the file couldn't be written, in words: "the disk is
            full (… free; … needed)", the file or its folder "is read-only" (a read-only file is
            refused before anything is written), or, on Windows, it "is open in <program>"
            (another program keeps it open, e.g. LBD Viewer reading it, a sync client: `save`
            waits up to 3 s for it; this one is also a `PermissionError`). Nothing was replaced
            then. The folder "doesn't exist" (also a `FileNotFoundError`): said before anything
            is written.
        OSError
            Other file-system problems.

        Warns
        -----
        LBDWarning
            The extension isn't `.lbd`; the file changed since it was loaded, so this was saved
            as `name (2).lbd` (the report's path says where).

        Examples
        --------
        >>> d.save("sweep.lbd")
        >>> d.save("big.lbd", compression="gzip")
        >>> d.save("sweep.lbd", overwrite=True)     # replace measured data on purpose
        """
        if self._source is not None:               # opened with lbd.open
            from . import lazy

            if lazy.check_change(self, "save", path):
                return lazy.save_in_place(self)
        if path is None:
            raise LBDError("save needs a path, e.g. d.save('sweep.lbd')", cause=YOUR_ACTION)
        path = Path(path)
        if path.name.lower().endswith(WRITING_SUFFIX):
            raise LBDError(f"{path.name}: a '{WRITING_SUFFIX}' file is written only by lbd.Writer; "
                           "save to the .lbd name", cause=YOUR_ACTION)
        if path.suffix.lower() != ".lbd":
            _warn(f"{path.name}: LBD files should use the .lbd extension", cause=YOUR_ACTION)
        if compression not in (None, "gzip"):
            raise LBDError(f"compression must be None or 'gzip', not {compression!r}", cause=YOUR_ACTION)
        if not isinstance(overwrite, (bool, np.bool_)):
            raise TypeError(f"overwrite must be True or False, not {overwrite!r}")
        if dry_run:
            return self._dry_run(path, bool(overwrite))
        try:
            self._check_complete()
        except (LBDError, TypeError) as e:
            if not self._rescuable():
                raise
            rescue = _rescue(self, path, e)
            raise LBDError(f"{path.name} was not saved: {e}. Everything given is kept in {rescue.name}; "
                           f"lbd.recover({str(rescue)!r}) reads it back, to fix and save.", cause=THE_COMPUTER) from e
        s = self._settings()
        left = s["left_out"]
        plot_json, style_json, style_name = s["plot"], s["style"], s["style_name"]
        mpl = None
        if (plot_json is not None or style_json is not None or style_name is not None or self.style_base is not None
                or self.style_base_older):
            mpl = _matplotlib_version() or self.matplotlib

        created = s["created"]
        writer = program_name()
        recovered_by = None
        if getattr(self, "_recovering", False):    # lbd.recover: the program that measured stays the writer
            recovered_by, writer = writer, self.writer or writer
        from . import _durable

        asked = path
        if self._saved_as is not None and _same_target(path, self._saved_as[0]):
            path = self._saved_as[1]                   # a save that went to "name (2).lbd": its own file now
        own = path
        ident, parent = self._id, self._parent_id
        if ident is None:
            ident = new_uuid7()
        elif self.path is not None and not _same_target(self.path, path):
            ident, parent = new_uuid7(), ident        # another file: a new measurement made from this one

        def changed_meanwhile() -> bool:
            return (self._source is None and self._seen is not None and self.path is not None
                    and _same_target(self.path, path) and path.is_file() and _durable.changed_since(path, self._seen))
        from .writer import _free_name
        if changed_meanwhile():                        # by another program or LBD Viewer: both kept
            path = _free_name(path)
        why = _durable.cant_write(path)                # a read-only file: refused before anything is written
        if why is not None:
            raise why
        tmp = _durable.temporary_name(path)
        try:
            with h5py.File(tmp, "w") as f:
                self._write(f, compression, created, writer, plot_json, style_json, style_name, mpl,
                            meta=s["meta"], title=s["title"], description=s["description"])
                f.attrs["id"] = ident
                if parent is not None:
                    f.attrs["parent_id"] = parent
                if recovered_by is not None:
                    f.attrs["recovered_by"] = recovered_by
                _write_kept(f, self, path)
                if left:                                   # their text, so nothing is lost
                    g = f.require_group("extra").require_group("not_saved")
                    for item in left:
                        g.attrs[item.where.replace("/", ".")] = f"{item.value}  ({item.reason})"
            edited = _protect_existing(tmp, path, bool(overwrite), self._edited)   # plan 31: refused, or the note
            _crash.point("save.tmp_written")
            if not _replace(tmp, path, changed_meanwhile):   # looked at once more: changed while the new file was written
                path = _free_name(path)
                _replace(tmp, path)
            _crash.point("save.renamed")
        except OSError as e:
            if isinstance(e, LBDError) or getattr(e, "lbd_refused", False):   # LBD's own words (the rename,
                raise                                  # LBD Viewer's file watcher refusing a plugin) as they are
            why = _durable.cant_write(path, _data_bytes(self), e)     # a full disk, a read-only folder
            if why is None:
                raise
            raise why from e
        finally:
            if tmp.exists():
                tmp.unlink()
        if left:
            _warn(f"{path.name} was saved without {', '.join(i.where for i in left)}: "
                  + "; ".join(i.reason if i.reason.startswith((i.where, "metadata '")) else f"{i.where}: {i.reason}" for i in left)
                  + ". What they held is in the file's /extra/not_saved; fix them and save again.", cause=YOUR_ACTION)
        _warn_major_raised(self, path)
        report = SaveReport(path)
        report.left_out = left
        if self._source is not None:               # a copy of an opened file: this one stays as it is
            return report
        if not _same_target(path, own):
            _warn(f"{own.name} changed since it was loaded (by another program, or LBD Viewer), so this was saved "
                  f"as {path.name}. Both are kept; compare them, then delete the one you don't need.", cause=THE_COMPUTER)
            self._saved_as = (asked, path)
        self._created, self.writer, self.path = created, writer, path
        self._id, self._parent_id = ident, parent
        self._edited = edited
        if recovered_by is not None:
            self._recovered_by = recovered_by
        self._seen = _durable.file_version(path)
        return report

    def check(self) -> List["Problem"]:
        """What a save would refuse or leave out, without writing anything: a list of problems
        (`where`, `what`, `fix`), empty if everything can be saved. Never raises.

        Run it before a long measurement, with the axes, values and settings given.

        Examples
        --------
        >>> for p in d.check():
        ...     print(p)
        """
        problems: List[Problem] = []
        try:
            self._check_complete()
        except (LBDError, TypeError) as e:
            problems.append(Problem("data", str(e), "fix it before saving; a save would keep the data in "
                                    "name.lbd.rescue and raise"))
        except Exception as e:                      # noqa: BLE001 - check() never raises
            problems.append(Problem("data", f"{type(e).__name__}: {e}", "fix it before saving"))
        for item in self._settings()["left_out"]:
            problems.append(Problem(item.where, item.reason, "change or remove it; a save would leave it out"))
        return problems

    def _dry_run(self, path: Path, overwrite: bool = False) -> "SaveReport":
        """save(dry_run=True): `check`, whether the folder exists, can be written and has room,
        and whether an existing file's axes or values would change (structure only)."""
        import shutil

        problems = self.check()
        if path.is_file() and not overwrite:
            problems.extend(self._existing_problems(path))
        folder = path.parent if str(path.parent) else Path(".")
        if not folder.is_dir():
            problems.append(Problem("path", f"the folder {folder} doesn't exist", "make it, or save elsewhere"))
        elif not os.access(folder, os.W_OK):
            problems.append(Problem("path", f"the folder {folder} can't be written", "save elsewhere"))
        else:
            need = sum(np.asarray(x.data).nbytes for x in [*self.axes.values(), *self.values.values()]
                       if x.data is not None and not hasattr(x.data, "_source"))
            free = shutil.disk_usage(folder).free
            if free < need * 1.1 + 2**20:
                problems.append(Problem("path", f"the disk has {free / 2**20:.0f} MB free; the file needs about "
                                        f"{need / 2**20:.0f} MB", "free some room, or save elsewhere"))
        report = SaveReport(path)
        report.problems = problems
        return report

    def _existing_problems(self, path: Path) -> List["Problem"]:
        """dry_run: what a save onto the existing `path` would refuse, from the structure (the
        data is compared only by the save itself)."""
        from . import _protect, lazy

        try:
            with _quiet(LBDWarning):
                old = lazy.open(path)
        except (OSError, LBDError) as e:
            return [Problem("path", f"{path.name} exists and can't be read as an LBD file ({e})",
                            "save to a new name, or pass overwrite=True to replace it")]
        try:
            changed, _ = _protect.structure_changes(old, self)
        except Exception as e:                      # noqa: BLE001 - dry_run never raises
            changed = [f"({type(e).__name__}: {e})"]
        finally:
            old.close()
        if not changed:
            return []
        return [Problem("path", f"{path.name} already holds measured data, and this save would change it "
                        f"({_protect.shown(changed)})",
                        "save to a new name, or if you mean to replace the measured data: overwrite=True")]

    def _rescuable(self) -> bool:
        """Whether every axis and value has its data here (not a value read without it)."""
        return all(getattr(x, "data", None) is not None and not hasattr(x.data, "_source")
                   for x in [*self.axes.values(), *self.values.values()])

    def _settings(self) -> Dict[str, Any]:
        """The settings as they are written, each checked; those that can't be stored are left
        out (`left_out`: where, their text, why)."""
        left: List[LeftOut] = []

        def text(where: str, value: Any, fallback: str) -> str:
            if isinstance(value, str):
                return value
            left.append(LeftOut(where, _full_text(value), f"{where} must be text, not {type(value).__name__}"))
            return fallback

        def checked(where: str, value: Any, check: Any) -> Any:
            if value is None:
                return None
            try:
                return check(value)
            except (LBDError, TypeError) as e:
                left.append(LeftOut(where, _full_text(value), str(e)))
                return None

        out: Dict[str, Any] = {"title": text("title", self.title, ""),
                               "description": text("description", self.description, "")}
        if self.created is not None and self.created == self._created_read:
            created = self.created                  # as the file had it, also a text that isn't ISO (spec §1.1)
        else:
            created = checked("created", self.created, _created_text)
        out["created"] = created or _dt.datetime.now().astimezone().isoformat(timespec="seconds")
        out["plot"] = (checked("plot", self.plot, lambda v: _plot_json(v, "plot", self._plot_unknown))
                       if self.plot is not None else _view_json(self))
        out["style"] = (checked("style", self.style, lambda v: _style_json(v, "style"))
                        if self.style is not None else _own_style_json(self))
        out["style_name"] = checked("style_name", self.style_name, _check_style_name)
        with h5py.File(f"lbd-meta-check-{id(self)}", "w", driver="core", backing_store=False) as scratch, \
                _quiet(LBDWarning):        # said once, when the file is written
            if isinstance(self.meta, Mapping):
                out["meta"] = _storable_meta(self.meta, "meta", scratch, left)
            else:
                left.append(LeftOut("meta", _full_text(self.meta), f"meta must be a dict, not {type(self.meta).__name__}"))
                out["meta"] = {}
        out["left_out"] = left
        return out

    def _check_complete(self, live: bool = False) -> None:
        """Check the whole dataset before writing, including parts changed by hand (`live`: for
        lbd.Writer, whose growing axes start empty)."""
        _check_text(self.title, "title")
        _check_text(self.description, "description")
        for key, a in self.axes.items():
            if not isinstance(a, Axis):
                raise LBDError(f"axes['{key}'] is a {type(a).__name__}, not an lbd.Axis", cause=YOUR_ACTION)
            if a.name != key:
                raise LBDError(f"axes['{key}'] is named '{a.name}'; the key and the name must match", cause=YOUR_ACTION)
            _check_name(a.name)
            _check_text(a.unit, f"axis '{key}' unit")
            _check_text(a.label, f"axis '{key}' label")
            arr = np.asarray(a.data)
            if a.grows and arr.size == 0:
                if live:
                    continue
                raise LBDError(f"the growing axis '{key}' has no points yet; write some before saving", cause=YOUR_ACTION)
            if a.group is not None:
                self._check_group_axis(key, a, arr)
                continue
            if arr.ndim != 1 or arr.size == 0 or arr.dtype.kind not in "iuf":
                raise LBDError(f"axis '{key}' must hold 1-D, non-empty real numbers; got {arr.dtype} {arr.shape}", cause=YOUR_ACTION)
            if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
                raise LBDError(f"axis '{key}' contains NaN or inf", cause=YOUR_ACTION)
            if a.elements is not None:
                _check_elements(a.elements, arr.size, f"axis '{key}'")
        for key, g in self.groups.items():
            if not isinstance(g, Group) or g.name != key:
                raise LBDError(f"groups['{key}'] must be an lbd.Group named '{key}'", cause=YOUR_ACTION)
            _check_name(key)
            if key in self.axes or key in self.values:
                raise LBDError(f"'{key}' is used by a group and an axis or value", cause=YOUR_ACTION)
            for a in g.order:
                if a not in self.axes or self.axes[a].group != key:
                    raise LBDError(f"group '{key}' lists '{a}', which isn't an axis of that group", cause=YOUR_ACTION)
        from . import groups

        for key, v in self.values.items():
            if not isinstance(v, Value):
                raise LBDError(f"values['{key}'] is a {type(v).__name__}, not an lbd.Value", cause=YOUR_ACTION)
            if v.name != key:
                raise LBDError(f"values['{key}'] is named '{v.name}'; the key and the name must match", cause=YOUR_ACTION)
            _check_name(v.name)
            if key in self.axes:
                raise LBDError(f"'{key}' is used by an axis and a value", cause=YOUR_ACTION)
            _check_text(v.unit, f"value '{key}' unit")
            _check_text(v.label, f"value '{key}' label")
            if v.data is None:
                raise LBDError(f"value '{key}' was not loaded; load the file without `values=` to re-save it", cause=YOUR_ACTION)
            arr = v.data if hasattr(v.data, "_source") else np.asarray(v.data)    # lazy.OnDisk: not read
            if arr.dtype.kind not in "biufc" or                     str(_normalize_dtype(np.empty(0, arr.dtype), key, quiet=True).dtype) not in _ALLOWED_DTYPES:
                raise LBDError(f"value '{key}' has unsupported dtype {arr.dtype}", cause=YOUR_ACTION)
            point = tuple(v.point_shape)
            dims = groups.dimensions(self, list(v.axes), f"value '{key}'")
            if [tuple(dim) for dim in v.dims] != dims:
                raise LBDError(f"value '{key}': dims={v.dims} doesn't match its axes {v.axes} (they make {dims})", cause=YOUR_ACTION)
            if len(dims) + len(point) != arr.ndim:
                raise LBDError(f"value '{key}' has {arr.ndim} dimension(s) but its axes make {len(dims)}"
                               + (f" and point_shape={point} {len(point)} more" if point else ""), cause=YOUR_ACTION)
            for i, dim in enumerate(dims):
                n = groups.dim_length(self, dim)
                if n != arr.shape[i]:
                    raise LBDError(f"value '{key}': dimension {i} has size {arr.shape[i]} "
                                   f"but {'the level ' + ','.join(dim) if len(dim) > 1 or self.axes[dim[0]].group else 'axis ' + dim[0]} "
                                   f"has {n} points", cause=YOUR_ACTION)
            if point and tuple(arr.shape[len(dims):]) != point:
                raise LBDError(f"value '{key}': its data points have shape {tuple(arr.shape[len(dims):])}, "
                               f"but point_shape={point}", cause=YOUR_ACTION)
            if len(v.elements) != len(point):
                raise LBDError(f"value '{key}': elements must have one entry per dimension of a data point "
                               f"({len(point)}), not {len(v.elements)}", cause=YOUR_ACTION)
            for k, (el, n) in enumerate(zip(v.elements, point)):
                if el is not None:
                    _check_elements(el, n, f"value '{key}', dimension {k + 1} of a data point")
            _point_labels(v.point_labels or None, point, key)
            if v.categories is not None:
                v.categories = _check_categories(v.categories, None, key)
            if v.measured is not None and np.shape(v.measured) != arr.shape:
                raise LBDError(f"value '{key}': its measured mask has shape {np.shape(v.measured)}, not {arr.shape}", cause=YOUR_ACTION)
        if not isinstance(self.meta, Mapping):
            raise LBDError(f"meta must be a dict, not {type(self.meta).__name__}", cause=YOUR_ACTION)

    def _check_group_axis(self, key: str, a: Axis, arr: np.ndarray) -> None:
        """An axis of a group: in its group's order, one coordinate per point (finite real
        numbers, none yet allowed), and below the first level, a valid parent for each."""
        g = self.groups.get(a.group)
        if g is None or key not in g.order:
            raise LBDError(f"axis '{key}' says it is in group '{a.group}', which doesn't list it", cause=YOUR_ACTION)
        if arr.ndim != 1 or arr.dtype.kind not in "iuf":
            raise LBDError(f"axis '{key}' must hold 1-D real numbers; got {arr.dtype} {arr.shape}", cause=YOUR_ACTION)
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
            raise LBDError(f"axis '{key}' contains NaN or inf", cause=YOUR_ACTION)
        if a.elements is not None or a.grows:
            raise LBDError(f"axis '{key}' is in group '{a.group}': it has no elements and doesn't grow", cause=YOUR_ACTION)
        k = g.order.index(key)
        if k == 0:
            if a.parent is not None:
                raise LBDError(f"axis '{key}' is the first of group '{a.group}': its parent must be None", cause=YOUR_ACTION)
            return
        par = np.asarray(a.parent) if a.parent is not None else None
        above = len(self.axes[g.order[k - 1]].data)
        if par is None or par.shape != arr.shape or par.dtype.kind not in "iu":
            raise LBDError(f"axis '{key}' needs one parent index (an integer) per point; got "
                           f"{None if par is None else (par.dtype, par.shape)} for {arr.size} points", cause=YOUR_ACTION)
        if par.size and (par.min() < 0 or par.max() >= above):
            raise LBDError(f"axis '{key}': a parent index is outside '{g.order[k - 1]}' (0 … {above - 1})", cause=YOUR_ACTION)

    def _write(self, f: h5py.File, compression: Optional[str], created: str, writer: str,
               plot_json: Optional[str], style_json: Optional[str], style_name: Optional[str],
               mpl: Optional[str] = None, meta: Optional[Mapping[str, Any]] = None,
               title: Optional[str] = None, description: Optional[str] = None) -> None:
        f.attrs["lbd_format"] = "LBD"
        self.lbd_version = _version_needed(self)
        f.attrs["lbd_version"] = self.lbd_version
        f.attrs["title"] = self.title if title is None else title
        f.attrs["description"] = self.description if description is None else description
        f.attrs["created"] = created
        f.attrs["writer"] = writer
        if self._edited:                              # plan 31: the data's history goes with it
            from . import _protect

            f.attrs["edited"] = _protect.text(_protect.capped(self._edited))

        g_axes = f.create_group("axes")
        for a in _file_axes(self):
            ds = _create_dataset(g_axes, a.name, _normalize_dtype(np.asarray(a.data), a.name), compression)
            ds.attrs["unit"] = a.unit
            ds.attrs["label"] = a.label
            if a.elements is not None:
                ds.attrs.create("elements", np.array(a.elements, dtype=object), dtype=_STR_DTYPE)
        for g in self.groups.values():                # axis groups (spec §1.8), level by level
            gg = g_axes.create_group(g.name)
            gg.attrs["order"] = ",".join(g.order)
            for k, name in enumerate(g.order):
                a = self.axes[name]
                ds = _create_dataset(gg, name, _normalize_dtype(np.asarray(a.data), name), compression)
                ds.attrs["unit"] = a.unit
                ds.attrs["label"] = a.label
                if k:
                    _create_dataset(gg, name + "._parent", np.asarray(a.parent, dtype=np.int64), compression)

        g_values = f.create_group("values")
        for v in self.values.values():
            if hasattr(v.data, "_source"):          # opened with lbd.open: copied inside HDF5, never read whole
                ds = v.data._copy_to(g_values, v.name)
                is_bool = v.dtype == "bool"
            else:
                data = _normalize_dtype(np.asarray(v.data), v.name)
                is_bool = data.dtype == np.bool_
                if is_bool:
                    data = data.astype(np.uint8)
                ds = _create_dataset(g_values, v.name, data, compression, whole=len(v.point_shape))
            ds.attrs["unit"] = v.unit
            ds.attrs["label"] = v.label
            ds.attrs["axes"] = ",".join(v.axes)
            _write_point(ds, v)
            if is_bool:
                ds.attrs["lbd_bool"] = np.int64(1)

        masks = {v.name: v.measured for v in self.values.values()
                 if v.measured is not None and not np.all(v.measured)}
        if masks:                             # integer / boolean points never measured (stopped early)
            g_measured = f.create_group("measured")
            for name, m in masks.items():
                if hasattr(m, "_source"):
                    m._copy_to(g_measured, name)
                    continue
                _create_dataset(g_measured, name, np.asarray(m, dtype=np.uint8), compression,
                                whole=len(self.values[name].point_shape))

        _write_meta(f, self.meta if meta is None else meta, "meta")

        _write_plot(f, plot_json, style_json, style_name,
                    _base_style_json(self), mpl,
                    self._plot_extras)

        _labels.write(f, self._labels)


WRITING_SUFFIX = ".writing"   # name.lbd.writing: being written by lbd.Writer (spec §7)
REPLACE_WAIT = 3.0   # seconds `save` waits for a file another program has open (Windows)


def _protect_existing(tmp: Path, path: Path, overwrite: bool, edited: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Measured data is write-once (plan 31): the finished temporary file `tmp` against the
    existing `path`, both read as a reader sees them. Raises when the save would change
    measured data without `overwrite`; with it, notes the change in `tmp`'s `edited`. Returns
    the `edited` list the saved file holds."""
    from . import _durable, _protect

    if not path.exists():
        return list(edited)
    try:
        with _quiet(LBDWarning):
            _open(path, "r").close()                  # readable at all? (said in words below)
    except FileNotFoundError:
        return list(edited)                          # gone meanwhile: nothing to keep
    except (OSError, LBDError) as e:
        if overwrite:
            return list(edited)                      # replaced as asked; nothing to compare with
        if getattr(e, "errno", None) == errno.EACCES:
            raise _durable.held(path) from e
        flags = superblock_flags(path)
        if flags is not None and flags & (SUPERBLOCK_WRITE | SUPERBLOCK_SWMR_WRITE):
            if _durable.held_by(path, wait=0) is not None:
                raise _durable.held(path) from e
            raise LBDFileError(
                f"{path.name} exists, and HDF5 marks it as open for writing (a program stopped while it changed "
                f"it), so its data can't be compared: lbd.recover({str(path)!r}) repairs it, then save again; or "
                f'if you mean to replace it: d.save("{path.name}", overwrite=True)', cause=YOUR_ACTION) from e
        raise LBDError(f"{path.name} exists and can't be read as an LBD file; overwrite=True replaces it: "
                       f'd.save("{path.name}", overwrite=True). (Reading it: {e})', cause=YOUR_ACTION) from e
    try:
        changed = _protect.compare_files(path, tmp)
    except (OSError, LBDError) as e:              # opened, but not read as an LBD file
        if overwrite:
            return list(edited)
        if isinstance(e, LBDFileError) and getattr(e, "errno", None) == errno.EACCES:
            raise _durable.held(path) from e
        raise LBDError(f"{path.name} exists and can't be read as an LBD file; overwrite=True replaces it: "
                       f'd.save("{path.name}", overwrite=True). (Reading it: {e})', cause=YOUR_ACTION) from e
    if not changed:
        return list(edited)
    if not overwrite:
        raise LBDError(_protect.refusal(path.name, changed), cause=YOUR_ACTION)
    now = _protect.capped(list(edited) + [_protect.entry(changed)])
    with h5py.File(tmp, "r+") as f:
        f.attrs["edited"] = _protect.text(now)
    return now


def _replace(tmp: Path, path: Path, changed: Callable[[], bool] = lambda: False) -> bool:
    """Put the finished temporary file in place of `path`, durably (`lbd._durable.replace`:
    forced to the disk first, spec §7.1). On Windows this fails while another program has
    `path` open, even for a moment (LBD Viewer reading the new version, a sync client, an
    antivirus scan), so it tries again for up to REPLACE_WAIT seconds. False: `path` has `changed()` meanwhile, and
    nothing was replaced."""
    from . import _durable

    return _durable.replace(tmp, path, wait=REPLACE_WAIT, changed=changed)


def _data_bytes(d: "Dataset") -> int:
    """About the bytes a save of `d` needs on the disk: its values' and axes' data."""
    return sum(int(getattr(x.data, "nbytes", 0) or 0) for x in [*d.values.values(), *d.axes.values()])


def _forced(path: Path) -> None:
    """An in-place edit's file to the disk, after HDF5 closed it (spec §7.1)."""
    from . import _durable

    _durable.force(path)


def _matplotlib_version() -> Optional[str]:
    """The installed matplotlib's version, without importing it; None if it isn't installed."""
    from importlib import metadata

    try:
        return metadata.version("matplotlib")
    except metadata.PackageNotFoundError:
        return None


# ---- loading ---------------------------------------------------------------


def load(path: PathLike, values: Union[None, str, Iterable[str]] = None) -> Dataset:
    """Read an `.lbd` file.

    Parameters
    ----------
    path : str or path-like
        File to read.
    values : str or iterable of str, optional
        Name(s) of the values whose data to read. `None` (default) reads all. Values not listed
        are still described (`shape`, `dtype`, `axes`, `unit`, `label`) but their `data` is
        `None`. Axes and metadata are always read. Use it for big files when you need only a
        few values.

    Returns
    -------
    Dataset
        The file's content.

    Raises
    ------
    LBDError
        Not an LBD (or not an HDF5) file, or its content breaks the format rules (e.g. a value
        refers to a missing axis).
    LBDVersionError
        The file's major format version is newer than this module supports.
    KeyError
        `values` names a value that doesn't exist.
    FileNotFoundError, OSError
        The file doesn't exist or can't be read.

    Warns
    -----
    LBDWarning
        The file's minor format version is newer; its saved view isn't a valid JSON object; it
        has metadata LBD can't read (datasets in `/meta`, text that isn't UTF-8).

    Examples
    --------
    >>> d = lbd.load("sweep.lbd")
    >>> d["S21"].data.shape
    (11, 401)
    >>> d = lbd.load("big.lbd", values="S21")   # read only S21's data
    """
    path = Path(path)
    if values is None:
        wanted = None
    elif isinstance(values, str):
        wanted = {values}
    else:
        try:
            wanted = set(values)
        except TypeError:
            raise TypeError(f"values must be a name or a list of names, not {type(values).__name__}") from None
        bad = [v for v in wanted if not isinstance(v, str)]
        if bad:
            raise TypeError(f"value names must be strings, got {bad!r}")
    writing = path.name.lower().endswith(WRITING_SUFFIX)
    if writing:
        _warn(f"{path.name} is still being written, or its writer stopped before finishing "
              "(lbd.writing_status tells which); reading what was written so far", cause=YOUR_FILE, rule="7")
    seen = None
    if not writing and wanted is None:
        from . import _durable

        try:                                    # before it is read: a change while reading counts too
            seen = _durable.file_version(path)
        except OSError:
            seen = None                         # said by the read below
    for attempt in range(WRITING_READ_ATTEMPTS if writing else 1):
        try:
            d = _load_once(path, writing, wanted)
            d._seen = seen
            break
        except (OSError, RuntimeError, LBDError) as e:
            # a file being written can be caught while its writer finishes it (the description
            # and metadata are rewritten then, outside SWMR): read it again in a moment
            if not writing or isinstance(e, FileNotFoundError) or attempt == WRITING_READ_ATTEMPTS - 1:
                if isinstance(e, (OSError, RuntimeError)) and not isinstance(e, (LBDError, FileNotFoundError)):
                    raise _damaged(path, e) from e      # opened, but a part can't be read
                raise
        except KeyError as e:                   # h5py: an object it can't open ("Unable to …")
            if "unable to" not in str(e).lower():
                raise                                   # a value asked for that isn't there
            if not writing or attempt == WRITING_READ_ATTEMPTS - 1:
                raise _damaged(path, e) from e
            time.sleep(WRITING_READ_PAUSE)
            if not path.exists():
                raise FileNotFoundError(f"{path.name} was finished while it was read: open "
                                        f"{path.name[:-len(WRITING_SUFFIX)]}") from None
            time.sleep(WRITING_READ_PAUSE)
    _validate_loaded(d, path)
    return d


WRITING_READ_ATTEMPTS = 20     # tries to read a file being written that changes under the reader
WRITING_READ_PAUSE = 0.05      # seconds between them


def _mask_fits(mask: Any, v: Value, writing: bool) -> bool:
    """A `/measured` mask has the value's shape (spec §1.7); in a file being written it may be
    ahead of the value along a growing dimension (it is cut to the value's length)."""
    if not isinstance(mask, h5py.Dataset) or mask.ndim != len(v.shape):
        return False
    if tuple(mask.shape) == tuple(v.shape):
        return True
    return writing and all(m >= n for m, n in zip(mask.shape, v.shape))


def _load_stopped(path: Path) -> Dataset:
    """A stopped `.writing` file read without SWMR, once (lbd.recover, after clearing HDF5's
    "open for writing" mark): HDF5 reads a file whose metadata its program left half-written
    in SWMR mode again and again for a long time; read so, it fails at once."""
    try:
        d = _load_once(path, True, None, swmr=False)
    except (OSError, RuntimeError, KeyError) as e:      # h5py: KeyError for an object it can't open
        if isinstance(e, (LBDError, FileNotFoundError)):
            raise
        raise _damaged(path, e) from e
    _validate_loaded(d, path)
    return d


def _load_once(path: Path, writing: bool, wanted: Optional[set], swmr: Optional[bool] = None) -> Dataset:
    """One reading of the file (see load)."""
    with _reading(path, writing, swmr) as f:
        d, described = _read_structure(f, path, writing)
        masks = f["measured"] if isinstance(f.get("measured"), h5py.Group) else None
        for name, ds in f["values"].items():
            v = described[name]
            part = tuple(slice(0, n) for n in v.shape)
            if wanted is None or name in wanted:
                v.data = _read_value_data(ds, v, path, part)
                if v.categories:
                    _check_read_categories(v, path)
                if masks is not None and name in masks:
                    if _mask_fits(masks[name], v, writing):
                        v.measured = np.asarray(masks[name][part] if part else masks[name][()]).astype(bool)
                        if v.measured.all():         # complete: as no mask (spec §1.7)
                            v.measured = None
                    else:
                        _warn(f"{path.name}: the measured mask of '{name}' has shape {getattr(masks[name], 'shape', None)}, "
                              f"not {tuple(v.shape)}; it is ignored", cause=YOUR_FILE, rule="1.7")
            d.values[name] = v
        if wanted is not None:
            missing = wanted - set(d.values)
            if missing:
                raise KeyError(f"{path.name}: no value(s) named {sorted(missing)}; it has {list(d.values)}")
    return d


def info(path: PathLike) -> Dataset:
    """Read everything except value data: fast, even for very large files.

    The same as `load(path, values=[])`. Use it to list or check many files, or to look at a
    file's axes, shapes and metadata before deciding what to read.

    Parameters
    ----------
    path : str or path-like
        File to read.

    Returns
    -------
    Dataset
        Axes, metadata and saved view; every value's `data` is `None`.

    Raises
    ------
    LBDError, LBDVersionError, OSError
        As for [`load`][lbd.load].

    Examples
    --------
    >>> for p in Path("data").rglob("*.lbd"):
    ...     i = lbd.info(p)
    ...     print(p.name, i.title, {n: v.shape for n, v in i.values.items()})
    """
    return load(path, values=())


_UNSET: Any = object()


def set_plot(path: PathLike, *, spec: Any = _UNSET, style: Any = _UNSET, style_name: Any = _UNSET,
             style_base: Any = _UNSET) -> None:
    """Change only the saved view of an existing file; the data is not touched or rewritten.

    This is what LBD Viewer's *Save this view to the file* uses. Use it to give files a default
    plot from a script (e.g. after a measurement) without loading and re-saving the data. For
    each argument: pass a value to set it, `None` to remove it, or leave it out to keep it.

    Parameters
    ----------
    path : str or path-like
        An existing `.lbd` file.
    spec : dict or None, optional
        The default plot (the saved view), e.g. `{"kind": "heatmap", "values": ["S21"], "complex":
        "db"}`. Only the plot setting keys are allowed (see the plot settings page). It is saved
        with `"lbd_view": 2` and replaces an older view whole.
    style : dict or None, optional
        Style changes for this file, e.g. `{"rcparams": {"figure.figsize": [4.7, 2.5]}}`.
    style_name : str or None, optional
        Name of a style preset for this file.
    style_base : dict or None, optional
        The complete style the figure is drawn with (see `Dataset.style_base`); usually written
        by `lbd.plot.restyle` or LBD Viewer.

    Raises
    ------
    TypeError
        No argument besides `path` was given.
    LBDError
        Not an LBD file; a spec with unknown keys or NaN; a style that isn't a dict; an empty
        style name.
    LBDVersionError
        The file's major format version is newer than supported.

    Warns
    -----
    LBDWarning
        The file doesn't have the `.lbd` extension.

    Examples
    --------
    >>> lbd.set_plot("sweep.lbd", spec={"kind": "heatmap", "values": ["S21"], "complex": "db"})
    >>> lbd.set_plot("sweep.lbd", style={"quantities": {"S21.db": {"vmin": -30, "vmax": 0}}})
    >>> lbd.set_plot("sweep.lbd", spec=None, style=None, style_name=None)   # remove everything
    """
    if spec is _UNSET and style is _UNSET and style_name is _UNSET and style_base is _UNSET:
        raise TypeError("set_plot needs at least one of spec=, style=, style_name= or style_base=")
    path = _edit_path(path, "set_plot")
    changes = _plot_changes(spec, style, style_name, style_base)

    def change(f: h5py.File) -> None:
        _check_editable(f, path)
        _apply_plot(f, changes)
    _edit(path, change)


def _edit_path(path: PathLike, what: str) -> Path:
    """The path of a finished file to edit in place: a file being written is refused."""
    path = Path(path)
    if path.name.lower().endswith(WRITING_SUFFIX):
        raise LBDError(f"{path.name} is still being written: {what} can't change it. Labels and the saved "
                       "view given to the lbd.Writer (w.labels, w.plot) are written when it finishes; or "
                       "change the finished file", cause=YOUR_ACTION)
    if path.suffix.lower() != ".lbd":
        _warn(f"{path.name}: LBD files should use the .lbd extension", cause=YOUR_ACTION)
    return path


def _check_editable(f: h5py.File, path: Path) -> None:
    if _attr_str(f, "lbd_format", "", path) != "LBD":
        raise LBDError(f"{path.name} is not an LBD file (missing lbd_format='LBD')", cause=YOUR_FILE, rule="1.1")
    _check_version(_attr_str(f, "lbd_version", "", path), path)


def _plot_changes(spec: Any = _UNSET, style: Any = _UNSET, style_name: Any = _UNSET,
                  style_base: Any = _UNSET) -> Dict[str, Optional[str]]:
    """set_plot's arguments, checked, as the texts to store (None: remove)."""
    changes: Dict[str, Optional[str]] = {}
    if spec is not _UNSET:
        changes["spec"] = None if spec is None else _plot_json(_stamped_view(spec, "spec"), "spec")
    if style is not _UNSET:
        changes["style"] = None if style is None else _style_json(_stamped_style(style, "style"), "style")
    if style_name is not _UNSET:
        changes["style_name"] = None if style_name is None else _check_style_name(style_name)
    if style_base is not _UNSET:
        changes["style_base"] = (None if style_base is None
                                 else _style_json(_stamped_style(style_base, "style_base"), "style_base"))
    return changes


def _apply_plot(f: h5py.File, changes: Mapping[str, Optional[str]]) -> None:
    """Change the saved view of an open file (`_plot_changes`); LBD Viewer uses it too."""
    g = f.require_group("plot")
    if changes.get("spec") is not None and "spec" in g.attrs:
        # settings of the saved view this LBD doesn't know (another LBD wrote them): kept (20.17),
        # only between views of this format; an older view is replaced whole (spec §1.5)
        try:
            old = json.loads(_attr_str(g, "spec", "", Path(f.filename)) or "{}")
        except json.JSONDecodeError:
            old = {}
        kept = ({k: v for k, v in old.items() if k not in PLOT_SPEC_KEYS}
                if isinstance(old, dict) and not is_older_view(old) else {})
        if kept:
            new = json.loads(changes["spec"])
            changes = {**changes, "spec": _json_text({**kept, **new}, "spec")}
    for key, text in changes.items():
        if text is None:
            if key in g.attrs:
                del g.attrs[key]
        else:
            g.attrs[key] = text
    if not any(k in g.attrs for k in ("spec", "style", "style_name", "style_base")):
        del f["plot"]                      # nothing left (a version alone means nothing)
    else:
        mpl = _matplotlib_version()
        if mpl:
            g.attrs["matplotlib"] = mpl


def _apply_labels(f: h5py.File, labels: Labels, path: Path) -> None:
    """Write the labels into an open file, raising its version to one with labels; LBD Viewer
    uses it too."""
    _raise_version_for_labels(f, path)
    _labels.write(f, labels)


def _file_labels(f: h5py.File, path: Path) -> Labels:
    return _labels.read(f["labels"], path) if "labels" in f else Labels()


def labels(path: PathLike) -> Optional[Labels]:
    """The labels stored in a file (star, project, users, tags, comment), or None if it has none.

    Reads only the file's description, not its data. LBD Viewer's Library may show newer
    labels for a file, set there after the file was last written.

    Examples
    --------
    >>> lbd.labels("sweep.lbd").tags
    ['calibration']
    """
    path = Path(path)
    with _open(path, "r") as f:
        _check_editable(f, path)
        if "labels" not in f:
            return None
        return _labels.read(f["labels"], path)


def plugin_data(path: PathLike, plugin_id: str) -> Optional[Dict[str, Any]]:
    """The results a plugin of LBD Viewer saved in a file (its group `/plugins/<plugin_id>`, spec
    §1.10), or None if the file has none from that plugin.

    A dict of everything in the group: `plugin`, `version`, `written` (texts) and `from` (what made
    the results: the JSON object read as a dict), then the results: attributes as metadata are
    read (text, numbers, lists), datasets as numpy arrays (a single number as a number), groups as
    dicts of the same. Reads only that group, not the file's data.

    Examples
    --------
    >>> lbd.plugin_data("sweep.lbd", "lbd-fit")["version"]
    '1.2.0'
    """
    if not isinstance(plugin_id, str) or not plugin_id or "/" in plugin_id or plugin_id in (".", ".."):
        raise LBDError(f"plugin_id must be a plugin's id, such as 'lbd-fit' (no '/'), not {plugin_id!r}",
                       cause=YOUR_ACTION)
    path = Path(path)
    with _open(path, "r") as f:
        _check_editable(f, path)
        where = f"/plugins/{plugin_id}"
        if "plugins" not in f or plugin_id not in f["plugins"]:
            return None
        g = f[where]
        if not isinstance(g, h5py.Group):
            raise LBDError(f"{path.name}: {where} is a dataset, not a group, so it isn't a plugin's results "
                           "(spec §1.10); it is left as it is", cause=YOUR_FILE)
        out = _read_plugin_group(g, path, where)
        for at, part in [(where, out), *((f"{where}/{k}", v) for k, v in out.items() if isinstance(v, dict))]:
            if isinstance(part.get("from"), str):                    # the results', and each group of results'
                try:
                    part["from"] = json.loads(part["from"])
                except json.JSONDecodeError:
                    _warn(f"{path.name}: {at}@from is not valid JSON; it is given as its text", cause=YOUR_FILE, rule="1.10")
        return out


def data_checksum(path: PathLike, value: str) -> str:
    """A checksum (SHA-256) of a value's stored numbers and of its axes: results kept in the file with it
    (spec §1.10) still belong to the data while it is the same. `value`: a value's name, or a vector's
    element `name.element` (the whole vector counts)."""
    import hashlib

    stored = value.rsplit(".", 1)[0] if "." in value else value
    d = load(path, values=[stored])
    v, out = d.values[stored], hashlib.sha256()
    for name, a in [("", v.data), *((n, d.axes[n].data) for n in v.axes if n in d.axes)]:
        a = np.ascontiguousarray(a)
        out.update(f"{name}|{a.dtype}|{a.shape}|".encode())
        out.update(str(a.tolist()).encode() if a.dtype.kind == "O" else a.tobytes())
    return out.hexdigest()


def _plugin_values(path: PathLike, data: Any = True) -> Dict[str, "Value"]:
    """The values plugins keep in a file (spec §1.10): each dataset in a plugin's group
    `/plugins/<id>/`, or in a group directly below it, that has the value attributes of §1.3 (`axes`,
    `unit`, `label`) over the file's fixed axes, as an `lbd.Value` named `<id>/<name>` or
    `<id>/<group>/<name>` (a name no value of the file can have), with its data when `data` (True:
    all; a list: the values of those names). Plotting code shows them beside the file's values
    (lbd.plot, LBD Viewer); `load` and `info` leave them out, as the spec says. A dataset whose axes
    aren't the file's fixed axes, or whose shape doesn't fit them, is left out with a warning
    naming it.

    What its group says of a value is on it as `_kept`: {"group": the group's name, "title": its
    label, "role": "result", "error", "summary" or "state", "error_of": the name of the value whose
    error it is, "of": {"value", "along", "across"}: what the set is the results of, where its `from` says}."""
    path = Path(path)
    out: Dict[str, Value] = {}
    with _open(path, "r") as f:
        top = f.get("plugins")
        if not isinstance(top, h5py.Group):
            return out
        axes = f.get("axes")
        lengths = {n: int(a.shape[0]) for n, a in axes.items()
                   if isinstance(a, h5py.Dataset) and a.ndim == 1} if isinstance(axes, h5py.Group) else {}

        def take(g: h5py.Group, prefix: str, kept: Dict[str, Any]) -> None:
            for name in sorted(g):
                ds = g[name]
                if not isinstance(ds, h5py.Dataset) or "axes" not in ds.attrs:
                    continue
                where = f"/plugins/{prefix}/{name}"
                names = _axes_list(_attr_str(ds, "axes", "", path))
                want = tuple(lengths.get(a, -1) for a in names)
                if any(a not in lengths for a in names) or len(set(names)) != len(names) or tuple(ds.shape) != want \
                        or str(ds.dtype) not in _ALLOWED_DTYPES:
                    _warn(f"{path.name}: {where} names the axes '{','.join(names)}', but its shape {tuple(ds.shape)} "
                          "isn't one number per point of those fixed axes of the file (or its numbers aren't of a "
                          "stored type); it isn't shown as a value", cause=YOUR_FILE, rule="1.10")
                    continue
                full = f"{prefix}/{name}"
                read = data is True or (not isinstance(data, bool) and full in data)
                v = Value(full, ds[()] if read else None, names, unit=_attr_str(ds, "unit", "", path),
                          label=_attr_str(ds, "label", name, path), shape=tuple(ds.shape), dtype=str(ds.dtype))
                if read and not isinstance(v.data, np.ndarray):
                    v.data = np.asarray(v.data)
                of = _attr_str(ds, "error_of", "", path)
                v._kept = {**kept, "role": "error" if of else _attr_str(ds, "role", "result", path),
                           **({"error_of": f"{prefix}/{of}"} if of else {})}
                out[v.name] = v

        for pid in sorted(top):
            g = top[pid]
            if not isinstance(g, h5py.Group):
                continue
            take(g, pid, {})
            for name in sorted(g):
                if isinstance(g[name], h5py.Group) and not name.startswith("."):      # (".new": a write that was cut off)
                    take(g[name], f"{pid}/{name}", {"group": name, "title": _attr_str(g[name], "label", name, path),
                                                    **_made_of(_attr_str(g[name], "from", "", path))})
    return out


def _made_of(origin: str) -> Dict[str, Any]:
    """{"of": {"value", "along", "across"}} of a set of results, from its `from` (spec §1.10), or {}."""
    try:
        made = json.loads(origin) if origin else None
    except json.JSONDecodeError:
        return {}
    if not isinstance(made, dict) or not made.get("value") or not made.get("along"):
        return {}
    return {"of": {"value": str(made["value"]), "along": str(made["along"]), "across": made.get("across")}}


def with_plugin_values(d: "Dataset", path: Optional[PathLike] = None, data: Any = True) -> "Dataset":
    """`d` (read from `path`, by default `d.path`) with the values plugins keep in its file
    (`_plugin_values`; `data` as there) added beside its own, named `<plugin-id>/<name>`; `d`
    itself is changed and returned. A value read already (with its data) is kept. Only plotting code adds them: a dataset holding them isn't saved (their names
    aren't value names), and the file keeps them in `/plugins` anyway."""
    where = path if path is not None else d.path
    if where is None:
        return d
    for name, v in _plugin_values(where, data).items():
        if name not in d.values or (d.values[name].data is None and v.data is not None):
            v._owner = d
            d.values[name] = v
    return d


def _read_plugin_group(g: h5py.Group, path: Path, where: str) -> Dict[str, Any]:
    """A group of a plugin's results (spec §1.10): its attributes as metadata are read, its
    datasets as arrays, its groups the same way."""
    out: Dict[str, Any] = {}
    for key, val in g.attrs.items():
        if isinstance(val, h5py.Empty):
            _warn(f"{path.name}: {where}@{key} has no value (an empty HDF5 attribute); it is skipped", cause=YOUR_FILE, rule="1.10")
            continue
        out[key] = _meta_value(val, path)
    for key, sub in g.items():
        if key in out:
            kind = "group" if isinstance(sub, h5py.Group) else "dataset"
            _warn(f"{path.name}: {where} has an attribute and a {kind} both named '{key}'; the {kind} is given",
                  cause=YOUR_FILE, rule="1.10")
        if isinstance(sub, h5py.Group):
            out[key] = _read_plugin_group(sub, path, f"{where}/{key}")
        else:
            data = sub.asstr()[()] if h5py.check_string_dtype(sub.dtype) is not None else sub[()]
            out[key] = data.item() if isinstance(data, np.generic) else data
    return out


def set_labels(path: PathLike, *, star: Any = _UNSET, project: Any = _UNSET, users: Any = _UNSET,
               tags: Any = _UNSET, comment: Any = _UNSET, replace: bool = False) -> Labels:
    """Change the labels of an existing file; the data is not touched or rewritten.

    Only what is given changes. Tags and users are added to those the file has; with
    `replace=True` they replace them. Works on any `.lbd` file, with or without LBD Viewer;
    the Library shows the new labels at its next check.

    Parameters
    ----------
    path : str or path-like
        A finished `.lbd` file (not one being written: use `w.labels` on the `lbd.Writer`).
    star : bool, optional
        Starred or not.
    project : str or None, optional
        The project; None (or "") removes it.
    users, tags : list of str, optional
        Added to the file's, or with `replace=True` the new lists.
    comment : str, optional
        Free text.
    replace : bool, optional
        Replace the users and tags instead of adding to them.

    Returns
    -------
    Labels
        The file's labels now.

    Raises
    ------
    TypeError
        No label given, or one of the wrong type.
    LBDError
        An empty label; the file is being written, or is not an LBD file.

    Examples
    --------
    >>> lbd.set_labels("sweep.lbd", tags=["calibration"], star=True)
    >>> lbd.set_labels("sweep.lbd", tags=["checked"], replace=True)
    """
    given = {k: v for k, v in (("star", star), ("project", project), ("users", users), ("tags", tags),
                               ("comment", comment)) if v is not _UNSET}
    if not given:
        raise TypeError("set_labels needs at least one of star=, project=, users=, tags=, comment=")
    if not isinstance(replace, bool):
        raise TypeError(f"replace must be True or False, not {replace!r}")
    Labels.of(given, "set_labels")                    # every argument checked before the file is opened
    path = _edit_path(path, "set_labels")

    def change(f: h5py.File) -> Labels:
        _check_editable(f, path)
        out = _file_labels(f, path)
        was = out.written
        for key, value in given.items():
            if key in ("users", "tags") and not replace:
                getattr(out, key).update(value)
            else:
                setattr(out, key, value)
        out.written = _labels.later_than(was)
        _apply_labels(f, out, path)
        return out
    return _edit(path, change)


def remove_labels(path: PathLike, *, tags: Iterable[str] = (), users: Iterable[str] = ()) -> Labels:
    """Remove tags and users from an existing file's labels; the data is not touched.

    A label the file doesn't have is ignored. Returns the file's labels now.

    Examples
    --------
    >>> lbd.remove_labels("sweep.lbd", tags=["calibration"])
    """
    probe = Labels(tags=tags, users=users)           # checked before the file is opened
    path = _edit_path(path, "remove_labels")

    def change(f: h5py.File) -> Labels:
        _check_editable(f, path)
        out = _file_labels(f, path)
        was = out.written
        for t in probe.tags:
            out.tags.discard(t)
        for u in probe.users:
            out.users.discard(u)
        out.written = _labels.later_than(was)
        _apply_labels(f, out, path)
        return out
    return _edit(path, change)


@contextlib.contextmanager
def _reading(path: Path, writing: bool, swmr: Optional[bool] = None) -> Iterator[h5py.File]:
    """The open file to read; a file this process is writing is read through its Writer (HDF5
    shares one handle per file within a process). `swmr`: open it in SWMR mode (default: when
    it is being written)."""
    if writing:
        from .writer import _own_writer

        w = _own_writer(path)
        if w is not None:
            with w._reading() as f:
                if f is not None:
                    yield f
                    return
    with _open(path, "r", swmr=writing if swmr is None else swmr) as f:
        yield f


def _edit(path: Path, change: Callable[[h5py.File], Any]) -> Any:
    """`change(f)` made in the finished file completely, or not at all (`_safe_edit`, spec §7.1); returns what it
    returned. An error means that the file is as it was."""
    from . import _safe_edit

    _put_right(path)
    try:
        return _safe_edit.edit(path, change, said=lambda text: _warn(text, cause=THE_COMPUTER))
    except _safe_edit.NotOpened as e:
        raise _why_not_opened(path, e.error) from e.error
    except _safe_edit.Replaced:
        raise LBDFileError(f"{path.name} was changed by another program at the same time; nothing was written. Try again.",
                           cause=THE_COMPUTER) from None
    except _safe_edit.TooLarge:
        raise LBDError(f"{path.name}: this change is too large to make in the file (more than "
                       f"{_safe_edit.MOST // 2**20} MB); load it, change it and save it. Nothing was written.", cause=YOUR_ACTION) from None


def _put_right(path: Path) -> None:
    """Said when there is no file at `path`; a change of it that a stopped program left half made is undone first."""
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")
    if path.is_dir():
        raise LBDError(f"{path} is a folder, not an LBD file", cause=YOUR_ACTION)
    if not path.name.lower().endswith(WRITING_SUFFIX):
        from . import _safe_edit

        said = _safe_edit.undo_for(path)
        if said is not None:
            _warn(said, cause=THE_COMPUTER)


def _open(path: Path, mode: str, swmr: bool = False) -> h5py.File:
    _put_right(path)
    if mode != "r":                     # a change in place: a read-only file says so, before HDF5 is asked
        from . import _durable
        why = _durable.cant_write(path)
        if why is not None:
            raise why
    try:
        if swmr:                        # a file being written (spec §7): never lock it
            return h5py.File(path, "r", libver="latest", swmr=True, locking=False)
        if path.name.lower().endswith(WRITING_SUFFIX):     # a stopped one, read without SWMR: never lock it
            return h5py.File(path, mode, locking=False)
        return h5py.File(path, mode)
    except OSError as e:
        if isinstance(e, FileNotFoundError) or not path.exists() or getattr(e, "lbd_refused", False):
            raise                       # (lbd_refused: LBD Viewer's file watcher refused a plugin's change, said as it is)
        why = _why_not_opened(path, e)
        raise why from (None if isinstance(why, LBDError) and not isinstance(why, OSError) else e)


def _why_not_opened(path: Path, e: OSError) -> Exception:
    if not h5py.is_hdf5(path):
        return LBDError(f"{path.name} is not an LBD file ({'an empty file' if path.stat().st_size == 0 else 'not an HDF5 file'})", cause=YOUR_FILE, rule="1")
    return _cant_open(path, e)


def _held(path: Path, e: BaseException) -> Optional[OSError]:
    """A file another program holds (or this user may not read): not damaged, and it may pass.
    The error keeps errno EACCES, so a caller can try again later (the Library does, F-503)."""
    text = str(e)
    if getattr(e, "errno", None) not in (errno.EACCES, errno.EPERM) and "errno = 13" not in text             and "permission denied" not in text.lower() and "used by another process" not in text.lower():
        return None
    out = LBDFileError(f"{path.name} can't be read now: another program holds it, or this user may not read it "
                       f"(permission denied). Try again once it is released ({text})", cause=THE_COMPUTER)
    out.errno = errno.EACCES
    return out


def _cant_open(path: Path, e: BaseException) -> OSError:
    """What an HDF5 file that HDF5 can't open means, in words (spec §7, F-100 and F-110)."""
    held = _held(path, e)
    if held is not None:
        return held
    text = str(e)
    flags = superblock_flags(path)
    if flags is not None and flags & SUPERBLOCK_WRITE and not flags & SUPERBLOCK_SWMR_WRITE:
        if path.name.lower().endswith(WRITING_SUFFIX):
            from .writer import writing_status

            try:
                finishing = writing_status(path) == "measuring"
            except OSError:
                finishing = False
            if finishing:
                return LBDFileError(f"{path.name} is being finished by its program right now; read it again in a "
                                    "moment (it is then renamed to the .lbd name)", cause=THE_COMPUTER)
            return LBDFileError(
                f"{path.name} was being finished when its program stopped, so HDF5 still marks it as open for "
                f"writing. Its data is most likely intact: lbd.recover({str(path)!r}) (or Recover in LBD Viewer) "
                "clears that mark and makes it an .lbd file", cause=YOUR_FILE, rule="7")
        from . import _durable

        who = _durable.held_by(path, wait=0)
        if who is not None:
            return LBDFileError(f"{path.name} is open for writing in {who}; close it there, then read it again", cause=THE_COMPUTER)
        return _marked_words(path)
    if "unable to lock" in text.lower():
        return LBDFileError(f"{path.name} is open for writing in another program (HDF5's file lock); close it "
                            f"there, then try again ({text})", cause=THE_COMPUTER)
    if "already open for read-only" in text:     # HDF5: in use in this program, not damaged
        return LBDFileError(f"{path.name} is being read or changed elsewhere in this program right now; try again "
                            f"in a moment ({text})", cause=THE_COMPUTER)
    if "truncated" in text.lower():
        return LBDFileError(f"{path.name} is damaged or incomplete: it ends early (it was cut off while copied, "
                            "downloaded or synced?). A copy or backup of it may be whole", cause=YOUR_FILE, rule="1")
    return LBDFileError(f"{path.name} is damaged: HDF5 can't open it ({text}). A copy or backup of it may be whole", cause=YOUR_FILE, rule="1")


def _marked_words(path: Path) -> OSError:
    """A finished file a program stopped while changing in place (spec §7.1; the README's words)."""
    return LBDFileError(
        f"{path.name} was being changed when its program stopped, so HDF5 still marks it as open for writing. "
        f"Its data is most likely intact: lbd.recover({str(path)!r}) (or Repair in LBD Viewer) repairs it.", cause=YOUR_FILE, rule="7.1")


def _damaged(path: Path, e: BaseException) -> OSError:
    """A part of a file HDF5 opened but can't read (F-110)."""
    held = _held(path, e)
    if held is not None:
        return held
    return LBDFileError(f"{path.name} is damaged: HDF5 can't read a part of it ({e}). A copy or backup of it "
                        "may be whole", cause=YOUR_FILE, rule="1")


# ---- the HDF5 superblock's "open for writing" flags (spec §7) --------------------------------

SUPERBLOCK_WRITE = 0x01          # file-consistency flags of a version 2 / 3 superblock
SUPERBLOCK_SWMR_WRITE = 0x04
_HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"


def superblock_flags(path: PathLike) -> Optional[int]:
    """The file-consistency flags of an HDF5 file's superblock (version 2 or 3, at the start of
    the file), or None (another version, or not readable so). HDF5 sets them while a program
    has the file open for writing and clears them when it closes it; a program that stops in
    between leaves them set, and HDF5 then refuses to open the file."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
    except OSError:
        return None
    return flags_in(head)


def flags_in(head: bytes) -> Optional[int]:
    """`superblock_flags` of a file that starts with these bytes."""
    if len(head) < 12 or head[:8] != _HDF5_SIGNATURE or head[8] not in (2, 3):
        return None
    return head[11]


def clear_superblock_flags(path: PathLike) -> None:
    """Clear the "open for writing" flags of an HDF5 file's superblock (version 2 or 3), as
    HDF5's `h5clear -s` does, and write the superblock's checksum again. Only for a file no
    program has open: a stopped `.writing` file whose guard isn't held (spec §7)."""
    with open(path, "r+b") as fh:
        head = fh.read(64)
        if head[:8] != _HDF5_SIGNATURE or head[8] not in (2, 3):
            raise LBDError(f"{Path(path).name}: not an HDF5 file with a version 2 or 3 superblock", cause=YOUR_FILE, rule="1")
        n = 12 + 4 * head[9]               # signature … flags, then 4 addresses of `size of offsets` bytes
        body = bytearray(head[:n])
        if _lookup3(bytes(body)) != int.from_bytes(head[n:n + 4], "little"):
            raise LBDFileError(f"{Path(path).name} is damaged: its HDF5 superblock's checksum doesn't match", cause=YOUR_FILE, rule="1")
        body[11] = 0
        fh.seek(0)
        fh.write(bytes(body) + _lookup3(bytes(body)).to_bytes(4, "little"))
        fh.flush()
        os.fsync(fh.fileno())


def _lookup3(data: bytes) -> int:
    """Bob Jenkins' lookup3 hash (hashlittle, initial value 0): HDF5's metadata checksum."""
    M = 0xFFFFFFFF

    def rot(x: int, k: int) -> int:
        return ((x << k) | (x >> (32 - k))) & M

    def word(j: int) -> int:
        return int.from_bytes(data[j:j + 4].ljust(4, b"\0"), "little")

    length = len(data)
    a = b = c = (0xDEADBEEF + length) & M
    i = 0
    while length > 12:
        a, b, c = (a + word(i)) & M, (b + word(i + 4)) & M, (c + word(i + 8)) & M
        a = (a - c) & M; a ^= rot(c, 4); c = (c + b) & M                     # noqa: E702
        b = (b - a) & M; b ^= rot(a, 6); a = (a + c) & M                     # noqa: E702
        c = (c - b) & M; c ^= rot(b, 8); b = (b + a) & M                     # noqa: E702
        a = (a - c) & M; a ^= rot(c, 16); c = (c + b) & M                    # noqa: E702
        b = (b - a) & M; b ^= rot(a, 19); a = (a + c) & M                    # noqa: E702
        c = (c - b) & M; c ^= rot(b, 4); b = (b + a) & M                     # noqa: E702
        length -= 12
        i += 12
    if length == 0:
        return c
    a = (a + word(i)) & M                  # the last 1 … 12 bytes, padded with zeros
    if length > 4:
        b = (b + word(i + 4)) & M
    if length > 8:
        c = (c + word(i + 8)) & M
    c ^= b; c = (c - rot(b, 14)) & M                                          # noqa: E702
    a ^= c; a = (a - rot(c, 11)) & M                                          # noqa: E702
    b ^= a; b = (b - rot(a, 25)) & M                                          # noqa: E702
    c ^= b; c = (c - rot(b, 16)) & M                                          # noqa: E702
    a ^= c; a = (a - rot(c, 4)) & M                                           # noqa: E702
    b ^= a; b = (b - rot(a, 14)) & M                                          # noqa: E702
    c ^= b; c = (c - rot(b, 24)) & M                                          # noqa: E702
    return c


def _read_structure(f: h5py.File, path: Path, writing: bool) -> tuple:
    """Everything but the values' data: the header, every axis and group whole (axes are small
    next to the data), and each value described (shape, type, dimensions). `load` and `info`
    read files through it; the values' data is read afterwards."""
    d = _read_header(f, path)
    for group in ("axes", "values"):
        if not isinstance(f.get(group), h5py.Group):
            raise LBDError(f"{path.name} has no /{group} group; it breaks the LBD format", cause=YOUR_FILE, rule="1")
    for name, obj in f["axes"].items():
        if isinstance(obj, h5py.Group):
            _read_group(d, name, obj, path)
        else:
            d.axes[name] = _read_axis(name, obj, path)
    described = {name: _describe_value(name, ds, path) for name, ds in f["values"].items()}
    for v in described.values():
        v._owner = d
    _resolve_dims(d, described, path)
    if writing:                     # a growing axis, a group's levels and their values may be caught mid-write
        _same_lengths(d, described)
    d._kept = _read_kept(f, path, writing)
    if getattr(d, "_edited_unread", False):          # kept as it was, as an attribute LBD doesn't know
        d._kept["attrs"].setdefault("/", {})["edited"] = (f.attrs["edited"], f.attrs.get_id("edited").dtype)
    return d, described


def _read_group(d: Dataset, name: str, grp: h5py.Group, path: Path) -> None:
    """An axis group (spec §1.8): its axes, level by level, with each point's parent."""
    _check_loaded_name(name, path)
    if name in d.axes:
        raise LBDError(f"{path.name}: '{name}' is used by an axis and a group", cause=YOUR_FILE, rule="1.8")
    if "order" not in grp.attrs:
        raise LBDError(f"{path.name}: the axis group '{name}' has no 'order' attribute; it breaks the LBD format", cause=YOUR_FILE, rule="1.8")
    order = _axes_list(_attr_str(grp, "order", "", path))
    if not order or len(set(order)) != len(order):
        raise LBDError(f"{path.name}: the axis group '{name}' has an invalid order {order}", cause=YOUR_FILE, rule="1.8")
    for k, a in enumerate(order):
        if a in d.axes or a in d.groups:
            raise LBDError(f"{path.name}: '{a}' (in group '{name}') is used twice", cause=YOUR_FILE, rule="1.8")
        ax = _read_axis(a, grp.get(a), path, f"/axes/{name}/{a}", in_group=True)
        ax.group = name
        if k:
            raw = grp.get(a + "._parent")
            if not isinstance(raw, h5py.Dataset):
                raise LBDError(f"{path.name}: axis '{a}' of group '{name}' has no '{a}._parent'; it breaks the LBD format", cause=YOUR_FILE, rule="1.8")
            par = np.asarray(raw[()])
            if par.ndim != 1 or par.dtype.kind not in "iu":
                raise LBDError(f"{path.name}: '{a}._parent' must be 1-D integers, got {par.dtype} {par.shape}", cause=YOUR_FILE, rule="1.8")
            ax.parent = par.astype(np.int64)
        d.axes[a] = ax
    d.groups[name] = Group(name, order)


def _resolve_dims(d: Dataset, values: Dict[str, Value], path: Path) -> None:
    """Each value's axes as the file lists them → its dimensions (a fixed axis, or a group's
    level). A value's data point is on the value (format 3.0: `point_shape`, read already). Files
    of format 1.2 – 2.1 stored a data point's dimensions as axes with role "point", listed last:
    this is the one place that turns them into the value's data point (they leave `d.axes`)."""
    from . import groups

    trailing: Dict[str, int] = {}
    for v in values.values():
        names = list(v.axes)
        k = len(names)
        while not v._point_attr and k > 0 and names[k - 1] in d.axes and d.axes[names[k - 1]].point_of is not None:
            k -= 1
        for a in names[k:]:
            trailing[a] = trailing.get(a, 0) + 1
        try:
            dims = groups.dimensions(d, names[:k], f"value '{v.name}'")
        except LBDError as e:
            raise LBDError(f"{path.name}: {e}", cause=YOUR_FILE, rule="2") from None
        inside = len(v.point_shape) if v._point_attr else len(names) - k
        if len(dims) + inside != len(v.shape):
            raise LBDError(f"{path.name}: value '{v.name}' has {len(v.shape)} dimension(s) but axes={names}"
                           + (f" and point_shape={v.point_shape}" if v._point_attr else ""), cause=YOUR_FILE, rule="2")
        if not v._point_attr:                          # the old form: names and labels kept for plots
            v._point = [dataclasses.replace(d.axes[a], point_of=v.name) for a in names[k:]]
            v.point_shape = tuple(v.shape[len(dims):])
            v.elements = [p.elements for p in v._point]
            v.point_labels = [None] * len(v._point)
        v.axes = [a for dim in dims for a in dim]
        v.dims = dims
    for name, a in list(d.axes.items()):
        if a.point_of is None:
            continue
        swept = [v.name for v in values.values() if name in v.axes]
        if trailing.get(name) and swept:
            raise LBDError(f"{path.name}: axis '{name}' is a dimension of a data point of some values and a "
                           f"sweep axis of {swept}; it can't be both", cause=YOUR_FILE, rule="2")
        if trailing.get(name):
            del d.axes[name]
        else:
            a.point_of = None
            _warn(f"{path.name}: axis '{name}' is marked as a dimension of a data point (role 'point') "
                  "but no value's data point uses it; it is read as a sweep axis", cause=YOUR_FILE, rule="1.2")


def _read_header(f: h5py.File, path: Path) -> Dataset:
    fmt = _attr_str(f, "lbd_format", "", path)
    if fmt != "LBD":
        raise LBDError(f"{path.name} is not an LBD file (missing lbd_format='LBD')", cause=YOUR_FILE, rule="1.1")
    ver = _attr_str(f, "lbd_version", "", path)
    _check_version(ver, path)
    d = Dataset(title=_attr_str(f, "title", "", path), description=_attr_str(f, "description", "", path))
    d._created = d._created_read = _attr_str(f, "created", "", path) or None
    if d._created is not None:
        try:
            _created_text(d._created)
        except LBDError:
            _warn(f"{path.name}: its created {d._created!r} isn't an ISO-8601 date and time; it is read as this "
                  "text, and saving the file keeps it unchanged", cause=YOUR_FILE, rule="1.1")
    d.writer = _attr_str(f, "writer", "", path) or None
    for attr in ("id", "parent_id"):
        text = _attr_str(f, attr, "", path)
        if text and not _UUID_RE.match(text):
            _warn(f"{path.name}: its {attr} {text!r} is not a UUID; reading it without one", cause=YOUR_FILE, rule="1.1")
            text = ""
        setattr(d, "_" + attr, text.lower() or None)
    d.lbd_version = d._file_version = ver
    d.path = path
    d._recovered_by = _attr_str(f, "recovered_by", "", path) or None
    if "edited" in f.attrs:
        from . import _protect

        raw = _attr_str(f, "edited", "", path)
        got = _protect.parse(raw) if raw else []
        if got is None:
            _warn(f"{path.name}: its 'edited' note isn't a JSON list of edits; it is kept unchanged, and a "
                  "change of measured data saved over it replaces it", cause=YOUR_FILE, rule="7.1")
            d._edited_unread = True
        else:
            d._edited = got
    if "meta" in f:
        d._meta = Meta._unchecked(_read_meta(f["meta"], path, "/meta"))
    else:
        _warn(f"{path.name} has no /meta group (the format requires one); reading it without metadata", cause=YOUR_FILE, rule="1.4")
    if "plot" in f:
        g = f["plot"]
        spec = _attr_json(g, "spec", path)
        d._plot, d._plot_unknown, d._plot_older = _split_spec(spec, path)
        d._style, d._style_older = _split_style(_attr_json(g, "style", path))
        d._style_name = _attr_str(g, "style_name", "", path) or None
        d._style_base, d._style_base_older = _split_style(_attr_json(g, "style_base", path))
        d.matplotlib = _attr_str(g, "matplotlib", "", path) or None
        d._plot_extras = {k: g.attrs[k] for k in g.attrs if k not in PLOT_ATTRS}
        _say_older_parts(d, path)
    if "labels" in f:
        d._labels = _labels.read(f["labels"], path)
    return d


def _check_version(ver: str, path: Path) -> None:
    m = re.match(r"^(\d+)\.(\d+)$", ver)
    if not m:
        raise LBDError(f"{path.name}: invalid lbd_version {ver!r} (expected '<major>.<minor>')", cause=YOUR_FILE, rule="1.1")
    major, minor = int(m.group(1)), int(m.group(2))
    if major > _FORMAT_MAJOR:
        raise LBDVersionError(
            f"{path.name} uses LBD format {ver}, but this lbd package ({VERSION_TEXT}) only supports "
            f"formats up to {_FORMAT_MAJOR}.x. Please update lbd.", cause=YOUR_FILE, rule="6"
        )
    if major not in _LATEST_MINOR:
        raise LBDError(f"{path.name}: LBD format {ver} doesn't exist (the first version is 1.0)", cause=YOUR_FILE, rule="6")
    if minor > _LATEST_MINOR[major]:
        _warn(f"{path.name} uses LBD format {ver}, newer than {major}.{_LATEST_MINOR[major]}; some "
              "content may be ignored. Consider updating lbd.", cause=YOUR_FILE, rule="6")


def _version_needed(d: "Dataset") -> str:
    """The lowest format version that holds `d`'s content (spec §6): 1.2 for a grid, 2.0 with an
    axis group, 3.0 with a data point of a shape; 1.3 / 2.1 with labels, 1.4 / 2.2 with a value's
    categories (3.0 has both)."""
    if any(v.point_shape for v in d.values.values()):
        return _POINT_VERSION
    major = 2 if d.groups else 1
    if any(v.categories for v in d.values.values()):
        return f"{major}.{_CATEGORIES_MINOR[major]}"
    if _has_labels(d._labels):
        return f"{major}.{_LABELS_MINOR[major]}"
    return _GROUP_VERSION if d.groups else _GRID_VERSION


def _has_labels(labels: Labels) -> bool:
    """Whether the file gets a /labels group: labels set, or set and all removed again."""
    return bool(labels) or labels.written is not None


def _raise_version_for_labels(f: h5py.File, path: Path) -> None:
    """An existing file that gets /labels: its version raised to the first one with labels."""
    ver = _attr_str(f, "lbd_version", "", path)
    major, minor = (int(x) for x in ver.split("."))
    if minor < _LABELS_MINOR[major]:
        f.attrs["lbd_version"] = f"{major}.{_LABELS_MINOR[major]}"


def _read_axis(name: str, ds: Any, path: Path, where: Optional[str] = None, in_group: bool = False) -> Axis:
    where = where or f"/axes/{name}"
    if not isinstance(ds, h5py.Dataset):
        raise LBDError(f"{path.name}: {where} is not a dataset" if ds is not None else f"{path.name}: {where} is missing", cause=YOUR_FILE, rule="1.2")
    _check_loaded_name(name, path)
    data = np.asarray(ds[()])
    if data.ndim != 1 or data.dtype.kind not in "iuf":
        raise LBDError(f"{path.name}: axis '{name}' must be 1-D real numbers, got {data.dtype} {data.shape}", cause=YOUR_FILE, rule="1.2")
    axis = Axis(name, data, unit=_attr_str(ds, "unit", "", path), label=_attr_str(ds, "label", name, path))
    if not in_group and data.dtype.kind == "f" and not np.all(np.isfinite(data)):
        _warn(f"{path.name}: axis '{name}' holds NaN or infinite numbers, which the format doesn't allow (spec §1.2); "
              "it is read as it is, but a save is refused until they are replaced by finite numbers", cause=YOUR_FILE)
    if in_group:
        if "elements" in ds.attrs or "role" in ds.attrs:
            _warn(f"{path.name}: axis '{name}' is in a group, where elements and role aren't used; they are ignored", cause=YOUR_FILE, rule="1.2")
        return axis
    if "elements" in ds.attrs:
        raw = _attr_to_python(ds.attrs["elements"], path)
        if isinstance(raw, str):                       # one text, written as a single string
            raw = [raw]
        if isinstance(raw, list) and len(raw) == data.size and all(isinstance(e, str) for e in raw):
            axis.elements = raw
        else:
            _warn(f"{path.name}: axis '{name}' has elements that aren't one text per position "
                  f"({len(raw) if isinstance(raw, list) else type(raw).__name__} for {data.size} positions); "
                  "they are ignored", cause=YOUR_FILE, rule="1.2")
    if "role" in ds.attrs:                         # format 1.2 – 2.1: a data point's dimension as an axis
        role = _attr_str(ds, "role", "", path)
        if role == "point":
            axis.point_of = "?"                        # which value's: _resolve_dims finds out
        else:
            _warn(f"{path.name}: axis '{name}' has an unknown role {role!r}; it is read as a sweep axis", cause=YOUR_FILE, rule="1.2")
    return axis


def _describe_value(name: str, ds: Any, path: Path) -> Value:
    if not isinstance(ds, h5py.Dataset):
        raise LBDError(f"{path.name}: /values/{name} is not a dataset", cause=YOUR_FILE, rule="1.3")
    _check_loaded_name(name, path)
    is_bool = _bool_flag(ds, name, path)
    dtype = "bool" if is_bool else str(ds.dtype)
    if not is_bool and dtype not in _ALLOWED_DTYPES:
        raise LBDError(f"{path.name}: value '{name}' has unsupported type {ds.dtype}", cause=YOUR_FILE, rule="3")
    if is_bool and ds.dtype != np.uint8:
        raise LBDError(f"{path.name}: boolean value '{name}' must be stored as uint8, not {ds.dtype}", cause=YOUR_FILE, rule="3")
    v = Value(
        name,
        None,
        _axes_list(_attr_str(ds, "axes", "", path)),
        unit=_attr_str(ds, "unit", "", path),
        label=_attr_str(ds, "label", name, path),
        shape=tuple(ds.shape),
        dtype=dtype,
    )
    point = _read_point(ds, name, path)
    if point is not None:
        v.point_shape, v.elements, v.point_labels = point
        v._point_attr = True
    if "categories" in ds.attrs:                   # what its numbers stand for (format 1.4 / 2.2 / 3.0)
        raw = _attr_to_python(ds.attrs["categories"], path)
        raw = [raw] if isinstance(raw, str) else raw
        if isinstance(raw, list) and raw and all(isinstance(t, str) for t in raw):
            v.categories = raw
        else:
            _warn(f"{path.name}: value '{name}' has categories that aren't a list of texts; they are ignored "
                  "(its numbers are shown)", cause=YOUR_FILE, rule="1.3")
    return v


def _write_point(ds: h5py.Dataset, v: Value) -> None:
    """A value's data point on its dataset (format 3.0, spec §1.3): its shape, and where given
    the names of its positions (`point_elements`) and of its dimensions (`point_labels`), as
    JSON lists with one entry per dimension (`null`: none). Ones copied with the data (a value
    opened with `lbd.open`) are replaced."""
    for key in ("point_shape", "point_elements", "point_labels", "categories"):
        if key in ds.attrs:
            del ds.attrs[key]
    if v.categories:                               # what its numbers stand for (spec §1.3)
        ds.attrs.create("categories", np.array(v.categories, dtype=object), dtype=_STR_DTYPE)
    if not v.point_shape:
        return
    ds.attrs["point_shape"] = np.asarray(v.point_shape, dtype=np.int64)
    n = len(v.point_shape)
    elements = list(v.elements) + [None] * (n - len(v.elements))
    labels = list(v.point_labels) + [None] * (n - len(v.point_labels))
    if any(e is not None for e in elements):
        ds.attrs["point_elements"] = json.dumps(elements, ensure_ascii=False)
    if any(lab is not None for lab in labels):
        ds.attrs["point_labels"] = json.dumps(labels, ensure_ascii=False)


def _read_point(ds: h5py.Dataset, name: str, path: Path):
    """(point_shape, elements, point_labels) of a value written as format 3.0, or None (one number
    each, or a file of 1.2 – 2.1, whose data point dimensions are axes). A wrong shape is an
    error; names that don't fit are left out with a warning, as an axis's elements."""
    if "point_shape" not in ds.attrs:
        for key in ("point_elements", "point_labels"):
            if key in ds.attrs:
                _warn(f"{path.name}: value '{name}' has {key} but no point_shape; it is ignored", cause=YOUR_FILE, rule="1.3")
        return None
    raw = np.asarray(ds.attrs["point_shape"])
    if raw.ndim > 1 or (raw.size and raw.dtype.kind not in "iu") or (raw.size and np.any(raw < 1)):
        raise LBDError(f"{path.name}: value '{name}' has point_shape {raw.tolist()!r}; it must be a list of "
                       "whole numbers ≥ 1 (the shape of one data point)", cause=YOUR_FILE, rule="1.3")
    point = tuple(int(n) for n in np.atleast_1d(raw))
    if len(point) > len(ds.shape) or tuple(ds.shape[len(ds.shape) - len(point):]) != point:
        raise LBDError(f"{path.name}: value '{name}' has shape {tuple(ds.shape)}, which doesn't end with its "
                       f"point_shape {point}: the data must be the swept dimensions, then the data point", cause=YOUR_FILE, rule="1.3")

    def listed(key: str, check, what: str) -> List[Any]:
        out: List[Any] = [None] * len(point)
        if key not in ds.attrs:
            return out
        try:
            got = json.loads(_attr_str(ds, key, "", path))
        except ValueError:
            got = None
        if not isinstance(got, list) or len(got) != len(point):
            _warn(f"{path.name}: value '{name}' has {key} that isn't a list with one entry per dimension of its "
                  f"data point ({len(point)}); it is ignored", cause=YOUR_FILE, rule="1.3")
            return out
        for k, (entry, n) in enumerate(zip(got, point)):
            if entry is None or check(entry, n):
                out[k] = entry
            else:
                _warn(f"{path.name}: value '{name}': {key} of dimension {k + 1} isn't {what}; it is ignored", cause=YOUR_FILE, rule="1.3")
        return out

    elements = listed("point_elements", lambda e, n: isinstance(e, list) and len(e) == n
                      and all(isinstance(t, str) for t in e), "one text per position")
    labels = listed("point_labels", lambda e, n: isinstance(e, str), "a text")
    return point, elements, labels


def _bool_flag(ds: h5py.Dataset, name: str, path: Path) -> bool:
    if "lbd_bool" not in ds.attrs:
        return False
    raw = _attr_to_python(ds.attrs["lbd_bool"], path)
    if isinstance(raw, bool) or not isinstance(raw, int) or raw not in (0, 1):
        raise LBDError(f"{path.name}: value '{name}' has an invalid lbd_bool flag {raw!r} (must be 0 or 1)", cause=YOUR_FILE, rule="3")
    return raw == 1


def _same_lengths(d: Dataset, values: Dict[str, Value]) -> None:
    """In a file being written, keep what is complete: each group level's points up to the
    shortest of its coordinates and parents and up to the first point whose parent isn't
    there yet, and each axis (or level) and the values along it cut to the length all of them
    have reached (the writer extends them one after the other)."""
    changed = True
    while changed:
        changed = False
        for g in d.groups.values():
            above = None
            for name in g.order:
                ax = d.axes[name]
                n = len(ax.data) if ax.parent is None else min(len(ax.data), len(ax.parent))
                if ax.parent is not None:
                    late = np.flatnonzero(np.asarray(ax.parent[:n]) >= above)
                    n = int(late[0]) if late.size else n
                if n < len(ax.data) or (ax.parent is not None and n < len(ax.parent)):
                    ax.data = ax.data[:n]
                    ax.parent = None if ax.parent is None else ax.parent[:n]
                    changed = True
                above = n
        for a, axis in d.axes.items():
            along = [v.shape[i] for v in values.values() for i, dim in enumerate(v.dims)
                     if dim[-1] == a and i < len(v.shape)]
            n = min([len(axis)] + along)
            if n < len(axis):
                axis.data = axis.data[:n]
                if axis.parent is not None:
                    axis.parent = axis.parent[:n]
                changed = True
            for v in values.values():
                v.shape = tuple(min(k, n) if i < len(v.dims) and v.dims[i][-1] == a else k
                                for i, k in enumerate(v.shape))


def _read_value_data(ds: h5py.Dataset, v: Value, path: Path, part: tuple = ()) -> np.ndarray:
    arr = np.asarray(ds[part] if part else ds[()])
    if v.dtype == "bool":
        if arr.size and arr.max() > 1:
            _warn(f"{path.name}: boolean value '{v.name}' contains numbers other than 0 and 1; "
                  "they are read as True", cause=YOUR_FILE, rule="3")
        arr = arr.astype(bool)
    return arr


def _read_grown(path: PathLike, axis: str, values: Dict[str, "Value"], start: int
                ) -> Optional[Tuple[np.ndarray, Dict[str, np.ndarray]]]:
    """A file being written (spec §7) that grows along its fixed axis `axis`, the first dimension
    of each of `values`: their rows from `start` on (the axis's points and each value's rows, as
    `load` reads them), up to the rows all of them have (the writer extends them one after the
    other). Reads only those rows, never the whole axis (plan 19, 19.15). None when the file
    can't be read so (it changed in another way, or isn't open for reading while written)."""
    try:
        with _open(Path(path), "r", swmr=True) as f:
            ax = f["axes"][axis]
            sets = {name: f["values"][name] for name in values}
            for ds in (ax, *sets.values()):
                ds.refresh()
            if ax.ndim != 1 or any(ds.ndim != len(values[n].shape) or ds.shape[1:] != tuple(values[n].shape[1:])
                                   for n, ds in sets.items()):
                return None
            n = min([ax.shape[0]] + [ds.shape[0] for ds in sets.values()])
            if n < start:
                return None
            rows = np.asarray(ax[start:n])
            return rows, {name: _read_value_data(ds, values[name], Path(path), (slice(start, n),))
                          for name, ds in sets.items()}
    except (OSError, KeyError, ValueError, LBDError):
        return None


def _validate_loaded(d: Dataset, path: Path) -> None:
    from . import groups

    for g in d.groups.values():
        above = None
        for k, name in enumerate(g.order):
            ax = d.axes[name]
            if ax.data.dtype.kind == "f" and not np.all(np.isfinite(ax.data)):
                raise LBDError(f"{path.name}: axis '{name}' of group '{g.name}' contains NaN or inf", cause=YOUR_FILE, rule="1.8")
            if k:
                par = ax.parent
                if len(par) != len(ax.data):
                    raise LBDError(f"{path.name}: '{name}._parent' has {len(par)} entries for {len(ax.data)} points", cause=YOUR_FILE, rule="1.8")
                if par.size and (par.min() < 0 or par.max() >= above):
                    raise LBDError(f"{path.name}: '{name}._parent' points outside '{g.order[k - 1]}' "
                                   f"(0 … {above - 1})", cause=YOUR_FILE, rule="1.8")
            keys = np.stack([np.zeros(len(ax.data)) if ax.parent is None else ax.parent.astype(float),
                             ax.data.astype(float)], axis=1) if len(ax.data) else np.zeros((0, 2))
            if len(np.unique(keys, axis=0)) != len(keys):
                _warn(f"{path.name}: group '{g.name}' has the same point twice on level '{name}' "
                      "(same coordinate under the same outer point); both are kept", cause=YOUR_FILE, rule="1.8")
            above = len(ax.data)
    for v in d.values.values():
        if v.name in d.axes or v.name in d.groups:
            raise LBDError(f"{path.name}: '{v.name}' is used by an {'axis' if v.name in d.axes else 'group'} and a value", cause=YOUR_FILE, rule="4")
        for i, dim in enumerate(v.dims):
            n = groups.dim_length(d, dim)
            if n != v.shape[i]:
                what = f"the level {','.join(dim)} has {n} points" if groups.is_group_dim(d, dim) \
                    else f"axis '{dim[0]}' has length {n}"
                raise LBDError(f"{path.name}: value '{v.name}': dimension {i} has size {v.shape[i]} but {what}", cause=YOUR_FILE, rule="2")


def _point_axes(v: Value) -> List[Axis]:
    """An axis for each dimension of `v`'s data points (0 … n−1), for drawing code's flat view,
    marked `point_of`: named as a file of format 1.2 – 2.1 named it (saved views use the name),
    else `<value>[k]` (no axis can have that name); labelled "<value's label> <point label>"
    ("Covariance row"), else as the old file said, else the value's label (and "dimension k")."""
    out = []
    for k, n in enumerate(v.point_shape):
        known = v._point[k] if k < len(v._point) else None
        named = v.point_labels[k] if k < len(v.point_labels) else None
        if named:
            label = f"{v.label} {named}"
        elif known is not None:
            label = known.label
        else:
            label = v.label if len(v.point_shape) == 1 else f"{v.label} dimension {k + 1}"
        out.append(Axis(known.name if known is not None else f"{v.name}[{k + 1}]", np.arange(n),
                        unit=known.unit if known is not None else "", label=label,
                        elements=v.elements[k] if k < len(v.elements) else None, point_of=v.name))
    return out


def _file_axes(d: Dataset) -> List[Axis]:
    """Every fixed axis the file stores under /axes (a group's are in its own group)."""
    return [a for a in d.axes.values() if a.group is None]


def _flat_view(d: Dataset) -> Dataset:
    """`d` with one axis per dimension of every value: a data point's dimensions are axes
    (`_point_axes`, marked `point_of`), listed last in the value's `axes`.
    A level of an axis group is one dimension: its axis (the level's last) is drawn against
    the point number, 0 … n−1, for now (it keeps `group`, so drawing code can say so).

    For drawing code (`lbd.plot`, LBD Viewer), which handles every dimension as an axis. It
    shares the arrays with `d`; a flat view of a flat view is itself."""
    if getattr(d, "_flat", False):
        return d
    flat = copy.copy(d)
    flat._unflat = d                    # the real coordinates of a group's points
    flat.axes = dict(d.axes)
    for name, a in d.axes.items():
        if a.group is not None:
            flat.axes[name] = Axis(name, np.arange(len(a.data)), label=f"{a.label} (point number)", group=a.group)
    flat.values = {}
    for name, v in d.values.items():
        pts = _point_axes(v)
        for p in pts:
            flat.axes.setdefault(p.name, p)
        names = [dim[-1] for dim in v.dims] + [p.name for p in pts]
        flat.values[name] = dataclasses.replace(v, axes=names, dims=[(a,) for a in names], _point=[])
    flat._flat = True
    return flat


# ---- helpers ---------------------------------------------------------------


def _check_read_categories(v: "Value", path: Path) -> None:
    """A value read with categories whose numbers don't all have one (not whole, out of range):
    said once; those numbers are shown as numbers (spec §1.3)."""
    try:
        _check_categories(v.categories, v.data, v.name)
    except LBDError as e:
        _warn(f"{path.name}: {e}; those numbers are shown as numbers", cause=YOUR_FILE, rule="1.3")


def _check_categories(categories: Any, data: Any, name: str) -> List[str]:
    """`categories` of a value: texts, and (when the data is given) data of whole numbers 0 … n−1
    or NaN (not measured)."""
    cats = _check_elements(categories, None, f"value '{name}': categories")
    if data is None or hasattr(data, "_source"):
        return cats
    arr = np.asarray(data)
    if arr.dtype.kind not in "iuf":
        raise LBDError(f"value '{name}': categories name whole numbers 0 … {len(cats) - 1}; its data is {arr.dtype}", cause=YOUR_ACTION)
    shown = arr[np.isfinite(arr)] if arr.dtype.kind == "f" else arr
    bad = shown[(shown != np.round(shown)) | (shown < 0) | (shown >= len(cats))] if shown.size else shown
    if bad.size:
        raise LBDError(f"value '{name}': with {len(cats)} categories its numbers must be whole numbers 0 … "
                       f"{len(cats) - 1} (or NaN: not measured), but it holds {bad.flat[0]!r}", cause=YOUR_ACTION)
    return cats


def _point_labels(labels: Any, point: tuple, name: str) -> List[Optional[str]]:
    """`point_labels` of add_value: a text (or None) per dimension of a data point."""
    if labels is None:
        return [None] * len(point)
    labels = [labels] if isinstance(labels, str) else list(labels)    # one text: a vector's
    if len(labels) != len(point):
        raise LBDError(f"value '{name}': point_labels must have one entry per dimension of a data point "
                       f"({len(point)}), not {len(labels)}", cause=YOUR_ACTION)
    for lab in labels:
        if lab is not None and not isinstance(lab, str):
            raise LBDError(f"value '{name}': point_labels must be texts (or None), not {type(lab).__name__}", cause=YOUR_ACTION)
    return labels


def _check_name(name: Any) -> str:
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise LBDError(
            f"invalid name {name!r}: must start with a letter and contain only letters, digits and '_' (max 63)", cause=YOUR_ACTION
        )
    return name


def _check_elements(elements: Any, n: Optional[int], where: str) -> List[str]:
    """A list of texts, one per position (n of them, if given)."""
    if isinstance(elements, str) or not isinstance(elements, (list, tuple, np.ndarray)):
        raise TypeError(f"{where}: elements must be a list of texts, one per position, not {type(elements).__name__}")
    items = list(elements)
    bad = [e for e in items if not isinstance(e, str)]
    if bad:
        raise TypeError(f"{where}: elements must be texts; {bad[0]!r} is a {type(bad[0]).__name__}")
    if not items:
        raise LBDError(f"{where}: elements is empty; give one text per position", cause=YOUR_ACTION)
    if n is not None and len(items) != n:
        raise LBDError(f"{where}: {len(items)} elements for {n} positions; give one text per position", cause=YOUR_ACTION)
    return items


def _check_fits(arr: np.ndarray, dtype: str, name: str) -> np.ndarray:
    """Data for a value of type `dtype`: complex refused for real values, integers and booleans
    only when exactly representable."""
    if np.iscomplexobj(arr) and not dtype.startswith("complex"):
        raise LBDError(f"write: '{name}' is real ({dtype}); refusing to drop an imaginary part", cause=YOUR_ACTION)
    if dtype == "bool":
        if arr.dtype != np.bool_ and not np.all(np.isin(arr, (0, 1))):
            raise LBDError(f"write: '{name}' is boolean; give True/False (or 0/1)", cause=YOUR_ACTION)
    elif dtype.startswith(("int", "uint")):
        if arr.dtype.kind == "f" and not np.all(np.isfinite(arr) & (arr == np.round(arr))):
            raise LBDError(f"write: '{name}' holds whole numbers ({dtype}); got {arr.ravel()[:3]}", cause=YOUR_ACTION)
        info = np.iinfo(dtype)
        if arr.size and (np.min(arr) < info.min or np.max(arr) > info.max):
            raise LBDError(f"write: '{name}' ({dtype}) can't hold {np.min(arr)} … {np.max(arr)}", cause=YOUR_ACTION)
    return arr


def _check_shape(shape: Any, name: str) -> tuple:
    """A data point's shape: a tuple of positive ints (`()` for one number)."""
    if shape is None:
        return ()
    if isinstance(shape, (int, np.integer)) and not isinstance(shape, bool):
        shape = (shape,)
    if not isinstance(shape, (tuple, list)) or not all(
            isinstance(n, (int, np.integer)) and not isinstance(n, bool) for n in shape):
        raise TypeError(f"value '{name}': shape must be a tuple of whole numbers such as (3,) or (2, 2), not {shape!r}")
    if any(n < 1 for n in shape):
        raise LBDError(f"value '{name}': shape {tuple(shape)} has an empty dimension", cause=YOUR_ACTION)
    return tuple(int(n) for n in shape)


def _value_elements(elements: Any, point: tuple, name: str) -> List[Optional[List[str]]]:
    """The elements of each dimension of a data point (None: numbered)."""
    where = f"value '{name}'"
    if elements is None:
        return [None] * len(point)
    if not point:
        raise LBDError(f"{where}: elements name the positions in a data point; give shape= too "
                       "(each data point here is one number)", cause=YOUR_ACTION)
    items = list(elements) if isinstance(elements, (list, tuple)) else None
    if items is None:
        raise TypeError(f"{where}: elements must be a list of texts, or one list per dimension of a data point")
    if len(point) == 1 and all(isinstance(e, str) for e in items):
        return [_check_elements(items, point[0], where)]
    if len(items) != len(point):
        raise LBDError(f"{where}: give one list of elements per dimension of a data point "
                       f"({len(point)} for shape={point}), or None for a dimension left numbered", cause=YOUR_ACTION)
    return [None if e is None else _check_elements(e, n, f"{where}, dimension {k + 1} of a data point")
            for k, (e, n) in enumerate(zip(items, point))]


def _check_loaded_name(name: str, path: Path) -> None:
    if not _NAME_RE.match(name):
        raise LBDError(f"{path.name}: invalid axis/value name {name!r}", cause=YOUR_FILE, rule="4")


_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def new_uuid7() -> str:
    """A new UUID version 7 (RFC 9562): the Unix time in milliseconds (48 bits) and 74 random
    bits from the operating system's secure source (`os.urandom`), never from a seeded
    generator, so `random.seed` / `numpy.random.seed` never repeat an id, and processes saving
    at the same moment (also forked ones) get different ids."""
    if hasattr(_uuid, "uuid7"):                       # Python 3.14+
        return str(_uuid.uuid7())
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")      # 80 bits; 74 used
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76                                # version 7
    value |= ((rand >> 62) & 0xFFF) << 64             # rand_a: 12 bits
    value |= 0b10 << 62                               # variant 10
    value |= rand & ((1 << 62) - 1)                   # rand_b: 62 bits
    return str(_uuid.UUID(int=value))


def _same_target(a: Path, b: Path) -> bool:
    """Whether two paths name the same file (also before the second exists)."""
    ra, rb = Path(a).expanduser().resolve(), Path(b).expanduser().resolve()
    return os.path.normcase(str(ra)) == os.path.normcase(str(rb))


def _created_text(value: Any) -> str:
    """`created` as stored: ISO-8601 text with a UTC offset. A `datetime`, or a text in that form
    (kept as written); a time without an offset gets this computer's offset."""
    if isinstance(value, _dt.datetime):
        when = value if value.tzinfo is not None else value.astimezone()
        return when.isoformat(timespec="seconds" if not when.microsecond else "microseconds")
    if isinstance(value, str):
        text = value.strip()
        try:
            # Python before 3.11 doesn't read "Z" for UTC
            when = _dt.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
        except ValueError:
            when = None
        if when is not None and len(text) > 10:          # a time, not only a date
            return text if when.tzinfo is not None else when.astimezone().isoformat(timespec="seconds")
    raise LBDError(f"created must be a date and time: a datetime, or ISO-8601 text such as "
                   f"'2026-10-13T16:09:00+08:00', not {value!r}", cause=YOUR_ACTION)


def _check_text(value: Any, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} must be a string, not {type(value).__name__} ({value!r})")
    return value


def _check_style_name(name: Any) -> str:
    if not isinstance(name, str):
        raise TypeError(f"style_name must be a string or None, not {type(name).__name__}")
    if not name.strip():
        raise LBDError("style_name must not be empty; use None to remove it", cause=YOUR_ACTION)
    return name


def _json_text(obj: Any, what: str) -> str:
    try:
        return json.dumps(obj, allow_nan=False, ensure_ascii=False)
    except ValueError:
        raise LBDError(f"{what} contains NaN or inf, which JSON can't store", cause=YOUR_ACTION) from None
    except TypeError as e:
        raise LBDError(f"{what} can't be stored as JSON: {e}", cause=YOUR_ACTION) from None


def is_older_view(spec: Any) -> bool:
    """Whether a saved view (a dict) is of an older LBD: without `lbd_view`, or below 2 (spec §1.5)."""
    if not isinstance(spec, Mapping):
        return False
    v = spec.get("lbd_view")
    return not (isinstance(v, int) and not isinstance(v, bool) and v >= VIEW_VERSION)


def older_view_text(spec: Mapping[str, Any], where: str = "") -> str:
    """The words for a saved view of an older LBD, which is not read (plan 28a, D3)."""
    pre = f"{where}: " if where else ""
    v = spec.get("lbd_view")
    made = f"view version {v}" if v is not None else "no view version"
    return (f"{pre}its saved view was made by an older LBD ({made}; this LBD reads version {VIEW_VERSION}) and is "
            "not read: it is drawn as a file without a saved view. Save a view again to replace it")


# Whose words the notes on a file's older own style say what to do in (plan 28a, recheck R-9):
# "python" (d.style, d.set_style) for lbd.load in a program; LBD Viewer sets "viewer" in its own
# processes, where the user does it with Save view.
OLDER_PART_WORDS = "python"


def older_style_part_text(key: str, style: Mapping[str, Any], style_name: Optional[str], where: str = "") -> str:
    """The words for a file's own style changes (`key` "style") or complete style ("style_base")
    of an older LBD, which are not read (plan 28a, D3)."""
    pre = f"{where}: " if where else ""
    v = style.get("lbd_style")
    made = (f"({'style version ' + json.dumps(v) if v is not None else 'no style version'}; "
            f"this LBD reads version {STYLE_VERSION})")
    viewer = OLDER_PART_WORDS == "viewer"
    if key == "style":
        return (f"{pre}its own style changes (/plot style) were made by an older LBD {made} and are not read: "
                + ("the file is drawn without them; older styles are not converted. They stay in the file until "
                   "Save view replaces them" if viewer else
                   "d.style is None, and the file is drawn without them; older styles are not converted. They "
                   "stay in the file until d.style is set"))
    drawn = ("the default preset" if style_name is None
             else f"the preset named by the file ({style_name!r}) if there is one here, else the default preset")
    return (f"{pre}its complete style (/plot style_base) was made by an older LBD {made} and is not read: "
            + (f"the file is drawn with {drawn}. It stays in the file until Save view replaces it" if viewer else
               f"d.style_base is None, and the file is drawn with {drawn}. It stays in the file until d.set_style "
               "replaces it"))


def _say_older_parts(d: "Dataset", path: Path) -> None:
    """Reading a file says once, in words, what of its saved view and style an older LBD wrote
    and is not read (spec §1.5), as MATLAB and Julia do. Drawing it doesn't say it again."""
    if d._plot_older is not None:
        _warn(older_view_text(d._plot_older, path.name), cause=YOUR_FILE, rule="1.5")
    if d._style_older is not None:
        _warn(older_style_part_text("style", d._style_older, d._style_name, path.name), cause=YOUR_FILE, rule="1.5")
    if d._style_base_older is not None:
        _warn(older_style_part_text("style_base", d._style_base_older, d._style_name, path.name), cause=YOUR_FILE, rule="1.5")


def _stamped_view(spec: Any, what: str) -> Any:
    """A view set by a program, with this LBD's view version (`"lbd_view": 2`) first when it gives
    none. One that gives an older version is refused: older views are not written (spec §1.5)."""
    if not isinstance(spec, Mapping):
        return spec
    if "lbd_view" not in spec:
        return {"lbd_view": VIEW_VERSION, **dict(spec)}
    v = spec["lbd_view"]
    if isinstance(v, bool) or not isinstance(v, int):
        raise LBDError(f"{what}: lbd_view is the view's version, a whole number ({VIEW_VERSION}), not {v!r}", cause=YOUR_ACTION)
    if v < VIEW_VERSION:
        raise LBDError(f"{what}: lbd_view {v} is a view of an older LBD, which this LBD doesn't write; leave lbd_view "
                       f"out (it is set to {VIEW_VERSION}) and give the settings of the plot settings page", cause=YOUR_ACTION)
    return spec


@functools.lru_cache(maxsize=1)
def _view_names() -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """(a view's top-level names, the names inside its groups as paths such as `axes.title`),
    from `view-names.json`: the same file every language module has a copy of
    (scripts/write_view_names.py writes them from lbd.plot.view), so each says the same."""
    data = json.loads(Path(_PACKAGE_DIR, "view-names.json").read_text(encoding="utf-8"))
    return tuple(data["names"]), tuple(data["paths"])


# How close a name must be to be offered as "did you mean" (difflib's ratio, as get_close_matches)
_HINT_CUTOFF = 0.6


def _view_name_hint(name: str) -> Optional[str]:
    """The name of a saved view that `name` (one it doesn't have) probably means, or None.

    `name` is compared with the view's top-level names and with the names inside its groups (a
    group's name is matched by its last part, `ylabel`, and given as its path, `axes.ylabel`).
    The closest one with a ratio of at least 0.6 (difflib's measure: twice the matching letters
    over both lengths) is the hint; of equally close ones, the first in the list. No list of
    known mistakes: a name close to none (`annotations`) gets no hint. Julia and MATLAB compute
    the same ratio the same way, so every module gives the same hint.
    """
    names, paths = _view_names()
    best, best_ratio = None, -1.0
    for path in (*names, *paths):
        last = path.split(".", 1)[-1]
        # autojunk off: difflib would otherwise ignore frequent letters of a name of 200 or more
        ratio = difflib.SequenceMatcher(None, last, name, autojunk=False).ratio()
        if ratio >= _HINT_CUTOFF and ratio > best_ratio:
            best, best_ratio = path, ratio
    return best


def _unknown_view_names_text(names: Iterable[str]) -> str:
    """Names a view doesn't have, each with its "did you mean" where one is close:
    `'title' (did you mean 'axes.title'?), 'annotations'` (sorted, as every module writes it)."""
    parts = []
    for name in sorted(names):
        hint = _view_name_hint(name)
        parts.append(f"'{name}'" + (f" (did you mean '{hint}'?)" if hint else ""))
    return ", ".join(parts)


def _plot_json(spec: Any, what: str, kept: Optional[Mapping[str, Any]] = None) -> str:
    """The saved view as JSON text, checked, with its version (`lbd_view`). `kept`: settings read
    from the file that this LBD doesn't know (plan 20.17); written back as they were, unless
    `spec` sets the same key."""
    if not isinstance(spec, Mapping):
        raise LBDError(f"{what} must be a dict of plot settings, not {type(spec).__name__}", cause=YOUR_ACTION)
    spec = _stamped_view(spec, what)
    unknown = [str(k) for k in spec if k not in PLOT_SPEC_KEYS]
    if unknown:
        raise LBDError(f"{what}: unknown plot setting(s) {_unknown_view_names_text(unknown)}; a view's names are "
                       f"{', '.join(_view_names()[0])} (see Plot settings)", cause=YOUR_ACTION)
    calls = spec.get("calls")
    if calls is not None and not (isinstance(calls, list) and all(isinstance(a, Mapping) for a in calls)):
        raise LBDError(f"{what}: calls must be a list of objects such as "
                       '{"method": "axvline", "args": [7e9]}', cause=YOUR_ACTION)
    return _json_text({**dict(kept or {}), **dict(spec)}, what)


def _view_json(d: "Dataset") -> Optional[str]:
    """The saved view of `d` as the text to write: its view (checked, with its version), else an
    older view read from the file, written back unchanged (it isn't read, spec §1.5), else None."""
    if d.plot is not None:
        return _plot_json(d.plot, "plot", d._plot_unknown)
    if d._plot_older is not None:
        return _json_text(d._plot_older, "plot")
    return None


STYLE_MAX_BYTES = 60_000   # an HDF5 attribute holds at most 64 KB (in the object header)
# The style version this LBD writes (lbd.plot.style.STYLE_VERSION): every style a program sets is
# stamped with it, so a reader can tell it from a style an older LBD wrote (plan 28a, D3)
STYLE_VERSION = 4


def _stamped_style(style: Any, what: str) -> Any:
    """A style set by a program, with this LBD's style version (`"lbd_style": 4`) when it gives
    none. A style that gives its version keeps it (an older one is then not read: lbd.plot says so)."""
    if isinstance(style, Mapping) and "lbd_style" not in style:
        return {"lbd_style": STYLE_VERSION, **dict(style)}
    return style


def is_older_style(style: Any) -> bool:
    """Whether a stored style (a dict) is of an older LBD: without `lbd_style`, or below 4 (spec
    §1.5). The same rule as `lbd.plot.style.is_older`, without needing matplotlib."""
    if not isinstance(style, Mapping):
        return False
    v = style.get("lbd_style")
    return not (isinstance(v, int) and not isinstance(v, bool) and v >= STYLE_VERSION)


def _split_style(style: Optional[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """A style read from a file: (the style, None), or (None, the style) when an older LBD wrote
    it: it is not read, and is written back unchanged until a new one replaces it (spec §1.5)."""
    return (None, style) if is_older_style(style) else (style, None)


def _own_style_json(d: "Dataset") -> Optional[str]:
    """The file's own style changes as the text to write: its style (checked), else an older
    style read from the file, written back unchanged, else None."""
    if d.style is not None:
        return _style_json(d.style, "style")
    return None if d._style_older is None else _json_text(d._style_older, "style")


def _base_style_json(d: "Dataset") -> Optional[str]:
    """The complete style as the text to write, as `_own_style_json`."""
    if d.style_base is not None:
        return _style_json(d.style_base, "style_base")
    return None if d._style_base_older is None else _json_text(d._style_base_older, "style_base")


def _style_json(style: Any, what: str) -> str:
    if not isinstance(style, Mapping):
        raise LBDError(f"{what} must be a dict of style settings, not {type(style).__name__}", cause=YOUR_ACTION)
    text = _json_text(dict(style), what)
    size = len(text.encode("utf-8"))
    if size > STYLE_MAX_BYTES:
        raise LBDError(f"{what} is {size // 1000} KB as text; a file holds at most {STYLE_MAX_BYTES // 1000} KB of it "
                       "(an HDF5 attribute's limit): use fewer settings (e.g. fewer quantities or colours)", cause=YOUR_ACTION)
    return text


def _as_array(data: Any, what: str) -> np.ndarray:
    if isinstance(data, np.ma.MaskedArray):
        raise LBDError(f"{what}: masked arrays are not supported; fill the masked entries "
                       "(e.g. data.filled(np.nan)) first", cause=YOUR_ACTION)
    try:
        return np.asarray(data)
    except ValueError as e:  # ragged nested lists
        raise LBDError(f"{what}: can't make an array of this data: {e}", cause=YOUR_ACTION) from None


def _axes_argument(axes: Any) -> List[str]:
    if axes is None:
        return []
    if isinstance(axes, Mapping):
        raise TypeError("axes must be a name, a comma-separated string or a list of names, not a dict")
    if isinstance(axes, str):
        return _axes_list(axes)
    if isinstance(axes, np.ndarray):
        axes = axes.tolist()
    try:
        out = list(axes)
    except TypeError:
        raise TypeError(f"axes must be a name or a list of names, not {type(axes).__name__}") from None
    bad = [a for a in out if not isinstance(a, str)]
    if bad:
        raise TypeError(f"axis names must be strings, got {bad!r}")
    return out


def _axes_list(axes: str) -> List[str]:
    if axes.strip() == "":
        return []
    return [a.strip() for a in axes.split(",")]


def _normalize_dtype(arr: np.ndarray, what: str, quiet: bool = False) -> np.ndarray:
    """Map types other languages can't read (float16, long double, ...) to safe ones."""
    kind, size = arr.dtype.kind, arr.dtype.itemsize
    if kind == "f" and size < 4:
        arr = arr.astype(np.float32)  # float16: exact in float32 (documented)
    elif kind == "f" and size > 8:
        if not quiet:
            _warn(f"{what}: long double ({arr.dtype}) is stored as float64; extra precision is lost", cause=YOUR_ACTION)
        arr = arr.astype(np.float64)
    elif kind == "c" and size > 16:
        if not quiet:
            _warn(f"{what}: {arr.dtype} is stored as complex128; extra precision is lost", cause=YOUR_ACTION)
        arr = arr.astype(np.complex128)
    # Make byte order native (HDF5 stores the type, so this changes nothing in the file).
    if arr.dtype.byteorder not in ("=", "|"):
        arr = arr.astype(arr.dtype.newbyteorder("="))
    return _contiguous(arr)


def _coerce_value(data: Any, dtype: str, name: str) -> np.ndarray:
    arr = _as_array(data, f"value '{name}'")
    if arr.dtype.kind not in "biufc":
        raise LBDError(f"value '{name}' must be numeric or boolean, got dtype {arr.dtype}", cause=YOUR_ACTION)
    if dtype == "auto":
        return _normalize_dtype(arr, f"value '{name}'")
    if dtype not in _ALLOWED_DTYPES:
        raise LBDError(f"value '{name}': unsupported dtype {dtype!r}; allowed: {list(_ALLOWED_DTYPES)} or 'auto'", cause=YOUR_ACTION)
    target = np.dtype(dtype)
    src = arr.dtype.kind
    if src == "c" and target.kind != "c":
        raise LBDError(f"value '{name}' is complex; refusing to drop the imaginary part (dtype={dtype!r})", cause=YOUR_ACTION)
    if target.kind == "b":
        if src != "b" and not np.all((arr == 0) | (arr == 1)):
            raise LBDError(f"value '{name}': dtype='bool' needs data that is only 0 and 1", cause=YOUR_ACTION)
    elif target.kind in "iu":
        if src == "f":
            if not np.all(np.isfinite(arr)) or not np.all(arr == np.round(arr)):
                raise LBDError(f"value '{name}': dtype={dtype!r} needs whole, finite numbers; "
                               "round the data yourself if that is intended", cause=YOUR_ACTION)
        if src in "iuf" and arr.size:
            lo, hi = np.iinfo(target).min, np.iinfo(target).max
            if src == "f":
                # hi + 1 is a power of two, exact as a float; hi itself may round up to it (2**63 - 1)
                out_of_range = arr.min() < float(lo) or arr.max() >= float(hi + 1)
            else:
                out_of_range = int(arr.min()) < lo or int(arr.max()) > hi
            if out_of_range:
                raise LBDError(f"value '{name}': the data doesn't fit in {dtype} (range {lo}…{hi})", cause=YOUR_ACTION)
    elif target.kind in "fc" and src in "fc" and arr.size:
        with np.errstate(over="ignore"):
            converted = arr.astype(target)
        if np.any(np.isfinite(arr) & ~np.isfinite(converted)):
            raise LBDError(f"value '{name}': some numbers are too large for {dtype} and would become inf", cause=YOUR_ACTION)
    with np.errstate(over="ignore", invalid="ignore"):
        return _contiguous(arr.astype(target))


def _create_dataset(group: h5py.Group, name: str, data: np.ndarray, compression: Optional[str],
                    whole: int = 0) -> h5py.Dataset:
    """Uncompressed data is stored in one piece (any part of it can be read directly);
    compressed data in chunks by `_chunk_shape` (`whole`: last dimensions kept whole)."""
    if compression and data.ndim > 0 and data.size >= _COMPRESS_MIN_SIZE:
        return group.create_dataset(name, data=data, compression=compression, compression_opts=4,
                                    chunks=_chunk_shape(data.shape, data.dtype.itemsize, whole))
    return group.create_dataset(name, data=data)


CHUNK_BYTES = 1 << 20          # a chunk of a saved file: about 1 MB


def _chunk_shape(shape: Sequence[int], itemsize: int, whole: int = 0, size: int = CHUNK_BYTES,
                 grows: Sequence[int] = ()) -> tuple:
    """Chunks that make reading a part cheap: the inner dimensions whole (a trace, a data point)
    as far as `size` bytes allow, then as many outer rows as fit; the last `whole` dimensions
    (a data point) always whole. `grows`: the dimensions that are unlimited (a growing axis, a
    group's level), whose current length doesn't limit the chunk."""
    shape = [max(int(n), 1) for n in shape]
    chunk = [1] * len(shape)
    budget = max(size // max(itemsize, 1), 1)
    for i in range(len(shape) - 1, -1, -1):
        n = budget if i in grows else shape[i]
        if i >= len(shape) - whole:
            chunk[i] = n
            budget = max(budget // n, 1)
        else:
            chunk[i] = max(1, min(n, budget))
            budget = max(budget // chunk[i], 1) if chunk[i] == n else 1
    return tuple(chunk)


class Meta(dict):
    """`d.meta`: a dict whose items are checked when they are set, so metadata that can't be
    stored (`None`, a list mixing text and numbers, an object) is refused at once, before
    measuring. A nested dict becomes a `Meta` too.

    `as_read`: entries over 64 KB (spec §1.4) that a file written by an older writer holds, by
    key. While the item still holds that object, a save writes it back as it is (a new value of
    that size is refused); `Meta(d.meta)` keeps them, so `d.meta = dict(d.meta)` loses nothing."""

    def __init__(self, items: Any = (), where: str = "meta", as_read: Optional[Mapping[str, Any]] = None):
        super().__init__()
        self._where = where
        self._as_read: Dict[str, Any] = {**(as_read or {}), **getattr(items, "_as_read", {})}
        self.update(items)

    def __setitem__(self, key: Any, value: Any) -> None:
        if not isinstance(key, str) or not key or "/" in key or "\x00" in key or key == ".":
            raise LBDError(f"{self._where}: invalid meta key {key!r} (must be non-empty text without '/' or a NUL character)", cause=YOUR_ACTION)
        where = f"{self._where}/{key}"
        if _as_read(self, key, value):
            pass                                       # the large entry read from the file, as it was
        elif isinstance(value, Mapping):
            value = Meta(value, where)
        else:
            with _quiet(LBDWarning):   # said when the file is written
                _meta_to_attr(value, where)
        dict.__setitem__(self, key, value)

    def update(self, *args: Any, **kw: Any) -> None:
        for key, value in dict(*args, **kw).items():
            self[key] = value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        """As `dict.setdefault`, with the check of setting an item: a `default` that can't be
        stored raises `LBDError` and isn't added."""
        if key not in self:
            self[key] = default
        return self[key]

    @classmethod
    def _unchecked(cls, items: Mapping[str, Any], where: str = "meta") -> "Meta":
        """Metadata read from a file: kept as it is (a file is read whatever it holds)."""
        m = cls.__new__(cls)
        dict.__init__(m)
        m._where = where
        m._as_read = {}
        for key, value in items.items():
            if isinstance(value, dict):
                value = cls._unchecked(value, f"{where}/{key}")
            elif _meta_too_large(value, f"{where}/{key}"):
                m._as_read[key] = value
            dict.__setitem__(m, key, value)
        return m


def _as_read(meta: Mapping[str, Any], key: str, value: Any) -> bool:
    """Whether `meta[key]` is `value`, an entry over 64 KB read from a file: saved as it is."""
    return isinstance(meta, Meta) and key in meta._as_read and meta._as_read[key] is value


# One metadata entry holds at most this (spec §1.4): HDF5 keeps an attribute in its object's
# header, whose messages hold at most 64 KiB; a little under it leaves room for the key and type.
META_MAX_BYTES = 64_000


def _meta_bytes(attr: Any, key: str) -> int:
    """An entry's size as the spec counts it: its key, then numbers by their bytes, a text by its
    UTF-8 bytes, and each text of a list 16 bytes more (its place in the header)."""
    n = len(key.encode("utf-8", "surrogatepass"))
    if isinstance(attr, (str, bytes)):
        return n + len(attr.encode("utf-8", "surrogatepass") if isinstance(attr, str) else attr)
    arr = np.asarray(attr)
    if arr.dtype.kind in "OUS":
        return n + sum(16 + len(str(x).encode("utf-8", "surrogatepass")) for x in arr.ravel())
    return n + arr.nbytes


def _kb(n: int) -> str:
    """Bytes as KB (1000 bytes), with as many decimals as show it is over 64 KB."""
    for digits in range(4):
        text = f"{n / 1000:.{digits}f}"
        if float(text) > META_MAX_BYTES / 1000:
            return text
    return text


def _check_meta_size(attr: Any, where: str) -> None:
    key = where.rpartition("/")[2]
    size = _meta_bytes(attr, key)
    if size > META_MAX_BYTES:
        name = where[5:] if where.startswith("meta/") else where
        raise LBDError(f"metadata '{name}' is {_kb(size)} KB; metadata holds at most 64 KB: store it as a value", cause=YOUR_ACTION)


def _meta_too_large(value: Any, where: str) -> bool:
    """Whether a value read from a file is over the limit (False when it can't be stored at all)."""
    try:
        attr = _meta_convert(value, where)
    except (LBDError, TypeError, ValueError):
        return False
    return _meta_bytes(attr, where.rpartition("/")[2]) > META_MAX_BYTES


def _holds_as_read(meta: Mapping[str, Any]) -> bool:
    """Whether this level of metadata holds an entry over 64 KB read from a file: its group is made
    with an object header that can hold it (HDF5's dense attribute storage)."""
    return isinstance(meta, Meta) and any(_as_read(meta, k, v) for k, v in meta.items())


def _meta_group(parent: h5py.Group, name: str, meta: Mapping[str, Any]) -> h5py.Group:
    return parent.create_group(name, track_order=True if _holds_as_read(meta) else None)


def _full_text(value: Any) -> str:
    """A value as text, whole (numpy doesn't shorten an array): what /extra/not_saved keeps."""
    if isinstance(value, str):
        return value
    with np.printoptions(threshold=sys.maxsize):
        return repr(value)


def _json_default(value: Any) -> Any:
    """json.dumps for what isn't JSON: numpy arrays and numbers as lists and numbers, else the
    whole text."""
    if isinstance(value, (np.ndarray, np.generic)):
        return value.tolist()                     # a complex number in it comes back here: its text
    return _full_text(value)


class LeftOut(NamedTuple):
    """A setting a save left out: where it is (`"meta/vna/ifbw"`, `"plot"`), its text, and why."""
    where: str
    value: str
    reason: str


class Problem(NamedTuple):
    """Something `Dataset.check` (or a dry run) found: where, what, and how to fix it."""
    where: str
    what: str
    fix: str

    def __str__(self) -> str:
        return f"{self.where}: {self.what} ({self.fix})"


class SaveReport(type(Path())):  # type: ignore[misc]
    """What [`Dataset.save`][lbd.Dataset.save] returns: the path written (a `pathlib.Path`,
    usable as one), with `left_out`, the settings it left out (a list of `LeftOut`: where, their
    text, why; empty when everything was saved), and for a dry run `problems` (a list of
    `Problem`)."""

    left_out: List[LeftOut] = []
    problems: List[Problem] = []


def _shown(value: Any) -> str:
    """A value as text for messages (long values cut; /extra/not_saved keeps `_full_text`)."""
    text = value if isinstance(value, str) else repr(value)
    return text if len(text) <= 2000 else text[:2000] + " …"


def _storable_meta(meta: Mapping[str, Any], where: str, scratch: h5py.Group, left: List[LeftOut]) -> Dict[str, Any]:
    """The metadata that can be stored, tried item by item in a scratch file (`scratch`: the
    group above it; `where`: its path, "meta" …); the others are added to `left`, whole."""
    group = _meta_group(scratch, where.rpartition("/")[2], meta)
    out: Any = Meta._unchecked({}, where)                # keeps which entries were read as they are
    for key, val in meta.items():
        w = f"{where}/{key}"
        try:
            if not isinstance(key, str) or not key or "/" in key or "\x00" in key or key == ".":
                raise LBDError(f"invalid meta key {key!r} (must be non-empty text without '/' or a NUL character)", cause=YOUR_ACTION)
            if isinstance(val, Mapping):
                dict.__setitem__(out, key, _storable_meta(val, w, group, left))
            else:
                group.attrs[key] = _meta_to_attr(val, w, as_read=_as_read(meta, key, val))
                dict.__setitem__(out, key, val)
                if _as_read(meta, key, val):
                    out._as_read[key] = val
        except (LBDError, TypeError, ValueError, OSError, RuntimeError) as e:
            left.append(LeftOut(w, _full_text(val), str(e)))
    return out


RESCUE_SUFFIX = ".rescue"


def _rescue(d: "Dataset", path: Path, error: BaseException) -> Path:
    """Write everything given to `name.lbd.rescue` as it is (no LBD rules), so a save that can't
    make a valid file loses nothing; `lbd.recover` reads it back."""
    target = path.with_name(path.name + RESCUE_SUFFIX)
    k = 2
    while target.exists():
        target = path.with_name(f"{path.name}.{k}{RESCUE_SUFFIX}")
        k += 1
    with h5py.File(target, "w") as f:
        f.attrs["lbd_rescue"] = 1
        f.attrs["error"] = str(error)
        for key in ("title", "description", "created", "style_name"):
            f.attrs[key] = _full_text(getattr(d, key))
        for key in ("meta", "plot", "style"):
            f.attrs[key] = json.dumps(getattr(d, key), default=_json_default, ensure_ascii=False)
        f.attrs["labels"] = json.dumps(d.labels.as_dict(), ensure_ascii=False)
        for kind, items in (("axes", d.axes), ("values", d.values)):
            g = f.create_group(kind)
            for i, (key, item) in enumerate(items.items()):
                data = getattr(item, "data", None)
                try:
                    arr = np.asarray(data)
                    if arr.dtype == object:
                        raise ValueError("not an array")
                    ds = g.create_dataset(str(i), data=arr)
                except (ValueError, TypeError):
                    ds = g.create_dataset(str(i), data=_full_text(data))
                ds.attrs["name"] = _full_text(key)
                for attr in ("unit", "label"):
                    ds.attrs[attr] = _full_text(getattr(item, attr, ""))
                ds.attrs["axes"] = json.dumps(list(getattr(item, "axes", None) or []), default=str)
    return target


def _read_rescue(path: Path) -> Dict[str, Any]:
    """A rescue file (`name.lbd.rescue`) as plain Python: title, description, created, meta,
    plot, style, style_name, labels, error, and `axes` / `values` as {name: {data, unit,
    label, axes}}."""
    with h5py.File(path, "r") as f:
        if not f.attrs.get("lbd_rescue"):
            raise LBDError(f"{path.name} is not a rescue file written by lbd", cause=YOUR_ACTION)
        out: Dict[str, Any] = {k: _attr_str(f, k, "", path) for k in ("error", "title", "description", "created", "style_name")}
        for key in ("meta", "plot", "style", "labels"):
            out[key] = json.loads(_attr_str(f, key, "null", path))
        for kind in ("axes", "values"):
            items: Dict[str, Any] = {}
            for i in sorted(f[kind], key=int):
                ds = f[kind][i]
                data = ds[()]
                items[_attr_str(ds, "name", i, path)] = {
                    "data": data.decode() if isinstance(data, bytes) else data,
                    "unit": _attr_str(ds, "unit", "", path), "label": _attr_str(ds, "label", "", path),
                    "axes": json.loads(_attr_str(ds, "axes", "[]", path))}
            out[kind] = items
    return out


def _write_meta(parent: h5py.Group, meta: Mapping[str, Any], where: str) -> None:
    """Write `meta` as the group `where`'s last part ("meta") of `parent`, sub-groups for nested
    dicts. An entry over 64 KB read from a file (and not changed since) is written as it is."""
    group = _meta_group(parent, where.rpartition("/")[2], meta)
    for key, val in meta.items():
        if not isinstance(key, str) or not key or "/" in key or "\x00" in key or key == ".":
            raise LBDError(f"{where}: invalid meta key {key!r} (must be non-empty text without '/' or a NUL character)", cause=YOUR_ACTION)
        if isinstance(val, Mapping):
            _write_meta(group, val, f"{where}/{key}")
        else:
            group.attrs[key] = _meta_to_attr(val, f"{where}/{key}", as_read=_as_read(meta, key, val))


def _meta_to_attr(val: Any, where: str, as_read: bool = False) -> Any:
    """A metadata entry as it is stored, checked (also its size, unless `as_read`: an entry
    over 64 KB read from a file, written back as it was)."""
    attr = _meta_convert(val, where)
    if not as_read:
        _check_meta_size(attr, where)
    return attr


def _meta_convert(val: Any, where: str) -> Any:
    if val is None:
        raise LBDError(f"{where}: None can't be stored; omit the key instead", cause=YOUR_ACTION)
    if isinstance(val, (bool, np.bool_)):
        return np.int64(int(val))
    if isinstance(val, str):
        return val
    if isinstance(val, int):
        if not _INT64.min <= val <= _INT64.max:
            raise LBDError(f"{where}: the integer {val} doesn't fit in int64; store it as a float or a string", cause=YOUR_ACTION)
        return np.int64(val)
    if isinstance(val, float):
        return np.float64(val)
    if isinstance(val, complex):
        return np.complex128(val)
    if isinstance(val, np.generic):
        return _meta_array(np.asarray(val), where)[()]
    if isinstance(val, np.ma.MaskedArray):
        raise LBDError(f"{where}: masked arrays can't be stored in meta", cause=YOUR_ACTION)
    if isinstance(val, (list, tuple, np.ndarray)):
        if isinstance(val, (list, tuple)):
            n_str = sum(isinstance(x, str) for x in val)
            if n_str and n_str != len(val):
                raise LBDError(f"{where}: a list in meta must hold only text or only numbers, not both", cause=YOUR_ACTION)
            if n_str:
                return np.array(val, dtype=_STR_DTYPE)
            if any(isinstance(x, (Mapping, type(None))) for x in val):
                raise LBDError(f"{where}: lists in meta can't contain dicts or None", cause=YOUR_ACTION)
        try:
            arr = np.asarray(val)
        except ValueError as e:
            raise LBDError(f"{where}: can't store this list in meta ({e})", cause=YOUR_ACTION) from None
        return _meta_array(arr, where)
    raise LBDError(f"{where}: can't store a value of type {type(val).__name__} in meta", cause=YOUR_ACTION)


def _meta_array(arr: np.ndarray, where: str) -> np.ndarray:
    kind = arr.dtype.kind
    if kind in "US":
        if arr.ndim != 1:
            raise LBDError(f"{where}: string arrays in meta must be 1-D", cause=YOUR_ACTION)
        return np.array([str(x) for x in arr], dtype=_STR_DTYPE)
    if kind == "b":
        return arr.astype(np.int64)
    if kind not in "iufc":
        raise LBDError(f"{where}: can't store an array of dtype {arr.dtype} in meta (mixed or ragged list?)", cause=YOUR_ACTION)
    return _normalize_dtype(arr, where)


def _read_meta(group: h5py.Group, path: Path, where: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, val in group.attrs.items():
        if isinstance(val, h5py.Empty):
            _warn(f"{path.name}: {where}/{key} has no value (an empty HDF5 attribute); it is skipped (and kept in "
                  "the file by a save)", cause=YOUR_FILE, rule="1.4")
            continue
        out[key] = _meta_value(val, path)
    for key, sub in group.items():
        if isinstance(sub, h5py.Group):
            if key in out:
                _warn(f"{path.name}: {where} has an attribute and a group both named '{key}'; the group is used", cause=YOUR_FILE, rule="1.4")
            out[key] = _read_meta(sub, path, f"{where}/{key}")
        else:
            _warn(f"{path.name}: {where}/{key} is a dataset; LBD metadata are attributes, so it is skipped", cause=YOUR_FILE, rule="1.4")
    return out


_PLAIN_NUMBERS = (np.dtype(np.int64), np.dtype(np.float64), np.dtype(np.complex128))


def _meta_value(val: Any, path: Path) -> Any:
    """A metadata entry as read: text as `str`, numbers stored as int64, float64 or complex128 as
    Python numbers, and numbers of every other type as that numpy type (`np.int32(5)`,
    `np.uint64(…)`, `np.float32(0.1)`), so a save writes back the type it had (F-104)."""
    if isinstance(val, np.ndarray) and val.ndim == 0 and val.dtype.kind in "iufc":
        val = val[()]
    if isinstance(val, np.generic) and val.dtype.kind in "iufc" and val.dtype not in _PLAIN_NUMBERS:
        return val
    return _attr_to_python(val, path)


def _decode(b: bytes, path: Optional[Path]) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        _warn(f"{path.name if path else 'file'}: some text is not valid UTF-8; unreadable characters are "
              "shown as �", cause=YOUR_FILE, rule="3")
        return b.decode("utf-8", errors="replace")


def _attr_to_python(val: Any, path: Optional[Path] = None) -> Any:
    if isinstance(val, bytes):
        return _decode(val, path)
    if isinstance(val, np.generic):
        if isinstance(val, np.bytes_):
            return _decode(bytes(val), path)
        return val.item()
    if isinstance(val, np.ndarray):
        if val.dtype.kind == "O" or val.dtype.kind in "SU":
            return [_decode(x, path) if isinstance(x, bytes) else str(x) for x in val.ravel()]
        if val.ndim == 0:
            return val.item()
        return val
    return val


def _attr_str(obj: Union[h5py.Group, h5py.Dataset], key: str, default: str = "",
              path: Optional[Path] = None) -> str:
    if key not in obj.attrs:
        return default
    val = _attr_to_python(obj.attrs[key], path)
    if isinstance(val, list):
        if len(val) != 1:
            _warn(f"{path.name if path else 'file'}: attribute '{key}' of {obj.name} holds {len(val)} texts; "
                  "they are joined", cause=YOUR_FILE, rule="3")
            return " ".join(val)
        val = val[0]
    if not isinstance(val, str):
        _warn(f"{path.name if path else 'file'}: attribute '{key}' of {obj.name} should be text but is "
              f"{type(val).__name__}; it is converted", cause=YOUR_FILE, rule="3")
    return str(val)


def _attr_json(obj: h5py.Group, key: str, path: Path) -> Optional[Dict[str, Any]]:
    text = _attr_str(obj, key, "", path)
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        _warn(f"{path.name}: /plot/{key} is not valid JSON; ignored", cause=YOUR_FILE, rule="1.5")
        return None
    if not isinstance(data, dict):
        _warn(f"{path.name}: /plot/{key} must be a JSON object, not {type(data).__name__}; ignored", cause=YOUR_FILE, rule="1.5")
        return None
    return data


PLOT_ATTRS = ("spec", "style", "style_name", "style_base", "matplotlib")   # the /plot attributes this LBD knows


def _write_plot(f: h5py.File, plot_json: Optional[str], style_json: Optional[str], style_name: Optional[str],
                base_json: Optional[str], mpl: Optional[str], extras: Mapping[str, Any]) -> None:
    """The saved view (`/plot`, spec §1.5) as checked JSON texts, replacing one the file has: every
    attribute it knows, and those it doesn't (`extras`, as read). Nothing to write: no /plot. One
    function for every writer (`save`, a save in place, the Writer's finish): F-101."""
    if "plot" in f:
        del f["plot"]
    if plot_json is None and style_json is None and style_name is None and base_json is None and not extras:
        return
    g = f.create_group("plot")
    for key, val in (("spec", plot_json), ("style", style_json), ("style_name", style_name), ("style_base", base_json)):
        if val is not None:
            g.attrs[key] = val
    if mpl:
        g.attrs["matplotlib"] = mpl
    _write_plot_extras(g, extras)


def _rewrite_meta(f: h5py.File, meta: Mapping[str, Any]) -> None:
    """`/meta` of an existing file written again from `meta`, keeping the datasets in it (not LBD
    metadata, which are attributes; another program's, F-102) and its attributes without a
    value. Used by a save in place and the Writer's finish."""
    old = f.get("meta")
    datasets: List[str] = []
    empty: List[Tuple[str, str]] = []
    if isinstance(old, h5py.Group):
        def look(name: str, obj: Any) -> None:
            if isinstance(obj, h5py.Dataset):
                datasets.append(name)
        old.visititems(look)
        for where, grp in [("", old)] + [(n, old[n]) for n in _subgroups(old)]:
            empty += [(where, k) for k in grp.attrs if isinstance(grp.attrs[k], h5py.Empty)]
        if "meta.lbd-old" in f:                     # left by a program that stopped here
            del f["meta.lbd-old"]
        f.move("meta", "meta.lbd-old")              # a '.' is in no LBD name
    elif old is not None:
        del f["meta"]
    _write_meta(f, meta, "meta")
    if isinstance(old, h5py.Group):
        for name in datasets:
            parent = name.rpartition("/")[0]
            if not parent or f"meta/{parent}" in f:    # else its metadata group was removed
                f.move(f"meta.lbd-old/{name}", f"meta/{name}")
        for where, key in empty:
            grp = f["meta"] if not where else f.get(f"meta/{where}")
            if grp is not None and key not in grp.attrs:
                src = f["meta.lbd-old"] if not where else f[f"meta.lbd-old/{where}"]
                grp.attrs.create(key, h5py.Empty(src.attrs.get_id(key).dtype))
        del f["meta.lbd-old"]


def _subgroups(g: h5py.Group) -> List[str]:
    out: List[str] = []
    g.visititems(lambda n, o: out.append(n) if isinstance(o, h5py.Group) else None)
    return out


# What LBD knows in a file (spec §1): a save keeps everything else as it was (F-102, rule 4).
# `recovered_by` is read (Dataset.recovered_by) but kept as an attribute LBD doesn't write itself.
_KNOWN_ROOT_ATTRS = frozenset({"lbd_format", "lbd_version", "title", "description", "created", "writer", "id",
                               "parent_id", "edited"})
_KNOWN_ROOT_PARTS = frozenset({"axes", "values", "meta", "measured", "plot", "labels"})
_KNOWN_AXIS_ATTRS = frozenset({"unit", "label", "elements", "role"})
_KNOWN_VALUE_ATTRS = frozenset({"unit", "label", "axes", "lbd_bool", "categories", "point_shape", "point_elements",
                                "point_labels"})


def _read_kept(f: h5py.File, path: Path, writing: bool) -> Dict[str, Any]:
    """The parts of a file this LBD doesn't know, for a save to write back: attributes it doesn't
    know (read: they are small), and the paths of groups and datasets (`/extra`, another
    program's group, datasets in `/meta`), copied from the file when it is saved."""
    attrs: Dict[str, Dict[str, Any]] = {}

    def take(obj: Any, where: str, known: Any) -> None:
        got = {}
        for k in obj.attrs:
            if known(k, obj):
                continue
            try:
                got[k] = (obj.attrs[k], obj.attrs.get_id(k).dtype)
            except (OSError, TypeError, ValueError) as e:
                _warn(f"{path.name}: the attribute '{k}' of {obj.name} can't be read ({e}); a save leaves it out", cause=YOUR_FILE, rule="1")
        if got:
            attrs[where] = got

    take(f, "/", lambda k, o: k in _KNOWN_ROOT_ATTRS)
    for name, obj in f["axes"].items():
        if isinstance(obj, h5py.Group):
            take(obj, f"axes/{name}", lambda k, o: k == "order")
            for a, sub in obj.items():
                if isinstance(sub, h5py.Dataset):
                    take(sub, f"axes/{name}/{a}", lambda k, o: a.endswith("._parent") is False and k in _KNOWN_AXIS_ATTRS)
        elif isinstance(obj, h5py.Dataset):
            take(obj, f"axes/{name}", lambda k, o: k in _KNOWN_AXIS_ATTRS)
    for name, obj in f["values"].items():
        if isinstance(obj, h5py.Dataset):
            take(obj, f"values/{name}", lambda k, o: k in _KNOWN_VALUE_ATTRS)
    objects = [name for name in f if name not in _KNOWN_ROOT_PARTS]
    meta = f.get("meta")
    if isinstance(meta, h5py.Group):
        meta.visititems(lambda n, o: objects.append(f"meta/{n}") if isinstance(o, h5py.Dataset) else None)
        for where, grp in [("meta", meta)] + [(f"meta/{n}", meta[n]) for n in _subgroups(meta)]:
            take(grp, where, lambda k, o: not isinstance(o.attrs[k], h5py.Empty))
    raw = f.attrs.get("id")
    return {"attrs": attrs, "objects": objects, "source": path, "writing": writing,
            "id": raw.decode("utf-8", "replace") if isinstance(raw, bytes) else None if raw is None else str(raw)}


def _write_kept(f: h5py.File, d: "Dataset", target: Path) -> None:
    """Write back what `_read_kept` found: each attribute on its object, if the object is still
    there and LBD didn't write that attribute; each group or dataset copied from the file it was
    read from. What can't be copied (that file is gone or changed) is said, never dropped
    silently."""
    kept = d._kept
    if not kept:
        return
    for where, items in kept["attrs"].items():
        obj = f if where == "/" else f.get(where)
        if obj is None:                             # the value, axis or metadata group was removed
            continue
        for k, (val, dtype) in items.items():
            if k not in obj.attrs:
                obj.attrs.create(k, val, dtype=dtype)
    wanted = [o for o in kept["objects"] if o not in f and (o.count("/") == 0 or o.rpartition("/")[0] in f)]
    if not wanted:
        return
    source = Path(kept["source"])

    def copy(src: h5py.File) -> List[str]:
        raw = src.attrs.get("id")
        now = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else None if raw is None else str(raw)
        if now != kept["id"]:
            raise _Changed()
        lost = []
        for o in wanted:
            if o not in src:
                lost.append(o)
                continue
            parent, _, name = o.rpartition("/")
            src.copy(src[o], f[parent] if parent else f, name=name)
        return lost

    why = "changed since it was read"
    try:
        if d._source is not None and not d._source.closed:
            lost = d._source.run(copy)
        elif not source.exists():
            lost, why = wanted, "is gone"
        else:
            with _open(source, "r", swmr=kept["writing"]) as src:
                lost = copy(src)
    except _Changed:
        lost = wanted
    except (OSError, RuntimeError, LBDError) as e:
        lost, why = wanted, f"can't be read ({e})"
    if lost:
        _warn(f"{target.name} was saved without {_listing(['/' + o for o in lost])}: the file they were read from "
              f"({source}) {why}. Save from a dataset read from that file again to keep them", cause=THE_COMPUTER)


class _Changed(Exception):
    """The file a dataset was read from is now another file (another id)."""


def _listing(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _warn_major_raised(d: "Dataset", path: Path) -> None:
    """A save that raises the file's major format version says so once (F-116): programs that
    read only the old major version can no longer open the file."""
    old, new = d._file_version, d.lbd_version
    try:
        raised = old is not None and int(new.split(".")[0]) > int(old.split(".")[0])
    except ValueError:
        raised = False
    if raised:
        _warn(f"{path.name} is saved as LBD format {new} (it was {old}), which its content now needs; programs that "
              f"read only format {old.split('.')[0]}.x (older LBD versions among them) can no longer open it", cause=YOUR_ACTION)
    d._file_version = new


def _write_plot_extras(g: h5py.Group, extras: Mapping[str, Any]) -> None:
    """/plot attributes read from the file that this LBD doesn't know (a newer LBD wrote them),
    written back as they were (plan 20.17)."""
    for key, value in extras.items():
        if key not in g.attrs:
            g.attrs[key] = value


def _unknown_view_names_warning(file_name: str, names: Iterable[str]) -> str:
    """The words for a saved view read from a file with names this LBD doesn't know (every
    module says the same): a program may have written them, or a newer LBD."""
    return (f"{file_name}: the saved view has setting(s) this LBD doesn't know: {_unknown_view_names_text(names)}. "
            "They are kept in the file but not used. If a program wrote them, see Plot settings for the names LBD "
            "reads; if a newer LBD wrote them, update LBD.")


def _split_spec(spec: Optional[Dict[str, Any]],
                path: Path) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], Optional[Dict[str, Any]]]:
    """A saved view read from a file: (the settings this LBD knows, the ones it doesn't, an older
    view). The unknown ones (a newer LBD or a program wrote them) are kept and written back unchanged, never
    drawn (plan 20.17: a view saved by an older LBD must not lose them). A view of an older LBD (no
    `lbd_view` 2) is not read at all (spec §1.5): it is kept to be written back unchanged, and
    drawing it says so (lbd.plot)."""
    if spec is None:
        return None, {}, None
    if not isinstance(spec, dict):
        _warn(f"{path.name}: the saved view is not a JSON object but {type(spec).__name__}; it is not read", cause=YOUR_FILE, rule="1.5")
        return None, {}, None
    if is_older_view(spec):
        return None, {}, spec
    unknown = {k: v for k, v in spec.items() if k not in PLOT_SPEC_KEYS}
    if unknown:
        _warn(_unknown_view_names_warning(path.name, unknown), cause=YOUR_FILE, rule="1.5")
    return {k: v for k, v in spec.items() if k in PLOT_SPEC_KEYS}, unknown, None


def _contiguous(arr: np.ndarray) -> np.ndarray:
    # np.ascontiguousarray would turn 0-D arrays into 1-D ones.
    return np.require(arr, requirements="C")

