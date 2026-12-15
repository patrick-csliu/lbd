"""LBD's log, `viewer.log` (plan 30 §3b, §3d.3): LBD's own lines and the lines about your files and
actions, in one plain-text format that any editor reads and the Output panel reads back.

A line::

    2026-12-04 14:02:11.204 WARNING [LBD 3.2.0-dev+abc1234] [your file] Explore · sweep.lbd: its id 'hello' is not a UUID

time, level, LBD's version as shown in About (`VERSION_SHOWN`), the cause (who or what the message
is about: `CAUSES`, or `LBD` for the program's own lines: started, settings read), where it was
seen (page, file, panel; may be left out), and the message. A traceback continues on lines that
start with four spaces.

Levels are VS Code's: Trace, Debug, Info, Warning, Error; LBD writes from Info up. The file lives
next to LBD's database (`catalog_dir`), rotates at 1 MB and keeps one older file (`viewer.log.1`).

**Never in a log:** the contents of data files. File paths are written (they are needed to find a
failure) and stay on this computer; nothing is sent anywhere.

Reading (`read`) takes no lock the writer needs: it opens each file, reads it whole and closes it at
once. A line still being written (no newline yet) is left for the next read.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from lbd.io import A_PLUGIN, CAUSES, LBD_BUG, THE_COMPUTER, YOUR_ACTION, YOUR_FILE

from . import VERSION_SHOWN

NAME = "viewer.log"
MAX_BYTES = 1_000_000          # rotates at 1 MB …
BACKUPS = 1                    # … keeping one older file
LOGGER = "lbd_viewer"

# The program's own lines (started, folder opened, settings read) say "LBD" where a message's
# cause stands: they are about LBD itself, not a problem anyone caused.
PROGRAM = "LBD"

TRACE = 5
logging.addLevelName(TRACE, "TRACE")
LEVELS = ("Trace", "Debug", "Info", "Warning", "Error")
_LEVEL_OF = {"TRACE": "Trace", "DEBUG": "Debug", "INFO": "Info", "WARNING": "Warning", "ERROR": "Error",
             "CRITICAL": "Error"}
LEVEL_NUMBERS = {"Trace": TRACE, "Debug": logging.DEBUG, "Info": logging.INFO, "Warning": logging.WARNING,
                 "Error": logging.ERROR}

# The Output panel's views (§3d.3): filters over the log by cause, so a line is in exactly one of
# the first two and always in All. Plugins add one view each (plan 30c, 1d).
VIEWS: Tuple[Dict[str, Any], ...] = (
    {"id": "files", "name": "Your files and actions", "causes": [YOUR_ACTION, YOUR_FILE, THE_COMPUTER]},
    {"id": "lbd", "name": "LBD", "causes": [PROGRAM, LBD_BUG]},
    {"id": "all", "name": "All", "causes": None},
)
VIEW_IDS = tuple(v["id"] for v in VIEWS)

_TIME = "%Y-%m-%d %H:%M:%S"
_HEAD = re.compile(r"^(?P<time>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d[.,]\d{3}) (?P<level>[A-Z]+) "
                   r"\[LBD (?P<version>[^\]]*)\] (?:\[(?P<cause>[^\]]+)\] )?(?P<text>.*)$")
_INDENT = "    "
# A copy, in LBD's log, of a line that a plugin's own log holds (what the file watcher refused in a
# call, what LBD wrote into a data file for a plugin; review 30h #6): kept in viewer.log as LBD's
# record, which a plugin's lines never rotate away, but read in the plugin's log, so the Output
# panel shows and counts it once (recheck N5; also LBD's own lines a plugin's log holds: results
# removed as the user asked, a plugin's drawing parts left out). Written after the cause, with the
# plugin whose log holds the line: `[a plugin] [record lbd-x] …`, `[LBD] [record lbd-x] …`. Output
# leaves it out only when that plugin's log is mixed into the same answer; otherwise (the plugin
# removed with its log, a log without the line) it is shown: said twice rather than never.
RECORD = "[record "
_RECORD = re.compile(r"^\[record(?: (?P<plugin>[^\]\s]+))?\] ")


# ---- writing ------------------------------------------------------------------------------------


class Formatter(logging.Formatter):
    """The one line format (module docstring). A record's `cause` and `where` come from
    `extra={"cause": …, "where": …}` (see `write`); a record without a cause is LBD's own line,
    or *a bug in LBD* when it carries a traceback at Error level."""

    def format(self, record: logging.LogRecord) -> str:
        cause = getattr(record, "cause", None)
        if cause is None:
            cause = LBD_BUG if record.levelno >= logging.ERROR and record.exc_info else PROGRAM
        where = getattr(record, "where", None)
        text = record.getMessage()
        if where:
            text = f"{where}: {text}"
        holder = getattr(record, "record", None)
        if holder:
            text = f"{RECORD}{holder}] {text}"
        stamp = time.strftime(_TIME, time.localtime(record.created)) + f".{int(record.msecs):03d}"
        level = _LEVEL_OF.get(record.levelname, record.levelname.title()).upper()
        lines = [f"{stamp} {level} [LBD {VERSION_SHOWN}] [{cause}] {text}"]
        if record.exc_info:
            lines.append(self.formatException(record.exc_info))
        if record.stack_info:
            lines.append(self.formatStack(record.stack_info))
        head, *rest = lines_of("\n".join(lines))
        # every following line indented: a traceback (or a message of several lines) stays with
        # its line, and a reader never takes it for a line of its own
        return "\n".join([head] + [_INDENT + r for r in rest])


def lines_of(text: str) -> List[str]:
    """`text` cut into lines where a reader of the log cuts them (`str.splitlines`: also at \\r,
    \\x0b, \\x0c, \\x1c-\\x1e, \\x85, U+2028 and U+2029, not only \\n), so words written into a line
    (a plugin's, a file's) can never start a line of their own (review 30h #4)."""
    return text.splitlines() or [""]


class _Handler(logging.handlers.RotatingFileHandler):
    """1 MB, one older file. Counts what it wrote, so the Output panel's long-poll wakes on a new
    line. On Windows a rename fails while another program has the log open (an editor, a reader
    at that moment): tried again for a moment, then the writing goes on in the same file."""

    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        _note_written()

    def rotate(self, source: str, dest: str) -> None:
        for attempt in range(10):
            try:
                super().rotate(source, dest)
                return
            except PermissionError:
                if attempt == 9:
                    return          # kept growing a little; the next line tries again
                time.sleep(0.05)


_written = 0
_written_lock = threading.Lock()


def _note_written() -> None:
    global _written
    with _written_lock:
        _written += 1


def written() -> int:
    """How many lines this process wrote: changes when there is something new to read."""
    return _written


def path_of(settings_dir: Path) -> Path:
    from .catalog import catalog_dir

    return catalog_dir(Path(settings_dir)) / NAME


def setup(settings_dir: Path) -> Path:
    """Write LBD's log next to its database (`catalog_dir`), set up once per file; returns its path.
    The logger `lbd_viewer` (every module of the viewer logs to it) writes from Info up."""
    path = path_of(settings_dir)
    log = logging.getLogger(LOGGER)
    if not any(getattr(h, "baseFilename", None) == os.path.abspath(path) for h in log.handlers):
        # one log per process: a viewer started for other settings (the tests) writes to its own
        for old in [h for h in log.handlers if isinstance(h, _Handler)]:
            log.removeHandler(old)
            old.close()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _Handler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        handler.setFormatter(Formatter())
        log.addHandler(handler)
    if log.level == logging.NOTSET or log.level > logging.INFO:
        log.setLevel(logging.INFO)
    return path


def write(level: str, text: str, *, cause: Optional[str] = None, where: Optional[str] = None,
          exc: Optional[BaseException] = None, record: Optional[str] = None) -> None:
    """One line in LBD's log: `level` one of `LEVELS`, `cause` one of `CAUSES` (None: LBD's own
    line), `where` page, file and panel ("Explore · sweep.lbd · S (V)"), `exc` a traceback to add.
    `record`: the id of the plugin whose own log holds this line too (`RECORD`): in the file, and
    in Output only when that plugin's log isn't read with it."""
    if cause is not None and cause not in CAUSES:
        raise ValueError(f"unknown cause {cause!r}; one of {CAUSES}")
    extra = {"cause": cause, "where": where, "record": record}
    exc_info = (type(exc), exc, exc.__traceback__) if exc is not None else None
    logging.getLogger(LOGGER).log(LEVEL_NUMBERS[level], "%s", text, extra=extra, exc_info=exc_info)


# ---- messages said to the page ----------------------------------------------------------------


class Said(str):
    """A message as said to the page (a warning in an answer's `warnings`): its words, and its
    cause (`CAUSES`). It is text everywhere (JSON, comparisons); `causes_of` gives the page the
    causes beside the words."""

    cause: str

    def __new__(cls, text: str, cause: str) -> "Said":
        out = super().__new__(cls, text)
        out.cause = cause
        return out


class DrawingNote(Said):
    """A plugin's note about one of a figure's drawings (`lbd.plugins.PluginNote`): the Figure page
    shows it in that drawing's box, not with the figure's warnings (plan 41)."""


def causes_of(*lists: Iterable[str]) -> Dict[str, str]:
    """{message: cause} of the messages that know their cause (`Said`), for an answer's `causes`."""
    return {str(w): w.cause for each in lists for w in each if isinstance(w, Said)}


# ---- Report it: a text for a bug report about a file's message (plan 30 §3d.2) ------------------


def report_text(path: Path, message: str) -> str:
    """**Think the file is fine? Report it**: a text for a bug report with the message, the file's
    details (its structure: names, shapes, types, units; never its data, metadata values or title)
    and LBD's version. Shown to the user before it is copied; nothing is sent anywhere."""
    import platform
    import sys

    import lbd

    lines = ["LBD refused or warned about a file that may be fine.", "", f"Message: {message}", "",
             f"File: {path.name}"]
    try:
        lines.append(f"Size: {path.stat().st_size:,} bytes")
    except OSError as e:
        lines.append(f"Size: unknown ({e.strerror or e})")
    try:
        with warnings_quiet():
            d = lbd.info(path)
    except Exception as e:                 # noqa: BLE001 - the file is the reason for the report
        lines.append(f"Structure: can't be read ({type(e).__name__})")
    else:
        version = getattr(d, "lbd_version", None) or getattr(d, "_version", None)
        if version:
            lines.append(f"File format: {version}")
        if getattr(d, "writer", None):
            lines.append(f"Written by: {d.writer}")
        lines.append("Axes:")
        for name, a in d.axes.items():
            lines.append(f"  {name}: {len(a)} points, unit {a.unit!r}" + (f", group {a.group}" if a.group else ""))
        lines.append("Values:")
        for name, v in d.values.items():
            lines.append(f"  {name}: {v.dtype} {tuple(v.shape)} on {list(v.axes)}, unit {v.unit!r}")
        lines.append(f"Metadata: {len(d.meta)} entries (their values are left out)")
    lines += ["", f"LBD Viewer {VERSION_SHOWN}; lbd {lbd.version()['package']} (file format {lbd.version()['lbd_version']})",
              f"Python {sys.version.split()[0]}; {platform.platform()}"]
    return "\n".join(lines)


class warnings_quiet:
    """LBD's warnings left out while a report's details are read (they are the message's own)."""

    def __enter__(self):
        import lbd.io

        self._cm = lbd.io._quiet()
        self._cm.__enter__()

    def __exit__(self, *exc):
        return self._cm.__exit__(*exc)


# ---- reading ------------------------------------------------------------------------------------


def _files(path: Path) -> List[Path]:
    """The older file first, then the current one: lines in the order they were written."""
    older = path.with_name(path.name + ".1")
    return [p for p in (older, path) if p.exists()]


def _read_text(p: Path) -> str:
    """The file's text as it is now, read at once (no lock; the writer goes on). A file renamed or
    removed meanwhile (rotation) reads as empty."""
    for _ in range(5):
        try:
            with open(p, "rb") as f:
                data = f.read()
            break
        except FileNotFoundError:
            return ""
        except PermissionError:          # Windows: being renamed this very moment
            time.sleep(0.02)
    else:
        return ""
    end = data.rfind(b"\n")
    return data[: end + 1].decode("utf-8", "replace") if end >= 0 else ""


def parse(text: str) -> List[Dict[str, Any]]:
    """The lines of a log's text: {"time", "level", "version", "cause", "text", "detail"}. A line in
    another format (an older LBD's, without a cause) is read as LBD's own; indented lines are the
    detail (a traceback) of the line above."""
    out: List[Dict[str, Any]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _HEAD.match(raw)
        if m is None:
            if out:
                body = raw[len(_INDENT):] if raw.startswith(_INDENT) else raw
                out[-1]["detail"] = (out[-1]["detail"] + "\n" + body) if out[-1]["detail"] else body
            continue
        cause = m["cause"] if m["cause"] in CAUSES or m["cause"] == PROGRAM else None
        text_ = m["text"] if cause is not None or m["cause"] is None else f"[{m['cause']}] {m['text']}"
        level = _LEVEL_OF.get(m["level"], "Info")
        if cause is None:
            cause = LBD_BUG if level == "Error" else PROGRAM
        line = {"time": m["time"].replace(",", "."), "level": level, "version": m["version"],
                "cause": cause, "text": text_, "detail": ""}
        r = _RECORD.match(text_)
        if r is not None:                     # the plugin whose log holds it (True: an older line, unknown)
            line["text"], line["record"] = text_[r.end():], r["plugin"] or True
        out.append(line)
    return out


def _with_ids(lines: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Each line's id: its time and its place among the lines of that same millisecond
    ("2026-12-04 14:02:11.204#0"): the same after the file rotates, and in time order."""
    out = []
    last, k = None, 0
    for line in lines:
        k = k + 1 if line["time"] == last else 0
        last = line["time"]
        out.append({**line, "id": f"{line['time']}#{k}"})
    return out


def _key(line_id: str) -> Tuple[str, int]:
    t, _, k = line_id.partition("#")
    try:
        return t, int(k)
    except ValueError:
        return t, 0


def read(path: Path, after: Optional[str] = None, view: str = "all",
         plugins: Optional[Dict[str, Path]] = None) -> List[Dict[str, Any]]:
    """The log's lines in time order (the older file's first), with ids; only those after the
    line `after` (an id), only the causes of `view` (`VIEW_IDS`, or a plugin's id). `plugins`:
    the plugins' logs ({id: path}, plan 30c 1d), mixed in by time. LBD's records of lines a
    plugin's log holds (`RECORD`) are left out when that plugin's log is mixed in: they are read
    there, once (recheck N5); without it they are shown."""
    lines: Iterable[Dict[str, Any]] = (line for p in _files(path) for line in parse(_read_text(p)))
    if plugins:
        lines = _with_plugins(list(lines), plugins)
    mixed = set(plugins or ())
    lines = [line for line in _with_ids(lines) if line.get("record") not in mixed]
    if after:
        k = _key(after)
        lines = [line for line in lines if _key(line["id"]) > k]
    if plugins and view in plugins:
        return [line for line in lines if line.get("plugin") == view]
    causes = next((v["causes"] for v in VIEWS if v["id"] == view), None)
    if causes is not None:
        lines = [line for line in lines if line["cause"] in causes]
    return lines


# ---- the plugins' logs in the Output panel (plan 30c, 1d; plugin_log.py) ------------------------


def _with_plugins(lines: List[Dict[str, Any]], plugins: Dict[str, Path]) -> List[Dict[str, Any]]:
    """LBD's lines and the plugins' (each its own file) in one list by time; lines of the same
    moment keep their order: LBD's first, then the plugins' by id."""
    from . import plugin_log

    for pid in sorted(plugins):
        lines += plugin_log.read(plugins[pid])
    return sorted(lines, key=lambda line: line["time"])


def plugin_view(plugin_id: str, name: str, debug: bool, development: bool) -> Dict[str, Any]:
    """A plugin's view in the Output panel: its own log (`plugin`), with whether its Debug lines
    are written (Write Debug, or `--plugin-dev`)."""
    return {"id": plugin_id, "name": name, "causes": [A_PLUGIN], "plugin": plugin_id, "debug": debug,
            "development": development}


def views_with(plugin_views: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The views: Your files and actions, LBD, then each plugin's, then All."""
    return [*VIEWS[:-1], *plugin_views, VIEWS[-1]]


# ---- end of the plugins' part


__all__ = ["A_PLUGIN", "CAUSES", "LBD_BUG", "LEVELS", "PROGRAM", "THE_COMPUTER", "VIEWS", "YOUR_ACTION", "YOUR_FILE",
           "Formatter", "parse", "path_of", "read", "setup", "write", "written"]
