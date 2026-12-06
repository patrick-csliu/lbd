"""Plan 35 §19a in a real browser, with LBD's test plugin (tests/plugins/lbd-demo): a file whose saved
view uses the plugin's plot type, opened where the plugin is off, is drawn as the type's fallback,
marked "drawn as Curves: needs LBD Demo 0.1.0", and says where to get the plugin; Explore's Plot type
menu lists the plugin's types after LBD's own: "Steps (demo)" (explore_cursors = true) has Max and
cursors, "Polar (demo)" (no explore_cursors) is the plugin's picture and says it has no cursors."""

import lbd
import numpy as np
import pytest
from pageui import open_file, plot_type, row
from playwright.sync_api import Page, expect
from test_explore_e2e import explore, frames
from test_reading_e2e import cursor_answer_where

CALL_MS = 40_000   # a plugin's first drawing starts its process (seconds on a busy Windows machine)
RECORD = {"lbd-demo": {"version": "0.1.0", "name": "LBD Demo", "homepage": "https://example.org/lbd-demo",
                       "parts": {"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "curve"}}}}


@pytest.fixture
def polar(viewer):
    d = lbd.Dataset(title="polar")
    d.add_axis("p", [0.0, 1.0, 2.0], unit="dBm", label="Power")
    d.add_axis("f", np.linspace(1.0, 2.0, 21), unit="Hz", label="Frequency")
    a = np.ones((3, 21)) + np.arange(3.0)[:, None]
    a[:, 10] += 9                                        # trace k peaks at f = 1.5 with 10 + k
    d.add_value("z", a, axes=["p", "f"], unit="V")
    d.plot = {"kind": "lbd-demo:polar", "values": ["z"], "x": "f", "series": "p",
              "lbd": {"lbd-demo:polar": {"unit_circle": True}}, "plugins": RECORD}
    d.save(viewer.data / "polar.lbd")
    return viewer.data / "polar.lbd"


def test_without_the_plugin_the_figure_is_its_fallback_marked_and_says_where_to_get_it(viewer, polar, new_page):
    page = new_page()
    before = polar.read_bytes()
    open_file(page, "polar.lbd")
    figure = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    mark = figure.locator(".drawn-as")
    expect(mark).to_have_text("drawn as Curves: needs LBD Demo 0.1.0")
    expect(mark).to_have_attribute("title", "This view uses the plot type 'Polar (demo)' of the plugin LBD Demo 0.1.0 "
                                            "(not here). Get it from https://example.org/lbd-demo, or ask whoever made the "
                                            "file. Drawn as Curves instead (add it or turn it on in Settings → Plugins to "
                                            "draw it).")
    expect(figure.locator(".figure-notes")).to_contain_text("Get it from https://example.org/lbd-demo")
    expect(plot_type(page)).to_have_value("curve")
    expect(figure.locator(".figure img, .figure svg").first).to_be_visible()          # never blank
    assert polar.read_bytes() == before                                              # the file never changed


def test_save_view_of_a_figure_drawn_as_the_fallback_keeps_the_plugins_type(viewer, polar, new_page):
    """Safety review 8: the page says the figure on show is drawn as the fallback (`drawn_as`), so
    Save view keeps the plugin's plot type in the file, with the change made."""
    from pageui import section, toast

    page = new_page()
    open_file(page, "polar.lbd")
    figure = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    expect(figure.locator(".drawn-as")).to_have_text("drawn as Curves: needs LBD Demo 0.1.0")
    title = section(figure, "Axes").get_by_label("Title")
    title.fill("Changed here")
    title.press("ControlOrMeta+s")
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    saved = lbd.load(polar).plot
    assert saved["kind"] == "lbd-demo:polar" and saved["axes"]["title"] == "Changed here"


def test_with_the_plugin_on_there_is_no_mark(demo_viewer, polar, new_page):
    page = new_page()
    open_file(page, "polar.lbd")
    expect(plot_type(page)).to_have_value("lbd-demo:polar", timeout=CALL_MS)
    expect(page.locator(".drawn-as")).to_have_count(0)


def explore_kind(page: Page):
    return explore(page).get_by_label("Plot type")


def test_explore_lists_the_plugins_types_and_steps_has_cursors(demo_viewer, polar, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "polar.lbd").dblclick())
    options = explore_kind(page).locator("option")
    expect(options.last).to_have_text("Steps (demo)")
    names = options.evaluate_all("os => os.map(o => o.value)")
    assert names.index("lbd-demo:polar") > names.index("curve") and names.index("lbd-demo:steps") > names.index("heatmap")

    def at_the_max(answer):                       # trace p = 2 peaks at f = 1.5 with 12 (see `polar`)
        c = (answer.get("cursors") or [{}])[0]
        return c.get("x") == pytest.approx(1.5) and c.get("y") == pytest.approx(12) and c.get("trace") == 2

    # Max right after choosing Steps, before its picture came: found on Steps' picture once it is
    # shown, not in the view of the Polar picture still shown (it searched near x = 1 and put the
    # cursor at f = 1: seen under load)
    explore_kind(page).select_option("lbd-demo:steps")
    answer = cursor_answer_where(page, lambda: explore(page).get_by_role("button", name="Max").click(), at_the_max,
                                 timeout_ms=CALL_MS)
    assert answer["cursors"][0]["index"] == {"f": 10, "p": 2}
    expect(explore(page).locator(".explore-note")).to_have_text("drawn by LBD Demo 0.1.0", timeout=CALL_MS)
    expect(explore(page).locator(".explore-readout").first).to_contain_text("12")
    expect(explore(page).locator(".explore-hidden")).to_have_count(0)


def test_explores_polar_is_the_plugins_picture_without_cursors(demo_viewer, polar, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "polar.lbd").dblclick())
    with page.expect_response(lambda r: r.url.endswith("/render") and r.ok, timeout=CALL_MS):
        explore_kind(page).select_option("lbd-demo:polar")
    expect(explore(page).locator(".explore-hidden")).to_contain_text("Polar (demo) has no cursors, zoom or Max/Min in Explore",
                                                                     timeout=CALL_MS)
    expect(explore(page).get_by_role("button", name="Max")).to_have_count(0)
    assert lbd.info(polar).plot["kind"] == "lbd-demo:polar"                     # Explore's state isn't in the file
