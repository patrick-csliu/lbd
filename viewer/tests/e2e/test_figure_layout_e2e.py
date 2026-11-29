"""The Figure page's layout while it works (plan 21.5h, 21.5i, 21.5o; F-002, F-008, F-014): the
toolbar doesn't move while a figure is drawn, Copy picture stays with the Export buttons, and in a
narrow window the figure stays in view while the controls scroll under it."""

import time

import numpy as np
import pytest
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def open_figure(viewer, new_page, width, height=900):
    d = lbd.Dataset("layout")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.save(viewer.data / "layout.lbd")
    page = new_page("Figure")
    rendered(page, lambda: row(page, "layout.lbd").dblclick())
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(300)
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def box(locator):
    b = locator.bounding_box()
    return round(b["x"]), round(b["y"])


@pytest.mark.parametrize("width", [1280, 960, 768])
def test_the_export_buttons_stay_put_while_a_figure_is_drawn(viewer, new_page, width):
    page, fig = open_figure(viewer, new_page, width)
    pdf, copy = fig.get_by_role("button", name="PDF"), fig.get_by_role("button", name="Copy picture")
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("A title"), title.press("Enter")))   # the View line says "changed" from here
    before = box(pdf), box(copy)
    page.route("**/api/render", lambda route: (time.sleep(0.6), route.continue_()))
    title.fill("Another title")
    title.press("Enter")
    expect(fig.locator(".drawing-badge")).to_be_visible()
    during = box(pdf), box(copy)
    expect(fig.locator(".drawing-badge")).to_have_count(0)
    page.unroute("**/api/render")
    assert before == during == (box(pdf), box(copy))
    assert abs(box(copy)[1] - box(pdf)[1]) < 4 or box(copy)[0] < box(pdf)[0]   # Copy picture with Export


def test_in_a_narrow_window_the_figure_stays_in_view(viewer, new_page):
    page, fig = open_figure(viewer, new_page, 600, 800)
    section(fig, "Style")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    fig.locator(".figure-controls").evaluate("el => el.scrollIntoView({block: 'end'})")
    img = fig.locator(".figure img").bounding_box()
    assert img["y"] >= -1 and img["y"] + img["height"] <= 800      # fully in view (the head and View line above it, plan 22.12)
    assert img["height"] > 80
