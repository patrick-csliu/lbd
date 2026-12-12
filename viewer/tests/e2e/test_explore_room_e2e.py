"""The room of Explore's panels and of the Library's selected file on a laptop and a narrow window,
in a real browser (check 3: F-3105, F-3107, F-3118, F-3121)."""

import lbd
import numpy as np
import pytest
from pageui import row, section, settles
from playwright.sync_api import expect
from test_explore_e2e import at, explore, frames
from test_reading_e2e import cursor_answer

FOLDED = "folded: too little room"


@pytest.fixture
def two_maps(viewer):
    """Two maps over the same axes."""
    d = lbd.Dataset(title="A title long enough to need the width of the whole side column")
    d.add_axis("Resonance_frequency", np.linspace(1e9, 2e9, 21), unit="Hz", label="Resonance frequency")
    d.add_axis("field", np.linspace(0, 1, 11), unit="T", label="Field")
    z = np.arange(21 * 11.0).reshape(11, 21)
    d.add_value("level", z, axes=["field", "Resonance_frequency"], unit="V", label="Level")
    d.add_value("phase", -z, axes=["field", "Resonance_frequency"], unit="rad", label="Phase")
    d.save(viewer.data / "two maps.lbd")


def one_panel(page):
    """The file open with one panel (a new file starts with one per value here)."""
    frames(page, lambda: row(page, "two maps.lbd").dblclick())
    frames(page, lambda: explore(page).get_by_role("button", name="Remove panel 2").click())
    expect(explore(page).locator(".panel")).to_have_count(1)
    page.wait_for_timeout(600)                                                   # drawn at its new size
    return frames(page, lambda: explore(page).get_by_role("button", name="Reset view").click())


def second_panel(page):
    explore(page).get_by_role("button", name="+ Panel").click()
    frames(page, lambda: page.get_by_role("menuitem", name="Phase").click())


def inspector(page):
    return explore(page).get_by_role("complementary", name="The Inspector")


def least(page):
    return min(b.bounding_box()["height"] for b in explore(page).locator(".panel").all())


def test_the_cuts_take_no_room_until_there_is_a_cursor(two_maps, new_page):
    page = new_page("Explore")
    meta = one_panel(page)
    strip, host = explore(page).locator(".explore-cut-top"), explore(page).locator(".explore-host")
    expect(explore(page).get_by_role("button", name="Cuts", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(strip).to_have_count(0)
    whole = host.bounding_box()
    cursor_answer(page, lambda: page.mouse.click(*at(page, meta, 1.5e9, 0.5)))
    expect(strip.locator("canvas")).to_be_visible()
    settled = host.bounding_box()
    assert settled["height"] < whole["height"] and settled["width"] < whole["width"]
    # moving the cursor moves nothing else
    cursor_answer(page, lambda: page.keyboard.press("ArrowRight"))
    assert host.bounding_box() == settled
    page.keyboard.press("Escape")                                                # no cursor: the room is the map's again
    expect(strip).to_have_count(0)
    settles(page, lambda: _same(host.bounding_box(), whole))


def _same(a, b):
    assert a == b


def test_the_inspector_folds_first_when_two_panels_need_the_room(two_maps, new_page):
    page = new_page("Explore")
    page.set_viewport_size({"width": 1500, "height": 800})                        # the Files list beside
    one_panel(page)
    page.set_viewport_size({"width": 1000, "height": 800})                        # the Inspector under the panels
    body = inspector(page).get_by_role("tabpanel")
    expect(body).to_be_visible()                                                 # one panel: room for both
    second_panel(page)
    expect(body).to_have_count(0)
    expect(inspector(page)).to_contain_text(FOLDED)
    settles(page, lambda: _at_least(least(page), 250))
    # opened by the user: it stays, the panels keep their least height and scroll
    explore(page).get_by_role("button", name="Show the Inspector").click()
    expect(body).to_be_visible()
    frames(page, lambda: explore(page).get_by_role("button", name="Reset view").first.click())
    cursor_answer(page, lambda: explore(page).locator(".explore-overlay").first.click())       # (its middle: a cell)
    expect(body).to_be_visible()
    assert least(page) >= 219
    # one panel again: room for both, nothing folded
    explore(page).get_by_role("button", name="Remove panel 2").click()
    expect(body).to_be_visible()
    expect(inspector(page)).not_to_contain_text(FOLDED)


def _at_least(value, least_value):
    assert value >= least_value


def test_one_background_for_one_panel_and_several(two_maps, new_page):
    page = new_page("Explore")
    one_panel(page)
    colour = "e => getComputedStyle(e).backgroundColor"
    one = explore(page).locator(".panel").evaluate(colour)
    second_panel(page)
    expect(explore(page).locator(".panel")).to_have_count(2)
    assert [p.evaluate(colour) for p in explore(page).locator(".panel").all()] == [one, one]


def test_an_operations_buttons_stay_together(two_maps, new_page):
    page = new_page("Explore")
    page.set_viewport_size({"width": 1440, "height": 900})
    frames(page, lambda: row(page, "two maps.lbd").dblclick())
    controls = explore(page).locator(".explore-controls")
    section(controls, "Processing")
    controls.get_by_role("button", name="+ Add operation").click()
    frames(page, lambda: page.get_by_role("menuitem", name="Derivative").click())
    line = controls.locator(".op-row").first
    middles = [b["y"] + b["height"] / 2 for b in (x.bounding_box() for x in [line.locator(".op-name"), *line.get_by_role("button").all()])]
    assert max(middles) - min(middles) < 6                                       # one line: the name and its three buttons


@pytest.mark.parametrize("width", [1280, 900])
def test_the_selected_files_title_has_its_own_line_where_the_side_is_narrow(two_maps, new_page, width):
    page = new_page("Library")
    page.set_viewport_size({"width": width, "height": 800})
    page.locator(".library-row", has_text="A title long enough").click()
    head = page.locator(".library-detail .file-head-bar")
    title, button = head.locator("h1").bounding_box(), head.get_by_role("button", name="Open in Explore").bounding_box()
    assert title["y"] + title["height"] <= button["y"] + 1
    assert title["width"] > 0.75 * head.bounding_box()["width"]


def test_a_phone_wide_list_writes_the_day_only(two_maps, new_page):
    page = new_page("Library")
    page.set_viewport_size({"width": 420, "height": 800})
    cells = page.locator(".library-row", has_text="A title long enough").locator("[role=gridcell]")
    settles(page, lambda: _at_least(cells.nth(0).bounding_box()["width"], 170))
    text = cells.nth(1).inner_text()
    assert ":" not in text and ":" in cells.nth(1).get_attribute("title")        # the time: in the tooltip
