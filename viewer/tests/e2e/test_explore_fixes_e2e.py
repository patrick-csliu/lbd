"""Plan 26 lane E: Explore fixes in a real browser (one test or more per finding)."""

import json
import os
import re

import httpx
import lbd
import numpy as np
import pytest
from pageui import as_another_program, row
from playwright.sync_api import expect
from test_explore_e2e import at, explore, frames


@pytest.fixture()
def one(viewer, cfg):
    """One curve, one panel."""
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="One")
    d.add_axis("t", np.linspace(0, 1, 100), unit="s")
    d.add_value("v", np.sin(np.linspace(0, 6, 100)), axes="t", unit="V")
    d.save(viewer.data / "one.lbd")


def test_a_file_renamed_outside_lbd_says_it_is_gone(one, viewer, new_page):
    """F-1609: Explore showed "This plot can't be shown" (Not a file) for a file renamed outside LBD."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "one.lbd").dblclick())
    as_another_program(lambda: os.replace(viewer.data / "one.lbd", viewer.data / "one renamed.lbd"))
    expect(explore(page).locator(".disk-note")).to_contain_text("The file is gone", timeout=5000)
    page.set_viewport_size({"width": 1200, "height": 760})          # a new size: no picture asked while gone
    page.wait_for_timeout(1500)
    expect(explore(page).locator(".explore-error")).to_have_count(0)
    as_another_program(lambda: os.replace(viewer.data / "one renamed.lbd", viewer.data / "one.lbd"))
    expect(explore(page).locator(".disk-note")).to_have_count(0, timeout=8000)


def test_a_click_places_a_cursor_at_125_percent(one, viewer, browser):
    """F-1204: at a display scaling of 125 % the plot area is fractional in CSS pixels and the
    cursor request answered 422: no cursor, no message."""
    c = browser.new_context(viewport={"width": 1152, "height": 720}, device_scale_factor=1.25)
    c.add_init_script("try { sessionStorage.setItem('lbd-sidebar-scope', 'folders') } catch (e) {}")
    try:
        page = c.new_page()
        page.goto(viewer.url)
        expect(page).to_have_title(re.compile(r"Page \d+$"))
        page.get_by_role("tab", name="Explore", exact=True).click()
        meta = frames(page, lambda: row(page, "one.lbd").dblclick())
        assert meta["dpr"] == 1.25
        page.mouse.click(*at(page, meta, 0.5, 0))
        expect(explore(page).locator(".explore-pick").first).to_contain_text("t = ")
    finally:
        c.close()


def test_the_colour_histogram_follows_processing(viewer, cfg, new_page):
    """F-1205: after an operation the contrast histogram wasn't asked again (Full and Auto used the
    stored numbers)."""
    from test_explore_shown_range_e2e import add_operation

    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="Map")
    d.add_axis("y", np.arange(6.0))
    d.add_axis("x", np.arange(8.0))
    d.add_value("z", 100 + np.arange(48.0).reshape(6, 8), axes=["y", "x"], unit="V")
    d.save(viewer.data / "map.lbd")
    page = new_page("Explore")
    hist = []
    page.on("response", lambda r: hist.append(r) if r.url.endswith("/histogram") and r.ok else None)
    frames(page, lambda: row(page, "map.lbd").dblclick())
    expect(explore(page).locator(".contrast-hist")).to_be_visible()
    before = len(hist)
    add_operation(page, "Subtract the mean")
    page.wait_for_timeout(800)
    assert len(hist) > before
    assert hist[-1].json()["highest"] < 50                     # the numbers shown, not the stored 100 … 147


def test_duplicate_on_one_panel_keeps_a_zoom_made_after_an_operation(one, new_page):
    """F-1513: Duplicate wasn't offered on a single panel; the copy dropped a zoom made after an
    operation (it was checked against the stored data's range)."""
    from test_explore_shown_range_e2e import add_operation

    page = new_page("Explore")
    frames(page, lambda: row(page, "one.lbd").dblclick())
    after = add_operation(page, "FFT")
    page.mouse.move(*at(page, after, sum(after["xlim"]) / 2, sum(after["ylim"]) / 2))
    zoomed = frames(page, lambda: page.mouse.wheel(0, -500))
    explore(page).get_by_role("button", name="Panel menu").click()
    item = page.get_by_role("menuitem", name="Duplicate panel")
    expect(item).to_be_enabled()
    pictures = []
    page.on("response", lambda r: pictures.append(json.loads(r.headers["x-lbd-frame"])) if r.url.endswith("/render") and r.ok else None)
    item.click()
    expect(explore(page).locator(".panel")).to_have_count(2)
    page.wait_for_timeout(2000)
    assert any(m["xlim"] == pytest.approx(zoomed["xlim"]) for m in pictures)
    assert all(m["xlim"] == pytest.approx(zoomed["xlim"]) for m in pictures[-2:])


def test_the_setting_doesnt_flip_an_open_panels_follow(one, viewer, new_page):
    """F-1712: "When the data changes → Keep the view" switched every open panel's Follow the data
    off at once; the setting is for new panels."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "one.lbd").dblclick())
    follow = explore(page).get_by_role("button", name="Follow the data")
    expect(follow).to_have_attribute("aria-pressed", "true")
    r = httpx.put(f"http://127.0.0.1:{viewer.port}/api/settings", headers={"X-LBD-Token": viewer.state.token},
                  json={"explore": {"when_data_changes": "keep"}}, timeout=15)
    r.raise_for_status()
    page.wait_for_timeout(2500)                                # the page hears of it
    expect(follow).to_have_attribute("aria-pressed", "true")
    explore(page).get_by_role("button", name="+ Panel ▾").click()
    page.get_by_role("menuitem", name="v (V)").click()
    expect(explore(page).get_by_role("button", name="Follow the data")).to_have_count(2)
    expect(explore(page).get_by_role("button", name="Follow the data").nth(1)).to_have_attribute("aria-pressed", "false")


@pytest.fixture()
def two_traces(viewer, cfg):
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="Two traces")
    d.add_axis("p", [0.0, 1.0])
    d.add_axis("t", np.linspace(0, 1, 80), unit="s")
    d.add_value("v", np.vstack([np.sin(np.linspace(0, 6, 80)), 2 + np.cos(np.linspace(0, 6, 80))]), axes=["p", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "p"}
    d.save(viewer.data / "two.lbd")


def plot(page):
    return explore(page).get_by_label(re.compile("^Plot: click for a cursor"))


def record_keys(page):
    """Whether the last key's default was prevented (a listener after the page's own)."""
    page.evaluate("""() => { window.__keys = []; window.addEventListener('keydown', (e) => window.__keys.push([e.key, e.defaultPrevented])); }""")


def test_keys_with_ctrl_or_alt_are_the_browsers(two_traces, new_page):
    """F-1900: Ctrl + = zoomed the plot (not the page), Alt + ← moved the cursor (not Back)."""
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "two.lbd").dblclick())
    page.mouse.click(*at(page, meta, 0.5, 0))
    pick = explore(page).locator(".explore-pick").first
    expect(pick).to_contain_text("t = ")
    before = pick.inner_text()
    record_keys(page)
    asked = []
    page.on("request", lambda r: asked.append(r) if r.url.endswith("/render") or r.url.endswith("/cursors") else None)
    for key in ("Control+Equal", "Control+Minus", "Alt+ArrowLeft", "Control+KeyM"):
        plot(page).press(key)
    page.wait_for_timeout(800)
    assert not asked
    assert pick.inner_text() == before
    assert not any(prevented for _, prevented in page.evaluate("window.__keys"))


def test_tab_leaves_the_plot_with_two_cursors_and_a_switches_them(two_traces, new_page):
    """F-1901: Tab switched the active cursor and never left the plot; F-1217: Shift + M puts
    cursor 2 at the max (no key gave cursor 2)."""
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "two.lbd").dblclick())
    page.mouse.click(*at(page, meta, 0.2, 0))
    expect(explore(page).locator(".explore-pick")).to_have_count(1)
    plot(page).press("Shift+M")                                     # cursor 2 at the max
    expect(explore(page).locator(".explore-readout.two")).to_be_visible()
    expect(explore(page).locator(".explore-pick").nth(1)).to_contain_text(re.compile(r"v = (999\.\d+ mV|1 V)"))   # the max of cursor 1's trace
    plot(page).press("Tab")
    assert not page.evaluate("document.activeElement.classList.contains('explore-overlay')")


def test_shift_f10_opens_the_plots_menu(two_traces, new_page):
    """F-1907: Save trace as .lbd was mouse only."""
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "two.lbd").dblclick())
    page.mouse.click(*at(page, meta, 0.5, 0))
    plot(page).press("Shift+F10")
    expect(page.get_by_role("menuitem", name="Save trace as .lbd…")).to_be_visible()
    page.keyboard.press("Escape")
    plot(page).press("ContextMenu")
    expect(page.get_by_role("menuitem", name="Save trace as .lbd…")).to_be_visible()


def test_question_mark_on_a_3d_plot(viewer, cfg, new_page):
    """F-1908: on 3D bars ? (and Esc) did nothing."""
    import mock_values as mock

    cfg.set_explore({"new_panels": 1})
    mock.assignment_matrix(True).save(viewer.data / "assign.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "assign.lbd").dblclick())
    frames(page, lambda: explore(page).get_by_label("Plot type").select_option("bars3d"))
    plot(page).press("?")
    expect(page.get_by_role("dialog", name="Mouse and keys").or_(explore(page).locator(".explore-help"))).to_be_visible()


def test_a_refused_panel_keeps_the_controls_that_fix_it(viewer, cfg, new_page):
    """F-1516: three values of three units as curves (refused: a panel shows two units): the side
    panel had only "can't be shown here", so the third value couldn't be unticked."""
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="Three units")
    d.add_axis("t", np.linspace(0, 1, 30), unit="s")
    for name, unit in (("f", "Hz"), ("d", "mm"), ("q", "V*s")):
        d.add_value(name, np.linspace(1, 2, 30), axes="t", unit=unit)
    d.save(viewer.data / "three.lbd")
    r = httpx.put(f"http://127.0.0.1:{viewer.port}/api/explore/remembered", headers={"X-LBD-Token": viewer.state.token},
                  json={"path": str(viewer.data / "three.lbd"), "state": {"version": 2, "panels": [{"spec": {"kind": "curve", "values": ["f", "d", "q"]}}], "active": 0}},
                  timeout=15)
    r.raise_for_status()
    page = new_page("Explore")
    row(page, "three.lbd").dblclick()
    controls = explore(page).locator(".explore-controls")
    expect(controls.get_by_role("alert")).to_contain_text("This plot can't be shown")
    expect(controls.get_by_role("alert")).to_contain_text("unit")
    frames(page, lambda: controls.get_by_role("checkbox", name=re.compile("^q")).click())
    expect(explore(page).locator(".explore-error")).to_have_count(0)
    expect(controls.get_by_role("alert")).to_have_count(0)
