"""An export that was saved, with notes about it, says so with notes, not red errors (plan 26,
F-1213: red made a user think the export had failed)."""

from playwright.sync_api import expect

from lbd_viewer import server
from pageui import section
from test_figure_view_e2e import open_figure
from test_histogram_e2e import rendered


def test_export_notes_are_warnings_not_errors(viewer, new_page, monkeypatch, tmp_path):
    out = tmp_path / "ramp.png"
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: str(out))
    page, fig, _, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("A title far too long for a figure of this width " * 3), title.press("Enter")))
    fig.get_by_role("button", name="PNG", exact=True).click()
    expect(page.locator(".toast", has_text="Saved")).to_be_visible()
    assert out.is_file()
    expect(page.locator(".toast.warning")).not_to_have_count(0)
    expect(page.locator(".toast.error")).to_have_count(0)
