"""`lbd.plugins.use(id)`: a script asks for a plugin's drawing.

`import lbd` and `import lbd.plot` load no plugin: a file never makes code run. A saved view that
uses a plugin's plot type (or another of its drawing parts) is drawn by `lp.plot` without it, and
said once, until the script asks for the plugin:

    import lbd.plot as lp
    import lbd.plugins

    lbd.plugins.use("lbd-demo")        # this Python's installed lbd-demo; checked first
    fig = lp.plot("sweep.lbd")         # its saved view with lbd-demo's plot type now draws

`use` finds the plugin among this Python's installed packages (never in a data folder, never in
the viewer's plugin folder: those are built for the viewer's own Python), checks it as the viewer
does (manifest, plugin API, `requires_lbd`, `Requires-Python`), imports the modules of its drawing
contributions (plot types, drawing additions, axis formats, plot options) and registers their
functions in this process. Its other contributions are plain functions a script may call itself.
With `LBD_NO_PLUGINS=1` (plugins turned off for LBD's processes and scripts), `use` refuses.
"""

from __future__ import annotations

import importlib
import os
from typing import Any, Callable, Dict, Optional

from lbd.io import A_PLUGIN

from .discovery import Found, in_environment
from .manifest import DRAWING_KINDS


class PluginUnavailable(LookupError):
    """`use` can't load the plugin: the message says why and what to do."""

    cause = A_PLUGIN


_USED: Dict[str, Found] = {}
_HOOKS: Dict[str, Callable[..., Any]] = {}          # "<kind>/<plugin id>:<name>" -> its function


def _load(found: Found, ref: str) -> Callable[..., Any]:
    module, _, attr = ref.partition(":")
    try:
        obj: Any = importlib.import_module(module)
        for part in attr.split("."):
            obj = getattr(obj, part)
    except Exception as e:  # noqa: BLE001 - any failure of the plugin's import is its own, named
        raise PluginUnavailable(f"{found}: importing {ref} failed ({type(e).__name__}: {e}); "
                                f"it is a problem in the plugin: reinstall it or tell its author") from e
    if not callable(obj):
        raise PluginUnavailable(f"{found}: {ref} is not a function; it is a problem in the plugin's manifest")
    return obj


def use(plugin_id: str) -> Found:
    """Load the drawing parts of the installed plugin `plugin_id` into this process, so `lp.plot`
    draws saved views that use them. Returns what was found (id, version, manifest). Calling it
    again does nothing more. Raises PluginUnavailable with the reason."""
    if os.environ.get("LBD_NO_PLUGINS") == "1":
        raise PluginUnavailable(f"{plugin_id}: plugins are turned off here (LBD_NO_PLUGINS=1); "
                                f"unset LBD_NO_PLUGINS to use it")
    if plugin_id in _USED:
        return _USED[plugin_id]
    candidates = [f for f in in_environment() if f.id == plugin_id]
    if not candidates:
        import sys

        others = sorted({f.id for f in in_environment()})
        raise PluginUnavailable(
            f"{plugin_id} isn't installed in this Python ({sys.executable}). Install it there "
            f"(pip install {plugin_id}), or check the id"
            + (f"; installed plugins: {', '.join(others)}" if others else "; no plugin is installed here"))
    if len(candidates) > 1:
        raise PluginUnavailable(f"{plugin_id} is installed twice in this Python "
                                f"({', '.join(str(f.where) for f in candidates)}); remove one")
    found = candidates[0]
    if not found.usable:
        raise PluginUnavailable(found.error or f"{found}: its manifest can't be read")
    hooks: Dict[str, Callable[..., Any]] = {}
    for kind in DRAWING_KINDS:
        for c in getattr(found.manifest.contributions, kind):
            hooks[f"{kind}/{found.id}:{c.name}"] = _load(found, c.function)
    _HOOKS.update(hooks)
    _USED[plugin_id] = found
    if hooks or found.manifest.contributions.style_presets:     # its presets too (lp.plot(style=...))
        register_parts(found)
    return found


def register_parts(found: Found) -> None:
    """The plugin's drawing parts put into lbd.plot's places (plot types, drawing additions, axis
    formats, plot options), so views that use them are checked and drawn (lbd.plot.plugin_parts).
    A part that can't be offered here is said (a PluginWarning)."""
    import warnings

    from lbd.plot import plugin_parts

    from .api import PluginWarning

    for note in plugin_parts.add(found.id, found.name, found.version, found.manifest.contributions,
                                 found.where.parent, homepage=found.metadata.get("homepage")):
        warnings.warn(note, PluginWarning, stacklevel=3)


def used() -> Dict[str, Found]:
    """The plugins `use` loaded in this process, by id."""
    return dict(_USED)


def hook(kind: str, contribution: str) -> Optional[Callable[..., Any]]:
    """The function of a used plugin's drawing contribution (`kind` one of plot_types,
    drawing_additions, axis_formats, plot_options; `contribution` "<plugin id>:<name>"), or None
    when that plugin wasn't asked for with `use` (then the figure is drawn without it)."""
    return _HOOKS.get(f"{kind}/{contribution}")
