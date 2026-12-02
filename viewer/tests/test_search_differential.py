"""The search's rules written twice: as SQL (library.py) and here as a plain Python reference
matcher (a tree and one file's facts -> found?). Random search trees over the mock library must
give the same files both ways, so the SQL and the rules (docs/viewer/search.md) can't drift.

Every run is reproducible from its seed; a failure names the seed and the search text."""

import json
import random
import re
from pathlib import Path

import pytest

import mock_library
from lbd_viewer import library_labels, search
from lbd_viewer.library import ID_END_LENGTH, LibraryIndex, _ID_START, _WHOLE_ID, _around, _is_date, _text_time, meta_entries


# ---- the reference: one file's facts, and the rules on them ----------------------------------

COLUMNS = ["path", "name", "title", "description", "comment", "project", "users", "tags", "star", "copies",
           "conflict", "error", "read", "points", "size", "day", "sort_time", "id", "parent_id", "searchable",
           "label_text", "pieces", "view", "summary", "error_kind", "live"]


def facts(ix):
    """Every indexed file's facts, as the reference reads them."""
    with ix._lock:
        rows = ix._connect().execute(f"SELECT {', '.join(COLUMNS)} FROM files").fetchall()
    out = []
    for r in rows:
        f = dict(zip(COLUMNS, r))
        summary = json.loads(f["summary"]) if f["summary"] else None
        f["items"] = ([("axis", a["name"], a.get("label") or "", a.get("unit") or "") for a in summary["axes"]] +
                      [("value", v["name"], v.get("label") or "", v.get("unit") or "") for v in summary["values"]]
                      ) if summary else []
        f["meta"] = [_entry(*e) for e in meta_entries(summary.get("meta") or {})] if summary else []
        for k in ("comment", "project", "users", "tags", "title", "description", "id", "parent_id"):
            f[k] = f[k] or ""
        out.append(f)
    return out


def _entry(key, text, number, unit):
    exponent, base = search.unit_base(unit)
    return {"key": key, "text": text, "number": number, "unit": unit, "base": base,
            "scaled": None if number is None else search.scaled(number, exponent)}


def has(text, value):
    """Inside, ignoring case."""
    return value.lower() in text.lower()


def lines_match(pattern, text):
    rx = search.compile_pattern(pattern)
    return any(rx.search(line) for line in text.split("\n"))


def words(phrase, text):
    body = r"[ \t]+".join(re.escape(w) for w in phrase.split())
    return bool(re.search(r"(?<!\w)" + body + r"(?!\w)", text, re.IGNORECASE))


def text_match(text, value, quoted, regex):
    if regex:
        return lines_match(value, text)
    return has(text, value) and (not quoted or words(value, text))


def stem(name):
    """The name without .lbd / .lbd.writing (a name pattern is tried on both)."""
    low = name.lower()
    return name[:-12] if low.endswith(".lbd.writing") else name[:-4] if low.endswith(".lbd") else name


def all_lines(f):
    return ((f["pieces"] or f["name"]) + "\n" + f["project"] + f["users"] + f["tags"] + "\n" + f["comment"] + "\n"
            + stem(f["name"]))


def id_part(ident, v):
    """An id's start, or its end from ID_END_LENGTH characters on."""
    v = v.lower()
    return bool(ident) and (ident.startswith(v) or (len(v) >= ID_END_LENGTH and ident.endswith(v)))


def compare(x, op, numbers):
    if op == "..":
        lo, hi = numbers
        return (lo is None or x >= lo) and (hi is None or x <= hi)
    if op == ":":
        return any(x == n for n in numbers)
    return {">": x > numbers[0], ">=": x >= numbers[0], "<": x < numbers[0], "<=": x <= numbers[0]}[op]


def date_match(t, day, when):
    """A date term on a day text and a timestamp (None: not a date)."""
    def bound(v, edge, op):
        d = search.parse_date(v)
        if d.day_start is not None:
            if day is None:
                return False
            b = d.day_start if edge == "start" else d.day_end
            return day >= b if op == ">=" else day < b
        if when is None:
            return False
        b = d.time_start if edge == "start" else d.time_end
        return when >= b if op == ">=" else when < b

    if t.op == "..":
        lo, hi = t.values
        return (lo == "*" or bound(lo, "start", ">=")) and (hi == "*" or bound(hi, "end", "<"))
    if t.op == ":":
        return any(bound(v, "start", ">=") and bound(v, "end", "<") for v in t.values)
    edge, op = {">": ("end", ">="), ">=": ("start", ">="), "<": ("start", "<"), "<=": ("end", "<")}[t.op]
    return bound(t.values[0], edge, op)


def is_date_text(text):
    return bool(re.match(r"^\d{4}-\d{2}", text))


def trim(v, quoted):
    """A phrase without the spaces at its ends (unless it is only spaces)."""
    return (v.strip() or v) if quoted else v


def matches(node, f):
    if isinstance(node, search.Not):
        return not matches(node.item, f)
    if isinstance(node, search.And):
        return all(matches(i, f) for i in node.items)
    if isinstance(node, search.Or):
        return any(matches(i, f) for i in node.items)
    return any(one(node, f, trim(v, q), q) for v, q in zip(node.values, node.quoted)) if node.op == ":" or node.key \
        or node.field is None else one(node, f, None, False)


def one(t, f, v, q):
    field = t.field
    if field is None:
        if t.regex:
            return lines_match(v, all_lines(f))
        found = has(f["searchable"] + "\n" + f["label_text"], v)
        if q:
            return found and words(v, all_lines(f))
        w = v.lower()
        if _WHOLE_ID.fullmatch(w):
            return found or f["id"] == w or f["parent_id"] == w
        if _ID_START.fullmatch(w):
            return found or id_part(f["id"], w) or id_part(f["parent_id"], w)
        return found
    if t.key is not None:
        return meta_entry(t, f)
    if field == "name" and t.regex:
        return text_match(f["name"] + "\n" + stem(f["name"]), v, q, t.regex)
    if field in ("name", "title", "description", "comment"):
        return text_match(f[field], v, q, t.regex)
    if field == "folder":
        folder = f["path"][:len(f["path"]) - len(f["name"])].replace("\\", "/")
        return text_match(folder, v if t.regex else v.replace("\\", "/"), q, t.regex)
    if field in ("value", "axis"):
        return any(kind == field and (text_match(name, v, q, t.regex) or (label and text_match(label, v, q, t.regex)))
                   for kind, name, label, _ in f["items"])
    if field == "unit":
        return any(text_match(unit, v, q, t.regex) for *_, unit in f["items"])
    if field == "meta":
        return any(text_match(e["key"], v, q, t.regex) or text_match(e["text"], v, q, t.regex) for e in f["meta"])
    if field in ("project", "user", "tag"):
        column = f[{"project": "project", "user": "users", "tag": "tags"}[field]]
        if t.regex or not q:
            return text_match(column, v, False, t.regex)
        if field == "project":
            return column.lower() == v.lower() or column.lower().startswith((v + "/").lower())
        return ("\n" + v + "\n").lower() in column.lower() or ("\n" + v + "/").lower() in column.lower()
    if field == "in":
        prefix = str(Path(v).resolve()).rstrip("\\/") + "\\" if "\\" in str(Path(v).resolve()) else \
            str(Path(v).resolve()).rstrip("/") + "/"
        return f["path"].lower().startswith(prefix.lower())
    if field in ("id", "from"):
        return id_part(f["id" if field == "id" else "parent_id"], v)
    if field == "is":
        return {"starred": f["star"] == 1, "measuring": f["name"].lower().endswith(".lbd.writing"),
                "copy": f["copies"] > 0, "conflict": f["conflict"] == 1, "damaged": f["error"] is not None,
                "unreadable": f["error"] is not None, "stopped": f["live"] == "stopped", "silent": f["live"] == "silent",
                "unread": f["read"] == 0}[v.lower()]
    if field == "unreadable":
        known = ("left-open", "cut-off", "newer", "nothing-measured")
        return f["error"] is not None and ((f["error_kind"] or "") not in known if v.lower() == "other"
                                           else f["error_kind"] == v.lower())
    if field in ("has", "no"):
        h = {"project": f["project"] != "", "user": f["users"].replace("\n", "") != "",
             "tag": f["tags"].replace("\n", "") != "", "comment": f["comment"] != "",
             "description": f["description"] != "", "view": f["view"] == 1}
        h["labels"] = f["star"] == 1 or h["project"] or h["user"] or h["tag"] or h["comment"]
        return h[v.lower()] == (field == "has")
    if field == "points":
        return compare(f["points"], t.op, [None if n is None else n[0] for n in search.term_numbers(t)])
    if field == "size":
        if t.op == ":":
            return any((lambda lo, step: lo <= f["size"] < lo + step)(*search.size_step(x)) for x in t.values)
        return compare(f["size"], t.op, [None if x == "*" else search.parse_size(x) for x in t.values])
    if field == "date":
        return date_match(t, f["day"], f["sort_time"])
    raise AssertionError(field)


def meta_entry(t, f):
    key = ".".join(t.key).lower()
    entries = [e for e in f["meta"] if e["key"].lower() == key]
    if t.regex:
        return any(lines_match(t.values[0], e["text"]) for e in entries)
    numbers = search.term_numbers(t)
    for e in entries:
        if t.op != ":":
            ends = [v for v in t.values if v != "*"]
            if ends and all(_is_date(v) for v in ends):
                if date_match(t, e["text"] if is_date_text(e["text"]) else None, _text_time(e["text"])):
                    return True
                continue
            given = [n for n in numbers if n is not None]
            if not any(u for _, u in given):
                if e["number"] is not None and compare(e["number"], t.op, [None if n is None else n[0] for n in numbers]):
                    return True
                continue
            split = [None if n is None else search.unit_base(n[1]) for n in numbers]
            bases = {s[1] for s in split if s is not None}
            if len(bases) == 1 and e["base"] == next(iter(bases)) and e["scaled"] is not None and compare(
                    e["scaled"], t.op, [None if n is None else search.scaled(n[0], s[0]) for n, s in zip(numbers, split)]):
                return True
            continue
        for v, q, n in zip([trim(v, q) for v, q in zip(t.values, t.quoted)], t.quoted, numbers):
            if v == "*" and not q:                       # the file has this entry
                return True
            if q or (n is None and not _is_date(v)):
                if text_match(e["text"], v, q, False):
                    return True
            elif n is not None:
                number, unit = n
                if unit:
                    exponent, base = search.unit_base(unit)
                    lo, hi = _around(search.scaled(number, exponent))
                    if e["base"] == base and e["scaled"] is not None and lo <= e["scaled"] <= hi:
                        return True
                else:
                    lo, hi = _around(number)
                    if e["number"] is not None and lo <= e["number"] <= hi:
                        return True
                if e["number"] is None and has(e["text"], v):
                    return True
            else:
                single = search.Term(t.start, t.end, "meta", ":", [v], [False], key=t.key)
                if date_match(single, e["text"] if is_date_text(e["text"]) else None, _text_time(e["text"])) \
                        or has(e["text"], v):
                    return True
    return False


# ---- random searches over the mock library ---------------------------------------------------

@pytest.fixture(scope="module")
def mock(tmp_path_factory):
    folder = tmp_path_factory.mktemp("diff")
    mock_library.write_library(folder, 150)
    ix = LibraryIndex(folder / "db", lambda: [str(folder / "Lab data"), str(folder / "Shared")], lambda: True)
    ix.scan()
    rows = ix.list(limit=1000)["rows"]
    rng = random.Random(5)
    for tags in (["paper"], ["paper/figure 2"], ["draft", "to check"], ["newspaper"]):
        library_labels.set_labels(ix, [r["path"] for r in rng.sample(rows, 12)], {"add_tags": tags})
    library_labels.set_labels(ix, [r["path"] for r in rng.sample(rows, 15)], {"star": True, "add_users": ["Alice"]})
    library_labels.set_labels(ix, [r["path"] for r in rng.sample(rows, 10)], {"project": "Qubit A/fit", "comment": "check"})
    ix.scan()
    yield ix, folder, facts(ix)
    ix.close()


WORDS = ["rabi", "resonator", "sweep", "re-cooling", "fridge", "punch", "zzz", "Alice", "0.2", "T1", "k"]
PHRASES = ["flux bias", "Rabi amplitude", "new amplifier", "cool-down monitor", "of the"]
TEXT_FIELDS = {"name": ["rabi", "log", "sweep 1", ".lbd", "T1 "], "title": ["Resonator", "spectroscopy", "fit only"],
               "description": ["oscillation", "re-cooling", "yesterday"], "folder": ["2025", "Qubit", "lab data/2026"],
               "value": ["S21", "I", "population", "T_mxc", "p"], "axis": ["power", "freq", "delay", "Time"],
               "unit": ["Hz", "V", "dBm", "Φ0", "mbar"], "meta": ["vna", "operator", "Bob", "averages"],
               "comment": ["check", "nothing"]}
LABELS = {"tag": ["paper", "draft", "to check", "pap", "paper/figure 2", "news"], "user": ["Alice", "ali", "Bob"],
          "project": ["Qubit A", "Qubit A/fit", "qubit", "fit"]}
PATTERNS = {None: ["^rabi", r"\d{2}$", "sweep [0-9]+", "(?-i)^Rabi", "^(T1|Fridge) "],
            "name": [r"^T1 \d+\.lbd$", r"log \d+", r"_\d", r"\d$", r"^rabi.*1$"], "value": ["^[IQ]$", "^S"], "meta": ["^A1", "Bob|Alice"]}
META = [(["fridge", "T_mK"], ["10", "12", "15", "<12", ">=12", "10..12", "11..*", "<0.012K", "12mK", "<=15mK", "x",
                              "*", "x,*", "*..*"]),
        (["vna", "power_dBm"], ["-30", "<-20", "-30dBm", ">-40dBm"]), (["operator"], ["Bob", "ali", '"Alice"', "/^B/", "*"]),
        (["vna", "averages"], ["4", ">3", "1..4"]), (["project_hint"], ["Fridge", "Qubit"])]


def random_term(rng):
    kind = rng.choice(["word", "phrase", "pattern", "text", "label", "state", "date", "points", "size", "meta", "id"])
    if kind == "word":
        return rng.choice(WORDS)
    if kind == "phrase":
        return '"' + rng.choice(PHRASES) + '"'
    if kind == "pattern":
        field = rng.choice(list(PATTERNS))
        body = "/" + rng.choice(PATTERNS[field]) + "/"
        return body if field is None else f"{field}:{body}"
    if kind == "text":
        field = rng.choice(list(TEXT_FIELDS))
        values = rng.sample(TEXT_FIELDS[field], rng.randint(1, 2))
        return f"{field}:" + ",".join(search.quote_value(v) if rng.random() < 0.7 else f'"{v}"' for v in values)
    if kind == "label":
        field = rng.choice(list(LABELS))
        values = rng.sample(LABELS[field], rng.randint(1, 2))
        return f"{field}:" + ",".join(f'"{v}"' if rng.random() < 0.5 or " " in v else v for v in values)
    if kind == "state":
        field = rng.choice(["is", "has", "no", "unreadable"])
        return f"{field}:" + rng.choice(list(search._state_words(field)))
    if kind == "date":
        return "date:" + rng.choice(["2025", "2026-03", "2025-06-02", ">=2026-01-15", "<2025", "2025-01..2025-06",
                                     "2026..*", ">2026-03-14T23:00:00+08:00", "<=2025-12"])
    if kind == "points":
        return "points:" + rng.choice(["21", ">50", "<=16", "10..60", "*..12", "55"])
    if kind == "size":
        return "size:" + rng.choice([">10KB", "<1MB", "0..20KB", ">=1GB"])
    if kind == "id":
        return rng.choice(["id:0", "from:01", "id:zz"])
    key, values = rng.choice(META)
    return "meta." + ".".join(search.quote_key_part(k) for k in key) + ":" + rng.choice(values)


def random_text(rng, depth=0):
    if depth >= 2 or rng.random() < 0.5:
        t = random_term(rng)
        return ("-" + t) if rng.random() < 0.25 else t
    parts = [random_text(rng, depth + 1) for _ in range(rng.randint(2, 3))]
    joined = (" OR " if rng.random() < 0.5 else " ").join(parts)
    return f"({joined})" if depth or rng.random() < 0.3 else joined


@pytest.mark.parametrize("seed", range(8))
def test_sql_and_the_reference_find_the_same_files(mock, seed):
    ix, folder, every = mock
    rng = random.Random(seed)
    for _ in range(60):
        text = random_text(rng)
        q = search.parse(text)
        assert not [p for p in q.problems if p.as_text], (seed, text, q.problems)
        want = {f["path"] for f in every if q.tree is None or matches(q.tree, f)}
        got = {r["path"] for r in ix.list(q=text, limit=1000)["rows"]}
        assert got == want, f"seed {seed}: {text!r}: only SQL {sorted(got - want)[:3]}, only reference {sorted(want - got)[:3]}"


def test_the_random_searches_find_something(mock):
    """The vocabulary fits the mock library: most terms alone find some files and not all."""
    ix, folder, every = mock
    rng = random.Random(1)
    some = 0
    for _ in range(100):
        n = ix.list(q=random_term(rng), limit=1)["total"]
        some += 0 < n < len(every)
    assert some > 60
