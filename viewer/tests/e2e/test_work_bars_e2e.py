"""Plan 30d step 2c: the left and right bars of work pages (plan 30 §3b 3a).

Without plugins the Library has no bar and no page the right one; Explore's and Figure's left bar
holds Files, whose icon opens and closes the Files sidebar as the tab bar's toggle did. With LBD's
test plugin (tests/plugins/lbd-demo, `demo_viewer`): its left view (prefers beside the page, on
Explore and the Library) replaces Files and the Files icon brings Files back; its pin switches it
between beside and over the page, remembered in this browser; in a narrow window every view floats;
a floating view closes with a click on the page or Esc; the right bar's view always floats."""

import time

import pytest
from pageui import open_settings
from playwright.sync_api import Page, expect


def left_bar(page: Page):
    return page.get_by_role("navigation", name="Left side bar views")


def right_bar(page: Page):
    return page.get_by_role("navigation", name="Right side bar views")


def files_icon(page: Page):
    return left_bar(page).get_by_role("button", name="Files", exact=True)


def runs_icon(page: Page):
    return left_bar(page).get_by_role("button", name="Demo runs")


def runs_view(page: Page):
    return page.get_by_role("complementary", name="Demo runs")


def test_without_plugins_the_library_has_no_bar_and_files_opens_from_its_icon(viewer, new_page):
    page = new_page("Library")
    expect(page.locator(".library-left")).to_be_visible()
    expect(left_bar(page)).to_have_count(0)                                    # the Library as before
    expect(right_bar(page)).to_have_count(0)
    page.get_by_role("tab", name="Explore", exact=True).click()
    bar = left_bar(page)
    expect(bar.get_by_role("button")).to_have_count(1)                         # only Files
    expect(files_icon(page)).to_have_attribute("aria-pressed", "true")
    sidebar = page.locator("aside.sidebar")
    expect(sidebar).to_be_visible()
    files_icon(page).click()                                                   # closes Files, as the toggle did
    expect(sidebar).to_be_hidden()
    expect(files_icon(page)).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".tabbar .sidebar-toggle")).to_have_count(0)           # the tab bar's toggle is gone
    page.reload()                                                              # remembered in this browser tab
    page.get_by_role("tab", name="Explore", exact=True).click()
    expect(files_icon(page)).to_have_attribute("aria-pressed", "false")
    files_icon(page).click()
    expect(sidebar).to_be_visible()
    expect(right_bar(page)).to_have_count(0)
    page.get_by_role("tab", name="Figure", exact=True).click()
    expect(right_bar(page)).to_have_count(0)


def test_a_plugin_view_replaces_files_beside_the_page_and_files_brings_it_back(demo_viewer, new_page):
    page = new_page("Explore")
    sidebar = page.locator("aside.sidebar")
    expect(sidebar).to_be_visible()
    expect(runs_icon(page)).to_have_attribute("title", "Demo runs (LBD Demo)")
    expect(runs_icon(page).locator("img")).to_be_visible()                     # its icon, from its package
    runs_icon(page).click()
    view = runs_view(page)
    expect(view).to_contain_text("Left view: Cooldown 12")
    expect(sidebar).to_be_hidden()                                             # one view at a time
    expect(view).to_have_class(" ".join(["side-bar", "left", "push"]))         # it prefers beside the page
    box, area = view.bounding_box(), page.locator(".work-frame > .page:not([hidden])").bounding_box()
    assert area["x"] >= box["x"] + box["width"] - 1, (box, area)               # the page moved aside
    expect(page.locator(".side-backdrop")).to_have_count(0)
    files_icon(page).click()                                                   # Files back in its place
    expect(sidebar).to_be_visible()
    expect(view).to_have_count(0)
    runs_icon(page).click()
    runs_icon(page).click()                                                    # its icon again: closed
    expect(view).to_have_count(0)
    expect(sidebar).to_be_hidden()


def test_the_pin_floats_a_view_over_the_page_and_a_click_beside_closes_it(demo_viewer, new_page):
    page = new_page("Explore")
    runs_icon(page).click()
    view = runs_view(page)
    pin = view.get_by_role("button", name="Beside the page")
    expect(pin).to_have_attribute("aria-pressed", "true")
    pin.click()                                                                # over the page now
    expect(view).to_have_class("side-bar left float")
    expect(pin).to_have_attribute("aria-pressed", "false")
    area = page.locator(".work-frame > .page:not([hidden])").bounding_box()
    box = view.bounding_box()
    assert area["x"] < box["x"] + 5, (box, area)                               # the page keeps its place
    backdrop = page.locator(".side-backdrop")
    backdrop.click(position={"x": area["width"] - 40, "y": 200})               # a click on the page closes it
    expect(view).to_have_count(0)
    page.reload()                                                              # the pin is remembered
    page.get_by_role("tab", name="Explore", exact=True).click()
    runs_icon(page).click()
    expect(view).to_have_class("side-bar left float")
    page.keyboard.press("Escape")                                              # Esc closes a floating view
    expect(view).to_have_count(0)
    runs_icon(page).click()
    view.get_by_role("button", name="Beside the page").click()                 # back beside the page
    expect(view).to_have_class("side-bar left push")


def test_in_a_narrow_window_every_view_floats(demo_viewer, new_page):
    page = new_page("Explore")
    page.set_viewport_size({"width": 1000, "height": 760})
    runs_icon(page).click()
    view = runs_view(page)
    expect(view).to_have_class("side-bar left float")                          # it prefers beside, but floats here
    expect(view.get_by_role("button", name="Beside the page")).to_have_count(0)    # no pin: nothing to choose
    view.get_by_role("button", name="Close Demo runs").click()
    expect(view).to_have_count(0)
    files_icon(page).click()                                                   # Files as its drawer
    expect(page.locator(".page.drawer-mode > aside.sidebar")).to_be_visible()
    runs_icon(page).click()                                                    # the view replaces the drawer
    expect(page.locator("aside.sidebar")).to_be_hidden()
    expect(view).to_be_visible()


def test_the_library_shows_the_views_meant_for_it_without_files(demo_viewer, new_page):
    page = new_page("Library")
    bar = left_bar(page)
    expect(bar.get_by_role("button")).to_have_count(1)                         # the demo's view, no Files
    expect(files_icon(page)).to_have_count(0)
    left = page.locator(".library-left")
    before = left.bounding_box()["x"]
    runs_icon(page).click()
    expect(runs_view(page)).to_contain_text("Left view: Cooldown 12")
    assert left.bounding_box()["x"] > before + 100                             # beside the page: the Library moved aside
    expect(right_bar(page)).to_have_count(0)                                   # the demo's right view is for Figure


@pytest.mark.parametrize("width", [1920, 1000])
def test_the_right_bar_view_always_floats(demo_viewer, new_page, width):
    page = new_page("Figure")
    page.set_viewport_size({"width": width, "height": 800})
    bar = right_bar(page)
    box = bar.bounding_box()
    assert abs(box["x"] + box["width"] - width) <= 1, box                      # at the window's right edge
    bar.get_by_role("button", name="Demo results").click()
    view = page.get_by_role("complementary", name="Demo results")
    expect(view).to_contain_text("Right view: peak fit, row 1")
    expect(view).to_have_class("side-bar right float")
    expect(view.get_by_role("button", name="Beside the page")).to_have_count(0)
    v = view.bounding_box()
    assert abs(v["x"] + v["width"] - box["x"]) <= 1, (v, box)                  # just inside its icons
    page.keyboard.press("Escape")
    expect(view).to_have_count(0)


# ---- the Files view setting (Settings → Display → Files view; plan 30 §3b 3a.7) ------------------

def screen_kept(viewer):
    """The page keeps this screen's first approximate size for 100 % (a write of the display
    settings): waited for, so its answer can't come after a test's own change of them."""
    end = time.monotonic() + 10
    while not viewer.state.config.settings()["display"]["screens"] and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.3)


def files_pin(page: Page):
    return page.locator("aside.sidebar").get_by_role("button", name="Beside the page")


def test_files_is_beside_the_page_by_default_and_the_setting_floats_it(viewer, new_page):
    page = new_page("Explore")
    sidebar = page.locator("aside.sidebar")
    expect(sidebar).to_be_visible()
    expect(page.locator(".page.drawer-mode")).to_have_count(0)                 # as before: beside the page
    expect(files_pin(page)).to_have_attribute("aria-pressed", "true")
    screen_kept(viewer)
    dialog = open_settings(page, "Display")
    choice = dialog.get_by_role("radiogroup", name="Files view")
    expect(choice.get_by_label("Beside the page")).to_be_checked()
    choice.get_by_text("Over the page").click()
    expect(choice.get_by_label("Over the page")).to_be_checked()
    page.keyboard.press("Escape")
    expect(page.locator(".page.drawer-mode")).to_have_count(1)                 # over the page now
    if sidebar.is_hidden():
        files_icon(page).click()
    expect(sidebar).to_be_visible()
    area = page.locator(".work-frame > .page:not([hidden])")
    assert abs(area.bounding_box()["x"] - sidebar.bounding_box()["x"]) <= 1    # it lies over the page
    page.locator(".drawer-backdrop").click(position={"x": 900, "y": 300})      # a click on the page closes it
    expect(sidebar).to_be_hidden()


def test_the_files_pin_changes_the_setting_and_keeps_files_open(viewer, new_page):
    page = new_page("Explore")
    sidebar = page.locator("aside.sidebar")
    screen_kept(viewer)
    files_pin(page).click()                                                    # over the page
    expect(page.locator(".page.drawer-mode")).to_have_count(1)
    expect(sidebar).to_be_visible()
    expect(files_pin(page)).to_have_attribute("aria-pressed", "false")
    other = new_page("Explore")                                                # a setting: every browser tab
    expect(other.locator(".page.drawer-mode")).to_have_count(1)
    choice = open_settings(page, "Display").get_by_role("radiogroup", name="Files view")
    expect(choice.get_by_label("Over the page")).to_be_checked()
    page.keyboard.press("Escape")
    if sidebar.is_hidden():
        files_icon(page).click()
    files_pin(page).click()                                                    # beside the page again
    expect(page.locator(".page.drawer-mode")).to_have_count(0)
    expect(sidebar).to_be_visible()
    expect(files_pin(page)).to_have_attribute("aria-pressed", "true")


def test_in_a_narrow_window_files_has_no_pin(viewer, new_page):
    page = new_page("Explore")
    page.set_viewport_size({"width": 1000, "height": 760})
    expect(page.locator(".page.drawer-mode")).to_have_count(1)                 # the narrow layout has taken over
    if page.locator("aside.sidebar").is_hidden():
        files_icon(page).click()
    expect(page.locator("aside.sidebar")).to_be_visible()
    expect(files_pin(page)).to_have_count(0)
