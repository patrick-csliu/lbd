"""The Library's search syntax (plan 22, GitHub style): the text of the search box read into a tree
of terms, with every mistake said and where it is. Pure Python, no SQL: library.py turns the tree
into SQL, and the page asks `GET /api/library/parse` for the parts and the mistakes, so the rules
live in one place.

The rules (docs/viewer/search.md says them for users):

- Words are joined by AND: `rabi 2026`. A word matches inside the text (`res` finds "resonator");
  a quoted phrase (`"cool down"`, `\\"` for a quote inside) matches whole words in that order.
- `-term` or `NOT term`: without it. `A OR B`: either. Brackets group, up to 5 levels deep.
  Only uppercase `AND` / `OR` / `NOT` are operators; `or` is a word.
- `field:value` searches one field (FIELDS). Several values with commas: any of them
  (`tag:paper,draft`); the field repeated: all of them (`tag:paper tag:draft`).
- Numbers and dates compare: `>`, `>=`, `<`, `<=`, ranges `10..50`, `10..*`, `*..50`. A number may
  carry a unit with an SI prefix (`<50mK`, `>=2.5GHz`); dates are `YYYY`, `YYYY-MM`, `YYYY-MM-DD`
  or `YYYY-MM-DDTHH:MM[:SS][zone]`.
- `meta.<key>:` one metadata entry; nested keys joined by `.`; a part of the key with `.`, `:`, a
  space or `"` is quoted (`meta."run id":42`, `meta.fridge."T mxc":<20mK`).
- `col.<plugin-id>.<column>:` one Library column from a plugin (plan 35 §18; written
  `plugins.<plugin-id>.<column>:` before, plan 30e, 3d, which still works), as `meta.`: its
  text, number (with its unit) or date (`col.lbd-demo.points:>100`). It finds by the values
  last made for the column (made while it is shown): kept, and found, after the column is hidden or
  its plugin turned off or removed, until the file changes.
- `/pattern/` is a regular expression (Python's, case-insensitive unless `(?-i)`; `\\/` for a
  slash), as a word or as the value of a text field.
- A mistake (an unclosed quote, an unknown field, text for a number, a bad pattern, `OR` at an
  end, …) is a Problem with its position; that part is searched as plain text, so the list still
  answers. Text like `12:30` (no field name before the colon) is plain text without a note.
"""

from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field as _field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

# ---- the fields ------------------------------------------------------------------------------

# Each field and what kind of value it takes:
#   text   matched inside the field's own text (a quoted value: whole words); patterns allowed
#   label  a label (project, user, tag): inside its name; quoted: that label and those under it
#   folder `in:`: a folder and the folders inside it (a full path)
#   id     the start of an id
#   date   a date, compared
#   number a number without a unit, compared
#   size   a file size with B / KB / MB / GB / TB, compared
#   state  `is:` / `has:` / `no:` words
#   meta   `meta.<key>:` one metadata entry: text, number (with its unit) or date
FIELDS: Dict[str, str] = {
    "name": "text", "title": "text", "description": "text", "folder": "text", "value": "text",
    "axis": "text", "unit": "text", "meta": "text", "comment": "text",
    "project": "label", "user": "label", "tag": "label",
    "in": "folder", "id": "id", "from": "id", "date": "date", "points": "number", "size": "size",
    "is": "state", "has": "state", "no": "state", "unreadable": "state",
}
ALIASES = {"desc": "description"}
# What each field searches, in a few words (the suggestions and the parse answer use them).
FIELD_HELP: Dict[str, str] = {
    "name": "file name", "title": "the file's title", "description": "the file's description",
    "folder": "the folder path (any part)", "in": "one folder and the folders inside it",
    "value": "value names and labels", "axis": "axis names and labels", "unit": "a value's or axis's unit",
    "meta": "metadata keys and values as text", "meta.": "one metadata entry (meta.<key>:)",
    "col.": "a Library column from a plugin (col.<plugin-id>.<column>:)",
    "project": "project label", "user": "user label", "tag": "tag label", "comment": "the comment label",
    "id": "the file's id (whole, its start or its end)", "from": "files made from that id", "date": "the file's date",
    "points": "the sweep's number of points", "size": "file size (KB, MB, GB)",
    "is": "starred, measuring, copy, conflict, unreadable, stopped, silent, unread",
    "unreadable": "why a file can't be read: left-open, cut-off, newer, nothing-measured, other",
    "has": "a label or part the file has",
    "no": "a label or part the file doesn't have",
}
IS_WORDS: Dict[str, str] = {
    "starred": "starred files", "measuring": "being measured (.lbd.writing)", "copy": "has copies",
    "conflict": "copies that differ", "unreadable": "can't be read", "damaged": "can't be read (as unreadable)",
    "stopped": "measurement stopped before finishing", "silent": "measured elsewhere, no sign lately",
    "unread": "details not read",
}
# `unreadable:` — the kinds of "can't be read" (the Library's index tells them, library.unreadable_kind)
UNREADABLE_WORDS: Dict[str, str] = {
    "left-open": "HDF5 still marks it open after a crash (Recover / Repair)",
    "cut-off": "the file ends early (copy it again)", "newer": "written by a newer LBD (update LBD)",
    "nothing-measured": "stopped before its first point", "other": "any other reason",
}
HAS_WORDS: Dict[str, str] = {
    "project": "a project", "user": "a user", "tag": "a tag", "comment": "a comment",
    "description": "a description", "view": "a saved Figure view", "labels": "any label or a star",
}
COMPARABLE = {"date", "number", "size", "meta"}
PATTERN_FIELDS = {"text", "label", "meta"}         # the kinds a /pattern/ may be the value of
MAX_DEPTH = 5
# File sizes as the Library shows them (1 KB = 1024 bytes).
SIZE_UNITS = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4}

_OPS = (">=", "<=", ">", "<")
_NUMBER = re.compile(r"^([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\W\d_][^\s]*|[µΩ%°Φ][^\s]*)?$")
_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(Z|z|[+-]\d{2}:?\d{2})?)?)?)?$")
_FIELD_NAME = re.compile(r"[A-Za-z_]+(?=:)")


# ---- the tree --------------------------------------------------------------------------------

@dataclass
class Term:
    """One term: a plain word or phrase (`field` None), or `field op values`.

    `values`: the values as written, unquoted (several for `tag:a,b`: any of them; two for a range
    `..`, `"*"` for an open end); `quoted`: whether each was in quotes (whole words); `regex`: the
    only value is a pattern. `key`: for `meta.<key>:`, the key's parts (["fridge", "T_mxc"]).
    `start`/`end`: where the term is in the text."""
    start: int
    end: int
    field: Optional[str] = None
    op: str = ":"
    values: List[str] = _field(default_factory=list)
    quoted: List[bool] = _field(default_factory=list)
    regex: bool = False
    key: Optional[List[str]] = None


@dataclass
class Not:
    item: "Node"
    start: int                 # where the `-` or `NOT` is


@dataclass
class And:
    items: List["Node"]
    brackets: bool = False     # written in brackets


@dataclass
class Or:
    items: List["Node"]
    brackets: bool = False
    span: Optional[Tuple[int, int]] = None   # in brackets: where they are, the brackets included


Node = Union[Term, Not, And, Or]


@dataclass
class Problem:
    """A mistake in the text, at start..end. `as_text`: that part is searched as plain text."""
    start: int
    end: int
    message: str
    as_text: bool = True


@dataclass
class Query:
    text: str
    tree: Optional[Node]       # None: an empty search (every file)
    problems: List[Problem]


# ---- values ----------------------------------------------------------------------------------

def parse_number(text: str) -> Optional[Tuple[float, str]]:
    """(number, unit as written) of `50mK`, `2.5 GHz`, `1e3`, `-30 dBm`; None when it isn't a
    number (an optional unit right after it)."""
    m = _NUMBER.match(text.strip())
    if not m:
        return None
    try:
        number = float(m.group(1))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number, m.group(2) or ""


def unit_base(unit: str) -> Tuple[int, str]:
    """(power of ten, base unit) of a unit with LBD's unit prefixes (lbd.plot.units): `mK` ->
    (-3, "K"), `GHz` -> (9, "Hz"), `dBm` -> (0, "dBm"). Only the units that take a prefix in LBD
    (AUTO_UNITS) are split; any other unit is its own base, so `dBm` never compares with `W`."""
    from lbd.plot.units import AUTO_UNITS, PREFIX_ALIASES, PREFIXES

    if unit in AUTO_UNITS or not unit:
        return 0, unit
    for size in (2, 1):                        # "da" first
        prefix, rest = unit[:size], unit[size:]
        prefix = PREFIX_ALIASES.get(prefix, prefix)
        if prefix in PREFIXES and prefix and rest in AUTO_UNITS:
            return PREFIXES[prefix], rest
    return 0, unit


def scaled(number: float, exponent: int) -> float:
    """number × 10^exponent, rounded as well as floats allow (50 mK -> 0.05 exactly as 0.05 K)."""
    return number * 10 ** exponent if exponent >= 0 else number / 10 ** -exponent


@dataclass
class DateValue:
    """A date or time from the search, as the stretch of time it means: [start, end).

    `day_start`/`day_end`: "YYYY", "YYYY-MM" or "YYYY-MM-DD" texts to compare with day texts (a
    date without a time); `time_start`/`time_end`: UTC timestamps (a date with a time: its zone,
    else this computer's)."""
    text: str
    day_start: Optional[str] = None
    day_end: Optional[str] = None
    time_start: Optional[float] = None
    time_end: Optional[float] = None


def parse_date(text: str) -> Optional[DateValue]:
    """The date `2026`, `2026-03`, `2026-03-14` or `2026-03-14T09:30[:00][zone]`, or None."""
    m = _DATE.match(text.strip())
    if not m:
        return None
    y, mo, d, hh, mm, ss, zone = m.groups()
    try:
        if hh is None:
            if mo is None:
                return DateValue(text, f"{y}", f"{int(y) + 1:04d}")
            if d is None:
                start = datetime(int(y), int(mo), 1)
                nxt = datetime(int(y) + (int(mo) == 12), int(mo) % 12 + 1, 1)
                return DateValue(text, start.strftime("%Y-%m"), nxt.strftime("%Y-%m"))
            day = datetime(int(y), int(mo), int(d))
            return DateValue(text, day.strftime("%Y-%m-%d"), (day + timedelta(days=1)).strftime("%Y-%m-%d"))
        when = datetime(int(y), int(mo), int(d), int(hh), int(mm), int(ss or 0))
        if zone:
            z = zone.upper().replace(":", "")
            offset = timedelta(0) if z == "Z" else (1 if z[0] == "+" else -1) * timedelta(hours=int(z[1:3]), minutes=int(z[3:5]))
            when = when.replace(tzinfo=timezone(offset))
        else:
            when = when.astimezone()               # this computer's time zone
        start = when.timestamp()
    except (ValueError, OverflowError, OSError):   # no such date or zone, or one the system can't work with (Windows: before 1970)
        return None
    return DateValue(text, time_start=start, time_end=start + (1 if ss is not None else 60))


def parse_size(text: str) -> Optional[float]:
    """Bytes of `100MB`, `2.5 GB`, `512` (bytes); None when it isn't a size."""
    n = parse_number(text)
    if n is None or n[1].lower() not in SIZE_UNITS and n[1]:
        return None
    return n[0] * SIZE_UNITS[n[1].lower() or "b"]


def size_step(text: str) -> Tuple[float, float]:
    """(bytes, step) of a size as written: `size:10MB` means 10 MB up to under 11 MB, `2.5GB`
    2.5 up to under 2.6 GB (the size as the Library shows it, to the digits written)."""
    n = parse_number(text)
    assert n is not None, text
    digits = text.strip()[:len(text.strip()) - len(n[1])].strip()
    decimals = len(digits.split(".", 1)[1]) if "." in digits and "e" not in digits.lower() else 0
    unit = SIZE_UNITS[n[1].lower() or "b"]
    return n[0] * unit, 10.0 ** -decimals * unit


def without(node: Optional[Node], leave_out) -> Optional[Node]:
    """The tree without its top-level parts (joined to the rest by AND, alone or after `-`, or an
    OR of them only) for which `leave_out(term)` is true: a filter box's counts leave out its own
    field."""
    def drop(n: Node) -> bool:
        t = n.item if isinstance(n, Not) else n
        return isinstance(t, Term) and bool(leave_out(t))

    def drop_or(n: Node) -> bool:
        # an OR of such terms only (`in:"A" OR in:"B"`, as a filter list writes several) goes too
        return isinstance(n, Or) and all(isinstance(i, Term) and leave_out(i) for i in n.items)

    if node is None or drop(node) or drop_or(node):
        return None
    if isinstance(node, And) and not node.brackets:
        kept = [i for i in node.items if not drop(i) and not drop_or(i)]
        return None if not kept else kept[0] if len(kept) == 1 else And(kept)
    return node


# ---- reading the text ------------------------------------------------------------------------

def parse(text: str) -> Query:
    """The search text as a tree, with its mistakes (Query)."""
    p = _Parser(text)
    return Query(text, p.parse(), sorted(p.problems, key=lambda pr: (pr.start, pr.end)))


def refused(text: str) -> Optional[str]:
    """Why the search text can't be a plugin's counting rule (plan 35 §18), or None: a mistake
    that makes part of it plain text (the Library still searches it, but not as written: an
    unknown field, an unclosed quote, a bad pattern). Notes that don't change what it finds (a
    number without a unit) aren't reasons. `lbd plugin check` asks it too."""
    if not text.strip():
        return "the search is empty"
    for p in parse(text).problems:
        if p.as_text:
            return f"{p.message} (at “{text[p.start:p.end]}”)"
    return None


def _suggest(name: str, choices) -> Optional[str]:
    close = difflib.get_close_matches(name.lower(), list(choices), n=1, cutoff=0.6)
    return close[0] if close else None


class _Parser:
    """Recursive descent over the text, keeping positions.

        query   := or
        or      := and ("OR" and)*
        and     := unary+                      (side by side, or with "AND")
        unary   := "-" unary | "NOT" unary | primary
        primary := "(" or ")" | term
    """

    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.depth = 0
        self.problems: List[Problem] = []
        self._open_quotes: set = set()        # quotes inside words already said to be unclosed

    # -- helpers

    def _ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def _end(self) -> bool:
        return self.i >= len(self.s)

    def _keyword(self, word: str) -> bool:
        """At the operator `word` (uppercase, standing alone)."""
        j = self.i + len(word)
        return self.s.startswith(word, self.i) and (j >= len(self.s) or self.s[j].isspace() or self.s[j] in "()")

    def _problem(self, start: int, end: int, message: str, as_text: bool = True) -> None:
        self.problems.append(Problem(start, end, message, as_text))

    def _as_text(self, start: int, end: int) -> Term:
        """That part of the text, searched as plain text (after a mistake)."""
        return Term(start, end, None, ":", [self.s[start:end]], [False])

    def _read_quoted(self, j: int) -> Tuple[str, int, bool]:
        """The quoted text starting at s[j] == '"': (text, index after it, closed)."""
        out, k = [], j + 1
        while k < len(self.s):
            c = self.s[k]
            if c == "\\" and k + 1 < len(self.s) and self.s[k + 1] in '"\\':
                out.append(self.s[k + 1])
                k += 2
                continue
            if c == '"':
                return "".join(out), k + 1, True
            out.append(c)
            k += 1
        return "".join(out), k, False

    def _read_pattern(self, j: int) -> Tuple[str, int, bool]:
        """The pattern starting at s[j] == '/': (pattern, index after it, closed). `\\/` is a
        slash inside it; other backslashes stay (`\\d`)."""
        out, k = [], j + 1
        while k < len(self.s):
            c = self.s[k]
            if c == "\\" and k + 1 < len(self.s):
                out.append("/" if self.s[k + 1] == "/" else c + self.s[k + 1])
                k += 2
                continue
            if c == "/":
                return "".join(out), k + 1, True
            out.append(c)
            k += 1
        return "".join(out), k, False

    def _read_bare(self, j: int, stop: str = "") -> int:
        """The end of a bare chunk from j: up to a space or ')' (and the characters in `stop`),
        quoted parts included. A quote inside the chunk that isn't closed is a plain character,
        said once (F-504: it used to take the rest of the search into the word, silently)."""
        k = j
        while k < len(self.s):
            c = self.s[k]
            if c.isspace() or c == ")" or c in stop:
                break
            if c == '"':
                _, end, closed = self._read_quoted(k)
                if closed:
                    k = end
                    continue
                self._open_quote(k)
            k += 1
        return k

    def _open_quote(self, at: int) -> None:
        """A quote at s[at] without its closing one, inside a word: read as a plain character."""
        if at in self._open_quotes:                 # a chunk may be read twice (after a mistake)
            return
        self._open_quotes.add(at)
        end = at + 1
        while end < len(self.s) and not self.s[end].isspace() and self.s[end] != ")":
            end += 1
        self._problem(at, end, "a quote isn't closed: it is read as a plain character", as_text=False)

    # -- the grammar

    def parse(self) -> Optional[Node]:
        items: List[Node] = []
        while True:
            node = self._or()
            if node is not None:
                items.append(node)
            self._ws()
            if self._end():
                break
            if self.s[self.i] == ")":                        # a ')' without its '('
                self._problem(self.i, self.i + 1, "a ')' without its '(': it is left out", as_text=False)
                self.i += 1
        if not items:
            return None
        return items[0] if len(items) == 1 else And(items)

    def _or(self) -> Optional[Node]:
        parts: List[Node] = []
        first = self._and()
        if first is not None:
            parts.append(first)
        while True:
            self._ws()
            if not self._keyword("OR"):
                break
            start = self.i
            self.i += 2
            self._ws()
            nxt = None if self._end() or self.s[self.i] == ")" else self._and()
            if not parts or nxt is None:                     # nothing on one side
                where = "start" if not parts else "end"
                self._problem(start, start + 2, f"OR at the {where} has nothing on that side")
                word = self._as_text(start, start + 2)
                if parts:
                    parts[-1] = _and_with(parts[-1], word)
                else:
                    parts.append(word if nxt is None else _and_with(word, nxt))
                if nxt is None:
                    break
                continue
            parts.append(nxt)
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else Or(parts)

    def _and(self) -> Optional[Node]:
        items: List[Node] = []
        while True:
            self._ws()
            if self._end() or self.s[self.i] == ")" or self._keyword("OR"):
                break
            if self._keyword("AND"):
                start = self.i
                self.i += 3
                self._ws()
                if not items or self._end() or self.s[self.i] == ")" or self._keyword("OR"):
                    where = "start" if not items else "end"
                    self._problem(start, start + 3, f"AND at the {where} has nothing on that side")
                    items.append(self._as_text(start, start + 3))
                continue
            node = self._unary()
            if node is not None:
                items.append(node)
        if not items:
            return None
        return items[0] if len(items) == 1 else And(items)

    def _unary(self) -> Optional[Node]:
        start = self.i
        c = self.s[self.i]
        if c == "-" and self.i + 1 < len(self.s) and not self.s[self.i + 1].isspace() and self.s[self.i + 1] != ")":
            self.i += 1
            inner = self._unary()
            return Not(inner, start) if inner is not None else None
        if self._keyword("NOT"):
            self.i += 3
            self._ws()
            if self._end() or self.s[self.i] == ")" or self._keyword("OR"):
                self._problem(start, start + 3, "NOT at the end has nothing after it")
                return self._as_text(start, start + 3)
            inner = self._unary()
            return Not(inner, start) if inner is not None else None
        return self._primary()

    def _primary(self) -> Optional[Node]:
        if self.s[self.i] != "(":
            return self._term()
        start = self.i
        self.i += 1
        self.depth += 1
        too_deep = self.depth > MAX_DEPTH
        if too_deep and self.depth == MAX_DEPTH + 1:
            self._problem(start, start + 1, f"more than {MAX_DEPTH} levels of brackets: these brackets are left out",
                          as_text=False)
        inner = self._or()
        self._ws()
        if self._end():
            self._problem(start, start + 1, "a bracket isn't closed: it is read as closed at the end", as_text=False)
        elif self.s[self.i] == ")":
            self.i += 1
        self.depth -= 1
        if inner is None:
            return None
        if too_deep:
            return inner
        if isinstance(inner, (And, Or)) and not inner.brackets:
            inner.brackets = True
            if isinstance(inner, Or):
                inner.span = (start, self.i)
            return inner
        return And([inner], brackets=True)

    def _term(self) -> Term:
        start, s = self.i, self.s
        if s[start] == '"':                                  # a phrase
            phrase, end, closed = self._read_quoted(start)
            self.i = end
            if not closed:
                self._problem(start, end, "a quote isn't closed: it is read as closed at the end")
            return Term(start, end, None, ":", [phrase], [True])
        if s[start] == "/":                                  # a pattern
            return self._pattern_term(start, None, None, start)
        # field:value, meta.<key>:value, or a plain word
        lead = _meta_key(s, start)
        if lead is not None:
            key, after = lead
            return self._value(start, "meta", key, after)
        lead = _column_key(s, start)                  # col.<plugin-id>.<column>: (plan 35 §18)
        if lead is not None and len(lead[0]) == 2:
            key, after = lead
            return self._value(start, "plugins", key, after)
        if lead is not None:                          # not two parts: said, searched as text
            end = self._read_bare(start)
            self.i = end
            self._problem(start, end, f"{COLUMN_PREFIX}<plugin-id>.<column>: names a plugin and one of its "
                                      f"Library columns (e.g. {COLUMN_PREFIX}lbd-demo.points:>100)")
            return self._as_text(start, end)
        m = _FIELD_NAME.match(s, start)
        if m:
            name = m.group(0).lower()
            name = ALIASES.get(name, name)
            after = m.end() + 1
            if name in FIELDS:
                return self._value(start, name, None, after)
            end = self._read_bare(start)
            value = s[after:end]
            if value and not value.startswith("//"):         # an unknown field (not a link)
                guess = _suggest(name, list(FIELDS) + list(ALIASES))
                hint = f" — did you mean {ALIASES.get(guess, guess)}:?" if guess else ""
                self._problem(start, end, f"no field '{m.group(0)}'{hint}")
            self.i = end
            return self._as_text(start, end)
        end = self._read_bare(start)
        self.i = end
        word = s[start:end]
        if not word:                                          # a lone character the grammar skips
            self.i = start + 1
            return self._as_text(start, start + 1)
        return Term(start, end, None, ":", [word], [False])

    def _pattern_term(self, start: int, name: Optional[str], key: Optional[List[str]], j: int) -> Term:
        """A /pattern/ at s[j], as a word (`name` None) or as the value of a field."""
        pattern, end, closed = self._read_pattern(j)
        if not closed:
            end = self._read_bare(start)
            self.i = end
            self._problem(start, end, "a pattern isn't closed (/…/; \\/ for a slash inside)")
            return self._as_text(start, end)
        self.i = end
        error = pattern_error(pattern)
        if error:
            self._problem(start, end, f"the pattern /{pattern}/ can't be used: {error}")
            return Term(start, end, None, ":", [pattern], [False])
        return Term(start, end, name, ":", [pattern], [False], regex=True, key=key)

    def _value(self, start: int, name: str, key: Optional[List[str]], j: int) -> Term:
        """The value of `name:` starting at s[j]."""
        s, kind = self.s, FIELDS[name] if key is None else "meta"
        label = _field_text(name, key)
        if j >= len(s) or s[j].isspace() or s[j] == ")":
            self.i = j
            self._problem(start, j, f"{label}: has no value")
            return self._as_text(start, j)
        if s[j] == "/" and kind != "folder":
            if kind in PATTERN_FIELDS:
                return self._pattern_term(start, name, key, j)
            end = self._read_bare(start)
            self.i = end
            self._problem(start, end, f"{label}: takes no pattern (/…/; patterns are for text fields)")
            return self._as_text(start, end)
        op = next((o for o in _OPS if s.startswith(o, j)), ":")
        if op != ":":
            j += len(op)
            if kind not in COMPARABLE:
                end = self._read_bare(start)
                self.i = end
                self._problem(start, end, f"{label}: can't be compared with {op} (only numbers, dates and sizes)")
                return self._as_text(start, end)
        values, quoted, end = self._values(j, single=kind == "folder" or op != ":")
        self.i = end
        term = Term(start, end, name, op, values, quoted, key=key)
        if op == ":" and len(values) == 1 and not quoted[0] and ".." in values[0] and kind in COMPARABLE:
            lo, hi = values[0].split("..", 1)
            term.op, term.values, term.quoted = "..", [lo or "*", hi or "*"], [False, False]
        if any(v == "" for v in term.values):
            self._problem(start, end, f"{label}: has an empty value")
            return self._as_text(start, end)
        problem = self._check(term, kind, label)
        if problem:
            self._problem(start, end, problem)
            return self._as_text(start, end)
        if kind == "meta" and name == "meta" and not any(term.quoted):     # (a plugin column: its declared unit)
            numbers = [n for n in term_numbers(term) if n is not None]
            if numbers and len(numbers) == len([v for v in term.values if v != "*"]) and not any(u for _, u in numbers):
                shown = term.values[0] if term.values[0] != "*" else term.values[-1]
                self._problem(start, end, f"{label}: {shown} has no unit: compared as plain numbers, "
                                          "whatever unit an entry has", as_text=False)
        return term

    def _values(self, j: int, single: bool) -> Tuple[List[str], List[bool], int]:
        """Comma-separated values from j (one value when `single`): (values, quoted, end)."""
        values: List[str] = []
        quoted: List[bool] = []
        k = j
        while True:
            if k < len(self.s) and self.s[k] == '"':
                v, k, closed = self._read_quoted(k)
                if not closed:
                    self._problem(j, k, "a quote isn't closed: it is read as closed at the end", as_text=False)
                values.append(v)
                quoted.append(True)
            else:
                end = self._read_bare(k, stop="" if single else ",")
                values.append(self.s[k:end])
                quoted.append(False)
                k = end
            if single or k >= len(self.s) or self.s[k] != ",":
                return values, quoted, k
            k += 1

    def _check(self, term: Term, kind: str, label: str) -> Optional[str]:
        """What is wrong with a field's values, or None."""
        vals = [v for v in term.values if not (term.op == ".." and v == "*")]
        if term.op == ".." and not vals:
            return None
        if kind == "number":
            for v in vals:
                n = parse_number(v)
                if n is None:
                    return f"{label}: takes a number (e.g. {label}:>1000), not '{v}'"
                if n[1]:
                    return f"{label}: takes a number without a unit, not '{v}'"
        elif kind == "size":
            for v in vals:
                if parse_size(v) is None:
                    return (f"{label}: takes a size with B, KB, MB, GB or TB (e.g. size:>100MB), not '{v}'")
        elif kind == "date":
            for v in vals:
                if parse_date(v) is None:
                    return (f"{label}: takes a date like 2026, 2026-03, 2026-03-14 or 2026-03-14T09:30, not '{v}'")
        elif kind == "state":
            words = _state_words(term.field)
            for v in vals:
                if v.lower() not in words:
                    guess = _suggest(v, words)
                    hint = f" — did you mean {guess}?" if guess else f" ({', '.join(words)})"
                    return f"no {label}: word '{v}'{hint}"
        elif kind == "meta" and term.op != ":":
            for v in vals:
                if parse_number(v) is None and parse_date(v) is None:
                    return (f"{label}: {term.op if term.op != '..' else 'a range'} needs a number or a date, "
                            f"not '{v}'")
            if term.op == ".." and len({parse_number(v) is None for v in vals}) > 1:
                return f"{label}: a range needs two numbers or two dates"
        return None


def _state_words(field: Optional[str]) -> Dict[str, str]:
    """The words an `is:`, `unreadable:`, `has:` or `no:` part takes."""
    return IS_WORDS if field == "is" else UNREADABLE_WORDS if field == "unreadable" else HAS_WORDS


def term_numbers(term: Term) -> List[Optional[Tuple[float, str]]]:
    """Each value of a term as (number, unit), None for an open end `*` or a value that isn't a
    number. In a range, a unit written on one side only is the other side's too (`10..20dBm`)."""
    out = [None if v == "*" else parse_number(v) for v in term.values]
    if term.op == ".." and all(n is not None for n in out):
        units = {u for _, u in out if u}
        if len(units) == 1:
            unit = units.pop()
            out = [(n, u or unit) for n, u in out]
    return out


def _and_with(a: Node, b: Node) -> Node:
    if isinstance(a, And) and not a.brackets:
        return And(a.items + [b])
    return And([a, b])


COLUMN_PREFIX = "col."          # col.<plugin-id>.<column>: a Library column from a plugin (plan 35 §18)
PLUGINS_PREFIX = "plugins."     # its spelling before (plan 30e, 3d), still read


def _column_key(s: str, start: int) -> Optional[Tuple[List[str], int]]:
    """`col.<plugin-id>.<column>:` (or `plugins.…`, as written before) at s[start], as `_meta_key`."""
    return _meta_key(s, start, COLUMN_PREFIX) or _meta_key(s, start, PLUGINS_PREFIX)


def _meta_key(s: str, start: int, prefix: str = "meta.") -> Optional[Tuple[List[str], int]]:
    """`meta.<key>:` at s[start]: (the key's parts, index after the ':'), else None. Parts are
    joined by '.'; a part in quotes may hold '.', ':', spaces and `\\"`. With `prefix`
    "plugins.": `plugins.<plugin-id>.<column>:` the same way."""
    if not s[start:start + len(prefix)].lower() == prefix:
        return None
    parts: List[str] = []
    k = start + len(prefix)
    while True:
        if k < len(s) and s[k] == '"':
            part, k, closed = _Parser(s)._read_quoted(k)
            if not closed:
                return None
        else:
            j = k
            while k < len(s) and s[k] not in '.:"' and not s[k].isspace() and s[k] not in "()":
                k += 1
            part = s[j:k]
        if not part:
            return None
        parts.append(part)
        if k < len(s) and s[k] == ".":
            k += 1
            continue
        if k < len(s) and s[k] == ":":
            return parts, k + 1
        return None


def pattern_error(pattern: str) -> Optional[str]:
    """Python's reason a pattern can't be used, or None."""
    try:
        compile_pattern(pattern)
    except re.error as e:
        return str(e)
    return None


def compile_pattern(pattern: str) -> "re.Pattern[str]":
    """A search pattern: case-insensitive unless it starts with `(?-i)`."""
    if pattern.startswith("(?-i)"):
        return re.compile(pattern[5:])
    return re.compile(pattern, re.IGNORECASE)


# ---- writing the tree back as text, and the parts for the page -------------------------------

def quote_key_part(part: str) -> str:
    """A part of a `meta.` key as written: quoted when it holds '.', ':', a space, '"' or brackets."""
    if part and not re.search(r'[.:"\s()\\]', part):
        return part
    return '"' + part.replace("\\", "\\\\").replace('"', '\\"') + '"'


def quote_value(value: str) -> str:
    """A value as written: quoted when it holds a space, ',', '"', brackets, or starts with '/',
    an operator or '-'."""
    if value and not re.search(r'[\s,"()\\]', value) and not value.startswith(("/", ">", "<", "-")) \
            and ".." not in value:
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _field_text(name: str, key: Optional[List[str]]) -> str:
    if key is None:
        return name
    return (COLUMN_PREFIX if name == "plugins" else "meta.") + ".".join(quote_key_part(p) for p in key)


def term_text(t: Term) -> str:
    """A term written back in the syntax (the same meaning, canonical spelling)."""
    if t.regex:
        body = "/" + t.values[0].replace("/", "\\/") + "/"
        return body if t.field is None else f"{_field_text(t.field, t.key)}:{body}"
    if t.field is None:
        v = t.values[0]
        if t.quoted[0]:
            return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
        return v
    head = _field_text(t.field, t.key) + ":"
    if t.op == "..":
        return head + f"{t.values[0]}..{t.values[1]}"
    if t.op != ":":
        return head + t.op + t.values[0]
    return head + ",".join('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' if q else quote_value(v)
                           for v, q in zip(t.values, t.quoted))


def to_text(node: Optional[Node]) -> str:
    """The tree written back as search text (parse(to_text(tree)) gives the same tree)."""
    if node is None:
        return ""
    if isinstance(node, Term):
        return term_text(node)
    if isinstance(node, Not):
        inner = to_text(node.item)
        return ("-" + inner) if not inner.startswith("-") else ("NOT " + inner)
    joiner = " OR " if isinstance(node, Or) else " "
    inner = joiner.join(_wrapped(i, node) for i in node.items)
    return f"({inner})" if node.brackets else inner


def _wrapped(child: Node, parent: Node) -> str:
    text = to_text(child)
    # an OR inside an AND without brackets of its own can't be written flat (AND binds first);
    # neither can a flat AND inside an AND (it would merge into it)
    if isinstance(child, (And, Or)) and not child.brackets and isinstance(parent, And):
        return f"({text})"
    return text


def _chip(t: Term, negated: bool) -> str:
    """The plain-words text of a part's chip: `tag: paper or draft`, `without user: alex`,
    `points > 1000`."""
    def shown(v: str, q: bool) -> str:
        return f'"{v}"' if q else v

    if t.field is None:
        text = f"/{t.values[0]}/" if t.regex else shown(t.values[0], t.quoted[0])
        return f"without {text}" if negated else text
    label = _field_text(t.field, t.key)
    if t.field in ("is", "has", "no"):
        words = " or ".join(v.lower() for v in t.values)
        if t.field == "is":
            return f"{'not ' if negated else ''}{words}"
        has = (t.field == "has") != negated
        return f"{'has' if has else 'no'} {words}"
    if t.field == "unreadable":
        text = "can't be read: " + " or ".join(v.lower() for v in t.values)
        return f"{'not ' if negated else ''}{text}"
    if t.regex:
        text = f"{label} matches /{t.values[0]}/"
    elif t.op == "..":
        lo, hi = t.values
        if lo == "*" and hi == "*":
            text = f"{label}: any"
        elif lo == "*":
            text = f"{label} ≤ {hi}"
        elif hi == "*":
            text = f"{label} ≥ {lo}"
        else:
            text = f"{label}: {lo} to {hi}"
    elif t.op != ":":
        text = f"{label} {t.op.replace('>=', '≥').replace('<=', '≤')} {t.values[0]}"
    else:
        text = f"{label}: " + " or ".join(shown(v, q) for v, q in zip(t.values, t.quoted))
    return f"without {text}" if negated else text


def parts(q: Query) -> List[Dict[str, Any]]:
    """Every term in text order, for the page (the API contract of `GET /api/library/parse`):
    text, start, end, field (None for a word; "meta.<key>" for one entry, with `key` its parts),
    op, values, negated, regex, top (joined to the rest by AND at the top level, so the left boxes
    may show it), chip; and `group` ({start, end}) for a term that is one side of an OR of plain
    terms joined to the rest by AND at the top level (`x (in:"A" OR in:"B")`): the OR's place, its
    brackets included, so a filter list can show and replace the whole OR as its several entries."""
    out: List[Dict[str, Any]] = []

    def walk(node: Node, top: bool, negated: bool, start: Optional[int],
             group: Optional[Dict[str, int]] = None) -> None:
        if isinstance(node, Term):
            s = node.start if start is None else start
            out.append({
                "text": q.text[s:node.end], "start": s, "end": node.end,
                "field": None if node.field is None else _field_text(node.field, node.key),
                **({"key": node.key} if node.key is not None else {}),
                "op": node.op, "values": list(node.values), "negated": negated, "regex": node.regex,
                "top": top, "chip": _chip(node, negated),
                **({"group": group} if group is not None else {}),
            })
        elif isinstance(node, Not):
            # `-term` is one part (its start is the '-'); `-(…)` makes what is inside not top
            if isinstance(node.item, Term):
                walk(node.item, top, not negated, node.start)
            else:
                walk(node.item, False, False, None)
        elif isinstance(node, And):
            for i in node.items:
                walk(i, top and not node.brackets, False, None)
        else:
            # an OR: its sides are not top; an OR of plain terms joined by AND at the top level is
            # one group (a filter list's several entries)
            group = None
            if top and all(isinstance(i, Term) for i in node.items):
                begin, end = node.span or (node.items[0].start, node.items[-1].end)
                group = {"start": begin, "end": end}
            for i in node.items:
                walk(i, False, False, None, group)

    if q.tree is not None:
        walk(q.tree, True, False, None)
    return sorted(out, key=lambda p: p["start"])


# A line pasted from a CSV's comments ("# id: 0192…"): it is searched as the id (library.py), so
# it is read as that one word, never as `#` and a field `id:` with nothing after it (F-1603).
ID_LINE = re.compile(r"^\s*#.*?\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b\s*$",
                     re.IGNORECASE)


def id_line(text: str) -> Optional[Tuple[str, int, int]]:
    """The id in a pasted id line, lower case, with its place in the text; None for other text."""
    m = ID_LINE.match(text)
    return (m.group(1).lower(), m.start(1), m.end(1)) if m else None


def answer(text: str) -> Dict[str, Any]:
    """`GET /api/library/parse`: {parts, problems} (see `parts`). A pasted id line is one part,
    the id (at its place in the line), with no problems."""
    pasted = id_line(text)
    if pasted:
        ident, start, end = pasted
        one = parts(parse(ident))
        for p in one:
            p.update(start=start, end=end, text=text[start:end])
        return {"parts": one, "problems": []}
    q = parse(text)
    return {"parts": parts(q),
            "problems": [{"start": p.start, "end": p.end, "message": p.message, "as_text": p.as_text}
                         for p in q.problems]}


# ---- suggestions while typing ------------------------------------------------------------------

@dataclass
class SuggestAt:
    """The part of the text at the cursor that suggestions replace (`start`..`end`), and what it
    is: a field name being typed (`field` None, `prefix` its letters), a value of `field` (`key`
    for meta.<key>:; `prefix` the value typed so far, `head` what stays before it: the field and
    the values before the last comma), or a meta key (`field` "meta.", `prefix` the key so far)."""
    start: int
    end: int
    field: Optional[str]
    prefix: str
    head: str = ""
    key: Optional[List[str]] = None


def suggest_at(text: str, at: int) -> SuggestAt:
    """What is being typed at the cursor `at` (search.py's rules, so the page needs none)."""
    at = max(0, min(at, len(text)))
    start = at
    in_quote = text[:at].count('"') % 2 == 1      # inside a quoted value: spaces belong to it
    while start > 0 and (in_quote or not text[start - 1].isspace()) and text[start - 1] != "(":
        start -= 1
        if text[start] == '"' and in_quote and (start == 0 or text[start - 1] != "\\"):
            in_quote = False
    end = at
    while end < len(text) and not text[end].isspace() and text[end] != ")":
        end += 1
    if text.startswith("-", start):
        start += 1
    word = text[start:end]
    meta = _meta_key(word, 0) if word.lower().startswith("meta.") else None
    if meta is not None:
        key, after = meta
        return _value_at(start, end, word, after, "meta", key)
    if word.lower().startswith("meta.") and ":" not in word:
        return SuggestAt(start + 5, end, "meta.", word[5:].strip('"'))
    if word.lower().startswith(COLUMN_PREFIX) and ":" not in word:     # a plugin's column (plan 35 §18)
        return SuggestAt(start, end, COLUMN_PREFIX, word[len(COLUMN_PREFIX):].strip('"'))
    m = _FIELD_NAME.match(word)
    if m:
        name = ALIASES.get(m.group(0).lower(), m.group(0).lower())
        if name in FIELDS:
            return _value_at(start, end, word, m.end() + 1, name, None)
    return SuggestAt(start, end, None, word)


def _value_at(start: int, end: int, word: str, after: int, field: str, key: Optional[List[str]]) -> SuggestAt:
    values = word[after:]
    cut = values.rfind(",") + 1 if field != "in" else 0
    head = word[:after + cut]
    prefix = values[cut:].lstrip("><=").strip('"')
    return SuggestAt(start, end, field, prefix, head, key)


# ---- today's LibraryQuery fields as text (stored state converts once) -----------------------

def filters_text(folder: Optional[str] = None, date: str = "", project: str = "", tags=(), users=(),
                 starred: bool = False, conflicts: bool = False, q: str = "") -> str:
    """The Library's separate filters (today's `LibraryQuery`) written as one search text with the
    same meaning: `in:"<folder>"`, `date:`, `project:"…"`, `tag:"a","b"` (any), `user:"…"`,
    `is:starred`, `is:conflict`, then the words typed. Labels are quoted: a quoted label means
    that label and those under it, as a tick in a box (unquoted, it would also find labels that
    only contain the text). The words were plain text then, all of them required: a word that
    is syntax now (`OR`, `-draft`, `name:x`, a quote, a bracket, a slash) is quoted, so it stays
    a word (F-510; the page's searchText.ts `filtersText` does the same)."""
    out = []
    if folder:
        out.append("in:" + _quoted(folder))
    if date:
        out.append("date:" + date)
    if project:
        out.append("project:" + _quoted(project))
    if tags:
        out.append("tag:" + ",".join(_quoted(t) for t in tags))
    if users:
        out.append("user:" + ",".join(_quoted(u) for u in users))
    if starred:
        out.append("is:starred")
    if conflicts:
        out.append("is:conflict")
    out += [_quoted(w) if _OLD_SYNTAX.search(w) else w for w in q.split()]
    return " ".join(out)


# a word of an old search that would be syntax now (an operator, a field, a quote, a bracket, a
# pattern's slash, a leading '-')
_OLD_SYNTAX = re.compile(r'^(OR|AND|NOT)$|[:"()\\/]|^-')


def _quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
