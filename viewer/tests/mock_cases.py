"""The special files of the mock data, one row each (plan 27): what a file tests and what LBD should
do with it. Every writer of special files (mock_broken, mock_broken_live, mock_looks, mock_styles)
returns its rows; make_mock_data.py gathers them, mock_index.py writes MOCK-INDEX.md from them, and
test_mock_data.py checks each file against its row, so a case's words and its check are one.

A readable file also carries its row inside it (`stamp`): its title starts with the case, its
description says what it tests and what to expect, and a metadata group `mock` holds the same, with
`mock.style` describing its look where it has one. A file LBD refuses can't hold words of its own:
its name says the case in words, and its folder's README.txt the rest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

# What LBD should do with the file: read it (and draw it), warn and read, refuse to read it, offer
# Repair (a file marked "open for writing"), or offer Recover (a .writing that stopped).
EXPECTS = ("read", "warn", "refuse", "repair", "recover")
# What kind of special file it is: the folder groups of plan 27.
KINDS = ("library", "format", "saved-view", "while-measuring", "limits", "look", "style")

StyleText = Union[str, List[str]]


@dataclass
class MockCase:
    path: Path                     # the file (absolute)
    case: str                      # its id: a broken.py case, an oracle file id, "S5", "look-bars-1" …
    words: str                     # the case in words, as its name and title say it
    tests: str                     # what it tests, one sentence
    expect: str                    # one of EXPECTS
    kind: str                      # one of KINDS
    message: List[str] = field(default_factory=list)   # words a refusal or warning must hold
    # the look (plan 27 §3c): name, base, own, set_with, settings: what the style is and how it is set
    style: Optional[Dict[str, StyleText]] = None
    view: Optional[str] = None     # the saved view in words: plot type, annotations, ticks, limits …

    def __post_init__(self) -> None:
        if self.expect not in EXPECTS:
            raise ValueError(f"{self.case}: expect must be one of {EXPECTS}, not {self.expect!r}")
        if self.kind not in KINDS:
            raise ValueError(f"{self.case}: kind must be one of {KINDS}, not {self.kind!r}")
        self.path = Path(self.path)

    def description(self) -> str:
        text = f"{self.tests} Expect: {self.expect}"
        if self.message:
            text += " (" + "; ".join(f'"{m}"' for m in self.message) + ")"
        return text + "."

    def meta(self) -> Dict[str, object]:
        """The `mock` metadata group (plan 27 §3c)."""
        out: Dict[str, object] = {"case": self.case, "tests": self.tests, "expect": self.expect, "kind": self.kind}
        if self.message:
            out["message"] = list(self.message)
        if self.style:
            out["style"] = dict(self.style)
        if self.view:
            out["view"] = self.view
        return out


def stamp(c: MockCase) -> None:
    """Write the row into a readable file: the title starts with the case, the description says
    what it tests and what to expect, and metadata `mock` holds the row. The data, its saved view
    and its style are kept as they are."""
    import lbd

    d = lbd.load(c.path)
    title = d.title or c.path.stem
    if not title.startswith(f"{c.case} · "):
        d.title = f"{c.case} · {c.words}" if title == c.path.stem else f"{c.case} · {title}"
    d.description = c.description()
    meta = dict(d.meta)
    meta["mock"] = c.meta()
    d.meta = meta
    d.save(c.path)                     # the file it was loaded from: replaced in place
