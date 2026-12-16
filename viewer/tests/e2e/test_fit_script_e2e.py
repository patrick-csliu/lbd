"""Plan 42 in the Fit tab: a user's fit script with settings of its own and complex values, fitted on the scatter plot
(the circle drawn through its points), the same fit on the curves, saved and opened again."""

import os
from pathlib import Path

import lbd
import numpy as np
import pytest
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import frames
from test_fit_tab_e2e import CALL_MS, FIT, every, numbers

from lbd_viewer import analysis_tab

F = np.linspace(4.9e9, 5.1e9, 301)
CENTRES = np.array([4.98e9, 5.0e9, 5.02e9])
SCRIPT = '''"""Resonance"""
import numpy as np

values = "complex"
titles = {"q_k": "Q", "width": "Width"}
units = {"centre": "x", "width": "x"}
settings = {
    "turned": {"title": "Turned", "default": False, "help": "The line turns the phase"},
    "shape": {"title": "Shape", "choices": {"full": "Full dip", "half": "Half dip"}, "default": "full"},
}

def model(x, size, q_k, centre, *, turned, shape):
    depth = 0.8 if shape == "half" else 1.6
    z = 1 - depth / (1 + 2j * 1e3 * q_k * (x / centre - 1))
    return size * z * (1j if turned else 1)

def guess(x, values):
    return {"size": abs(values[0]), "q_k": 0.2, "centre": x[np.argmax(abs(values - values[0]))]}

def derived(q_k, centre):
    return {"width": centre / q_k / 1e3}
'''


@pytest.fixture
def circles(viewer, new_page, tmp_path):
    """A file of resonances over a swept axis, opened as a scatter plot, and the script in the plugin's settings."""
    viewer.state.plugins.use_options(dev_folders=[FIT])
    script = tmp_path / "circle.py"
    script.write_text(SCRIPT, encoding="utf-8")
    plugins = viewer.state.plugins
    plugins.settings.write(plugins.get("lbd-fit").manifest, {"scripts": [str(script)]})
    rng = np.random.default_rng(2)
    z = np.stack([1.5 * (1 - 0.8 / (1 + 2j * 300 * (F / c - 1))) for c in CENTRES])
    d = lbd.Dataset(title="Circles")
    d.add_axis("B", np.arange(3.0), unit="T")
    d.add_axis("f", F, unit="Hz", label="Frequency")
    d.add_value("S", z + 0.01 * (rng.standard_normal(z.shape) + 1j * rng.standard_normal(z.shape)), axes=["B", "f"], unit="V")
    d.plot = {"kind": "scatter", "values": ["S"], "complex": "iq", "color": "B", "all": ["f"]}
    d.save(viewer.data / "circles.lbd")

    def opened(page=None):
        page = page or new_page("Explore")
        frames(page, lambda: row(page, "circles.lbd").dblclick())
        page.get_by_role("tab", name="Fit", exact=True).click()
        return page, page.locator(".analysis-tab")

    yield opened, script
    plugins.settings.write(plugins.get("lbd-fit").manifest, {"scripts": []})


def shot(page, name):
    """A picture of the page for whoever looks (LBD_SHOTS: a folder)."""
    if os.environ.get("LBD_SHOTS"):
        page.screenshot(path=str(Path(os.environ["LBD_SHOTS"]) / f"{name}.png"))


def test_a_script_with_settings_is_fitted_on_the_scatter_plot(circles):
    opened, script = circles
    page, tab = opened()
    expect(tab.get_by_label("Fit along")).to_have_value("f")                             # the longest axis
    expect(tab).to_contain_text("I/Q plane shows complex ones", timeout=CALL_MS)          # a built-in model can't
    tab.get_by_label("Model").select_option(label="circle.py")
    expect(tab.get_by_label("Shape")).to_be_visible(timeout=CALL_MS)                      # its own fields
    expect(tab.get_by_label("Turned")).to_be_visible()
    tab.get_by_label("Shape").select_option(label="Half dip")
    expect(numbers(tab, "Width")).to_be_visible(timeout=CALL_MS)
    expect(tab.get_by_role("button", name="Hold Q at this value")).to_be_visible()
    expect(tab.get_by_role("button", name="Hold Width at this value")).to_have_count(0)   # worked out, not fitted
    shot(page, "start")
    tab.get_by_role("button", name="All 3 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(every(tab)).to_contain_text("3 found", timeout=CALL_MS)
    expect(page.get_by_label("Show fit")).to_be_checked()
    shot(page, "scatter")
    page.get_by_label("Show data").uncheck()                                              # the circles alone
    page.wait_for_timeout(700)
    shot(page, "alone")
    page.get_by_label("Show data").check()
    tab.get_by_role("button", name="Save in file…").click()
    page.get_by_role("dialog").get_by_role("button", name="Save", exact=True).click()
    expect(tab.get_by_role("region", name="Every curve")).to_contain_text("Saved in the file", timeout=CALL_MS)

    # the same fit on the curves, in any form
    plot = page.get_by_label("Plot type").first
    frames(page, lambda: plot.select_option("curve"))
    expect(every(tab)).to_contain_text("3 found", timeout=CALL_MS)
    page.wait_for_timeout(700)
    shot(page, "curves")

    # opened again: the model and its settings are those it was made with
    analysis_tab.store().forget_all()
    page.reload()
    page, tab = opened(page)
    expect(every(tab)).to_contain_text("3 found", timeout=CALL_MS)
    expect(tab.get_by_label("Model").locator("option:checked")).to_have_text("circle.py")
    expect(tab.get_by_label("Shape").locator("option:checked")).to_have_text("Half dip", timeout=CALL_MS)

    # a script edited meanwhile has its new fields when the window comes back
    script.write_text(SCRIPT.replace('"title": "Turned"', '"title": "Phase turned"'), encoding="utf-8")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(tab.get_by_label("Phase turned")).to_be_visible(timeout=CALL_MS)
