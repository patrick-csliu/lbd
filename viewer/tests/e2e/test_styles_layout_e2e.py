"""The Styles page keeps its preview in view (plan 21.3): wide, the form and the preview side by
side with the preview sticky; when the preset list doesn't fit beside them it becomes a drop-down
above the form; narrow, the preview sits on top, sticky, and the form scrolls under it."""

import re

import pytest
from playwright.sync_api import expect

from pageui import row


def styles(page):
    if page.viewport_size["width"] < 700:                               # the top bar's ⋯ menu
        page.get_by_role("button", name="More pages").click()
        page.get_by_role("menuitem", name="Styles").click()
    else:
        page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    expect(page.locator(".styles-page")).to_be_visible()
    return page.locator(".styles-page")


def preview_in_view(page, width):
    """The preview picture lies inside the window and is wide enough to judge a style by."""
    img = page.locator(".styles-preview img")
    expect(img).to_be_visible()
    box = img.bounding_box()
    view = page.viewport_size
    assert box["y"] >= 0 and box["y"] + 40 <= view["height"], f"the preview is out of view at {width} px: {box}"
    assert box["x"] >= 0 and box["x"] + box["width"] <= view["width"] + 1, box
    assert box["width"] >= min(300, view["width"] - 60), f"the preview is too narrow at {width} px: {box}"


@pytest.mark.parametrize("width", [1920, 960, 600])
def test_the_preview_stays_in_view(viewer, new_page, width):
    page = new_page("Figure")
    row(page, "a.lbd").dblclick()                         # the preview draws the Figure page's file
    expect(page.locator("main:not([hidden]) .figure img")).to_be_visible()
    page.set_viewport_size({"width": width, "height": 760})
    s = styles(page)
    expect(s.locator(".style-editor h2")).to_contain_text("default")
    # many groups open: a long form
    for summary in s.locator(".styles-form details.style-group > summary").all()[:6]:
        summary.click()
    preview_in_view(page, width)
    page.locator(".page.single").evaluate("el => el.scrollTop = el.scrollHeight")   # the form's end
    page.wait_for_timeout(100)
    preview_in_view(page, width)


def test_the_preset_list_becomes_a_drop_down_when_space_is_short(viewer, new_page, cfg):
    cfg.store.save("mine", {"rcparams": {"font.size": 11}})
    page = new_page("Figure")
    page.set_viewport_size({"width": 960, "height": 760})
    s = styles(page)
    expect(s.locator("aside.style-list")).to_have_count(0)
    picker = s.get_by_role("combobox", name="Style")
    expect(picker).to_be_visible()
    picker.select_option("mine")
    expect(s.locator(".style-editor h2")).to_contain_text("mine")
    expect(s.get_by_role("button", name="+ New")).to_be_visible()     # still at hand
    page.set_viewport_size({"width": 1400, "height": 760})                # wide again: the list
    expect(s.locator("aside.style-list")).to_be_visible()
    expect(s.locator("aside.style-list").get_by_role("button", name=re.compile("^mine"))).to_have_class(re.compile("active"))
