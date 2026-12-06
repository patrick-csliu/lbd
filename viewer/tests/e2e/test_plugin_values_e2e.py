"""Plan 35 §9 in a real browser, with LBD's test plugin's straight line (tests/plugins/lbd-demo,
`line_fit`): its line drawn over the data, each value it makes opened as a panel of its own, a result
plotted as a panel (Plot), Keep in file (asked first), and with sliders a run at every slider
position. (The server's side: viewer/tests/test_plugin_values.py.)"""

import h5py
import lbd
import numpy as np
from pageui import row, toast
from playwright.sync_api import expect
from test_explore_e2e import explore, frames, sweep  # noqa: F401  (fixtures)
from test_panels_e2e import panels, shown
from test_plugin_explore_e2e import CALL_MS, drawn_and_hidden, processing

DEMO = "LBD Demo"


def run_line(page, everywhere: bool = False):
    card = processing(page).get_by_role("group", name="Demo straight line")
    if everywhere:
        card.get_by_label("At every slider position").check()
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done:", timeout=CALL_MS)
    return card


def test_a_runs_values_draw_over_the_data_open_as_panels_and_are_kept(demo_viewer, sweep, new_page):  # noqa: F811
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    card = run_line(page)
    expect(card).to_contain_text("Done: 5 of 5 rows")
    expect(card.get_by_label("At every slider position")).to_have_count(0)        # no slider here
    ((drawn, hidden),) = drawn_and_hidden(page, card, [".explore-overlay"])       # the line, dashed over the data
    assert drawn != hidden
    card.get_by_role("button", name="Show on plot").click()

    # Keep in file: asked first, then in the file's part for the plugin
    path = demo_viewer.data / "sweep.lbd"
    card.get_by_role("button", name="Keep in file…").click()
    dialog = page.get_by_role("dialog", name=f"{DEMO}: keep its results in sweep.lbd?")
    expect(dialog).to_contain_text("6 values over the file's axes", timeout=CALL_MS)
    assert lbd.plugin_data(path, "lbd-demo") is None
    dialog.get_by_role("button", name="Keep").click()
    expect(toast(page, f"{DEMO}: its results are kept in sweep.lbd.")).to_be_visible()
    with h5py.File(path, "r") as f:
        assert f["plugins/lbd-demo/slope"].attrs["axes"] == "power"

    # each value, and each result (Plot), opens as a panel of its own
    opens = card.get_by_role("group", name="Open as a panel")
    expect(opens.get_by_role("button")).to_have_text(["Straight line", "Residuals"])
    frames(page, lambda: opens.get_by_role("button", name="Residuals").click())
    expect(panels(page)).to_have_count(2)
    expect(shown(page).locator(".panel-title .panel-name").nth(1)).to_contain_text("Residuals")
    frames(page, lambda: shown(page).locator(".panel-title").first.click())      # the data's panel again (opened anew: its file changed)
    card = run_line(page)
    frames(page, lambda: card.locator("thead th", has_text="Slope").get_by_role("button", name="Plot").click())
    expect(panels(page)).to_have_count(3)
    expect(shown(page).locator(".panel-title .panel-name").nth(2)).to_contain_text("Slope")


def test_with_sliders_a_run_at_every_position_holds_every_swept_axis(demo_viewer, new_page):
    d = lbd.Dataset(title="cube")
    d.add_axis("B", np.array([0.0, 1.0, 2.0]))
    d.add_axis("power", np.array([-20.0, -10.0]))
    d.add_axis("t", np.arange(20.0))
    d.add_value("v", np.arange(3.0)[:, None, None] * np.arange(20.0)[None, None, :] + np.zeros((3, 2, 20)),
                axes=["B", "power", "t"])
    d.plot = {"kind": "curve", "x": "t", "series": "power"}
    d.save(demo_viewer.data / "cube.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "cube.lbd").dblclick())
    card = run_line(page, everywhere=True)
    expect(card).to_contain_text("Done: 6 of 6 rows")
    expect(card.locator(".plugin-analysis-table tbody tr")).to_have_count(2)        # those at the slider shown
    expect(card).to_contain_text("6 rows in all, at 3 slider positions")
    frames(page, lambda: card.locator("thead th", has_text="Slope").get_by_role("button", name="Plot").click())
    expect(panels(page)).to_have_count(2)


def test_an_analysis_naming_its_results_shows_one_line_per_result(demo_viewer, new_page):
    """results = "from_function" (the demo's polynomial), one trace: name, value ± error, unit,
    the held-fixed mark and Plot per result; the summary (R²) and the points below."""
    d = lbd.Dataset(title="one")
    d.add_axis("B", np.array([0.0, 1.0]))
    d.add_axis("t", np.arange(20.0), unit="s")
    d.add_value("v", np.array([1.0, 2.0])[:, None] * np.arange(20.0)[None, :] ** 2, axes=["B", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "none", "index": {"B": 0}}       # one trace, B on a slider
    d.save(demo_viewer.data / "one.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "one.lbd").dblclick())
    card = processing(page).get_by_role("group", name="Demo polynomial")
    card.get_by_label("Hold c0 at 0").select_option("true")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done:", timeout=CALL_MS)
    table = card.get_by_role("table", name="Results")
    expect(table.locator("tbody th")).to_have_text(["c0", "c1", "c2"])
    expect(table.locator("tbody tr").first).to_contain_text("fixed")
    expect(table.locator("tbody tr").nth(2)).to_contain_text("V/s^2")
    expect(card.get_by_role("list", name="Summary")).to_contain_text("r_squared = 1")
    expect(card.get_by_role("list", name="Summary")).to_contain_text("20 points")
    frames(page, lambda: table.locator("tbody tr").nth(2).get_by_role("button", name="Plot").click())
    expect(panels(page)).to_have_count(2)
    expect(shown(page).locator(".panel-title .panel-name").nth(1)).to_contain_text("c2")
