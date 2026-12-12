"""LBD (Lab Data) file format: read and write .lbd files."""

from .live import writing_progress
from .writer import Writer, recover, writing_status
from .lazy import OnDisk, open  # noqa: A004 - lbd.open; not in __all__, so `import *` keeps the builtin
from .io import (
    FORMAT_VERSION,
    Axis,
    Dataset,
    Group,
    LBDError,
    LBDFileError,
    LBDVersionError,
    LBDWarning,
    Labels,
    Meta,
    SaveReport,
    PLOT_SPEC_KEYS,
    Value,
    __version__,
    info,
    set_plot,
    labels,
    plugin_data,
    set_labels,
    remove_labels,
    load,
    version,
)

__all__ = [
    "FORMAT_VERSION",
    "Axis",
    "Dataset",
    "Group",
    "LBDError",
    "LBDFileError",
    "LBDVersionError",
    "LBDWarning",
    "Labels",
    "Meta",
    "SaveReport",
    "PLOT_SPEC_KEYS",
    "Value",
    "__version__",
    "info",
    "set_plot",
    "labels",
    "plugin_data",
    "set_labels",
    "remove_labels",
    "load",
    "version",
    "OnDisk",
    "Writer",
    "recover",
    "writing_status",
    "writing_progress",
]


def __getattr__(name: str):
    """`lbd.plugins` after `import lbd` alone (a message of `lbd.plot` says to use it); imported
    only when asked for, so reading files stays as quick."""
    if name == "plugins":
        import importlib

        return importlib.import_module("lbd.plugins")
    raise AttributeError(f"module 'lbd' has no attribute {name!r}")
