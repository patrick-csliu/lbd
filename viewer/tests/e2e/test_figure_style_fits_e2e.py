"""The Figure page's Style section fits its panel (plan 29, item 6): as many columns as fit, each
at least about 20em; in a narrow place a setting's name is on its own line above its input and
chip, so the input gets the whole width; nothing is cut off at the panel's edge, the property
cycle's table included. The Styles page's rows keep name, input and chip on one line."""

import json
import re
from pathlib import Path

import numpy as np
import pytest
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered
from test_styles_page_e2e import open_styles

CREAM = json.loads((Path(__file__).parents[1] / "data" / "cream.lbd.json").read_text(encoding="utf-8"))

BOX = "e => { const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width} }"


def curves(viewer):
    d = lbd.Dataset("curves")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_axis("k", np.arange(3), label="Curve")
    d.add_value("v", np.array([np.sin(6 * t + k) for k in range(3)]).T, axes=["t", "k"], unit="V", label="Voltage")
    d.plot = {"kind": "curve"}
    d.style = {"rcparams": {"axes.prop_cycle": CREAM["rcparams"]["axes.prop_cycle"]}}
    d.save(viewer.data / "curves.lbd")


@pytest.mark.parametrize("width", [1440, 720])
def test_every_setting_of_the_style_section_lies_inside_the_panel(viewer, new_page, width):
    curves(viewer)
    page = new_page("Figure")
    page.set_viewport_size({"width": 1440, "height": 900})
    rendered(page, lambda: row(page, "curves.lbd").dblclick())
    page.set_viewport_size({"width": width, "height": 900})        # a half window: the files' list folds away
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    common = section(fig, "Style").locator(".style-common")
    expect(common.locator(".cycle-table tr.cycle-entry")).to_have_count(6)       # the cream cycle, whole
    panel = common.evaluate(BOX)
    em = common.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
    fields = common.locator(".style-field")
    assert fields.count() > 10
    for i in range(fields.count()):
        f = fields.nth(i)
        f.scroll_into_view_if_needed()
        name = f.locator(".style-field-name").evaluate(BOX)
        control = f.locator(".style-field-control").evaluate(BOX)
        what = f.get_attribute("data-common")
        box = f.evaluate(BOX)
        assert box["right"] <= panel["right"] + 0.5, what                       # not cut off sideways
        assert name["top"] - box["top"] < 12, what      # not stretched beside a taller one (the cycle)
        assert control["right"] <= panel["right"] + 0.5, what
        inputs = f.locator(".style-field-control > input, .style-field-control > select")
        if inputs.count():
            assert inputs.first.evaluate(BOX)["width"] >= 8 * em - 0.5, what    # not a sliver
        # the name and the input don't overlap: side by side or one above the other
        assert name["right"] <= control["left"] + 0.5 or name["bottom"] <= control["top"] + 0.5, what
    table = common.locator(".cycle-scroll").evaluate(BOX)
    assert table["right"] <= panel["right"] + 0.5
    # the table's cells all show in the panel: nothing needs a sideways scroll
    assert common.locator(".cycle-scroll").evaluate("e => e.scrollWidth <= e.clientWidth + 1")


def test_the_styles_page_keeps_name_input_and_chip_on_one_line(cfg, viewer, new_page):
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page)
    f = page.locator(".style-field[data-common='font-size']")
    name, control, chip = (f.locator(s).evaluate(BOX) for s in (".style-field-name", ".style-field-control", ".src-chip"))
    assert abs(name["top"] - control["top"]) < 12 and abs(chip["top"] - control["top"]) < 12
    assert name["right"] <= control["left"] <= control["right"] <= chip["left"]
    expect(f.locator(".style-field-control input")).to_have_attribute("placeholder", re.compile("10"))
