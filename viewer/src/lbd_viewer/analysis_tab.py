"""An analysis in a tab of its own in Explore's Inspector (plan 36 E): e.g. a fitting plugin's **Fit**.

Such an analysis (manifest `tab`, `curve`) works out a few numbers per curve and can give its curve
back from them. So LBD keeps the numbers only, and asks the plugin for the curves it draws:

- **one curve** (`scope` "one"): the numbers of the curve chosen in the panel. They belong to that
  curve, stay while the viewer runs and the file doesn't change, and are never saved, unless that
  curve is all the value has;
- **every curve** ("all"): a run over every swept axis of the value, its numbers as arrays over those
  axes. **Save in file** keeps them in the file's part for the plugin, one group per value and
  direction (spec §1.10): `/plugins/<id>/<value>_along_<axis>/`, replacing that group only.

Results belong to a file, a value and a **direction** (the axis the curves run along; a map's model:
both its axes), not to a panel or a card: a fit along x and one along y are two sets, side by side.
Every panel of the file that draws the value along that axis shows them, and those kept in the file are
read again when it is opened (`Results`, `Store`, `kept`). What a kept group is of is read from its `from`,
never from its name.

The **curve** of a panel is always one it shows (`curve_at`): the one asked for (cursor 1's), else the
first shown. `shown` gives the page what it draws for a panel now: the numbers at that curve, the curves over
the data, the contour lines of a map's model, the places on the horizontal axis over a map, and each
result over the swept axes.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import io
import itertools
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import lbd

from . import versions
from .explore import ExploreError, ExploreSession

GOOD, LOOK, NONE = 0, 1, 2            # how a curve ended (spec §1.10 `state`): good, to look at, no result
KEPT_NOT_DONE = 3                     # … in a file: not worked out (never measured, or the run was stopped)
NOT_DONE = 255                        # not worked out (a run stopped, or nothing measured there)
SINGLES_MOST = 500                    # curves with numbers of their own, per file
DRAWN_POINTS = 400                    # at least, along a drawn curve
WHY_MOST = 30_000                     # bytes of the reasons kept with results in a file (an attribute holds 64 KB)
NOTES_MOST = 5_000                    # … and of the notes
NAME_MOST = 50                        # characters of a group's name (the file format allows 63)
OVER_MOST = 20_000                    # numbers of a result over the swept axes sent to the page
CONTOURS = 5
FOLLOWED = ("select", "ops", "ops_on", "equations")       # the panel's settings that change what is analysed (`follow`)


# ---- one set of results ------------------------------------------------------------------------------


@dataclass
class Results:
    """The numbers an analysis worked out for one value of a file: each over `axes` (the swept axes;
    none for one curve), in stored units."""
    plugin: str
    version: str                                      # the plugin's
    name: str                                         # the analysis
    tab: str                                          # its tab's word ("Fit")
    value: str
    form: Optional[str]                               # a complex value's form (dB, magnitude, …)
    along: str                                        # the axis the curves run along
    across: Optional[str]                             # a map's model: its other axis (every point together)
    axes: List[str]
    params: Dict[str, Any]
    steps: List[Dict[str, Any]]                       # the operations on the numbers analysed
    columns: List[Dict[str, Any]]                     # name, title, unit, on
    numbers: Dict[str, np.ndarray]
    errors: Dict[str, np.ndarray]
    fixed: List[str] = field(default_factory=list)
    summary: Dict[str, np.ndarray] = field(default_factory=dict)
    summary_units: Dict[str, str] = field(default_factory=dict)
    summary_titles: Dict[str, str] = field(default_factory=dict)
    state: np.ndarray = field(default_factory=lambda: np.array(GOOD, dtype=np.uint8))
    doubts: Dict[Tuple[int, ...], List[str]] = field(default_factory=dict)
    failures: Dict[Tuple[int, ...], str] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    about: Dict[str, str] = field(default_factory=dict)           # the plugin's words: model, formula
    seed: Optional[int] = None
    at: Optional[Dict[str, int]] = None               # one curve's: its place on the value's other axes
    kept: bool = False                                # read from the file
    written: str = ""
    checksum: str = ""                                # of the value's numbers when they were kept
    files: Dict[str, str] = field(default_factory=dict)           # a parameter that is a file (a script): its checksum
    data_version: str = ""                            # the file's version whose data was analysed
    made: float = field(default_factory=time.monotonic)
    drawn: Dict[Any, Any] = field(default_factory=dict)           # curves the plugin gave, by place
    group: str = ""                                   # its group in the plugin's part (`group_name`, or the file's)
    data_sha: str = ""                                # a run over every curve: the checksum of the data it was made from
    made_as: str = ""                                 # what its values are kept by until it is saved (show_as_values)
    run_id: int = field(default_factory=lambda: next(_IDS))       # which run this is: what Save in file was pressed for
    stopped: bool = False                             # the run was stopped: not every curve was worked out
    basis: str = ""                                   # a value that is itself a result: the numbers worked on (`basis_now`)
    labels: Dict[str, str] = field(default_factory=dict)          # the words for its axes
    complex: bool = False                             # made on the complex values: its curves are complex, drawn in any form
    takes_at: bool = False                            # its curve takes each curve's place on the other axes

    def __post_init__(self) -> None:
        self.group = self.group or group_name(self.value, self.along, self.across)

    @property
    def direction(self) -> str:
        """Which way it was made, in words: "along Frequency", or "over x and y" (a map's model)."""
        names = [self.labels.get(a) or a for a in (self.along, self.across) if a]
        return f"over {' and '.join(names)}" if self.across else f"along {names[0]}" if names else ""

    def drawable(self, i: Tuple[int, ...]) -> bool:
        """Whether the curve at `i` can be drawn from its numbers (one worked out from the others may be missing)."""
        return all(np.isfinite(self.numbers[c["name"]][i]) for c in self.columns if not c.get("derived"))

    @property
    def label(self) -> str:
        """What it is, in words: "Fit of S21 along Frequency: Lorentzian"."""
        what = next(iter(self.about.values()), "")
        as_ = f"as {_form_title(self.form)}" if self.form else ""
        return " ".join(t for t in (self.tab, "of", self.value, as_, self.direction, _after(self.steps)) if t) + (f": {what}" if what else "")

    @property
    def key(self) -> Tuple[str, str, str, str, Optional[str]]:
        """What it is the results of: one set is kept of each."""
        return (self.plugin, self.name, self.value, self.along, self.across)

    def place(self, at: Dict[str, int]) -> Optional[Tuple[int, ...]]:
        """Where the curve at `at` is in the arrays, or None when these results don't hold it."""
        if self.at is not None:
            return () if all(at.get(a, 0) == i for a, i in self.at.items()) else None
        return tuple(at.get(a, 0) for a in self.axes)

    def row(self, at: Dict[str, int]) -> Optional[Dict[str, Any]]:
        """The numbers at `at` as the page shows them, or None where nothing was worked out."""
        i = self.place(at)
        if i is None or int(self.state[i]) == NOT_DONE:
            return None
        return {"numbers": {c["name"]: [_num(self.numbers[c["name"]][i]),
                                        _num(self.errors[c["name"]][i]) if c["name"] in self.errors else None]
                            for c in self.columns},
                "summary": [{"name": n, "title": self.summary_titles.get(n, n), "value": _num(a[i]), "unit": self.summary_units.get(n, "")}
                            for n, a in self.summary.items()],
                "state": int(self.state[i]), "doubts": self.doubts.get(i, []), "failure": self.failures.get(i),
                "fixed": self.fixed}


def _num(v: Any) -> Optional[float]:
    v = float(v)
    return v if np.isfinite(v) else None


def group_name(value: str, along: Optional[str], across: Optional[str] = None) -> str:
    """The name of a set's group in the plugin's part: `S21_along_freq`, `I_along_x_y` (a map's model; a
    vector's element `bloch.x`: `bloch_x_along_t`). A long one is cut, with a mark of its own."""
    name = re.sub(r"[^0-9A-Za-z_]", "_", "_".join([value, *(["along", along] if along else []), *([across] if across else [])]))
    if len(name) <= NAME_MOST:
        return name
    return f"{name[:NAME_MOST - 8]}_{hashlib.sha1(repr((value, along, across)).encode()).hexdigest()[:7]}"


def _after(steps: List[Dict[str, Any]]) -> str:
    """The operations and equations the numbers worked on came from, in words ("after Subtract the mean"), or ""."""
    from lbd.plot import operations

    names = [operations.title(s["op"]) if "op" in s else "equations" for s in steps[1:]]
    return f"after {', '.join(names[:3])}{' …' if len(names) > 3 else ''}" if names else ""


def _free_group(path: Any, r: "Results") -> str:
    """Where `r` goes in the plugin's part: the group that is the same thing's already, readable or not; else its
    name, with a number when something else has that name (in the file, or made here)."""
    there = (lbd.plugin_data(path, r.plugin) or {}) if str(path).lower().endswith(".lbd") else {}
    same = {n: g for n, g in _groups(path, r.plugin, r.name, r.value).items()
            if (g["from"].get("along"), g["from"].get("across")) == (r.along, r.across)} if there else {}
    if same:
        return max(same, key=lambda n: str(same[n].get("written", "")))
    taken = set(there) | {x.group for x in store().of_plugin(path, r.plugin) if x.key != r.key}
    name, first, k = r.group, r.group, 1
    while name in taken:
        k += 1
        name = f"{first}_{k}"
    return name


def _form_title(form: str) -> str:
    """A complex value's form in words ("Magnitude (dB)")."""
    from lbd.plot import value_forms

    return next((f["title"] for f in value_forms.listed() if f["name"] == form), form)


def _axis_words(header: Any) -> Dict[str, str]:
    return {n: a.label or n for n, a in header.axes.items()}


# ---- the results made in this viewer -------------------------------------------------------------------


_IDS = itertools.count(1)
FILE_WRITTEN = "The file was written while this ran, so its results may be of the old data: run it again."
STAYS = "It was stopped, so the earlier results of every curve stay. Let it run to its end to replace them."


_ARRAYS = ("state",)
_BY_NAME = ("numbers", "errors", "summary")                   # dictionaries of arrays
_BY_PLACE = ("doubts", "failures")                            # by a curve's place (a tuple)
_ASIDE = ("drawn", "run_id", "made", "kept", "made_as")       # of this process


def to_bytes(r: Results) -> bytes:
    """Results as LBD's database keeps them (kept.py): numpy's own file, its texts and settings as JSON in it."""
    arrays = {k: np.asarray(getattr(r, k)) for k in _ARRAYS}
    plain: Dict[str, Any] = {}
    for f in dataclasses.fields(r):
        v = getattr(r, f.name)
        if f.name in _BY_NAME:
            arrays.update({f"{f.name}/{n}": np.asarray(a) for n, a in v.items()})
        elif f.name in _BY_PLACE:
            plain[f.name] = [[list(place), x] for place, x in v.items()]
        elif f.name not in _ARRAYS and f.name not in _ASIDE:
            plain[f.name] = v
    out = io.BytesIO()
    np.savez_compressed(out, **arrays, **{"as JSON": np.frombuffer(json.dumps(plain, ensure_ascii=False, default=str).encode(), np.uint8)})
    return out.getvalue()


def from_bytes(body: bytes) -> Results:
    with np.load(io.BytesIO(body), allow_pickle=False) as f:
        given = json.loads(f["as JSON"].tobytes().decode())
        known = {x.name for x in dataclasses.fields(Results)}
        given = {k: v for k, v in given.items() if k in known}
        given.update({k: f[k] for k in _ARRAYS})
        for k in _BY_NAME:
            given[k] = {n.split("/", 1)[1]: f[n] for n in f.files if n.startswith(f"{k}/")}
        for k in _BY_PLACE:
            given[k] = {tuple(place): x for place, x in given.get(k, [])}
    return Results(**given)


class Store:
    """The results made here, per file and what they are of (`Results.key`: plugin, analysis, value and
    direction): the last run over every curve, and the curves with a run of their own.

    Those over every curve are also kept in LBD's database (`keep_in`, kept.py), so they are there again after LBD Viewer
    stopped, until they are saved or removed. They belong to the data they were made from (`Results.data_sha`): when the file is another
    version and LBD didn't make it, its data is looked at, and they go only if it changed. One curve's own run goes then."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._files: Dict[str, Dict[str, Any]] = {}
        self._kept: Any = None

    def keep_in(self, kept: Any) -> None:
        """The database to keep results in (kept.Kept), or None: only while LBD Viewer runs."""
        with self._lock:
            self._kept = kept
            self._files.clear()

    @staticmethod
    def key(path: Any) -> str:
        return os.path.normcase(str(Path(path).resolve()))

    def _of(self, path: Any) -> Dict[str, Any]:
        key = self.key(path)
        try:
            now = versions.content(path)
        except OSError:
            now = None
        entry = self._files.get(key)
        if entry is not None and now is not None and entry["version"] != now and versions.same_data(path, entry["version"], now):
            entry["version"] = now                    # only LBD wrote into it (metadata, a view, another fit), never its data
            for x in [*entry["all"].values(), *entry["one"].values()]:
                x.data_version = now
        if entry is not None and entry["version"] == now:
            return entry
        if now is None:                                   # not there now (a drive that is away): as it was, when it is back
            return {"version": None, "all": {}, "one": {}}
        entry = self._files[key] = {"version": now, "all": self._still_true(path, now, entry), "one": {}}
        return entry

    def _still_true(self, path: Any, now: str, before: Optional[Dict[str, Any]]) -> Dict[Tuple[Any, ...], Results]:
        """The runs over every curve that are still of the file's data, in its version `now`: those of the version `before`, or
        those the database kept."""
        if before is not None:
            mine = list(before["all"].values())
        else:
            mine = []
            for body in self._kept.results(path) if self._kept is not None else []:
                try:
                    mine.append(from_bytes(body))
                except Exception:                         # noqa: BLE001 - kept by another LBD: as if it weren't there
                    continue
        out = {}
        for r in mine:
            if r.data_version != now:
                try:
                    if not r.data_sha or _checksum_now(path, r.value) != r.data_sha:
                        raise ValueError("other data")
                except Exception:                         # noqa: BLE001 - another file, the value is gone, it can't be read
                    if self._kept is not None:
                        self._kept.drop_result(path, _what(r))
                    continue
                r.data_version = now
            out[r.key] = r
            show_as_values(path, now, r)
        return out

    def look(self, path: Any) -> None:
        """Have what is kept for the file at hand (plugin_values lists it)."""
        with self._lock:
            self._of(path)

    def renamed(self, old: Any, new: Any) -> None:
        """LBD renamed or moved the file: its results follow."""
        with self._lock:
            if self._kept is not None:
                self._kept.renamed(old, new)
            entry = self._files.pop(self.key(old), None)
            if entry is not None:
                self._files[self.key(new)] = entry

    def remove(self, path: Any, key: Tuple[Any, ...], run_id: Optional[int]) -> bool:
        """Remove a run that isn't saved. False: there is none, or another than the page shows."""
        from . import plugin_values

        with self._lock:
            entry = self._of(path)
            r = entry["all"].get(key)
            if r is None or (run_id is not None and r.run_id != run_id):
                return False
            entry["all"].pop(key)
            if self._kept is not None:
                self._kept.drop_result(path, _what(r))
            plugin_values.made().drop(path, r.plugin, r.made_as)
            return True

    def put(self, path: Any, r: Results) -> Optional[str]:
        """Keep `r`; or why not: the file isn't the one analysed any more (it was written meanwhile), or the run
        was stopped and there is a whole one."""
        with self._lock:
            entry = self._of(path)
            if r.data_version and r.data_version != entry["version"]:
                if entry["version"] is None or not versions.same_data(path, r.data_version, entry["version"]):
                    return FILE_WRITTEN
                r.data_version = entry["version"]
            k = r.key
            if r.at is None:
                if r.stopped and (k in entry["all"] or _kept_now(path, k) is not None):
                    return STAYS
                entry["all"][k] = r
                if self._kept is not None and r.data_sha:
                    self._kept.put_result(path, _what(r), r.label, to_bytes(r))
                # the curves' own runs made before it, where it has come: the new numbers are theirs too
                entry["one"] = {o: x for o, x in entry["one"].items()
                                if o[:5] != k or r.state[tuple(x.at.get(a, 0) for a in r.axes)] == NOT_DONE}
                return None
            o = (*k, tuple(sorted(r.at.items())))
            entry["one"].pop(o, None)
            entry["one"][o] = r
            while len(entry["one"]) > SINGLES_MOST:
                entry["one"].pop(next(iter(entry["one"])))
            return None

    def of_plugin(self, path: Any, plugin: str) -> List[Results]:
        """Every run over every curve of this plugin."""
        with self._lock:
            return [r for k, r in self._of(path)["all"].items() if k[0] == plugin]

    def all(self, path: Any, key: Tuple[Any, ...]) -> Optional[Results]:
        with self._lock:
            return self._of(path)["all"].get(key)

    def one(self, path: Any, key: Tuple[Any, ...], at: Dict[str, int]) -> Optional[Results]:
        with self._lock:
            for k, r in self._of(path)["one"].items():
                if k[:5] == key and r.place(at) is not None:
                    return r
        return None

    def every(self, path: Any, plugin: str, name: str, value: str) -> List[Results]:
        """The runs over every curve of this value, in each direction."""
        with self._lock:
            return [r for k, r in self._of(path)["all"].items() if k[:3] == (plugin, name, value)]

    def saved(self, path: Any, r: "Results") -> None:
        """LBD wrote `r` into the file: the file's is now the one shown."""
        from . import plugin_values

        with self._lock:
            entry = self._of(path)
            if entry["all"].get(r.key) is r:                 # (not a run made while the question was open)
                entry["all"].pop(r.key)
                if self._kept is not None:
                    self._kept.drop_result(path, _what(r))
                plugin_values.made().drop(path, r.plugin, r.made_as)

    def forget_all(self) -> None:
        with self._lock:
            self._files.clear()


def _what(r: Results) -> str:
    return json.dumps(r.key)


_STORE = Store()


def store() -> Store:
    return _STORE


# ---- running ------------------------------------------------------------------------------------------


def _one_value(s: Any, value: str) -> ExploreSession:
    """A private session of the panel's file showing `value` alone as the panel shows it (its
    horizontal axis, slider positions, complex form and operations), every trace of it."""
    asked = {**s.asked, "values": [value], "index": dict(s.spec.get("index") or {})}
    w = ExploreSession(s.path, s.version, asked, s.base_style, 120, 120, 1.0, saved_view=s.saved_view,
                       view_keys=s.view_keys, looks=s.looks, point_px=s.point_px)
    w.plugins = getattr(s, "plugins", None)
    w.read_only = getattr(s, "read_only", None)
    w.in_plane = in_plane(s)
    settings = copy.deepcopy(s.settings or {})
    settings.pop("select", None)                     # the traces chosen to be seen: not a choice of the data
    with w.lock:
        w.apply(settings)
    return w


def analysis_of(plugins: Any, plugin: str, name: str) -> Tuple[Any, Any]:
    from .plugin_explore import analysis_of as found_of

    found, c = found_of(plugins, plugin, name)
    if c.tab is None:
        raise ExploreError(f"{c.title} ({found.name}) has no tab")
    return found, c


def panel_of(s: Any, value: str, along: Optional[str] = None) -> Any:
    """The panel whose curves are worked on: `s` itself; for a scatter plot of a complex value (Re against Im),
    which has points and no curves, a private session of the same data as curves along `along` (None: the longest
    axis it shows whole), the sliders the plot's. `in_plane` says what its curves are drawn on. None: a scatter plot
    of anything else."""
    if s.kind != "scatter":
        return s
    with s.lock:
        name = value.rsplit(".", 1)[0]
        if s.spec.get("complex") != "iq" or value not in s.spec["values"] or name not in s.header.values:
            return None
        whole = whole_axes(s, value)
        if not whole:
            return None
        along = along if along in whole else max(whole, key=lambda a: len(s.header.axes[a].data))
        others = [a for a in whole if a != along]
        # its curves side by side: the steps of the axis that gives the colours, else of the longest
        series = s.spec.get("color") if s.spec.get("color") in others else max(others, key=lambda a: len(s.header.axes[a].data), default=None)
        axes = s.header.values[name].axes
        index = {a: int((s.spec.get("index") or {}).get(a, 0)) for a in axes if a not in (along, series)}
        ops = [op for op in (s.settings or {}).get("ops") or [] if op["op"] == "rotation"]          # the same turn on every point
        asked = {"kind": "curve", "values": [value], "x": along, "index": index, "complex": "abs", **({"series": series} if series else {})}
        settings = {"ops": ops, "ops_on": (s.settings or {}).get("ops_on")}
        key = json.dumps([asked, settings], sort_keys=True, default=str)
        had = getattr(s, "_tab_curves", None)
        if had is not None and had[0] == key:
            return had[1]
        w = ExploreSession(s.path, s.version, asked, s.base_style, 120, 120, 1.0, saved_view=False)
        w.plugins, w.read_only = getattr(s, "plugins", None), getattr(s, "read_only", None)
        w.in_plane, w.keeper = True, s
        with w.lock:
            w.apply({k: v for k, v in settings.items() if v is not None})
        if had is not None:
            had[1].close()
        s._tab_curves = (key, w)
        return w


def whole_axes(s: Any, value: str) -> List[str]:
    """The axes a scatter plot shows every point of, of more than one point and the file's own: those its curves
    can run along."""
    index = s.spec.get("index") or {}
    axes = s.header.axes
    return [a for a in s.header.values[value.rsplit(".", 1)[0]].axes
            if a not in index and axes[a].group is None and len(axes[a].data) > 1 and np.asarray(axes[a].data).dtype.kind in "biuf"]


def _ends(axis: Any) -> Optional[List[float]]:
    """An axis's lowest and highest number, or None."""
    data = np.asarray(axis.data) if axis is not None and axis.group is None else np.zeros(0)
    data = data[np.isfinite(data)] if data.dtype.kind in "biuf" else np.zeros(0)
    return [float(data.min()), float(data.max())] if data.size else None


def in_plane(s: Any) -> bool:
    return getattr(s, "in_plane", False)


NO_PLANE = ("This scatter plot has no curves to work on. It works on Curves, on a Heat map, and on a Scatter plot of a complex "
            "value in the I/Q plane that shows every point of an axis (All).")
PLANE_REAL = ("This model is of real numbers, and the I/Q plane shows complex ones: choose a model of complex values, or plot "
              "the value as Curves.")


def nothing_shown(why: str) -> Dict[str, Any]:
    """The answer for a panel without curves: why."""
    return {"where": [], "total": 1, "at": {}, "no_curve": why, "along": None, "directions": [], "elsewhere": [], "cant_every": None, "from": None,
            "row": None, "all": None, "apart": None, "problem": None, "curves": [], "lines": [], "points": [], "without": 0}


NO_CURVE = "No curve is shown: tick one under Curves shown."


def curve_at(s: Any, at: Dict[str, int]) -> Optional[Dict[str, int]]:
    """The place on each axis of the panel's curve: along the curves' own axis `at` (cursor 1's, or the one
    chosen in the tab), along the others the sliders'. Always a curve the panel shows: without one there, the first shown. None: it
    shows none."""
    index = dict(s.spec.get("index") or {})           # the sliders are the panel's: what is read is what is drawn
    t = s.axis_names()[1]
    if t is None:
        return index
    if t in at:
        index[t] = at[t]
    n, chosen = len(s.header.axes[t].data) if t in s.header.axes else 1, s.chosen_traces()
    shown = chosen if chosen is not None else range(n)
    if index.get(t) not in shown:
        if not shown:
            return None
        index[t] = min(shown)
    return index


def _trace_at(w: Any, at: Dict[str, int]) -> int:
    """The panel's trace at `at`: its place along the traces' axis (0: one trace, or none said)."""
    t = w.axis_names()[1]
    return int(at.get(t, 0)) if t else 0


def follow(s: Any, settings: Optional[Dict[str, Any]]) -> None:
    """The panel's curves chosen and operations as the page has them now: its next picture may still be on
    its way, and the tab's question must not be answered for the one before."""
    if settings is None:
        return
    with s.lock:
        now = dict(s.settings or {})
        new = {**{k: v for k, v in now.items() if k not in FOLLOWED}, **{k: settings[k] for k in FOLLOWED if settings.get(k) is not None}}
        if any(now.get(k) != new.get(k) for k in FOLLOWED):
            s.apply(new)


def start(s: Any, plugins: Any, plugin: str, name: str, value: str, params: Dict[str, Any], scope: str,
          at: Dict[str, int]) -> Any:
    """Run the analysis on one curve of `value` (the one at `at`) or on every curve; the run is polled as
    any analysis's (`plugin_explore.Run`), its results are in the store once it has ended."""
    from . import plugin_explore as pe

    if scope not in ("one", "all"):
        raise ExploreError(f"an analysis runs on one curve or on all, not {scope!r}")
    _, c = analysis_of(plugins, plugin, name)
    before = versions.content(s.path)                 # before its data is read: the data this run is of
    with s.lock:
        here = curve_at(s, at) if c.per_trace else dict(s.spec.get("index") or {})
        if here is None and scope == "one":
            raise ExploreError(NO_CURVE)
        at = here or {}                               # (every curve: also where the plot shows none)
        w = _one_value(s, value)
    basis = basis_now(s.path, value)
    if scope == "all":
        here = None
    over = "all" if scope == "all" else "one" if c.per_trace else "shown"
    try:
        run = pe.start_analysis(w, plugins, plugin, name, params, trace=_trace_at(w, at) if over == "one" else None,
                                over=over, on_end=lambda r: _ended(w, r, here, before, basis), check=lambda source: _can_run(source, scope, in_plane(s)))
    except BaseException:
        w.close()
        raise
    pe._keep(getattr(s, "keeper", s), run)            # polled and stopped through the panel's session
    return run


def _can_run(source: Dict[str, Any], scope: str, plane: bool) -> None:
    """Refuse, before it runs, a run over every curve whose results have no place, and one of real numbers on
    the I/Q plane."""
    from .plugin_explore import _placeable

    if plane and source["input"] != "complex":
        raise ExploreError(PLANE_REAL)
    if scope == "all" and _placeable(source):
        raise ExploreError(CANT_EVERY)


# (an equation for x, an operation that makes another axis, a value on the horizontal axis)
CANT_EVERY = ("The results of every curve are kept over the file's axes, and this plot's horizontal axis isn't one of them "
              "as stored (an equation, an operation or a value is there): turn that off, or work on one curve.")


def file_parameters(params: Dict[str, Any]) -> Dict[str, str]:
    """The parameters that name a file (a script the plugin runs), each with the file's checksum: what
    it gave can't be drawn again once the file says something else."""
    out = {}
    for k, v in params.items():
        if isinstance(v, str) and os.path.isabs(v) and os.path.isfile(v):
            out[k] = hashlib.sha256(Path(v).read_bytes()).hexdigest()
    return out


def basis_now(path: Any, value: str) -> str:
    """For a value that is itself a result (a fit of a fit's parameter): a checksum of its numbers now. They
    change without the file changing, when the first fit is made again. "" for the file's own values."""
    if "/" not in value:
        return ""
    from . import plugin_values

    v = plugin_values.made().of(path).get(value)
    if v is None:
        v = lbd.io._plugin_values(path, data=[value]).get(value)
    return hashlib.sha256(np.ascontiguousarray(v.data).tobytes()).hexdigest() if v is not None and v.data is not None else "gone"


def _ended(w: Any, run: Any, at: Optional[Dict[str, int]], before: str, basis: str) -> None:
    try:
        r = results_of(run, at)
        if r is not None:
            r.data_version, r.basis, r.stopped = before, basis, run.state == "stopped"
            r.group = _free_group(w.path, r)
            if r.at is None and "/" not in r.value:       # (a result of a result goes with the one it is of)
                try:
                    r.data_sha = _checksum_now(w.path, r.value)
                except Exception:                         # noqa: BLE001 - the file is gone or changed: `put` says so
                    pass
            why = store().put(w.path, r)
            if why is None:
                show_as_values(w.path, before, r)
            else:
                run.made_note = why
    finally:
        w.close()


def results_of(run: Any, at: Optional[Dict[str, int]]) -> Optional[Results]:
    """A run's rows as arrays over the value's swept axes (`at` None), or one curve's numbers. None (and
    `run.made_note` says why) when they can't be placed on the file's axes."""
    from .plugin_explore import _placeable

    src, c = run.source, run.source["contribution"]
    x, t, per = src["x_name"], src["t_name"], src["per_trace"]
    others = [a for a in src["value_axes"] if a != x and (per or a != t)]
    if at is not None and all(src["fixed"].get(a, 2) == 1 for a in others):
        at = None                                     # the only curve there is: the whole value's
    if at is None:
        why = _placeable(src)
        if why:                                       # (refused before a run over every curve: `_every`)
            run.made_note = f"The results can't be placed on the file's axes: {why}."
            return None
    axes = others if at is None else []
    shape = tuple(src["fixed"][a] for a in axes)

    def empty() -> np.ndarray:
        return np.full(shape, np.nan)

    out = Results(plugin=run.plugin, version=run.version, name=run.name, tab=c.tab, value=src["value"],
                  form=None if src["input"] == "complex" else run.form, complex=src["input"] == "complex", takes_at=bool(src.get("takes_at")),
                  along=src.get("x_value") or x or "", across=None if per else t, axes=axes, params=dict(run.params), steps=src["steps"], files=file_parameters(run.params),
                  columns=[dict(col) for col in run.columns], numbers={col["name"]: empty() for col in run.columns},
                  errors={col["name"]: empty() for col in run.columns}, state=np.full(shape, NOT_DONE, dtype=np.uint8),
                  about=dict(run.about), seed=run.seed, at=None if at is None else {a: at.get(a, 0) for a in others},
                  labels=dict(src.get("axis_labels") or {}))
    notes: Dict[str, int] = {}
    done = 0
    who = f"{run.plugin_name} {run.version} ({run.title}): "     # whose words they are is clear in its own tab
    for r in run.rows:
        i = () if at is not None else tuple(r.index if a == t else (r.slab or {}).get(a, src["index"].get(a, 0)) for a in axes)
        if r.error:
            if r.error != "no value here":            # (nothing measured there: nothing to work out)
                out.state[i], out.failures[i] = NONE, r.error.removeprefix(who)
            continue
        done += 1
        out.state[i] = LOOK if r.doubts else GOOD
        if r.doubts:
            out.doubts[i] = list(r.doubts)
        for n, (v, e) in r.numbers.items():
            out.numbers[n][i] = np.nan if v is None else v
            if e is not None:
                out.errors[n][i] = e
        for q in r.summary:
            out.summary.setdefault(q["name"], empty())[i] = np.nan if q["value"] is None else q["value"]
            out.summary_units[q["name"]], out.summary_titles[q["name"]] = q["unit"], q["title"]
        out.fixed = r.fixed or out.fixed
        for n in [*r.notes, *r.warnings]:
            notes[n] = notes.get(n, 0) + 1
    if not done and not out.failures:
        return None
    out.errors = {n: e for n, e in out.errors.items() if np.isfinite(e).any()}
    # each note once, not per curve
    out.notes = [n if k == done else f"{n} ({k} of {done} curves)" for n, k in notes.items()]
    return out


# ---- as values, so panels plot them -----------------------------------------------------------------


def values_of(r: Results) -> Dict[str, Any]:
    """The results over the swept axes as `lbd.Value`s named as in the file (`<plugin>/<value>/<name>`),
    with what each is (`_kept`, as lbd.io._plugin_values gives it)."""
    prefix = f"{r.plugin}/{r.group}"
    out: Dict[str, Any] = {}

    def add(name: str, a: Any, unit: str, label: str, role: str, of: Optional[str] = None) -> None:
        a = np.asarray(a)
        v = lbd.Value(f"{prefix}/{name}", a, list(r.axes), unit=unit, label=label, shape=a.shape, dtype=str(a.dtype))
        v._kept = {"group": r.group, "title": r.label, "role": role, "of": {"value": r.value, "along": r.along, "across": r.across}, **({"error_of": f"{prefix}/{of}"} if of else {})}
        out[v.name] = v

    for c in r.columns:
        add(c["name"], r.numbers[c["name"]], c["unit"], c["title"], "result")
        if c["name"] in r.errors:
            add(f"{c['name']}_error", r.errors[c["name"]], c["unit"], f"{c['title']} error", "error", c["name"])
    for n, a in r.summary.items():
        add(n, a, r.summary_units.get(n, ""), r.summary_titles.get(n, n), "summary")
    return out


def show_as_values(path: Any, version: str, r: Results) -> None:
    """Results over swept axes as values of Explore (plugin_values.made), so a panel plots one."""
    from . import plugin_values

    if r.at is None and r.axes:
        r.made_as = f"{r.name}:{r.group}"
        plugin_values.made().put(path, r.plugin, r.made_as, values_of(r), version)


# ---- kept in the file ---------------------------------------------------------------------------------


_SUMS: Dict[Tuple[str, str, str], str] = {}


def _checksum_now(path: Any, value: str) -> str:
    """`lbd.io.data_checksum`, worked out once per version of the file."""
    key = (Store.key(path), versions.content(path), value)
    if key not in _SUMS:
        if len(_SUMS) > 200:
            _SUMS.clear()
        _SUMS[key] = lbd.io.data_checksum(path, value)
    return _SUMS[key]


def _bytes(v: Any) -> int:
    return len(json.dumps(v, ensure_ascii=False, default=str).encode("utf-8"))


def why_to_keep(r: Results) -> Dict[str, Any]:
    """Why curves are to be looked at, or have no result, as kept in the file: {"doubts": {place: [text]},
    "failures": {place: text}}, a place being the curve's number in the arrays (row by row). As many as fit in
    WHY_MOST bytes; the rest are only marked."""
    out: Dict[str, Any] = {}
    left = WHY_MOST
    for what, texts in (("doubts", r.doubts), ("failures", r.failures)):
        kept_ = {}
        for i, text in texts.items():
            left -= _bytes(text) + 12
            if left < 0:
                break
            kept_[str(int(np.ravel_multi_index(i, r.state.shape)) if i else 0)] = text
        if kept_:
            out[what] = kept_
    return out


def _few(notes: List[str]) -> List[str]:
    """As many of the notes as fit in NOTES_MOST bytes."""
    out: List[str] = []
    left = NOTES_MOST
    for n in notes:
        left -= _bytes(n)
        if left < 0:
            return [*out, f"… and {len(notes) - len(out)} more notes"]
        out.append(n)
    return out


def _why_kept(origin: Dict[str, Any], what: str, shape: Tuple[int, ...]) -> Dict[Tuple[int, ...], Any]:
    return {tuple(int(k) for k in np.unravel_index(int(i), shape)) if shape else (): text
            for i, text in (origin.get(what) or {}).items() if int(i) < int(np.prod(shape, dtype=int))}


def to_keep(r: Results, path: Any) -> Dict[str, Any]:
    """The group written into the file's part for the plugin: the numbers over the swept axes (never a
    curve), and what made them."""
    from lbd.plugins.api import DataValue

    origin = {"kind": "analyses", "contribution": r.name, "parameters": r.params, "tab": r.tab, "value": r.value,
              "form": r.form, "along": r.along, "across": r.across, "steps": r.steps, "fixed": r.fixed,
              "columns": [{"name": c["name"], "title": c["title"], "on": c.get("on"), **({"derived": True} if c.get("derived") else {})}
                          for c in r.columns],
              **({"input": "complex"} if r.complex else {}), **({"takes_at": True} if r.takes_at else {}),
              "summary": list(r.summary),                      # in the plugin's order: the first says most
              "version": r.version, "data_sha256": lbd.io.data_checksum(path, r.value),
              **why_to_keep(r), **({"files": r.files} if r.files else {}),
              **({"seed": r.seed} if r.seed is not None else {}), **({"notes": _few(r.notes)} if r.notes else {})}
    out: Dict[str, Any] = {"label": r.label, **{k: str(v) for k, v in r.about.items()},
                           "from": json.dumps(origin, ensure_ascii=False, default=str)}
    for name, v in values_of(r).items():
        of = v._kept.get("error_of")
        out[name.rsplit("/", 1)[1]] = DataValue(v.data, list(v.axes), unit=v.unit, label=v.label,
                                                error_of=of.rsplit("/", 1)[1] if of else "",
                                                role="summary" if v._kept["role"] == "summary" else "")
    state = np.where(r.state == NOT_DONE, KEPT_NOT_DONE, r.state).astype(np.uint8)
    out["state"] = DataValue(state, list(r.axes), label="0 good, 1 to look at, 2 no result, 3 not worked out", role="state")
    return out


def metadata_of(r: Results, prefix: str) -> Dict[str, Any]:
    """What the Library can search of kept results: what they are, how many curves and how they ended,
    and the numbers themselves (one curve) or their range (a sweep)."""
    out: Dict[str, Any] = {f"{prefix}/value": r.value, f"{prefix}/along": ", ".join(a for a in (r.along, r.across) if a), **{f"{prefix}/{k}": v for k, v in r.about.items() if k != "formula"},
                           f"{prefix}/curves": int(r.state.size), f"{prefix}/to_check": int((r.state == LOOK).sum()),
                           f"{prefix}/failed": int((r.state == NONE).sum()),
                           **({f"{prefix}/not_done": int((r.state == NOT_DONE).sum())} if (r.state == NOT_DONE).any() else {})}
    for c in r.columns:
        a = r.numbers[c["name"]][np.isfinite(r.numbers[c["name"]])]
        if not a.size:
            continue
        if not r.axes:
            out[f"{prefix}/{c['name']}"] = float(a.reshape(-1)[0])
        else:
            out[f"{prefix}/{c['name']}_min"], out[f"{prefix}/{c['name']}_max"] = float(a.min()), float(a.max())
    return out


def _groups(path: Any, plugin: str, name: str, value: Optional[str]) -> Dict[str, Dict[str, Any]]:
    """The sets this analysis keeps in the file for `value` (None: for any), by their group's name, each with
    its `from` read. Found by what their `from` says, never by the name."""
    out = {}
    with lbd.io._quiet(lbd.LBDWarning):
        part = lbd.plugin_data(path, plugin) or {}
    for group, g in part.items():
        if not isinstance(g, dict):
            continue
        try:
            origin = json.loads(g["from"]) if isinstance(g.get("from"), str) else g["from"]
            if origin["contribution"] == name and value in (None, origin["value"]):
                out[group] = {**g, "from": origin}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def kept(path: Any, plugin: str, name: str, value: Optional[str] = None) -> List[Results]:
    """The results of this analysis kept in the file for `value` (None: for any), one set per direction. A
    group that can't be read as one is left out (its values still show in the value lists)."""
    if not str(path).lower().endswith(".lbd"):
        return []
    out = []
    groups = _groups(path, plugin, name, value)
    if not groups:
        return []
    with lbd.io._quiet(lbd.LBDWarning):
        everything = lbd.io._plugin_values(path)
        labels = _axis_words(lbd.info(path))
    for name_, group in groups.items():
        origin = group["from"]
        prefix = f"{plugin}/{name_}/"
        try:
            found = {n[len(prefix):]: v for n, v in everything.items() if n.startswith(prefix)}
            state = found.pop("state")
            columns = [{"name": c["name"], "title": c["title"], "unit": found[c["name"]].unit, "on": c.get("on"),
                        **({"derived": True} if c.get("derived") else {})}
                       for c in origin["columns"]]
            order = [str(n) for n in origin.get("summary") or []]
            summary = {n: v for n, v in sorted(found.items(), key=lambda nv: order.index(nv[0]) if nv[0] in order else len(order))
                       if v._kept["role"] == "summary"}
            out.append(Results(
                plugin=plugin, version=str(origin.get("version", "")), name=name, tab=str(origin.get("tab") or "Results"),
                value=origin["value"], form=origin.get("form"), along=origin["along"], across=origin.get("across"),
                axes=list(state.axes), params=dict(origin["parameters"]), steps=list(origin.get("steps") or []), columns=columns,
                numbers={c["name"]: np.asarray(found[c["name"]].data, dtype=float) for c in columns},
                errors={c["name"]: np.asarray(found[f"{c['name']}_error"].data, dtype=float) for c in columns
                        if f"{c['name']}_error" in found},
                fixed=list(origin.get("fixed") or []), summary={n: np.asarray(v.data, dtype=float) for n, v in summary.items()},
                summary_units={n: v.unit for n, v in summary.items()}, summary_titles={n: v.label for n, v in summary.items()},
                state=np.where(np.asarray(state.data) == KEPT_NOT_DONE, NOT_DONE, state.data).astype(np.uint8),
                files=dict(origin.get("files") or {}),
                about={k: v for k, v in group.items() if isinstance(v, str) and k not in ("label", "from", "written")},
                doubts=_why_kept(origin, "doubts", tuple(state.shape)), failures=_why_kept(origin, "failures", tuple(state.shape)),
                notes=list(origin.get("notes") or []), seed=origin.get("seed"), kept=True,
                written=str(group.get("written", "")), checksum=str(origin.get("data_sha256", "")), made=0.0,
                group=name_, labels=labels, complex=origin.get("input") == "complex", takes_at=bool(origin.get("takes_at"))))
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
    return out


_KEPT: Dict[Tuple[str, str, str, str], List[Results]] = {}


def _all_kept(path: Any, plugin: str, name: str) -> List[Results]:
    """`kept` of every value, read once per version of the file."""
    try:
        key = (Store.key(path), versions.raw(os.stat(path)), plugin, name)
    except OSError:
        return []
    if key not in _KEPT:
        if len(_KEPT) > 100:
            _KEPT.clear()
        _KEPT[key] = kept(path, plugin, name)
    return _KEPT[key]


def _kept_now(path: Any, key: Tuple[Any, ...]) -> Optional[Results]:
    """The set of `key` (`Results.key`) kept in the file, the newest if there are two."""
    mine = [r for r in _all_kept(path, key[0], key[1]) if r.key == key]
    return max(mine, key=lambda r: r.written) if mine else None


def unreadable(path: Any, key: Tuple[Any, ...]) -> Optional[str]:
    """Why a set of results of `key` that is in the file can't be shown, or None (there is none): its
    arrays don't fit the file's axes any more, or it was changed by another program."""
    plugin, name, value, along, across = key
    if not str(path).lower().endswith(".lbd") or _kept_now(path, key) is not None:
        return None
    for group in _groups(path, plugin, name, value).values():
        if (group["from"].get("along"), group["from"].get("across")) == (along, across):
            return (f"“{group.get('label') or value}”, saved in this file, doesn't fit the file's axes any more (points were added "
                    "or removed since): run it again and save it.")
    return None


def metadata_there(state: Any, path: Any, plugin: str, group: str) -> List[str]:
    """The metadata LBD wrote with the set `group`, while they are still about it: all that says which fit they
    are of is the same. [] when they are another's, were changed, or there are none."""
    try:
        found = state.plugins.get(plugin) if state.plugins.enabled else None
    except Exception:                                # noqa: BLE001 - not in this viewer: its metadata can't be told
        found = None
    if found is None or found.manifest is None:
        return []
    for a in found.manifest.contributions.analyses:
        old = next((r for r in kept(path, plugin, a.name) if r.group == group), None) if a.metadata else None
        if old is None:
            continue
        meta = lbd.info(path).meta

        def now(key: str) -> Any:
            node: Any = meta
            for word in key.split("/"):
                node = node.get(word) if isinstance(node, dict) else None
            return node

        wrote = metadata_of(old, a.metadata)
        about = [f"{a.metadata}/{k}" for k in ("value", "along", "curves", *(k for k in old.about if k != "formula"))]
        if all(now(k) == wrote[k] for k in about):
            return [k for k, v in wrote.items() if now(k) is not None and now(k) == v]
    return []


def _left_metadata(path: Any, found: Any, new: Dict[str, Any]) -> List[str]:
    """The metadata LBD wrote with this plugin's earlier results, unchanged since, that `new` doesn't
    write again: it would say facts of one fit beside another's."""
    part = lbd.plugin_data(path, found.id) or {}
    meta = lbd.info(path).meta
    out = set()
    for group in part.values():
        origin = group.get("from") if isinstance(group, dict) else None
        if not isinstance(origin, dict):
            continue
        other = next((a for a in found.manifest.contributions.analyses if a.name == origin.get("contribution")), None)
        for old in kept(path, found.id, other.name, str(origin.get("value"))) if other is not None and other.metadata else []:
            for key, v in metadata_of(old, other.metadata).items():
                node: Any = meta
                for word in key.split("/"):
                    node = node.get(word) if isinstance(node, dict) else None
                if key not in new and node is not None and node == v:
                    out.add(key)
    return sorted(out)


def _described(group: Dict[str, Any]) -> str:
    """A kept set of results in words: "Fit of S21 along Frequency: Lorentzian (31 curves, 1 to check)"."""
    state = np.atleast_1d(np.asarray(group.get("state", [])))
    n, look, none = state.size, int((state == LOOK).sum()), int((state == NONE).sum())
    said = [f"{n} curve{'s' if n != 1 else ''}", *([f"{look} to check"] if look else []), *([f"{none} without a result"] if none else [])]
    return str(group.get("label") or "results") + (f" ({', '.join(said)})" if n else "")


def _key(s: Any, c: Any, plugin: str, name: str, value: str) -> Tuple[Any, ...]:
    """What the results of `value` in the panel's direction are kept by (`Results.key`). With the plugin off
    (`c` None), as whatever is there of that direction was made."""
    x, t = s.axis_names()
    if s.spec.get("x") in s.header.values:            # against another value: not the same as along the axis under both
        x = s.spec["x"]
    if c is not None:
        return (plugin, name, value, x or "", None if c.per_trace else t)
    known = [r.key for r in (*store().every(s.path, plugin, name, value), *_all_kept(s.path, plugin, name)) if r.value == value]
    return next((k for k in known if k[3:] == (x, t)), (plugin, name, value, x or "", None))


def key_for(s: Any, plugins: Any, plugin: str, name: str, value: str, direction: Optional[Tuple[str, Optional[str]]]) -> Tuple[Any, ...]:
    """What the results of `value` in the panel's direction, or in `direction`, are kept by."""
    return _key(s, analysis_of(plugins, plugin, name)[1], plugin, name, value) if direction is None else (plugin, name, value, *direction)


def propose(state: Any, s: Any, plugin: str, name: str, value: str, run_id: Optional[int] = None,
            direction: Optional[Tuple[str, Optional[str]]] = None) -> Dict[str, Any]:
    """Ask to save the results of every curve, in the panel's direction (or in `direction`: along, across), in the file: one question, with the
    metadata for the Library's search in it. `run_id`: the run the page shows; another one made meanwhile
    (in another browser tab) isn't saved in its place."""
    from . import plugin_results

    found, c = analysis_of(state.plugins, plugin, name)
    path = s.user_file()
    if "/" in value:
        raise ExploreError("this value is itself a result kept for a plugin; only results of the file's own values are "
                           "saved in it (Copy numbers takes them along)")
    if getattr(s, "read_only", None) is not None:
        raise ExploreError("this file is read by a plugin's reader: convert it to .lbd to keep results in it")
    r = store().all(s.path, _key(s, c, plugin, name, value) if direction is None else (plugin, name, value, *direction))
    if r is None:
        raise ExploreError("there are no new results of every curve to save: run it on all curves first")
    if run_id is not None and run_id != r.run_id:
        raise ExploreError("another run of these curves was made since (in another tab?): look at its results, then save")
    r.group = _free_group(path, r)                    # (something may have taken its name since)
    before = versions.content(path)
    group = to_keep(r, path)
    if versions.content(path) != before or before != r.data_version:
        raise ExploreError("the file was written since these results were made: run it again, then save")
    # what it takes the place of, by name: another fit of this value may be a whole one
    there = (lbd.plugin_data(path, plugin) or {}).get(r.group)
    origin = there.get("from") if isinstance(there, dict) else None
    if there is not None and not (isinstance(origin, dict) and (origin.get("value"), origin.get("along"), origin.get("across"))
                                  == (value, r.along, r.across)):
        raise ExploreError(f"the file has other results of {found.name} under the name {r.group} (kept by an earlier version, "
                           "or of something else): remove them first, in the file's details (About)")
    meta = metadata_of(r, c.metadata) if c.metadata else {}
    missing = int((r.state == NOT_DONE).sum())
    text = (r.label + (f"; one per {', '.join(r.labels.get(a) or a for a in r.axes)}, {r.state.size} in all" if r.axes else "")
            + (f"; {missing} of {r.state.size} curves weren't worked out" if missing else ""))
    waiting = [o.label for o in store().every(s.path, plugin, name, value) if o.key != r.key and o.state.size and not (o.state >= NONE).all()]
    return plugin_results.for_state(state).propose(
        state, plugin, path, {r.group: group}, {"kind": "analyses", "contribution": name}, text, groups=True,
        replaced=_described(there) if there is not None else "", meta=meta,
        meta_gone=_left_metadata(path, found, meta) if meta else [], after=lambda: store().saved(path, r), title=r.label, waiting=waiting)


# ---- what a panel shows -------------------------------------------------------------------------------


def _xs(g: Any, c: Any, params: Dict[str, Any], log: bool) -> np.ndarray:
    """Where a curve is drawn along x: the points analysed, and enough between them to look smooth."""
    from lbd.plugins.calling import crop_mask

    x = np.asarray(g.x, dtype=float)
    keep = crop_mask(x, c, params)
    x = np.sort(x[np.isfinite(x) & (True if keep is None else keep)])
    if x.size < 2 or x[0] == x[-1]:
        return x
    n = max(DRAWN_POINTS, min(2000, x.size))
    more = np.geomspace(x[0], x[-1], n) if log and x[0] > 0 else np.linspace(x[0], x[-1], n)
    return np.unique(np.concatenate([x, more]))


def _ask_curves(plugins: Any, r: Results, where: str, x: np.ndarray, t: Optional[np.ndarray],
                numbers: Dict[str, np.ndarray], at: Optional[List[Dict[str, float]]] = None) -> np.ndarray:
    """The plugin's curves from numbers (one per curve), checked: a line per curve, of real numbers (of complex
    ones for results of complex values). `at`: each curve's place, for a plugin that takes it."""
    n = len(next(iter(numbers.values()))) if t is None else len(t)
    places = {"at": {a: np.array([p.get(a, np.nan) for p in at]) for a in at[0]}} if r.takes_at and at else {"at": {}} if r.takes_at else {}
    y = np.asarray(plugins.host.call(r.plugin, f"analyses/{r.name}", {"x": x, "numbers": numbers, "t": t, **r.params, **places}, {},
                                     run="curve", where=where).value)
    if y.shape != (n, len(x)) or y.dtype.kind not in ("biufc" if r.complex else "biuf"):
        raise ExploreError(f"the plugin gave curves of shape {y.shape} ({y.dtype}), not {(n, len(x))} of "
                           f"{'complex' if r.complex else 'real'} numbers: a problem in the plugin")
    return y.astype(complex if r.complex else float)


TURN = {"phase_unwrap": 2 * np.pi, "phase_deg_unwrap": 360.0}


def _in_form(z: np.ndarray, form: str, x: np.ndarray, data_x: np.ndarray, data: List[np.ndarray]) -> np.ndarray:
    """Complex curves as the plot shows its values (`form`), a line each. An unwrapped phase is known but for
    whole turns: each curve gets its data's (`data`, over `data_x`)."""
    from lbd.plot import value_forms

    y = np.asarray(value_forms.apply(z, "", "", form, 1)[0], dtype=float)
    for k, row in enumerate(data if form in TURN else []):
        off = row - np.interp(data_x, x, y[k], left=np.nan, right=np.nan)
        if np.isfinite(off).any():
            y[k] += TURN[form] * np.round(np.nanmedian(off) / TURN[form])
    return y


def start_numbers(s: Any, plugins: Any, plugin: str, name: str, value: str, params: Dict[str, Any],
                  at: Dict[str, int]) -> Dict[str, Any]:
    """Where the analysis would start on the panel's curve: its numbers and its curve, before any run
    (`numbers` None: the analysis has no `start`)."""
    from lbd.plugins.calling import points_problem

    from . import plugin_explore as pe

    found, c = analysis_of(plugins, plugin, name)
    nothing = {"numbers": None, "columns": [], "about": {}, "curves": [], "lines": [], "points": [], "problem": None}
    if c.start is None:
        return nothing
    params = plugins.parameters(found, c, params)
    try:
        c, needs = pe.described(plugins, found, c, params, str(s.user_file()))
    except pe._plugin_failure().PluginFailure as e:
        if e.kind != "error":
            raise
        return {**nothing, "problem": _own_words(e, found, c)}
    is_complex = c.input == "complex"
    if is_complex and np.dtype(s.header.values[value.rsplit(".", 1)[0]].dtype).kind != "c":
        return {**nothing, "problem": "This works on complex values, and these are real numbers."}
    if in_plane(s) and not is_complex:
        return {**nothing, "problem": PLANE_REAL}
    with s.lock:
        here = curve_at(s, at) if c.per_trace else dict(s.spec.get("index") or {})
        if here is None:
            raise ExploreError(NO_CURVE)
        at = here
        w = _one_value(s, value)
    where = str(s.user_file())
    try:
        with w.lock:
            g = pe._complex_grid(w, None) if is_complex else w.grid_shown(None)
            if c.per_trace:
                k = _trace_at(w, at)
                g = pe.own_x(g, k) if g.ragged else replace(g, a=g.a[k:k + 1], t=None if g.t is None else np.asarray(g.t)[k:k + 1], labels=None)
            form = w.spec.get("complex") if np.dtype(w.data.values[value.rsplit(".", 1)[0]].dtype).kind == "c" else None
            part = pe._crop(g, c, params)
            points, few = points_problem(c, part)
            if few or not points:                     # said before any run, in the range's words when it is the range
                if np.isfinite(g.a).sum() > points:
                    return {**nothing, "problem": f"The range leaves {few or 'no point to work on'}."}
                return {**nothing, "problem": f"This curve has {few or 'no point with a value'}."}
            x, t = w.axis_names(is_complex)
            swept = {a: int(i) for a, i in {**(w.spec.get("index") or {}), **({t: _trace_at(w, at)} if c.per_trace and t else {})}.items()
                     if a in w.header.values[value.rsplit(".", 1)[0]].axes and a != x}
            grid = replace(pe.to_plugin_grid(part, "x", form=form), at=pe.place_at(_axes_data(w), swept))
            try:
                answer = plugins.host.call(found.id, f"analyses/{c.name}", {"grid": grid, **params}, {}, run="start", where=where).value
            except pe._plugin_failure().PluginFailure as e:
                if e.kind != "error":
                    raise
                # the plugin's own words on why it can't start here: shown as them, not as a fault
                return {**nothing, "problem": _own_words(e, found, c)}
            r = Results(plugin=found.id, version=found.version, name=c.name, tab=c.tab, value=value, form=None if is_complex else form,
                        complex=is_complex, takes_at=needs.at, along=x or "",
                        across=None if c.per_trace else t, axes=[], params=params, steps=w.steps_complex() if is_complex else w.steps_shown(),
                        columns=[{"name": n.name, "title": n.title or n.name, "unit": n.unit, "on": n.on, **({"derived": True} if n.derived else {})}
                                 for n in answer.numbers],
                        numbers={n.name: np.array(float(n.value)) for n in answer.numbers}, errors={}, about=dict(answer.about),
                        at={t: int(at.get(t, 0))} if c.per_trace and t else {}, labels=_axis_words(w.header))
            drawn = _draw(w, plugins, c, r, at, where)
    finally:
        w.close()
    return {"numbers": {n.name: _num(n.value) for n in answer.numbers}, "columns": r.columns, "about": r.about, "problem": None, **drawn}


def _own_words(e: Exception, found: Any, c: Any) -> str:
    """The plugin's words, without whose they are: clear in its own tab."""
    return str(e).removeprefix(f"{found.name} {found.version} ({c.title}): ")


def _axes_data(s: Any) -> Dict[str, Any]:
    return {n: np.asarray(a.data) for n, a in s.header.axes.items() if a.group is None}


def describe(s: Any, plugins: Any, plugin: str, name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """What the settings chosen need (plan 42): the further fields of the form, {name: JSON Schema}. `problem`: the
    plugin's words on why it can't say (a script that is gone, say)."""
    from . import plugin_explore as pe

    found, c = analysis_of(plugins, plugin, name)
    if c.describe is None:
        return {"fields": {}, "problem": None}
    from lbd.plugins.calling import described_parameter

    # (what is set in the fields now may be another choice's: asked without it)
    params = plugins.parameters(found, c, {k: v for k, v in params.items() if k != described_parameter(c)})
    try:
        return {"fields": {k: dict(v) for k, v in pe.described(plugins, found, c, params, str(s.user_file()))[1].fields.items()}, "problem": None}
    except pe._plugin_failure().PluginFailure as e:
        if e.kind != "error":
            raise
        return {"fields": {}, "problem": _own_words(e, found, c)}


def _draw(s: Any, plugins: Any, c: Any, r: Results, at: Dict[str, int], where: str,
          chosen: Optional[set] = None) -> Dict[str, Any]:
    """The curves of `r` over what session `s` draws of its value: a line per trace shown with a result
    (`chosen`: the traces the panel shows, None: all); on a map the line through its row at `at`, a
    map model's contour lines, and the places on x."""
    g = s.grid_shown(None)
    t_name = s.axis_names()[1]
    heat = s.view.name == "heatmap"
    out: Dict[str, Any] = {"curves": [], "lines": [], "points": [], "without": 0}
    log = (s.spec.get("axes") or {}).get("xscale") == "log"
    index = {**(s.spec.get("index") or {}), **at}
    if g.ragged:                                      # (curves against a value: the fit is of one, with its own x)
        g = replace(g, x=np.asarray(g.x[int(index.get(t_name, 0)) if t_name else 0], dtype=float))
    x, t = np.asarray(g.x, dtype=float), None if g.t is None else np.asarray(g.t, dtype=float)
    if r.across is not None:                          # a map's model
        i = r.place(index)
        numbers = {n: np.atleast_1d(a[i]) for n, a in r.numbers.items()} if i is not None else {}
        if heat and t is not None and numbers and r.drawable(i):
            if ("map", i) not in r.drawn:
                r.drawn[("map", i)] = _contours(x, t, _ask_curves(plugins, r, where, x, t, numbers))
            out["lines"] = r.drawn[("map", i)]
        return out
    here = int(index.get(t_name, 0)) if t_name else 0
    places = []
    if not r.numbers:                                 # nothing was worked out anywhere
        return out
    for k in [here] if heat else range(g.a.shape[0]):
        i = r.place({**index, **({t_name: k} if t_name else {})})
        if (heat or chosen is None or k in chosen) and i is not None and r.drawable(i):
            places.append((k, i))
    if not heat:                                      # the curves shown that have no result to draw
        out["without"] = sum(chosen is None or k in chosen for k in range(g.a.shape[0])) - len(places)
    if places:
        form = "iq" if in_plane(s) else s.spec.get("complex") if r.complex else None
        key = (tuple(i for _, i in places), log, form, str(index) if r.takes_at else "")
        if key not in r.drawn:
            xs = _xs(g, c, r.params, log)
            numbers = {n: np.array([float(a[i]) for _, i in places]) for n, a in r.numbers.items()}
            while len(r.drawn) > 30:
                r.drawn.pop(next(iter(r.drawn)))
            at_ = [_place_now(s, r, {**index, **({t_name: k} if t_name else {})}) for k, _ in places] if r.takes_at else None
            ys = _ask_curves(plugins, r, where, xs, None, numbers, at_)
            r.drawn[key] = (xs, ys) if in_plane(s) else (xs, _in_form(ys, form, xs, x, [np.asarray(g.a[k], dtype=float) for k, _ in places]) if r.complex else ys)
        xs, ys = r.drawn[key]
        out["curves"] = [{"index": k, "here": k == here, "t": _num(t[k]) if t is not None and k < len(t) else None,
                          **({"x": [_num(v) for v in line.real], "y": [_num(v) for v in line.imag]} if in_plane(s) else
                             {"x": xs.tolist(), "y": [_num(v) for v in line]})} for (k, _), line in zip(places, ys)]
    if heat and r.at is None and t_name in r.axes and t is not None:
        for col in r.columns:
            if col.get("on") != "x":
                continue
            for k in range(len(t)):
                if chosen is not None and k not in chosen:
                    continue
                i = r.place({**index, t_name: k})
                v = _num(r.numbers[col["name"]][i])
                if v is not None and np.isfinite(t[k]):
                    out["points"].append({"x": v, "y": float(t[k]), "state": int(r.state[i]), "index": k})
        if out["points"]:
            out["without"] = sum(chosen is None or k in chosen for k in range(len(t))) - len({p["index"] for p in out["points"]})
    return out


def _place_now(s: Any, r: Results, index: Dict[str, int]) -> Dict[str, float]:
    """Where the curve at `index` is on the value's other axes, in numbers."""
    from .plugin_explore import place_at

    axes = s.header.values[r.value.rsplit(".", 1)[0]].axes
    return place_at(_axes_data(s), {a: int(index.get(a, 0)) for a in axes if a not in (r.along, r.across)})


def _contours(x: np.ndarray, t: np.ndarray, z: np.ndarray) -> List[Dict[str, Any]]:
    """Contour lines of a map's model, evenly between its lowest and highest."""
    from contourpy import contour_generator

    ok = np.isfinite(z)
    if not ok.any() or min(z.shape) < 2 or z[ok].min() == z[ok].max():
        return []
    ix, it = np.argsort(x), np.argsort(t)
    gen = contour_generator(x[ix], t[it], z[np.ix_(it, ix)])
    levels = np.linspace(z[ok].min(), z[ok].max(), CONTOURS + 2)[1:-1]
    return [{"x": line[:, 0].tolist(), "y": line[:, 1].tolist()} for level in levels for line in gen.lines(level)]


def _apart(s: Any, r: Results) -> Optional[str]:
    """Why the results' curves aren't drawn on this panel (it shows something else), or None."""
    is_complex = np.dtype(s.header.values[r.value.rsplit(".", 1)[0]].dtype).kind == "c"
    form = s.spec.get("complex") if is_complex else None
    if in_plane(s):
        if not r.complex:
            names = {f["name"]: f["title"] for f in _forms()}
            return f"It was made on {names.get(r.form, r.form)}; only one of complex values can be drawn on the I/Q plane."
        of_plot = [op["op"] for op in (s.keeper.settings or {}).get("ops") or [] if op.get("on", True) and op["op"] != "rotation"]
        if of_plot and (s.keeper.settings or {}).get("ops_on") is not False:
            return "It is of the points as stored; this plot changes them (Processing): turn that off to see it."
    if r.complex:
        if s.steps_complex() != r.steps:
            return "It was made with other operations on the complex values than this panel has (Processing)."
        if len(s.steps_shown()) != len(s.steps_complex()):
            return ("It is of the complex values, before the operations this panel has on the numbers shown (Processing): turn "
                    "those off to see it.")
        return None
    if is_complex and form != r.form:
        names = {f["name"]: f["title"] for f in _forms()}
        return f"It was made on {names.get(r.form, r.form)}; this panel shows {names.get(form, form)}."
    if s.steps_shown() != r.steps:
        return ("It was made with other operations than this panel has (Processing)." if r.steps else
                "It was made without the operations this panel has (Processing).")
    return None


def _forms() -> List[Dict[str, Any]]:
    from lbd.plot import value_forms

    return value_forms.listed()


def _other_files(r: Results) -> Optional[str]:
    """A file the results were made with (a script) that is gone or says something else now: its curves
    would be another model's. The numbers stay as they are."""
    now = file_parameters(r.params)
    for k, made in r.files.items():
        if now.get(k) != made:
            name = Path(str(r.params.get(k))).name
            return (f"{name} {'changed' if k in now else 'is gone'} since this was made, so its curve can't be drawn "
                    "(the numbers are as saved): run it again.")
    return None


def shown(s: Any, plugins: Any, plugin: str, name: str, value: str, at: Dict[str, int]) -> Dict[str, Any]:
    """What the tab and the plot show of the results of `value`, for a panel's curve `at` (the place on
    each axis; the sliders' are the panel's). With the plugin off: the numbers, without curves."""
    path = s.path
    c = None
    if plugins is not None:
        try:
            c = analysis_of(plugins, plugin, name)[1]
        except Exception:                            # noqa: BLE001 - off or removed: the numbers still show
            c = None
    with s.lock:
        key = _key(s, c, plugin, name, value)
        basis = basis_now(path, value)
        whole = _of_now(store().all(path, key), basis) or _kept_now(path, key)
        index = curve_at(s, at) if key[4] is None else dict(s.spec.get("index") or {})
        no_curve, index = index is None, dict(s.spec.get("index") or {}) if index is None else index
        one = None if no_curve else _of_now(store().one(path, key, index), basis)
        r = _newer(one, whole, index)
        swept = [a for a in s.header.values[value.rsplit(".", 1)[0]].axes if a not in (key[3], key[4], s.axis_names()[0])]
        words = _axis_words(s.header)
        fixed = {n for n, a in s.header.axes.items() if a.group is None and getattr(a, "point_of", None) is None}
        equation = any((v or "").strip() for k, v in ((s.settings or {}).get("equations") or {}).items() if k == "x")
        where = []
        for a in swept:
            ax, i = s.header.axes[a], int(index.get(a, 0))
            data = np.asarray(ax.data)
            text = (ax.elements[i] if ax.elements else None) if i < len(data) else None
            where.append({"name": a, "label": ax.label or a, "unit": ax.unit, "index": i, "text": text,
                          "value": _num(data[i]) if i < len(data) and data.dtype.kind in "biuf" else None})
        out: Dict[str, Any] = {"where": where, "total": int(np.prod([len(s.header.axes[a].data) for a in swept], dtype=int)) if swept else 1,
                               "at": {a: int(index.get(a, 0)) for a in swept}, "no_curve": NO_CURVE if no_curve else None,
                               "along": {"name": key[3], "label": words.get(key[3], key[3]), "unit": getattr(s.header.axes.get(key[3]), "unit", "") or "",
                                         "ends": _ends(s.header.axes.get(key[3]))} if key[3] else None,
                               "directions": [{"name": a, "label": words.get(a, a), "length": len(s.header.axes[a].data)} for a in whole_axes(s.keeper, value)]
                               if in_plane(s) else None,
                               "elsewhere": _elsewhere(path, key, words),
                               "cant_every": CANT_EVERY if key[3] not in fixed or (equation and (s.settings or {}).get("ops_on") is not False) else None,
                               "from": None, "row": None, "all": None, "apart": None, "problem": None,
                               "curves": [], "lines": [], "points": [], "without": 0}
        if whole is not None:
            out["all"] = _over(s, whole)
            out["all"]["stale"] = bool(whole.kept and whole.checksum and _checksum_now(path, value) != whole.checksum)
        if r is None:
            out["problem"] = unreadable(path, key)
            return out
        out["from"] = {"scope": "one" if r.at is not None else "all", "about": r.about, "params": r.params,
                       "columns": r.columns, "notes": r.notes, "version": r.version}
        out["row"] = None if no_curve else r.row(index)
        # (several values shown: this one's own session, whose operations are its own)
        # (the I/Q plane's curves hold the operation its points share; what else it does to them is `_apart`'s)
        panel = s if list(s.spec["values"]) == [value] else _drawing_session(s, value)
        out["apart"] = _apart(panel, r) or _other_files(r)
        if c is None:
            out["problem"] = "Its curves need the plugin, which is off or not added here."
        elif out["apart"] is None:
            try:
                out.update(_draw(panel, plugins, c, r, index, str(s.user_file()), s.chosen_traces()))
                colours, per = [] if in_plane(s) else s.trace_colors(), s._per_value()
                first = list(s.spec["values"]).index(value) * per
                for line in out["curves"]:           # its data's colour, for when the data is hidden
                    line["color"] = colours[first + line["index"]] if first + line["index"] < len(colours) else None
            except Exception as e:                   # noqa: BLE001 - a plugin's failure: said beside the numbers
                out["problem"] = f"Its curve can't be drawn: {e}"
    return out


def _newer(one: Optional[Results], whole: Optional[Results], index: Dict[str, int]) -> Optional[Results]:
    """The results shown at `index`: the curve's own run, or the run over every curve, whichever came later (one
    that was stopped before it came here has nothing to say)."""
    if one is None or whole is None:
        return one or whole
    return one if one.made > whole.made or whole.row(index) is None else whole


def _of_now(r: Optional[Results], basis: str) -> Optional[Results]:
    """`r`, unless it is of numbers that were worked out anew since (a fit of a fit's parameter)."""
    return r if r is None or r.basis == basis else None


def _elsewhere(path: Any, key: Tuple[Any, ...], words: Dict[str, str]) -> List[Dict[str, Any]]:
    """The other directions this value has results of every curve in, saved or not: the tab says so."""
    out = {r.key: {"along": r.along, "across": r.across, "label": " and ".join(words.get(a, a) for a in (r.along, r.across) if a), "kept": r.kept,
                   "run": r.run_id, "some": bool((r.state < NONE).any())}
           for r in (*_all_kept(path, key[0], key[1]), *store().every(path, *key[:3])) if r.value == key[2] and r.key != key}
    return list(out.values())


def _drawing_session(s: Any, value: str) -> Any:
    """For a panel of several values: a session of `value` alone, kept with the panel's while its plot
    stays the same."""
    key = json.dumps([value, s.asked, s.spec.get("index"), s.settings], sort_keys=True, default=str)
    had = getattr(s, "_tab_session", None)
    if had is not None and had[0] == key:
        return had[1]
    if had is not None:
        had[1].close()
    s._tab_session = (key, _one_value(s, value))
    return s._tab_session[1]


def _over(s: Any, r: Results) -> Dict[str, Any]:
    """Results of every curve, for the tab's plot of a result over the swept axes."""
    axes = []
    for a in r.axes:
        ax = s.header.axes[a]
        data = np.asarray(ax.data)
        axes.append({"name": a, "label": ax.label or a, "unit": ax.unit,
                     "data": [_num(v) for v in data] if data.dtype.kind in "biuf" else list(range(len(data)))})
    few = r.state.size <= OVER_MOST

    def flat(a: np.ndarray) -> Optional[List[Optional[float]]]:
        return [_num(v) for v in a.ravel()] if few else None

    counted = r.state == (GOOD if (r.state == GOOD).any() else LOOK)

    def ends(a: np.ndarray) -> Dict[str, Optional[float]]:
        """Lowest and highest of the curves that count: the results found (without any: those to look at)."""
        a = a[counted & np.isfinite(a)]
        return {"low": float(a.min()) if a.size else None, "high": float(a.max()) if a.size else None}

    return {"run": r.run_id, "kept": r.kept, "params": r.params, "written": r.written, "axes": axes, "label": r.label, "prefix": f"{r.plugin}/{r.group}",
            "good": int((r.state == GOOD).sum()), "look": int((r.state == LOOK).sum()),
            "none": int((r.state == NONE).sum()), "not_done": int((r.state == NOT_DONE).sum()),
            "state": r.state.ravel().tolist() if few else None,
            "columns": [{**c, "values": flat(r.numbers[c["name"]]), **ends(r.numbers[c["name"]]),
                         "errors": flat(r.errors[c["name"]]) if c["name"] in r.errors else None} for c in r.columns]}


def copy_text(s: Any, plugins: Any, plugin: str, name: str, value: str, at: Dict[str, int]) -> str:
    """The numbers of the panel's curve as tab-separated text (stored units)."""
    try:
        c = analysis_of(plugins, plugin, name)[1] if plugins is not None else None
    except Exception:                                # noqa: BLE001 - off or removed: the numbers still are there
        c = None
    with s.lock:
        key = _key(s, c, plugin, name, value)
        index = curve_at(s, at) if key[4] is None else dict(s.spec.get("index") or {})
    basis = basis_now(s.path, value)
    whole = _of_now(store().all(s.path, key), basis) or _kept_now(s.path, key)
    one = _of_now(store().one(s.path, key, index), basis) if index is not None else None
    r = _newer(one, whole, index or {})
    row = r.row(index) if r is not None and index is not None else None
    if row is None:
        raise ExploreError("there are no results of this curve to copy")
    lines = ["name\tvalue\terror\tunit"]
    for c in r.columns:
        v, e = row["numbers"][c["name"]]
        lines.append("\t".join([c["title"], "" if v is None else repr(v), "" if e is None else repr(e), c["unit"]]))
    lines += [f"{q['title']}\t{'' if q['value'] is None else repr(q['value'])}\t\t{q['unit']}" for q in row["summary"]]
    return "\n".join(lines) + "\n"
