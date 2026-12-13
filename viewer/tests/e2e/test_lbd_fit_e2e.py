"""Plan 35 §9 and §18, with the example plugin lbd-fit (examples/plugins/lbd-fit) loaded for
development: its status item shows "Fit failed: N" (a count LBD makes from a Library search),
and its box that count and the plugin's rows; its setting "Your
fit scripts" is a list of files, each chosen with Choose…, and the status item's rows follow the
saved setting."""

import re
from pathlib import Path

import lbd
from pageui import plugin_page
from playwright.sync_api import expect

from lbd_viewer import server

FIT = Path(__file__).resolve().parents[3] / "examples" / "plugins" / "lbd-fit"
CALL_MS = 60_000                       # the plugin's first call starts its process (scipy loads)

SCRIPT = '''import numpy as np
title = "Exponential rise"
def model(x, amplitude, rate):
    return amplitude * (1 - np.exp(-rate * x))
'''


def test_the_status_item_counts_and_the_fit_scripts_setting(viewer, new_page, tmp_path, monkeypatch):
    viewer.state.plugins.use_options(dev_folders=[FIT])
    script = tmp_path / "rise.py"
    script.write_text(SCRIPT, encoding="utf-8")
    monkeypatch.setattr(server, "native_pick_file_dialog", lambda folder: str(script))
    d = lbd.Dataset(title="A sweep whose fit failed for two curves")
    d.meta["fit"] = {"failed": 2}
    d.add_value("v", 1.0)
    d.save(viewer.data / "failed.lbd")
    page = new_page("Explore")

    # only what needs you is in the bar: files whose fit failed; not how many files aren't fitted
    item = page.locator(".status-bar .plugin-status", has_text="Fit failed")
    expect(item).to_have_text("Fit failed: 1", timeout=CALL_MS)
    expect(page.locator(".status-bar .plugin-status", has_text="Not fitted")).to_have_count(0)
    item.click()
    box = page.get_by_role("dialog", name="Fitting")
    counts = box.get_by_role("region", name="Files in the Library")
    expect(counts.locator(".plugin-status-row")).to_have_count(1)
    expect(counts.locator(".plugin-status-row", has_text="Fit failed").locator(".plugin-status-count")).to_have_text("1")
    state = box.get_by_role("region", name="State")
    expect(state.locator("tr", has_text="Built-in models")).to_contain_text("10", timeout=CALL_MS)
    expect(state.locator("tr", has_text="Your fit scripts")).to_contain_text("0")
    expect(box.get_by_role("button", name="Check your fit scripts")).to_be_visible()
    page.keyboard.press("Escape")

    own = plugin_page(page, "Fit")
    scripts = own.get_by_role("list", name="Your fit scripts")
    scripts.get_by_role("button", name="+ Add").click()
    scripts.get_by_role("button", name="Choose a file for Your fit scripts 1").click()
    expect(scripts.get_by_label("Your fit scripts 1", exact=True)).to_have_value(str(script))
    expect(own.locator(".src-chip.changed")).to_be_visible()                  # saved as the plugin's setting
    page.keyboard.press("Escape")

    item.click()                                                              # asked again after the save
    expect(page.get_by_role("dialog", name="Fitting").get_by_role("region", name="State")
           .locator("tr", has_text="Your fit scripts")).to_contain_text("1", timeout=CALL_MS)
    assert viewer.state.plugins.get_settings("lbd-fit")["values"]["scripts"] == [str(script)]


def test_your_fit_scripts_are_offered_in_model_beside_the_built_in_models(viewer, new_page, tmp_path):
    """Review A1: each script of the setting Your fit scripts is a choice of Model, by its file name,
    after the built-in models; chosen, the fit has the script's parameters."""
    import numpy as np
    from pageui import row
    from test_explore_e2e import frames

    viewer.state.plugins.use_options(dev_folders=[FIT])
    script = tmp_path / "rise.py"
    script.write_text(SCRIPT, encoding="utf-8")
    viewer.state.plugins.put_settings("lbd-fit", {"scripts": [str(script)]})
    x = np.linspace(0.0, 10.0, 101)
    d = lbd.Dataset(title="Rise")
    d.add_axis("t", x, unit="s")
    d.add_value("v", 3.0 * (1 - np.exp(-0.8 * x)), axes="t", unit="V")
    d.plot = {"kind": "curve", "x": "t"}
    d.save(viewer.data / "rise.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "rise.lbd").dblclick())
    page.get_by_role("tab", name="Fit", exact=True).click()
    tab = page.locator(".analysis-tab")
    model = tab.get_by_label("Model")
    expect(model.locator("option").last).to_have_text("rise.py", timeout=CALL_MS)
    expect(model.locator("option").first).to_have_text("Gaussian")
    model.select_option(label="rise.py")
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.found")).to_be_visible(timeout=CALL_MS)
    expect(tab.get_by_role("table", name="Numbers").locator("th")).to_have_text(["amplitude", "rate"])
