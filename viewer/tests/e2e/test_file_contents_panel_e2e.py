"""The Figure page's File contents panel (plan 26 item 7, FileContentsPanel.tsx): closed by default;
the round handle on the right edge opens a sidebar (wide), the bar at the bottom a bottom panel
(narrow); the figure is drawn to fit what is left, the page doesn't scroll, Escape closes it, and
open or closed is remembered after a reload. Screenshots: LBD_SHOTS=<folder>."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pageui import row
from test_figure_view_e2e import make
from test_histogram_e2e import rendered


def shot(page, name):
    folder = os.environ.get("LBD_SHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(folder) / f"{name}.png"))


def open_ramp(viewer, new_page, width, height=900, scheme="light"):
    make(viewer)
    page = new_page("Figure")
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": width, "height": height})
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def page_scrolls(page):
    return page.evaluate("document.scrollingElement.scrollHeight > window.innerHeight + 1")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_wide_a_sidebar_opened_by_the_handle(viewer, new_page, scheme):
    page, fig = open_ramp(viewer, new_page, 1440, scheme=scheme)
    show = fig.get_by_role("button", name="Show file contents")
    expect(show).to_be_visible()
    expect(fig.get_by_role("complementary", name="File contents")).to_have_count(0)    # closed by default
    expect(fig.locator(".controls-col")).not_to_contain_text("Values")                 # not in the controls any more
    before = fig.locator(".figure img").bounding_box()["width"]
    shot(page, f"contents-1440-{scheme}-closed")
    show.click()
    panel = fig.get_by_role("complementary", name="File contents")
    expect(panel).to_be_visible()
    expect(panel).to_contain_text("Values")
    box = panel.bounding_box()
    assert box["x"] + box["width"] > 1440 - 40 and box["height"] > 400                 # a right sidebar
    page.wait_for_timeout(300)
    assert fig.locator(".figure img").bounding_box()["width"] < before                  # the figure fits what is left
    assert not page_scrolls(page)
    table = panel.locator("table").first
    assert table.bounding_box()["x"] + 1 >= box["x"]                                    # not cut on the left
    shot(page, f"contents-1440-{scheme}-open")
    panel.get_by_role("cell").first.click()
    page.keyboard.press("Escape")
    expect(panel).to_have_count(0)
    expect(fig.get_by_role("button", name="Show file contents")).to_be_focused()


def test_open_is_remembered_after_a_reload(viewer, new_page):
    page, fig = open_ramp(viewer, new_page, 1440)
    fig.get_by_role("button", name="Show file contents").click()
    page.reload()
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    expect(fig.get_by_role("complementary", name="File contents")).to_be_visible()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_narrow_a_bottom_panel(viewer, new_page, scheme):
    page, fig = open_ramp(viewer, new_page, 960, 800, scheme)
    bar = fig.get_by_role("button", name="Show file contents")
    expect(bar).to_contain_text("File contents")
    shot(page, f"contents-960-{scheme}-closed")
    bar.click()
    panel = fig.get_by_role("complementary", name="File contents")
    expect(panel).to_be_visible()
    box = panel.bounding_box()
    assert box["width"] > 700 and box["y"] > 300                                         # under the figure
    assert not page_scrolls(page)
    shot(page, f"contents-960-{scheme}-open")
    fig.get_by_role("button", name="Hide file contents").click()
    expect(panel).to_have_count(0)
