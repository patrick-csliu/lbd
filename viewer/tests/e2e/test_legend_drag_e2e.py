"""Drag the legend on the figure (plan 21.2c; plan 28a §3): the legend goes where it is dropped, as
the style's kwargs.legend.bbox_to_anchor with rcparams legend.borderaxespad 0 (saved with the
view), the figure is drawn again, and Undo puts it back; the
Curves section links to the Legend row of the Style section."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def open_figure(viewer, new_page):
    d = lbd.Dataset("legend")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("a", np.sin(6 * t), axes="t", unit="V", label="First")
    d.add_value("b", np.cos(6 * t), axes="t", unit="V", label="Second")
    d.plot = {"kind": "curve", "values": ["a", "b"]}
    d.save(viewer.data / "legend.lbd")
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "legend.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])"), first


def test_dragging_the_legend_moves_it_and_undo_puts_it_back(viewer, new_page):
    page, fig, first = open_figure(viewer, new_page)
    box = first["spec"]["legend_box"]["box"]
    img = fig.locator(".figure img").bounding_box()
    x = img["x"] + (box[0] + box[2] / 2) * img["width"]
    y = img["y"] + (box[1] + box[3] / 2) * img["height"]

    def drag():
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - 40, y + 50, steps=5)
        expect(fig.locator(".legend-drag")).to_be_visible()
        page.mouse.up()

    moved = rendered(page, drag)["spec"]["legend_box"]["box"]
    assert abs((moved[0] - box[0]) * img["width"] + 40) < 6
    assert abs((moved[1] - box[1]) * img["height"] - 50) < 6
    position = section(fig, "Style").get_by_role("group", name="Legend").locator("[data-common='legend-position']")
    expect(position.get_by_role("button", name=re.compile("^Legend position: back to"))).to_be_visible()   # kwargs.legend.bbox_to_anchor, set by the drag
    back = rendered(page, lambda: fig.get_by_role("group", name="View").get_by_role("button", name="Undo").click())
    assert back["spec"]["legend_box"]["box"] == box


def test_the_curves_section_links_to_the_legend_row(viewer, new_page):
    page, fig, _ = open_figure(viewer, new_page)
    section(fig, "Curves").get_by_role("button", name="Legend: place and show → Style").click()
    expect(fig.locator("details.fold-card", has_text="Preset or the file's style")).to_have_attribute("open", "")
    expect(fig.get_by_role("group", name="Legend")).to_be_in_viewport()
