"""Plan 30e step 3a in a real browser, with LBD's test plugin (tests/plugins/lbd-demo, loaded as with
`--plugin-dev`): its operation after LBD's in + Add operation, its value form in Complex values,
its analyses under Processing → Analysis (Run, the results table, Save as .lbd). Without the
plugin, Explore is as before: no Analysis block, no other operations."""

import lbd
import numpy as np
from pageui import row, toast
from playwright.sync_api import Page, expect
from test_explore_e2e import explore, frames, sweep  # noqa: F401  (fixtures)
from test_operations_e2e import add, ops

CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def processing(page: Page):
    return explore(page).locator('[data-fold="processing"]')


def test_without_plugins_explore_is_as_before(sweep, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    expect(ops(page)).to_be_visible()
    expect(processing(page).locator(".plugin-analysis")).to_have_count(0)
    ops(page).get_by_role("button", name="+ Add operation ▾").click()
    menu = page.locator(".context-menu")
    expect(menu.get_by_role("menuitem", name="Smooth", exact=True)).to_be_visible()
    expect(menu.get_by_role("menuitem", name="Demo offset (LBD Demo)")).to_have_count(0)


def test_a_plugin_operation_runs_and_an_analysis_gives_its_table(demo_viewer, sweep, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    ops(page).get_by_role("button", name="+ Add operation ▾").click()
    with page.expect_response(lambda r: r.url.endswith("/render") and r.ok, timeout=CALL_MS):
        page.locator(".context-menu").get_by_role("menuitem", name="Demo offset (LBD Demo)").click()
    expect(ops(page)).to_contain_text("The plot shows v + offset", timeout=CALL_MS)
    li = ops(page).locator(".op-list li").first
    expect(li).to_contain_text("(LBD Demo)")
    expect(li.get_by_role("textbox", name="Offset")).to_be_visible()                     # its form, from its parameters

    card = processing(page).get_by_role("group", name="Demo peak fit")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done: 5 of 5 rows", timeout=CALL_MS)
    expect(card.locator(".plugin-analysis-table tbody tr")).to_have_count(5)
    expect(card.locator(".plugin-analysis-table thead")).to_contain_text("Centre")
    card.get_by_role("button", name="Save as .lbd").click()               # no Save dialog here: the name suggested
    expect(toast(page, "Saved")).to_be_visible(timeout=CALL_MS)
    saved = [p for p in demo_viewer.data.glob("sweep – *.lbd")]
    assert len(saved) == 1
    f = lbd.load(saved[0])
    assert f.values["centre"].data.shape == (5,) and "derived_from" in f.meta


def test_a_slow_analysis_on_a_map_can_be_stopped(demo_viewer, new_page):
    d = lbd.Dataset(title="rows")
    d.add_axis("k", np.arange(400.0))
    d.add_axis("x", np.arange(20.0))
    d.add_value("v", np.ones((400, 20)), axes=["k", "x"])
    d.plot = {"kind": "heatmap", "x": "x", "y": "k"}
    d.save(demo_viewer.data / "rows.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "rows.lbd").dblclick())
    card = processing(page).get_by_role("group", name="Demo slow count")
    card.get_by_label("Wait per row").fill("0.05")
    card.get_by_label("Wait per row").press("Enter")
    card.get_by_role("button", name="Run").click()
    expect(card.get_by_role("button", name="Stop")).to_be_visible(timeout=CALL_MS)
    expect(card.locator(".plugin-analysis-table tbody tr").nth(2)).to_be_visible(timeout=CALL_MS)
    card.get_by_role("button", name="Stop").click()
    expect(card).to_contain_text("Stopped", timeout=CALL_MS)
    expect(card.get_by_role("button", name="Run")).to_be_visible()


def test_a_plugin_value_form_is_in_explores_complex_values(demo_viewer, new_page):
    d = lbd.Dataset(title="iq")
    d.add_axis("t", np.linspace(0, 1, 11))
    d.add_value("z", (1 + 2j) * np.ones(11), axes="t")
    d.plot = {"kind": "curve", "x": "t"}
    d.save(demo_viewer.data / "iq.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "iq.lbd").dblclick())
    choice = explore(page).get_by_label("Complex values")
    expect(choice.locator("option", has_text="Demo |value|²")).to_have_count(1)
    frames(page, lambda: choice.select_option(label="Demo |value|²"))   # drawn with the plugin's numbers
    expect(choice).to_have_value("lbd-demo:magnitude_squared")
    expect(explore(page).locator(".explore-error, .plot-problem")).to_have_count(0)
