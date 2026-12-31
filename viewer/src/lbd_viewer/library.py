"""The Library's index of data files (plan 8a): every .lbd file under the open folders, with
what the Library lists, filters and searches by, kept on this computer.

- One SQLite file, `library.sqlite`, next to LBD's database (`catalog_dir`). It is a cache: it
  holds nothing that isn't in the files, so deleting it costs only the time to read the files
  again. One that can't be read (or was made by a newer LBD) is deleted and built again.
- A background thread walks the open folders: a file is read again only when its version (size
  and modification time) changed. Every open folder is checked at start, every 7 minutes, and at
  once when woken (a folder added or removed, a setting changed); between those, only the folders
  the system's notifications say changed, and network drives on a timer (library_watch.py).
- With "read headers" off (the setting for cloud storage, where opening a file downloads it),
  only what the disk tells is stored (name, size, dates); a file's header is read when it is
  asked for (`file`).
- Files are only read, never written or locked; one that can't be read stays listed, with the
  reason.
- Files with the same id (format 1.1: the measurement's identity) are compared after each scan:
  **copies** (the same size and modification time, or else the same content hash, read only for
  such pairs) or a **conflict** (they differ: one was changed after copying, or an id was copied
  by hand). Nothing is decided for the user; `same_id` says what differs.
- Labels (star, project, users, tags, comment) come from the folders' sidecars (labels.py); the
  index keeps a copy per file for listing, filtering and searching, worked out again whenever
  files or sidecars change (library_labels.py), which also follows renamed and moved files.
"""

from __future__ import annotations

import difflib
import errno
import hashlib
import json
import logging
import math
import os
import re
import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from lbd.io import THE_COMPUTER
from lbd.plugins.converting import suffix_of   # plan 30e (3b): a plugin converter's file endings

from . import copies, library_watch, scan, search, search_functions, versions, workers
from .library_watch import is_inside

# 10: a file's `edited` note in its summary (plan 31); 9: the reader's warnings kept with a file's summary (plan 28, item 22); 8: a variable sweep's axes with their stored units (F-1601); 7: a large array's summary marked by
# ARRAY_SUMMARY (F-1302); 6: nested metadata keys searchable as written (F-511); 5: items and meta
# tables for the search's fields (plan 22); 4: file_labels (plan 17)
SCHEMA_VERSION = 10
# One opening of an index file at a time in this process (LibraryIndex._connect, P-8), by its path.
_OPENING: Dict[str, threading.Lock] = {}
_OPENING_LOCK = threading.Lock()


def _opening_lock(path: Path) -> threading.Lock:
    with _OPENING_LOCK:
        return _OPENING.setdefault(os.path.normcase(os.path.abspath(path)), threading.Lock())


# seconds an opening of the index waits for another connection's write (another viewer's, a search
# worker's) before it says the index is busy; never long enough to take a lock for damage
OPEN_WAIT = 30.0


class IndexBusy(RuntimeError):
    """The Library index is held by another program longer than OPEN_WAIT: it is kept as it is
    (busy isn't damaged) and the next use tries again."""

    cause = THE_COMPUTER


def _locked(e: sqlite3.Error) -> bool:
    """SQLite's "database is locked" / "database table is locked" / "busy": another connection
    holds it. An OperationalError, so a DatabaseError too, but never damage."""
    text = str(e).lower()
    return isinstance(e, sqlite3.OperationalError) and ("locked" in text or "busy" in text)


# The key that marks a large metadata array's summary (server.jsonable): it starts with a NUL
# character, which no HDF5 name (so no metadata key of a file) can hold (F-1302).
ARRAY_SUMMARY = "\x00array"
LIBRARY_FILE = "library.sqlite"
SORTS = {
    "name": "COALESCE(NULLIF(title, ''), name) COLLATE NOCASE",
    "date": "sort_time",
    "sweep": "points",
    "values": "value_names COLLATE NOCASE",
    "folder": "folder COLLATE NOCASE",
    "size": "size",
    "file": "name COLLATE NOCASE",
    "modified": "mtime",
}
ROW_FIELDS = ["path", "root", "folder", "name", "size", "mtime", "read", "title", "description", "created",
              "day", "date_from_file", "sweep", "points", "value_names", "error", "id", "parent_id",
              "copies", "conflict", "star", "project", "users", "tags", "comment", "error_kind"]
# what a file's row holds that isn't read from the file, kept when it is read again (`_write`),
# and its value for a file new to the index
_KEPT_NEW = {"star": 0, "project": None, "users": "", "tags": "", "comment": "", "label_text": "",
             "copies": 0, "conflict": 0, "live": None}
_KEPT = tuple(_KEPT_NEW)
LABEL_SORTS = {"star": "star", "project": "project COLLATE NOCASE", "users": "users COLLATE NOCASE",
               "tags": "tags COLLATE NOCASE", "comment": "comment COLLATE NOCASE", "copies": "copies"}
log = logging.getLogger("lbd_viewer")


def _version(st: os.stat_result, path: Optional["os.PathLike[str] | str"] = None) -> str:
    """A data file's version (versions.py): unchanged by LBD's own label writes when `path` is given."""
    return versions.content(path, st) if path is not None else versions.raw(st)


def data_hash(path: Path) -> str:
    """SHA-256 of what a data file holds, without its labels: every group, dataset and attribute
    in sorted order (names, types, shapes, the data read in blocks of about 1 MB), leaving out
    /labels and the format version (which labels raise). Two copies of one measurement whose
    labels differ have the same data hash (plan 17)."""
    import h5py
    import numpy as np

    h = hashlib.sha256()

    def attrs(obj) -> None:
        for key in sorted(obj.attrs):
            if obj.name == "/" and key == "lbd_version":
                continue
            h.update(f"@{key}=".encode())
            h.update(repr(obj.attrs[key]).encode())

    with h5py.File(path, "r") as f:
        attrs(f)
        names: List[str] = []
        f.visit(names.append)
        for name in sorted(names):
            if name == "labels" or name.startswith("labels/"):
                continue
            obj = f[name]
            h.update(f"\n{name}:".encode())
            attrs(obj)
            if isinstance(obj, h5py.Dataset):
                h.update(f"{obj.dtype}{obj.shape}".encode())
                if obj.ndim == 0:
                    h.update(np.asarray(obj[()]).tobytes())
                    continue
                row = max(1, obj.dtype.itemsize * int(np.prod(obj.shape[1:], dtype=np.int64)))
                step = max(1, (1 << 20) // row)
                for i in range(0, obj.shape[0], step):
                    h.update(np.ascontiguousarray(obj[i:i + step]).tobytes())
    return h.hexdigest()


def parse_created(text: Optional[str]) -> Optional[Tuple[float, str]]:
    """(UTC timestamp, day "YYYY-MM-DD" in the file's own time zone) of a `created` text, or
    None when it is missing or not a date and time with an offset."""
    if not text:
        return None
    t = text.strip()
    try:
        when = datetime.fromisoformat(t[:-1] + "+00:00" if t.endswith(("Z", "z")) else t)
    except ValueError:
        return None
    if when.tzinfo is None:
        return None
    return when.timestamp(), when.date().isoformat()


def is_array_summary(meta: Any) -> bool:
    """Whether a metadata value is a large array's summary (server.jsonable), not a group."""
    return isinstance(meta, dict) and meta.get(ARRAY_SUMMARY) is True


def _flatten(meta: Any, prefix: str = "") -> Iterable[str]:
    """Keys and values of nested metadata as words to search (large arrays left out)."""
    if is_array_summary(meta):
        return
    if isinstance(meta, dict):
        for k, v in meta.items():
            yield str(k)
            yield from _flatten(v, f"{prefix}{k}.")
    elif isinstance(meta, list):
        for v in meta[:50]:
            yield from _flatten(v, prefix)
    elif meta is not None and not isinstance(meta, dict):
        yield str(meta)


def meta_entries(meta: Any, prefix: str = "") -> Iterable[Tuple[str, str, Optional[float], str]]:
    """Every metadata entry as (key, text, number, unit): nested keys joined by '.' ("fridge.T_mK").
    A number entry has no unit; a text entry that is a number with a unit ("12 mK") gives both,
    as the file states them (never guessed from the key's name). Lists become one text; a large
    array (summarized by the summary) its shape."""
    from .search import parse_number

    if isinstance(meta, dict) and not is_array_summary(meta):
        for k, v in meta.items():
            yield from meta_entries(v, f"{prefix}{k}.")
        return
    key = prefix[:-1]
    if not key or meta is None:
        return
    if is_array_summary(meta):                     # a large array, summarized
        yield key, f"array {'×'.join(str(n) for n in meta.get('shape', []))}", None, ""
    elif isinstance(meta, bool) or isinstance(meta, (int, float)):
        yield key, str(meta), float(meta), ""
    elif isinstance(meta, list):
        yield key, ", ".join(str(v) for v in _leaves(meta)[:50]), None, ""
    else:
        text = str(meta)
        number = parse_number(text)
        yield key, text, number[0] if number else None, number[1] if number else ""


def _leaves(items: List[Any]) -> List[Any]:
    out: List[Any] = []
    for v in items:
        out += _leaves(v) if isinstance(v, list) else [v]
    return out


def _meta_row(path: str, key: str, text: str, number: Optional[float], unit: str) -> Tuple[Any, ...]:
    """A row of the meta table: also the number in its unit's base (mK -> K), for comparisons."""
    from .search import scaled, unit_base

    exponent, base = unit_base(unit)
    return (path, key, text, number, unit, base, None if number is None else scaled(number, exponent))


def sweep_of(summary: Dict[str, Any]) -> Tuple[str, int, str]:
    """A file's sweep from its header summary: its size ("401×31"), its number of points and its
    axes' names ("x × y", the Library list's tooltip, plan 32 item 8). The sweep: axes with
    more than one point that values lie on (a data point's dimensions are the value's, not axes);
    a group's points count once, as many as its most points a value lies on."""
    used = [a for a in summary.get("axes", []) if any(a["name"] in v["axes"] for v in summary.get("values", []))]
    swept = [a for a in used if a["length"] > 1 and not a.get("group")]
    groups: Dict[str, int] = {}
    for a in used:
        if a.get("group"):
            groups[a["group"]] = max(groups.get(a["group"], 0), a["length"])
    parts = [str(a["length"]) for a in swept] + [f"{n} (variable)" for n in groups.values()]
    points = math.prod([a["length"] for a in swept] + list(groups.values())) if parts else 0
    sweep = "×".join(parts)
    if groups and len(parts) == 1:
        sweep = f"{next(iter(groups.values()))} points (variable)"
    names = [a["name"] for a in swept] + [", ".join(a["name"] for a in used if a.get("group") == g) for g in groups]
    return sweep, points, " × ".join(names)


def row_from_summary(path: Path, root: str, st: os.stat_result, summary: Dict[str, Any]) -> Dict[str, Any]:
    """A row of the index from a file's header summary (server.file_summary). Its values and axes
    (`_items`) and metadata entries (`_meta`) go into their own tables (`_write`)."""
    row = _stat_row(path, root, st)
    created = parse_created(summary.get("created"))
    if created:
        row["sort_time"], row["day"], row["date_from_file"] = created[0], created[1], 0
    sweep, points, _ = sweep_of(summary)
    values = summary["values"]
    words = [summary.get("title") or "", path.name, summary.get("description") or ""]
    for item in summary["axes"] + values:
        words += [item["name"], item.get("label") or "", item.get("unit") or ""]
    words += list(_flatten(summary.get("meta") or {}))
    entries = list(meta_entries(summary.get("meta") or {}))
    words += [key for key, *_ in entries if "." in key]   # nested keys as written: "fridge.T_mK" (F-511)
    # each piece of text on its own line, as written: what a /pattern/ is tried against (^ and $
    # are the start and end of a name, a title, one metadata entry …)
    pieces = [summary.get("title") or "", path.name, summary.get("description") or ""]
    for item in summary["axes"] + values:
        pieces += [item["name"], item.get("label") or "", item.get("unit") or ""]
    for key, text, _, _ in entries:
        pieces += [key, text]
    row.update({
        "read": 1, "title": summary.get("title") or "", "description": summary.get("description") or "",
        "id": summary.get("id"), "parent_id": summary.get("parent_id"),
        "created": summary.get("created"), "writer": summary.get("writer"), "lbd_version": summary.get("lbd_version"),
        "sweep": sweep, "points": points,
        "value_names": ", ".join(v["name"] for v in values),
        "searchable": "\n".join(w for w in words if w).lower(),
        "summary": json.dumps(summary),
        "file_labels": json.dumps(summary["labels"]) if summary.get("labels") else None,   # /labels (plan 17)
        "pieces": "\n".join(p.replace("\n", " ") for p in pieces if p),
        "view": 1 if summary.get("plot") else 0,
        "_items": [(str(path), kind, item["name"], item.get("label") or "", item.get("unit") or "")
                   for kind, items in (("axis", summary["axes"]), ("value", values)) for item in items],
        "_meta": [_meta_row(str(path), *e) for e in entries],
    })
    return row


def _with_sweep_axes(row: Dict[str, Any], summary: Optional[str]) -> Dict[str, Any]:
    """A listed row with its sweep's axes' names (`sweep_axes`, "" for a file not read), from the
    summary the index keeps (no column of its own: the index's schema stays)."""
    row["sweep_axes"] = sweep_of(json.loads(summary))[2] if summary else ""
    return row


def _stat_row(path: Path, root: str, st: os.stat_result, error: Optional[str] = None) -> Dict[str, Any]:
    """A row from what the disk tells: name, size, dates (the date from the file's time)."""
    rel = os.path.relpath(path.parent, root)
    local = datetime.fromtimestamp(st.st_mtime).astimezone()
    return {
        "path": str(path), "root": root, "folder": "" if rel == "." else rel.replace(os.sep, "/"), "name": path.name,
        "version": _version(st, path), "size": st.st_size, "mtime": st.st_mtime, "read": 0, "title": "", "description": "",
        "created": None, "sort_time": st.st_mtime, "day": local.date().isoformat(), "date_from_file": 1,
        "writer": None, "lbd_version": None, "sweep": "", "points": 0, "value_names": "",
        "searchable": path.name.lower(), "summary": None, "error": error, "error_kind": None, "seen": time.time(),
        "file_labels": None,
        "id": None, "parent_id": None, "fsid": f"{st.st_dev}:{st.st_ino}", "hash": None, "copies": 0, "conflict": 0,
        "pieces": path.name, "view": 0, "_items": [], "_meta": [],
    }


# Reading errors that may pass without the file changing: access denied or the file in use by
# another program (or a cloud client), busy, an I/O error, a time-out; on Windows also the sharing
# and lock violations and the cloud provider's errors (362: not running, 380-399: a cloud file
# that couldn't be fetched). A file that isn't HDF5 or LBD, or is damaged, raises something else.
_PASSING_ERRNO = {errno.EACCES, errno.EPERM, errno.EBUSY, errno.EIO, errno.EAGAIN, errno.ETIMEDOUT, errno.EINTR}
_PASSING_WINERROR = {5, 21, 32, 33, 362, *range(380, 400)}


# The kinds of "can't be read" the Library tells apart (plan 29, item 3), each by what the reader
# found, never by a message's words (they change): `error_kind` in the index. Anything else is
# "other" (an error never seen before too): every file with an error is one of them.
UNREADABLE_KINDS = ("left-open", "cut-off", "newer", "nothing-measured")


def unreadable_kind(path: Path, e: BaseException) -> str:
    """The kind of a file's reading error: "newer" (lbd's newer-version error), "nothing-measured"
    (the viewer's own check, live.NothingMeasured), "in-use" (another program holds it: it comes
    and goes), "left-open" (HDF5's "open for writing" mark, lbd.writer.marked), "cut-off" (the
    file ends before the end its HDF5 superblock gives), else "other"."""
    import lbd
    from lbd.writer import marked

    from .live import NothingMeasured

    if isinstance(e, lbd.LBDVersionError):
        return "newer"
    if isinstance(e, NothingMeasured):
        return "nothing-measured"
    if may_pass(e):
        return "in-use"
    try:
        if marked(path):
            return "left-open"
    except OSError:
        pass
    if _ends_early(path):
        return "cut-off"
    return "other"


_HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"


def _ends_early(path: Path) -> bool:
    """Whether the file is shorter than its HDF5 superblock says it is (cut off while copied,
    downloaded or synced). The superblock is at the start, or after a user block of 512, 1024, …
    bytes; its "end of file" address (from its base address) is compared with the file's size."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            at = 0
            while at == 0 or at < min(size, 1 << 20):
                fh.seek(at)
                head = fh.read(64)
                if head[:8] == _HDF5_SIGNATURE:
                    break
                at = 512 if at == 0 else at * 2
            else:
                return False
    except OSError:
        return False
    version = head[8] if len(head) > 8 else -1
    if version in (0, 1):
        n = head[13]                                   # size of offsets
        start = 24 if version == 0 else 28             # the base address
    elif version in (2, 3):
        n = head[9]
        start = 12
    else:
        return False
    if n not in (2, 4, 8) or len(head) < start + 4 * n:
        return False
    base = int.from_bytes(head[start:start + n], "little")
    eof = int.from_bytes(head[start + 2 * n:start + 3 * n], "little")
    return base + eof > size


def may_pass(e: BaseException) -> bool:
    """Whether a reading error may pass with time (the file is tried again at the next check)."""
    return isinstance(e, OSError) and (e.errno in _PASSING_ERRNO or getattr(e, "winerror", None) in _PASSING_WINERROR)


@dataclass
class FolderLook:
    """What is known of a folder now, without waiting for it (`Reachability.look`)."""

    exists: bool         # there, at the last answer; False too when it hasn't answered for `timeout`
    answering: bool      # no check of it is hanging: asking its disk something returns soon
    resolved: str        # its path, resolved at the last answer (before any: as given, made absolute)


class _Checked:
    """A folder in `Reachability`: its last answer, and the check of it on its way."""

    def __init__(self) -> None:
        self.exists: Optional[bool] = None       # None: never answered
        self.resolved: Optional[str] = None
        self.answered = -math.inf
        self.asked: Optional[float] = None       # since when the check on its way runs
        self.slow = False                        # its last check was slow: nobody waits for the next
        self.done = threading.Event()


class Reachability:
    """Whether folders are there, for code that must answer at once (the pages' requests; plan 41, A5).

    Windows can take 10 to 30 s to say that a folder on an unreachable network share isn't there,
    and that call can't be stopped. So each check runs in a daemon thread of its own, at most one
    per folder at a time: a folder that hangs holds up neither the others nor the caller. `look`
    waits at most `patience` seconds for checks that usually answer at once (a folder on a disk does
    in under a millisecond), and not at all for a folder whose last check was slow. A folder that
    hasn't answered for `timeout` seconds counts as not there until it answers."""

    def __init__(self, every: float = 1.0, patience: float = 0.25, timeout: float = 5.0):
        self.every, self.patience, self.timeout = every, patience, timeout
        self._lock = threading.Lock()
        self._folders: Dict[str, _Checked] = {}

    def look(self, folders: Iterable[str]) -> Dict[str, FolderLook]:
        """What is known of each folder; those last checked over `every` seconds ago are checked."""
        wanted, waiting, start = list(dict.fromkeys(folders)), [], time.monotonic()
        with self._lock:
            for f in wanted:
                c = self._folders.setdefault(f, _Checked())
                if c.asked is None and start - c.answered >= self.every:
                    c.asked, c.done = start, threading.Event()
                    threading.Thread(target=self._check, args=(f, c), name="folder-check", daemon=True).start()
                if c.asked is not None and not c.slow and start - c.asked < self.patience:
                    waiting.append(c.done)
        for done in waiting:
            done.wait(max(0.0, start + self.patience - time.monotonic()))
        now = time.monotonic()
        with self._lock:
            # waited for in vain: not answering, whatever the clock says (Windows' moves in steps of
            # 16 ms, and a wait may end that much early)
            in_vain = [done for done in waiting if not done.is_set()]
            return {f: self._known(f, self._folders[f], now, in_vain) for f in wanted}

    def _known(self, folder: str, c: _Checked, now: float, in_vain: List[threading.Event]) -> FolderLook:
        hanging = 0.0 if c.asked is None else now - c.asked
        return FolderLook(exists=c.exists is not False and hanging < self.timeout,
                          answering=hanging < self.patience and c.done not in in_vain,
                          resolved=c.resolved or os.path.abspath(folder))

    def _check(self, folder: str, c: _Checked) -> None:
        try:
            exists, resolved = os.path.isdir(folder), str(Path(folder).resolve())
        except (OSError, ValueError, RuntimeError):      # (RuntimeError: a loop of symbolic links)
            exists, resolved = False, None
        with self._lock:
            now = time.monotonic()
            c.slow = now - (c.asked or now) >= self.patience
            c.exists, c.resolved = exists, resolved or c.resolved
            c.answered, c.asked = now, None
            c.done.set()

    def resolved(self, folder: str) -> str:
        """Resolve `folder` now (this may wait for its disk), and keep the answer for `look`."""
        path = str(Path(folder).resolve())
        with self._lock:
            self._folders.setdefault(folder, _Checked()).resolved = path
        return path


# The open folders, shared by the Library and the settings (Config.problems).
REACHABLE = Reachability()


def outermost(roots: Iterable[str], wait: bool = True) -> List[str]:
    """The roots, without those inside another (a folder opened twice is indexed once). `wait`
    False, for a page's request: from what is known of them, without waiting for their disks."""
    if wait:
        resolved = sorted({REACHABLE.resolved(r) for r in roots}, key=len)
    else:
        resolved = sorted({look.resolved for look in REACHABLE.look(roots).values()}, key=len)
    out: List[str] = []
    for r in resolved:
        if not any(os.path.normcase(r).startswith(os.path.normcase(o).rstrip("\\/") + os.sep) or
                   os.path.normcase(r) == os.path.normcase(o) for o in out):
            out.append(r)
    return out


def in_open_folders(folders: Iterable[str], roots: Iterable[str]) -> List[str]:
    """The folders inside an open folder (`roots`). The index remembers the folders that had labels
    (the `sidecars` table), so that a folder whose last data file left still has its label file
    read; a folder removed from the Library isn't one of them any more: its files leave the list,
    its label file is neither read nor written, and nothing in it is listed as missing (plan 29,
    item 4)."""
    open_ = outermost(roots, wait=False)         # (asked with the index's lock held)
    return [f for f in folders if any(is_inside(f, r) for r in open_)]


# A file's id in a search (format 1.1): a whole UUID, or its first or last 8 characters or more.
_WHOLE_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_ID_START = re.compile(r"[0-9a-f]{8}[0-9a-f-]*")
ID_END_LENGTH = 8         # `id:` / `from:` also match an id's end from this many characters on


def _like(word: str) -> str:
    return "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---- the search text as SQL (plan 22): search.py reads the text into a tree; _Sql turns the
# tree into a condition on `files` with parameters (never text pasted into SQL).

# A whole id alone, or in a line pasted from a CSV ("# id: 0192…"): the file, its copies and the
# files made from it.
_ID_LINE = search.ID_LINE
PATTERN_SECONDS = 2.0     # the time one search's /patterns/ may take; past it, files are left unchecked
_TEXT_COLUMNS = {         # each text field's text
    "name": "files.name", "title": "COALESCE(files.title, '')", "description": "COALESCE(files.description, '')",
    "comment": "COALESCE(files.comment, '')",
    "folder": "replace(substr(files.path, 1, length(files.path) - length(files.name)), '\\', '/')",
}
_LABEL_COLUMNS = {"project": "COALESCE(files.project, '')", "user": "COALESCE(files.users, '')",
                  "tag": "COALESCE(files.tags, '')"}
# the file name without .lbd / .lbd.writing / .lbd.rescue: a name pattern is tried on it too, so
# `/shot$/` finds "big_shot.lbd" (F-024)
_STEM = ("CASE WHEN lower(files.name) LIKE '%.lbd.writing' THEN substr(files.name, 1, length(files.name) - 12) "
         "WHEN lower(files.name) LIKE '%.lbd.rescue' THEN substr(files.name, 1, length(files.name) - 11) "
         "WHEN lower(files.name) LIKE '%.lbd' THEN substr(files.name, 1, length(files.name) - 4) ELSE files.name END")
_NAME_LINES = f"(files.name || char(10) || {_STEM})"
# everything a plain word searches, one piece per line as written (for patterns and phrases)
_ALL_LINES = ("(COALESCE(files.pieces, files.name) || char(10) || COALESCE(files.project, '') || "
              "COALESCE(files.users, '') || COALESCE(files.tags, '') || char(10) || COALESCE(files.comment, '') || "
              f"char(10) || {_STEM})")
_HAS = {
    "project": "COALESCE(files.project, '') != ''",
    "user": "replace(COALESCE(files.users, ''), char(10), '') != ''",
    "tag": "replace(COALESCE(files.tags, ''), char(10), '') != ''",
    "comment": "COALESCE(files.comment, '') != ''",
    "description": "COALESCE(files.description, '') != ''",
    "view": "COALESCE(files.view, 0) = 1",
}
_HAS["labels"] = "(files.star = 1 OR " + " OR ".join(_HAS[k] for k in ("project", "user", "tag", "comment")) + ")"
_IS = {
    "starred": "files.star = 1", "measuring": "lower(files.name) LIKE '%.lbd.writing'",
    "copy": "files.copies > 0", "conflict": "files.conflict = 1", "damaged": "files.error IS NOT NULL",
    "unread": "files.read = 0", "unreadable": "files.error IS NOT NULL",
    # a file being written, by its state as the index last looked (writing_states)
    "stopped": "COALESCE(files.live, '') = 'stopped'", "silent": "COALESCE(files.live, '') = 'silent'",
}


def _unreadable_sql(word: str) -> str:
    """`unreadable:<kind>`: a file with a reading error of that kind; "other": every other one."""
    if word == "other":
        known = ", ".join(f"'{k}'" for k in UNREADABLE_KINDS)
        return f"(files.error IS NOT NULL AND COALESCE(files.error_kind, '') NOT IN ({known}))"
    return f"(files.error IS NOT NULL AND COALESCE(files.error_kind, '') = '{word}')"
# The "Needs attention" fold's entries (plan 29, item 3): name -> how a file is counted in it. The
# kinds of "can't be read" add up to "unreadable" (every file with an error: "other" takes the rest).
_ATTENTION = [("conflict", "SUM(files.conflict = 1)"), ("unreadable", f"SUM({_IS['unreadable']})"),
              *[(k, f"SUM({_unreadable_sql(k)})") for k in (*UNREADABLE_KINDS, "other")],
              ("stopped", f"SUM({_IS['stopped']})"), ("silent", f"SUM({_IS['silent']})")]
_ATTENTION_IS = {"conflict", "unreadable", "damaged", "stopped", "silent"}


def _attention_part(t: "search.Term") -> bool:
    """A part of the search the fold writes (its counts leave them out): `unreadable:…`, or `is:`
    with only the fold's words."""
    return t.field == "unreadable" or (t.field == "is" and all(v.lower() in _ATTENTION_IS for v in t.values))


_DATE_TEXT = "m.text GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]*' AND "    # a metadata text that is a date


class _Sql:
    """One search tree as an SQL condition on `files` (`__call__`) and its parameters (`args`).
    Every term is 1 or 0, never NULL (columns are COALESCEd), so NOT is exact; only a /pattern/
    past the time limit is NULL: not checked, so neither found nor left out.

    `resolved`: the patterns already checked in a worker (LibraryIndex._patterns), by the term's
    id(): (paths matched, paths not checked), or _ALL when none was checked. Without it a pattern
    is SQL calling lbd_re (what the worker runs)."""

    def __init__(self, resolved: Optional[Dict[int, Any]] = None) -> None:
        self.args: List[Any] = []
        self.resolved = resolved

    def __call__(self, node: "search.Node") -> str:
        if isinstance(node, search.Term):
            return self.term(node)
        if isinstance(node, search.Not):
            return f"NOT ({self(node.item)})"
        if isinstance(node, search.Or):
            return "(" + " OR ".join(self(i) for i in node.items) + ")"
        # patterns last: the other parts narrow the files first (SQLite checks AND from the left)
        items = sorted(node.items, key=_has_pattern)
        return "(" + " AND ".join(self(i) for i in items) + ")"

    def arg(self, value: Any) -> str:
        self.args.append(value)
        return "?"

    # -- matching text

    def text(self, column: str, value: str, quoted: bool = False, regex: bool = False, lowered: bool = False) -> str:
        """`column` matches the value: inside it, its whole words in that order (quoted), or the
        pattern (on each line). `lowered`: the column holds lowercased text."""
        if regex:
            return f"lbd_re({self.arg(value)}, files.path, {column})"
        if lowered:
            like = f"{column} LIKE {self.arg('%' + _escape_like(value.lower()) + '%')} ESCAPE '\\'"
        elif value.isascii():                       # SQLite's LIKE ignores the case of ASCII letters only
            like = f"{column} LIKE {self.arg('%' + _escape_like(value) + '%')} ESCAPE '\\'"
        else:
            like = f"lbd_has({column}, {self.arg(value)})"
        if quoted:
            return f"({like} AND lbd_words({self.arg(value)}, {column}))"
        return like

    def any_of(self, t: "search.Term", one: Callable[[str, bool], str]) -> str:
        # a phrase's spaces at its ends say nothing: `" Qubit"` finds a title starting with Qubit (F-511)
        parts = [one((v.strip() or v) if q else v, q) for v, q in zip(t.values, t.quoted)]
        return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"

    # -- terms

    def term(self, t: "search.Term") -> str:
        if t.regex and self.resolved is not None:
            return self.checked_pattern(self.resolved[id(t)])
        if t.field is None:
            return self.any_of(t, lambda v, q: self.word(v, q, t.regex))
        if t.key is not None:
            return self.meta(t)
        kind = search.FIELDS[t.field]
        if t.field in _TEXT_COLUMNS:
            column = _NAME_LINES if t.field == "name" and t.regex else _TEXT_COLUMNS[t.field]
            fix = (lambda v: v.replace("\\", "/")) if t.field == "folder" and not t.regex else (lambda v: v)
            return self.any_of(t, lambda v, q: self.text(column, fix(v), q, t.regex))
        if t.field in ("value", "axis", "unit"):
            return self.items(t)
        if t.field == "meta":
            return self.meta_text(t)
        if kind == "label":
            return self.any_of(t, lambda v, q: self.label(t.field, v, q, t.regex))
        if kind == "folder":
            return self.any_of(t, lambda v, q: self.folder(v))
        if kind == "id":
            column = "COALESCE(files.id, '')" if t.field == "id" else "COALESCE(files.parent_id, '')"
            return self.any_of(t, lambda v, q: self.id_part(column, v))
        if kind == "state":
            if t.field == "is":
                return self.any_of(t, lambda v, q: _IS[v.lower()])
            if t.field == "unreadable":
                return self.any_of(t, lambda v, q: _unreadable_sql(v.lower()))
            has = self.any_of(t, lambda v, q: _HAS[v.lower()])
            return has if t.field == "has" else f"NOT ({has})"
        if kind == "number":
            return self.compare("files.points", t, [None if n is None else n[0] for n in search.term_numbers(t)])
        if kind == "size":
            return self.size(t)
        return self.date(t, "files.day", "files.sort_time")

    def checked_pattern(self, answer: Any) -> str:
        """A pattern checked in a worker: the files it matched; NULL (neither found nor left out)
        for the files it didn't check."""
        if answer is _ALL:
            return "NULL"
        matched, unchecked = answer
        # (parameters are added in the order they appear in the text)
        head = "" if not unchecked else \
            f"CASE WHEN files.path IN (SELECT value FROM json_each({self.arg(json.dumps(unchecked))})) THEN NULL ELSE "
        found = f"files.path IN (SELECT value FROM json_each({self.arg(json.dumps(matched))}))"
        return f"({head}{found}{' END' if unchecked else ''})"

    def word(self, value: str, quoted: bool, regex: bool) -> str:
        """A plain word, phrase or pattern: everything searchable (as before plan 22), or an id."""
        if regex:
            return self.text(_ALL_LINES, value, regex=True)
        text = self.text("(files.searchable || char(10) || files.label_text)", value, lowered=True)
        if quoted:
            return f"({text} AND lbd_words({self.arg(value)}, {_ALL_LINES}))"
        word = value.lower()
        if _WHOLE_ID.fullmatch(word):              # the file, its copies and the files made from it
            return f"({text} OR files.id = {self.arg(word)} OR files.parent_id = {self.arg(word)})"
        if _ID_START.fullmatch(word):               # the start or end of an id, or a plain word
            return (f"({text} OR {self.id_part('COALESCE(files.id, char(0))', word)} "
                    f"OR {self.id_part('COALESCE(files.parent_id, char(0))', word)})")
        return text

    def id_part(self, column: str, value: str) -> str:
        """An id's start, or its end when 8 characters or more are given (F-505: ids are UUID v7,
        whose start is the time it was made, so the end tells files made in the same minute apart)."""
        v = _escape_like(value.lower())
        start = f"{column} LIKE {self.arg(v + '%')} ESCAPE '\\'"
        if len(value) < ID_END_LENGTH:
            return start
        return f"({start} OR {column} LIKE {self.arg('%' + v)} ESCAPE '\\')"

    def items(self, t: "search.Term") -> str:
        """value: / axis: (a name or label) and unit: (any value's or axis's unit), in `items`."""
        def one(v: str, q: bool) -> str:
            if t.field == "unit":
                return self.text("COALESCE(i.unit, '')", v, q, t.regex)
            return f"({self.text('i.name', v, q, t.regex)} OR {self.text('COALESCE(i.label, char(0))', v, q, t.regex)})"

        kind = "" if t.field == "unit" else f"i.kind = {self.arg(t.field)} AND "
        cond = kind + self.any_of(t, one)
        if t.regex:                                 # per file, after the other parts narrowed them
            return f"EXISTS (SELECT 1 FROM items i WHERE i.path = files.path AND {cond})"
        return f"files.path IN (SELECT i.path FROM items i WHERE {cond})"

    def meta_text(self, t: "search.Term") -> str:
        """meta: any metadata key or value, as text."""
        def one(v: str, q: bool) -> str:
            return f"({self.text('m.key', v, q, t.regex)} OR {self.text('COALESCE(m.text, char(0))', v, q, t.regex)})"

        cond = self.any_of(t, one)
        if t.regex:
            return f"EXISTS (SELECT 1 FROM meta m WHERE m.path = files.path AND {cond})"
        return f"files.path IN (SELECT m.path FROM meta m WHERE {cond})"

    def label(self, field: str, value: str, quoted: bool, regex: bool) -> str:
        """project: / user: / tag:: inside a label's name; quoted: that label and those under it
        (what a tick in a filter box means)."""
        column = _LABEL_COLUMNS[field]
        if regex or not quoted:
            return self.text(column, value, regex=regex)
        if not value.isascii():                     # NOCASE and LIKE fold A-Z only (F-1604)
            return f"lbd_label({column}, {self.arg(value)})"
        if field == "project":
            return (f"({column} = {self.arg(value)} COLLATE NOCASE OR "
                    f"{column} LIKE {self.arg(_escape_like(value + '/') + '%')} ESCAPE '\\')")
        return (f"({column} LIKE {self.arg('%' + _escape_like(chr(10) + value + chr(10)) + '%')} ESCAPE '\\' OR "
                f"{column} LIKE {self.arg('%' + _escape_like(chr(10) + value + '/') + '%')} ESCAPE '\\')")

    def folder(self, value: str) -> str:
        """in: a folder and the folders inside it."""
        try:
            f = str(Path(value).resolve())
        except (OSError, RuntimeError, ValueError):
            f = value
        return f"files.path LIKE {self.arg(_escape_like(f.rstrip(chr(92) + '/') + os.sep) + '%')} ESCAPE '\\'"

    # -- numbers and dates

    def compare(self, column: str, t: "search.Term", numbers: List[Optional[float]]) -> str:
        """`column` against a term's numbers (any of them for ':'; None: an open end of a range)."""
        if t.op == "..":
            lo, hi = numbers
            parts = ([f"{column} >= {self.arg(lo)}"] if lo is not None else []) + \
                    ([f"{column} <= {self.arg(hi)}"] if hi is not None else [])
            return "(" + " AND ".join(parts) + ")" if parts else "1"
        if t.op != ":":
            return f"{column} {t.op} {self.arg(numbers[0])}"
        return "(" + " OR ".join(f"{column} = {self.arg(n)}" for n in numbers) + ")"

    def size(self, t: "search.Term") -> str:
        """size: in bytes; `size:10MB` is 10 MB up to under 11 MB (as the Library shows sizes)."""
        if t.op == ":":
            ors = []
            for v in t.values:
                lo, step = search.size_step(v)
                ors.append(f"(files.size >= {self.arg(lo)} AND files.size < {self.arg(lo + step)})")
            return "(" + " OR ".join(ors) + ")"
        return self.compare("files.size", t, [None if v == "*" else search.parse_size(v) for v in t.values])

    def date(self, t: "search.Term", day: str, when: str, guard: str = "") -> str:
        """A date term: a date without a time on a day text (`day`: "YYYY-MM-DD…"), one with a time
        on a timestamp (`when`). `guard`: the condition that the text is a date at all."""
        def bound(v: str, edge: str, op: str) -> str:
            d = search.parse_date(v)
            if d.day_start is not None:
                return f"{guard}{day} {op} {self.arg(d.day_start if edge == 'start' else d.day_end)}"
            return f"{when} {op} {self.arg(d.time_start if edge == 'start' else d.time_end)}"

        if t.op == "..":
            lo, hi = t.values
            parts = ([bound(lo, "start", ">=")] if lo != "*" else []) + ([bound(hi, "end", "<")] if hi != "*" else [])
            return "(" + " AND ".join(parts) + ")" if parts else "1"
        if t.op == ":":
            return "(" + " OR ".join(f"({bound(v, 'start', '>=')} AND {bound(v, 'end', '<')})" for v in t.values) + ")"
        edge, op = {">": ("end", ">="), ">=": ("start", ">="), "<": ("start", "<"), "<=": ("end", "<")}[t.op]
        return bound(t.values[0], edge, op)

    # -- one metadata entry

    def meta(self, t: "search.Term") -> str:
        """meta.<key>: one entry: its text; its number (with a unit: compared in the unit's base, so
        mK and K compare, and an entry in another unit doesn't match; without a unit: the stored
        number, whatever its unit); or its date (an ISO text). `plugins.<plugin-id>.<column>:` the
        same, in the values of the Library's columns from plugins (`plugin_meta`, plan 30e, 3d)."""
        table = "plugin_meta" if t.field == "plugins" else "meta"
        name = ".".join(t.key)
        # NOCASE folds A-Z only: a key with other letters is compared by casefold (F-1604)
        key = f"m.key = {self.arg(name)} COLLATE NOCASE" if name.isascii() else f"lbd_same(m.key, {self.arg(name)})"
        if t.regex:
            cond = self.text("COALESCE(m.text, '')", t.values[0], regex=True)
            return f"EXISTS (SELECT 1 FROM {table} m WHERE m.path = files.path AND {key} AND {cond})"
        numbers = search.term_numbers(t)
        if t.op != ":":
            ends = [v for v in t.values if v != "*"]       # a range's open ends say nothing
            if ends and all(_is_date(v) for v in ends):
                cond = self.date(t, "m.text", "lbd_time(m.text)", guard=_DATE_TEXT)
            else:
                cond = self.meta_numbers(t, numbers)
        else:
            ors = [self.meta_value(t, (v.strip() or v) if q else v, q, n) for v, q, n in zip(t.values, t.quoted, numbers)]
            cond = ors[0] if len(ors) == 1 else "(" + " OR ".join(ors) + ")"
        return f"files.path IN (SELECT m.path FROM {table} m WHERE {key} AND {cond})"

    def meta_value(self, t: "search.Term", v: str, quoted: bool, n: Optional[Tuple[float, str]]) -> str:
        """meta.<key>:v: a number equal to it, a date in it, or text containing it. (The SQL is
        built in the order it reads: each part adds its parameters as it is written.) `*` alone:
        the file has this entry (F-501)."""
        if v == "*" and not quoted:
            return "1"
        if quoted or (n is None and not _is_date(v)):
            return self.text("COALESCE(m.text, '')", v, quoted)
        if n is not None:
            equal = self.meta_equal(n)
            return f"({equal} OR (m.number IS NULL AND {self.text('COALESCE(m.text, char(0))', v)}))"
        single = search.Term(t.start, t.end, "meta", ":", [v], [False], key=t.key)
        date = self.date(single, "m.text", "lbd_time(m.text)", guard=_DATE_TEXT)
        return f"({date} OR {self.text('COALESCE(m.text, char(0))', v)})"

    def meta_equal(self, n: Tuple[float, str]) -> str:
        number, unit = n
        if not unit:
            lo, hi = _around(number)
            return f"m.number BETWEEN {self.arg(lo)} AND {self.arg(hi)}"
        exponent, base = search.unit_base(unit)
        lo, hi = _around(search.scaled(number, exponent))
        return f"(m.base = {self.arg(base)} AND m.scaled BETWEEN {self.arg(lo)} AND {self.arg(hi)})"

    def meta_numbers(self, t: "search.Term", numbers: List[Optional[Tuple[float, str]]]) -> str:
        """A comparison or range on an entry's number."""
        given = [n for n in numbers if n is not None]
        if not any(u for _, u in given):            # no unit: the stored numbers, whatever their unit
            return f"(m.number IS NOT NULL AND {self.compare('m.number', t, [None if n is None else n[0] for n in numbers])})"
        split = [None if n is None else search.unit_base(n[1]) for n in numbers]
        bases = {s[1] for s in split if s is not None}
        if len(bases) > 1:
            return "0"                              # 10mK..20dBm: no entry is in both units
        values = [None if n is None else search.scaled(n[0], s[0]) for n, s in zip(numbers, split)]
        return f"(m.base = {self.arg(bases.pop())} AND {self.compare('m.scaled', t, values)})"


def _problem(p: "search.Problem") -> Dict[str, Any]:
    return {"start": p.start, "end": p.end, "message": p.message, "as_text": p.as_text}


def _is_date(value: str) -> bool:
    """A metadata date in the search: `2026-01-15` (a bare year is a number there). Not `*`: a
    range's open end is left out before asking (F-501)."""
    return "-" in value and search.parse_date(value) is not None


def _around(x: float) -> Tuple[float, float]:
    """x give or take what floats can't tell apart (12 mK typed and 0.012 K stored are equal)."""
    d = abs(x) * 1e-9
    return x - d, x + d


def _terms(node: Optional["search.Node"]) -> Iterable["search.Term"]:
    """Every term of a search tree, in and out of NOT, OR and brackets."""
    if node is None:
        return
    if isinstance(node, search.Term):
        yield node
    elif isinstance(node, search.Not):
        yield from _terms(node.item)
    else:
        for i in node.items:
            yield from _terms(i)


def _has_pattern(node: "search.Node") -> bool:
    if isinstance(node, search.Term):
        return node.regex
    if isinstance(node, search.Not):
        return _has_pattern(node.item)
    return any(_has_pattern(i) for i in node.items)


_SqlFunctions = search_functions.SqlFunctions     # the functions the search's SQL calls
_text_time = search_functions.text_time

# The search's /patterns/ run in worker processes of their own (F-502, workers.py): Python's `re`
# holds the interpreter for a whole match, so a slow pattern in the server would make every request
# wait. Their own small pool, not the figures' one: a search never waits for a figure being drawn,
# and its workers start in a moment (no matplotlib). A worker past the time limit is ended.
PATTERN_WORKERS = 2
PATTERN_GRACE = 1.0       # seconds past PATTERN_SECONDS before a worker in one long match is ended
COLD_GRACE = 10.0         # the same while a worker may still be starting (first search, or one replaced)
_pool: Dict[str, Any] = {}
_warm: Dict[str, int] = {}   # the pool's `replaced` count at its last answer: workers have started
_pool_lock = threading.Lock()
_ALL = "all"              # a pattern term none of whose files were checked (its worker was ended)


def _field_of(node: "search.Node") -> Optional[str]:
    """The field of a term, or of a `-term` (None for anything else, and for a plain word)."""
    t = node.item if isinstance(node, search.Not) else node
    return t.field if isinstance(t, search.Term) else None


def pattern_pool() -> "workers.Pool":
    """The pool that runs the search's patterns (started when first needed)."""
    with _pool_lock:
        if "pool" not in _pool:
            _pool["pool"] = workers.Pool(PATTERN_WORKERS, warm=False)
            _pool["pool"].start()                 # every worker starts at once (they take a moment)
        return _pool["pool"]


def close_pattern_pool() -> None:
    """End the pattern workers (the viewer is stopping; they also end themselves when it is gone)."""
    with _pool_lock:
        pool = _pool.pop("pool", None)
    if pool is not None:
        pool.close()


_LIST_HINT = " (the list shows what it found; narrow the search with other parts first)"


def _not_checked(n: int, why: str = "the pattern took too long") -> Dict[str, Any]:
    return {"start": 0, "end": 0, "as_text": False,
            "message": f"{why}: {n} file{'s' if n != 1 else ''} not checked{_LIST_HINT}"}


@dataclass
class ScanResult:
    """What one check of the folders found: data files new to the index, changed (another
    version), gone, and moved or renamed (old path -> new); the folders and files it couldn't read
    ({path, error}). True when anything in the index changed (labels too: `changed_any`)."""
    new: List[str] = field(default_factory=list)
    changed: List[str] = field(default_factory=list)
    gone: List[str] = field(default_factory=list)
    moved: Dict[str, str] = field(default_factory=dict)
    errors: List[Dict[str, str]] = field(default_factory=list)
    changed_any: bool = False

    def __bool__(self) -> bool:
        return self.changed_any


class LibraryIndex:
    def __init__(self, directory: Path, roots: Callable[[], List[str]], read_headers: Callable[[], bool],
                 summarize: Optional[Callable[[Path], Dict[str, Any]]] = None):
        self.path = Path(directory) / LIBRARY_FILE
        self.roots, self.read_headers = roots, read_headers
        self.online: Callable[[], List[str]] = lambda: []     # open folders whose files aren't opened by itself (folders.py)
        self._summarize = summarize
        self._db: Optional[sqlite3.Connection] = None
        self._functions = _SqlFunctions()
        self.pattern_seconds = PATTERN_SECONDS   # how long one search's /patterns/ may take
        self.last_pattern_checks = 0             # pattern checks the last search's worker did (tests)
        self._lock = threading.RLock()           # the connection
        self._scanning = threading.Lock()        # one scan at a time
        self._recent: "deque[Tuple[int, ScanResult]]" = deque(maxlen=20)   # (scans done, result): for check()
        self._wake = threading.Event()
        self._full_wanted = False                # wake(): every open folder, not only those notified
        # the system's notices of changes in the open folders, and timed checks (library_watch.py)
        self.watcher = library_watch.Watcher(self._wake.set)
        self._thread: Optional[threading.Thread] = None
        self._stop = False
        self.last_request = 0.0                  # when the Library last asked (it is shown)
        self._generation = 0                     # changes whenever the index does (`generation`)
        # told after each change of the generation (plan 35 §18: the status items' counts); each
        # only notes it (cheap, called with the index's locks held)
        self.on_change: List[Callable[[], None]] = []
        self.status: Dict[str, Any] = {"indexing": False, "done": 0, "total": 0, "errors": [], "scans": 0,
                                       "watching": []}   # how each open folder is watched (library_watch.py)
        self.missing: List[Dict[str, Any]] = []          # labels whose file can't be found
        self.kept: Dict[str, Dict[str, List[str]]] = {}  # kind -> label -> folders keeping it without a file
        self.notes: List[str] = []                       # about labels, for the page (told once)
        self.moves_waiting = False                       # labels that couldn't follow their file yet (a folder not writable)
        self.told_copies: set = set()                    # (path, version) of unreadable label files and conflict copies said
        self.told_clocks: set = set()                    # computers whose clock is ahead, said
        self.unreachable: List[str] = []                 # folders that can't be reached or listed now (F-513)
        # each of them: since when (stored: kept over a restart), why, its open folder (plan 29 item 4)
        self.away: Dict[str, Dict[str, Any]] = {}
        self._away_read = False
        # temporary files the scans saw (left_behind_name): path -> (open folder, size, modification
        # time, not a heartbeat of a file being written); only listed (left_behind), never removed here
        self._left: Dict[str, Tuple[str, int, float, bool]] = {}
        self._sidecar_state: Optional[Dict[str, Optional[str]]] = None
        self._states_at = -math.inf                      # when writing_states last looked
        # how finished data files are changed (Settings: edit in place or copy and swap; files.edit_data_file)
        self.edit_method: Callable[[], str] = lambda: "in_place"
        # each file's labels as shown, when and where last changed, and what its data file holds
        # (library_labels.apply); called after each such look: the label writer (label_writer.py)
        self.label_state: Dict[str, Dict[str, Any]] = {}
        self.after_apply: List[Callable[[], None]] = []
        # --- plan 30e (3b): files a plugin's converter takes, found in the scans from the manifests
        # (no plugin code runs). `converters()`: the converters of the plugins that are on (set by
        # the server; none without plugins: the scans are as before). path -> (open folder, refs)
        self.converters: Callable[[], List[Any]] = lambda: []
        self._convertible: Dict[str, Tuple[str, List[str]]] = {}
        self._signatures: Dict[Tuple[str, str, int, float], bool] = {}   # (ref, path, size, mtime) -> fits
        # --- end plan 30e (3b)

    @property
    def generation(self) -> int:
        """A number that changes whenever the index does (the pages ask for their rows again)."""
        return self._generation

    @generation.setter
    def generation(self, value: int) -> None:
        self._generation = value
        for f in list(self.on_change):
            f()

    def left_behind(self) -> Dict[str, Any]:
        """The files left after a program stopped in the open folders, as the last scans saw them
        (plan 24 decision 14): {count, bytes, files: [{path, folder, size}], folders: [{folder,
        count, bytes}]}. Only listed: they are moved to the Recycle Bin when the user says so."""
        cutoff = time.time() - LEFT_BEHIND_AGE
        roots = {os.path.normcase(r): r for r in outermost(self.roots(), wait=False)}
        found = sorted((p, roots[os.path.normcase(root)], size) for p, (root, size, mtime, alone) in self._left.items()
                       if mtime <= cutoff and alone and os.path.normcase(root) in roots)
        folders: Dict[str, Dict[str, Any]] = {}
        for p, root, size in found:
            f = folders.setdefault(root, {"folder": root, "count": 0, "bytes": 0})
            f["count"] += 1
            f["bytes"] += size
        return {"count": len(found), "bytes": sum(size for _, _, size in found),
                "files": [{"path": p, "folder": root, "size": size} for p, root, size in found],
                "folders": list(folders.values())}

    # --- plan 30e (3b): files a plugin's converter takes ------------------------------------------

    def _converters_now(self) -> List[Any]:
        try:
            return list(self.converters())
        except Exception:                        # the plugins can't be read now: no file is convertible
            log.exception("Library: the plugins' converters couldn't be read")
            return []

    def _converts(self, path: Path, converters: List[Any], read: bool) -> List[str]:
        """The converters (`"<plugin id>:<name>"`) that take `path`: its ending, and, when the
        Library reads files' details (Settings), the converter's signature (the file's first bytes,
        or an HDF5 file's paths: never the plugin's code). Remembered per file version."""
        from lbd.plugins.converting import signature_fits

        refs = []
        for c in converters:
            if not suffix_of(path.name, c.part.suffixes):
                continue
            if read and c.part.signature is not None:
                try:
                    st = path.stat()
                except OSError:
                    continue
                key = (c.ref, str(path), st.st_size, st.st_mtime)
                fits = self._signatures.get(key)
                if fits is None:
                    fits = self._signatures[key] = signature_fits(path, c.part.signature)
                if not fits:
                    continue
            refs.append(c.ref)
        return refs

    def convertible(self) -> Dict[str, Any]:
        """The files in the open folders a plugin's converter takes, as the last scans saw them:
        {count, plugins: [{id, name, count}], files: [{path, folder, converters: ["<plugin id>:<name>",
        ...], plugins: [name, ...]}]} (at most `CONVERTIBLE_SHOWN` files listed; `plugins` counts
        them all, so the note can name them, plan 35 §13). A file an indexed `.lbd` beside it was
        converted from (its note names the file) is left out, and so is one in a folder that can't be
        reached now. Without plugins: none."""
        converters = self._converters_now()
        if not converters:
            return {"count": 0, "files": []}
        who = {c.ref: (c.plugin.id, c.plugin.name) for c in converters}
        roots = {os.path.normcase(r): r for r in outermost(self.roots(), wait=False)}
        looks = {os.path.normcase(r): look for r, look in REACHABLE.look(roots.values()).items()}

        def there(p: str, root: str) -> bool:
            look = looks[os.path.normcase(root)]
            if not look.exists or self._away_of(p) is not None:
                return False
            return not look.answering or os.path.exists(p)       # not answering: as the scan saw it
        with self._lock:
            # a converted file's note (derived_from with a SHA-256: its source isn't an .lbd file) names one source
            notes = self._connect().execute(
                "SELECT path, text FROM meta WHERE key = 'derived_from.files' AND path IN "
                "(SELECT path FROM meta WHERE key = 'derived_from.sha256')").fetchall()
        done = {(os.path.normcase(os.path.dirname(p)), name) for p, name in notes}
        found = sorted((p, roots[os.path.normcase(root)], refs) for p, (root, refs) in self._convertible.items()
                       if os.path.normcase(root) in roots and there(p, root)
                       and (os.path.normcase(os.path.dirname(p)), os.path.basename(p)) not in done)
        plugins: Dict[str, Dict[str, Any]] = {}
        for _, _, refs in found:
            for pid, name in dict.fromkeys(who[r] for r in refs if r in who):
                plugins.setdefault(pid, {"id": pid, "name": name, "count": 0})["count"] += 1

        def names(refs: List[str]) -> List[str]:
            return list(dict.fromkeys(who[r][1] for r in refs if r in who))

        if not found:
            return {"count": 0, "files": []}
        return {"count": len(found), "plugins": list(plugins.values()),
                "files": [{"path": p, "folder": root, "converters": refs, "plugins": names(refs)}
                          for p, root, refs in found[:CONVERTIBLE_SHOWN]]}

    def converted_from(self, sha256: str, name: str) -> List[str]:
        """The indexed files whose note says they were converted from a file with this SHA-256 or
        this name (their `/meta/derived_from`; indexed when the Library reads files' details)."""
        with self._lock:
            rows = self._connect().execute(
                "SELECT DISTINCT path FROM meta WHERE (key = 'derived_from.sha256' AND text = ?) "
                "OR (key = 'derived_from.files' AND text = ? AND path IN "
                "(SELECT path FROM meta WHERE key = 'derived_from.sha256')) ORDER BY path", (sha256, name)).fetchall()
        return [r[0] for r in rows]

    # --- end plan 30e (3b)

    def trash_left_behind(self, path: Path) -> None:
        """Move one file left behind to the Recycle Bin, checked again now: in an open folder, its
        name, over an hour old, not a heartbeat of a file being written. FileActionError if it
        isn't one, OSError if it can't be moved."""
        from .files import FileActionError, send_to_trash

        path = Path(path)
        try:
            old = path.is_file() and path.stat().st_mtime <= time.time() - LEFT_BEHIND_AGE
        except OSError:
            old = False
        if (not old or not left_behind_name(path.name) or not _alone(path)
                or not any(is_inside(str(path), r) for r in outermost(self.roots()))):
            raise FileActionError(f"{path.name} is not a file left behind by a stopped program (in an open "
                                  "folder, over an hour old); nothing was done")
        send_to_trash(path)
        self._left.pop(str(path), None)

    def trash(self, path: Path) -> None:
        """Move a file (a merged sync conflict copy) to the Recycle Bin."""
        from .files import trash

        trash(path)

    # -- the database

    def _connect(self) -> sqlite3.Connection:
        # opened once, by one thread at a time (P-8: several browser tabs searching a new index at
        # once ran the schema update twice, "duplicate column name", then a rebuild that couldn't
        # remove the file another connection held open). One opening of an index file at a time in
        # this process too (two LibraryIndex on the same folder).
        with self._lock:
            if self._db is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with _opening_lock(self.path):
                    try:
                        self._db = self._open()
                    except sqlite3.DatabaseError as e:
                        if _locked(e):                  # held by another program: kept, said, tried at the next use
                            raise IndexBusy(
                                f"The Library index {self.path} is in use by another program (another LBD viewer on "
                                f"the same settings?) and stayed locked for {OPEN_WAIT:g} s; it was left as it is. "
                                "Close the other viewer, or try again in a moment.") from e
                        # damaged, or made by another LBD: a cache, built again
                        log.warning("the Library index %s couldn't be read (%s); it is built again", self.path, e)
                        try:
                            for p in (self.path, self.path.with_name(self.path.name + "-wal"), self.path.with_name(self.path.name + "-shm")):
                                p.unlink(missing_ok=True)
                        except OSError as gone:         # Windows: another program has it open
                            raise IndexBusy(
                                f"The Library index {self.path} couldn't be read ({e}) and couldn't be removed to build "
                                f"it again: {gone.strerror or gone}. Close other LBD viewers, then try again.") from gone
                        self._db = self._open()
            return self._db

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=OPEN_WAIT)
        self._functions.register(db)              # the search's patterns, words, dates (_SqlFunctions)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            # the version read and the schema made in one write transaction: another connection
            # (another process: a second viewer, a search worker) waits, then finds it made (P-8)
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != SCHEMA_VERSION and version != 0:
                raise sqlite3.DatabaseError(f"made by another LBD (schema {version}, this one uses {SCHEMA_VERSION})")
            db.execute("""CREATE TABLE IF NOT EXISTS files (
                path TEXT PRIMARY KEY, root TEXT NOT NULL, folder TEXT NOT NULL, name TEXT NOT NULL,
                version TEXT NOT NULL, size INTEGER, mtime REAL, read INTEGER NOT NULL,
                title TEXT, description TEXT, created TEXT, sort_time REAL, day TEXT, date_from_file INTEGER,
                writer TEXT, lbd_version TEXT, sweep TEXT, points INTEGER, value_names TEXT,
                error TEXT, seen REAL,
                id TEXT, parent_id TEXT, fsid TEXT, hash TEXT, copies INTEGER DEFAULT 0, conflict INTEGER DEFAULT 0,
                star INTEGER DEFAULT 0, project TEXT, users TEXT DEFAULT '', tags TEXT DEFAULT '',
                comment TEXT DEFAULT '', label_text TEXT DEFAULT '', view INTEGER DEFAULT 0,
                searchable TEXT, pieces TEXT, file_labels TEXT, summary TEXT)""")
            # (the long texts last: a search reading the short columns skips them, schema 5)
            # the search's fields (plan 22): each value and axis, each metadata entry (nested keys
            # joined by '.'; `number` and `unit` as the file states them, `scaled` the number in
            # the unit's base `base`: 12 mK -> 0.012 K)
            db.execute("CREATE TABLE IF NOT EXISTS items (path TEXT NOT NULL, kind TEXT NOT NULL, name TEXT, "
                       "label TEXT, unit TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS meta (path TEXT NOT NULL, key TEXT NOT NULL, text TEXT, "
                       "number REAL, unit TEXT, base TEXT, scaled REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS items_path ON items (path)")
            db.execute("CREATE INDEX IF NOT EXISTS items_name ON items (name COLLATE NOCASE)")
            db.execute("CREATE INDEX IF NOT EXISTS meta_path ON meta (path)")
            # an entry's number, and its number in its unit's base, found without reading the table
            db.execute("CREATE INDEX IF NOT EXISTS meta_key ON meta (key COLLATE NOCASE, number, path)")
            db.execute("CREATE INDEX IF NOT EXISTS meta_scaled ON meta (key COLLATE NOCASE, base, scaled, path)")
            # added later without building the index again (plan 29): the kind of a reading error
            # (unreadable_kind; files that couldn't be read are read again once to tell it) and
            # the state of a file being written as last looked at (writing_states)
            have = {r[1] for r in db.execute("PRAGMA table_info(files)")}
            if "error_kind" not in have:
                db.execute("ALTER TABLE files ADD COLUMN error_kind TEXT")
                db.execute("UPDATE files SET version = '' WHERE error IS NOT NULL")
            if "live" not in have:
                db.execute("ALTER TABLE files ADD COLUMN live TEXT")
            db.execute("CREATE TABLE IF NOT EXISTS sidecars (folder TEXT PRIMARY KEY)")
            # ---- the Library's columns from plugins (plan 30e, 3d): the values a plugin's extractor
            # gave, in the meta table's form (key "<plugin-id>.<column>"), and per file and extractor
            # ("<plugin-id>/<name>") the file's and the plugin's versions they were made for (made again
            # when either changes) and the plugin's failure. Added to an older index as they are (no
            # schema change: an index without them gets them empty).
            db.execute("CREATE TABLE IF NOT EXISTS plugin_meta (path TEXT NOT NULL, key TEXT NOT NULL, text TEXT, "
                       "number REAL, unit TEXT, base TEXT, scaled REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS plugin_meta_path ON plugin_meta (path)")
            db.execute("CREATE INDEX IF NOT EXISTS plugin_meta_key ON plugin_meta (key COLLATE NOCASE, number, path)")
            db.execute("CREATE TABLE IF NOT EXISTS plugin_done (path TEXT NOT NULL, extractor TEXT NOT NULL, "
                       "plugin_version TEXT, file_version TEXT, error TEXT, PRIMARY KEY (path, extractor))")
            # ---- end of the columns from plugins
            # folders that can't be reached or listed now, since when (plan 29, item 4)
            db.execute("CREATE TABLE IF NOT EXISTS away (folder TEXT PRIMARY KEY, since REAL, reason TEXT)")
            db.execute("CREATE INDEX IF NOT EXISTS files_id ON files (id)")
            db.execute("CREATE INDEX IF NOT EXISTS files_root ON files (root)")
            db.execute("CREATE INDEX IF NOT EXISTS files_day ON files (day)")
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            db.execute("COMMIT")
            db.execute("PRAGMA busy_timeout = 5000")    # later uses wait as before (sqlite3's 5 s)
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            db.close()
            raise
        return db

    def close(self) -> None:
        self.stop()
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    # -- reading files

    def _summary(self, path: Path) -> Dict[str, Any]:
        if self._summarize is not None:
            return self._summarize(path)
        from .server import read_summary          # the same summary as /api/file, its reader's warnings too
        return read_summary(path)

    def _read(self, path: Path, root: str, st: os.stat_result) -> Dict[str, Any]:
        try:
            return row_from_summary(path, root, st, self._summary(path))
        except Exception as e:                     # damaged, not LBD, newer format, …: listed, with why
            row = _stat_row(path, root, st, error=str(e) or type(e).__name__)
            row["error_kind"] = unreadable_kind(path, e)
            # tried: read again only when the file changes; but an error that may pass (held by
            # another program, a cloud file not downloaded, an I/O error) at the next check (F-503)
            row["read"] = 0 if may_pass(e) else 1
            return row

    def _write(self, rows: List[Dict[str, Any]]) -> None:
        """Rows of files read (again) into the index: each file's row, and its values, axes and
        metadata entries in their tables (those of its earlier version replaced). What isn't read
        from the file stays as it was: the labels shown (worked out from the label files,
        library_labels.apply), copies or conflict (`_compare_same_ids`), and the data hash while
        the version is the same (F-500: a file read again when opened kept no labels)."""
        if not rows:
            return
        items = [i for r in rows for i in r.get("_items", [])]
        meta = [m for r in rows for m in r.get("_meta", [])]
        with self._lock:
            db = self._connect()
            before = {r[0]: r[1:] for r in db.execute(
                f"SELECT path, version, hash, {', '.join(_KEPT)} FROM files WHERE path IN "
                "(SELECT value FROM json_each(?))", [json.dumps([r["path"] for r in rows])])}
            for r in rows:
                old = before.get(r["path"])
                r.update(zip(_KEPT, old[2:]) if old is not None else _KEPT_NEW)
                if old is not None and old[0] == r["version"] and r.get("hash") is None:
                    r["hash"] = old[1]
            cols = [c for c in rows[0] if not c.startswith("_")]
            db.execute("BEGIN")
            paths = [(r["path"],) for r in rows]
            db.executemany("DELETE FROM items WHERE path = ?", paths)
            db.executemany("DELETE FROM meta WHERE path = ?", paths)
            # a file read again: its plugin columns' values are made again (plan 30e, 3d)
            db.executemany("DELETE FROM plugin_meta WHERE path = ?", paths)
            db.executemany("DELETE FROM plugin_done WHERE path = ?", paths)
            db.executemany(f"INSERT OR REPLACE INTO files ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                           [[r[c] for c in cols] for r in rows])
            db.executemany("INSERT INTO items (path, kind, name, label, unit) VALUES (?, ?, ?, ?, ?)", items)
            db.executemany("INSERT INTO meta (path, key, text, number, unit, base, scaled) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           meta)
            db.execute("COMMIT")

    # -- indexing

    def scan(self, folders: Optional[Dict[str, bool]] = None) -> "ScanResult":
        """Bring the index up to date with the open folders now; with `folders` ({folder: also its
        subfolders}, e.g. those the system said changed), only with what is in them. What it found
        (ScanResult) is true when anything changed."""
        with self._scanning:
            if folders is not None and self._sidecar_state is None:
                folders = None                       # no full check yet: this one is
            result = self._scan(folders)
            self._recent.append((self.status["scans"], result))
            return result

    def check(self) -> Dict[str, Any]:
        """Check every open folder now (the Library's "Check folders now"): waits for a check that
        is running, then checks again. What it found, together with what checks that finished
        meanwhile found (they may have seen the new files first): new, changed, gone and moved
        files, and the folders or files that couldn't be read."""
        before = self.status["scans"]                # scans finished before this one was asked for
        own = self.scan()
        meanwhile = [r for n, r in list(self._recent) if n > before and r is not own]
        new, changed, gone, moved = [], [], [], {}
        for r in meanwhile + [own]:
            new += [p for p in r.new if p not in new]
            changed += [p for p in r.changed if p not in changed]
            gone += [p for p in r.gone if p not in gone]
            moved.update(r.moved)
        new = [p for p in new if p not in own.gone]
        changed = [p for p in changed if p not in new and p not in own.gone]
        return {"new": new, "changed": changed, "gone": gone,
                "moved": [{"from": a, "to": b} for a, b in moved.items()],
                "errors": own.errors, "folders": len(outermost(self.roots()))}

    def _scan(self, folders: Optional[Dict[str, bool]] = None) -> "ScanResult":
        roots = outermost(self.roots())
        reading, online = bool(self.read_headers()), self.online()

        def reads(p: Any) -> bool:                   # (a file kept online only would be downloaded)
            return reading and not any(is_inside(str(p), o) for o in online)
        errors: List[Dict[str, str]] = []
        found: List[Tuple[Path, str, os.stat_result]] = []
        left: Dict[str, Tuple[str, int, float, bool]] = {}
        # where to look: (folder, its open folder, also its subfolders)
        if folders is None:
            places = [(root, root, True) for root in roots]
        else:
            places = [(f, root, deep) for f, deep in folders.items()
                      if (root := next((r for r in roots if is_inside(f, r)), None)) is not None]
        scope = _Scope(places, whole=folders is None)
        converters = self._converters_now()           # plan 30e (3b)
        convertible: Dict[str, Tuple[str, List[str]]] = {}
        also = _also_listed if not converters else (
            lambda n: _also_listed(n) or any(suffix_of(n, c.part.suffixes) for c in converters))
        for folder, root, deep in places:
            if folders is not None and not os.path.isdir(folder):
                continue                             # removed since: what was in it is gone
            files = scan.walk_files(Path(folder), errors, also=also) if deep else _files_in(folder, errors)
            for p in files:
                if not scan.is_indexed(p.name):
                    if converters and not left_behind_name(p.name):     # plan 30e (3b)
                        refs = self._converts(p, converters, reads(p))
                        if refs:
                            convertible[str(p)] = (root, refs)
                    if left_behind_name(p.name):
                        try:
                            st = p.stat()
                            left[str(p)] = (root, st.st_size, st.st_mtime, _alone(p))
                        except OSError:
                            pass                     # gone meanwhile: nothing left behind
                    continue
                try:
                    found.append((p, root, p.stat()))
                except OSError as e:
                    errors.append({"path": str(p), "error": e.strerror or str(e)})
        self._left = {**{k: v for k, v in self._left.items() if not scope.has_file(k)}, **left}
        self._convertible = {**{k: v for k, v in self._convertible.items() if not scope.has_file(k)}, **convertible}
        # an open folder that can't be reached now (a network drive offline, renamed for a moment),
        # or a folder that is there but couldn't be listed (no permission, a cloud error; plan 29,
        # item 4 row 14): its files stay listed as they were, not gone, and their labels as shown,
        # so nothing is read again or missing when it is back (F-513)
        lost = [r for r in roots if scope.has_folder(r) and not os.path.isdir(r)]
        lost += [e["path"] for e in errors if e["path"] not in lost and os.path.isdir(e["path"])]
        self.unreachable = [r for r in self.unreachable if not scope.has_folder(r)
                            and any(is_inside(r, o) for o in roots)] + lost
        # a file listed whose details couldn't be read (stat) is there too: not gone either
        unstatted = {e["path"] for e in errors if e["path"] not in lost and os.path.lexists(e["path"])}
        self._remember_away(lost, errors, scope, roots)
        for r in lost:
            if not any(os.path.normcase(e["path"]) == os.path.normcase(r) for e in errors):
                errors.append({"path": r, "error": "can't be reached"})
            for e in errors:
                if os.path.normcase(e["path"]) == os.path.normcase(r) and "stay listed" not in e["error"]:
                    e["error"] += "; its files stay listed as they were until it is back"
        with self._lock:
            known = {r[0]: (r[1], r[2], r[3], r[4]) for r in
                     self._connect().execute("SELECT path, version, read, root, fsid FROM files")
                     if scope.has_file(r[0])}
        todo = [(p, root, st) for p, root, st in found
                if (k := known.get(str(p))) is None or k[0] != _version(st, p) or k[2] != root
                or (not k[1] and reads(p))]
        # the folders that couldn't be read: those checked now, and the others as last seen
        all_errors = [e for e in self.status["errors"] if not scope.has_file(e["path"])] + errors
        self.status.update({"indexing": bool(todo), "done": 0, "total": len(todo), "errors": all_errors})
        batch: List[Dict[str, Any]] = []
        for i, (p, root, st) in enumerate(todo):
            batch.append(self._read(p, root, st) if reads(p) else _stat_row(p, root, st))
            if len(batch) >= 100:
                self._write(batch)
                batch = []
                self.generation += 1
            self.status["done"] = i + 1
        self._write(batch)
        gone = {g for g in set(known) - {str(p) for p, _, _ in found}
                if g not in unstatted and not any(is_inside(g, r) for r in lost)}
        # renamed or moved on the same drive: the file system's id is the same
        new_by_fsid = {f"{st.st_dev}:{st.st_ino}": str(p) for p, _, st in found if str(p) not in known}
        renames = {g: new_by_fsid[known[g][3]] for g in gone if known[g][3] in new_by_fsid}
        if gone:
            with self._lock:
                db = self._connect()
                db.execute("BEGIN")
                for table in ("files", "items", "meta", "plugin_meta", "plugin_done"):
                    db.executemany(f"DELETE FROM {table} WHERE path = ?", [(g,) for g in gone])
                db.execute("COMMIT")
        moved_to = set(renames.values())
        result = ScanResult(
            new=[str(p) for p, _, _ in todo if str(p) not in known and str(p) not in moved_to],
            # another version, not only read now (reading files' details was turned on)
            changed=[str(p) for p, root, st in todo
                     if (k := known.get(str(p))) is not None and (k[0] != _version(st, p) or k[2] != root)],
            gone=sorted(g for g in gone if g not in renames), moved=renames, errors=errors)
        changed = bool(todo or gone)
        if self.writing_states(every=0.0):
            changed = True
        if changed:
            self._compare_same_ids()
        sidecars = self._sidecars([p for p, _, _ in found], scope)
        something = changed or sidecars != self._sidecar_state
        if something or self.moves_waiting:
            from . import library_labels

            try:
                self.notes += library_labels.apply(self, renames)
            except Exception as e:                   # labels must never stop the list
                log.exception("Library: labels couldn't be worked out")
                self.notes.append(f"The Library's labels couldn't be worked out ({e}); the details are in the log.")
            self._sidecar_state = self._sidecars([p for p, _, _ in found], scope)
            changed = something or not self.moves_waiting    # tried again in vain: nothing new to show
        if changed:
            self.generation += 1
        self.status.update({"indexing": False, "scans": self.status["scans"] + 1})
        result.changed_any = changed
        return result

    def _remember_away(self, lost: List[str], errors: List[Dict[str, str]], scope: "_Scope", roots: List[str]) -> None:
        """The folders that can't be reached or listed now (`self.away`), each with since when
        (stored in the index, so a restart doesn't make it "since now"), why, and its open folder."""
        # asked before the index is locked: a share that doesn't answer would hold up every request
        there = {f: os.path.isdir(f) for f in lost}
        with self._lock:
            db = self._connect()
            if not self._away_read:
                self.away = {f: {"since": since, "reason": reason} for f, since, reason in
                             db.execute("SELECT folder, since, reason FROM away")}
                self._away_read = True
            now = time.time()
            kept = {f: a for f, a in self.away.items() if not scope.has_folder(f) and any(is_inside(f, o) for o in roots)}
            for f in lost:
                why = next((e["error"] for e in errors if os.path.normcase(e["path"]) == os.path.normcase(f)), "")
                why = why.split("; its files stay listed")[0] or ("can't be found" if not there[f] else "can't be listed")
                kept[f] = {"since": self.away.get(f, {}).get("since") or now, "reason": why}
            if kept != self.away:
                db.execute("BEGIN")
                db.execute("DELETE FROM away")
                db.executemany("INSERT INTO away (folder, since, reason) VALUES (?, ?, ?)",
                               [(f, a["since"], a["reason"]) for f, a in kept.items()])
                db.execute("COMMIT")
            self.away = kept
        for f, a in self.away.items():
            a["root"] = next((o for o in roots if is_inside(f, o)), f)

    def away_folders(self) -> List[Dict[str, Any]]:
        """For the page's notice (plan 29, item 4, rows 2-4 and 14): each folder that can't be
        reached or listed now, with since when, why, its open folder (`open`: it is one) and how
        many of the listed files are in it."""
        out = []
        with self._lock:
            db = self._connect()
            for f, a in sorted(self.away.items()):
                like = _escape_like(f.rstrip("\\/") + os.sep) + "%"
                n = db.execute("SELECT COUNT(*) FROM files WHERE path LIKE ? ESCAPE '\\'", [like]).fetchone()[0]
                out.append({"folder": f, "since": a["since"], "reason": a["reason"], "root": a.get("root", f),
                            "open": os.path.normcase(a.get("root", f)) == os.path.normcase(f), "files": n})
        looks = REACHABLE.look(a["folder"] for a in out)         # never waits for a share that doesn't answer
        return [{**a, "exists": looks[a["folder"]].exists} for a in out]

    def _away_of(self, path: str) -> Optional[str]:
        """The folder that can't be reached now that `path` is in, or None."""
        return next((f for f in self.away if is_inside(path, f)), None)

    def _sidecars(self, files: List[Path], scope: "_Scope") -> Dict[str, Optional[str]]:
        """The version of the label file of every folder with data files (or labels before): looked
        at now in the folders checked (`scope`), as last seen in the others."""
        from .labels import SIDECAR, maybe_copy

        folders = {str(p.parent) for p in files}
        with self._lock:
            had = [f for (f,) in self._connect().execute("SELECT folder FROM sidecars") if scope.has_folder(f)]
        folders |= set(in_open_folders(had, self.roots()))
        out = {f: v for f, v in (self._sidecar_state or {}).items() if not scope.has_folder(f)}
        for f in folders:
            try:
                st = os.stat(os.path.join(f, SIDECAR))
                out[f] = _version(st)
            except OSError:
                out[f] = None
            for name in _listdir(f):                       # sync conflict copies count as changes
                if maybe_copy(name) and ".broken-" not in name:
                    out[f] = (out[f] or "") + "+" + name
        return out

    def writing_states(self, every: float = 5.0) -> bool:
        """The state of every file being written (live.py: measuring, elsewhere, silent, stopped)
        into the index (`live`), so `is:stopped` / `is:silent` and their counts are one query.
        They change without the file changing (a measurement goes silent), so the Library's
        status asks too, at most every `every` seconds; a change is a new generation (the list and
        its counts are asked again). A page's request (`every` > 0) leaves out files in a folder that
        can't be reached now: it never waits for one. Returns whether any changed."""
        now = time.monotonic()
        if every and now - self._states_at < every:
            return False
        self._states_at = now
        with self._lock:
            rows = self._connect().execute(
                "SELECT path, live, root FROM files WHERE lower(name) LIKE '%.lbd.writing'").fetchall()
        if every:
            looks = REACHABLE.look(root for _, _, root in rows)
            rows = [r for r in rows if looks[r[2]].exists and looks[r[2]].answering]
        changes = [(state, path) for path, old, _ in rows if (state := writing_status(path)) != old]
        if not changes:
            return False
        with self._lock:
            db = self._connect()
            db.execute("BEGIN")
            db.executemany("UPDATE files SET live = ? WHERE path = ?", changes)
            db.execute("COMMIT")
        self.generation += 1
        return True

    def rebuild(self) -> None:
        """Forget the index and read the open folders again (Settings → Library → Rebuild the
        Library, plan 29 item 4 row 13): the indexing stops, the database is closed, deleted and
        made again, then every open folder is read. Label files, data files, Explore's views,
        previews and settings are not touched. (The caller lets the label writer finish first.)"""
        running = self._thread is not None
        self.stop()
        with self._scanning, self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None
            for p in (self.path, self.path.with_name(self.path.name + "-wal"), self.path.with_name(self.path.name + "-shm")):
                p.unlink(missing_ok=True)
            self.unreachable, self.away, self._away_read = [], {}, False
            self._sidecar_state = None
            self._left = {}
            self.missing, self.kept, self.label_state = [], {}, {}
            self.status.update({"indexing": True, "done": 0, "total": 0, "errors": []})
            self.generation += 1
            self._connect()
        if running:
            self.start()
            self.wake()

    def move_root(self, old: str, new: str, change_roots: Callable[[str, str], None]) -> List[Tuple[str, str]]:
        """An open folder that can't be found was renamed or moved (plan 29 item 4 row 4, "Choose
        its new place…"): its rows in the index follow it to `new` (their paths inside it stay),
        so nothing is read again. Refused (ValueError, with what to do) when `new` doesn't look
        like the same folder (fewer than half of its files are there), is or is inside an open
        folder already. `change_roots(old, new)` changes the settings' open folders while no scan
        runs (a scan between would take the files for gone). Returns the files' (old path, new
        path), for what else follows a file (catalog, tabs)."""
        old_r, new_r = str(Path(old).resolve()), str(Path(new).resolve())
        roots = outermost(self.roots())
        if not any(os.path.normcase(old_r) == os.path.normcase(r) for r in roots):
            raise ValueError(f"{old} isn't one of your folders")
        if not os.path.isdir(new_r):
            raise ValueError(f"{new} isn't a folder")
        inside = next((r for r in roots if is_inside(new_r, r) or is_inside(r, new_r)), None)
        if inside is not None:
            raise ValueError(f"{new} is (or holds) a folder of the Library already ({inside}): remove {Path(old).name} "
                             "from the Library instead")
        with self._scanning:
            with self._lock:
                db = self._connect()
                rows = db.execute("SELECT path, version FROM files WHERE root = ?", [old_r]).fetchall()
            moved = [(p, os.path.join(new_r, os.path.relpath(p, old_r))) for p, _ in rows]
            # the same folder: most of its files are there, unchanged (a move keeps their time and size)
            same = 0
            for (p, version), (_, q) in zip(rows, moved):
                try:
                    same += versions.raw(os.stat(q)) == version or versions.content(q) == version
                except OSError:
                    pass
            if rows and same * 2 < len(rows):
                raise ValueError(f"{new} doesn't look like {Path(old).name} moved: only {same} of its {len(rows)} files are "
                                 "there as they were. Add it as a folder of its own instead (+ Add folder)")
            change_roots(old_r, new_r)                   # first: refused (a full disk), nothing has changed
            with self._lock:
                db = self._connect()
                db.execute("BEGIN")
                db.executemany("UPDATE files SET path = ?, root = ? WHERE path = ?", [(q, new_r, p) for p, q in moved])
                for table in ("items", "meta", "plugin_meta", "plugin_done"):     # (plan 30e: plugins' columns too)
                    db.executemany(f"UPDATE {table} SET path = ? WHERE path = ?", [(q, p) for p, q in moved])
                for (folder,) in db.execute("SELECT folder FROM sidecars").fetchall():
                    if is_inside(folder, old_r):
                        rel = os.path.relpath(folder, old_r)
                        db.execute("UPDATE sidecars SET folder = ? WHERE folder = ?",
                                   [new_r if rel == "." else os.path.join(new_r, rel), folder])
                db.execute("DELETE FROM away WHERE folder = ? OR folder LIKE ? ESCAPE '\\'",
                           [old_r, _escape_like(old_r.rstrip("\\/") + os.sep) + "%"])
                db.execute("COMMIT")
            self.away = {f: a for f, a in self.away.items() if not is_inside(f, old_r)}
            self.unreachable = [f for f in self.unreachable if not is_inside(f, old_r)]
            self._sidecar_state = None                     # the next scan looks at every label file
            self.generation += 1
        self.wake()
        return moved

    def refresh(self, path: str) -> None:
        """Read one file again now (LBD itself just changed it), then compare same ids. The labels
        shown for it stay (they come from the label files, library_labels.apply)."""
        p = Path(path).resolve()
        st = p.stat()
        self._reread(self._read(p, self._root_of(p), st))

    def _root_of(self, p: Path) -> str:
        """The open folder a file is indexed under (as indexed; else the outermost holding it)."""
        with self._lock:
            r = self._connect().execute("SELECT root FROM files WHERE path = ?", (str(p),)).fetchone()
        return r[0] if r else next((o for o in outermost(self.roots())
                                    if str(p).lower().startswith(o.lower().rstrip("\\/") + os.sep)), str(p.parent))

    def _reread(self, row: Dict[str, Any]) -> None:
        """One file read again outside a scan (`refresh`, `file`) into the index: its labels and
        copies kept (`_write`), same ids compared again, and when that changes whether files are
        copies or a conflict, the labels worked out again (copies share them, files in conflict
        don't), as the next scan or a fresh index would (F-506)."""
        self._write([row])
        if self._compare_same_ids():
            from . import library_labels

            try:
                self.notes += library_labels.apply(self)
            except Exception as e:                   # labels must never stop the list
                log.exception("Library: labels couldn't be worked out")
                self.notes.append(f"The Library's labels couldn't be worked out ({e}); the details are in the log.")
        self.generation += 1

    def compare_same_ids(self) -> None:
        self._compare_same_ids()
        self.generation += 1

    def _compare_same_ids(self) -> bool:
        """Copies or conflict, for every id that more than one file has (after a scan). True when
        that changed for any file."""
        with self._lock:
            db = self._connect()
            earlier = {p: (c, k) for p, c, k in db.execute(
                "SELECT path, copies, conflict FROM files WHERE copies != 0 OR conflict != 0")}
            groups: Dict[str, List[Tuple[str, str, int, Optional[str]]]] = {}
            for path, ident, version, size, h in db.execute(
                    "SELECT path, id, version, size, hash FROM files WHERE id IN "
                    "(SELECT id FROM files WHERE id IS NOT NULL GROUP BY id HAVING COUNT(*) > 1)"):
                groups.setdefault(ident, []).append((path, version, size, h))
        verdicts: Dict[str, Tuple[int, int]] = {}
        online = self.online()
        for ident, members in groups.items():
            first = members[0]
            same, unread = True, False
            for m in members[1:]:
                if m[1] == first[1]:                       # same size and modification time
                    continue
                if any(is_inside(x[0], o) for x in (first, m) for o in online):      # comparing would download it
                    continue
                # compare the data: labels written into one copy (plan 17) change its size and
                # time, not what was measured
                a, b = self._hash(first), self._hash(m)
                if a is None or b is None:                 # one can't be read now: not known, compared at the next scan
                    unread = True
                elif a != b:
                    same = False
                    break
            if same and unread:                            # what was known of them stays
                same = not any(earlier.get(m[0], (0, 0))[1] for m in members)
            for path, *_ in members:
                verdicts[path] = (len(members) - 1, 0 if same else 1)
        with self._lock:
            db = self._connect()
            db.execute("BEGIN")
            db.execute("UPDATE files SET copies = 0, conflict = 0 WHERE copies != 0 OR conflict != 0")
            db.executemany("UPDATE files SET copies = ?, conflict = ? WHERE path = ?",
                           [(c, k, p) for p, (c, k) in verdicts.items()])
            db.execute("COMMIT")
        return verdicts != {p: v for p, v in earlier.items() if v != (0, 0)}

    def _hash(self, member: Tuple[str, str, int, Optional[str]]) -> Optional[str]:
        """A file's data hash (data_hash), read once per version and kept in the index."""
        path, version, _, known = member
        if known:
            return known
        try:
            digest = data_hash(Path(path))
        except Exception:                               # noqa: BLE001 - unreadable: not compared
            return None
        with self._lock:
            self._connect().execute("UPDATE files SET hash = ? WHERE path = ? AND version = ?", (digest, path, version))
        return digest

    def same_id(self, path: str) -> Dict[str, Any]:
        """The other files with this file's id, whether they are copies or a conflict; for a conflict, whether the measured
        data is the same, what else differs between this file and each other one, and what only this one has (copies.py;
        the files are read, once per version)."""
        self.last_request = time.monotonic()
        p = str(Path(path).resolve())
        with self._lock:
            db = self._connect()
            me = db.execute("SELECT id, summary, conflict, size, mtime FROM files WHERE path = ?", (p,)).fetchone()
            if not me or not me[0]:
                return {"id": None, "others": [], "conflict": False, "only_here": []}
            others = db.execute("SELECT path, summary, size, mtime, version FROM files WHERE id = ? AND path != ?",
                                (me[0], p)).fetchall()
        mine = json.loads(me[1]) if me[1] else {}
        out = []
        for path_o, summary_o, size_o, mtime_o, _ in others:
            theirs = json.loads(summary_o) if summary_o else {}
            out.append({"path": path_o, "size": size_o, "mtime": mtime_o, "title": theirs.get("title"), "data_same": None,
                        "differs": [], "newer": mtime_o > me[4]})
            if me[2]:
                got = _parts_of(p), _parts_of(path_o)
                if None in got:                       # one can't be read now: what the Library knows of them
                    out[-1]["differs"] = differences(mine, theirs)
                else:
                    out[-1].update(copies.compare(*got))
        only_here: List[str] = []
        if me[2] and (own := _parts_of(p)) is not None:
            only_here = copies.only_in(own, [x for o in out if (x := _parts_of(o["path"])) is not None])
        return {"id": me[0], "conflict": bool(me[2]), "size": me[3], "mtime": me[4], "others": out, "only_here": only_here}

    def start(self) -> None:
        """Keep the index up to date in the background (once; later calls do nothing)."""
        if self._thread is not None:
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="library-index", daemon=True)
        self._thread.start()
        pattern_pool().start()                    # the search's pattern workers, ready before the first one

    def stop(self) -> None:
        self._stop = True
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        self.watcher.stop()
        self.status["watching"] = []

    def wrote(self, path: Any) -> None:
        """LBD wrote the new file `path` (a converted one): its folder is checked within a second or so."""
        self.watcher.notice(str(Path(path).resolve().parent))

    def wake(self) -> None:
        """Check every open folder now (a folder added or removed, a setting changed)."""
        self._full_wanted = True
        self._wake.set()

    def _run(self) -> None:
        """Keep the index up to date (library_watch.py): a full check at start and every FULL_EVERY
        seconds or when woken; between them, the folders the system said changed, and the timed
        ones (network drives, folders without notifications)."""
        next_full = 0.0
        while not self._stop:
            now = time.monotonic()
            try:
                if self._full_wanted or now >= next_full:
                    self._full_wanted = False
                    # watched first: a file that arrives during the check is noticed too
                    self.watcher.update(outermost(self.roots()))
                    self.status["watching"] = self.watcher.describe()
                    self.scan()
                    next_full = time.monotonic() + library_watch.FULL_EVERY
                    self.watcher.checked_all(time.monotonic())
                else:
                    due = self.watcher.due(now)
                    self.status["watching"] = self.watcher.describe()
                    if due:
                        self.scan(folders=due)
            except Exception:                      # never stop indexing; the log has the details
                log.exception("Library index: a scan failed")
            # at the latest after LOOK_EVERY: whether every observer still runs (due() looks)
            until = min(next_full, self.watcher.next_time() or math.inf, time.monotonic() + library_watch.LOOK_EVERY)
            self._wake.wait(max(0.05, until - time.monotonic()))
            self._wake.clear()

    # -- what the Library asks

    def _search(self, folder: Optional[str], q: str, date: str = "", project: str = "", tags: Iterable[str] = (),
                users: Iterable[str] = (), starred: bool = False,
                conflicts: bool = False) -> Tuple[Optional["search.Node"], List["search.Problem"]]:
        """The search as one tree (search.py): the separate filters older pages send (`folder`,
        `date`, labels, starred, conflicts) AND the text `q`; and the text's mistakes."""
        older = search.parse(search.filters_text(folder, date, project, list(tags), list(users), starred, conflicts))
        pasted = _ID_LINE.match(q)                 # "# id: 0192…" from a CSV: the id
        query = search.parse(pasted.group(1).lower() if pasted else q)
        trees = [t for t in (older.tree, query.tree) if t is not None]
        tree = None if not trees else trees[0] if len(trees) == 1 else search.And(trees)
        return tree, query.problems

    @staticmethod
    def _where(tree: Optional["search.Node"], resolved: Optional[Dict[int, Any]] = None) -> Tuple[str, List[Any]]:
        """The search tree as an SQL WHERE clause with its parameters (`resolved`: its patterns,
        checked in a worker by `_patterns`)."""
        if tree is None:
            return "", []
        sql = _Sql(resolved)
        cond = sql(tree)
        return " WHERE " + cond, sql.args

    def _patterns(self, tree: Optional["search.Node"], kept_out: Iterable[str] = (),
                  among: Optional[List[str]] = None) -> Tuple[Optional[Dict[int, Any]], List[Dict[str, Any]]]:
        """The search's /patterns/, checked in a worker (F-502), all within `pattern_seconds`; a
        worker still in one match PATTERN_GRACE seconds later is ended, so the viewer never waits
        on a pattern. Each is checked only on the files the search's other parts (joined by AND at
        the top) leave, without those of the fields in `kept_out` (a left box leaves its own field
        out of its counts) and among `among`. Returns {id(term): (matched, not checked) or _ALL}
        for `_where`, and the note when files weren't checked."""
        terms = [t for t in _terms(tree) if t.regex]
        if not terms:
            return None, []
        parts = tree.items if isinstance(tree, search.And) else [tree]
        out = set(kept_out)
        narrow_sql = _Sql()
        narrow = [narrow_sql(p) for p in parts if not _has_pattern(p) and _field_of(p) not in out]
        if among is not None:
            narrow.append(f"files.path IN (SELECT value FROM json_each({narrow_sql.arg(json.dumps(among))}))")
        where = " AND ".join(f"({c})" for c in narrow) or "1"
        conds = []
        for t in terms:
            one = _Sql()
            conds.append((one.term(t), one.args))
        self._connect()                               # the index exists (the worker opens it too)
        pool = pattern_pool()
        # the time limit inside the worker starts when it gets the task; the one here also covers a
        # worker that is still starting, which only the first task after a (re)start may meet
        grace = PATTERN_GRACE if _warm.get("replaced") == pool.replaced else COLD_GRACE
        try:
            answer = pool.run(
                search_functions.match_patterns, str(self.path), where, narrow_sql.args, conds, self.pattern_seconds,
                limit=max(self.pattern_seconds, 0.0) + grace, what="the search's pattern")
            _warm["replaced"] = pool.replaced
        except workers.TaskTimeout:
            why = "the pattern took too long"
        except workers.WorkerError as e:              # busy, crashed: said; the rest of the search answers
            log.warning("Library: a search pattern couldn't be checked: %s", e)
            why = f"the pattern couldn't be checked ({e})"
        else:
            self.last_pattern_checks = answer.value["checked"]
            resolved = {id(t): (m, u) for t, (m, u) in zip(terms, answer.value["terms"])}
            unchecked = set().union(*(set(u) for _, u in answer.value["terms"]))
            return resolved, [_not_checked(len(unchecked))] if unchecked else []
        with self._lock:
            n = self._connect().execute(f"SELECT COUNT(*) FROM files WHERE {where}", narrow_sql.args).fetchone()[0]
        return {id(t): _ALL for t in terms}, [_not_checked(n, why)]

    def list(self, folder: Optional[str] = None, q: str = "", date: str = "", sort: str = "date",
             order: str = "desc", offset: int = 0, limit: int = 200, project: str = "",
             tags: Iterable[str] = (), users: Iterable[str] = (), starred: bool = False,
             conflicts: bool = False, paths: Optional[Iterable[str]] = None,
             plugin_columns: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """One page of the files under `folder` (None: every open folder) matching the search
        text `q` (search.py: words, fields, OR, …) and the separate filters (the date "2026",
        "2026-03" or "2026-03-14", labels), sorted; `problems`: the text's mistakes (with their
        place), labels typed that no file has, and, when patterns took too long, how many files
        weren't checked. `paths`: only among these files (the Files sidebar's Recent list).
        `plugin_columns`: the columns from plugins shown, {"plugins.<plugin-id>.<column>": its
        extractor "<plugin-id>/<name>"} (plan 30e, 3d): each row's `plugin_values` holds theirs, and
        the list may be sorted by one."""
        self.last_request = time.monotonic()
        sorts = {**SORTS, **LABEL_SORTS}
        plugin_columns = dict(plugin_columns or {})
        sort_args: List[Any] = []
        if sort in plugin_columns:                    # by a plugin's column: its number, else its text
            key = sort[len("plugins."):]
            sorts[sort] = ("(SELECT pm.number FROM plugin_meta pm WHERE pm.path = files.path AND pm.key = ?) "
                           f"{'DESC' if order == 'desc' else 'ASC'}, "
                           "(SELECT pm.text FROM plugin_meta pm WHERE pm.path = files.path AND pm.key = ?) COLLATE NOCASE")
            sort_args = [key, key]
        if sort not in sorts:
            raise ValueError(f"sort must be one of {', '.join(sorts)}, not {sort!r}")
        direction = "DESC" if order == "desc" else "ASC"
        tree, problems = self._search(folder, q, date, project, tags, users, starred, conflicts)
        among = None if paths is None else [str(Path(p).resolve()) for p in paths]
        resolved, unchecked = self._patterns(tree, among=among)      # in a worker, before the index is locked
        where, args = self._where(tree, resolved)
        if among is not None:
            where += f"{' AND' if where else ' WHERE'} files.path IN ({', '.join('?' * len(among)) or 'NULL'})"
            args = args + among
        labels = self.index_problems(q) if q.strip() else []
        with self._lock:
            db = self._connect()
            # the search runs once: the files it finds (their row ids), then the page among them
            ids = [i for (i,) in db.execute(f"SELECT rowid FROM files{where}", args)]
            cur = db.execute(f"SELECT {', '.join(ROW_FIELDS)}, rowid FROM files WHERE rowid IN (SELECT value FROM json_each(?)) "
                             f"ORDER BY {sorts[sort]} {direction}, path LIMIT ? OFFSET ?",
                             [json.dumps(ids), *sort_args, max(1, min(limit, 1000)), max(0, offset)])
            total = len(ids)
            found = [(dict(zip(ROW_FIELDS, r)), r[-1]) for r in cur]
            # the page's summaries (for the sweep's axes' names) read after the sort, only for the
            # page: in the sort itself they would be carried for every file the search found
            summaries = dict(db.execute("SELECT rowid, summary FROM files WHERE rowid IN (SELECT value FROM json_each(?))",
                                        [json.dumps([i for _, i in found])]).fetchall())
            rows = [_with_sweep_axes(r, summaries.get(i)) for r, i in found]
            if plugin_columns:
                self._plugin_values(db, rows, plugin_columns)
        for r in rows:
            self._shown(r)
        return {"rows": rows, "total": total, "generation": self.generation,
                "problems": sorted([_problem(p) for p in problems] + labels, key=lambda p: (p["start"], p["end"]))
                + unchecked}

    def count(self, q: str, if_free: bool = False) -> Tuple[Optional[int], Optional[str]]:
        """How many files of the whole Library the search text `q` finds (as the Library lists
        them with no folder chosen): a status item's count (plan 35 §18), and why it isn't the
        whole count, or None. A search whose /patterns/ left files unchecked (the time limit, the
        workers busy) found too few: (that number, the note). `if_free`: a search with a pattern
        isn't counted while the pattern workers are running someone's search: (None, why). A
        search `search.refused` refuses isn't counted: check it first."""
        tree, _ = self._search(None, q)
        if if_free and any(t.regex for t in _terms(tree)) and pattern_pool().busy:
            return None, "the Library's search is busy with a pattern"
        resolved, unchecked = self._patterns(tree)    # in a worker, before the index is locked
        where, args = self._where(tree, resolved)
        with self._lock:
            n = self._connect().execute(f"SELECT COUNT(*) FROM files{where}", args).fetchone()[0]
        return n, "; ".join(u["message"].removesuffix(_LIST_HINT) for u in unchecked) or None

    # ---- the Library's columns from plugins (plan 30e, 3d; plugin_library.py runs the extractors)

    @staticmethod
    def _plugin_values(db: sqlite3.Connection, rows: List[Dict[str, Any]], columns: Dict[str, str]) -> None:
        """Each row's `plugin_values`: {column id: {"text", "number", "unit"} or {"error"}} for the
        shown `columns` ({"plugins.<plugin-id>.<column>": its extractor}); a column without a value
        isn't in it."""
        keys = {c[len("plugins."):]: c for c in columns}
        paths = json.dumps([r["path"] for r in rows])
        found: Dict[str, Dict[str, Any]] = {r["path"]: {} for r in rows}
        for path, key, text, number, unit in db.execute(
                "SELECT path, key, text, number, unit FROM plugin_meta WHERE path IN (SELECT value FROM json_each(?))",
                [paths]):
            if key in keys and path in found:
                found[path][keys[key]] = {"text": text, "number": number, "unit": unit or ""}
        for path, extractor, error in db.execute(
                "SELECT path, extractor, error FROM plugin_done WHERE error IS NOT NULL AND path IN "
                "(SELECT value FROM json_each(?))", [paths]):
            if path in found:
                for column, by in columns.items():
                    if by == extractor:
                        found[path].setdefault(column, {"error": error})
        for r in rows:
            r["plugin_values"] = found[r["path"]]

    def plugin_pending(self, extractor: str, plugin_version: str, limit: int) -> List[Tuple[str, str, Dict[str, Any]]]:
        """Up to `limit` files whose values from `extractor` ("<plugin-id>/<name>") are still to be
        made: read files (their header in the index) without values made for their version and
        this plugin version. Each as (path, file version, header summary). Nothing is read from
        the files themselves."""
        with self._lock:
            found = self._connect().execute(
                "SELECT f.path, f.version, f.summary FROM files f LEFT JOIN plugin_done d ON d.path = f.path "
                "AND d.extractor = ? WHERE f.read = 1 AND f.error IS NULL AND f.summary IS NOT NULL "
                "AND lower(f.name) NOT LIKE '%.writing' AND "
                "(d.path IS NULL OR d.file_version != f.version OR d.plugin_version IS NOT ?) LIMIT ?",
                [extractor, plugin_version, max(1, limit)]).fetchall()
        return [(p, v, json.loads(s)) for p, v, s in found]

    def put_plugin_values(self, extractor: str, plugin_version: str, keys: List[str],
                          done: List[Tuple[str, str, Dict[str, Tuple[str, Optional[float], str]], Optional[str]]]) -> None:
        """The values `extractor` made: per file (path, the file version they were made for,
        {key "<plugin-id>.<column>": (text, number, unit)}, the plugin's failure or None). A file
        changed meanwhile is left for the next round. Its `keys` (every column it fills) are
        replaced; the list's generation changes so the pages ask again."""
        if not done:
            return
        with self._lock:
            db = self._connect()
            now = dict(db.execute("SELECT path, version FROM files WHERE path IN (SELECT value FROM json_each(?))",
                                  [json.dumps([d[0] for d in done])]).fetchall())
            fresh = [d for d in done if now.get(d[0]) == d[1]]
            db.execute("BEGIN")
            for path, version, values, error in fresh:
                db.execute(f"DELETE FROM plugin_meta WHERE path = ? AND key IN ({', '.join('?' * len(keys))})",
                           [path, *keys])
                db.executemany("INSERT INTO plugin_meta (path, key, text, number, unit, base, scaled) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?)",
                               [_meta_row(path, k, t, n, u) for k, (t, n, u) in values.items() if k in keys])
                db.execute("INSERT OR REPLACE INTO plugin_done (path, extractor, plugin_version, file_version, error) "
                           "VALUES (?, ?, ?, ?, ?)", [path, extractor, plugin_version, version, error])
            db.execute("COMMIT")
            if fresh:
                self.generation += 1

    # ---- end of the columns from plugins

    def row(self, path: str) -> Optional[Dict[str, Any]]:
        """One file's row as `list` gives it (its labels too), or None when the Library doesn't
        list it: outside its open folders, or in a folder it skips (scan.SKIP_DIRS)."""
        p = Path(path).resolve()
        root = next((r for r in self.roots() if is_inside(str(p), r)), None)
        if root is None or any(scan._skip_dir(part) for part in Path(os.path.relpath(p, root)).parts[:-1]):
            return None
        with self._lock:
            found = self._connect().execute(f"SELECT {', '.join(ROW_FIELDS)}, summary FROM files WHERE path = ?",
                                            [str(p)]).fetchone()
        if found is None:
            return None
        return self._shown(_with_sweep_axes(dict(zip(ROW_FIELDS, found)), found[-1]))

    def _shown(self, r: Dict[str, Any]) -> Dict[str, Any]:
        """A row as the page gets it: the writing state now, labels as lists, and for a file being
        written whose measurement is also here finished (the same id: a synced folder got the
        finished file first, F-115), that file's path as `finished_as`."""
        r["writing"] = writing_status(r["path"])
        r["away"] = self._away_of(r["path"])          # its folder can't be reached now: can't be opened
        r["users"] = [u for u in (r["users"] or "").split("\n") if u]
        r["tags"] = [t for t in (r["tags"] or "").split("\n") if t]
        r["star"] = bool(r["star"])
        r["finished_as"] = None
        if r["writing"] and r["id"]:
            with self._lock:
                done = self._connect().execute(
                    "SELECT path FROM files WHERE id = ? AND lower(name) NOT LIKE '%.lbd.writing' ORDER BY path LIMIT 1",
                    [r["id"]]).fetchone()
            r["finished_as"] = done[0] if done else None
        return r

    def style_users(self, name: str) -> List[Dict[str, Any]]:
        """The Library's files saved with style preset `name` (their header's `style_name`, plan 20a
        §11.11): path, folder, name, modified time, whether being written. Newest first."""
        roots = self.roots()
        with self._lock:
            found = self._connect().execute(
                "SELECT path, root, folder, name, mtime FROM files WHERE json_extract(summary, '$.style_name') = ? "
                "ORDER BY mtime DESC", [name]).fetchall()
        return [{"path": p, "folder": f, "name": n, "mtime": m, "writing": writing_status(p)}
                for p, r, f, n, m in found if r in roots]

    def folder_summary(self, folder: str) -> Dict[str, Any]:
        """What leaves the Library with `folder` (an open folder being removed): its files, how
        many have labels, and the labels no file elsewhere has, per kind."""
        inside = str(Path(folder).resolve())
        prefix = inside.rstrip(os.sep) + os.sep
        with self._lock:
            rows = self._connect().execute("SELECT path, star, project, users, tags, comment FROM files").fetchall()
        here: Dict[str, set] = {"project": set(), "users": set(), "tags": set()}
        elsewhere: Dict[str, set] = {"project": set(), "users": set(), "tags": set()}
        files = labelled = 0
        for path, star, project, users, tags, comment in rows:
            mine = path.startswith(prefix)
            found = {"project": {project} if project else set(),
                     "users": {u for u in (users or "").split("\n") if u},
                     "tags": {t for t in (tags or "").split("\n") if t}}
            for kind, names in found.items():
                (here if mine else elsewhere)[kind].update(names)
            if mine:
                files += 1
                labelled += 1 if (star or comment or any(found.values())) else 0
        return {"files": files, "labelled": labelled,
                "labels_only_here": {k: sorted(here[k] - elsewhere[k]) for k in here}}

    def facets(self, folder: Optional[str] = None, q: str = "", date: str = "", project: str = "",
               tags: Iterable[str] = (), users: Iterable[str] = (), starred: bool = False,
               conflicts: bool = False) -> Dict[str, Any]:
        """The date tree (year → month → day, with counts) of the files under `folder` matching
        the search, the folder tree of every open folder with the number of files below each, and
        the number of files in all of them (`total`: a folder opened inside another counts once).
        Each box's counts are for the search without that box's own field (the date tree without
        `date:`, the tags without `tag:`, …: its top-level parts), so they say what a click there
        gives."""
        self.last_request = time.monotonic()
        tree, _ = self._search(folder, q, date, project, tags, users, starred, conflicts)
        # the patterns once for every box (in a worker), on the files the parts no box leaves out leave
        resolved, _ = self._patterns(tree, kept_out=("date", "project", "user", "tag", "is", "unreadable"))

        def leaving_out(field: str, word: Optional[str] = None) -> Tuple[str, List[Any]]:
            return self._where(search.without(tree, lambda t: t.field == field and
                                              (word is None or word in [v.lower() for v in t.values])), resolved)

        boxes = {"project": leaving_out("project"), "user": leaving_out("user"), "tag": leaving_out("tag"),
                 "starred": leaving_out("is", "starred")}
        with self._lock:
            db = self._connect()
            where, args = leaving_out("date")
            days = db.execute(f"SELECT day, COUNT(*) FROM files{where} GROUP BY day", args).fetchall()
            folders = db.execute("SELECT root, folder, COUNT(*) FROM files GROUP BY root, folder").fetchall()
            total = db.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            # "Needs attention" (plan 29, item 3): each entry counted without the fold's own parts
            where, args = self._where(search.without(tree, _attention_part), resolved)
            counts = db.execute(f"SELECT {', '.join(sql for _, sql in _ATTENTION)} FROM files{where}", args).fetchone()
            attention = {name: int(n or 0) for (name, _), n in zip(_ATTENTION, counts)}
            n_conflicts = attention["conflict"]
            labelled: Dict[str, list] = {}
            answers: Dict[Tuple[str, Tuple[Any, ...]], list] = {}    # boxes with the same search: one query
            for box, (where, args) in boxes.items():
                if (where, tuple(args)) not in answers:
                    answers[(where, tuple(args))] = db.execute(
                        f"SELECT project, users, tags, star FROM files{where}", args).fetchall()
                labelled[box] = answers[(where, tuple(args))]
        dates: Dict[str, Dict[str, Dict[str, int]]] = {}
        for day, n in days:
            if day:
                y, m, d = day.split("-")
                dates.setdefault(y, {}).setdefault(m, {})[d] = n
        trees = {"projects": {}, "users": {}, "tags": {}}
        for kind, name in (("project", "projects"), ("users", "users"), ("tags", "tags")):
            for label in self.kept.get(kind, {}):                # kept without a file: shown, with 0
                _count(trees[name], label, 0)
        # a label the search names (as a tick writes it) is shown in its box though no file listed has
        # it, with 0, so it can be unticked there (F-508)
        for t in _terms(tree):
            if t.field in ("project", "user", "tag") and not t.regex:
                for v, q in zip(t.values, t.quoted):
                    if q and v.strip():
                        _count(trees[{"project": "projects", "user": "users", "tag": "tags"}[t.field]], v, 0)
        n_starred = sum(1 for *_, star in labelled["starred"] if star)
        # each file counts once per label and group (F-1600): `a/b` and `a/c` add 1 to `a`
        for p, *_ in labelled["project"]:
            if p:
                _count_file(trees["projects"], [p])
        for _, us, *_ in labelled["user"]:
            _count_file(trees["users"], (us or "").split("\n"))
        for _, _, ts, _ in labelled["tag"]:
            _count_file(trees["tags"], (ts or "").split("\n"))
        return {"dates": dates, "folders": self._folder_tree(folders), "total": total, "conflicts": n_conflicts,
                "attention": attention,
                "projects": _label_tree(trees["projects"]), "users": _label_tree(trees["users"]),
                "tags": _label_tree(trees["tags"]), "starred": n_starred, "missing": len(self.missing),
                "generation": self.generation}

    # -- the search box: suggestions and labels that don't exist

    def _labels(self, field: str) -> Dict[str, int]:
        """Every label of a kind (project, user, tag) with its number of files; labels kept
        without a file too, with 0."""
        column = {"project": "project", "user": "users", "tag": "tags"}[field]
        counts: Dict[str, int] = {label: 0 for label in self.kept.get({"user": "users", "tag": "tags"}.get(field, field), {})}
        with self._lock:
            for (text,) in self._connect().execute(f"SELECT {column} FROM files WHERE COALESCE({column}, '') != ''"):
                for label in (text.split("\n") if field != "project" else [text]):
                    if label:
                        counts[label] = counts.get(label, 0) + 1
        return counts

    def label_problems(self, text: str) -> List[Dict[str, Any]]:
        """A label typed in the search that no file has (`tag:papr`): it matches nothing, said
        with the closest label ("no tag 'papr' — did you mean paper?")."""
        out: List[Dict[str, Any]] = []
        known: Dict[str, Dict[str, int]] = {}

        def walk(node: Optional["search.Node"]) -> None:
            if node is None:
                return
            if isinstance(node, search.Not):
                walk(node.item)
            elif isinstance(node, (search.And, search.Or)):
                for i in node.items:
                    walk(i)
            elif node.field in ("project", "user", "tag") and not node.regex:
                labels = known.setdefault(node.field, self._labels(node.field))
                folded = [lb.casefold() for lb in labels]
                for v, quoted in zip(node.values, node.quoted):
                    w = v.casefold()
                    hit = any(lb == w or lb.startswith(w + "/") for lb in folded) if quoted else any(w in lb for lb in folded)
                    if not hit:
                        guess = difflib.get_close_matches(v, list(labels), n=1, cutoff=0.5)
                        hint = f" — did you mean {guess[0]}?" if guess else ""
                        out.append({"start": node.start, "end": node.end, "as_text": False,
                                    "message": f"no {node.field} '{v}'{hint} (no file has it)"})

        walk(search.parse(text).tree)
        return out

    def index_problems(self, text: str) -> List[Dict[str, Any]]:
        """What the index can tell about a search's parts (said under the box, `GET
        /api/library/parse` and the list): a label no file has (`label_problems`), a metadata
        comparison whose unit no entry has (F-025), an id start that several files share (F-505),
        and `in:` with a path that isn't a full one (F-515). A pasted id line is read as its id."""
        pasted = search.id_line(text)
        if pasted:                                     # (a whole id: never one several files share)
            return []
        out = self.label_problems(text)
        for t in _terms(search.parse(text).tree):
            if t.key is not None and t.field == "meta" and not t.regex and not any(t.quoted):
                out += self._unit_problems(t)
            elif not t.regex and (t.field in ("id", "from") or (t.field is None and not t.quoted[0])):
                out += self._id_problems(t)
            elif t.field == "in" and not Path(t.values[0]).is_absolute():   # F-515
                out.append({"start": t.start, "end": t.end, "as_text": False,
                            "message": "in: takes a full path (a click on a folder in Folders writes it); "
                                       "folder: finds any part of a folder's path"})
        return out

    def _unit_problems(self, t: "search.Term") -> List[Dict[str, Any]]:
        """`meta.<key>:<50mK` that finds no file: why, when no entry of that key has a unit or the
        unit asked for (a unit is only ever what the file states)."""
        units = [n[1] for n in search.term_numbers(t) if n is not None and n[1]]
        if not units:
            return []
        sql = _Sql()
        cond = sql.meta(t)
        key = ".".join(t.key or [])
        with self._lock:
            db = self._connect()
            if db.execute(f"SELECT 1 FROM files WHERE {cond} LIMIT 1", sql.args).fetchone():
                return []                                   # it finds files: nothing to say
            entries = db.execute("SELECT COUNT(*) FROM meta WHERE key = ? COLLATE NOCASE", [key]).fetchone()[0]
            bases = {b for (b,) in db.execute("SELECT DISTINCT COALESCE(base, '') FROM meta WHERE key = ? "
                                              "COLLATE NOCASE AND number IS NOT NULL", [key])}
        label = search._field_text("meta", t.key)
        asked = {search.unit_base(u)[1] for u in units}
        theirs = sorted(b for b in bases if b)
        if not entries:
            message = f"{label}: no file has this entry"
        elif len(asked) > 1:
            message = f"{label}: a range in two units ({', '.join(units)}) finds nothing: use one unit"
        elif not theirs:
            message = f"{label}: no entry has a unit (as the file states it): leave out {units[0]} to compare plain numbers"
        elif asked.isdisjoint(theirs):
            message = (f"{label}: no entry is in {units[0]} (they are in {', '.join(theirs)}): use a unit that "
                       f"compares with {theirs[0]}")
        else:
            return []                                       # the unit is right; no entry is in range
        return [{"start": t.start, "end": t.end, "as_text": False, "message": message}]

    def _id_problems(self, t: "search.Term") -> List[Dict[str, Any]]:
        """An id start that several files' ids share (`id:01a204bb`): ids made in the same minute
        start alike, so more of it is needed, or its end."""
        column = "parent_id" if t.field == "from" else "id"
        out = []
        for v in t.values:
            w = v.lower()
            if _WHOLE_ID.fullmatch(w) or (t.field is None and not _ID_START.fullmatch(w)):
                continue
            with self._lock:
                files, ids = self._connect().execute(
                    f"SELECT COUNT(*), COUNT(DISTINCT {column}) FROM files WHERE {column} LIKE ? ESCAPE '\\'",
                    [_escape_like(w) + "%"]).fetchone()
            if ids > 1:
                what = (f"{files} files have an id starting with {w}" if column == "id" else
                        f"files made from {ids} different ids starting with {w}")
                out.append({"start": t.start, "end": t.end, "as_text": False,
                            "message": f"{what}: type more of it, or the id's end (its last 12 characters)"})
        return out

    def suggest(self, q: str, at: int, limit: int = 20) -> Dict[str, Any]:
        """Suggestions for the part of the search at the cursor (`GET /api/library/suggest`):
        {from, to, items: [{insert, label, kind, detail}]}; replace q[from:to] by an item's
        `insert`. Field names while a word is typed; after `tag:` / `user:` / `project:` the
        labels in use, after `value:` / `axis:` / `unit:` the names and units in the index, after
        `meta.` the metadata keys (after `meta.<key>:` its values), after `is:` / `has:` / `no:`
        their words. Most used first; at most `limit`."""
        self.last_request = time.monotonic()
        s = search.suggest_at(q, at)
        p = s.prefix.casefold()
        items: List[Dict[str, Any]] = []

        def files(n: int) -> str:
            return f"{n} file{'s' if n != 1 else ''}"

        if s.field is None:
            for name in list(search.FIELDS) + ["meta.", search.COLUMN_PREFIX]:
                if name.startswith(p) and (name != p or not p):
                    items.append({"insert": name if name.endswith(".") else name + ":", "label": name if name.endswith(".") else name + ":",
                                  "kind": "field", "detail": search.FIELD_HELP[name]})
            items.sort(key=lambda i: (not i["insert"].startswith(p) if p else False))
        elif s.field == "meta.":
            with self._lock:
                rows = self._connect().execute(
                    "SELECT key, COUNT(DISTINCT path) AS n FROM meta WHERE key LIKE ? ESCAPE '\\' "
                    "GROUP BY key COLLATE NOCASE ORDER BY n DESC, key COLLATE NOCASE LIMIT ?",
                    ["%" + _escape_like(p) + "%", limit]).fetchall()
            for key, n in rows:
                items.append({"insert": "meta." + ".".join(search.quote_key_part(k) for k in key.split(".")) + ":",
                              "label": key, "kind": "meta_key", "detail": files(n)})
        elif s.field in ("is", "has", "no", "unreadable"):
            words = search._state_words(s.field)
            items = [{"insert": s.head + w, "label": w, "kind": "word", "detail": d} for w, d in words.items()
                     if w.startswith(p)]
        elif s.field in ("project", "user", "tag"):
            labels = sorted(((lb, n) for lb, n in self._labels(s.field).items() if p in lb.casefold()),
                            key=lambda x: (not x[0].casefold().startswith(p), -x[1], x[0].casefold()))
            items = [{"insert": s.head + search.quote_value(lb), "label": lb, "kind": s.field, "detail": files(n)}
                     for lb, n in labels[:limit]]
        elif s.field in ("value", "axis", "unit"):
            column, where = ("unit", "COALESCE(unit, '') != ''") if s.field == "unit" else ("name", "kind = ?")
            args: List[Any] = [] if s.field == "unit" else [s.field]
            with self._lock:
                rows = self._connect().execute(
                    f"SELECT {column}, COUNT(DISTINCT path) AS n FROM items WHERE {where} AND {column} LIKE ? ESCAPE '\\' "
                    f"GROUP BY {column} COLLATE NOCASE ORDER BY n DESC, {column} COLLATE NOCASE LIMIT ?",
                    args + ["%" + _escape_like(p) + "%", limit]).fetchall()
            items = [{"insert": s.head + search.quote_value(name), "label": name, "kind": s.field, "detail": files(n)}
                     for name, n in rows]
        elif s.field == "meta" and s.key is not None:
            with self._lock:
                rows = self._connect().execute(
                    "SELECT text, COUNT(DISTINCT path) AS n FROM meta WHERE key = ? COLLATE NOCASE AND text LIKE ? "
                    "ESCAPE '\\' GROUP BY text ORDER BY n DESC, text LIMIT ?",
                    [".".join(s.key), "%" + _escape_like(p) + "%", limit]).fetchall()
            items = [{"insert": s.head + search.quote_value(text), "label": text, "kind": "value", "detail": files(n)}
                     for text, n in rows]
        elif s.field == search.COLUMN_PREFIX:          # the plugins' columns with values (plan 35 §18)
            with self._lock:
                rows = self._connect().execute(
                    "SELECT key, COUNT(DISTINCT path) AS n FROM plugin_meta WHERE key LIKE ? ESCAPE '\\' "
                    "GROUP BY key ORDER BY n DESC, key LIMIT ?", ["%" + _escape_like(p) + "%", limit]).fetchall()
            for key, n in rows:
                written = search.COLUMN_PREFIX + ".".join(search.quote_key_part(k) for k in key.split(".", 1)) + ":"
                items.append({"insert": written, "label": key, "kind": "column", "detail": files(n)})
        return {"from": s.start, "to": s.end, "items": items[:limit]}

    def _folder_tree(self, counts: List[Tuple[str, str, int]]) -> List[Dict[str, Any]]:
        trees = []
        roots = self.roots()
        indexed = outermost(roots, wait=False)
        looks = REACHABLE.look(roots)
        for root in [looks[r].resolved for r in roots]:
            node = {"path": root, "name": Path(root).name or root, "count": 0, "children": []}
            trees.append(node)
            base = next((o for o in indexed if os.path.normcase(root) == os.path.normcase(o)
                         or os.path.normcase(root).startswith(os.path.normcase(o).rstrip("\\/") + os.sep)), root)
            inner = os.path.relpath(root, base).replace(os.sep, "/") if base != root else ""
            for r, folder, n in counts:
                if os.path.normcase(r) != os.path.normcase(base):
                    continue
                rel = folder if not inner else (folder[len(inner) + 1:] if folder.startswith(inner + "/") else
                                                "" if folder == inner else None)
                if rel is None:
                    continue
                node["count"] += n
                cur = node
                for part in [p for p in rel.split("/") if p]:
                    child = next((c for c in cur["children"] if c["name"] == part), None)
                    if child is None:
                        child = {"path": str(Path(cur["path"]) / part), "name": part, "count": 0, "children": []}
                        cur["children"].append(child)
                    child["count"] += n
                    cur = child
            _sort_tree(node)
        return trees

    def versions(self) -> Dict[str, str]:
        """Every indexed file's version (size and modification time), by path: what the
        previews (previews.py) are drawn for."""
        with self._lock:
            return dict(self._connect().execute("SELECT path, version FROM files"))

    def identity(self, path: str) -> Tuple[Optional[str], bool, int]:
        """A file's id as indexed, whether it is in a conflict (same id, other content), and
        how many other indexed files have that id."""
        p = str(Path(path).resolve())
        with self._lock:
            db = self._connect()
            r = db.execute("SELECT id, conflict FROM files WHERE path = ?", (p,)).fetchone()
            if not r or not r[0]:
                return None, False, 0
            n = db.execute("SELECT COUNT(*) FROM files WHERE id = ? AND path != ?", (r[0], p)).fetchone()[0]
        return r[0], bool(r[1]), n

    def file(self, path: str) -> Dict[str, Any]:
        """A file's summary (as /api/file gives it), from the index; read now when it isn't there
        yet, is out of date, or wasn't read (headers off). Raises FileNotFoundError or the
        reading error."""
        self.last_request = time.monotonic()
        p = Path(path).resolve()
        st = p.stat()
        with self._lock:
            r = self._connect().execute("SELECT version, summary, root FROM files WHERE path = ?", (str(p),)).fetchone()
        known = json.loads(r[1]) if r and r[0] == _version(st, p) and r[1] else None
        # a file being written with nothing measured yet is said by its state now (it may have
        # stopped since it was read: refused then), so it is read again
        if known is not None and not known.get("nothing_measured"):
            return {**known, "writing": writing_status(str(p))}   # the status now, not when read
        summary = self._summary(p)                 # raises: the page shows why
        self._reread(row_from_summary(p, r[2] if r else self._root_of(p), st, summary))
        return summary


# ---- files left behind after a program stopped (plan 24 decision 14) ---------------------------

LEFT_BEHIND_AGE = 3600.0          # seconds: younger temporary files may belong to a program working now
CONVERTIBLE_SHOWN = 500           # files a plugin's converter takes, listed at most (plan 30e, 3b)


def _also_listed(name: str) -> bool:
    """Files a scan looks at besides those the folder panel shows: rescue files (listed) and
    files left behind (named in a note)."""
    return scan.is_rescue(name) or left_behind_name(name)


def left_behind_name(name: str) -> bool:
    """A temporary file of LBD's that a stopped program may leave: a save's or copy and swap's
    `~name.lbd.….tmp` (before 3.2: `name.lbd.tmp-…`), a finish's `name.lbd.finishing`, the label file's `~.lbd-library.json.….tmp`,
    a heartbeat `name.lbd.live` (left behind only without its `name.lbd.writing`)."""
    low = name.lower()
    if low.startswith("~") and low.endswith(".tmp"):
        return ".lbd." in low[2:] or low.startswith("~.lbd-library.json.")
    return (low.find(".lbd.tmp-") > 0 or low.startswith(".lbd-library.json.tmp-")    # .tmp-convert-: plan 30e
            or (low.endswith((".lbd.finishing", ".lbd.live")) and not low.startswith(".lbd.")))


def _writing_of(path: Path) -> Path:
    """`name.lbd.writing` beside a heartbeat `name.lbd.live`."""
    return path.with_name(path.name[: -len(".live")] + ".writing")


def _alone(path: Path) -> bool:
    """Not a heartbeat whose file is still being written (or stopped and kept)."""
    return not (path.name.lower().endswith(".live") and _writing_of(path).exists())


def writing_status(path: str) -> Optional[str]:
    """For a file being written (name.lbd.writing): "measuring" (here), "elsewhere" (on another
    computer, synced here), "silent" (no sign from that computer lately) or "stopped" (live.py);
    else None."""
    if not scan.is_writing(path):
        return None
    from . import live

    try:
        state = live.shared().status(path)["state"]
    except OSError:                              # gone meanwhile (finished: renamed)
        return None
    return None if state == "gone" else state


class _Scope:
    """What one scan looks at: every open folder (`whole`), or some folders, each alone or with its
    subfolders ([(folder, open folder, also subfolders)])."""

    def __init__(self, places: List[Tuple[str, str, bool]], whole: bool):
        self.places, self.whole = places, whole

    def has_folder(self, folder: str) -> bool:
        return self.whole or any(is_inside(folder, f) if deep else os.path.normcase(folder) == os.path.normcase(f)
                                 for f, _, deep in self.places)

    def has_file(self, path: str) -> bool:
        """A file (or a folder that couldn't be read) the scan looks at."""
        return self.whole or self.has_folder(os.path.dirname(path)) or self.has_folder(path)


def _files_in(folder: str, errors: List[Dict[str, str]]) -> List[Path]:
    """The files directly in `folder` (not in its subfolders); a folder that can't be read is
    added to `errors`."""
    try:
        with os.scandir(folder) as it:
            return sorted((Path(e.path) for e in it if e.is_file()), key=lambda p: p.name.lower())
    except OSError as e:
        errors.append({"path": folder, "error": e.strerror or str(e)})
        return []


def _listdir(folder: str) -> List[str]:
    try:
        return os.listdir(folder)
    except OSError:
        return []


def _count(tree: Dict[str, Any], label: str, n: int = 1) -> None:
    """Count a nested label (a/b/c) in a tree of {part: {"n": count, "c": children}} (n 0: only
    make sure it is there, e.g. a label kept without a file)."""
    node = tree
    for part in label.split("/"):
        child = node.setdefault(part, {"n": 0, "c": {}})
        child["n"] += n
        node = child["c"]


def _count_file(tree: Dict[str, Any], file_labels: Iterable[str]) -> None:
    """Count one file's labels of a kind: 1 for each label and each group above one, however many
    of the file's labels are under that group (the counts are files, as a click there finds)."""
    for label in file_labels:
        if label:
            _count(tree, label, 0)                    # every node there, before any is counted
    seen = set()
    for label in file_labels:
        parts = label.split("/") if label else []
        for k in range(1, len(parts) + 1):
            seen.add(tuple(parts[:k]))
    for path in seen:
        node: Dict[str, Any] = {"c": tree}
        for part in path:
            node = node["c"][part]
        node["n"] += 1


def _label_tree(tree: Dict[str, Any], prefix: str = "") -> List[Dict[str, Any]]:
    """[{label, name, count, children}] sorted by name: what the filter boxes show."""
    out = []
    for name in sorted(tree, key=str.lower):
        label = f"{prefix}{name}"
        out.append({"label": label, "name": name, "count": tree[name]["n"],
                    "children": _label_tree(tree[name]["c"], label + "/")})
    return out


def _parts_of(path: str) -> Optional[Dict[str, Any]]:
    try:
        return copies.parts(path)
    except Exception:                                  # noqa: BLE001 - gone, held or damaged: not compared
        return None


def differences(a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    """What differs between two files' header summaries, in words for the page, where their contents can't be compared
    (`copies.compare`)."""
    out = []
    for key, word in (("title", "title"), ("description", "description"), ("created", "date (created)")):
        if (a.get(key) or "") != (b.get(key) or ""):
            out.append(word)
    if set((a.get("meta") or {})) != set((b.get("meta") or {})) or (a.get("meta") or {}) != (b.get("meta") or {}):
        out.append("metadata")
    shape = lambda s: sorted((v["name"], tuple(v["shape"])) for v in s.get("values", []))   # noqa: E731
    if shape(a) != shape(b):
        out.append("values or their sizes")
    axes = lambda s: sorted((x["name"], x["length"], x.get("min"), x.get("max")) for x in s.get("axes", []))   # noqa: E731
    if axes(a) != axes(b):
        out.append("axes")
    return out or ["their contents"]


def _sort_tree(node: Dict[str, Any]) -> None:
    node["children"].sort(key=lambda c: c["name"].lower())
    for c in node["children"]:
        _sort_tree(c)
