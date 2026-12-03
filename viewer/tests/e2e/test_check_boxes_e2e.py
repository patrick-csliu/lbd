"""Plan 19 (19.12): every check box and radio button keeps its size, whatever the length of the
text beside it (a long operation name squeezed its box to 9 px wide). A long text wraps instead."""

from pageui import open_settings, row
from test_explore_e2e import explore, frames, sweep  # noqa: F401 (sweep: the fixture)

MEASURE = """() => [...document.querySelectorAll('input[type=checkbox], input[type=radio]')]
  .filter(b => b.offsetParent && !b.closest('.switch, .segmented'))   // shown; not the drawn switches
  .map(b => { const r = b.getBoundingClientRect();
              return [r.width, r.height, (b.closest('label, .op-row') || b.parentElement).textContent.trim().slice(0, 40)]; })"""


def boxes_keep_their_size(page, where):
    found = page.evaluate(MEASURE)
    assert found, f"no check boxes on {where}"
    widths = {round(w, 1) for w, h, _ in found}
    squeezed = [(w, h, text) for w, h, text in found if w < 12.5 or h < 12.5 or abs(w - h) > 0.5]
    assert not squeezed, f"{where}: boxes not square or squeezed: {squeezed} (widths seen {sorted(widths)})"


def test_operation_boxes_keep_their_size_with_long_names(sweep, viewer, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    panel = explore(page)
    for s in panel.locator("details.fold-card").all():
        if not s.evaluate("d => d.open"):
            s.locator(":scope > summary .fold-title").click()
    for name in ("Subtract the mean", "Normalize"):
        panel.get_by_role("button", name="+ Add operation ▾").click()
        page.get_by_role("menuitem", name=name, exact=True).click()
        panel.locator(".op-row", has_text=name).first.wait_for()
    boxes_keep_their_size(page, "Explore with operations")


def test_dialog_boxes_keep_their_size(sweep, viewer, new_page):
    """A dialog's rule for its text box (width: 100%) made its radio buttons as wide as the dialog
    once they no longer shrank (found in the checks of 19.4): Save as CSV's choices."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    explore(page).get_by_role("button", name="Data", exact=True).first.click()
    page.get_by_role("menuitem", name="Save as CSV…").first.click()
    page.locator("dialog.export-dialog input[type=radio]").first.wait_for()
    boxes_keep_their_size(page, "Save as CSV")


def test_library_and_settings_boxes_keep_their_size(viewer, new_page):
    page = new_page("Library")
    page.locator(".library-row").first.wait_for(timeout=20_000)
    boxes_keep_their_size(page, "the Library")
    open_settings(page, "Library")
    boxes_keep_their_size(page, "Settings → Library")
