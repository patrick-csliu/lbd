"""The marks of the style settings' rows (plan 36 A), the same on the Styles page, in Figure's Style
section and in All style settings: a bar and a button for what is set or not saved yet, the source's
name for a value from below; reachable by keyboard, each button named after its setting."""

import re

from playwright.sync_api import expect

from test_styles_page_e2e import open_styles


def only_changed(page):
    return page.locator(".style-form-bar input[type=checkbox]")


def test_a_removed_setting_stays_under_only_changed_until_saved(cfg, viewer, new_page):
    """F-3106: × took the row away at once, with no way back while Save was waiting."""
    cfg.save_preset("lab", {"rcparams": {"lines.linewidth": 2, "font.size": 9}})
    page = new_page()
    open_styles(page, "lab")
    only_changed(page).check()
    expect(page.locator(".style-form-bar")).to_contain_text("Only changed (2)")
    common = page.locator("[data-common='line-width']")
    expect(common).to_have_class(re.compile(r"\brow-set\b"))
    common.hover()
    common.get_by_role("button", name="Remove Line width (pt) from this preset").click()
    expect(common).to_have_class(re.compile(r"\brow-unsaved\b"))
    expect(page.locator(".style-form-bar")).to_contain_text("Only changed (1, 1 removed)")
    expect(page.locator(".styles-form")).to_contain_text("1 setting differs from LBD's built-in values.")   # F-3119
    back = common.get_by_role("button", name="Line width (pt): back to 2")
    expect(back).to_have_attribute("title", re.compile("^Not saved: removed from this preset, was 2"))
    back.click()
    expect(common).to_have_class(re.compile(r"\brow-set\b"))
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()


def test_the_remove_button_is_reached_with_the_keyboard(cfg, viewer, new_page):
    """F-3109: it was hidden until hovered, so Tab went past it."""
    cfg.save_preset("lab", {"rcparams": {"lines.linewidth": 2}})
    page = new_page()
    open_styles(page, "lab")
    row = page.locator("[data-common='line-width']")
    remove = row.get_by_role("button", name="Remove Line width (pt) from this preset")
    assert remove.evaluate("e => getComputedStyle(e).opacity") == "0"
    row.get_by_role("textbox").focus()
    assert remove.evaluate("e => getComputedStyle(e).opacity") == "1"
    page.keyboard.press("Tab")
    expect(remove).to_be_focused()
    page.keyboard.press("Enter")
    expect(row).to_have_class(re.compile(r"\brow-unsaved\b"))


def test_a_size_in_a_tooltip_is_short(cfg, viewer, new_page):
    """F-3120: inches with 16 digits."""
    cfg.save_preset("lab", {"rcparams": {"figure.figsize": [4.7244094488188975, 2.5196850393700787]}})
    page = new_page()
    open_styles(page, "lab")
    page.get_by_role("searchbox", name="Find a setting").fill("figure.figsize")
    remove = page.locator("[data-rcparam='figure.figsize'] .row-remove")
    assert not re.search(r"\d\.\d{7}", remove.get_attribute("title"))


def test_save_and_the_search_stay_in_view_on_a_narrow_page(cfg, viewer, new_page):
    """F-3115: with the preview on top, Save, Discard and the search scrolled away."""
    cfg.save_preset("lab", {"rcparams": {"lines.linewidth": 2}})
    page = new_page()
    page.set_viewport_size({"width": 1300, "height": 700})
    open_styles(page, "lab")
    page.set_viewport_size({"width": 880, "height": 700})
    line = page.get_by_role("group", name="This preset")
    expect(line).to_contain_text("lab")
    expect(page.get_by_role("button", name="Save", exact=True)).to_have_count(1)
    page.locator("[data-group='quantities']").scroll_into_view_if_needed()
    page.mouse.wheel(0, 2000)
    expect(line.get_by_role("button", name="Save", exact=True)).to_be_in_viewport()
    search = page.get_by_role("searchbox", name="Find a setting")
    expect(search).to_be_in_viewport()
    picture = page.locator(".styles-preview .sticky-picture")
    expect(picture).to_be_visible()
    below = page.locator(".styles-preview").evaluate("e => e.getBoundingClientRect().bottom")
    assert search.evaluate("e => e.getBoundingClientRect().top") >= below - 1      # not under the preview
    line.get_by_role("button", name="Hide the preview").click()
    expect(picture).not_to_be_visible()
    expect(line.get_by_role("button", name="Save", exact=True)).to_be_in_viewport()
    line.get_by_role("button", name="Show the preview").click()
    expect(picture).to_be_visible()
