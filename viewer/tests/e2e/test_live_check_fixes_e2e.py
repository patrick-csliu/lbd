"""Files being measured in Explore, with the mock writers of viewer/tests/mock_live.py driven step
by step (plan 23, the whole-project check's live findings):

- F-600: a map with planned axes, filled in place, shows each new row as it is written;
- F-605: a live curve's "all of the data" range is the data's, as opening it afresh shows;
- F-609: when the measurement finishes, the tab moves to the finished file with its zoom and
  cursors;
- F-610: a measurement made again under the same name finishes in the page too.
"""

import time

import numpy as np
import pytest
from pageui import as_another_program, row, toast
from playwright.sync_api import Page, expect
from test_explore_e2e import at, explore, frames
from test_reading_e2e import cursor_answer, readout

import mock_live

pytestmark = pytest.mark.filterwarnings("ignore:.*is still being written")


@pytest.fixture(autouse=True)
def one_panel(viewer, cfg):
    """One panel per file: its pictures only (the mock writers have several values)."""
    cfg.set_explore({"new_panels": 1})


def pictures(page: Page):
    """The mapping of every picture the page gets from now on."""
    import json

    got = []

    def seen(r):
        if "/api/explore/" in r.url and r.url.endswith("/render") and r.ok:
            got.append(json.loads(r.headers["x-lbd-frame"]))

    page.on("response", seen)
    return got


def wait_for(page: Page, check, what: str, seconds: float = 20):
    """Wait in the page (its responses are heard only while Playwright waits, not in time.sleep)."""
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, what
        page.wait_for_timeout(200)


def test_a_planned_map_being_measured_shows_its_new_rows(viewer, new_page):
    """F-600: the value is made at its full planned size; a row written after the file was
    opened reads its stored value, not "not measured yet"."""
    powers = np.linspace(-60, 0, 12)
    w = mock_live.start(viewer.data / "planned.lbd", powers)
    try:
        for i in range(3):
            w.write(power=i, S21=mock_live.trace(powers[i]))
            w.write(time=float(i), T_mK=12.0)
        w.flush()
        page = new_page("Explore")
        meta = frames(page, lambda: row(page, "planned.lbd.writing").dblclick())
        got = pictures(page)
        for i in range(3, 10):
            w.write(power=i, S21=mock_live.trace(powers[i]))
            w.write(time=float(i), T_mK=12.0)
        w.flush()
        wait_for(page, lambda: len(got) > 0, "no new picture after the rows were written")
        page.wait_for_timeout(1000)
        meta = got[-1]
        a = cursor_answer(page, lambda: page.mouse.click(*at(page, meta, sum(meta["xlim"]) / 2, powers[8])))
        assert "not measured" not in readout(page).first.inner_text(), a
        expect(readout(page).first).to_contain_text("Power = ")
    finally:
        w.close(stopped=True)


def test_a_live_curve_shows_the_range_of_its_data(viewer, new_page):
    """F-605: opened at its first point, then grown: the y range shown with Follow the data on is
    the data's (with matplotlib's 5 % margin), not the ± 0.5 around the first point."""
    w = mock_live.start_curve(viewer.data / "fridge.lbd")
    rng = np.random.default_rng(5)
    try:
        mock_live.cool_down_point(w, 0, 40, 0.0, rng)
        w.flush()
        page = new_page("Explore")
        frames(page, lambda: row(page, "fridge.lbd.writing").dblclick())
        got = pictures(page)
        for i in range(1, 40):
            mock_live.cool_down_point(w, i, 40, float(i), rng)
        w.flush()
        wait_for(page, lambda: got and max(got[-1]["full"][0]) >= 39, "the new points weren't shown")
        page.wait_for_timeout(800)
        import lbd

        shown = got[-1]["full"][1]
        d = lbd.load(w.writing_path)
        spans = []
        for name in ("T_MXC", "T_still", "T_4K"):                      # the value the panel shows
            y = np.asarray(d.values[name].data, float)
            pad = 0.05 * (y.max() - y.min())
            spans.append([y.min() - pad, y.max() + pad])
        assert any(shown == pytest.approx(s, rel=1e-6) for s in spans), (shown, spans)
    finally:
        w.close(stopped=True)


def _live_curve_tab(viewer, new_page, name: str):
    w = mock_live.start_curve(viewer.data / name)
    rng = np.random.default_rng(6)
    for i in range(30):
        mock_live.cool_down_point(w, i, 60, float(i), rng)
    w.flush()
    try:
        page = new_page("Explore")
        meta = frames(page, lambda: row(page, f"{name}.writing").dblclick())
    except BaseException:
        w.close(stopped=True)                    # its writing thread would keep the run from ending
        raise
    return w, page, meta, rng


def test_the_finished_file_keeps_the_zoom_and_the_cursors(viewer, new_page):
    """F-609: zoomed (Follow the data off) with a cursor; the writer finishes; the tab moves to
    the finished file and shows the same zoom and cursor."""
    w, page, meta, rng = _live_curve_tab(viewer, new_page, "zoomed.lbd")
    try:
        page.mouse.move(*at(page, meta, 10, float(np.mean(meta["ylim"]))))
        zoomed = frames(page, lambda: page.mouse.wheel(0, -400))
        expect(explore(page).get_by_role("button", name="Follow the data")).to_have_attribute("aria-pressed", "false")
        cursor_answer(page, lambda: page.mouse.click(*at(page, zoomed, 10, float(np.mean(zoomed["ylim"])))))
        expect(readout(page)).to_have_count(1)
        before = readout(page).first.inner_text()
        page.wait_for_timeout(1200)                                    # remembered a moment later
        for i in range(30, 40):
            mock_live.cool_down_point(w, i, 60, float(i), rng)
    finally:
        w.close(stopped=True)
    got = pictures(page)
    expect(page.get_by_text("Finished: now zoomed.lbd")).to_be_visible()
    wait_for(page, lambda: len(got) > 0, "the finished file wasn't drawn")
    page.wait_for_timeout(1000)
    assert got[-1]["xlim"] == pytest.approx(zoomed["xlim"]) and got[-1]["ylim"] == pytest.approx(zoomed["ylim"])
    expect(readout(page)).to_have_count(1)
    expect(readout(page).first).to_have_text(before)
    expect(explore(page).get_by_role("button", name="Follow the data")).to_have_attribute("aria-pressed", "false")


def test_a_measurement_made_again_under_the_same_name_finishes_in_the_page(viewer, new_page):
    """F-610: measured, finished (the tab moves), the finished file deleted; measured again under
    the same name: the page follows it to its end again."""
    page = new_page("Explore")
    for run in range(2):
        w = mock_live.start_curve(viewer.data / "again.lbd")
        for i in range(30):
            mock_live.cool_down_point(w, i, 60, float(i))
        w.flush()
        try:
            frames(page, lambda: row(page, "again.lbd.writing").dblclick())
            expect(explore(page).locator(".measuring-status")).to_contain_text("Measuring")
        finally:
            w.close(stopped=True)
        expect(toast(page, "Finished: now again.lbd")).to_have_count(1)
        expect(explore(page).locator(".measuring-status")).to_have_count(0)
        expect(page.get_by_role("tab", name="again", exact=True)).to_be_visible()
        if run == 0:
            toast(page, "Finished: now again.lbd").wait_for(state="detached", timeout=15_000)
            as_another_program((viewer.data / "again.lbd").unlink)       # moved away or deleted
            page.wait_for_timeout(2000)                                  # the page sees it gone
            page.get_by_role("button", name="Close again.lbd").first.click()
