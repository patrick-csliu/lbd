"""Save view while the page goes on (plan 26): a change made while the save is still writing is kept
(F-1400); a preset deleted or renamed in another page (F-2000)."""

import time

from playwright.sync_api import expect

import lbd
from pageui import section, toast
from test_figure_view_e2e import open_figure, view_line
from test_histogram_e2e import rendered


def slow_saves(monkeypatch, seconds=1.5):
    """Every Save view takes `seconds` longer in the viewer (a large file, a slow drive)."""
    from lbd_viewer import server

    edit = server.files.edit_data_file

    def slowly(*a, **k):
        time.sleep(seconds)
        return edit(*a, **k)
    monkeypatch.setattr(server.files, "edit_data_file", slowly)


def test_a_change_made_while_saving_is_kept(viewer, new_page, monkeypatch):
    page, fig, path, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("First"), title.press("Enter")))
    slow_saves(monkeypatch)
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(view_line(fig)).to_contain_text("saving…")
    title = section(fig, "Axes").get_by_label("Title")
    title.fill("Second")
    title.press("Enter")
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    assert lbd.load(path).plot["title"] == "First"
    expect(section(fig, "Axes").get_by_label("Title")).to_have_value("Second")
    expect(view_line(fig)).to_contain_text("saved in the file · changed")
