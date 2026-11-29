"""The slider's box on a frequency axis is in the unit the plots show (GHz), and takes a typed value
in it (plan 26, F-1411: it showed 5000100000 Hz while the axes said GHz)."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def test_the_slider_box_is_in_the_unit_shown(viewer, new_page):
    d = lbd.Dataset("map")
    d.add_axis("freq", np.linspace(4.99e9, 5.01e9, 21), unit="Hz", label="Frequency")
    d.add_axis("power", np.linspace(-60.0, 0.0, 7), unit="dBm", label="Power")
    d.add_value("S", np.ones((21, 7)), axes=["freq", "power"], unit="V", label="Signal")
    d.plot = {"kind": "curve", "values": ["S"], "x": "power", "series": "none", "index": {"freq": 10}}
    d.save(viewer.data / "map.lbd")
    page = new_page("Figure")
    rendered(page, lambda: row(page, "map.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    box = section(fig, "Data").get_by_label("Frequency value")
    expect(box).to_have_value("5")
    expect(fig.locator(".slice-value")).to_contain_text("GHz")
    answer = rendered(page, lambda: (box.fill("4.991"), box.press("Enter")))
    assert answer["spec"]["index"]["freq"] == 1                                   # 4.991 GHz: the second point
    expect(box).to_have_value("4.991")
