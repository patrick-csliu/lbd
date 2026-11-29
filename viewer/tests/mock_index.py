"""MOCK-INDEX.md at the top of the mock data (plan 27 §3c): every special file with its path, case,
what it tests and what LBD should do, from the rows the writers return (mock_cases.MockCase).

One table per kind of special file, so the page stays readable with a few hundred rows. A file with
a look also gets its style and saved view in one short line.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

from mock_cases import KINDS, MockCase

NAME = "MOCK-INDEX.md"

# Each kind's heading and what its files are, in the order of mock_cases.KINDS.
GROUPS: Dict[str, tuple] = {
    "library": ("Library", "special cases of the mock Library (`Lab library/`)."),
    "format": ("Broken files: format", "files broken one way at a time (`Broken/format/`)."),
    "saved-view": ("Broken files: saved views", "saved views with every key, including ones that draw "
                                                "loudly (`Broken/saved-views/`)."),
    "while-measuring": ("Broken files: while measuring", "what a stopped, killed or interrupted writer leaves "
                                                         "(`Broken/while-measuring/`)."),
    "limits": ("Broken files: limits", "files at the edge of what the format allows (`Broken/limits/`)."),
    "look": ("Looks", "saved views, styles and annotations on files of `Lab library/` and `Panels/`."),
    "style": ("Style combinations", "every combination of a saved view's `style_name`, `style_base` and "
                                    "`style` (S1–S18), with the presets in `_config/`."),
}
assert set(GROUPS) == set(KINDS), "every kind of special file needs a group in MOCK-INDEX.md"

# What LBD should do, in words
DOES = {"read": "read and draw it", "warn": "warn, then read and draw it", "refuse": "refuse it",
        "repair": "offer Repair", "recover": "offer Recover"}


def write(folder: Path, cases: List[MockCase]) -> Path:
    """Write MOCK-INDEX.md into `folder` from `cases`; its path. A row whose file isn't in `folder`,
    or two rows for one file, is a mistake of a writer: said, nothing is written."""
    folder = Path(folder)
    problems = _problems(folder, cases)
    if problems:
        raise ValueError(f"{NAME} can't be written: " + "; ".join(problems))
    path = folder / NAME
    path.write_text(text(folder, cases), encoding="utf-8")
    return path


def text(folder: Path, cases: List[MockCase]) -> str:
    """The page's Markdown."""
    by_kind = {k: [c for c in cases if c.kind == k] for k in KINDS}
    lines = ["# Mock data: the special files", "",
             f"{len(cases)} special files, each with what it tests and what LBD should do with it. "
             "A file LBD can read says the same in its title, its description and its metadata group "
             "`mock` (search the Library for `meta.mock.case:S5`, or `meta.mock.expect:warn`). A file LBD "
             "refuses is named by its case in words, and its folder's `README.txt` lists it.", ""]
    if not cases:
        lines += ["No special files were written (with `--healthy`, the broken ones are left out).", ""]
    lines += [f"- [{GROUPS[k][0]}](#{_anchor(GROUPS[k][0])}): {len(rows)}" for k, rows in by_kind.items() if rows]
    for kind, rows in by_kind.items():
        if not rows:
            continue
        title, about = GROUPS[kind]
        looks = any(c.style or c.view for c in rows)
        lines += ["", f"## {title}", "", f"{len(rows)} files: {about}", ""]
        head = ["File", "Case", "What it tests", "What LBD should do"] + (["Look"] if looks else [])
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for c in rows:
            cells = [f"`{_relative(folder, c.path)}`", c.case, c.tests, _does(c)] + ([_look(c)] if looks else [])
            lines.append("| " + " | ".join(_cell(x) for x in cells) + " |")
    return "\n".join(lines) + "\n"


def _does(c: MockCase) -> str:
    """What LBD should do, with the words its message must hold."""
    words = ", ".join(f'"{m}"' for m in c.message)
    if not words:
        return DOES[c.expect]
    if c.expect == "warn":
        return f"warn ({words}), then read and draw it"
    if c.expect == "read":            # words of what the file shows another way, or of a change to it
        return f"{DOES[c.expect]}; the words: {words}"
    return f"{DOES[c.expect]}, saying {words}"


def _look(c: MockCase) -> str:
    """The style and saved view in one short line: name · base · own changes · set with · view."""
    parts = []
    s = c.style or {}
    for key, what in (("name", "name"), ("base", "base"), ("own", "own"), ("set_with", "set with")):
        value = s.get(key)
        if value:
            parts.append(f"{what}: {', '.join(value) if isinstance(value, list) else value}")
    if c.view:
        parts.append(f"view: {c.view}")
    return " · ".join(parts)


def _relative(folder: Path, path: Path) -> str:
    return Path(os.path.relpath(path, folder)).as_posix()


def _cell(text: str) -> str:
    """A table cell: one line, with its pipes escaped."""
    return " ".join(str(text).split()).replace("|", "\\|")


def _anchor(title: str) -> str:
    """The heading's anchor as Markdown viewers make it (lower case, spaces as hyphens)."""
    return "".join(ch for ch in title.lower().replace(" ", "-") if ch.isalnum() or ch == "-")


def _problems(folder: Path, cases: List[MockCase]) -> List[str]:
    out, seen = [], {}
    top = folder.resolve()
    for c in cases:
        p = c.path.resolve()
        if top not in p.parents:
            out.append(f"{c.case}: {c.path} is outside {folder}")
        elif not p.exists():
            out.append(f"{c.case}: {_relative(folder, c.path)} doesn't exist")
        key = os.path.normcase(str(p))
        if key in seen:
            out.append(f"{_relative(folder, c.path)} has two rows ({seen[key]} and {c.case})")
        seen[key] = c.case
    return out
