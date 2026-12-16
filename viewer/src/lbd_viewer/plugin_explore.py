"""Plugins in Explore (plan 30, step 3a): their operations, value forms and analyses.

Plugin code never runs here: each call goes to the plugin's own process (plugin_host.py) through
the viewer's plugins (plugin_state.py), which refuse a plugin that is off. What a plugin hands back
is checked here before anything of it is shown or saved ("plugins hand results, LBD writes").

**Operations** (+ Add operation): `operation_descriptors` lists the operations of the plugins that
are on, after LBD's own, for the page. A plugin's step has its own shape (lbd.plot.operations,
`check_plugin_step`): `{"op": "<plugin id>:<name>", "plugin", "version", "on", "along", "params"}`,
remembered with the Explore view; an operation that makes random numbers (`random = true`) has its
`seed` in the step too (the page chooses it when the step is added), so the view gives the same
numbers whenever it is drawn again. An operation on the complex values as stored
(`input = "complex"`, its step has `"input": "complex"`) is listed with LBD's complex operations and
runs as they do, before the complex form makes numbers of them (`StepRunner.apply_complex`, called
by the session when its complex operations change): it gets each line of the complex values along
the horizontal axis and returns them changed (as many, the same x); its outcome is said at its row. `StepRunner` runs such a step on the grid Explore made
(`operations.grid_of`), in the plugin's process: the plugin always works along x (for "across
traces" LBD turns the grid before and after the call); its answer must be a Grid with as many
traces (or one), real numbers, one x per point. A plugin that is off or missing leaves its row off
with the reason and the other operations run; a plugin's failure turns the row red with its words
(and Show in Output). A newer picture asked for while a plugin's step runs stops that call
(`stop_running`): the older answer is dropped.

**Value forms** (the Complex values list): `sync_value_forms` registers the value forms of the
plugins that are on in lbd.plot's registry (`lbd.plot.value_forms`), named "<plugin id>:<name>",
and takes away those of plugins turned off. Their numbers are worked out in the plugin's process.
They are Explore's only: a figure is drawn by LBD's own drawing processes, which run no plugin, so
the Figure page doesn't list them (a figure of such numbers: Save as .lbd from an analysis).

**Analyses** (Processing → Analysis): `start_analysis` runs one in a thread of its own, per row
(`per_trace`) with progress and Stop (the rows done stay), on the data the panel shows (or, with
`input = "complex"`, the complex numbers as stored with the form shown, `Grid.form`). Each row
has its numbers (declared results only, checked), the points it used, its error in words, its
warnings; curves and marks are drawn over the picture by the page. `save_results` writes them as a
new `.lbd` file (LBD writes; never over an existing file): the data shown, each result along the
traces with its error as a value of its own, the curves, and the record of where it came from
(`/meta/derived_from`, the one layout of `lbd.plugins.derived`).
"""

from __future__ import annotations

import contextvars
import copy
import itertools
import json
import math
import re
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

import lbd
from lbd.plot import operations as plot_ops
from lbd.plot import value_forms

from .explore import ExploreError

EXPLORE_KINDS = ("curve", "heatmap")      # Explore's plot types whose data is a grid of traces
CURVE_POINTS_MAX = 100_000                # an analysis's curve, at most
MARKS_MAX = 1000                          # an analysis's marks per call, at most
ROWS_SENT_MAX = 2000                      # rows of a run the page gets in one answer
RUNS_KEPT = 8                             # finished runs kept per session (for Save as .lbd)
POSITIONS_MAX = 1000                      # slider positions a run over every one takes, at most
ROWS_MAX = 20_000                         # rows (calls) of one run, at most


def _plugin_failure():
    from . import plugin_host

    return plugin_host


def _refused():
    from .plugin_state import PluginRefused

    return PluginRefused


# ---- the plugins that are on --------------------------------------------------------------------


def plugins_on(plugins: Any) -> List[Any]:
    """The plugins that are on (`lbd.plugins.Found`, with their manifests), in id order; none when
    plugins are turned off for this viewer."""
    if plugins is None or not getattr(plugins, "enabled", False):
        return []
    out = []
    for pid in sorted({f.id for f in plugins.found()}):
        try:
            out.append(plugins.get_on(pid))
        except _refused():
            continue
    return out


def _who(found: Any) -> str:
    return f"{found.name} {found.version}"


# ---- operations ---------------------------------------------------------------------------------


def operation_descriptors(plugins: Any) -> List[Dict[str, Any]]:
    """The operations of the plugins that are on, as the page reads LBD's own (`/api/operations`),
    after them: name "<plugin id>:<name>", title, tip, the ways it runs, the plot types that offer
    it (curves and maps), its parameters (JSON Schema) and its plugin (id, name, version)."""
    out = []
    for found in plugins_on(plugins):
        for c in found.manifest.contributions.operations:
            on_complex = c.input == "complex"            # with LBD's complex operations, first in the list
            out.append({"name": f"{found.id}:{c.name}", "title": c.title, "tip": c.help or "",
                        "group": "complex" if on_complex else "values", "input": c.input,
                        "along": [] if on_complex else list(c.along), "params": [],
                        "parameters": plugins.parameters_now(found.manifest, c.parameters),
                        "kinds": [k for k in c.offered_on if k in EXPLORE_KINDS], "random": c.random,
                        "plugin": {"id": found.id, "name": found.name, "version": found.version}})
    return out


def to_plugin_grid(g: Any, along: str, form: Optional[str] = None) -> Any:
    """LBD's grid (lbd.plot.operations.Grid) as the plugin's (`lbd.plugins.Grid`), turned so the
    plugin works along x (for `along` "traces" the traces' coordinate becomes x)."""
    from lbd.plugins import api

    if g.ragged:
        raise plot_ops.OpError("a plugin's operation needs one shared horizontal axis (not a value as x)")
    q = lambda v: api.Quantity(v.label, v.unit) if v is not None else None    # noqa: E731
    if along == "traces":
        if g.t is None or g.a.shape[0] < 2:
            raise plot_ops.OpError("across traces needs several traces")
        return api.Grid(a=np.asarray(g.a).T, x=np.asarray(g.t, dtype=float), value=q(g.value), xq=q(g.tq),
                        t=np.asarray(g.x, dtype=float), tq=q(g.xq), kind=g.kind, form=form)
    labels = tuple(str(x) for x in g.labels) if g.labels and len(g.labels) == g.a.shape[0] else ()
    return api.Grid(a=np.asarray(g.a), x=np.asarray(g.x, dtype=float), value=q(g.value), xq=q(g.xq),
                    t=None if g.t is None else np.asarray(g.t, dtype=float), tq=q(g.tq), labels=labels, kind=g.kind,
                    form=form)


class StepFailed(plot_ops.OpError):
    """A plugin's step that failed: its words at its row, with the plugin and call (Show in Output)."""

    def __init__(self, text: str, plugin: str, call: Optional[int]):
        super().__init__(text)
        self.plugin, self.call = plugin, call


def step_key(step: Dict[str, Any]) -> str:
    """A step as a key (its outcome on the complex values, kept until the steps change)."""
    return json.dumps(step, sort_keys=True, default=str)


class StepRunner:
    """Runs the plugin steps of one Explore session's operations (`lbd.plot.operations.run`'s
    `plugin`). `failures` collects, by the step's place, the plugin and call of each failed one.
    `complex_outcomes`: the outcome of each step on the complex values (`apply_complex`, by
    `step_key`: None when applied, else the exception for its row). `kind`: the panel's plot type
    (a step whose operation isn't offered on it is left out, its row says why)."""

    def __init__(self, plugins: Callable[[], Any], where: str, on_call: Optional[Callable[[Optional[int]], None]] = None,
                 complex_outcomes: Optional[Dict[str, Optional[Exception]]] = None, kind: Optional[str] = None):
        self.get_plugins = plugins                  # asked for only when a plugin's step runs
        self.where, self.kind = where, kind
        self.on_call = on_call or (lambda call: None)
        self.failures: Dict[int, Dict[str, Any]] = {}      # id(step) -> {plugin, call}
        self.complex_outcomes = complex_outcomes if complex_outcomes is not None else {}

    def __call__(self, g: Any, step: Dict[str, Any]) -> Any:
        try:
            if plot_ops.is_complex_plugin_step(step):
                return self._complex_outcome(step)
            return self._run(g, step)
        except StepFailed as e:
            self.failures[id(step)] = {"plugin": e.plugin, "call": e.call}
            raise

    def _complex_outcome(self, step: Dict[str, Any]) -> None:
        """A step on the complex values was applied before the grid was made: its outcome."""
        key = step_key(step)
        if key not in self.complex_outcomes:
            raise plot_ops.OpError("not applied (an operation above can't apply)")
        e = self.complex_outcomes[key]
        if e is not None:
            raise e
        return None

    def _contribution(self, step: Dict[str, Any]) -> Tuple[Any, Any, Dict[str, Any], Optional[int]]:
        """(found, its operation, the parameters checked, the seed) of a plugin's step; StepSkipped
        when its plugin is off or missing, OpError when the step can't be run as it is."""
        self.plugins = self.get_plugins()
        name = step["op"].partition(":")[2]
        try:
            found = self.plugins.get_on(step["plugin"]) if self.plugins is not None else None
        except _refused() as e:
            raise plot_ops.StepSkipped(f"not run: {e}") from None
        if found is None:
            raise plot_ops.StepSkipped(f"not run: {step['plugin']} isn't available here")
        try:
            c = found.manifest.contribution("operations", name)
        except KeyError:
            raise plot_ops.StepSkipped(f"not run: {_who(found)} has no operation {name!r} (the step was made with "
                                       f"version {step['version']})") from None
        if self.kind is not None and self.kind not in c.offered_on:   # as its manifest says (review 30e #16)
            from .operations import KIND_TITLES

            offered = ", ".join(KIND_TITLES.get(k, k) for k in c.offered_on) or "no plot type"
            raise plot_ops.StepSkipped(f"not run: {c.title} ({found.name}) is offered on {offered}, not on "
                                       f"{KIND_TITLES.get(self.kind, self.kind)}")
        if (c.input == "complex") != plot_ops.is_complex_plugin_step(step):
            now = "the complex values as stored" if c.input == "complex" else "the values as shown"
            raise plot_ops.OpError(f"{c.title} ({found.name}) works on {now} in this version: remove the step and "
                                   f"add it again")
        try:
            params = self.plugins.parameters(found, c, step.get("params") or {})
        except _refused() as e:
            raise plot_ops.OpError(str(e)) from None
        seed = None
        if c.random:                                 # its random numbers: from the step's seed, the same each time
            seed = step.get("seed")
            if seed is None:
                raise plot_ops.OpError(f"{c.title} ({found.name}) makes random numbers, and this step has no seed to "
                                       f"make the same ones again: remove the step and add it again")
        return found, c, params, seed

    def _call(self, found: Any, name: str, args: Dict[str, Any], seed: Optional[int]) -> Any:
        hosting = _plugin_failure()
        call = self.plugins.host.new_call_id()
        self.on_call(call)
        try:
            return self.plugins.host.call(found.id, f"operations/{name}", args, {}, call_id=call, where=self.where,
                                          seed=seed)
        except hosting.PluginStopped:
            raise                                    # a newer picture asked for: this one is dropped
        except hosting.PluginFailure as e:
            raise StepFailed(str(e), found.id, e.call_id) from None
        finally:
            self.on_call(None)

    def apply_complex(self, d: Any, spec: Dict[str, Any], step: Dict[str, Any]) -> Any:
        """A copy of dataset `d` whose plotted complex values have the plugin's step on the complex
        values applied (as LBD's own complex operations are, `operations.complex_data`): each line
        along the horizontal axis goes to the plugin as a trace of a Grid; it returns them changed
        (as many, the same x). StepSkipped for a real value or a plugin that is off; OpError (or
        StepFailed) for its row otherwise."""
        from lbd.plugins import api

        found, c, params, seed = self._contribution(step)
        along = spec.get("along", spec["x"])
        out = copy.copy(d)
        out.values = dict(d.values)
        changed = False
        for name in spec["values"]:
            v = d.values[name]
            if v.data is None or not np.iscomplexobj(v.data):
                continue
            if hasattr(v.data, "_source"):           # read by part: the whole value isn't held in memory
                raise plot_ops.OpError(f"{c.title} ({found.name}) works on all the complex values at once, and this "
                                       f"file is too large to hold them: it is shown by parts")
            if along not in v.axes:
                raise plot_ops.OpError(f"'{name}' doesn't run along '{along}', the horizontal axis")
            ax = v.axes.index(along)
            z = np.moveaxis(np.asarray(v.data, dtype=complex), ax, -1)
            lines = np.ascontiguousarray(z.reshape(-1, z.shape[-1]))
            axis = d.axes[along]
            f = np.asarray(axis.data, dtype=float)
            grid = api.Grid(a=lines, x=f, value=api.Quantity(v.label or name, v.unit or ""),
                            xq=api.Quantity(axis.label or along, axis.unit or ""), kind=spec.get("kind", "curve"))
            result = self._call(found, c.name, {"grid": grid, **params}, seed)
            back = result.value
            problem = None
            if not isinstance(back, api.Grid):
                problem = f"returned {type(back).__name__}, not a Grid"
            elif back.a.shape != lines.shape or back.a.dtype.kind not in "biufc":
                problem = (f"returned {back.a.shape} {back.a.dtype} for {lines.shape} complex numbers; an operation on "
                           f"the complex values returns them changed, as many")
            elif not np.array_equal(np.asarray(back.x, dtype=float), f):
                problem = "returned another horizontal axis; an operation on the complex values keeps it"
            if problem:
                text = f"{_who(found)} ({c.title}) {problem}: a problem in the plugin"
                self._log(found, result.call_id, text)
                raise StepFailed(text, found.id, result.call_id)
            new = np.moveaxis(np.asarray(back.a, dtype=complex).reshape(z.shape), -1, ax)
            out.values[name] = replace(v, data=new)
            changed = True
        if not changed:
            raise plot_ops.StepSkipped("on complex values only: this value is real")
        return out

    def _run(self, g: Any, step: Dict[str, Any]) -> Any:
        found, c, params, seed = self._contribution(step)
        name = c.name
        along = step.get("along", "x")
        if along not in c.along:
            raise plot_ops.OpError(f"{c.title} ({found.name}) runs {' or '.join(c.along)}, not {along}")
        grid = to_plugin_grid(g, along)
        result = self._call(found, name, {"grid": grid, **params}, seed)
        out = result.value
        problem = _grid_problem(out, grid, c.title)
        if problem:
            text = f"{_who(found)} ({c.title}) {problem}: a problem in the plugin"
            self._log(found, result.call_id, text)
            raise StepFailed(text, found.id, result.call_id)
        return _from_plugin_grid(g, out, along, grid)

    def _log(self, found: Any, call: int, text: str) -> None:
        try:
            self.plugins.logs.lbd_line(found.id, found.version, call, "Error", f"LBD refused its answer: {text}")
        except Exception:                            # noqa: BLE001 - a log that fails mustn't hide the answer
            pass


def _grid_problem(out: Any, given: Any, title: str) -> Optional[str]:
    """What is wrong with an operation's answer (None: it can be shown)."""
    from lbd.plugins import api

    if not isinstance(out, api.Grid):
        return f"returned {type(out).__name__}, not a Grid"
    n = given.a.shape[0]
    if out.a.shape[0] not in (n, 1):
        return f"returned {out.a.shape[0]} traces for {n}"
    if out.a.dtype.kind not in "biuf":
        return f"returned {'complex numbers' if out.a.dtype.kind == 'c' else out.a.dtype} for numbers as shown"
    if not all(isinstance(x, str) for x in out.labels):
        return "returned labels that aren't text"
    if out.t is not None and out.a.shape[0] == n and np.shape(out.t) != (n,):
        return "returned a traces' coordinate of the wrong length"
    return None


def _from_plugin_grid(g: Any, out: Any, along: str, given: Any) -> Any:
    """The plugin's answer as LBD's grid again (turned back for "across traces")."""
    Q = plot_ops.Quantity
    a = np.asarray(out.a, dtype=float)
    value = Q(out.value.label, out.value.unit)
    same_x = out.a.shape == given.a.shape and np.array_equal(np.asarray(out.x, dtype=float), np.asarray(given.x, dtype=float))
    if along == "traces":
        if out.a.shape[0] == 1 and given.a.shape[0] > 1:                 # one row along the traces: one curve
            return replace(g, a=a, x=np.asarray(out.x, dtype=float), t=None, tq=None, kind="curve",
                           value=value, one_to_one=False, labels=list(out.labels) or None,
                           xq=Q(out.xq.label, out.xq.unit))
        t = g.t if same_x else np.asarray(out.x, dtype=float)
        tq = g.tq if same_x else Q(out.xq.label, out.xq.unit)
        return replace(g, a=a.T, t=t, tq=tq, value=value, one_to_one=g.one_to_one and same_x)
    if out.a.shape[0] == 1 and g.a.shape[0] > 1:                          # a reduction: one curve
        return replace(g, a=a, x=g.x if same_x else np.asarray(out.x, dtype=float), t=None, tq=None, kind="curve",
                       value=value, one_to_one=False, labels=list(out.labels) or None,
                       xq=g.xq if same_x else Q(out.xq.label, out.xq.unit))
    x = g.x if same_x else np.asarray(out.x, dtype=float)
    xq = g.xq if same_x else Q(out.xq.label, out.xq.unit)
    labels = list(out.labels) if out.labels else g.labels
    return replace(g, a=a, x=x, xq=xq, value=value, labels=labels, one_to_one=g.one_to_one and same_x)


# ---- value forms --------------------------------------------------------------------------------

_FORMS_LOCK = threading.Lock()
_FORMS: Dict[str, Tuple[str, str, int]] = {}     # "<id>:<name>" -> (plugin id, version, id of the Plugins) registered here


# The file a value form's numbers are for (its call's `where`, in the plugin's log): set by the
# request that draws (server.py, the Explore routes); each request has its own.
WHERE: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("lbd_value_form_where", default=None)


def _form_numbers(plugins: Any, plugin_id: str, name: str, title: str) -> Callable[[np.ndarray, int], np.ndarray]:
    def numbers(z: np.ndarray, axis: int) -> np.ndarray:
        hosting = _plugin_failure()
        z = np.asarray(z)
        try:
            found = plugins.get_on(plugin_id)
        except _refused() as e:
            raise ExploreError(f"the value form “{title}” isn't available: {e}. Choose another form "
                               f"in Complex values.") from None
        result = plugins.host.call(plugin_id, f"value_forms/{name}", {"z": z, "axis": int(axis)}, {}, where=WHERE.get())
        out = result.value
        if not isinstance(out, np.ndarray) or out.shape != z.shape or out.dtype.kind not in "biuf":
            what = (f"an array of shape {out.shape} ({out.dtype})" if isinstance(out, np.ndarray)
                    else type(out).__name__)
            text = (f"{_who(found)} ({title}) returned {what} for {z.shape} complex numbers; it should return real "
                    f"numbers of the same shape: a problem in the plugin")
            raise hosting.PluginFailure(text, plugin=found.id, name=found.name, version=found.version, title=title,
                                        kind="result", call_id=result.call_id)
        return np.asarray(out, dtype=float)
    return numbers


def _template(text: str, key: str, value: str) -> str:
    return text.replace("{" + key + "}", value)


def sync_value_forms(plugins: Any) -> None:
    """The value forms of the plugins that are on, registered in lbd.plot's registry; those of
    plugins turned off (or of another version) taken away."""
    want: Dict[str, Tuple[Any, Any]] = {}
    for found in plugins_on(plugins):
        for c in found.manifest.contributions.value_forms:
            want[f"{found.id}:{c.name}"] = (found, c)
    with _FORMS_LOCK:
        for name in list(_FORMS):
            # another plugin version, or another viewer's plugins (a viewer started again in this process)
            if name not in want or _FORMS[name] != (want[name][0].id, want[name][0].version, id(plugins)):
                value_forms.FORMS.pop(name, None)
                _FORMS.pop(name)
        for name, (found, c) in want.items():
            if name in _FORMS or name in value_forms.FORMS:
                continue
            value_forms.register(value_forms.ValueForm(
                name, c.title, _form_numbers(plugins, found.id, c.name, c.title),
                label=lambda text, t=c.label: _template(t, "label", text),
                unit=lambda unit, t=c.unit: _template(t, "unit", unit),
                along=c.along, kinds=tuple(k for k in c.offered_on if k in EXPLORE_KINDS)))
            _FORMS[name] = (found.id, found.version, id(plugins))


def form_plugins(listed: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """`value_forms.listed()` with each plugin's form marked with its plugin (id, version): the page
    lists those in Explore only."""
    with _FORMS_LOCK:
        known = dict(_FORMS)
    return [{**f, "plugin": {"id": known[f["name"]][0], "version": known[f["name"]][1]}} if f["name"] in known else f
            for f in listed]


def checked_spec(plugins: Any, spec: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """An Explore spec whose complex form is a plugin's that isn't available: shown as the
    magnitude, with a note saying why (the form stays remembered for when the plugin is on)."""
    mode = (spec or {}).get("complex")
    if not isinstance(mode, str) or ":" not in mode:
        return spec, []
    sync_value_forms(plugins)
    if mode in value_forms.FORMS:
        return spec, []
    pid = mode.partition(":")[0]
    try:
        found = plugins.get_on(pid) if plugins is not None and plugins.enabled else None
        why = f"{_who(found)} has no value form {mode.partition(':')[2]!r}" if found else "plugins are off here"
    except _refused() as e:
        why = str(e)
    return {**spec, "complex": "abs"}, [f"The value form {mode} isn't available ({why}): shown as the magnitude."]


# ---- analyses -----------------------------------------------------------------------------------


def analysis_of(plugins: Any, plugin_id: str, name: str) -> Tuple[Any, Any]:
    """(found, the analysis contribution); refused with words when off or unknown."""
    found = plugins.get_on(plugin_id)
    try:
        return found, found.manifest.contribution("analyses", name)
    except KeyError:
        raise _refused()(f"{_who(found)} has no analysis {name!r}", status=404) from None


def columns_of(c: Any, params: Dict[str, Any], units: Dict[str, str]) -> List[Dict[str, Any]]:
    """The results table's columns: each declared result (a template `center_{k}` with `count_from`
    made into `center_1`, `center_2` … from that parameter), its title and its unit (`unit`, or
    `unit_from` the data's: x, value, t, 1/x, x/value, value/x). None with `results =
    "from_function"`: the run's first answer names them (`_take`)."""
    out = []
    if c.results_from_function:
        return out
    for r in c.results:
        unit = r.unit if r.unit is not None else _unit_from(r.unit_from, units)
        if r.count_from:
            n = params.get(r.count_from)
            if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                raise ExploreError(f"{c.title}: the result {r.name} is counted by the parameter {r.count_from}, "
                                   f"which isn't a whole number here ({n!r})")
            for k in range(1, n + 1):
                out.append({"name": r.name.replace("{k}", str(k)), "title": r.title.replace("{k}", str(k)), "unit": unit})
        else:
            out.append({"name": r.name, "title": r.title, "unit": unit})
    return out


def _unit_from(how: Optional[str], units: Dict[str, str]) -> str:
    if not how:
        return ""
    if how in ("x", "value", "t"):
        return units.get(how, "")
    a, _, b = how.partition("/")
    top, bottom = (units.get(a, "") if a != "1" else "1"), units.get(b, "")
    if not bottom:
        return "" if top == "1" else top
    return f"{top}/{bottom}"


@dataclass
class Row:
    """One row of an analysis's results: a trace (or all of them)."""
    index: int                                   # the trace's place in the grid (-1: all traces)
    at: str                                      # the trace's coordinate as shown, or its label
    numbers: Dict[str, List[Optional[float]]] = field(default_factory=dict)   # name -> [value, error]
    points: Optional[int] = None                 # the points it was given (after cropping)
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    call: Optional[int] = None
    curves: List[Dict[str, Any]] = field(default_factory=list)   # {x, y, label}: stored units (y complex: as given)
    marks: List[Dict[str, Any]] = field(default_factory=list)    # {x, y, label}
    t: Optional[float] = None                    # the trace's coordinate (a map's row: where its marks go)
    seed: Optional[int] = None                   # `random = true`: this row's seed (`row_seed`)
    # plan 35 §9: its declared values on the grid's points (per trace: (points,); else (traces, points))
    values: Dict[str, np.ndarray] = field(default_factory=dict)
    slab: Optional[Dict[str, int]] = None        # a run over every slider position: this row's positions
    here: bool = True                            # at the panel's slider positions when it was run (drawn, listed)
    fixed: List[str] = field(default_factory=list)             # results the analysis was given, not worked out
    summary: List[Dict[str, Any]] = field(default_factory=list)   # {name, value, error, unit, fixed}: below the table
    doubts: List[str] = field(default_factory=list)            # why the answer should be looked at (plan 36)

    def page(self, form: Optional[str], colors: List[str]) -> Dict[str, Any]:
        out = {"index": self.index, "color": colors[self.index] if 0 <= self.index < len(colors) else None, "at": self.at, "t": self.t, "numbers": self.numbers, "points": self.points,
               "error": self.error, "warnings": self.warnings, "notes": self.notes, "call": self.call,
               "marks": self.marks if self.here else [],
               "curves": [_drawn_curve(c, form) for c in self.curves] if self.here else [], "here": self.here,
               "fixed": self.fixed, "summary": self.summary}
        return out


def _drawn_curve(c: Dict[str, Any], form: Optional[str]) -> Dict[str, Any]:
    y = np.asarray(c["y"])
    if np.iscomplexobj(y):                       # 05-A6: in the panel's complex form
        y = value_forms.apply(y, "", "", form or "abs")[0] if (form or "abs") in value_forms.FORMS else np.abs(y)
    return {"x": _floats(c["x"]), "y": _floats(y), "label": c.get("label", "")}


def _floats(a: Any) -> List[Optional[float]]:
    return [None if not math.isfinite(v) else float(v) for v in np.asarray(a, dtype=float).ravel()]


@dataclass
class Run:
    """An analysis running (or done) on an Explore session's data."""
    id: int
    plugin: str
    plugin_name: str
    version: str
    name: str
    title: str
    params: Dict[str, Any]
    along: str
    columns: List[Dict[str, Any]]
    total: int
    form: Optional[str]
    source: Dict[str, Any]                       # what Save as .lbd needs: the data, axes, steps
    rows: List[Row] = field(default_factory=list)
    state: str = "running"                       # running, done, stopped, failed
    error: Optional[str] = None
    error_call: Optional[int] = None
    seed: Optional[int] = None                   # `random = true`: the run's seed (each row's: `row_seed`)
    call: Optional[int] = None                   # the call running now
    stop: threading.Event = field(default_factory=threading.Event)
    started: float = field(default_factory=time.monotonic)
    seconds: float = 0.0
    over: str = "shown"                          # "shown": the panel's slider positions; "all": every one
    positions: int = 1                           # slider positions run over
    values: List[Dict[str, Any]] = field(default_factory=list)   # its declared values: name, title, unit, over_data
    made: Dict[str, Any] = field(default_factory=dict)          # plan 35 §9: on the file's axes (computed_values)
    made_note: Optional[str] = None              # why they couldn't be placed on the file's axes
    keep: Optional[str] = None                   # why Keep in file isn't offered (None: it is)
    ended: bool = True                           # False while its thread works (its results are placed last)
    named: bool = False                          # results = "from_function": the first answer names the columns
    named_taken: bool = False                    # … and that answer has been taken
    about: Dict[str, str] = field(default_factory=dict)         # what made the numbers, in its words (plan 36)

    def page(self, since: int = 0) -> Dict[str, Any]:
        """The rows from `since` on (at most ROWS_SENT_MAX). The state is read before the rows: a
        row added meanwhile comes with the next page, asked for while the state is "running";
        the page asks on until it has `done` rows (review 30e #10)."""
        state = self.state if self.ended else "running"     # done once its results are placed too
        done = len(self.rows)
        rows = self.rows[since:min(done, since + ROWS_SENT_MAX)]
        return {"run": self.id, "plugin": self.plugin, "version": self.version, "name": self.name, "title": self.title,
                "state": state, "error": self.error, "error_call": self.error_call, "done": done,
                "total": self.total, "columns": self.columns, "since": since, "rows": [r.page(self.form, self.source["colors"]) for r in rows],
                "kind": self.source["kind"], "along": self.along, "seconds": round(self.seconds, 3),
                "over": self.over, "positions": self.positions, "values": self.values,
                "made": [{"name": n, "title": v.label, "unit": v.unit, "axes": list(v.axes)} for n, v in self.made.items()],
                "made_note": self.made_note, "keep": self.keep, "named": self.named,
                **({"seed": self.seed} if self.seed is not None else {})}


_RUN_IDS = itertools.count(1)


def row_seed(seed: int, index: int) -> int:
    """The seed of a run's row: the trace at `index` (its place in the grid analysed) of a run with
    the seed `seed` gets its own random numbers, independent of the other rows' (review 30e #14):
    numpy's `SeedSequence([seed, index])`, as a whole number below 2^53. A run over all traces at
    once (`index` -1) uses `seed` itself."""
    if index < 0:
        return seed
    return int(np.random.SeedSequence([seed, index]).generate_state(1, np.uint64)[0] >> np.uint64(11))


def _at_texts(g: Any) -> List[str]:
    """Each trace's coordinate as shown (with its unit's prefix), else its label, else its number."""
    n = g.a.shape[0]
    if g.t is not None and g.tq is not None and np.shape(g.t) == (n,):
        t = np.asarray(g.t, dtype=float)
        f, unit = 1.0, g.tq.unit
        if unit:
            from lbd.plot.units import prefix_scale

            f, unit = prefix_scale(t, unit, warn=False)
        return [f"{g.tq.label} = {v * f:.6g}{(' ' + unit) if unit else ''}" for v in t]
    if g.labels and len(g.labels) == n:
        return [str(x) for x in g.labels]
    return [f"trace {k + 1}" for k in range(n)]


def _complex_grid(s: Any, chosen: Optional[set]) -> Any:
    """The complex numbers the panel shows, as stored (after the complex operations), as a grid."""
    z, x = plot_ops.traces_of(getattr(s, "complex_data", None) or s.data, s.spec, s.base_kind)
    base = s.grid_shown_base(chosen)
    if z.shape != base.a.shape:
        raise ExploreError("the complex numbers as stored don't line up with the traces shown here (several values "
                           "in one plot?); show one value to analyse its complex numbers")
    a = np.where(np.isnan(base.a), np.nan + 0j, z)       # traces left out stay empty
    return replace(base, a=a, x=x)


def _crop(grid: Any, c: Any, params: Dict[str, Any]) -> Any:
    """The grid cut to each range parameter with `x-lbd-crop` (05-A4): lbd.plugins.calling's rule,
    which lbd.plugins.testing applies too."""
    from lbd.plugins.calling import crop

    return crop(grid, c, params)


def own_x(g: Any, k: int) -> Any:
    """Curve `k` of curves each with an x of its own (a value as x), as a grid of that curve alone."""
    return replace(g, a=g.a[k:k + 1], x=np.asarray(g.x[k], dtype=float), t=None if g.t is None else np.asarray(g.t)[k:k + 1],
                   labels=[g.labels[k]] if g.labels and len(g.labels) == g.a.shape[0] else None, ragged=False)


def described(plugins: Any, found: Any, c: Any, params: Dict[str, Any], where: str = "") -> Tuple[Any, Any]:
    """An analysis as the settings chosen make it (plan 42): (the contribution with the input its `describe` says,
    what it answered, a `Described`). What doesn't fit the fields it names is refused."""
    from lbd.plugins.api import Described
    from lbd.plugins.calling import described_problem, described_values_problem

    if getattr(c, "describe", None) is None:
        return c, Described()
    result = plugins.host.call(found.id, f"analyses/{c.name}", dict(params), {}, run="describe", where=where)
    problem = described_problem(result.value, c)
    if problem:
        raise ExploreError(f"{_who(found)} ({c.title}) {problem}: a problem in the plugin")
    problem = described_values_problem(result.value, c, params)
    if problem:
        raise ExploreError(f"{c.title} wasn't run: {problem}.")
    return c.model_copy(update={"input": result.value.input}), result.value


def place_at(axes: Dict[str, Any], at: Dict[str, int]) -> Dict[str, float]:
    """Where data are on axes of numbers: {axis: its number at the place `at`}, for a plugin (`Grid.at`)."""
    out = {}
    for a, i in at.items():
        data = np.asarray(axes[a]) if a in axes else None
        if data is not None and data.ndim == 1 and data.dtype.kind in "biuf" and 0 <= int(i) < len(data):
            out[a] = float(data[int(i)])
    return out


def _place_of(run: Run, row: Row) -> Dict[str, float]:
    """Where a row is on the value's other axes."""
    src = run.source
    at = {**src["index"], **(row.slab or {})}
    if row.index >= 0 and src["t_name"]:
        at[src["t_name"]] = row.index
    return place_at(src["axes_data"], {a: i for a, i in at.items() if a in src["value_axes"] and a != src["x_name"]
                                       and (row.index >= 0 or a != src["t_name"])})


def start_analysis(s: Any, plugins: Any, plugin_id: str, name: str, params: Dict[str, Any],
                   along: Optional[str] = None, trace: Optional[int] = None, seed: Optional[int] = None,
                   over: str = "shown", on_end: Optional[Callable[[Run], None]] = None,
                   check: Optional[Callable[[Dict[str, Any]], None]] = None) -> Run:
    """Start analysis `name` of `plugin_id` on what session `s` shows, in a thread of its own; its
    rows come as they are done (`Run.page`). `trace`: cursor 1's trace (for `traces = "cursor1"`).
    `seed`: for an analysis that makes random numbers (`random = true`), the seed to make them with
    (None: LBD chooses one); every row's call gets it, and the run keeps it (its page, Save as .lbd).
    `over`: "shown" (the panel's slider positions) or "all" (every slider position, plan 35 §9:
    the same traces at each, so its results are over every swept axis), or "one": `trace` alone (an
    analysis in a tab, analysis_tab.py). `on_end(run)` is called when its rows are done; `check(source)`
    before anything runs, to refuse what could only be refused afterwards."""
    from lbd.plugins import api

    from .plugin_host import check_seed, new_seed

    found, c = analysis_of(plugins, plugin_id, name)
    params = plugins.parameters(found, c, params)
    c, needs = described(plugins, found, c, params, str(s.user_file()))
    if not c.random and seed is not None:
        raise ExploreError(f"{c.title} ({found.name}) makes no random numbers, so it takes no seed")
    if c.random:
        try:
            seed = new_seed() if seed is None else check_seed(seed)
        except Exception as e:                       # noqa: BLE001 - a seed that isn't one: said
            raise ExploreError(str(e)) from None
    along = along or c.along[0]
    if along not in c.along:
        raise ExploreError(f"{c.title} runs {' or '.join(c.along)}, not {along}")
    if over not in ("shown", "all", "one"):
        raise ExploreError(f"an analysis runs over the slider positions shown, all of them or one curve, not {over!r}")
    with s.lock:
        kind = s.view.name
        if kind not in EXPLORE_KINDS or kind not in c.offered_on:
            offered = ", ".join(c.offered_on)
            raise ExploreError(f"{c.title} ({found.name}) is offered on {offered}; this panel shows {kind}")
        chosen = s.chosen_traces()
        complex_value = any(np.dtype(s.data.values[n].dtype).kind == "c" for n in s.spec["values"])
        form = s.spec.get("complex") if complex_value else None
        if c.input == "complex":
            if not complex_value:
                raise ExploreError(f"{c.title} ({found.name}) works on complex values; this value is real")
            if c.accepts and form not in c.accepts:
                names = dict((f["name"], f["title"]) for f in value_forms.listed())
                raise ExploreError(f"{c.title} ({found.name}) works on {', '.join(names.get(a, a) for a in c.accepts)}, "
                                   f"not on {names.get(form, form)}: choose one of those in Complex values")
            g = _complex_grid(s, chosen)
        else:
            if c.accepts and complex_value and form not in c.accepts:
                names = dict((f["name"], f["title"]) for f in value_forms.listed())
                raise ExploreError(f"{c.title} ({found.name}) works on {', '.join(names.get(a, a) for a in c.accepts)}, "
                                   f"not on {names.get(form, form)}: choose one of those in Complex values")
            g = s.grid_shown(chosen)
        source = {"kind": kind, "path": str(s.path), "file": s.path.name, "id": s.data.id, "title": s.data.title,
                  "meta": dict(s.data.meta or {}), "spec": dict(s.spec), "steps": s.steps_complex() if c.tab and c.input == "complex" else s.steps_shown(),
                  "takes_at": needs.at,
                  "x_value": s.spec.get("x") if s.spec.get("x") in s.header.values else None,    # drawn against a value
                  "x_name": s.axis_names(c.input == "complex")[0], "t_name": s.axis_names(c.input == "complex")[1], "value": s.spec["values"][0],
                  "colors": s.trace_colors(), "index": dict(s.spec.get("index") or {}),
                  "values_shown": list(s.spec["values"]), "settings": copy.deepcopy(s.settings or {}),
                  "asked": dict(s.asked), "value_axes": list(s.data.values[s.spec["values"][0]].axes),
                  "fixed": {n: len(a.data) for n, a in s.header.axes.items()
                            if a.group is None and getattr(a, "point_of", None) is None},
                  "axes_data": {n: np.asarray(a.data) for n, a in s.header.axes.items() if a.group is None},
                  "axis_units": {n: a.unit for n, a in s.header.axes.items()},
                  "axis_labels": {n: a.label or n for n, a in s.header.axes.items()}}
        sliders = [a for a in source["index"] if a in source["value_axes"]]
        positions = 1
        for a in sliders:
            positions *= len(s.header.axes[a].data)
        if over == "all" and not sliders:
            over = "shown"                           # no slider: the positions shown are all of them
    if along == "traces":
        if g.ragged or g.t is None or g.a.shape[0] < 2:
            raise ExploreError(f"{c.title} along the traces needs several traces sharing one horizontal axis")
        g = replace(g, a=g.a.T, x=g.t, t=g.x, xq=g.tq, tq=g.xq, labels=None)
        source["x_name"], source["t_name"] = source["t_name"], source["x_name"]
        source["colors"] = []
    if g.ragged and over == "one" and trace is not None and 0 <= trace < g.a.shape[0]:
        g, trace = own_x(g, trace), 0                # one curve against a value: its own x is all it needs
    if g.ragged:
        raise ExploreError(f"{c.title} needs one shared horizontal axis (not a value as x)")
    shown = [k for k in range(g.a.shape[0]) if np.isfinite(g.a[k]).any()]     # traces left out are empty
    if c.traces == "cursor1":
        if trace is None or not 0 <= trace < g.a.shape[0]:
            raise ExploreError(f"{c.title} works on the trace under cursor 1: place cursor 1 on a trace first")
        shown = [trace]
    if over == "one":
        if trace is None or not 0 <= trace < g.a.shape[0]:
            raise ExploreError("choose a curve first (put cursor 1 on it)")
        shown = [k for k in shown if k == trace]
        if not shown:
            raise ExploreError("the curve chosen has no value")
    if not shown:
        raise ExploreError("no trace shown has a value")
    if c.max_traces is not None and c.per_trace is False and len(shown) > c.max_traces:
        raise ExploreError(f"{c.title} takes at most {c.max_traces} traces; {len(shown)} are shown: choose fewer")
    units = {"x": g.xq.unit if g.xq else "", "value": g.value.unit if g.value else "", "t": g.tq.unit if g.tq else ""}
    columns = columns_of(c, params, units)
    per = len(shown) if c.per_trace else 1
    if over == "all":
        if positions > POSITIONS_MAX:
            raise ExploreError(f"{c.title} over every slider position would run at {positions:,} positions; at most "
                               f"{POSITIONS_MAX:,}: run it at the positions shown, or save a part of the data first")
        if positions * per > ROWS_MAX:
            raise ExploreError(f"{c.title} over every slider position would make {positions * per:,} rows; at most "
                               f"{ROWS_MAX:,}: choose fewer traces, or run it at the positions shown")
    else:
        positions = 1
    source.update(grid=g, shown=shown, units=units, input=c.input, per_trace=c.per_trace, kind_label=kind,
                  sliders=sliders if over == "all" else [], contribution=c)
    if check is not None:
        check(source)
    declared = [{"name": v.name, "title": v.title, "unit": v.unit if v.unit is not None else _unit_from(v.unit_from, units),
                 "over_data": v.over_data} for v in c.values]
    run = Run(id=next(_RUN_IDS), plugin=found.id, plugin_name=found.name, version=found.version, name=name,
              title=c.title, params=params, along=along, columns=columns,
              total=per * positions, form=form, source=source, seed=seed, over=over, positions=positions,
              values=declared, named=c.results_from_function,
              keep=None if found.manifest.declares.extra.writes else
              f"{found.name} doesn't ask LBD to keep its results in data files (its manifest: extra = {{ writes = false }})")
    run.ended = False
    if getattr(s, "read_only", None) is not None and run.keep is None:
        run.keep = "this file is read by a plugin's reader: convert it to .lbd to keep results in it"
    _keep(s, run)
    threading.Thread(target=_work, args=(run, s, plugins, found, c, g, shown, api, on_end), name=f"analysis-{run.id}",
                     daemon=True).start()
    return run


def _turned(g: Any, along: str) -> Any:
    """The grid as the analysis works on it: across the traces, turned (its x the traces')."""
    if along != "traces":
        return g
    return replace(g, a=g.a.T, x=g.t, t=g.x, xq=g.tq, tq=g.xq, labels=None)


def _slabs(run: Run, s: Any, c: Any, g: Any) -> Any:
    """(slider positions or None, the grid there): the panel's grid alone, or (a run over every
    slider position) the grid at each, made by a private session of the same file with the panel's
    settings (its operations, chosen traces, complex form)."""
    src = run.source
    if run.over != "all":
        yield None, g
        return
    from .explore import ExploreSession

    sliders = src["sliders"]
    lengths = [len(src["axes_data"][a]) for a in sliders]
    w = ExploreSession(s.path, s.version, {**src["asked"], "index": dict(src["index"])}, s.base_style, 120, 120, 1.0,
                       saved_view=s.saved_view, view_keys=s.view_keys, looks=s.looks, point_px=s.point_px)
    w.plugins = getattr(s, "plugins", None)
    try:
        for combo in itertools.product(*(range(n) for n in lengths)):
            if run.stop.is_set():
                return
            slab = dict(zip(sliders, combo))
            with w.lock:
                w.set_spec({**src["asked"], "index": {**src["index"], **slab}})
                w.apply(copy.deepcopy(src["settings"]))
                chosen = w.chosen_traces()
                here = _complex_grid(w, chosen) if c.input == "complex" else w.grid_shown(chosen)
            yield slab, _turned(here, run.along)
    finally:
        w.close()


def _slab_text(run: Run, slab: Optional[Dict[str, int]]) -> str:
    """Where a row of a run over every slider position is: "B = 3 mT, …" (prefixed units)."""
    if not slab:
        return ""
    from lbd.plot.units import prefix_scale

    parts = []
    for a, i in slab.items():
        data = run.source["axes_data"][a]
        v = float(data[i])
        unit = run.source.get("axis_units", {}).get(a, "")
        f, u = prefix_scale(np.asarray(data, dtype=float), unit, warn=False) if unit else (1.0, unit)
        parts.append(f"{a} = {v * f:.6g}{(' ' + u) if u else ''}")
    return ", ".join(parts)


def _keep(s: Any, run: Run) -> None:
    runs = getattr(s, "analysis_runs", None)
    if runs is None:
        runs = s.analysis_runs = {}
    runs[run.id] = run
    for old in sorted(runs)[:-RUNS_KEPT]:
        if runs[old].state != "running":
            runs.pop(old)


def run_of(s: Any, run_id: int) -> Run:
    run = (getattr(s, "analysis_runs", None) or {}).get(run_id)
    if run is None:
        raise ExploreError(f"the analysis {run_id} isn't known here (the page was reloaded, or it is long ago): "
                           "run it again")
    return run


def stop(plugins: Any, run: Run) -> None:
    """Stop a run: no new row starts; the call running now is stopped (the rows done stay)."""
    run.stop.set()
    call = run.call
    if call is not None:
        try:
            plugins.host.stop(call)
        except Exception:                            # noqa: BLE001 - ended meanwhile
            pass


def _todo(run: Run, s: Any, c: Any, g: Any, shown: List[int]) -> Any:
    """(row, the grid it is called with, where its points are in the grid's x) for each call."""
    for slab, here in _slabs(run, s, c, g):
        ats = _at_texts(here)
        where = _slab_text(run, slab)
        at_slab = slab is None or all(run.source["index"].get(a) == i for a, i in slab.items())
        if c.per_trace:
            for k in shown:
                at = f"{where}; {ats[k]}" if where else ats[k]
                row = Row(index=k, at=at, t=_t_of(here, k), slab=slab, here=at_slab,
                          seed=None if run.seed is None else row_seed(run.seed, k if slab is None else
                                                                      _slab_number(run, slab) * here.a.shape[0] + k))
                if k >= here.a.shape[0] or not np.isfinite(here.a[k]).any():
                    row.error = "no value here"
                    yield row, None, None
                    continue
                yield row, replace(here, a=here.a[k:k + 1], t=None if here.t is None else np.asarray(here.t)[k:k + 1],
                                   labels=[here.labels[k]] if here.labels and len(here.labels) == here.a.shape[0] else None), here
        else:
            text = f"{len(shown)} trace{'s' if len(shown) != 1 else ''}"
            row = Row(index=-1, at=f"{where}; {text}" if where else text, slab=slab, here=at_slab,
                      seed=None if run.seed is None else row_seed(run.seed, -1 if slab is None else _slab_number(run, slab)))
            yield row, here, here


def _slab_number(run: Run, slab: Dict[str, int]) -> int:
    """A slab's number among the run's (for its rows' seeds)."""
    n = 0
    for a in run.source["sliders"]:
        n = n * len(run.source["axes_data"][a]) + slab[a]
    return n


def _work(run: Run, s: Any, plugins: Any, found: Any, c: Any, g: Any, shown: List[int], api: Any,
          on_end: Optional[Callable[[Run], None]] = None) -> None:
    from lbd.plugins.calling import points_problem

    hosting = _plugin_failure()
    where = str(s.user_file())                     # the user's file, never LBD's copy of a foreign one
    try:
        for row, part, whole in _todo(run, s, c, g, shown):
            if run.stop.is_set():
                run.state = "stopped"
                return
            if part is None:
                run.rows.append(row)
                continue
            full = part
            part = _crop(part, c, run.params)
            row.points, problem = points_problem(c, part)     # too few or too many: not called
            if problem:
                row.error = problem
                run.rows.append(row)
                continue
            grid = replace(to_plugin_grid(part, "x", form=run.form), at=_place_of(run, row))
            call = plugins.host.new_call_id()
            run.call = call
            try:
                result = plugins.host.call(found.id, f"analyses/{run.name}", {"grid": grid, **run.params}, {},
                                           call_id=call, where=where, seed=row.seed)
            except hosting.PluginStopped as e:
                run.call = None
                if run.stop.is_set():
                    run.state = "stopped"
                    return
                row.error, row.call = str(e), e.call_id
                run.rows.append(row)
                continue
            except hosting.PluginFailure as e:
                run.call = None
                row.error, row.call = str(e), e.call_id
                if e.kind in ("crash", "load"):              # the plugin can't go on: the run ends here
                    run.rows.append(row)
                    run.state, run.error, run.error_call = "failed", str(e), e.call_id
                    return
                run.rows.append(row)
                continue
            run.call = None
            row.call, row.warnings = result.call_id, list(result.warnings)
            problem = _take(row, result.value, run, c, api, full, part)
            if problem:
                row.error = f"{_who(found)} ({c.title}) {problem}: a problem in the plugin"
                row.numbers, row.curves, row.marks, row.values, row.fixed, row.summary = {}, [], [], {}, [], []
                try:
                    plugins.logs.lbd_line(found.id, found.version, result.call_id, "Error",
                                          f"LBD refused its answer: {row.error}")
                except Exception:                    # noqa: BLE001 - a log that fails mustn't hide the answer
                    pass
            run.rows.append(row)
        run.state = "stopped" if run.stop.is_set() else "done"
    except Exception as e:                           # noqa: BLE001 - said on the page, never lost
        run.state, run.error = "failed", str(e) if isinstance(e, (ExploreError, _refused())) else f"{type(e).__name__}: {e}"
    finally:
        run.call = None
        try:
            if on_end is not None:                   # an analysis in a tab keeps its results itself
                on_end(run)
            else:
                _place(run, s)                       # plan 35 §9: its results on the file's axes
        except Exception as e:                       # noqa: BLE001 - said on the card, never lost
            run.made, run.made_note = {}, f"its results couldn't be placed on the file's axes ({e})"
        run.seconds = time.monotonic() - run.started
        run.ended = True


def _t_of(g: Any, k: int) -> Optional[float]:
    if k < 0 or g.t is None or np.shape(g.t) != (g.a.shape[0],):
        return None
    v = float(np.asarray(g.t, dtype=float)[k])
    return v if math.isfinite(v) else None


def _take(row: Row, value: Any, run: Run, c: Any, api: Any, full: Any = None, part: Any = None) -> Optional[str]:
    """Check an analysis's answer and put it into `row`; what is wrong, or None. `full`, `part`:
    the row's grid before and after cropping (its values are placed on `full`'s points)."""
    from lbd.plugins.calling import SUMMARY_MAX, kept_names_problem, named_numbers_problem, same_names_problem

    if not isinstance(value, api.Analysis):
        return f"returned {type(value).__name__}, not an Analysis"
    problem = _take_values(row, value, run, full, part)
    if problem:
        return problem
    first: List[Dict[str, Any]] = []             # results = "from_function": the columns its first answer names
    if run.named:
        problem = named_numbers_problem(value.numbers)
        if problem:
            return problem
        clash = sorted({n.name for n in value.numbers} & {v["name"] for v in run.values})
        if clash:
            return f"named results as its values: {', '.join(clash)} (each needs its own name)"
        if run.named_taken:
            problem = same_names_problem([(col["name"], col["unit"]) for col in run.columns], value.numbers)
            if problem:
                return problem
        else:
            first = [{"name": n.name, "title": n.title or n.name, "unit": n.unit, **({"on": n.on} if n.on else {}),
                      **({"derived": True} if n.derived else {})} for n in value.numbers]
    declared = {col["name"]: col for col in (run.columns or first)}
    for n in value.numbers:
        if not isinstance(n, api.Number):
            return f"returned {type(n).__name__} among its numbers"
        if n.name not in declared:
            return f"returned the number {n.name!r}, which it doesn't declare ({', '.join(declared) or 'none'})"
        if n.name in row.numbers:
            return f"returned the number {n.name!r} twice"
        if n.unit and n.unit != declared[n.name]["unit"]:
            return f"returned {n.name} in {n.unit!r}; it declares {declared[n.name]['unit'] or 'no unit'!r}"
        v, err = _number(n.value), _number(n.error) if n.error is not None else None
        if v is False or err is False:
            return f"returned a {n.name} that isn't a number"
        if v is None:
            row.notes.append(f"{n.name}: no number")
        row.numbers[n.name] = [v, err]
        if n.fixed is True:
            row.fixed.append(n.name)
    problem = named_numbers_problem(getattr(value, "summary", ()), "summary numbers", SUMMARY_MAX)
    if problem:
        return f"(its summary) {problem}"
    if getattr(c, "tab", None) is not None:
        problem = kept_names_problem(value)
        if problem:
            return problem
    for n in value.summary:
        v, err = _number(n.value), _number(n.error) if n.error is not None else None
        if v is False or err is False:
            return f"returned a summary number {n.name} that isn't a number"
        row.summary.append({"name": n.name, "title": n.title or n.name, "value": v, "error": err, "unit": n.unit, "fixed": n.fixed})
    complex_ok = run.source["input"] == "complex"
    total = 0
    for cv in value.curves:
        if not isinstance(cv, api.Curve):
            return f"returned {type(cv).__name__} among its curves"
        if np.iscomplexobj(cv.y) and not complex_ok:
            return "returned a complex curve; only an analysis with input = \"complex\" may"
        if np.iscomplexobj(cv.x) or cv.x.dtype.kind not in "biufc" or cv.y.dtype.kind not in "biufc":
            return "returned a curve that isn't numbers"
        total += cv.x.size
        if total > CURVE_POINTS_MAX:
            return f"returned curves of more than {CURVE_POINTS_MAX:,} points"
        row.curves.append({"x": np.asarray(cv.x, dtype=float), "y": np.asarray(cv.y), "label": str(cv.label)})
    if len(value.marks) > MARKS_MAX:
        return f"returned {len(value.marks)} marks; at most {MARKS_MAX}"
    for m in value.marks:
        if not isinstance(m, api.Mark):
            return f"returned {type(m).__name__} among its marks"
        x, y = (_number(m.x) if m.x is not None else None), (_number(m.y) if m.y is not None else None)
        if x is False or y is False:
            return "returned a mark that isn't at a number"
        row.marks.append({"x": x, "y": y, "label": str(m.label)})
    row.notes += [str(t) for t in value.notes][:20]
    row.doubts = [str(t) for t in value.doubts][:20]
    if not run.about:
        run.about = {str(k): str(v) for k, v in dict(value.about).items()}
    if run.named and not run.named_taken:
        run.columns, run.named_taken = first, True     # the table, from its first answer taken
    return None


def _take_values(row: Row, value: Any, run: Run, full: Any, part: Any) -> Optional[str]:
    """An answer's `values` (plan 35 §9): each declared, one number per point given; put on the
    row's points before cropping (NaN outside the range), and one with `over_data` among the curves
    drawn over the data."""
    from lbd.plugins.calling import crop_mask

    given = getattr(value, "values", None) or {}
    if not hasattr(given, "items"):
        return f"returned values as {type(given).__name__}, not a dict {{name: numbers}}"
    declared = {v["name"]: v for v in run.values}
    if not given:
        return None
    if full is None or part is None:
        return "returned values where LBD takes none"
    keep = crop_mask(np.asarray(full.x), _contribution_of(run), run.params)
    for name, numbers in given.items():
        if name not in declared:
            return f"returned the value {name!r}, which it doesn't declare ({', '.join(declared) or 'none'})"
        a = np.asarray(numbers)
        if a.dtype.kind not in "biufc" or (a.dtype.kind == "c" and run.source["input"] != "complex"):
            return f"returned the value {name} as {a.dtype}, not real numbers"
        want = part.a.shape[1:] if row.index >= 0 else part.a.shape
        if a.shape != tuple(want):
            return f"returned the value {name} of shape {a.shape}; one number per point given is {tuple(want)}"
        out = np.full((full.a.shape[1],) if row.index >= 0 else full.a.shape, np.nan + (0j if a.dtype.kind == "c" else 0.0))
        if keep is None:
            out[...] = a
        else:
            out[..., keep] = a
        row.values[name] = out
        if declared[name]["over_data"]:
            for y in (out[None, :] if out.ndim == 1 else out):
                row.curves.append({"x": np.asarray(full.x, dtype=float), "y": y, "label": declared[name]["title"]})
    return None


def _contribution_of(run: Run) -> Any:
    return run.source.get("contribution")


def _number(v: Any) -> Any:
    """A float (None for NaN), or False when it isn't a real number."""
    if isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating)):
        return False
    v = float(v)
    if math.isinf(v):
        return False
    return None if math.isnan(v) else v


# ---- its results on the file's axes (plan 35 §9) ---------------------------------------------------


def _placeable(src: Dict[str, Any]) -> Optional[str]:
    """Why a run's results (`src`: its source) can't be placed on the file's axes, or None when they can: the
    panel shows one value, on the file's own fixed axes, the analysed grid on them as stored."""
    g = src["grid"]
    x, t, fixed = src["x_name"], src["t_name"], src["fixed"]
    if len(src["values_shown"]) != 1:
        return "the panel shows several values"
    if any(a not in fixed for a in src["value_axes"]):
        return "the value's axes aren't all fixed axes of the file (an axis group, or a data point's dimensions)"
    if x is None or x not in src["value_axes"] or len(src["axes_data"][x]) != len(g.x)             or not np.array_equal(np.asarray(g.x, dtype=float), np.asarray(src["axes_data"][x], dtype=float)):
        return "its horizontal axis isn't the file's (an operation changed it, or a value is drawn against another)"
    if g.a.shape[0] > 1:
        if t is None or t not in src["value_axes"] or g.t is None or len(src["axes_data"][t]) != g.a.shape[0]                 or not np.array_equal(np.asarray(g.t, dtype=float), np.asarray(src["axes_data"][t], dtype=float)):
            return "its traces aren't along an axis of the file"
    return None


def _place(run: Run, s: Any) -> None:
    """The run's values and results on the file's axes (`run.made`, named `<plugin>/<name>`), held
    for Explore's panels (plugin_values.made) until a newer run of the analysis replaces them: each
    declared value over the value's axes, each result (and its error) over them without the
    horizontal axis (and without the traces' for a run over all traces at once). NaN where no row
    gave one. Else `run.made_note` says why they stay in the table."""
    from . import plugin_values

    src = run.source
    rows = [r for r in run.rows if not r.error]
    if not run.values and not run.columns:
        return
    why = _placeable(src)
    if why:
        run.made_note = f"Its results stay in the table: {why}."
        return
    if not rows:
        return
    axes, x, t = src["value_axes"], src["x_name"], src["t_name"]
    lengths = {a: src["fixed"][a] for a in axes}

    def at(row: Row, k: int, without: Tuple[str, ...]) -> Tuple[Any, ...]:
        out: List[Any] = []
        for a in axes:
            if a in without:
                continue
            if a == x:
                out.append(slice(None))
            elif a == t:
                out.append(k)
            else:
                out.append((row.slab or {}).get(a, src["index"].get(a, 0)))
        return tuple(out)

    made: Dict[str, Any] = {}
    for v in run.values:
        have = [r for r in rows if v["name"] in r.values]
        if not have:
            continue
        cplx = any(np.iscomplexobj(r.values[v["name"]]) for r in have)
        arr = np.full([lengths[a] for a in axes], np.nan + (0j if cplx else 0.0))
        for r in have:
            y = r.values[v["name"]]
            for k, line in ((r.index, y),) if r.index >= 0 else enumerate(y):
                arr[at(r, max(k, 0), ())] = line
        made[f"{run.plugin}/{v['name']}"] = lbd.Value(f"{run.plugin}/{v['name']}", arr, list(axes), unit=v["unit"],
                                                      label=v["title"], shape=arr.shape, dtype=str(arr.dtype))
    without = (x,) if run.source["per_trace"] else tuple(a for a in (x, t) if a)
    raxes = [a for a in axes if a not in without]
    for col in run.columns:
        val = np.full([lengths[a] for a in raxes], np.nan)
        err = np.full([lengths[a] for a in raxes], np.nan)
        any_err = False
        for r in rows:
            v, e = r.numbers.get(col["name"], [None, None])
            where = at(r, max(r.index, 0), without)
            if v is not None:
                val[where] = v
            if e is not None:
                err[where], any_err = e, True
        name = f"{run.plugin}/{col['name']}"
        made[name] = lbd.Value(name, val, list(raxes), unit=col["unit"], label=col["title"], shape=val.shape,
                               dtype=str(val.dtype))
        if any_err:
            ename = f"{name}_error"
            made[ename] = lbd.Value(ename, err, list(raxes), unit=col["unit"], label=f"{col['title']} error",
                                    shape=err.shape, dtype=str(err.dtype))
    run.made = made
    if made:
        plugin_values.made().put(s.path, run.plugin, run.name, made, s.version)


def keep_in_file(state: Any, s: Any, run: Run) -> Dict[str, Any]:
    """Ask to keep a run's results in the file (Keep in file): a proposal of the file's part for
    the plugin (plugin_results), each placed value a `DataValue`, written only after the user
    confirms (the page's usual dialog)."""
    from lbd.plugins.api import DataValue

    from . import plugin_results

    if run.state == "running" or not run.ended:
        raise ExploreError("the analysis is still running: wait for it, or Stop it, then keep its results")
    if run.keep:
        raise ExploreError(f"Keep in file isn't possible: {run.keep}")
    if not run.made:
        raise ExploreError(run.made_note or "the analysis has no results to keep")
    values = {n.split("/", 1)[1]: DataValue(v.data, list(v.axes), unit=v.unit, label=v.label) for n, v in run.made.items()}
    origin = {"kind": "analyses", "contribution": run.name, "parameters": run.params, "over": run.over,
              "steps": run.source["steps"], **({"seed": run.seed} if run.seed is not None else {})}
    n = sum(1 for r in run.rows if not r.error)
    text = f"{run.title}: {n} row{'s' if n != 1 else ''} of results, as values over the file's axes"
    return plugin_results.for_state(state).propose(state, run.plugin, s.user_file(), values, origin, text)


# ---- Copy and Save as .lbd ----------------------------------------------------------------------


def copy_text(run: Run) -> str:
    """The results as tab-separated text: the trace, each number and its error (stored units in the
    headings), the points, the error words."""
    head = ["trace"]
    for col in run.columns:
        unit = f" ({col['unit']})" if col["unit"] else ""
        head += [f"{col['title']}{unit}", f"{col['title']} error{unit}"]
    head += ["points", "problem"]
    lines = ["\t".join(head)]
    for r in run.rows:                           # (a run over every slider position: `at` says where)
        cells = [r.at]
        for col in run.columns:
            v, e = r.numbers.get(col["name"], [None, None])
            cells += ["" if v is None else repr(v), "" if e is None else repr(e)]
        cells += ["" if r.points is None else str(r.points), r.error or ""]
        lines.append("\t".join(cells))
    return "\n".join(lines) + "\n"


def suggest_path(s: Any, run: Run) -> Path:
    """A new file next to the measurement: "<file> – <analysis>.lbd" (a number added if taken)."""
    text = re.sub(r'[\\/:*?"<>|]', "-", run.title)
    base = f"{s.path.stem} – {text}"
    path = s.path.with_name(base + ".lbd")
    n = 2
    while path.exists():
        path = s.path.with_name(f"{base} ({n}).lbd")
        n += 1
    return path


def _name(text: str, taken: set) -> str:
    """A value or axis name for the new file: LBD's names, never one taken."""
    out = re.sub(r"[^A-Za-z0-9_]", "_", text).strip("_") or "x"
    if not out[0].isalpha():
        out = "v_" + out
    name, n = out, 2
    while name in taken:
        name, n = f"{out}_{n}", n + 1
    taken.add(name)
    return name


def results_dataset(run: Run) -> Tuple[Any, List[str]]:
    """The new file's contents (an `lbd.Dataset`) and notes on what couldn't be kept.

    - the traces' axis (the panel's: a series axis or a map's rows; for traces without a
      coordinate, `trace` with each trace's text as its elements; none for one trace) and the
      data's x axis, as the measurement has them;
    - `data`: the data analysed as shown (complex as stored, for `input = "complex"`);
    - each result along the traces (one number per row; NaN where a row failed) and its error as a
      value of its own, paired in `derived_from.errors` (never by name);
    - `curve`: each row's first curve when every row's has the same x (axis `curve_x`);
    - `/meta/derived_from`: where it came from (`lbd.plugins.derived`), with `steps`: what made the
      numbers analysed, then the analysis."""
    src, g = run.source, run.source["grid"]
    if run.over == "all":
        return _made_dataset(run)
    notes: List[str] = []
    rows = [r for r in run.rows]
    shown = run.source["shown"]
    # the results run along the rows: per trace, when there are several rows or the traces have a
    # coordinate; traces without one (several values in one plot: labels only) get an axis `trace`
    # whose elements are the rows' texts, so every row's numbers are kept (review 30e #3)
    traced = run.source["per_trace"] and (len(rows) > 1 or (len(rows) == 1 and g.t is not None))
    taken: set = set()
    d = lbd.Dataset(title=f"{src['title'] or Path(src['file']).stem} – {run.title}",
                    description=f"{run.title} ({run.plugin_name} {run.version}) on '{src['file']}', saved by LBD "
                                f"Viewer's Explore view.")
    x_name = _name(src["x_name"] or (g.xq.label if g.xq else "") or "x", taken)
    d.add_axis(x_name, np.asarray(g.x, dtype=float), unit=g.xq.unit if g.xq else "", label=g.xq.label if g.xq else "")

    def traces_axis(indices: List[int]) -> str:
        """The axis along the traces `indices`: their coordinate, or (without one) their texts."""
        if g.t is not None:
            name = _name(src["t_name"] or (g.tq.label if g.tq else "") or "trace", taken)
            d.add_axis(name, np.asarray(g.t, dtype=float)[indices], unit=g.tq.unit if g.tq else "",
                       label=g.tq.label if g.tq else "")
        else:
            texts = _at_texts(g)
            name = _name("trace", taken)
            d.add_axis(name, elements=[texts[k] for k in indices], label="Trace")
        return name

    t_name = None
    if traced:
        t_name = traces_axis([r.index for r in rows])
        data = np.asarray(g.a)[[r.index for r in rows]]
        d.add_value(_name("data", taken), data, axes=[t_name, x_name], unit=g.value.unit, label=g.value.label)
    else:
        data = np.asarray(g.a)[shown]
        if data.shape[0] == 1:
            d.add_value(_name("data", taken), data[0], axes=x_name, unit=g.value.unit, label=g.value.label)
        else:                                        # one result of several traces: the data along them
            d.add_value(_name("data", taken), data, axes=[traces_axis(list(shown)), x_name], unit=g.value.unit,
                        label=g.value.label)
    errors: Dict[str, str] = {}
    saved: List[str] = []
    for col in run.columns:
        values = np.array([np.nan if r.numbers.get(col["name"], [None])[0] is None else r.numbers[col["name"]][0]
                           for r in rows], dtype=float)
        errs = [r.numbers.get(col["name"], [None, None])[1] for r in rows]
        name = _name(col["name"], taken)
        saved.append(name)
        axes = [t_name] if t_name else []
        d.add_value(name, values if t_name else values[0] if values.size else np.nan, axes=axes, unit=col["unit"],
                    label=col["title"])
        if any(e is not None for e in errs):
            ename = _name(f"{col['name']}_error", taken)
            ev = np.array([np.nan if e is None else e for e in errs], dtype=float)
            d.add_value(ename, ev if t_name else ev[0], axes=axes, unit=col["unit"], label=f"{col['title']} error")
            errors[name] = ename
    firsts = [r.curves[0] if r.curves else None for r in rows]
    have = [c for c in firsts if c is not None]
    if have:
        same = all(c["x"].shape == have[0]["x"].shape and np.array_equal(c["x"], have[0]["x"]) for c in have)
        if same and (t_name or len(rows) == 1):
            cx = _name("curve_x", taken)
            d.add_axis(cx, have[0]["x"], unit=g.xq.unit if g.xq else "", label=g.xq.label if g.xq else "")
            cplx = any(np.iscomplexobj(c["y"]) for c in have)
            ys = np.full((len(rows), have[0]["x"].size), np.nan + (0j if cplx else 0.0))
            for i, c in enumerate(firsts):
                if c is not None:
                    ys[i] = c["y"]
            label = have[0]["label"] or "curve"
            if t_name:
                d.add_value(_name("curve", taken), ys, axes=[t_name, cx], unit=g.value.unit, label=label)
            else:
                d.add_value(_name("curve", taken), ys[0], axes=cx, unit=g.value.unit, label=label)
        else:
            notes.append("the curves aren't kept: their x differ between rows")
    step = {"analysis": f"{run.plugin}:{run.name}", "plugin": run.plugin, "version": run.version,
            "title": run.title, "parameters": run.params, "along": run.along, "form": run.form,
            # one entry per row, in order (a list: two rows with the same text stay two, review 30e #15)
            "rows": [{"trace": r.index if r.index >= 0 else None, "at": r.at, "points": r.points, "error": r.error,
                      **({"seed": r.seed} if r.seed is not None else {})} for r in rows],
            "stopped": run.state == "stopped", **({"seed": run.seed} if run.seed is not None else {})}
    from lbd.plugins import derived

    d.meta = {"derived_from": derived.note(
        plugin=run.plugin, plugin_version=run.version, contribution=f"analyses/{run.name}", parameters=run.params,
        sources=[{"file": src["file"], "id": src["id"] or ""}], steps=src["steps"] + [step], errors=errors,
        seed=run.seed)}
    if src["meta"]:
        d.meta["source_meta"] = src["meta"]
    if saved and t_name:                             # the first result against the traces' coordinate
        d.plot = {"kind": "curve", "values": saved[:1]}
    if src["id"]:
        d._parent_id = src["id"]                     # a new measurement made from the source (format 1.1)
    return d, notes


def _made_dataset(run: Run) -> Tuple[Any, List[str]]:
    """Save as .lbd of a run over every slider position: its results on the file's axes (`run.made`,
    each axis as the file has it), with where they came from."""
    from lbd.plugins import derived

    src = run.source
    if not run.made:
        raise ExploreError(run.made_note or "the analysis has no results to save")
    d = lbd.Dataset(title=f"{src['title'] or Path(src['file']).stem} – {run.title}",
                    description=f"{run.title} ({run.plugin_name} {run.version}) on '{src['file']}' at every slider "
                                f"position, saved by LBD Viewer's Explore view.")
    taken: set = set()
    for v in run.made.values():
        for a in v.axes:
            if a not in taken:
                d.add_axis(a, np.asarray(src["axes_data"][a]), unit=src["axis_units"].get(a, ""))
                taken.add(a)
    names: Dict[str, str] = {}
    for full, v in run.made.items():
        names[full] = _name(full.split("/", 1)[1], taken)
        d.add_value(names[full], v.data, axes=list(v.axes), unit=v.unit, label=v.label)
    errors = {names[n]: names[f"{n}_error"] for n in run.made if f"{n}_error" in run.made}
    step = {"analysis": f"{run.plugin}:{run.name}", "plugin": run.plugin, "version": run.version, "title": run.title,
            "parameters": run.params, "along": run.along, "form": run.form, "over": "all",
            "rows": [{"trace": r.index if r.index >= 0 else None, "at": r.at, "points": r.points, "error": r.error,
                      **({"seed": r.seed} if r.seed is not None else {})} for r in run.rows],
            "stopped": run.state == "stopped", **({"seed": run.seed} if run.seed is not None else {})}
    d.meta = {"derived_from": derived.note(
        plugin=run.plugin, plugin_version=run.version, contribution=f"analyses/{run.name}", parameters=run.params,
        sources=[{"file": src["file"], "id": src["id"] or ""}], steps=src["steps"] + [step], errors=errors,
        seed=run.seed)}
    if src["meta"]:
        d.meta["source_meta"] = src["meta"]
    if src["id"]:
        d._parent_id = src["id"]
    return d, ["the data analysed isn't in it: it is in the file it came from"]


def save_results(run: Run, path: Path) -> Tuple[Path, List[str]]:
    """Write `run`'s results as a new `.lbd` file at `path`, never over an existing one: under a
    temporary name, then renamed without replacing (as converters write), so two saves at once
    can't replace each other."""
    from lbd.plugins import converting

    path = Path(path)
    if run.state == "running":
        raise ExploreError("the analysis is still running: wait for it, or Stop it, then save")
    if not run.rows:
        raise ExploreError("the analysis has no rows to save")
    if path.suffix.lower() != ".lbd":
        raise ExploreError(f"results are saved as a .lbd file, not '{path.name}'")
    if path.exists():
        raise ExploreError(f"'{path.name}' exists already; choose another name")
    if not path.parent.is_dir():
        raise ExploreError(f"the folder '{path.parent}' doesn't exist")
    d, notes = results_dataset(run)
    if not converting.save_new(d, path):
        raise ExploreError(f"'{path.name}' exists already; choose another name")
    return path, notes
