"""LBD plugins: the names a plugin uses, and how LBD finds and checks plugins.

For a plugin's code (the plugin API, `lbd_plugin_api = 1`):

    from lbd.plugins import Grid, Quantity, Context, Number, Curve, Mark, Analysis, Output, PlotData
    from lbd.plugins import FileResults, DataValue, MetaProposal, Count, OpenWindow
    from lbd.plugins import PluginError, PluginWarning, Cancelled, log

For scripts: `lbd.plugins.use("lbd-demo")` loads an installed plugin's drawing so `lp.plot` draws
saved views that use it (without it, `lp.plot` draws them without the plugin and says so).

For LBD itself (and a plugin's checks): `discover()` lists every plugin it can see, without
importing any; `read_manifest(path)` reads and checks one `lbd-plugin.toml`.

`import lbd` and `import lbd.plot` never import this package, and importing it loads no plugin and
nothing heavy: discovery and manifests (which need pydantic) load on first use.
"""

from .api import (
    Analysis,
    Cancelled,
    Context,
    Count,
    Curve,
    DataValue,
    Described,
    FileResults,
    Grid,
    Mark,
    MetaProposal,
    Number,
    OpenWindow,
    Output,
    PlotData,
    PluginError,
    PluginLog,
    PluginNote,
    PluginWarning,
    Quantity,
    log,
)

__all__ = [
    "Analysis",
    "Cancelled",
    "Context",
    "Count",
    "Curve",
    "DataValue",
    "Described",
    "FileResults",
    "Grid",
    "Mark",
    "MetaProposal",
    "Number",
    "OpenWindow",
    "Output",
    "PlotData",
    "PluginError",
    "PluginLog",
    "PluginNote",
    "PluginWarning",
    "Quantity",
    "log",
    # loaded on first use
    "use",
    "used",
    "PluginUnavailable",
    "discover",
    "Found",
    "read_manifest",
    "Manifest",
    "ManifestError",
    "PLUGIN_API",
]

_LAZY = {
    "use": ("using", "use"),
    "used": ("using", "used"),
    "PluginUnavailable": ("using", "PluginUnavailable"),
    "discover": ("discovery", "discover"),
    "Found": ("discovery", "Found"),
    "read_manifest": ("manifest", "read"),
    "Manifest": ("manifest", "Manifest"),
    "ManifestError": ("manifest", "ManifestError"),
    "PLUGIN_API": ("manifest", "PLUGIN_API"),
}


def __getattr__(name):
    if name in _LAZY:
        import importlib

        module, attr = _LAZY[name]
        value = getattr(importlib.import_module(f".{module}", __name__), attr)
        globals()[name] = value
        return value
    raise AttributeError(f"module 'lbd.plugins' has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
