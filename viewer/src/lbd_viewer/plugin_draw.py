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
  whose folders hold different versions of one package are refused together (`_refuse_clashes`).
- The hooks are registered where `lp.plot` finds them after `lbd.plugins.use` (`lbd.plugins.using`),
  so a script and the viewer draw the same figure.
- A failure in a plugin's code (its file in the traceback) becomes a `PluginFailure` naming that
  plugin; a crash or a time limit names **every** plugin loaded in the process (any of them may
  be the cause). LBD's own errors (a wrong view, an unknown value) stay LBD's.
- **Previews never load plugins** (research 04 §4.2): previews.py never uses this module; such
  files preview without their saved view.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import plugin_host as ph
from . import workers

IDLE_AFTER = 600.0       # a drawing worker without work for 10 min ends


def needs(spec: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """The plugins a view's parts come from (`{id: version}`): none, and LBD's own workers draw it."""
    record = (spec or {}).get("plugins") if isinstance(spec, dict) else None
    return dict(record) if isinstance(record, dict) else {}


# ---- inside the drawing worker -------------------------------------------------------------------

_loaded: Dict[str, Any] = {}             # plugin id -> its Found, loaded in this process
_folders: Dict[str, List[str]] = {}      # plugin id -> the folders of its code (to tell whose a failure is)
_watch: Any = None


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
        _watch.install()
    else:
        _watch.set_folders(data_folders, [])
    for f in plugins:
        if f.id in _loaded:
            continue
        if f.path_entry and str(f.path_entry) not in sys.path:
            sys.path.append(str(f.path_entry))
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


def _owner(e: BaseException) -> Optional[str]:
    """The plugin whose code raised `e` (the innermost of its files in the traceback), or None."""
    tb, owner = e.__traceback__, None
    while tb is not None:
        file = os.path.normcase(os.path.abspath(tb.tb_frame.f_code.co_filename))
        for pid, folders in _folders.items():
            if any(file.startswith(d + os.sep) for d in folders):
                owner = pid
        tb = tb.tb_next
    return owner


def run_task(plugins: List[Any], data_folders: List[str], task: Callable[..., Any], args: tuple,
             kwargs: Dict[str, Any]) -> Any:
    """In the drawing worker: load the plugins (once), then run the task. A failure in a plugin's
    code is said as that plugin's."""
    _load(plugins, data_folders)
    try:
        return task(*args, **kwargs)
    except ph.PluginFailure:
        raise
    except Exception as e:
        owner = _owner(e)
        if owner is None:
            raise                                   # LBD's own (a wrong view, …): said as it is
        import traceback

        f = _loaded[owner]
        raise ph.PluginFailure(f"{f.name} {f.version} failed while drawing: {type(e).__name__}: {e}. It is a "
                               f"problem in the plugin, not in LBD or your data.", plugin=f.id, name=f.name,
                               version=f.version, title="drawing", kind="fault",
                               traceback="".join(traceback.format_exception(e)).rstrip()) from None


# ---- in the viewer -------------------------------------------------------------------------------


def packages_in(found: Any) -> Dict[str, str]:
    """{package: version} of the packages in a plugin's folder besides the plugin itself (those
    it installed there: plugin_install.py); none for a plugin without a folder of its own."""
    import importlib.metadata as md

    from packaging.utils import canonicalize_name

    if not getattr(found, "path_entry", None) or getattr(found, "source", None) != "folder":
        return {}
    out = {}
    for dist in md.distributions(path=[str(found.path_entry)]):
        name = dist.metadata["Name"]
        if name and str(canonicalize_name(name)) != str(canonicalize_name(found.distribution)):
            out[str(canonicalize_name(name))] = dist.version
    return out


def _refuse_clashes(plugins: Sequence[Any], what: str) -> None:
    """One process puts every plugin's folder on `sys.path`, so a package two of them installed is
    imported once, from the first folder: plugins whose folders hold different versions of one
    package aren't drawn together (PluginFailure, naming them), rather than one running against a
    version it wasn't installed with."""
    held: Dict[str, List[Tuple[str, Any]]] = {}
    for f in plugins:
        for name, version in packages_in(f).items():
            held.setdefault(name, []).append((version, f))
    clashes = [f"{name} ({', '.join(f'{f.name} has {v}' for v, f in pairs)})"
               for name, pairs in sorted(held.items()) if len({v for v, _ in pairs}) > 1]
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
                 clock: Callable[[], float] = time.monotonic):
        self.data_folders, self.warm, self.questions = data_folders, warm, questions
        self.idle_after, self.clock = idle_after, clock
        self._pools: Dict[Tuple[Tuple[str, str, str], ...], Tuple[workers.Pool, List[float]]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(plugins: Sequence[Any]) -> Tuple[Tuple[str, str, str], ...]:
        return tuple(sorted((f.id, f.version, str(f.path_entry)) for f in plugins))

    def run(self, plugins: Sequence[Any], task: Callable[..., Any], *args: Any, limit: Optional[float],
            what: str = "the figure", on_progress: Any = None, stop: Any = None, **kwargs: Any) -> workers.Result:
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
        named = dict(plugin=first.id, name=", ".join(f.name for f in plugins), version=first.version, title=what,
                     plugins=[(f.id, f.name, f.version) for f in plugins])
        try:
            return pool.run(run_task, list(plugins), [str(p) for p in self.data_folders()], task, args, kwargs,
                            limit=limit, what=what, on_progress=on_progress, stop=stop)
        except workers.TaskTimeout as e:
            q = self._ask(plugins, f"drawing {what} took longer than {e.limit:g} s")
            raise ph.PluginTimeout(f"Drawing {what} with {_names(plugins)} took longer than {e.limit:g} s and was "
                                   f"stopped. One of these plugins may be the cause; LBD is fine and your data is "
                                   f"unchanged.", kind="timeout", question=q, **named) from None
        except workers.WorkerCrashed as e:
            if pool.ended_busy:                  # LBD ended it: one of its plugins was turned off or removed
                raise ph.PluginStopped(f"Drawing {what} with {_names(plugins)} was stopped: a plugin of it was turned "
                                       f"off, updated or removed. Draw it again.", kind="stopped", **named) from None
            q = self._ask(plugins, f"its drawing process ended (exit code {e.exitcode})")
            raise ph.PluginCrashed(f"Drawing {what} with {_names(plugins)} stopped unexpectedly (exit code "
                                   f"{e.exitcode}). One of these plugins may be the cause; LBD is fine and your data "
                                   f"is unchanged.", kind="crash", question=q, **named) from None
        finally:
            used[0] = self.clock()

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
        _viewer.update(plugins=None, declared={}, key=None)


def end(plugin_id: str) -> None:
    """A plugin's processes end (turned off, removed): its drawing workers too."""
    with _viewer_lock:
        pool = _shared
    if pool is not None:
        pool.end(plugin_id)


def _drawing(found: Any) -> bool:
    from lbd.plugins.manifest import DRAWING_KINDS

    return found.usable and any(getattr(found.manifest.contributions, k) for k in (*DRAWING_KINDS, "style_presets"))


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
        declared = _viewer["declared"]
        for pid, f in list(declared.items()):
            if pid not in on or (on[pid].version, on[pid].where) != (f.version, f.where):
                plugin_parts.remove(pid)
                del declared[pid]
                end(pid)
        for pid, f in on.items():
            if pid not in declared:
                for note in plugin_parts.add(f.id, f.name, f.version, f.manifest.contributions, f.where.parent):
                    import lbd

                    from . import log

                    log.write("Warning", note, cause=lbd.io.A_PLUGIN)
                declared[pid] = f
        return dict(declared)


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
            _shared = DrawWorkers(data_folders=folders, questions=getattr(host, "questions", None))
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
