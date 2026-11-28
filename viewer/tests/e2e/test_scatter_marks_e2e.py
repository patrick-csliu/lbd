"""A call placed by clicking on a Scatter plot (plan 26, F-2200; plan 28a D1): the scatter's answer says where
its axes are, so the click becomes a position in the file's numbers."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_annotations_section_e2e import click_at
from test_histogram_e2e import rendered


def readout(viewer):
    d = lbd.Dataset("readout")
    d.add_axis("shot", np.arange(200.0))
    d.add_axis("prep", [0.0, 1.0], elements=["g", "e"])
    rng = np.random.default_rng(3)
    centres = np.array([[1.0 + 1.0j], [-1.0 - 0.5j]]) * 1e-3
    d.add_value("IQ", centres + (rng.normal(size=(2, 200)) + 1j * rng.normal(size=(2, 200))) * 2e-4,
                axes=["prep", "shot"], unit="V", label="Signal")
    d.plot = {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}
    d.save(viewer.data / "readout.lbd")


def test_a_line_placed_by_clicking_on_a_scatter_is_in_the_file_numbers(viewer, new_page):
    readout(viewer)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "readout.lbd").dblclick())
    assert set(first["spec"]["shown"]) >= {"x", "y"}
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    ann = section(fig, "Annotations")
    ann.get_by_role("button", name="│ line").click()
    expect(ann.get_by_role("status")).to_contain_text("Click where the vertical line goes")
    answer = rendered(page, lambda: click_at(page, fig, first, 0.5e-3, 0.0))         # the file's numbers (V)
    call = answer["spec"]["calls"][0]
    assert call["method"] == "axvline" and abs(call["args"][0] - 0.5e-3) < 2e-5
