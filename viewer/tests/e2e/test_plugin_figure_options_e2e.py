"""What plugins add to a figure's view, set in Figure (plan 30h, findings 3 and 4): under Data, a
plugin plot type's options, the plot options on LBD's types (a tick each) and the drawing additions
(+ Add drawing), each a form from the manifest's JSON Schemas; and a plugin's failure on the figure
with **Show in Output**, which opens the plugin's log at that call. Without plugins none of it shows."""

import json
from pathlib import Path

from playwright.sync_api import expect

from conftest import DEMO_PLUGIN
from pageui import open_file, plot_type, section
from test_histogram_e2e import rendered

CRASH = Path(__file__).resolve().parents[3] / "tests" / "plugins" / "lbd-crash"


def body(page):
    return page.locator("main:not([hidden]) .tab-body:not([hidden])")


def sent(page, action):
    """The view the figure is asked for after `action` (its /api/render request), once drawn."""
    with page.expect_request(lambda r: r.url.endswith("/api/render")) as asked:
        action()
    response = asked.value.response()
    assert response is not None and response.ok, response and response.text()
    return json.loads(asked.value.post_data)["spec"]


def test_without_plugins_figure_has_no_plugin_options(viewer, new_page):
    page = new_page()
    open_file(page, "a.lbd")
    fig = body(page)
    expect(plot_type(page)).to_be_visible()
    expect(fig.get_by_role("group", name="From plugins")).to_have_count(0)


def test_plot_options_drawings_and_a_plot_types_options_are_set_in_figure(demo_viewer, new_page):
    page = new_page()
    open_file(page, "a.lbd")
    fig = body(page)
    plugins = fig.get_by_role("group", name="From plugins")
    expect(plugins).to_be_visible()

    # a plot option on LBD's curves: a tick, then its form
    spec = sent(page, lambda: plugins.get_by_role("checkbox", name="Baseline (demo)").check())
    assert spec["lbd"]["curve"]["plugins"] == {"lbd-demo:baseline": {}}
    level = plugins.get_by_role("group", name="Baseline (demo)").get_by_label("Level")
    level.fill("0.5")
    spec = sent(page, lambda: level.press("Enter"))
    assert spec["lbd"]["curve"]["plugins"] == {"lbd-demo:baseline": {"level": 0.5}}

    # a drawing addition: + Add drawing, its options, ×
    spec = sent(page, lambda: plugins.get_by_label("Add a drawing").select_option(label="Mean line (demo)"))
    assert spec["drawings"] == [{"type": "lbd-demo:mean_line", "options": {}}]
    drawing = plugins.get_by_role("group", name="Drawing: Mean line (demo)")
    label = drawing.get_by_label("Label")
    label.fill("Average")
    spec = sent(page, lambda: label.press("Enter"))
    assert spec["drawings"] == [{"type": "lbd-demo:mean_line", "options": {"label": "Average"}}]
    expect(fig.locator(".msg-problem")).to_have_count(0)
    spec = sent(page, lambda: drawing.get_by_role("button", name="Remove the drawing Mean line (demo)").click())
    assert not spec.get("drawings")

    # the plugin's plot type: its own options
    plot_type(page).select_option(label="Polar (demo)")
    circle = plugins.get_by_role("group", name="Polar (demo) options").get_by_label("Show the unit circle")
    expect(circle).to_be_visible()
    spec = sent(page, lambda: circle.select_option("true"))
    assert spec["lbd"]["lbd-demo:polar"]["unit_circle"] is True


def test_a_plugins_failure_on_the_figure_has_show_in_output(viewer, new_page):
    viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN, CRASH])
    page = new_page()
    open_file(page, "a.lbd")
    fig = body(page)
    plugins = fig.get_by_role("group", name="From plugins")
    rendered(page, lambda: plugins.get_by_label("Add a drawing").select_option(label="Failing drawing"))
    note = fig.locator(".plot-messages li", has_text="This change can't be drawn")
    expect(note).to_contain_text("drawing fails on purpose")
    expect(note.get_by_role("button", name="Undo it")).to_be_visible()
    note.get_by_role("button", name="Show in Output").click()
    panel = page.get_by_role("region", name="Output")
    expect(panel).to_contain_text("Only the lines of call")
    expect(panel).to_contain_text("LBD crash (failures)")


def test_turning_a_plugin_off_and_on_draws_its_figures_again(demo_viewer, new_page):
    """Finding 7: off means gone and on brings it back, without another change by hand."""
    page = new_page()
    open_file(page, "a.lbd")
    plugins = body(page).get_by_role("group", name="From plugins")
    sent(page, lambda: plugins.get_by_label("Add a drawing").select_option(label="Mean line (demo)"))
    base = demo_viewer.url.split("/?")[0]
    headers = {"X-LBD-Token": "e2e"}

    def drawn_after(action):
        with page.expect_response(lambda r: r.url.endswith("/api/render") and r.ok, timeout=30_000) as answer:
            action()
        return answer.value.json()

    off = drawn_after(lambda: page.request.post(f"{base}/api/plugins/lbd-demo/off", headers=headers))
    assert "lbd-demo-mean" not in off["svg"] and any("LBD Demo 0.1.0, which is turned off" in w for w in off["warnings"])
    on = drawn_after(lambda: page.request.post(f"{base}/api/plugins/lbd-demo/on", headers=headers))
    assert "lbd-demo-mean" in on["svg"] and not any("isn't loaded" in w for w in on["warnings"])


def test_a_figure_a_turned_off_plugin_cant_draw_says_so_without_undo(demo_viewer, new_page):
    """30h recheck N3: after a change of yours (a title), a plugin the figure uses is turned off and
    the redraw is refused. That is not your change: the figure says the plugin was turned off, with
    no Undo it (which would take back the title), the title stays, and on again it draws."""
    page = new_page()
    open_file(page, "a.lbd")
    fig = body(page)
    plugins = fig.get_by_role("group", name="From plugins")
    sent(page, lambda: plugins.get_by_label("Add a drawing").select_option(label="Mean line (demo)"))
    title = section(fig, "Axes").get_by_label("Title")
    sent(page, lambda: (title.fill("Mine"), title.press("Enter")))
    base = demo_viewer.url.split("/?")[0]
    headers = {"X-LBD-Token": "e2e"}

    # the refusal a figure can get without its plugin (whichever words the server has for it)
    def refuse(route):
        route.fulfill(status=400, content_type="application/json",
                      body=json.dumps({"detail": "the drawing 'lbd-demo:mean_line' isn't loaded"}))

    page.route("**/api/render", refuse)
    with page.expect_response(lambda r: r.url.endswith("/api/render")):
        page.request.post(f"{base}/api/plugins/lbd-demo/off", headers=headers)
    notes = fig.get_by_role("list", name="Notes about this plot")
    expect(notes).to_contain_text("A plugin this figure uses was turned off: the drawing 'lbd-demo:mean_line' isn't loaded")
    expect(fig).not_to_contain_text("This change can't be drawn")
    expect(fig.get_by_role("button", name="Undo it")).to_have_count(0)
    expect(title).to_have_value("Mine")
    save = fig.get_by_role("group", name="View").get_by_role("button", name="Save view")
    expect(save).to_have_attribute("title", "This figure can't be drawn now: a plugin it uses was turned off")

    page.unroute("**/api/render", refuse)
    with page.expect_response(lambda r: r.url.endswith("/api/render") and r.ok, timeout=30_000):
        page.request.post(f"{base}/api/plugins/lbd-demo/on", headers=headers)
    expect(fig).not_to_contain_text("A plugin this figure uses was turned off")
    expect(title).to_have_value("Mine")
