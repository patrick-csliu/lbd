"""Plugins' drawing parts in LBD's places (plan 30, 3c): plot types, drawing additions, axis formats
and plot options, each named `"<plugin id>:<name>"`.

A plugin's manifest declares them; `add(plugin_id, name, version, contributions)` puts an entry for
each into LBD's registries (`kinds.KINDS`, `additions.ADDITIONS`, `ticks.AXIS_FORMATS`,
`kinds.PLOT_OPTIONS`), made from the manifest alone, so a view that uses them is resolved and checked
without the plugin's code (the viewer's server does this, and never draws). The plugin's code is
looked up only when the figure is drawn (`lbd.plugins.using.hook`): in a script after
`lbd.plugins.use(id)` (which calls `add`), in the viewer's plugin drawing worker (plugin_draw.py),
never in LBD's own drawing and preview workers.

**The view records the plugins its parts come from** (`"plugins"`, view.py `RECORDS`, plan 35
§19a): for each plugin its version, name and homepage (where to get it), and for each of its parts
the view uses, the part's title and, for a plot type, its `fallback` (one of LBD's own types):
`{"lbd-demo": {"version": "0.1.0", "name": "LBD Demo", "homepage": "https://…", "parts":
{"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "curve"}}}}`. A view of plan 30 recorded
only `{id: version}`; it is still read. `resolve_spec` reads the record and gives the resolved view's
record, made again from the parts the view still uses, as drawn here. A plugin that isn't here: its
parts are kept in the view, said once (what is missing and where to get it) and not drawn; its plot
type is drawn as its fallback (the resolved view's `drawn_as` says so), or, in a view that doesn't
record a fallback, without the saved view. Another version of it here: drawn with it, said once.

A plugin's style presets (`"<plugin id>.<name>"`, from `.lbd.json` files in its package) are put
beside LBD's built-in ones (`presets.PLUGIN_PRESETS`) by the same `add`, given the manifest's folder.

`import lbd.plot` imports none of this module's plugin side: `lbd.plugins` is imported only when a
plugin's part is checked or drawn.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, replace
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import numpy as np

from . import additions, kinds, presets, ticks

# id -> (name shown, version) of each plugin whose parts are registered in this process
PLUGINS: Dict[str, Tuple[str, str]] = {}
HOMEPAGES: Dict[str, str] = {}                     # id -> its homepage (where to get it), when it has one
PART_INFO: Dict[str, Dict[str, str]] = {}          # "<id>:<name>" -> {"title", and a plot type's "fallback"}
OFF: Dict[str, Dict[str, Any]] = {}                # LBD Viewer: the plugins added here but turned off, as a view's record
_PARTS: Dict[str, List[Tuple[str, Any]]] = {}      # id -> (registry, key) of each entry added for it

# What a message about a plugin that isn't loaded adds: how to load it (LBD Viewer's processes use
# the viewer's words: `in_viewer()`)
SCRIPT_HINT = "in a script, run lbd.plugins.use('{id}') before lp.plot to draw it"
VIEWER_HINT = "add it or turn it on in Settings → Plugins to draw it"
HINT = SCRIPT_HINT


def in_viewer(off: Optional[Mapping[str, Dict[str, Any]]] = None) -> None:
    """This process draws for LBD Viewer: messages say how to get a plugin there. `off`: the plugins
    that are there but turned off (`off_record`), which need turning on, not getting."""
    global HINT
    HINT = VIEWER_HINT
    if off is not None:
        OFF.clear()
        OFF.update(off)


def off_record(name: str, version: str, plugin_id: str, contributions: Any) -> Dict[str, Any]:
    """A plugin that is turned off, as a view records one: its name, version and parts' titles."""
    parts = {f"{plugin_id}:{c.name}": {"title": c.title} for what in WHAT for c in getattr(contributions, what) if getattr(c, "title", None)}
    return {"name": name, "version": version, "parts": parts}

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
    out, places = {}, {}
    for name in spec["values"]:
        v = d.values[name]
        keep = [a for a in (along, t) if a is not None and a in v.axes]
        arr = np.asarray(rnd._take(v, keep, index))
        label, unit = v.label, v.unit
        if not stored_complex:
            arr, label, unit = rnd.apply_complex(arr, v.label, v.unit, spec.get("complex", "abs"))
        a = arr.T if arr.ndim == 2 else arr.reshape(1, -1)
        tq, tdata, labels, rows = None, None, (label,), [0]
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
        out[name] = Grid(a=a, x=xs, value=Quantity(label, unit), xq=xq, t=tdata, tq=tq, labels=labels, kind=spec["kind"],
                         form=spec.get("complex", "abs") if str(v.dtype).startswith("complex") else None)
        places[name] = tuple({b: int(r if b == t else index.get(b, 0)) for b in v.axes if b != along} for r in rows)
    axes = {a: np.asarray(d.axes[a].data) for n in spec["values"] for a in d.values[n].axes}
    whole, color = (), None
    if spec["kind"] == "scatter":                     # points, not traces: what is drawn whole, and where the sliders are
        whole = tuple(a for a in first.axes if a not in index)
        color = spec.get("color") if spec.get("color") in first.axes else None
        places = {n: ({a: int(index[a]) for a in d.values[n].axes if a in index},) for n in spec["values"]}
    right = tuple(rnd._right_values(spec, [g.value.unit for g in out.values()])) if spec["kind"] == "curve" else ()
    return PlotData(values=out, kind=spec["kind"], along=along, across=t if t in d.axes else None, places=places, x=x or along, right=right,
                    axes=axes, whole=whole, color=color)


_SUMS: Dict[Tuple[str, int, int, str], str] = {}            # a file's version and value: its data's checksum


def _changed(path: Any, kept: Any) -> Callable[[str], bool]:
    """`PlotData.changed` for a file: a kept set's checksum against the data's now (read once per
    version of the file)."""
    def changed(key: str) -> bool:
        import lbd

        group = kept.get(key)
        made = (group.get("from") if isinstance(group, dict) else None) or {}
        was = made.get("data_sha256") if isinstance(made, dict) else None
        if path is None or not was:
            return False
        name = str(made.get("value"))
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, name)
        if key not in _SUMS:
            if len(_SUMS) > 50:
                _SUMS.clear()
            _SUMS[key] = lbd.io.data_checksum(path, name)
        return _SUMS[key] != was

    return changed


class _Kept(Mapping):
    """What a plugin keeps in a file, read when first looked at (most drawings never do)."""

    def __init__(self, path: Any, plugin_id: str):
        self._of, self._read = (path, plugin_id), None

    def _part(self) -> Dict[str, Any]:
        if self._read is None:
            import lbd

            path, pid = self._of
            self._read = (lbd.plugin_data(path, pid) or {}) if path is not None else {}
        return self._read

    def __getitem__(self, key: str) -> Any:
        return self._part()[key]

    def __iter__(self) -> Any:
        return iter(self._part())

    def __len__(self) -> int:
        return len(self._part())


def data_for(plugin_id: str, d: Any, spec: Dict[str, Any], model: Any) -> Any:
    """`plot_data` for a part of `plugin_id` (a plugin's plot type has it already), with what that plugin
    keeps in the file."""
    data = model.data if isinstance(model, PluginModel) else plot_data(d, spec)
    path = getattr(d, "path", None)
    path = path if str(path or "").lower().endswith(".lbd") else None
    kept = _Kept(path, plugin_id)
    return replace(data, kept=kept, changed=_changed(path, kept))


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
        hook("plot_types", ref)(ax, data_for(pid, d, spec, model), **options)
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


def add(plugin_id: str, name: str, version: str, contributions: Any, folder: Any = None,
        homepage: Optional[str] = None) -> List[str]:
    """Register the drawing parts the manifest `contributions` declares for plugin `plugin_id`
    (replacing what was registered for it before), and its style presets (read from `folder`, the
    manifest's folder; none without it). `homepage`: where to get the plugin (its package's
    `[project.urls] Homepage`), recorded in the views that use its parts. Returns notes about parts
    that can't be offered here (plot options for a plot type this LBD doesn't have, a preset file
    that can't be used).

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
    if homepage:
        HOMEPAGES[plugin_id] = str(homepage)
    for what in ("plot_types", "drawing_additions", "axis_formats", "plot_options"):
        for c in getattr(contributions, what):
            info = {"title": c.title}
            if what == "plot_types":
                info["fallback"] = c.fallback
            PART_INFO[f"{plugin_id}:{c.name}"] = info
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
            hook("drawing_additions", ref)(ax, data_for(plugin_id, d, spec, model), **options)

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
            hook("plot_options", ref)(ax, data_for(plugin_id, d, spec, model), **options)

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
    HOMEPAGES.pop(plugin_id, None)
    for ref in [r for r in PART_INFO if plugin_of(r) == plugin_id]:
        del PART_INFO[ref]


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


def _text(v: Any, path: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"{path} must be a text, not {v!r}")
    return v


def check_shape(v: Any) -> Dict[str, Dict[str, Any]]:
    """A view's `plugins`: {plugin id: {"version", "name"?, "homepage"?, "parts"?: {part name:
    {"title"?, "fallback"?}}}}; a view of plan 30's {plugin id: version} is read as {"version":
    version}. Raises ValueError saying what is wrong."""
    if not isinstance(v, Mapping):
        raise ValueError(f"plugins must be an object {{plugin id: {{version, name, homepage, parts}}}}, not {type(v).__name__}")
    out: Dict[str, Dict[str, Any]] = {}
    for k, entry in v.items():
        if not isinstance(k, str) or not _ID.match(k):
            raise ValueError(f"plugins: {k!r} isn't a plugin id (lbd-<name>: lowercase letters, digits and -)")
        if isinstance(entry, str):                    # plan 30's record: the version alone
            entry = {"version": entry}
        if not isinstance(entry, Mapping):
            raise ValueError(f"plugins.{k} must be an object {{version, name, homepage, parts}}, not {entry!r}")
        unknown = sorted(str(x) for x in entry if x not in ("version", "name", "homepage", "parts"))
        if unknown:
            raise ValueError(f"plugins.{k}: unknown key(s) {unknown}; a plugin's record has version, name, homepage, parts")
        if not isinstance(entry.get("version"), str) or not entry["version"].strip():
            raise ValueError(f"plugins.{k}.version must be the plugin's version as text, not {entry.get('version')!r}")
        rec: Dict[str, Any] = {"version": entry["version"]}
        for key in ("name", "homepage"):
            if key in entry:
                rec[key] = _text(entry[key], f"plugins.{k}.{key}")
        parts = entry.get("parts")
        if parts is not None:
            if not isinstance(parts, Mapping):
                raise ValueError(f"plugins.{k}.parts must be an object {{part name: {{title, fallback}}}}, not {parts!r}")
            rec["parts"] = {}
            for ref, info in parts.items():
                if plugin_of(ref) != k:
                    raise ValueError(f"plugins.{k}.parts: {ref!r} isn't a part of {k} (\"{k}:<name>\")")
                if not isinstance(info, Mapping) or any(x not in ("title", "fallback") for x in info):
                    raise ValueError(f"plugins.{k}.parts.{ref} must be an object {{title, fallback}}, not {info!r}")
                rec["parts"][ref] = {x: _text(info[x], f"plugins.{k}.parts.{ref}.{x}") for x in ("title", "fallback")
                                     if x in info}
        out[k] = rec
    return out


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


def record(used: Mapping[str, Any], saved: Mapping[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """The resolved view's `plugins`: each plugin a part of it comes from, as it is here (version,
    name, homepage, the parts' titles and fallbacks), or, when it isn't here, as the view was saved."""
    out = {}
    for pid in sorted(used):
        refs = [name for _, name in used[pid]]
        if pid in PLUGINS:
            name, version = PLUGINS[pid]
            rec: Dict[str, Any] = {"version": version, "name": name}
            if HOMEPAGES.get(pid):
                rec["homepage"] = HOMEPAGES[pid]
            parts = {ref: dict(PART_INFO[ref]) for ref in refs if ref in PART_INFO}
        elif pid in saved:
            rec = {k: v for k, v in saved[pid].items() if k != "parts"}
            had = saved[pid].get("parts") or {}
            parts = {ref: dict(had[ref]) for ref in refs if ref in had}
        else:
            continue
        if parts:
            rec["parts"] = parts
        out[pid] = rec
    return out


def say_versions(used: Mapping[str, List[Tuple[str, str]]], saved: Mapping[str, Dict[str, Any]],
                 warn: Callable[[str], None]) -> None:
    """The notes about the plugins of a view: missing here, another version, another major version."""
    for pid, parts in used.items():
        names = ", ".join(f"{what} {name!r}" for what, name in parts)
        here = PLUGINS.get(pid)
        if here is None:
            continue                                  # each missing part says so where it is checked
        if pid in saved and saved[pid]["version"] != here[1]:
            warn(f"this view's {names} {'is' if len(parts) == 1 else 'are'} drawn with {named(pid)}; the view was "
                 f"saved with {saved[pid]['version']}, which may have drawn {'it' if len(parts) == 1 else 'them'} differently")


def needs(name: str, saved: Mapping[str, Dict[str, Any]]) -> str:
    """The plugin a part comes from, in words, as the view records it: "LBD Demo 0.1.0" (its id
    when the view doesn't record its name)."""
    pid = plugin_of(name) or name
    rec = saved.get(pid) or OFF.get(pid) or {}
    return " ".join(x for x in (rec.get("name") or pid, rec.get("version")) if x)


def title_of(name: str, saved: Mapping[str, Dict[str, Any]]) -> str:
    """A part's title as the view records it (its name when it doesn't)."""
    pid = plugin_of(name) or name
    return next((rec["parts"][name]["title"] for rec in (saved.get(pid) or {}, OFF.get(pid) or {})
                 if (rec.get("parts") or {}).get(name, {}).get("title")), name)


def fallback_of(name: str, saved: Mapping[str, Dict[str, Any]]) -> Optional[str]:
    """The LBD plot type a plugin's plot type is drawn as where the plugin isn't, as the view
    records it; None when the view doesn't record one LBD has (a view of plan 30)."""
    pid = plugin_of(name) or name
    fallback = ((saved.get(pid) or {}).get("parts") or {}).get(name, {}).get("fallback")
    return fallback if fallback in kinds.KINDS and plugin_of(fallback) is None else None


def missing(what: str, name: str, saved: Mapping[str, Dict[str, Any]], undo: str) -> str:
    """The words for a plugin's part that isn't drawn here (plan 35 §19a): "This view uses the plot
    type 'Polar (demo)' of the plugin LBD Demo 0.1.0 (not here). Get it from <homepage>, or ask
    whoever made the file. <Undo> (<how to load it>)." Without a homepage: "Ask whoever made the file.".
    One that is there but turned off (LBD Viewer): "… of the plugin LBD Demo 0.1.0, which is turned
    off. <Undo> (turn it on in Settings → Plugins to draw it)."."""
    pid = plugin_of(name) or name
    if pid in OFF:
        return (f"This view uses the {what} '{title_of(name, saved)}' of the plugin {needs(name, saved)}, which is turned off. "
                f"{undo[:1].upper() + undo[1:]} (turn it on in Settings → Plugins to draw it).")
    homepage = (saved.get(pid) or {}).get("homepage")
    get = f"Get it from {homepage}, or ask whoever made the file." if homepage else "Ask whoever made the file."
    return (f"This view uses the {what} '{title_of(name, saved)}' of the plugin {needs(name, saved)} (not here). {get} "
            f"{undo[:1].upper() + undo[1:]} ({hint(pid)}).")
