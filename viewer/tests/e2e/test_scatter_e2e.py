"""The plot type Scatter in a real browser, on single-shot data."""

import re

import pytest

import mock_values
from pageui import plot_type, row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames
from test_histogram_e2e import rendered
from test_reading_e2e import RECORD_FRAMES


def shots(viewer):
    d = mock_values.single_shot_iq(True)
    d.plot = {"values": ["IQ"]}                          # the first panel: the complex value
    d.save(viewer.data / "iq.lbd")


def scatter_frame(page, action):
    """Do `action`; the mapping of the scatter panel's last picture. The file opens with several
    panels, so another panel's picture may come last (16.3): the scatter's has the strips' counts."""
    import json

    got = []

    def collect(r):
        if r.url.endswith("/render") and r.ok and "x-lbd-frame" in r.headers:
            got.append(json.loads(r.headers["x-lbd-frame"]))
    page.on("response", collect)
    try:
        frames(page, action)
        for _ in range(100):                                       # its own picture, once it is here
            mine = [m for m in got if "sides" in m]
            if mine:
                break
            page.wait_for_timeout(200)
        else:
            raise AssertionError("no picture of this panel came")
        n = len(got)
        page.wait_for_timeout(400)                                 # and no later one of it
        mine = [m for m in got if "sides" in m] if len(got) > n else mine
    finally:
        page.remove_listener("response", collect)
    return mine[-1]


def open_scatter(page, name="iq.lbd"):
    frames(page, lambda: row(page, name).dblclick())
    view = explore(page)
    return view, scatter_frame(page, lambda: view.get_by_label("Plot type").select_option("scatter"))


def test_iq_starts_with_two_clouds_at_one_power(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    view, meta = open_scatter(page)
    expect(view.get_by_label("Complex values")).to_have_value("iq")
    expect(view.get_by_label("Colour by")).to_have_value("state")
    expect(view.get_by_role("checkbox", name="All of Shot")).to_be_checked()
    equal = view.get_by_role("checkbox", name="Equal axes")
    expect(equal).not_to_be_checked()                              # off unless asked (16.32)
    slider = view.get_by_role("slider")
    expect(slider).to_have_count(1)
    expect(view.get_by_label("Horizontal axis")).to_have_count(0)
    assert not meta.get("equal") and meta["note"] == "every point shown"
    meta = frames(page, lambda: equal.click())
    assert meta["equal"]
    import json

    got = []
    page.on("response", lambda r: got.append(json.loads(r.headers["x-lbd-frame"]))
            if r.url.endswith("/render") and r.ok and "x-lbd-frame" in r.headers else None)
    frames(page, lambda: slider.press("ArrowRight"))
    after = [m for m in got if m.get("equal")][-1]                 # this scatter's picture (the slider moves every panel)
    assert after["full"] == meta["full"]                           # the same limits at every step (16.49)
    assert after["plot"] == meta["plot"]
    # a slider step changes only the slider (plan 28 item 2): the colours and All stay
    expect(view.get_by_label("Colour by")).to_have_value("state")
    expect(view.get_by_role("checkbox", name="All of Shot")).to_be_checked()
    expect(view.get_by_role("checkbox", name="All of Prepared state")).to_have_count(0)   # it gives the colours


def test_a_slider_step_keeps_the_colours_on_the_figure_page(viewer, new_page):
    """Plan 28 item 2, the Figure page: a step of the readout power slider keeps Colour by."""
    shots(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "iq.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    answer = rendered(page, lambda: plot_type(page).select_option("scatter"))
    expect(fig.get_by_label("Complex values")).to_have_value("iq")
    assert answer["spec"]["color"] == "state"
    answer = rendered(page, lambda: fig.get_by_role("slider").press("ArrowRight"))
    assert answer["spec"]["color"] == "state" and answer["spec"]["all"] == ["shot"]
    assert answer["spec"]["index"]["readout_power"] == 1
    expect(fig.get_by_label("Colour by")).to_have_value("state")


def test_colour_by_none(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    view, _ = open_scatter(page)
    frames(page, lambda: view.get_by_label("Colour by").select_option("none"))
    expect(view.get_by_role("slider")).to_have_count(2)            # the state became a slider


def test_an_axis_to_all_removes_its_slider(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    view, _ = open_scatter(page)
    frames(page, lambda: view.get_by_role("checkbox", name="All of Readout power").click())
    expect(view.get_by_role("slider")).to_have_count(0)


def test_value_against_value(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    view, _ = open_scatter(page)
    frames(page, lambda: view.get_by_role("checkbox", name="Q (V)", exact=True).click())
    expect(view.get_by_label("Complex values")).to_have_count(0)
    meta = frames(page, lambda: view.get_by_label("Horizontal axis").select_option("I"))
    expect(view.get_by_label("Horizontal axis")).to_have_value("I")
    assert meta["sync"]["x"].startswith("I (")


def test_a_click_reads_a_point_and_vertical_isnt_offered(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    page.set_viewport_size({"width": 1600, "height": 900})
    view, meta = open_scatter(page)
    expect(view.get_by_role("button", name="Vertical")).to_have_count(0)
    expect(view.get_by_role("button", name="Crosshair")).to_be_visible()
    left, top, width, height = (v / meta["dpr"] for v in meta["plot"])
    view.locator("canvas.explore-overlay").first.click(position={"x": left + width / 2, "y": top + height / 2})
    numbers = view.locator(".cursor-numbers").first
    expect(numbers).to_contain_text("stored at")
    expect(numbers).to_contain_text("shot[")
    expect(numbers).to_contain_text("Prepared state")


def test_histograms_replace_cuts_on_scatter(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    page.set_viewport_size({"width": 1600, "height": 900})
    view, meta = open_scatter(page)
    button = view.get_by_role("button", name="Histograms", exact=True).first
    expect(button).to_have_attribute("aria-pressed", "true")
    assert meta["sides"]["labels"] and meta["strips"] == "histograms"
    top = view.locator(".explore-cut-top canvas, canvas.explore-cut-top").first
    expect(top).to_be_visible()
    inked = """c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some((v, i) => i % 4 === 3 && v > 0)"""
    assert top.evaluate(inked)
    view.locator(".explore-overlay").first.focus()
    frames(page, lambda: page.keyboard.press("c"))
    expect(button).to_have_attribute("aria-pressed", "false")


def test_zooming_counts_the_view(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    view, meta = open_scatter(page)
    whole = sum(sum(c) for c in meta["sides"]["x"]["counts"])
    left, top, width, height = (v / meta["dpr"] for v in meta["plot"])
    overlay = view.locator("canvas.explore-overlay").first
    box = overlay.bounding_box()

    def zoom():
        page.mouse.move(box["x"] + left + width * 0.05, box["y"] + top + height * 0.05)
        page.mouse.down()
        page.mouse.move(box["x"] + left + width * 0.4, box["y"] + top + height * 0.4, steps=4)   # (equal axes: a square-ish box)
        page.mouse.up()

    after = scatter_frame(page, zoom)                              # x is synced: every panel draws (16.3)
    assert sum(sum(c) for c in after["sides"]["x"]["counts"]) < whole


def test_histograms_come_and_go_in_one_change(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    page.set_viewport_size({"width": 1600, "height": 900})
    view, _ = open_scatter(page)
    button = view.get_by_role("button", name="Histograms", exact=True).first
    for pressed in ("false", "true"):
        page.wait_for_timeout(700)
        page.evaluate(RECORD_FRAMES)
        button.click()
        expect(button).to_have_attribute("aria-pressed", pressed)
        page.wait_for_timeout(1500)
        assert page.evaluate("window.__mismatch") == []


def test_hovering_a_strip_says_the_bin(viewer, new_page):
    shots(viewer)
    page = new_page("Explore")
    page.set_viewport_size({"width": 1600, "height": 900})
    view, _ = open_scatter(page)
    top = view.locator("canvas.explore-cut-top, .explore-cut-top canvas").first
    expect(top).to_be_visible()
    top.hover()
    expect(view.get_by_text(re.compile(r" to .*points"))).to_be_visible()


def readout_iq(viewer):
    """As the example `readout_iq.lbd`: two I/Q clouds, one per prepared state."""
    import lbd
    import numpy as np

    rng = np.random.default_rng(7)
    centers = np.array([0.6 + 0.2j, -0.1 + 0.55j])
    iq = centers[:, None] + 0.12 * (rng.normal(size=(2, 1500)) + 1j * rng.normal(size=(2, 1500)))
    d = lbd.Dataset(title="Readout I/Q")
    d.add_axis("prep", [0.0, 1.0], label="Prepared state")
    d.add_axis("shot", np.arange(1500.0), label="Shot")
    d.add_value("IQ", iq * 1e-3, axes=["prep", "shot"], unit="V", label="Readout")
    d.plot = {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}
    d.save(viewer.data / "readout_iq.lbd")


def bar_widths(meta):
    import numpy as np

    return [float(np.diff(meta["sides"][a]["edges"]).mean()) for a in ("x", "y")]


def test_side_histograms_get_similar_bins_and_a_chosen_number(viewer, new_page):
    """Plan 26 item 6: two clouds turned by Auto-rotate each trace, with Equal axes: the two strips'
    bars are about as wide; Display → Side histograms: Bins 40 gives 40 on each side, empty is
    Auto again; the row is there only while the histograms are."""
    readout_iq(viewer)
    page = new_page("Explore")
    page.set_viewport_size({"width": 1600, "height": 900})
    frames(page, lambda: row(page, "readout_iq.lbd").dblclick())
    view = explore(page)
    scatter_frame(page, lambda: view.get_by_role("checkbox", name="Equal axes").click())
    view.get_by_role("button", name="+ Add operation ▾").click()
    meta = scatter_frame(page, lambda: page.locator(".context-menu").get_by_role("menuitem", name="Auto-rotate each trace").click())
    wx, wy = bar_widths(meta)
    assert max(wx, wy) / min(wx, wy) < 1.5, (wx, wy)
    display = view.locator("summary", has_text="Display")
    if view.get_by_label("Side histograms: Bins").count() == 0:
        display.click()
    bins = view.get_by_label("Side histograms: Bins")
    expect(bins).to_have_attribute("placeholder", "Auto")
    meta = scatter_frame(page, lambda: bins.fill("40"))
    assert [len(meta["sides"][a]["counts"][0]) for a in ("x", "y")] == [40, 40]
    meta = scatter_frame(page, lambda: bins.fill(""))
    assert bar_widths(meta) == pytest.approx([wx, wy])
    bins.fill("101")
    expect(view.get_by_text("A whole number from 2 to 100, or empty for Auto.")).to_be_visible()
    view.locator(".explore-overlay").first.focus()
    page.keyboard.press("c")                                      # the histograms off: no row for their bins
    expect(view.get_by_label("Side histograms: Bins")).to_have_count(0)


def test_figure_scatter_slider_and_all(viewer, new_page):
    shots(viewer)
    page = new_page()
    rendered(page, lambda: row(page, "iq.lbd").dblclick())
    answer = rendered(page, lambda: plot_type(page).select_option("scatter"))
    assert answer["spec"]["complex"] == "iq" and answer["spec"]["color"] == "state" and answer["spec"]["all"] == ["shot"]
    figure = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    expect(figure.get_by_label("Colour by")).to_have_value("state")
    expect(figure.get_by_role("slider")).to_have_count(1)
    answer = rendered(page, lambda: figure.get_by_role("checkbox", name="All of Readout power").click())
    assert sorted(answer["spec"]["all"]) == ["readout_power", "shot"] and answer["spec"]["index"] == {}
    expect(figure.get_by_role("slider")).to_have_count(0)


def test_the_figure_page_has_no_histograms_beside_the_plot(viewer, new_page):
    """Plan 20.18: the histograms beside a scatter plot are computed: Explore's strips only."""
    shots(viewer)
    page = new_page()
    rendered(page, lambda: row(page, "iq.lbd").dblclick())
    expect(page.get_by_text("Histograms beside the plot")).to_have_count(0)

def test_scatter_offers_its_three_operations(viewer, new_page):
    """16.50 / 16.8: the page lists exactly what the server offers for Scatter."""
    shots(viewer)
    page = new_page("Explore")
    view, _ = open_scatter(page)
    view.get_by_role("button", name="+ Add operation ▾").click()
    items = page.locator(".context-menu").get_by_role("menuitem")
    expect(items).to_have_text(["Rotation", "Auto-rotate each trace", "Subtract the mean"])
    frames(page, lambda: items.filter(has_text="Rotation").first.click())
    expect(view.locator(".operations li")).to_have_count(1)


def test_the_cursor_shows_in_its_colour_on_a_dark_picture(cfg, viewer, new_page):
    """18.3: in the dark theme the cursor shows in its colour. Since F-1805 no picture is inverted
    (it stays on white, as figures do), so the cursor keeps its light edge and its red line."""
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    shots(viewer)
    page = new_page("Explore")
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    view, meta = open_scatter(page)
    overlay = view.locator("canvas.explore-overlay").first
    left, top, width, height = (v / meta["dpr"] for v in meta["plot"])
    overlay.click(position={"x": left + width * 0.3, "y": top + height * 0.4})
    expect(view.locator(".explore-readout .explore-pick").first).to_be_visible()
    count = """c => {
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        let white = 0, red = 0;
        for (let i = 0; i < d.length; i += 4) {
            if (d[i + 3] <= 128) continue;
            if (d[i] > 200 && d[i + 1] > 200 && d[i + 2] > 200) white++;
            else if (d[i] > 150 && d[i + 1] < 90 && d[i + 2] < 90) red++;
        }
        return [white, red];
    }"""
    # the cursor drawn (its red line there, and the same twice in a row): not a fixed wait (19.2)
    last, seen = None, None
    for _ in range(50):
        now = overlay.evaluate(count)
        if now[1] > 20 and now == last:
            seen = now
            break
        last = now
        page.wait_for_timeout(100)
    assert seen, f"the cursor wasn't drawn (last count {last})"
    # F-1805: the picture stays on white in the dark theme too (no picture is inverted), so the
    # cursor's light edge is right there; it is drawn in its red (checked above)
    filt = view.locator("canvas.explore-picture").first.evaluate("c => getComputedStyle(c).filter")
    assert filt in ("none", ""), filt


def test_the_strips_are_drawn_again_when_the_theme_changes(cfg, viewer, new_page):
    """18.4 (checked, no fault): switched to the dark theme with a scatter plot and a cursor, the
    histograms beside it are drawn again in the dark theme's ink."""
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    shots(viewer)
    page = new_page("Explore")
    page.emulate_media(color_scheme="light")
    view, meta = open_scatter(page)
    top = view.locator(".explore-cut-top canvas, canvas.explore-cut-top").first
    expect(top).to_be_visible()
    left, ptop, width, height = (v / meta["dpr"] for v in meta["plot"])
    view.locator("canvas.explore-overlay").first.click(position={"x": left + width * 0.3, "y": ptop + height * 0.4})
    expect(view.locator(".explore-readout .explore-pick").first).to_be_visible()
    light_ink = """c => {
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        let n = 0;
        for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 100 && d[i] > 150 && d[i + 1] > 150 && d[i + 2] > 150) n++;
        return n / (c.width * c.height);
    }"""
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    # bars in the light ink, not only the frame: once drawn again, not after a fixed wait (20.10)
    for _ in range(100):
        if (ink := top.evaluate(light_ink)) > 0.03:
            break
        page.wait_for_timeout(100)
    assert ink > 0.03, f"the strip wasn't drawn again in the dark theme's ink ({ink:.3f})"
