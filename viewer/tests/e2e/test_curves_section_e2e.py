"""The Curves section of the Figure page (plan 20a §12, 20.20; the view's `lines`, plan 28a; CurvesSection.tsx): a row per curve
drawn, with its colour, legend name, line and marker; empty takes the style's."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def family(viewer):
    d = lbd.Dataset("family")
    t = np.linspace(0, 1, 40)
    p = np.array([-60.0, -30.0, 0.0])
    d.add_axis("p", p, unit="dBm", label="Power")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.outer(1 + p / 100, np.sin(6 * t)), axes=["p", "t"], unit="V", label="Signal")
    d.plot = {"kind": "curve", "series": "p"}
    d.save(viewer.data / "family.lbd")
    return viewer.data / "family.lbd"


def test_a_row_per_curve_and_a_change_goes_to_that_curve(viewer, new_page):
    path = family(viewer)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "family.lbd").dblclick())
    assert [c["label"] for c in first["spec"]["drawn_curves"]] == ["Power = −60 dBm", "Power = −30 dBm", "Power = 0 dBm"]
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    curves = section(fig, "Curves")
    expect(curves.locator(".curve-row")).to_have_count(3)
    expect(fig.locator("details.figure-section summary", has_text="Curves")).to_contain_text("3 curves")
    middle = curves.get_by_role("group", name="Curve Power = −30 dBm")
    answer = rendered(page, lambda: middle.get_by_label("Line of Power = −30 dBm").select_option("--"))
    assert answer["spec"]["lines"] == [{"value": "v", "index": 1, "linestyle": "--"}]
    answer = rendered(page, lambda: middle.get_by_label("Legend name of Power = −30 dBm").fill("at -30"))
    assert answer["spec"]["lines"] == [{"value": "v", "index": 1, "linestyle": "--", "label": "at -30"}]
    assert "at -30" in answer["svg"]
    middle.get_by_role("button", name="Change the colour of Power = −30 dBm").click()
    answer = rendered(page, lambda: middle.get_by_role("textbox", name="Colour of Power = −30 dBm").fill("tab:red"))
    assert answer["spec"]["drawn_curves"][1]["color"] == "#d62728"
    expect(fig.locator("details.figure-section summary", has_text="Curves")).to_contain_text("1 changed")
    answer = rendered(page, lambda: middle.get_by_label("Line of Power = −30 dBm").select_option(""))
    assert answer["spec"]["lines"] == [{"value": "v", "index": 1, "label": "at -30", "color": "tab:red"}]
    page.get_by_role("group", name="View").get_by_role("button", name="Save view").click()
    page.wait_for_timeout(500)
    assert lbd.load(path).plot["lines"] == [{"value": "v", "index": 1, "label": "at -30", "color": "tab:red"}]
