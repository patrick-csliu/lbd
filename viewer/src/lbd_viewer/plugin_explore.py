"""Plugins in Explore (plan 30, step 3a): their operations, value forms and analyses.

Plugin code never runs here: each call goes to the plugin's own process (plugin_host.py) through
the viewer's plugins (plugin_state.py), which refuse a plugin that is off. What a plugin hands back
is checked here before anything of it is shown or saved ("plugins hand results, LBD writes").

**Operations** (+ Add operation): `operation_descriptors` lists the operations of the plugins that
are on, after LBD's own, for the page. A plugin's step has its own shape (lbd.plot.operations,
`check_plugin_step`): `{"op": "<plugin id>:<name>", "plugin", "version", "on", "along", "params"}`,
remembered with the Explore view. `StepRunner` runs such a step on the grid Explore made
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
(`/meta/derived_from`, `DERIVED_FROM_LAYOUT`).
"""

from __future__ import annotations

import contextvars
import datetime as _dt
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

from . import VERSION_SHOWN
from .explore import ExploreError

EXPLORE_KINDS = ("curve", "heatmap")      # Explore's plot types whose data is a grid of traces
CURVE_POINTS_MAX = 100_000                # an analysis's curve, at most
MARKS_MAX = 1000                          # an analysis's marks per call, at most
ROWS_SENT_MAX = 2000                      # rows of a run the page gets in one answer
RUNS_KEPT = 8                             # finished runs kept per session (for Save as .lbd)
DERIVED_FROM_LAYOUT = 1                   # the layout of /meta/derived_from LBD writes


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
            if c.input != "shown":
                continue                    # (not listed: see the module's docstring of this lane's hand-back)
            out.append({"name": f"{found.id}:{c.name}", "title": c.title, "tip": c.help or "", "group": "values",
                        "along": list(c.along), "params": [], "parameters": c.parameters,
                        "kinds": [k for k in c.offered_on if k in EXPLORE_KINDS],
                        "plugin": {"id": found.id, "name": found.name, "version": found.version}})
    return out


def offered_on(step: Dict[str, Any], kind: str) -> bool:
    """Whether a plugin's step can run on Explore's plot type `kind` (curves and maps: the grid)."""
    return kind in EXPLORE_KINDS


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


class StepRunner:
    """Runs the plugin steps of one Explore session's operations (`lbd.plot.operations.run`'s
    `plugin`). `failures` collects, by the step's place, the plugin and call of each failed one."""

    def __init__(self, plugins: Callable[[], Any], where: str, on_call: Optional[Callable[[Optional[int]], None]] = None):
        self.get_plugins = plugins                  # asked for only when a plugin's step runs
        self.where = where
        self.on_call = on_call or (lambda call: None)
        self.failures: Dict[int, Dict[str, Any]] = {}      # id(step) -> {plugin, call}

    def __call__(self, g: Any, step: Dict[str, Any]) -> Any:
        try:
            return self._run(g, step)
        except StepFailed as e:
            self.failures[id(step)] = {"plugin": e.plugin, "call": e.call}
            raise

    def _run(self, g: Any, step: Dict[str, Any]) -> Any:
        hosting = _plugin_failure()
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
        try:
            params = self.plugins.parameters(found, c, step.get("params") or {})
        except _refused() as e:
            raise plot_ops.OpError(str(e)) from None
        along = step.get("along", "x")
        if along not in c.along:
            raise plot_ops.OpError(f"{c.title} ({found.name}) runs {' or '.join(c.along)}, not {along}")
        grid = to_plugin_grid(g, along)
        call = self.plugins.host.new_call_id()
        self.on_call(call)
        try:
            result = self.plugins.host.call(found.id, f"operations/{name}", {"grid": grid, **params}, {},
                                            call_id=call, where=self.where)
        except hosting.PluginStopped:
            raise                                    # a newer picture asked for: this one is dropped
        except hosting.PluginFailure as e:
            raise StepFailed(str(e), found.id, e.call_id) from None
        finally:
            self.on_call(None)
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
_FORMS: Dict[str, Tuple[str, str]] = {}          # "<id>:<name>" -> (plugin id, version) registered here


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
            if name not in want or _FORMS[name] != (want[name][0].id, want[name][0].version):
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
            _FORMS[name] = (found.id, found.version)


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
