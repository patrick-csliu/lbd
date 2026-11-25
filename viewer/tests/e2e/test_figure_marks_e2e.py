"""Marks placed by clicking on the Figure page (plan 26, F-2200): where a plot type can't take a
click (its figure doesn't say where its axes are), the Add buttons say why instead of waiting for a
click that does nothing; where it can, the click places the mark."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_annotations_section_e2e import click_at
from test_histogram_e2e import rendered


def readout(viewer):
    d = lbd.Dataset("readout")
    d.add_axis("prep", [0.0, 1.0], label="Prepared")
    d.add_axis("shot", np.arange(200.0), label="Shot")
    rng = np.random.default_rng(1)
    d.add_value("IQ", rng.normal(size=(2, 200)) + 1j * rng.normal(size=(2, 200)), axes=["prep", "shot"], unit="V")
    d.plot = {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}
    d.save(viewer.data / "readout.lbd")


def test_a_vertical_line_on_a_scatter_plot_is_placed_or_says_why(viewer, new_page):
    readout(viewer)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "readout.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    ann = section(fig, "Annotations")
    add = ann.get_by_role("button", name="│ line", exact=True)
    shown = first["spec"].get("shown") or {}
    if not (shown.get("x") and shown.get("y")):
        # the plot type's figure doesn't give its axes yet: said, not a silent wait
        expect(add).to_be_disabled()
        expect(add).to_have_attribute("title", "Marks can't be placed by clicking on this plot type: add them with Edit as JSON…")
        return
    add.click()
    f = first["spec"]["frame"]
    x = (f["xlim"][0] + f["xlim"][1]) / 2
    answer = rendered(page, lambda: click_at(page, fig, first, x, (f["ylim"][0] + f["ylim"][1]) / 2))
    assert answer["spec"]["annotations"][0]["mark"] == "vline"
