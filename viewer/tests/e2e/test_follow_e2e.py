"""Plan 19 (19.13): "Follow the data", a switch in each panel's toolbar. On (the default): after a
change of the data (an operation, a slider, other traces, a new version of the file) all of the
new data is shown; before, the view kept the old data's range and the new data could be off
screen (measured: Std of the traces left 19 % of it in view, a Bars slider 10 %). Off: the view
stays exactly as it is, to compare before and after; a map keeps its colour range too. Zooming
turns it off, Reset view on; Settings → Explore chooses how a new panel starts."""

import httpx
import lbd
import numpy as np
import pytest
from pageui import row
from playwright.sync_api import Page, expect
from test_explore_e2e import at, explore, frames


@pytest.fixture()
def traces(viewer):
    """Five traces near −10 … 0: their standard deviation is near 0 … 4, far from the traces."""
    d = lbd.Dataset(title="Traces")
    d.add_axis("power", np.arange(5.0) * 10 - 40, unit="dBm")
    d.add_axis("f", np.linspace(0, 1, 60), unit="GHz")
    d.add_value("s", -10 + np.outer(np.arange(5.0), np.ones(60)) * 2 + np.sin(np.linspace(0, 6, 60)), axes=["power", "f"], unit="dB")
    d.plot = {"kind": "curve", "x": "f", "series": "power"}
    d.save(viewer.data / "traces.lbd")


@pytest.fixture()
def states(viewer):
    """Bars: a value per state, its size very different at each power (the slider)."""
    d = lbd.Dataset(title="States")
    d.add_axis("power", [0.0, 1.0, 2.0], unit="dBm")
    d.add_axis("state", [0.0, 1.0], elements=["ground", "excited"])
    d.add_value("p", [[1.0, 2.0], [10.0, 20.0], [100.0, 200.0]], axes=["power", "state"])
    d.plot = {"kind": "bars", "x": "state", "series": "none"}           # one bar per state: power a slider
    d.save(viewer.data / "states.lbd")


def switch(page: Page):
    return explore(page).get_by_role("button", name="Follow the data")


def add_operation(page: Page, name: str):
    view = explore(page)
    for s in view.locator("details.controls-section").all():
        if not s.evaluate("d => d.open"):
            s.locator("summary").first.click()

    def add():
        view.get_by_role("button", name="+ Add operation ▾").click()
        page.get_by_role("menuitem", name=name, exact=True).click()

    return frames(page, add)


def shows_all(meta, axis=1):
    lo, hi = sorted(meta["ylim"] if axis == 1 else meta["xlim"])
    a, b = sorted(meta["full"][axis])
    return lo <= a + 1e-9 * abs(a) and hi >= b - 1e-9 * abs(b)


def test_on_an_operation_shows_all_of_the_new_data(traces, new_page):
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "traces.lbd").dblclick())
    expect(switch(page)).to_have_attribute("aria-pressed", "true")      # the default
    after = add_operation(page, "Std of the traces")
    lo, hi = sorted(first["ylim"])
    assert not (lo <= min(after["full"][1]) and max(after["full"][1]) <= hi)   # the old view misses it …
    assert shows_all(after)                                             # … and all of it is shown


def test_off_the_view_stays_for_comparing(traces, new_page):
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "traces.lbd").dblclick())
    switch(page).click()
    expect(switch(page)).to_have_attribute("aria-pressed", "false")
    after = add_operation(page, "Subtract the first trace")
    assert after["ylim"] == pytest.approx(first["ylim"])               # exactly where it was
    on = frames(page, lambda: switch(page).click())                     # on again: all of it
    expect(switch(page)).to_have_attribute("aria-pressed", "true")
    assert shows_all(on)


def test_zooming_turns_it_off_and_reset_view_on(traces, new_page):
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "traces.lbd").dblclick())
    page.mouse.move(*at(page, meta, 0.5, -6))
    frames(page, lambda: page.mouse.wheel(0, -400))
    expect(switch(page)).to_have_attribute("aria-pressed", "false")
    frames(page, lambda: explore(page).get_by_role("button", name="Reset view").click())
    expect(switch(page)).to_have_attribute("aria-pressed", "true")


def test_a_bars_slider_shows_all_of_the_new_bars_or_keeps_the_view(states, new_page):
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "states.lbd").dblclick())
    slider = page.get_by_role("slider")                                 # power: the only slider
    expect(slider).to_have_count(1)

    def last():
        slider.press("End")

    following = frames(page, last)
    assert max(following["full"][1]) > 100 and shows_all(following)    # the tall bars, in view
    frames(page, lambda: slider.press("Home"))
    switch(page).click()
    kept = frames(page, last)
    assert kept["ylim"] == pytest.approx(first["ylim"])                 # kept: compare before and after


def test_off_a_map_keeps_its_colour_range(viewer, new_page):
    """A map's automatic colour range follows the data while following; off, it is held, so a
    colour means the same number before and after (an operation moves the numbers here)."""
    d = lbd.Dataset(title="Map")
    d.add_axis("y", np.arange(4.0))
    d.add_axis("x", np.arange(5.0))
    d.add_value("z", 100 + np.ones((4, 5)) * np.arange(5.0), axes=["y", "x"])
    d.plot = {"kind": "heatmap", "x": "x", "y": "y"}
    d.save(viewer.data / "map.lbd")
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "map.lbd").dblclick())
    held = first["clim_shown"]
    assert held is not None and held[0] >= 99
    switch(page).click()
    kept = add_operation(page, "Subtract the mean")                     # the numbers move to about −2 … 2
    assert kept["clim_shown"] == pytest.approx(held)                   # the colours mean the same
    on = frames(page, lambda: switch(page).click())
    assert on["clim_shown"][1] < 10                                     # following again: the new range


def test_the_setting_chooses_how_a_new_panel_starts(viewer, traces, new_page):
    r = httpx.put(f"http://127.0.0.1:{viewer.port}/api/settings", headers={"X-LBD-Token": viewer.state.token},
                  json={"explore": {"when_data_changes": "keep"}}, timeout=15)
    r.raise_for_status()
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "traces.lbd").dblclick())
    expect(switch(page)).to_have_attribute("aria-pressed", "false")
    after = add_operation(page, "Std of the traces")
    assert after["ylim"] == pytest.approx(first["ylim"])
