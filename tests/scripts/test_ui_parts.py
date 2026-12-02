"""One job, one component (plan 29, item 10): the viewer's shared parts live in
`viewer/web/src/ui/` (see docs/developers/ui-parts.md), and no page makes its own copy.

Two checks over the web UI's source:
- a shared part's name (Fold, Section, PathLine, shortDate, …) is not defined again outside `ui/`;
- no button's text is a lone "?" (a lost × once looked like a help link: plan 29, item 9b; help
  links are <a>, `help.tsx`).

`KNOWN` lists the places that still do (while plan 29 is being built). It must equal what is
found: fixing one means taking it out of the list, so the list only shrinks, and it is empty when
plan 29 is done.
"""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "viewer" / "web" / "src"

# The parts in ui/ (and the per-page copies they replace: Section, useSections, shortDate).
SHARED = (
    "Fold", "FoldMark", "FoldCount", "useFolds", "Section", "useSections", "PathLine", "FileHead",
    "FilterBox", "RemoveButton", "CloseButton", "GrowingText", "useFitToText", "Warning", "Problem",
    "Note", "shortDate",
)

KNOWN = {
    ("ExploreTab.tsx", "def Section"), ("ExploreTab.tsx", "def useSections"),
    ("FigureControls.tsx", "def Section"), ("FigureControls.tsx", "def useSections"),
    ("FilesSidebar.tsx", "def shortDate"), ("LibraryPage.tsx", "def shortDate"),
    ("StyleForm.tsx", "? button"),
}


def _found() -> set:
    defined = re.compile(r"\bfunction (" + "|".join(SHARED) + r")\b")
    question = re.compile(r"(?:>|\n)[ \t]*\?[ \t]*\n[ \t]*</button>")
    out = set()
    for f in SRC.rglob("*.ts*"):
        rel = f.relative_to(SRC).as_posix()
        if rel.startswith("ui/"):
            continue
        text = f.read_text(encoding="utf-8")
        out |= {(rel, f"def {m.group(1)}") for m in defined.finditer(text)}
        if question.search(text):
            out.add((rel, "? button"))
    return out


def test_shared_parts_are_not_copied_and_no_button_says_only_a_question_mark():
    found = _found()
    new = sorted(found - KNOWN)
    fixed = sorted(KNOWN - found)
    assert not new, f"use the shared part in viewer/web/src/ui/ (docs/developers/ui-parts.md) instead of: {new}"
    assert not fixed, f"fixed, so take them out of KNOWN in {Path(__file__).name}: {fixed}"
