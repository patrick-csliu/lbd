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
