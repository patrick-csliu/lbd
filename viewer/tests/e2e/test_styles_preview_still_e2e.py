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

    page.get_by_label("Description").fill("a small change")
    page.get_by_label("Description").press("Enter")
    expect(note).to_be_visible()
    assert abs(picture_top(page) - before) <= 1, "the first edit moved the preview"

    page.get_by_role("button", name="Save", exact=True).click()
    expect(note).to_be_hidden()
    assert abs(picture_top(page) - before) <= 1, "saving moved the preview"
