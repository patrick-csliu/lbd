"""The Figure page doesn't move when the controls scroll (plan 22.12): the head line and the View
line stay visible, only the controls column (and the File contents panel) scrolls, and the figure
stays where it is, at every width."""

import numpy as np
import pytest
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def open_figure(viewer, new_page, width, height):
    d = lbd.Dataset("still")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.meta = {"operator": "Someone", "group": {"a": 1, "b": 2}}
    d.save(viewer.data / "still.lbd")
    page = new_page("Figure")
    rendered(page, lambda: row(page, "still.lbd").dblclick())
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(300)
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


@pytest.mark.parametrize("width,height", [(1440, 900), (960, 800), (600, 800)])
def test_scrolling_the_controls_moves_nothing_else(viewer, new_page, width, height):
    page, fig = open_figure(viewer, new_page, width, height)
    section(fig, "Style")
    section(fig, "Annotations")
    img = fig.locator(".figure img")
    before = img.bounding_box()
    controls = fig.locator(".controls-col")
    assert controls.evaluate("el => el.scrollHeight > el.clientHeight")   # there is something to scroll
    controls.evaluate("el => el.scrollTop = el.scrollHeight")
    page.wait_for_timeout(200)
    assert img.bounding_box() == before
    save = fig.get_by_role("group", name="View").get_by_role("button", name="Save view")
    expect(save).to_be_in_viewport()
    assert fig.evaluate("el => el.scrollHeight <= el.clientHeight + 1")    # the tab itself doesn't scroll


def test_file_contents_scroll_in_their_own_panel(viewer, new_page):
    """Plan 26 item 7: File contents left the controls column for a panel of its own."""
    page, fig = open_figure(viewer, new_page, 1440, 900)
    expect(fig.locator(".controls-col")).not_to_contain_text("operator")
    fig.get_by_role("button", name="Show the inspector").click()
    panel = fig.get_by_role("complementary", name="The inspector")
    panel.get_by_role("tab", name="Metadata").click()                 # (plan 29: its own tab)
    img = fig.locator(".figure img")
    page.wait_for_timeout(300)
    before = img.bounding_box()
    panel.locator(".side-panel-body").evaluate("el => el.scrollTop = el.scrollHeight")
    expect(panel.get_by_text("operator")).to_be_visible()
    assert img.bounding_box() == before


def test_the_figure_edge_shows_against_its_surround(viewer, new_page):
    """Around the figure is not white, and the picture has an outline (plan 22.10c)."""
    page, fig = open_figure(viewer, new_page, 1440, 900)
    surround = fig.locator(".figure").evaluate("e => getComputedStyle(e).backgroundColor")
    assert surround not in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)")
    assert fig.locator(".figure img").evaluate("e => getComputedStyle(e).boxShadow") != "none"
