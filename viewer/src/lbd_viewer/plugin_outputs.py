"""What a plugin's long work makes, written by LBD (plan 30e, lane 3e; "plugins hand results, LBD
writes"):

- **An exporter's file** (Figure → Export, Explore's Save as CSV dialog): LBD chooses the target
  with the system's Save dialog, hands the plugin a temporary name beside it
  (`.<name>.<random>.part`, the only file there the plugin may write, even in a data folder) and
  renames it to the target once the call worked (`finish_export`): a file that is replaced is
  replaced whole or not at all, and a failed or stopped export leaves nothing behind
  (`drop_temp`). What the plugin is handed besides the target: the data file's path
  (`takes = "file"`, read-only for the plugin), the numbers as shown (`"table"`,
  `table_for_plugin`) or the figure as SVG text (`"figure"`).

Nothing here runs plugin code: the call is the plugin host's (plugin_host.py).
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

import lbd.io

from . import scan

TEMP_SUFFIX = ".part"


class OutputRefused(ValueError):
    """A plugin's output LBD won't write: a name that isn't the format's, a data file to replace."""

    cause = lbd.io.YOUR_ACTION


class ExportFailed(ValueError):
    """The exporter's call worked but left no file: the plugin's mistake, said with its name."""

    cause = lbd.io.A_PLUGIN


# ---- an exporter's file ---------------------------------------------------------------------------


def check_target(chosen: str, suffix: str, sources: List[Path]) -> Path:
    """The target the Save dialog gave, checked: its ending added if missing (macOS's dialog
    doesn't add it), the exporter's ending, never a data file (`.lbd`, `.lbd.writing`, or the
    file exported). Raises OutputRefused saying why nothing was saved."""
    target = Path(chosen).expanduser()
    if not target.name.lower().endswith(suffix.lower()):
        if not target.suffix:
            target = target.with_name(target.name + suffix)
        else:
            raise OutputRefused(f"{target.name}: this format's files end in {suffix}; choose a name ending in "
                                f"{suffix}. Nothing was saved.")
    target = target.resolve()
    lower = target.name.lower()
    if lower.endswith(".lbd") or scan.is_writing(target.name) or any(target == s.resolve() for s in sources):
        raise OutputRefused(f"{target.name} is a data file and is never replaced by an export; choose another "
                            f"name. Nothing was saved.")
    if not target.parent.is_dir():
        raise OutputRefused(f"the folder {target.parent} doesn't exist; nothing was saved")
    return target


def temp_for(target: Path) -> Path:
    """The temporary name the plugin writes: beside the target, hidden by its dot, never an
    existing file."""
    while True:
        temp = target.with_name(f".{target.name}.{secrets.token_hex(4)}{TEMP_SUFFIX}")
        if not os.path.lexists(temp):
            return temp


def finish_export(temp: Path, target: Path, who: str) -> Path:
    """The plugin's file renamed to the target (replacing the file there, which the Save dialog
    asked about). `who`: the plugin and its exporter, for the message when it wrote nothing."""
    if not temp.is_file():
        raise ExportFailed(f"{who} ended without writing its file (it should write the path it is given as "
                           f"`target`). It is a problem in the plugin; nothing was saved.")
    from lbd import _durable

    _durable.replace(temp, target)
    return target


def drop_temp(temp: Path) -> None:
    """The temporary file of an export that failed or was stopped: removed (nothing left behind)."""
    try:
        temp.unlink()
    except FileNotFoundError:
        pass
    except OSError as e:                     # said in LBD's log: a file is left beside the target
        from . import log

        log.write("Warning", f"the temporary file {temp} of a plugin's export couldn't be removed ({e}); "
                             f"delete it yourself", cause=lbd.io.THE_COMPUTER)


def table_for_plugin(t: Any) -> Dict[str, Any]:
    """The numbers as shown (an `lbd.plot.tables.Table`) as an exporter gets them, one data point
    per row as Save as CSV writes them: `{"columns": [{"name", "label", "unit"}, …], "rows":
    array (points × columns), "comments": [what the numbers are]}`. The columns: the traces'
    coordinate (when there are several traces), x, then each value; units as stored."""
    columns = [{"name": c.name, "label": c.label, "unit": c.unit} for c in t.columns()]
    blocks = []
    for j in t._traces():
        j = int(j)
        keep = t._points(j)
        x = np.asarray(t.x[j] if t.ragged else t.x, dtype=float)[keep]
        cols = ([np.full(keep.size, float(t.t[j]))] if t.t is not None else []) + [x]
        vals = [t._read(k, j, keep)[0] for k in range(len(t.values))]
        blocks.append(np.column_stack(cols + vals) if keep.size else np.empty((0, len(columns))))
    rows = np.vstack(blocks) if blocks else np.empty((0, len(columns)))
    return {"columns": columns, "rows": np.ascontiguousarray(rows, dtype=float), "comments": list(t.comments)}


def default_name(source: Path, suffix: str, extra: Optional[str] = None) -> str:
    """The name the Save dialog suggests: the data file's, with the format's ending."""
    stem = source.name[:-len(".lbd")] if source.name.lower().endswith(".lbd") else source.stem
    return f"{stem}{'_' + extra if extra else ''}{suffix}"
