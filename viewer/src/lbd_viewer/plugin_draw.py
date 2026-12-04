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
  worker: plugin_worker.Watch), and puts each plugin's folder on `sys.path`.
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
                       on_refused=lambda path, how: warnings.warn(
                           f"{_names(plugins)} tried to write into {path} while drawing. Plugins may not change "
                           f"measurement files; nothing was written.", PluginWarning),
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
        """End every drawing worker that loaded `plugin_id` (turned off, removed, updated)."""
        with self._lock:
            keys = [k for k in self._pools if any(p[0] == plugin_id for p in k)]
            pools = [self._pools.pop(k)[0] for k in keys]
        for pool in pools:
            pool.close()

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
