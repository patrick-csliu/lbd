"""The Figure page doesn't move when the controls scroll (plan 22.12): the head line and the View
line stay visible, only the controls column (File contents at its end) scrolls, and the figure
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


def test_file_contents_are_the_last_part_of_the_controls(viewer, new_page):
    page, fig = open_figure(viewer, new_page, 1440, 900)
    img = fig.locator(".figure img")
    before = img.bounding_box()
    expect(fig.locator(".controls-col").get_by_role("button", name="File contents")).to_be_attached()
    fig.locator(".controls-col").evaluate("el => el.scrollTop = el.scrollHeight")
    expect(fig.locator(".controls-col").get_by_text("operator")).to_be_visible()
    assert img.bounding_box() == before


def test_the_figure_edge_shows_against_its_surround(viewer, new_page):
    """Around the figure is not white, and the picture has an outline (plan 22.10c)."""
    page, fig = open_figure(viewer, new_page, 1440, 900)
    surround = fig.locator(".figure").evaluate("e => getComputedStyle(e).backgroundColor")
    assert surround not in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)")
    assert fig.locator(".figure img").evaluate("e => getComputedStyle(e).boxShadow") != "none"
