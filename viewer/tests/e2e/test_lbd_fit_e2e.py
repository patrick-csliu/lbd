"""Plan 35 §9 and §18, with the example plugin lbd-fit (examples/plugins/lbd-fit) loaded for
development: its status item shows "Not fitted: N" (a count LBD makes from a Library search),
and its box the counts "Not fitted yet" and "Fit failed" and the plugin's rows; its setting "Your
fit scripts" is a list of files, each chosen with Choose…, and the status item's rows follow the
saved setting."""

import re
from pathlib import Path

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
    page = new_page("Explore")

    item = page.locator(".status-bar .plugin-status", has_text="Not fitted")
    expect(item).to_have_text(re.compile(r"^Not fitted: [1-9]\d*$"), timeout=CALL_MS)   # no file has fit metadata
    item.click()
    box = page.get_by_role("dialog", name="Fitting")
    counts = box.get_by_role("region", name="Files in the Library")
    expect(counts.locator(".plugin-status-row")).to_have_count(2)
    expect(counts.get_by_role("button", name="Not fitted yet")).to_be_visible()
    expect(counts.locator(".plugin-status-row", has_text="Fit failed").locator(".plugin-status-count")).to_have_text("0")
    state = box.get_by_role("region", name="State")
    expect(state.locator("tr", has_text="Built-in models")).to_contain_text("10", timeout=CALL_MS)
    expect(state.locator("tr", has_text="Your fit scripts")).to_contain_text("0")
    expect(box.get_by_role("button", name="Propose fit metadata…")).to_be_visible()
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


def test_a_curve_is_fitted_in_explore_with_the_models_parameters_and_the_goodness_of_fit(viewer, new_page):
    """Explore → Processing → Analysis → Fit a curve: one line per parameter, named by the model
    (with Held fixed, marked fixed), R² and the reduced χ² below, the fit drawn over the data, and a
    button per value that shows it alone, named after it."""
    import lbd
    import numpy as np
    from pageui import row
    from test_explore_e2e import frames
    from test_panels_e2e import panels, shown
    from test_plugin_explore_e2e import drawn_and_hidden, processing

    viewer.state.plugins.use_options(dev_folders=[FIT])
    x = np.linspace(0.0, 10.0, 201)
    d = lbd.Dataset(title="One peak")
    d.add_axis("t", x, unit="s")
    d.add_value("v", 0.3 + 2.0 * np.exp(-0.5 * ((x - 4.0) / 0.7) ** 2), axes="t", unit="V")
    d.plot = {"kind": "curve", "x": "t"}
    d.save(viewer.data / "peak.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "peak.lbd").dblclick())
    card = processing(page).get_by_role("group", name="Fit a curve")
    card.get_by_label("Model").select_option("gaussian")
    card.get_by_text("More").click()
    card.get_by_label("Held fixed").fill("offset = 0.3")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done:", timeout=CALL_MS)
    table = card.get_by_role("table", name="Results")
    expect(table.locator("tbody th")).to_have_text(["amplitude", "centre", "sigma", "offset"])
    expect(table.locator("tbody tr").nth(3)).to_contain_text("fixed")
    expect(table.locator("tbody tr").nth(1)).to_contain_text("4")
    expect(card.get_by_role("list", name="Summary")).to_contain_text("r_squared = 1")
    expect(card.get_by_role("list", name="Summary")).to_contain_text("201 points")
    values = card.get_by_role("group", name="Its values")
    expect(values.get_by_role("button")).to_have_text(["Show the fitted curve alone", "Show the residuals (data − fit) alone"])

    # review B7: the fit drawn dashed over the data, and the fitted curve alone as a panel
    ((drawn, hidden),) = drawn_and_hidden(page, card, [".explore-overlay"])
    assert drawn != hidden
    card.get_by_role("button", name="Show on plot").click()
    frames(page, lambda: values.get_by_role("button", name="Show the fitted curve alone").click())
    expect(panels(page)).to_have_count(2)
    expect(shown(page).locator(".panel-title .panel-name").nth(1)).to_contain_text("fitted curve")


def test_in_a_sweep_plot_this_parameter_opens_it_over_the_swept_axis(viewer, new_page):
    """Review B7: Fit a curve over a sweep; Plot this parameter opens the parameter (here the
    centre, one per trace) as a panel of its own."""
    import lbd
    import numpy as np
    from pageui import row
    from test_explore_e2e import frames
    from test_panels_e2e import panels, shown
    from test_plugin_explore_e2e import processing

    viewer.state.plugins.use_options(dev_folders=[FIT])
    x = np.linspace(0.0, 10.0, 201)
    centres = np.array([3.0, 4.0, 5.0])
    d = lbd.Dataset(title="Peaks")
    d.add_axis("B", np.array([0.0, 1.0, 2.0]), unit="T")
    d.add_axis("t", x, unit="s")
    d.add_value("v", 0.3 + 2.0 * np.exp(-0.5 * ((x[None, :] - centres[:, None]) / 0.7) ** 2), axes=["B", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "B"}
    d.save(viewer.data / "peaks.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "peaks.lbd").dblclick())
    card = processing(page).get_by_role("group", name="Fit a curve")
    card.get_by_label("Model").select_option("gaussian")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done: 3 of 3 rows", timeout=CALL_MS)
    table = card.get_by_role("table", name="Results")
    expect(table.locator("tbody th").nth(1)).to_have_text("centre")
    frames(page, lambda: table.locator("tbody tr").nth(1).get_by_role("button", name="Plot this parameter").click())
    expect(panels(page)).to_have_count(2)
    expect(shown(page).locator(".panel-title .panel-name").nth(1)).to_contain_text("centre")

def test_your_fit_scripts_are_offered_in_model_beside_the_built_in_models(viewer, new_page, tmp_path):
    """Review A1: each script of the setting Your fit scripts is a choice of Model, by its file name,
    after the built-in models; chosen, the fit has the script's parameters."""
    import lbd
    import numpy as np
    from pageui import row
    from test_explore_e2e import frames
    from test_plugin_explore_e2e import processing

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
    card = processing(page).get_by_role("group", name="Fit a curve")
    model = card.get_by_label("Model")
    expect(model.locator("option").last).to_have_text("rise.py")
    expect(model.locator("option").nth(1)).to_have_text("Line")                 # after "(Gaussian)", the default
    model.select_option(label="rise.py")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done:", timeout=CALL_MS)
    expect(card.get_by_role("table", name="Results").locator("tbody th")).to_have_text(["amplitude", "rate"])
