"""The Library's parts shared with other pages (plan 29, item 10), in a real browser: the selected
file's head is FileHead (with its star), several selected files a FileHead too; a column title's
edge takes the arrow keys when focused; "Find a label…" is a FilterBox (× and Escape empty it)."""

import re

from playwright.sync_api import expect
from test_library_e2e import every_file, shows


def test_heads_column_edges_and_the_label_finder(viewer, many_labels_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    detail = page.locator(".library-detail")
    readable = page.locator(".library-row:not(.loading):not(.unreadable)")
    readable.first.click()
    head = detail.locator(".file-head-bar")
    expect(head.locator("h1")).to_be_visible()
    expect(head.get_by_role("button", name=re.compile("^Star"))).to_be_visible()
    expect(head.get_by_role("button", name="Open in Explore")).to_be_visible()
    readable.nth(1).click(modifiers=["ControlOrMeta"])
    expect(detail.locator(".file-head-bar h1")).to_have_text("2 files selected")

    # the first column's edge: focused, → makes it 10 px wider (saved), ← back
    title = page.locator(".library-head [role=columnheader]").first
    before = title.bounding_box()["width"]
    edge = title.get_by_role("separator")
    edge.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    assert abs(title.bounding_box()["width"] - (before + 10)) <= 2
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(500)
    assert abs(title.bounding_box()["width"] - before) <= 2

    # Find a label…: a FilterBox, emptied by its × and by Escape
    side = page.locator(".library-labels")
    find = side.get_by_label("Find a label")
    find.fill("zzz-no-such-label")
    side.get_by_role("button", name="Empty the box").click()
    expect(find).to_have_value("")
    find.fill("abc")
    find.press("Escape")
    expect(find).to_have_value("")
