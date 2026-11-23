"""Facts the docs state that the code decides (plan 23, lane H: findings F-300 … F-315).

Each test reads the number or name from the code and checks that the docs say the same, so a
change on one side shows up here. Plan 24's permanent docs check (scripts/check_docs.py) takes
these over.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"


def _docs():
    return {p: p.read_text(encoding="utf-8") for p in DOCS.rglob("*.md")}


def _code(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def test_version_examples_name_the_current_format():
    """F-300: `version()` examples show the format version the modules write, not an old one."""
    current = re.search(r'FORMAT_VERSION = "([\d.]+)"', _code("languages/python/src/lbd/io.py")).group(1)
    for page, text in _docs().items():
        for m in re.finditer(r'lbd_version\s*=\s*"([\d.]+)"', text):
            assert m.group(1) == current, f"{page.name}: lbd_version {m.group(1)}, the modules write {current}"
    assert "format version (`1.0`)" not in (DOCS / "getting-started/install.md").read_text(encoding="utf-8")


def test_style_file_example_has_the_current_style_version():
    """F-306: the style file example shows the `lbd_style` number LBD writes."""
    current = re.search(r"STYLE_VERSION = (\d+)", _code("languages/python/src/lbd/plot/style.py")).group(1)
    for page, text in _docs().items():
        for m in re.finditer(r'"lbd_style":\s*(\d+)', text):
            assert m.group(1) == current, f"{page.name}: lbd_style {m.group(1)}, LBD writes {current}"


def test_no_page_says_labels_leave_data_files_alone():
    """F-303: since plan 17 a label edit is written into the data file too (label_writer.py)."""
    assert "WRITE_AFTER" in _code("viewer/src/lbd_viewer/label_writer.py")
    wrong = re.compile(r"never writes into data files|data files are never changed for a label", re.I)
    for page, text in _docs().items():
        assert not wrong.search(text), f"{page.name} says labels never change data files"


def test_menu_choices_named_in_the_docs_exist():
    """F-301, F-315: menu entries the docs name, checked against the UI's text."""
    ui = "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "viewer/web/src").glob("*.tsx"))
    assert "(one curve)" in ui
    docs = "\n".join(_docs().values())
    assert "single curve)" not in docs, "the UI says (one curve)"
    assert "Filters → + Add folder" not in docs, "the Library's left side has Folders, Dates and Labels"
    assert re.search(r"Folders\s*<TypedFilters", ui) and "+ Add folder" in ui
