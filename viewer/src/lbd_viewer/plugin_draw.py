"""The plugin drawing worker: figures whose view uses plugins' drawing parts (plan 30, §0.1, 1b).

A figure is one matplotlib drawing, so the drawing parts of several plugins (one's plot type,
another's axis format) must meet in one process. LBD's own drawing and preview workers
(`workers.py`, `previews.py`) never load a plugin, so a plugin can't break a built-in figure;
a figure whose saved view names plugins (the view's `plugins` record, `{id: version}`) is drawn
here instead:

- `DrawWorkers.run(plugins, task, *args, limit=, what=)` runs a drawing task (as
  `workers.Pool.run`; e.g. `workers.draw_figure`) in a worker process that has loaded **exactly**
  those plugins' drawing hooks (plot types, drawing additions, axis formats, plot options) and
  nothing else: one pool per set of plugins, started on first use, ended after `IDLE_AFTER` s
  without work or when one of its plugins is turned off (`end`).
- Before a plugin's code is imported the worker installs the file watcher (as a plugin's own
  worker: plugin_worker.Watch), and puts each plugin's folder on `sys.path` (after LBD's own
  packages). So the packages the plugins installed in their folders meet in one process: plugins
  whose folders hold different versions of one package, or one module from two packages, are
  refused together (`_refuse_clashes`).
- The hooks are registered where `lp.plot` finds them after `lbd.plugins.use` (`lbd.plugins.using`),
  so a script and the viewer draw the same figure.
- A failure in a plugin's code (its file in the traceback) becomes a `PluginFailure` naming that
  plugin; a crash or a time limit names **every** plugin loaded in the process (any of them may
  be the cause). LBD's own errors (a wrong view, an unknown value) stay LBD's.
- **Previews never load plugins** (research 04 §4.2): previews.py never uses this module; such
  files preview without their saved view.
- **Explore** (plan 35 §19a.6): the plot types of the plugins that are on are offered in Explore
  too (`declare` registers their Explore classes, kinds/plugin_types.py); each picture is drawn here
  (`explore_picture`): the plugin's whole figure, or with plain data axes only the plot box, which
  the session puts in its own axes.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import plugin_host as ph
from . import workers

IDLE_AFTER = 600.0       # a drawing worker without work for 10 min ends


def needs(spec: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """The plugins a view's parts come from (`{id: version}`): none, and LBD's own workers draw it."""
    record = (spec or {}).get("plugins") if isinstance(spec, dict) else None
    if not isinstance(record, dict):
        return {}
    # plan 35: each plugin's record is {version, name, homepage, parts}; plan 30's was the version
    return {pid: (entry if isinstance(entry, str) else str(entry.get("version")))
            for pid, entry in record.items() if isinstance(entry, (str, dict))}


def said(category: type) -> bool:
    """Whether a drawing's warning (a worker's `Result.warnings`) is said on the page: LBD's own
    (LBDWarning) and a plugin's (PluginWarning: run_task names the plugin when it is known)."""
    import lbd
    from lbd.plugins import PluginWarning

    return issubclass(category, (lbd.LBDWarning, PluginWarning))


# ---- inside the drawing worker -------------------------------------------------------------------

_loaded: Dict[str, Any] = {}             # plugin id -> its Found, loaded in this process
_folders: Dict[str, List[str]] = {}      # plugin id -> the folders of its code (to tell whose a failure is)
_watch: Any = None


def _config_dir() -> Path:
    from lbd.plot.presets import config_dir

    return config_dir()


def _others_places() -> List[Path]:
    """LBD's default settings and local data folders when this viewer has scratch settings
    (LBD_CONFIG_DIR): the user's own viewer's, which this one doesn't draw with (recheck N1)."""
    from lbd.plugins.cli import _same_folder

    defaults = ph.default_places()
    return [] if _same_folder(str(_config_dir()), defaults[0]) else defaults[:2]


def _names(plugins: Sequence[Any]) -> str:
    return ", ".join(f"{f.name} {f.version}" for f in plugins)


def _load(plugins: Sequence[Any], data_folders: List[str]) -> None:
    """This worker's plugins, loaded once: the file watcher first, then each plugin's drawing hooks."""
    global _watch
    import importlib
    import warnings

    from lbd.plugins import PluginWarning, using
    from lbd.plugins.manifest import DRAWING_KINDS

    from .plugin_worker import Watch

    if _watch is None:
        _watch = Watch(_names(plugins), folders=data_folders,
                       network=all(f.manifest.declares.network.uses for f in plugins),
                       on_refused=lambda path, how, message: warnings.warn(f"{message} (while drawing)", PluginWarning),
                       on_network=lambda address: warnings.warn(
                           f"a plugin of this figure ({_names(plugins)}) connected to {address} without "
                           f"declaring internet use", PluginWarning))
        # the records of running viewers, with their tokens, aren't read here either (review 30h #2),
        # nor connected to; LBD draws in this process with its settings, so only the records and,
        # with scratch settings, LBD's default settings and data (the user's own viewer, recheck N1)
        _watch.set_lbd([str(p) for p in ph.viewer_record() + _others_places()],
                       records=ph.viewer_ports(_config_dir())["records"],
                       marks=ph.viewer_ports(_config_dir())["marks"])
        _watch.install()
    else:
        _watch.set_folders(data_folders, [])
    for f in plugins:
        if f.id in _loaded:
            continue
        for p in (f.path_entry, getattr(f, "packages", None)):
            if p and str(p) not in sys.path:
                sys.path.append(str(p))
        hooks: Dict[str, Any] = {}
        try:
            for kind in DRAWING_KINDS:
                for c in getattr(f.manifest.contributions, kind):
                    hooks[f"{kind}/{f.id}:{c.name}"] = using._load(f, c.function)
        except using.PluginUnavailable as e:
            raise ph.PluginFailure(f"{f.name} {f.version} failed to load: {e}", plugin=f.id, name=f.name,
                                   version=f.version, title="drawing", kind="load") from None
        folders = set()
        for fn in hooks.values():
            top = sys.modules.get(fn.__module__.split(".")[0])
            for p in getattr(top, "__path__", None) or [os.path.dirname(getattr(top, "__file__", "") or "")]:
                if p:
                    folders.add(os.path.normcase(os.path.abspath(p)))
        using._HOOKS.update(hooks)               # where lp.plot finds them, as after lbd.plugins.use
        using._USED[f.id] = f
        if hooks:
            using.register_parts(f)              # and its parts in lbd.plot's places (plan 30, 3c)
        _loaded[f.id] = f
        _folders[f.id] = sorted(folders)
    importlib.invalidate_caches()


def _owner_of(filename: Any) -> Optional[str]:
    """The plugin whose code is in the file `filename`, or None."""
    if not filename:
        return None
    file = os.path.normcase(os.path.abspath(str(filename)))
    for pid, folders in _folders.items():
        if any(file.startswith(d + os.sep) for d in folders):
            return pid
    return None


def _owner(e: BaseException) -> Optional[str]:
    """The plugin whose code raised `e` (the innermost of its files in the traceback), or None."""
    tb, owner = e.__traceback__, None
    while tb is not None:
        owner = _owner_of(tb.tb_frame.f_code.co_filename) or owner
        tb = tb.tb_next
    return owner


def _said_again(caught: List[Any]) -> None:
    """The warnings the task raised, warned again for the viewer: LBD's own as they are; a plugin's
    (a PluginWarning, or any warning from a plugin's file) as a PluginWarning that starts with the
    plugin's name and version when it is known whose it is (the viewer writes it into that plugin's
    log, and into every loaded plugin's log otherwise: drawing_lines)."""
    import warnings

    import lbd
    from lbd.plugins import PluginWarning

    for w in caught:
        category, text = w.category, str(w.message)
        owner = _owner_of(w.filename)
        if not issubclass(category, lbd.LBDWarning) and (owner is not None or issubclass(category, PluginWarning)):
            f = _loaded.get(owner) if owner is not None else None
            prefix = f"{f.name} {f.version}: " if f is not None else ""
            text = text if text.startswith(prefix) else prefix + text
            category = category if issubclass(category, PluginWarning) else PluginWarning    # (a PluginNote stays one)
        warnings.warn_explicit(text, category, w.filename, w.lineno)


def _in_log(logged: bool, e: "ph.PluginFailure") -> "ph.PluginFailure":
    """`e`, marked as said in its plugins' logs already when it is (the server doesn't write it in
    viewer.log too)."""
    e.in_plugin_log = logged
    return e


def run_task(plugins: List[Any], data_folders: List[str], task: Callable[..., Any], args: tuple,
             kwargs: Dict[str, Any]) -> Any:
    """In the drawing worker: load the plugins (once), then run the task. A failure in a plugin's
    code is said as that plugin's: its PluginError in its own words, any other exception as a fault
    with its traceback."""
    import warnings

    from lbd.plugins import PluginError

    caught: List[Any] = []
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            _load(plugins, data_folders)
            return task(*args, **kwargs)
    except ph.PluginFailure:
        raise
    except Exception as e:
        owner = _owner(e)
        if owner is None and isinstance(e, PluginError) and len(plugins) == 1:
            owner = plugins[0].id
        if owner is None:
            raise                                       # LBD's own (a wrong view, …): said as it is
        f = _loaded.get(owner) or next(p for p in plugins if p.id == owner)
        named = dict(plugin=f.id, name=f.name, version=f.version, title="drawing")
        if isinstance(e, PluginError):                  # the plugin's refusal: its words, as they are
            raise ph.PluginFailure(f"{f.name} {f.version}: {e}", kind="error", **named) from None
        import traceback

        raise ph.PluginFailure(f"{f.name} {f.version} failed while drawing: {type(e).__name__}: "
                               f"{str(e).rstrip('.')}. It is a problem in the plugin, not in LBD or your data.",
                               kind="fault", traceback="".join(traceback.format_exception(e)).rstrip(),
                               **named) from None
    finally:
        _said_again(caught)                             # (after the task: the worker records them)


# ---- in the viewer -------------------------------------------------------------------------------


def _installed_folder(found: Any) -> Optional[str]:
    """Where LBD installed packages for the plugin: its folder in LBD's plugin folder, or beside it
    for an added project folder (`Found.packages`); None for any other."""
    if getattr(found, "source", None) == "folder" and getattr(found, "path_entry", None):
        return str(found.path_entry)
    return str(found.packages) if getattr(found, "packages", None) else None


def packages_in(found: Any) -> Dict[str, str]:
    """{package: version} of the packages LBD installed for a plugin (`_installed_folder`), without
    the plugin itself; none for a plugin without such a folder."""
    import importlib.metadata as md

    from packaging.utils import canonicalize_name

    folder = _installed_folder(found)
    if folder is None:
        return {}
    out = {}
    for dist in md.distributions(path=[folder]):
        name = dist.metadata["Name"]
        if name and str(canonicalize_name(name)) != str(canonicalize_name(found.distribution)):
            out[str(canonicalize_name(name))] = dist.version
    return out


def modules_in(found: Any) -> Dict[str, Tuple[str, str]]:
    """{module: (package, version)} of every package in a plugin's folder, the plugin's own too
    (`plugin_install.module_names` of each one's RECORD: `PIL`, `utils`, `mpl_toolkits.basemap`);
    none for a plugin without a folder of its own."""
    import importlib.metadata as md

    from packaging.utils import canonicalize_name

    from .plugin_install import module_names

    folder = _installed_folder(found)
    if folder is None:
        return {}
    out = {}
    for dist in md.distributions(path=[folder]):
        name = str(canonicalize_name(dist.metadata["Name"] or "?"))
        for module in module_names([f.as_posix() for f in dist.files or ()]):
            out[module] = (name, dist.version)
    return out


def _refuse_clashes(plugins: Sequence[Any], what: str) -> None:
    """One process puts every plugin's folder on `sys.path`, so a module two of them installed is
    imported once, from the first folder: plugins whose folders hold different versions of one
    package, or one module from different packages (`PIL` from pillow and from pillow-simd, two
    helper modules named `utils`), aren't drawn together (PluginFailure, naming them), rather than
    one running against code it wasn't installed with. The same package at the same version in
    two folders is the same code: drawn together."""
    held: Dict[str, List[Tuple[str, Any]]] = {}
    for f in plugins:
        for name, version in packages_in(f).items():
            held.setdefault(name, []).append((version, f))
    clashes = [f"{name} ({', '.join(f'{f.name} has {v}' for v, f in pairs)})"
               for name, pairs in sorted(held.items()) if len({v for v, _ in pairs}) > 1]
    modules: Dict[str, List[Tuple[Tuple[str, str], Any]]] = {}
    for f in plugins:
        for module, source in modules_in(f).items():
            modules.setdefault(module, []).append((source, f))
    clashed = {name for name, pairs in held.items() if len({v for v, _ in pairs}) > 1}
    clashes += [f"{module} ({', '.join(f'{f.name} has it from {s[0]} {s[1]}' for s, f in pairs)})"
                for module, pairs in sorted(modules.items())
                if len({s for s, _ in pairs}) > 1 and not {s[0] for s, _ in pairs} <= clashed]
    if clashes:
        first = plugins[0]
        raise ph.PluginFailure(f"{what} can't be drawn: it uses {_names(plugins)}, which installed different versions "
                               f"of {'; '.join(clashes)}, and one drawing process can load only one of them. Turn one "
                               f"of these plugins off, or ask their authors for versions that agree.",
                               plugin=first.id, name=", ".join(f.name for f in plugins), version=first.version,
                               title=what, kind="load")


class DrawWorkers:
    """The plugin drawing workers: one pool (one process) per set of plugins a view names."""

    def __init__(self, data_folders: Callable[[], List[str]] = lambda: [], warm: bool = True,
                 questions: Optional[ph.CrashQuestions] = None, idle_after: float = IDLE_AFTER,
                 clock: Callable[[], float] = time.monotonic, logs: Callable[[], Any] = lambda: None,
                 new_call_id: Callable[[], Optional[int]] = lambda: None):
        """`logs`: the plugins' logs (plugin_log.PluginLogs, or None): each drawing is a call in the
        log of every plugin loaded for it (asked, worked or failed with the traceback, warnings),
        with a call id from `new_call_id` (the failure carries it: Show in Output)."""
        self.data_folders, self.warm, self.questions = data_folders, warm, questions
        self.idle_after, self.clock = idle_after, clock
        self.logs, self.new_call_id = logs, new_call_id
        self._pools: Dict[Tuple[Tuple[str, str, str], ...], Tuple[workers.Pool, List[float]]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(plugins: Sequence[Any]) -> Tuple[Tuple[str, str, str], ...]:
        return tuple(sorted((f.id, f.version, str(f.path_entry)) for f in plugins))

    def run(self, plugins: Sequence[Any], task: Callable[..., Any], *args: Any, limit: Optional[float],
            what: str = "the figure", on_progress: Any = None, stop: Any = None, drop_if: Any = None,
            **kwargs: Any) -> workers.Result:
        """Run `task(*args, **kwargs)` in the drawing worker of exactly `plugins` (lbd.plugins'
        `Found`s, usable). Its value and warnings, or its error: a crash or time limit is a
        PluginCrashed / PluginTimeout naming every plugin loaded."""
        plugins = sorted(plugins, key=lambda f: f.id)
        if not plugins:
            raise ValueError("a figure without plugins is drawn by LBD's own workers (workers.shared())")
        key = self._key(plugins)
        _refuse_clashes(plugins, what)
        with self._lock:
            pool, used = self._pools.get(key) or (None, None)
            if pool is None:
                pool, used = workers.Pool(size=1, warm=self.warm), [self.clock()]
                self._pools[key] = (pool, used)
            used[0] = self.clock()
        first = plugins[0]
        call_id = self._call_id()
        named = dict(plugin=first.id, name=", ".join(f.name for f in plugins), version=first.version, title=what,
                     plugins=[(f.id, f.name, f.version) for f in plugins], call_id=call_id)
        self._line(plugins, call_id, "Info", f"asked: drawing {what}")
        started = time.monotonic()

        def took() -> str:
            return f"{time.monotonic() - started:.3g} s"

        try:
            r = pool.run(run_task, list(plugins), [str(p) for p in self.data_folders()], task, args, kwargs,
                         limit=limit, what=what, on_progress=on_progress, stop=stop, drop_if=drop_if)
        except workers.TaskTimeout as e:
            q = self._ask(plugins, f"drawing {what} took longer than {e.limit:g} s")
            logged = self._line(plugins, call_id, "Error", f"failed (timeout): stopped after {e.limit:g} s")
            raise _in_log(logged, ph.PluginTimeout(f"Drawing {what} with {_names(plugins)} took longer than {e.limit:g} s "
                                           f"and was stopped. One of these plugins may be the cause; LBD is fine and "
                                           f"your data is unchanged.", kind="timeout", question=q, **named)) from None
        except workers.WorkerCrashed as e:
            if pool.ended_busy:                  # LBD ended it: one of its plugins was turned off or removed
                raise ph.PluginStopped(f"Drawing {what} with {_names(plugins)} was stopped: a plugin of it was turned "
                                       f"off, updated or removed. Draw it again.", kind="stopped", **named) from None
            q = self._ask(plugins, f"its drawing process ended (exit code {e.exitcode})")
            logged = self._line(plugins, call_id, "Error", f"failed (crash) after {took()}: its drawing process "
                                                           f"ended (exit code {e.exitcode})")
            raise _in_log(logged, ph.PluginCrashed(f"Drawing {what} with {_names(plugins)} stopped unexpectedly (exit code "
                                           f"{e.exitcode}). One of these plugins may be the cause; LBD is fine and "
                                           f"your data is unchanged.", kind="crash", question=q, **named)) from None
        except ph.PluginFailure as e:                  # one plugin's (run_task): in its log, with the call
            e.call_id = call_id
            whose = [f for f in plugins if f.id == e.plugin] or plugins
            e.in_plugin_log = self._line(whose, call_id, "Warning" if e.kind == "error" else "Error",
                                         f"failed ({e.kind}) after {took()}: {e}", e.traceback)
            raise
        except BaseException as e:                     # LBD's own (a wrong view, memory): not the plugins'
            self._line(plugins, call_id, "Info", f"not drawn after {took()}: {e}")
            raise
        finally:
            used[0] = self.clock()
        self.drawing_lines(plugins, call_id, r.warnings)
        self._line(plugins, call_id, "Info", f"worked in {took()}")
        return r

    def drawing_lines(self, plugins: Sequence[Any], call_id: Optional[int], said: Sequence[Tuple[type, str]]) -> None:
        """The plugins' warnings of a drawing (run_task's PluginWarnings) in their logs: in the log of
        the plugin a warning starts with the name of, else in every loaded plugin's. A note about a
        drawing (PluginNote) is information there, not a warning: it doesn't count in Output's ⚠."""
        from lbd.plugins import PluginNote, PluginWarning

        for category, text in said:
            if issubclass(category, PluginWarning):
                whose = [f for f in plugins if text.startswith(f"{f.name} {f.version}: ")] or list(plugins)
                note = issubclass(category, PluginNote)
                self._line(whose, call_id, "Info" if note else "Warning", f"{'noted' if note else 'warned'}: {text}")

    def _call_id(self) -> Optional[int]:
        try:
            return self.new_call_id()
        except Exception:                               # noqa: BLE001 - no number: the lines have none
            return None

    def _line(self, plugins: Sequence[Any], call_id: Optional[int], level: str, text: str, detail: str = "") -> bool:
        """LBD's line about a drawing in each of these plugins' logs (never data values); True if
        it is in their logs."""
        try:
            logs = self.logs()
            for f in plugins if logs is not None else ():
                logs.lbd_line(f.id, f.version, call_id, level, text, detail)
            return logs is not None and len(plugins) > 0
        except Exception:                               # noqa: BLE001 - a log that fails mustn't stop the figure
            import logging

            logging.getLogger(__name__).exception("writing a plugin's log line")
            return False

    def _ask(self, plugins: Sequence[Any], what: str) -> Optional[int]:
        """The crash question, when one plugin was loaded (with several, which one is unknown)."""
        if self.questions is None or len(plugins) != 1:
            return None
        f = plugins[0]
        q = self.questions.crashed(f.id, f.name, f.version, what)
        return q.id if q is not None else None

    def draw_figure(self, plugins: Sequence[Any], *args: Any, limit: Optional[float], what: str) -> workers.Result:
        """`workers.draw_figure` (a Figure picture or export) in the drawing worker of `plugins`."""
        return self.run(plugins, workers.draw_figure, *args, limit=limit, what=what)

    def processes(self) -> List[Tuple[str, ...]]:
        """The plugin sets with a drawing pool now (their ids)."""
        with self._lock:
            return [tuple(k[0] for k in key) for key in self._pools]

    def end(self, plugin_id: str) -> None:
        """End every drawing worker that loaded `plugin_id` (turned off, removed, updated), a busy
        one too: its figure is stopped (PluginStopped), so no process of the plugin is left."""
        with self._lock:
            keys = [k for k in self._pools if any(p[0] == plugin_id for p in k)]
            pools = [self._pools.pop(k)[0] for k in keys]
        for pool in pools:
            pool.close(end_busy=True)

    def end_idle(self) -> int:
        """End the drawing workers without work for `idle_after` s; how many."""
        now = self.clock()
        with self._lock:
            keys = [k for k, (_, used) in self._pools.items() if now - used[0] >= self.idle_after]
            pools = [self._pools.pop(k)[0] for k in keys]
        for pool in pools:
            pool.close()
        return len(pools)

    def close(self) -> None:
        with self._lock:
            pools = [p for p, _ in self._pools.values()]
            self._pools.clear()
        for pool in pools:
            pool.close()


# ---- the viewer: which figures go to a drawing worker (plan 30, 3c) --------------------------------
#
# The server never runs a plugin's code, but it resolves views (the Figure page's controls, the
# values a figure reads): the drawing parts of the plugins that are on are put into lbd.plot's places
# from their manifests (`lbd.plot.plugin_parts.add`, no code), and taken out when a plugin is turned
# off. A figure whose view uses parts of plugins that are on is drawn by `shared()`'s drawing worker
# of exactly those plugins; any other figure by LBD's own workers (a part of a plugin that isn't on
# is then said and not drawn).

_viewer: Dict[str, Any] = {"plugins": None, "declared": {}, "key": None}
_viewer_lock = threading.RLock()
_shared: Optional[DrawWorkers] = None


def attach(plugins: Any) -> None:
    """The viewer's plugins (plugin_state.Plugins): their drawing parts are declared in this process
    as they are turned on and off; their drawing workers end with their other processes."""
    from lbd.plot import plugin_parts

    plugin_parts.in_viewer()
    forget()
    with _viewer_lock:
        _viewer.update(plugins=plugins, key=None)
    if plugins is not None:
        plugins.on_end.append(end)
        plugins.on_close.append(lambda: (forget(), close_shared()))


def forget() -> None:
    """The parts declared in this process taken out (the viewer stops, or another one starts here)."""
    from lbd.plot import plugin_parts

    with _viewer_lock:
        for pid in list(_viewer["declared"]):
            plugin_parts.remove(pid)
        plugin_parts.OFF.clear()
        _viewer.update(plugins=None, declared={}, off={}, key=None)


def end(plugin_id: str) -> None:
    """A plugin's processes end (turned off, removed): its drawing workers too."""
    with _viewer_lock:
        pool = _shared
    if pool is not None:
        pool.end(plugin_id)


def _drawing(found: Any) -> bool:
    from lbd.plugins.manifest import DRAWING_KINDS

    return found.usable and any(getattr(found.manifest.contributions, k) for k in (*DRAWING_KINDS, "style_presets"))


def draw_explore(path: str, spec: Dict[str, Any], style: Any, size: Tuple[int, int], dpi: float,
                 box: Optional[Tuple[int, int, int, int]], xlim: Any, ylim: Any) -> Any:
    """In the drawing worker: an Explore picture of a plugin's plot type (RGBA, uint8). `spec`: the
    session's resolved view; `size`: the panel's picture in pixels at `dpi`. `box` None: the whole
    figure at that size. `box` (left, top, width, height, pixels from the top left): only the plot
    box, the axes put there with limits `xlim`, `ylim` and without their frame, ticks and labels
    (LBD's session draws those), the rest transparent."""
    import lbd
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from lbd.plot import plugin_parts, render as rnd

    plugin_parts.in_viewer()
    header = rnd.flat(rnd.file_header(path))         # with the values plugins keep in the file (plan 35 §9)
    d = rnd.flat(rnd.file_values(path, rnd.needed_values(header, spec)))
    w, h = size
    with rnd.RENDER_LOCK, matplotlib.rc_context(style.to_rcparams()):
        fig = Figure(figsize=(w / dpi, h / dpi), dpi=dpi, layout="constrained")
        FigureCanvasAgg(fig)
        fig, ax = rnd.build_figure(d, spec, style, fig=fig)
        if box is not None:
            left, top, bw, bh = box
            fig.set_layout_engine("none")
            ax.set_position([left / w, 1 - (top + bh) / h, bw / w, bh / h])
            ax.set_xlim(*xlim)
            ax.set_ylim(*ylim)
            ax.set_axis_off()
            fig.patch.set_alpha(0)
            ax.patch.set_alpha(0)
        fig.canvas.draw()
        rgba = np.asarray(fig.canvas.buffer_rgba())
        if box is not None:
            rgba = rgba[top:top + bh, left:left + bw]
        return np.ascontiguousarray(rgba)


def explore_picture(path: Any, spec: Dict[str, Any], style: Any, size: Tuple[int, int], dpi: float,
                    box: Optional[Tuple[int, int, int, int]], xlim: Any, ylim: Any) -> Any:
    """In the viewer: an Explore picture of a plugin's plot type, drawn by the drawing worker of the
    plugins the view uses (`draw_explore`). Its warnings are left out (Explore says the view's own)."""
    plugins = for_figure(spec)
    if not plugins:
        from .explore import ExploreError

        raise ExploreError(f"the plot type {spec.get('kind')!r} isn't available here: its plugin is off or "
                           "removed. Choose another plot type")
    r = shared().run(plugins, draw_explore, str(path), spec, style, size, dpi, box, xlim, ylim,
                     limit=workers_limit(), what=f"the Explore picture of {Path(path).name}")
    return r.value


def workers_limit() -> float:
    from .server import RENDER_LIMIT

    return RENDER_LIMIT


def draw_sample(sample: str, view: Dict[str, Any], style: Any, creator: str) -> Any:
    """In the drawing worker: a built-in sample figure with a view's parts (the Styles page's Show
    every part, plan 30 3c); answered as `render_dataset` answers (svg, resolved view)."""
    from lbd.plot import plugin_parts, render as rnd, samples

    plugin_parts.in_viewer()
    return rnd.render_dataset(samples.sample(sample), view, style, fmt="svg", display=True, creator=creator)


def declare() -> Dict[str, Any]:
    """The drawing parts of the plugins that are on, put into lbd.plot's places in this process (and
    those of plugins no longer on taken out). Returns the plugins declared, by id. Cheap when
    nothing changed (the plugins' revision and their list)."""
    from lbd.plot import plugin_parts

    with _viewer_lock:
        plugins = _viewer["plugins"]
        if plugins is None or not plugins.enabled:
            on: Dict[str, Any] = {}
        else:
            found = plugins.found()
            key = (plugins.revision, id(getattr(plugins, "_found", None)))
            if key == _viewer["key"]:
                return dict(_viewer["declared"])
            on = {}
            for pid in dict.fromkeys(f.id for f in found):
                f = plugins.get(pid)
                if plugins.is_on(f) and _drawing(f):
                    on[pid] = f
            _viewer["key"] = key
            _viewer["off"] = {f.id: plugin_parts.off_record(f.name, f.version, f.id, f.manifest.contributions)
                              for f in (plugins.get(pid) for pid in dict.fromkeys(f.id for f in found))
                              if f.usable and not plugins.is_on(f) and _drawing(f)}
            plugin_parts.in_viewer(_viewer["off"])
        declared = _viewer["declared"]
        for pid, f in list(declared.items()):
            if pid not in on or (on[pid].version, on[pid].where) != (f.version, f.where):
                plugin_parts.remove(pid)
                _explore_types(f, add=False)
                del declared[pid]
                end(pid)
        for pid, f in on.items():
            if pid not in declared:
                import lbd

                from . import log

                try:
                    notes = plugin_parts.add(f.id, f.name, f.version, f.manifest.contributions, f.where.parent,
                                             homepage=f.metadata.get("homepage"))
                except Exception as e:        # noqa: BLE001 - one plugin's parts mustn't break LBD's pages
                    plugin_parts.remove(pid)  # (add takes out what it registered; this in any case)
                    text = (f"its drawing parts can't be offered and are left out: {e}. It is a problem in the "
                            "plugin (tell its author); its other parts work as before.")
                    say = getattr(plugins, "_log", None)
                    if say is not None:                # its own log, and LBD's as a record (said once)
                        say(f, "Warning", text, record=True)
                    else:
                        log.write("Warning", f"{f.name} {f.version}: {text}", cause=lbd.io.A_PLUGIN)
                    continue
                for note in notes:
                    log.write("Warning", note, cause=lbd.io.A_PLUGIN)
                _explore_types(f, add=True)
                declared[pid] = f
        return dict(declared)


def turned_off() -> Dict[str, Any]:
    """The plugins with drawing parts that are added but turned off, by id, as a view records one
    (`plugin_parts.off_record`): a view that uses one is told to turn it on, not to get it."""
    declare()
    with _viewer_lock:
        return dict(_viewer.get("off") or {})


def _explore_types(found: Any, add: bool) -> None:
    """A plugin's plot types in Explore's Plot type menu (plan 35 §19a.6), or taken out of it."""
    from .kinds import plugin_types, register, unregister

    for c in found.manifest.contributions.plot_types:
        unregister(f"{found.id}:{c.name}")
        if add:
            register(plugin_types.interaction_for(found.id, f"{found.name} {found.version}", c))


def for_figure(*views: Any) -> List[Any]:
    """The plugins (on, usable) whose drawing parts the views use: a figure that has some is drawn in
    their drawing worker. The views: the one asked for and the file's saved view."""
    from lbd.plot import plugin_parts

    declared = declare()
    wanted: Dict[str, None] = {}
    for view in views:
        if isinstance(view, dict):
            wanted.update(dict.fromkeys(plugin_parts.parts_of(view)))
    return [declared[pid] for pid in wanted if pid in declared]


def shared() -> DrawWorkers:
    """The viewer's plugin drawing workers (made on first use; idle ones end after IDLE_AFTER)."""
    global _shared
    with _viewer_lock:
        if _shared is None:
            plugins = _viewer["plugins"]
            folders = (lambda: plugins._data_folders()) if plugins is not None else (lambda: [])
            # a crash of a figure with one plugin asks the crash question, as its own process does
            host = plugins.host if plugins is not None and plugins.enabled else None
            _shared = DrawWorkers(data_folders=folders, questions=getattr(host, "questions", None),
                                  logs=(lambda: plugins.logs) if plugins is not None else (lambda: None),
                                  new_call_id=host.new_call_id if host is not None else (lambda: None))
            threading.Thread(target=_end_idle, args=(_shared,), daemon=True, name="lbd-plugin-draw-idle").start()
        return _shared


def _end_idle(pool: DrawWorkers) -> None:
    while True:
        time.sleep(60)
        with _viewer_lock:
            if _shared is not pool:
                return
        pool.end_idle()


def close_shared() -> None:
    """The viewer stops: every drawing worker ends."""
    global _shared
    with _viewer_lock:
        pool, _shared = _shared, None
    if pool is not None:
        pool.close()
