"""Plugins' drawing parts in LBD's places (plan 30, 3c): plot types, drawing additions, axis formats
and plot options, each named `"<plugin id>:<name>"`.

A plugin's manifest declares them; `add(plugin_id, name, version, contributions)` puts an entry for
each into LBD's registries (`kinds.KINDS`, `additions.ADDITIONS`, `ticks.AXIS_FORMATS`,
`kinds.PLOT_OPTIONS`), made from the manifest alone, so a view that uses them is resolved and checked
without the plugin's code (the viewer's server does this, and never draws). The plugin's code is
looked up only when the figure is drawn (`lbd.plugins.using.hook`): in a script after
`lbd.plugins.use(id)` (which calls `add`), in the viewer's plugin drawing worker (plugin_draw.py),
never in LBD's own drawing and preview workers.

**The view records the plugins its parts come from** (`"plugins": {id: version}`, view.py
`RECORDS`): `resolve_spec` reads it and gives the resolved view's record, made again from the parts
the view still uses, with the versions they are drawn with here. A plugin that isn't here: its parts
are kept in the view, said once and not drawn (a plot type: the figure is drawn without the saved
view). Another version of it here: drawn with it, said once.

A plugin's style presets (`"<plugin id>.<name>"`, from `.lbd.json` files in its package) are put
beside LBD's built-in ones (`presets.PLUGIN_PRESETS`) by the same `add`, given the manifest's folder.

`import lbd.plot` imports none of this module's plugin side: `lbd.plugins` is imported only when a
plugin's part is checked or drawn.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import numpy as np

from . import additions, kinds, presets, ticks

# id -> (name shown, version) of each plugin whose parts are registered in this process
PLUGINS: Dict[str, Tuple[str, str]] = {}
_PARTS: Dict[str, List[Tuple[str, Any]]] = {}      # id -> (registry, key) of each entry added for it

# What a message about a plugin that isn't loaded adds: how to load it (LBD Viewer's processes use
# the viewer's words: `in_viewer()`)
SCRIPT_HINT = "in a script, run lbd.plugins.use('{id}') before lp.plot to draw it"
VIEWER_HINT = "add it or turn it on in Settings → Plugins to draw it"
HINT = SCRIPT_HINT


def in_viewer() -> None:
    """This process draws for LBD Viewer: messages say how to get a plugin there."""
    global HINT
    HINT = VIEWER_HINT

_REF = re.compile(r"^(lbd-[a-z0-9][a-z0-9-]*):([a-z][a-z0-9_]*)$")
_ID = re.compile(r"^lbd-[a-z0-9][a-z0-9-]*$")
WHAT = {"plot_types": "plot type", "drawing_additions": "drawing addition", "axis_formats": "axis format",
        "plot_options": "plot options"}


def plugin_of(name: Any) -> Optional[str]:
    """The plugin id of a part's name `"<plugin id>:<name>"`, or None (one of LBD's own, or another's)."""
    m = _REF.match(name) if isinstance(name, str) else None
    return m.group(1) if m else None


def hint(plugin_id: str) -> str:
    return HINT.format(id=plugin_id)


def named(plugin_id: str, version: Optional[str] = None) -> str:
    """The plugin in words: "LBD Demo 0.1.0 (lbd-demo)" when it is here, else "lbd-demo 0.1.0"."""
    here = PLUGINS.get(plugin_id)
    if here is not None:
        return f"{here[0]} {here[1]} ({plugin_id})"
    return f"{plugin_id} {version}" if version else plugin_id


# ---- the hooks: the plugin's code, looked up when drawn ------------------------------------------


def hook(kind: str, ref: str) -> Callable[..., Any]:
    """The function of a registered part, from `lbd.plugins.using` (where `use` and the drawing
    worker put it). Raises RenderError when its code isn't loaded in this process."""
    using = sys.modules.get("lbd.plugins.using")
    fn = using.hook(kind, ref) if using is not None else None
    if fn is None:
        from .view import RenderError

        pid = plugin_of(ref) or ref
        raise RenderError(f"the {WHAT[kind]} {ref!r} of {named(pid)} is known here, but its code isn't loaded in this "
                          f"process; {hint(pid)}")
    return fn


# ---- the data a part gets -------------------------------------------------------------------------


def plot_data(d: Any, spec: Dict[str, Any], stored_complex: bool = False) -> Any:
    """The view's values as `lbd.plugins.PlotData` (a Grid per value, traces × points), as the
    view draws them: the slider positions (`index`), the series (or a map's y) as traces, the chosen
    curves (`select`). `stored_complex`: complex values as stored, else the view's complex form."""
    from lbd.plugins.api import Grid, PlotData, Quantity

    from . import render as rnd

    first = d.values[spec["values"][0]]
    swept = [a for a, n in zip(first.axes, first.shape) if n > 1] or list(first.axes)
    x = spec.get("x")
    along = spec.get("along") or (x if x in d.axes else None) or (swept[-1] if swept else None)
    t = spec.get("series") or spec.get("y")
    index = spec.get("index") or {}
    out = {}
    for name in spec["values"]:
        v = d.values[name]
        keep = [a for a in (along, t) if a is not None and a in v.axes]
        arr = np.asarray(rnd._take(v, keep, index))
        label, unit = v.label, v.unit
        if not stored_complex:
            arr, label, unit = rnd.apply_complex(arr, v.label, v.unit, spec.get("complex", "abs"))
        a = arr.T if arr.ndim == 2 else arr.reshape(1, -1)
        tq, tdata, labels = None, None, (label,)
        if t is not None and t in v.axes and arr.ndim == 2:
            ta = d.axes[t]
            rows = list((spec.get("select") or {}).get(t, range(a.shape[0])))
            a = a[rows]
            tdata = np.asarray(ta.data)[rows]
            tq = Quantity(ta.label, ta.unit)
            labels = tuple(rnd._legend_label(ta, ta.data[j], j) for j in rows)
        if x is not None and x in d.values:
            xv = d.values[x]
            xs = np.asarray(rnd._take(xv, keep, index), dtype=float)
            xs = xs[:, 0] if xs.ndim == 2 else xs
            xq = Quantity(xv.label, xv.unit)
        elif along is not None:
            xa = d.axes[along]
            xs, xq = np.asarray(xa.data), Quantity(xa.label, xa.unit)
        else:                                         # a single number: one point
            xs, xq = np.zeros(a.shape[1]), Quantity("", "")
        out[name] = Grid(a=a, x=xs, value=Quantity(label, unit), xq=xq, t=tdata, tq=tq, labels=labels,
                         kind=spec["kind"])
    return PlotData(values=out, kind=spec["kind"])


# ---- options: checked against the manifest's JSON Schemas -----------------------------------------


def options_check(schemas: Mapping[str, Any], title: str) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """A part's options checked and completed: every option the manifest declares, given or its
    default; an unknown one or a wrong value raises ValueError naming it."""

    def check(options: Dict[str, Any]) -> Dict[str, Any]:
        from lbd.plugins.schema import validate

        unknown = sorted(str(k) for k in options if k not in schemas)
        if unknown:
            raise ValueError(f"unknown option(s) {unknown}; {title} has "
                             + (", ".join(schemas) if schemas else "no options"))
        out = {}
        for key, schema in schemas.items():
            if key in options:
                problems = validate(options[key], schema, key)
                if problems:
                    raise ValueError("; ".join(problems))
                out[key] = options[key]
            elif "default" in schema:
                out[key] = schema["default"]
            else:
                raise ValueError(f"give {key} (it has no default)")
        return out

    return check


# ---- a plugin's plot type: a Kind made from its manifest ------------------------------------------


@dataclass
class PluginModel:
    """What a plugin's plot type draws: the view's values as PlotData."""
    data: Any


def _plot_type(pid: str, plugin_name: str, c: Any) -> kinds.Kind:
    from . import render as rnd

    ref = f"{pid}:{c.name}"
    rules = c.values
    check = options_check(c.options, f"the plot type {c.title}")
    curve = kinds.KINDS["curve"]

    def fits(d: Any, name: str) -> Optional[str]:
        v = d.values[name]
        if len(v.shape) == 0:
            return f"{c.title} ({plugin_name}) doesn't draw single numbers"
        is_complex = str(v.dtype).startswith("complex")
        if rules.complex == "required" and not is_complex:
            return f"{c.title} ({plugin_name}) draws complex values; '{name}' is real"
        if rules.swept_axes is not None:
            n = len([a for a, k in zip(v.axes, v.shape) if k > 1])
            if n != rules.swept_axes:
                return (f"{c.title} ({plugin_name}) draws values with {rules.swept_axes} swept "
                        f"{'axis' if rules.swept_axes == 1 else 'axes'}; '{name}' has {n}")
        return None

    def resolve(d, out, values, pick, spec, index_in, warn_unused, file_spec):
        from .view import RenderError

        if len(values) < rules.min or (rules.max is not None and len(values) > rules.max):
            most = f"at most {rules.max}" if rules.max is not None else "any number of"
            raise RenderError(f"{c.title} ({plugin_name}) draws at least {rules.min} and {most} values, not {len(values)}")
        own = rnd.own_choices(out, ref)
        # drawn as curves are: LBD's curves' own choices (lbd.curve, e.g. a plugin's plot options
        # there) aren't this type's; kept for when the view goes back to curves, never checked here
        lbd_own = {k: v for k, v in (out.get("lbd") or {}).items() if k not in (ref, "curve")}
        done = rnd._resolve_curve_or_map(d, {**out, "kind": "curve", "lbd": lbd_own}, values, pick, spec, index_in,
                                         warn_unused, file_spec)
        if "curve" in (out.get("lbd") or {}):
            done = {**done, "lbd": {**(done.get("lbd") or {}), "curve": out["lbd"]["curve"]}}
        given = rnd.own_choices(spec, ref)
        try:
            checked = check(dict(own))
        except (ValueError, TypeError) as e:
            if given:
                raise RenderError(f"lbd.{ref} ({c.title}): {e}") from None
            rnd._warn(f"{rnd._where(d)}saved view: lbd.{ref} ({c.title}): {e}; its defaults are used", rnd.RenderWarning)
            checked = check({})
        return {**done, "kind": ref, "lbd": {**(done.get("lbd") or {}), ref: checked}}

    def prepare(d, spec, style, **kw):
        return PluginModel(plot_data(d, spec, stored_complex=rules.complex != "no"))

    def draw(fig, ax, model, d, spec, style):
        options = {k: v for k, v in rnd.own_choices(spec, ref).items() if k not in rnd.SHARED_OWN}
        hook("plot_types", ref)(ax, model.data, **options)
        return None

    def make_axes(fig, model):
        projection = c.projection
        if projection and ":" in projection:          # "module:AxesClass": registered as matplotlib's
            import importlib

            from matplotlib.projections import register_projection

            module, _, attr = projection.partition(":")
            cls = getattr(importlib.import_module(module), attr)
            register_projection(cls)
            projection = cls.name
        return fig.add_subplot(projection=projection) if projection else fig.add_subplot()

    def legend(fig, ax, model, style):
        """LBD's legend, from the artists the plugin labelled (and the view's labelled calls)."""
        if ax.get_legend_handles_labels()[1]:
            rnd._legend(ax, style)

    return kinds.Kind(ref, c.title, fits, resolve, prepare, draw,
                      applies=frozenset({"x", "series", "select", "index"}), make_axes=make_axes,
                      set_by_lbd=dict(c.set_by_plot_type), legend=legend, sees=None)


# ---- registering a plugin's parts -----------------------------------------------------------------


def add(plugin_id: str, name: str, version: str, contributions: Any, folder: Any = None) -> List[str]:
    """Register the drawing parts the manifest `contributions` declares for plugin `plugin_id`
    (replacing what was registered for it before), and its style presets (read from `folder`, the
    manifest's folder; none without it). Returns notes about parts that can't be offered here (plot
    options for a plot type this LBD doesn't have, a preset file that can't be used).

    All or nothing: when one part can't be registered (ValueError, e.g. a name another part has),
    every part registered for the plugin is taken out again and the error raised."""
    remove(plugin_id)
    done: List[Tuple[str, Any]] = []
    _PARTS[plugin_id] = done                         # each entry as it is registered: `remove` finds it
    try:
        notes = _add(plugin_id, name, version, contributions, folder, done)
    except BaseException:
        remove(plugin_id)
        raise
    PLUGINS[plugin_id] = (name, version)
    return notes


def _add(plugin_id: str, name: str, version: str, contributions: Any, folder: Any,
         done: List[Tuple[str, Any]]) -> List[str]:
    notes: List[str] = []
    for c in (contributions.style_presets if folder is not None else ()):
        preset, why = _preset(plugin_id, folder, c)
        if preset is None:
            notes.append(f"{name} {version}: its style preset {c.title!r} isn't offered: {why}")
            continue
        presets.PLUGIN_PRESETS[preset[0]] = preset[1]
        presets.PLUGIN_PRESET_OF[preset[0]] = name
        presets.PLUGIN_PRESET_TITLE[preset[0]] = c.title
        done.append(("presets", preset[0]))
    for c in contributions.plot_types:
        kinds.register(_plot_type(plugin_id, name, c))
        done.append(("kinds", f"{plugin_id}:{c.name}"))
    for c in contributions.drawing_additions:
        ref = f"{plugin_id}:{c.name}"

        def draw(fig, ax, model, d, spec, style, options, ref=ref):
            data = model.data if isinstance(model, PluginModel) else plot_data(d, spec)
            hook("drawing_additions", ref)(ax, data, **options)

        offered = tuple(c.offered_on) if c.offered_on else None
        additions.register(additions.Addition(ref, c.title, options_check(c.options, c.title), draw, kinds=offered))
        done.append(("additions", ref))
    for c in contributions.axis_formats:
        ref = f"{plugin_id}:{c.name}"

        def formatter(axis, prefix, ref=ref):
            from matplotlib.ticker import FuncFormatter

            fn = hook("axis_formats", ref)
            return FuncFormatter(lambda x, pos: str(fn(float(x))))

        ticks.register_format(ticks.AxisFormat(ref, c.title, formatter))
        done.append(("formats", ref))
    for c in contributions.plot_options:
        ref = f"{plugin_id}:{c.name}"

        def draw_option(fig, ax, model, d, spec, style, options, ref=ref):
            data = model.data if isinstance(model, PluginModel) else plot_data(d, spec)
            hook("plot_options", ref)(ax, data, **options)

        for kind in c.kinds:
            if kind not in kinds.KINDS:
                notes.append(f"{name} {version}: its plot options {c.title!r} are for the plot type {kind!r}, which this "
                             "LBD doesn't have; not offered")
                continue
            kinds.register_option(kinds.PlotOption(ref, kind, c.title, options_check(c.options, c.title), draw_option))
            done.append(("options", (kind, ref)))
    return notes


def remove(plugin_id: str) -> None:
    """Take out every part registered for `plugin_id` (turned off, removed, another version)."""
    registries = {"kinds": kinds.KINDS, "additions": additions.ADDITIONS, "formats": ticks.AXIS_FORMATS,
                  "options": kinds.PLOT_OPTIONS, "presets": presets.PLUGIN_PRESETS}
    for registry, key in _PARTS.pop(plugin_id, []):
        registries[registry].pop(key, None)
        if registry == "presets":
            presets.PLUGIN_PRESET_OF.pop(key, None)
            presets.PLUGIN_PRESET_TITLE.pop(key, None)
    PLUGINS.pop(plugin_id, None)


def _preset(plugin_id: str, folder: Any, c: Any) -> Tuple[Optional[Tuple[str, Dict[str, Any]]], Optional[str]]:
    """A plugin's style preset: ("<plugin id>.<name>", its settings), or (None, why it can't be
    offered). The file is data (a `.lbd.json` style in the plugin's package): no code of it runs."""
    import json
    import warnings
    from pathlib import Path

    from .style import STYLE_SUFFIX, StyleError, from_dict, is_older

    base = Path(folder).resolve()
    path = (base / c.file).resolve()
    if base not in path.parents or not path.name.endswith(STYLE_SUFFIX):
        return None, f"its file must be a {STYLE_SUFFIX} file in the plugin's package, not {c.file!r}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"can't read {path}: {e}"
    if not isinstance(data, dict):
        return None, f"{path} must hold a JSON object"
    if is_older(data):
        return None, f"{path} is a style of an older LBD (it needs \"lbd_style\": {presets.STYLE_VERSION})"
    data.pop("name", None)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")             # a setting this LBD can't use: not offered
            from_dict(data, unknown="warn", where=path.name)
        return (presets.check_name(f"{plugin_id}.{c.name}"), data), None
    except (StyleError, Warning) as e:
        return None, f"{path.name}: {e}"


# ---- the view's record of its plugins -------------------------------------------------------------


def check_shape(v: Any) -> Dict[str, str]:
    """A view's `plugins`: {plugin id: version}. Raises ValueError saying what is wrong."""
    if not isinstance(v, Mapping):
        raise ValueError(f"plugins must be an object {{plugin id: version}}, not {type(v).__name__}")
    for k, version in v.items():
        if not isinstance(k, str) or not _ID.match(k):
            raise ValueError(f"plugins: {k!r} isn't a plugin id (lbd-<name>: lowercase letters, digits and -)")
        if not isinstance(version, str) or not version.strip():
            raise ValueError(f"plugins.{k} must be the plugin's version as text, not {version!r}")
    return dict(v)


def parts_of(spec: Mapping[str, Any]) -> Dict[str, List[Tuple[str, str]]]:
    """The plugins' parts a view uses: {plugin id: [(what, name)]}, in the view's order. Any shape
    is taken (a damaged saved view): a part that isn't where a view keeps it is not one."""
    found: Dict[str, List[Tuple[str, str]]] = {}
    if not isinstance(spec, Mapping):
        return found

    def note(what: str, name: Any) -> None:
        pid = plugin_of(name)
        if pid is not None and (what, name) not in found.setdefault(pid, []):
            found[pid].append((what, name))

    note("plot type", spec.get("kind"))
    drawings = spec.get("drawings")
    for item in drawings if isinstance(drawings, list) else ():
        if isinstance(item, Mapping):
            note("drawing addition", item.get("type"))
    own = spec.get("lbd") if isinstance(spec.get("lbd"), Mapping) else {}
    for choices in own.values():
        if not isinstance(choices, Mapping):
            continue
        for fmt in (choices.get("axis_formats") or {}).values() if isinstance(choices.get("axis_formats"), Mapping) else ():
            note("axis format", fmt)
        for owner in (choices.get("plugins") or {}) if isinstance(choices.get("plugins"), Mapping) else ():
            note("plot options", owner)
    return {pid: parts for pid, parts in found.items() if parts}


def record(used: Mapping[str, Any], saved: Mapping[str, str]) -> Dict[str, str]:
    """The resolved view's `plugins`: each plugin a part of it comes from, with the version it is
    drawn with here (or, when it isn't drawn here, the version the view was saved with)."""
    out = {}
    for pid in sorted(used):
        if pid in PLUGINS:
            out[pid] = PLUGINS[pid][1]
        elif pid in saved:
            out[pid] = saved[pid]
    return out


def say_versions(used: Mapping[str, List[Tuple[str, str]]], saved: Mapping[str, str], warn: Callable[[str], None]) -> None:
    """The notes about the plugins of a view: missing here, another version, another major version."""
    for pid, parts in used.items():
        names = ", ".join(f"{what} {name!r}" for what, name in parts)
        here = PLUGINS.get(pid)
        if here is None:
            continue                                  # each missing part says so where it is checked
        if pid in saved and saved[pid] != here[1]:
            warn(f"this view's {names} {'is' if len(parts) == 1 else 'are'} drawn with {named(pid)}; the view was "
                 f"saved with {saved[pid]}, which may have drawn {'it' if len(parts) == 1 else 'them'} differently")


def missing(what: str, name: str, saved: Mapping[str, str], undo: str) -> str:
    """The words for a plugin's part that isn't drawn here: "the plot type 'lbd-demo:polar' comes from
    lbd-demo 1.0.0, which isn't loaded here; <undo>; <how to load it>"."""
    pid = plugin_of(name) or name
    return f"the {what} {name!r} comes from {named(pid, saved.get(pid))}, which isn't loaded here; {undo} ({hint(pid)})"

