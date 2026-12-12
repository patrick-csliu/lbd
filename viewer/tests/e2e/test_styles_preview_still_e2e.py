"""The Styles page's preview doesn't move when the style becomes unsaved or saved (plan 32, item 6):
"Unsaved changes shown" used to be inserted above the picture on the first edit, which pushed the
figure down, so a small change couldn't be compared. It now keeps its room beside the title."""

from playwright.sync_api import expect

from test_styles_description_e2e import save_cream
from test_styles_page_e2e import open_styles


def picture_top(page):
    page.wait_for_timeout(300)                               # the redrawn picture in place
    return page.locator(".styles-preview .sticky-picture").evaluate("e => e.getBoundingClientRect().top")


def test_the_preview_stays_where_it_is_on_the_first_edit_and_on_save(cfg, viewer, new_page):
    save_cream(cfg)
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page, "cream")
    note = page.locator(".preview-head .preview-unsaved")
    expect(page.locator(".styles-preview .sticky-picture img")).to_be_visible()
    expect(note).to_be_hidden()
    before = picture_top(page)

    page.get_by_label("Description", exact=True).fill("a small change")
    page.get_by_label("Description", exact=True).press("Enter")
    expect(note).to_be_visible()
    assert abs(picture_top(page) - before) <= 1, "the first edit moved the preview"

    page.get_by_role("button", name="Save", exact=True).click()
    expect(note).to_be_hidden()
    assert abs(picture_top(page) - before) <= 1, "saving moved the preview"


def picture_box(page):
    """The picture's place in its preview column and its size: what the item is about. Its place in
    the window is not (a click on the fold may scroll the page to show it: Linux, the 3.1.1 run)."""
    page.wait_for_timeout(300)
    return page.locator(".styles-preview .sticky-picture").evaluate(
        """e => { const r = e.getBoundingClientRect(), c = e.closest('.styles-preview').getBoundingClientRect();
                  return [r.left - c.left, r.top - c.top, r.width, r.height].map(Math.round) }""")


import pytest  # noqa: E402


@pytest.mark.parametrize("size", [(1440, 900), (1440, 680), (600, 760)])
def test_opening_show_every_part_never_resizes_the_picture(cfg, viewer, new_page, size):
    """Plan 33 item 1: what is under the picture (Show every part, the file's own settings box, a
    problem) gets what the head, the picks and the picture leave, and scrolls in it; the picture's
    room depends only on what is above it. Short and narrow windows too (the column is full there)."""
    save_cream(cfg)
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})     # (the narrow page has no Styles button)
    open_styles(page, "cream")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    expect(page.locator(".styles-preview .sticky-picture img")).to_be_visible()
    fold = page.get_by_role("region", name="Show every part")
    grid = fold.get_by_role("checkbox", name="Grid", exact=True)
    summary = fold.locator("summary")
    if grid.is_visible():                                  # wide: open at first
        open_box = picture_box(page)
        summary.click()
        expect(grid).to_be_hidden()
        closed_box = picture_box(page)
    else:                                                  # narrow: folded at first
        closed_box = picture_box(page)
        summary.click()
        expect(grid).to_be_visible()
        open_box = picture_box(page)
    assert open_box == closed_box, (open_box, closed_box)
    # the open list is reachable: it scrolls in its own room under the picture
    if not grid.is_visible():
        summary.click()
    grid.scroll_into_view_if_needed()
    expect(grid).to_be_in_viewport()
    assert picture_box(page)[2:] == closed_box[2:]          # (scrolling it never resizes the picture)
