"""Plan 30e step 3a in a real browser, with LBD's test plugin (tests/plugins/lbd-demo, loaded as with
`--plugin-dev`): its operation after LBD's in + Add operation, its value form in Complex values,
its analyses under Processing → Analysis (Run, the results table, Save as .lbd). Without the
plugin, Explore is as before: no Analysis block, no other operations."""

import lbd
import numpy as np
from pageui import row, toast
from playwright.sync_api import Page, expect
from test_explore_e2e import at, explore, frames, sweep  # noqa: F401  (fixtures)
from test_operations_e2e import add, ops
from test_reading_e2e import cursor_answer

CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def processing(page: Page):
    return explore(page).locator('[data-fold="processing"]')


def analysis(page: Page, title: str):
    """The analysis's card, added to the panel from + Add analysis if it isn't there."""
    card = processing(page).get_by_role("group", name=title, exact=True)
    if not card.count():
        processing(page).get_by_role("button", name="+ Add analysis ▾").click()
        page.locator(".context-menu").get_by_role("menuitem", name=title).click()
    expect(card).to_be_visible()
    return card


def test_without_plugins_explore_is_as_before(sweep, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    expect(ops(page)).to_be_visible()
    expect(processing(page).locator(".plugin-analysis")).to_have_count(0)
    ops(page).get_by_role("button", name="+ Add operation ▾").click()
    menu = page.locator(".context-menu")
    expect(menu.get_by_role("menuitem", name="Smooth", exact=True)).to_be_visible()
    expect(menu.get_by_role("menuitem", name="Demo offset LBD Demo")).to_have_count(0)


def test_a_plugin_operation_runs_and_an_analysis_gives_its_table(demo_viewer, sweep, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    ops(page).get_by_role("button", name="+ Add operation ▾").click()
    with page.expect_response(lambda r: r.url.endswith("/render") and r.ok, timeout=CALL_MS):
        page.locator(".context-menu").get_by_role("menuitem", name="Demo offset LBD Demo").click()
    expect(ops(page)).to_contain_text("The plot shows v + offset", timeout=CALL_MS)
    li = ops(page).locator(".op-list li").first
    expect(li).to_contain_text("(LBD Demo)")
    expect(li.get_by_role("textbox", name="Offset")).to_be_visible()                     # its form, from its parameters

    card = analysis(page, "Demo peak fit")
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
    card = analysis(page, "Demo slow count")
    card.get_by_label("Wait per row").fill("0.05")
    card.get_by_label("Wait per row").press("Enter")
    card.get_by_role("button", name="Run").click()
    expect(card.get_by_role("button", name="Stop")).to_be_visible(timeout=CALL_MS)
    expect(card.locator(".plugin-analysis-table tbody tr").nth(2)).to_be_visible(timeout=CALL_MS)
    card.get_by_role("button", name="Stop").click()
    expect(card).to_contain_text("Stopped", timeout=CALL_MS)
    expect(card.get_by_role("button", name="Run")).to_be_visible()


def canvas_picture(page: Page, which: str) -> str:
    """What a canvas of Explore shows now (`.explore-overlay`, the cut above or beside a map)."""
    return explore(page).locator(which).evaluate("c => c.toDataURL()")


def ridge(folder):
    """A map whose columns' largest values lie on a line, k = x / 2 (and each row's at x = 2k)."""
    d = lbd.Dataset(title="ridge")
    d.add_axis("k", np.arange(10.0))
    d.add_axis("x", np.arange(20.0))
    d.add_value("v", -(np.arange(10.0)[:, None] - np.arange(20.0)[None, :] / 2) ** 2, axes=["k", "x"])
    d.plot = {"kind": "heatmap", "x": "x", "y": "k"}
    d.save(folder / "ridge.lbd")


def drawn_and_hidden(page: Page, card, canvases):
    """Each canvas's picture with the run shown, then hidden: (shown, hidden) per canvas."""
    shown = [canvas_picture(page, c) for c in canvases]
    card.get_by_role("button", name="Hide on plot").click()
    page.wait_for_timeout(200)
    hidden = [canvas_picture(page, c) for c in canvases]
    return list(zip(shown, hidden))


def test_an_analysis_of_a_map_draws_its_curves_in_cursor_1s_cut(demo_viewer, new_page):
    """Along x on a map: marks on the map at their rows, each row's curves in the cut above the map
    through cursor 1's row; across the traces: marks at their columns, curves in the cut beside."""
    ridge(demo_viewer.data)
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "ridge.lbd").dblclick())
    cursor_answer(page, lambda: page.mouse.click(*at(page, meta, 8, 4)))
    top, side, plot = ".explore-cut-top canvas", ".explore-cut-right canvas", ".explore-overlay"
    expect(explore(page).locator(top)).to_be_visible()

    fit = analysis(page, "Demo peak fit")
    fit.get_by_role("button", name="Run").click()
    expect(fit).to_contain_text("Done: 10 of 10 rows", timeout=CALL_MS)
    expect(fit).to_contain_text("Curves: in the cut through cursor 1's row.")
    (t, s, p) = drawn_and_hidden(page, fit, [top, side, plot])
    assert t[0] != t[1] and p[0] != p[1]            # its curve in the cut above, its marks on the map
    assert s[0] == s[1]                              # nothing in the cut beside

    across = analysis(page, "Demo largest in each column")
    across.get_by_role("button", name="Run").click()
    expect(across).to_contain_text("Done: 20 of 20 rows", timeout=CALL_MS)
    expect(across.locator(".plugin-analysis-table tbody tr").nth(8)).to_contain_text("4")
    expect(across).to_contain_text("Curves: in the cut through cursor 1's column.")
    (t, s, p) = drawn_and_hidden(page, across, [top, side, plot])
    assert s[0] != s[1] and p[0] != p[1]            # its curve in the cut beside, its marks at their columns
    assert t[0] == t[1]


def test_a_plugin_operation_on_complex_values_is_offered_with_lbds(demo_viewer, new_page):
    d = lbd.Dataset(title="iq")
    d.add_axis("t", np.linspace(0, 1, 11))
    d.add_value("z", (1 + 2j) * np.ones(11), axes="t")
    d.plot = {"kind": "curve", "x": "t"}
    d.save(demo_viewer.data / "iq_turn.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "iq_turn.lbd").dblclick())
    ops(page).get_by_role("button", name="+ Add operation ▾").click()
    menu = page.locator(".context-menu")
    items = menu.get_by_role("menuitem")
    names = [items.nth(i).inner_text() for i in range(items.count())]
    names = [n.split("\n")[0] for n in names]                                        # without the plugin's name beside it
    assert names.index("Demo quarter turn") < names.index("Smooth"), names   # with the complex ones
    with page.expect_response(lambda r: r.url.endswith("/render") and r.ok, timeout=CALL_MS):
        menu.get_by_role("menuitem", name="Demo quarter turn LBD Demo").click()
    li = ops(page).locator(".op-list li.complex").first
    expect(li).to_contain_text("Demo quarter turn (LBD Demo)")
    expect(li).to_contain_text("on the complex values")
    expect(li.locator(".field-error")).to_have_count(0)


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


def sideways(locator) -> list:
    """The elements in `locator` (itself included) whose content is wider than they are."""
    return locator.evaluate("""el => [el, ...el.querySelectorAll('*')]
        .filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible')
        .map(e => e.className || e.tagName)""")


def test_plugin_forms_fit_the_controls_at_their_narrowest_and_widest(demo_viewer, sweep, new_page):
    """A plugin's form (LBD's SchemaForm) in the Analysis cards and in a plugin operation fits the
    controls column at its narrowest and widest: no sideways scroll; narrow, each name is above its
    input and the inputs take the card's width (P-2)."""
    page = new_page("Explore")
    for width in ("200", "2000"):                                       # the column's least; the most it gets
        page.set_viewport_size({"width": 1280 if width == "200" else 1900, "height": 900})
        page.evaluate(f"localStorage.setItem('lbd-explore-ctl-w', '{width}')")
        page.reload()
        page.get_by_role("tab", name="Explore", exact=True).click()
        frames(page, lambda: row(page, "sweep.lbd").dblclick())
        if not ops(page).locator(".op-list li").count():
            ops(page).get_by_role("button", name="+ Add operation ▾").click()
            with page.expect_response(lambda r: r.url.endswith("/render") and r.ok, timeout=CALL_MS):
                page.locator(".context-menu").get_by_role("menuitem", name="Demo offset LBD Demo").click()
        op = ops(page).locator(".op-list li").first
        expect(op.get_by_role("textbox", name="Offset")).to_be_visible()
        fit = analysis(page, "Demo peak fit")
        expect(fit.get_by_label("Fit range from")).to_be_visible()
        for part in (fit, analysis(page, "Demo slow count"), op):
            assert sideways(part) == [], (width, sideways(part))
        assert sideways(explore(page).locator(".explore-controls")) == [], width
        name, box = fit.locator('[data-field="background"] .style-field-name'), fit.locator('[data-field="background"] select')
        n, b, card = name.bounding_box(), box.bounding_box(), fit.bounding_box()
        if width == "200":
            assert n["y"] + n["height"] <= b["y"] + 1, (n, b)            # the name above its input
            assert b["width"] > card["width"] * 0.7, (b, card)            # the input at the card's width
        else:
            assert abs(n["y"] - b["y"]) < b["height"], (n, b)             # wide: side by side, as before


def test_only_the_analyses_added_take_room_and_wide_tables_scroll(demo_viewer, sweep, new_page):
    """Processing lists no form until one is added from the menu; it stays with the panel, and × takes it
    away. A table wider than the column scrolls instead of being cut."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    expect(processing(page).get_by_role("button", name="+ Add analysis ▾")).to_be_visible()
    expect(processing(page).locator(".plugin-analysis-card")).to_have_count(0)
    card = analysis(page, "Demo peak fit")
    card.get_by_role("button", name="Run").click()
    expect(card).to_contain_text("Done: 5 of 5 rows", timeout=CALL_MS)
    box = card.locator(".plugin-analysis-scroll")
    assert box.bounding_box()["width"] <= card.bounding_box()["width"]
    assert box.evaluate("e => e.scrollWidth <= e.clientWidth || getComputedStyle(e).overflowX === 'auto'")
    card.get_by_role("button", name="Remove Demo peak fit").click()
    expect(processing(page).locator(".plugin-analysis-card")).to_have_count(0)
