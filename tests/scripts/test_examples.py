"""The documentation examples (examples/python): each runs cleanly, and the docs pages match them."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import make_gallery  # noqa: E402

pytest.importorskip("matplotlib")


@pytest.mark.parametrize("name", make_gallery.ORDER)
def test_example_runs_cleanly(name, tmp_path):
    """Runs like a user would (in an empty folder), with every LBD warning as an error."""
    script = make_gallery.EXAMPLES / f"{name}.py"
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "LBD_CONFIG_DIR": str(tmp_path / "config"),
           "MPLBACKEND": "Agg"}
    r = subprocess.run([sys.executable, "-c", make_gallery.RUNNER, str(script)], cwd=tmp_path, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / f"{name}.png").is_file(), f"{name}.py must save {name}.png"


def test_docs_pages_match_the_examples():
    assert make_gallery.check(make_gallery.examples()) == [], \
        "the Examples pages are out of date: run `uv run python scripts/make_gallery.py`"


def test_every_example_has_a_complete_docstring():
    for e in make_gallery.examples():
        assert e.title and e.text and e.figure and e.code and e.tasks and e.uses and e.explanation.is_file()
        assert e.code_lines[0] > 1                       # the shown code starts after the docstring


NOTE_TITLE = '!!! info "Drawing from code is Python only"'


def test_every_page_a_reader_copies_drawing_code_from_says_it_is_python_only():
    """Plan 28, item 1: where a reader may start copying drawing code (each gallery page, the
    examples index, the Quick start's drawing step, Plotting from your code), a note at the top says
    that drawing from code is Python only and what to do from another language. The note names no
    other language: it holds for every language module, today's and later ones."""
    docs = ROOT / "docs"
    at_top = [e.doc_page() for e in make_gallery.examples()]
    at_top += [docs / "examples" / "index.md", docs / "python" / "plotting.md"]
    for page in at_top:                                   # before the first section
        text = page.read_text(encoding="utf-8")
        assert NOTE_TITLE in text, f"{page.relative_to(ROOT)} has no note that drawing from code is Python only"
        assert text.index(NOTE_TITLE) < text.index("\n## "), f"{page.relative_to(ROOT)}: the note isn't at the top"
    gallery = (docs / "examples" / "style-gallery.md").read_text(encoding="utf-8")
    code = gallery[gallery.index("## The code that draws them"):]
    assert code.split("\n", 2)[2].lstrip().startswith(NOTE_TITLE)
    quick = (docs / "getting-started" / "quickstart.md").read_text(encoding="utf-8")
    step = quick[quick.index("## 7. The same figure from Python"):]
    assert step.split("\n", 2)[2].lstrip().startswith(NOTE_TITLE)
    others = [name for lang, name in make_gallery.languages() if lang != "python"]
    assert others
    for note in (make_gallery.drawing_note(True), make_gallery.drawing_note(False), make_gallery.INDEX_NOTE):
        assert "from another language" in note.lower() and "LBD Viewer" in note
        assert not [n for n in others if n in note], note
