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
import shutil
import stat
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import lbd.io

from . import scan

TEMP_SUFFIX = ".part"
DROP_WAIT = 8.0          # seconds a left temporary file is tried again (a stopped process ends 5 s after Stop)


class OutputRefused(ValueError):
    """A plugin's output LBD won't write: a name that isn't the format's, a data file to replace."""

    cause = lbd.io.YOUR_ACTION


class SummaryRefused(OutputRefused):
    """A summary a plugin asked for that LBD won't write (a name with a folder, rows it can't read,
    a file it wasn't given): the plugin's mistake, said with its name."""

    cause = lbd.io.A_PLUGIN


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
            asked, target = target.name, target.with_name(target.name + suffix)
            if os.path.lexists(target):          # the dialog asked about `asked`, never about this file (review #11)
                raise OutputRefused(f"{target.name} already exists, and the Save dialog asked only about {asked}; "
                                    f"choose the name with its ending ({target.name}) to replace it. Nothing was saved.")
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
    asked about). `who`: the plugin and its exporter, for the message when it wrote nothing. Only
    a plain file the plugin wrote is taken: never a link (to a measurement file, say) or a second
    name of another file (review #12). It is first moved to a name only LBD knows, and checked
    there, right before the rename: a thread the plugin left running can't put a link in its place
    after the check (review 2 #11)."""
    held = temp.with_name(f".{target.name}.{secrets.token_hex(8)}.checked{TEMP_SUFFIX}")
    try:
        os.rename(temp, held)                # a link is moved as the link, never what it points to
        st = os.lstat(held)
    except FileNotFoundError:
        st = None
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        if st is not None:
            drop_temp(held, wait=0)
        if st is None or not stat.S_ISREG(st.st_mode):
            what = "without writing its file" if st is None else "with a link or a folder in place of its file"
            raise ExportFailed(f"{who} ended {what} (it should write a plain file at the path it is given as "
                               f"`target`). It is a problem in the plugin; nothing was saved.")
        raise ExportFailed(f"{who} gave its file a second name (a hard link), so it may be another file; it is a "
                           f"problem in the plugin, and nothing was saved.")
    from lbd import _durable

    _durable.replace(held, target)
    return target


def drop_temp(temp: Path, wait: float = DROP_WAIT) -> Optional[str]:
    """The temporary file of an export that failed or was stopped: removed (nothing left behind).
    A stopped plugin's process may still hold it for a few seconds (it is ended 5 s after Stop):
    tried again meanwhile, as files.py does (review #13). A folder the plugin made there goes
    too, without following links. Returns None, or the words for the page when it is left."""
    from . import files

    def remove() -> None:
        st = os.lstat(temp)
        if stat.S_ISDIR(st.st_mode):
            shutil.rmtree(temp)
        else:
            os.unlink(temp)                  # a link: only the link

    try:
        files._while_in_use(remove, wait)
    except FileNotFoundError:
        return None
    except OSError as e:                     # said in LBD's log, and to the page: a file is left beside the target
        from . import log

        text = f"its temporary file {temp} couldn't be removed ({e.strerror or e}); delete it yourself."
        log.write("Warning", f"a plugin's export: {text}", cause=lbd.io.THE_COMPUTER)
        return text
    return None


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


# ---- a summary file (ctx.save_summary; research 05-A15) --------------------------------------------


def derived_note(found: Any, contribution: str, parameters: Dict[str, Any], files: List[Any],
                 seed: Optional[int] = None) -> Dict[str, Any]:
    """Where a file made from a plugin's results came from, its `/meta/derived_from` (the one
    layout, `lbd.plugins.derived`): the plugin, its version, the contribution (`"<kind>/<name>"`),
    its parameters, the files (names and LBD ids), the seed (`random = true`)."""
    from lbd.plugins import derived

    return derived.note(plugin=found.id, plugin_version=found.version, contribution=contribution,
                        parameters=parameters, sources=[derived.lbd_source(Path(f)) for f in files], seed=seed)


def write_summary(summary: Dict[str, Any], found: Any, contribution: str, parameters: Dict[str, Any],
                  given: List[str], folder: Optional[Path] = None, seed: Optional[int] = None) -> Path:
    """Write a plugin's summary (`ctx.save_summary`: {"name", "rows"}) as a new `.lbd` file: an
    axis `file` whose elements are the files' names, a value per key (`<key>_error` beside it when
    errors were given; a `Number`'s unit kept), and `/meta/derived_from` (`derived_note`: the plugin,
    the files' names and ids, `errors` pairing each `<key>_error` with its key; `seed`: a
    `random = true` call's). `given`: the files the call was given (a row may name only
    those); `folder`: where it goes (default: the first row's file's folder). Never over another
    file. Raises OutputRefused saying what is wrong (nothing is written then)."""
    import lbd
    from lbd.plugins import converting

    who = f"{found.name} {found.version}"
    name, rows = check_summary(summary, who)
    known = {os.path.normcase(os.path.abspath(g)): g for g in given}
    files = []
    for i, row in enumerate(rows):
        f = known.get(os.path.normcase(os.path.abspath(row["file"])))
        if f is None:
            raise SummaryRefused(f"{who} asked for a summary naming {Path(row['file']).name} (row {i + 1}), a file it "
                                f"wasn't given; its summary {name!r} wasn't written. It is a problem in the plugin.")
        files.append(f)
    out_folder = Path(folder) if folder is not None else Path(files[0]).parent
    elements: List[str] = []
    for f in files:                                         # elements are unique: a second "a.lbd" is "a.lbd (2)"
        e, n = Path(f).name, 2
        while e in elements:
            e, n = f"{Path(f).name} ({n})", n + 1
        elements.append(e)
    keys: List[str] = []
    errors_of: Dict[str, str] = {}
    for row in rows:
        keys += [k for k in row if k != "file" and k not in keys]
    d = lbd.Dataset(title=name, description=f"A summary made by {who} ({contribution}) in LBD Viewer.")
    d.add_axis("file", elements=elements, label="File")
    for key in keys:
        values, errors, unit = [], [], ""
        for row in rows:
            v = row.get(key)
            err = None
            if v is not None and type(v).__name__ == "Number":
                v, err, unit = v.value, v.error, v.unit or unit
            elif isinstance(v, (tuple, list)):
                v, err = v
            try:
                values.append(np.nan if v is None else float(v))
                errors.append(np.nan if err is None else float(err))
            except (TypeError, ValueError):
                raise SummaryRefused(f"{who} asked for a summary {name!r} whose {key!r} isn't a number ({v!r}); it "
                                    f"wasn't written. It is a problem in the plugin.") from None
        d.add_value(key, np.asarray(values), axes="file", unit=unit)
        if not np.all(np.isnan(errors)):
            d.add_value(f"{key}_error", np.asarray(errors), axes="file", unit=unit, label=f"{key} error")
            errors_of[key] = f"{key}_error"
    note = derived_note(found, contribution, parameters, files, seed)
    if errors_of:
        note["errors"] = errors_of
    d.meta = {"derived_from": note}
    if not out_folder.is_dir():
        raise OutputRefused(f"the folder {out_folder} for {who}'s summary {name!r} doesn't exist; nothing was written")
    # written under a temporary name (the Library and automations leave it alone), then given its
    # name without replacing a file, even one made meanwhile (review #15): `<name> (2).lbd` …
    if (out_folder / f"{name}.lbd").parent != out_folder:      # the name was checked: a last guard (review #3)
        raise SummaryRefused(f"{who}'s summary {name!r} would leave its folder; nothing was written")
    k = 1
    while True:                          # converting.save_new: a temporary name, renamed without replacing
        target = out_folder / (f"{name}.lbd" if k == 1 else f"{name} ({k}).lbd")
        if not target.exists() and converting.save_new(d, target):
            return target
        k += 1


# Windows' reserved names (also with the superscript digits ¹ ² ³, which Windows reserves too)
_RESERVED = {"con", "prn", "aux", "nul", *(f"{d}{i}" for d in ("com", "lpt") for i in (*range(1, 10), "¹", "²", "³"))}
# characters a summary's name may not have (review 2 #12): control and format characters (a
# right-to-left mark makes "x‮fdp.lbd" look like a PDF), line and paragraph separators
_HIDDEN = ("Cc", "Cf", "Zl", "Zp")
SUMMARY_KEYS_MAX = 1000          # values in one summary (its rows' keys besides `file`)
SUMMARY_ROWS_MAX = 10000         # rows in one summary


def check_summary(summary: Any, who: str) -> Tuple[str, List[Dict[str, Any]]]:
    """A summary as the plugin's process sent it, checked again here (its own check,
    `Context.save_summary`, runs in the plugin's process, so a plugin can go around it: review
    30e #3): the name a plain file name, without a folder, a drive, `..`, characters Windows
    refuses or one of its reserved names; the rows as `lbd.plugins.api._summary_rows` wants
    them. Returns (name, rows); raises OutputRefused saying it is a problem in the plugin."""
    from lbd.plugins.api import _summary_rows

    if not isinstance(summary, dict):
        raise SummaryRefused(f"{who} sent a summary LBD can't read; nothing was written. It is a problem in the plugin.")
    name = summary.get("name")
    plain = isinstance(name, str) and name.strip() == name and name not in ("", ".", "..") \
        and not name.endswith(".") and not any(c in name for c in '\\/:*?"<>|') \
        and not any(unicodedata.category(c) in _HIDDEN for c in name) \
        and name.split(".")[0].lower() not in _RESERVED and len(name) <= 150
    if not plain:
        raise SummaryRefused(f"{who} asked for a summary named {name!r}, which isn't a plain file name (no folder, drive, "
                            f"'..' or hidden characters); nothing was written. It is a problem in the plugin.")
    try:
        rows = _summary_rows(summary.get("rows"))
    except ValueError as e:
        raise SummaryRefused(f"{who}'s summary {name!r} wasn't written: {e}. It is a problem in the plugin.") from None
    keys = {k for row in rows for k in row if k != "file"}
    if len(rows) > SUMMARY_ROWS_MAX or len(keys) > SUMMARY_KEYS_MAX:
        raise SummaryRefused(f"{who}'s summary {name!r} has {len(rows)} rows and {len(keys)} values; a summary holds at "
                            f"most {SUMMARY_ROWS_MAX} rows and {SUMMARY_KEYS_MAX} values, so it wasn't written. It is a "
                            f"problem in the plugin.")
    return name, rows
