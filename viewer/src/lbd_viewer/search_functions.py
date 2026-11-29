"""The Python functions the Library search's SQL calls (library.py registers them on its
connection), and the search's /patterns/, which run in a worker process (F-502).

A /pattern/ is Python's `re`, which holds the interpreter for the whole of one match: a pattern
like `(a+)+b` on a long name can take minutes, and while it runs every other request of the viewer
waits. So the Library never matches patterns in the server process. `match_patterns` runs in a
worker (workers.py) with its own connection to the index: it checks the patterns, stopping between
files when the search's time is up (`PATTERN_SECONDS` in library.py), and gives back the files each
pattern matched and those it didn't check. A single match that runs past the time limit has its
worker ended (workers.TaskTimeout); the files are then said to be not checked.

This module imports only the standard library and search.py, so a worker starts in a moment.
"""

from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from . import search

LINE_LIMIT = 10_000       # characters of one piece of text (a name, a title, an entry) a pattern is tried on


class SqlFunctions:
    """The functions the search's SQL calls: patterns with a time limit per search, whole words,
    case-insensitive text beyond ASCII, dates in text."""

    def __init__(self) -> None:
        self.deadline: Optional[float] = None
        self.unchecked: set = set()
        self.checked = 0                          # pattern checks done (one per file and piece of SQL)
        self._patterns: Dict[str, Any] = {}
        self._words: Dict[str, Any] = {}

    def start(self, seconds: Optional[float]) -> None:
        """A new search: its patterns may take `seconds` (None: no limit)."""
        self.deadline = None if seconds is None else time.monotonic() + seconds
        self.unchecked = set()
        self.checked = 0

    def register(self, db: sqlite3.Connection) -> None:
        db.create_function("lbd_re", 3, self.pattern)
        db.create_function("lbd_words", 2, self.words, deterministic=True)
        db.create_function("lbd_has", 2, lambda text, needle: int(needle.casefold() in (text or "").casefold()),
                           deterministic=True)
        db.create_function("lbd_time", 1, text_time, deterministic=True)
        # case-insensitive beyond ASCII (SQLite's NOCASE and LIKE fold A-Z only, F-1604)
        db.create_function("lbd_same", 2, lambda a, b: int((a or "").casefold() == (b or "").casefold()),
                           deterministic=True)
        db.create_function("lbd_label", 2, has_label, deterministic=True)

    def pattern(self, pattern: str, path: str, text: Optional[str]) -> Optional[int]:
        """1 when a line of `text` matches (its first LINE_LIMIT characters); None when the
        search's time is up (not checked)."""
        if self.deadline is not None and time.monotonic() > self.deadline:
            self.unchecked.add(path)
            return None
        rx = self._patterns.get(pattern)
        if rx is None:
            rx = self._patterns[pattern] = search.compile_pattern(pattern)
        self.checked += 1
        return int(any(rx.search(line[:LINE_LIMIT]) for line in (text or "").split("\n")))

    def words(self, phrase: str, text: Optional[str]) -> int:
        """1 when `text` has the phrase's words, whole and in that order, on one line."""
        rx = self._words.get(phrase)
        if rx is None:
            body = r"[ \t]+".join(re.escape(w) for w in phrase.split())
            rx = self._words[phrase] = re.compile(r"(?<!\w)" + body + r"(?!\w)", re.IGNORECASE)
        return int(bool(rx.search(text or "")))


def has_label(text: Optional[str], label: str) -> int:
    """1 when one of the labels in `text` (one per line) is `label` or under it, in any case."""
    want = label.casefold()
    return int(any(x == want or x.startswith(want + "/") for x in (text or "").casefold().split("\n") if x))


def text_time(text: Optional[str]) -> Optional[float]:
    """The UTC timestamp of an ISO date and time in a text (this computer's zone when it has
    none), or None."""
    if not text:
        return None
    t = text.strip()
    try:
        when = datetime.fromisoformat(t[:-1] + "+00:00" if t.endswith(("Z", "z")) else t)
    except ValueError:
        return None
    return (when if when.tzinfo else when.astimezone()).timestamp()


def match_patterns(db_path: str, narrow: str, narrow_args: List[Any], terms: List[Tuple[str, List[Any]]],
                   seconds: float) -> Dict[str, Any]:
    """In a worker: each pattern term's SQL (`terms`: (condition, its parameters)) on the files
    that `narrow` leaves (the search's other parts joined by AND), all of them together within
    `seconds`. Returns {"terms": [(paths matched, paths not checked)], "checked": checks done}."""
    db = sqlite3.connect(db_path, timeout=5)
    try:
        functions = SqlFunctions()
        functions.register(db)
        functions.start(seconds)
        out = []
        for cond, args in terms:
            functions.unchecked = set()
            found = [p for (p,) in db.execute(f"SELECT files.path FROM files WHERE ({narrow}) AND ({cond})",
                                              list(narrow_args) + list(args))]
            out.append((found, sorted(functions.unchecked)))
        return {"terms": out, "checked": functions.checked}
    finally:
        db.close()
