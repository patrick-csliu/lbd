"""A cut-short cell shows its whole text on hover (plan 32, item 8), in a real browser: every column
of the Library's list has a tooltip with its whole text (more where there is more: a size's bytes,
a sweep's axes); the name's has the title and the file name, each on its line, and the folder; the
Pictures cards and the Files sidebar say the same (one helper, cellTip)."""

from pathlib import Path

from mock_library import SPECIAL
from playwright.sync_api import Page, expect
from test_files_sidebar_e2e import put_library, sidebar
from test_library_e2e import every_file, lib_row, shows

EVERY_COLUMN = ["name", "date", "sweep", "values", "folder", "size", "file", "modified", "star", "project",
                "users", "tags", "comment", "copies"]


def late_lines(viewer) -> list:
    """The name's tooltip of the mock's late resonator file: title, file name, folder."""
    path = Path(viewer.path(SPECIAL["midnight"]))
    return ["Late resonator sweep", "late resonator.lbd", str(path.parent)]


def tip(locator) -> str:
    return locator.get_attribute("title") or ""


def test_every_cell_has_its_whole_text_as_its_tooltip(viewer, library_files, new_page):
    put_library(viewer, columns=EVERY_COLUMN)
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    page.get_by_label("Search the files").fill("late resonator")
    row = lib_row(page, "Late resonator sweep").first
    expect(row).to_be_visible()
    for c in EVERY_COLUMN:
        cell = row.locator(f".cell-{c}")
        text = cell.inner_text().strip()
        if not text:
            continue
        assert tip(cell), f"the {c} cell has no tooltip"
        if c not in ("project", "users", "tags", "date"):           # (label chips are shortened; the date: its other form)
            whole = text.removeprefix("★ ").split(" · ")[0]           # (the name's marks have tooltips of their own)
            assert whole.replace("\\", "/") in tip(cell).replace("\\", "/"), (c, text, tip(cell))   # (the folder: its whole path)
    assert tip(row.locator(".cell-name")).split("\n") == late_lines(viewer)
    assert tip(row.locator(".cell-sweep")) == "5×11 (power × freq)"
    assert tip(row.locator(".cell-size")).endswith(" bytes)")
    assert tip(row.locator(".cell-folder")) == late_lines(viewer)[2]
    # a file without a title: its name and folder
    page.get_by_label("Search the files").fill("untitled")
    untitled = lib_row(page, "untitled.lbd").first
    expect(untitled).to_be_visible()
    assert tip(untitled.locator(".cell-name")).split("\n") == ["untitled.lbd", str(Path(viewer.path(SPECIAL["untitled"])).parent)]

    # the Pictures cards: the same tooltips
    page.get_by_label("Search the files").fill("late resonator")
    page.get_by_role("button", name="Pictures", exact=True).click()
    card = page.locator(".library-card", has_text="Late resonator sweep").first
    expect(card).to_be_visible()
    assert tip(card.locator(".card-name")).split("\n") == late_lines(viewer)
    assert tip(card.locator(".card-field").first)                   # the date's
    page.get_by_role("button", name="List", exact=True).click()


def test_the_files_sidebar_says_the_same(viewer, library_files, new_page):
    put_library(viewer, sidebar_layout="columns", sidebar_main="title", sidebar_fields=["date", "sweep", "size"])
    page: Page = new_page("Explore")
    sidebar(page).get_by_label("Files listed").select_option("library")
    sidebar(page).get_by_label("Search in these files").fill("late resonator")
    row = sidebar(page).locator(".files-row", has_text="Late resonator sweep").first
    expect(row).to_be_visible(timeout=20_000)
    assert tip(row).split("\n")[:3] == late_lines(viewer)           # the name's lines first, then the sweep …
    assert "Sweep: 5×11 (power × freq)" in tip(row).split("\n")
    cells = row.locator(".files-colcell")
    tips = [tip(cells.nth(i)) for i in range(cells.count())]
    assert "5×11 (power × freq)" in tips
    assert any(t.endswith(" bytes)") for t in tips)
