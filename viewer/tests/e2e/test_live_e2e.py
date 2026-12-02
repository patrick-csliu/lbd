"""Files being measured in a real browser (plan 9): the status line with its progress (steady
width), the tab moving to the finished file with a message, a copy from another computer, and
the settings that choose what the status line shows."""

import json
import re

import lbd
import numpy as np
import pytest
from pageui import open_settings, row
from playwright.sync_api import Page, expect
from test_explore_e2e import explore, frames


def sweep_writer(viewer, name="live.lbd", rows=10):
    w = lbd.Writer(viewer.data / name, title="Live sweep")
    w.add_axis("power", np.arange(float(rows)), unit="dBm")
    w.add_axis("freq", np.linspace(1e9, 2e9, 5), unit="Hz")
    w.add_value("S21", axes=["power", "freq"])
    return w


def status(page: Page):
    return explore(page).locator(".measuring-status")


def test_the_status_line_then_the_finished_file(viewer, new_page):
    w = sweep_writer(viewer)
    for i in range(3):
        w.write(power=i, S21=np.full(5, float(i)))
    w.flush()
    # the heartbeat with these 15 points now (by itself: up to 5 s later, too slow for a busy runner)
    w._beat_now(force=True)
    try:
        page = new_page("Explore")
        frames(page, lambda: row(page, "live.lbd.writing").dblclick())
        expect(status(page)).to_contain_text("Measuring")
        # the pace decides the rounding (live.progress_parts): "30.0 %" and 15 points while slow,
        # "30 %" and 10 points on a fast computer
        expect(status(page).locator(".measuring-part").filter(has_text="%").first).to_have_text(re.compile(r"30(\.0)? %"))
        expect(status(page)).to_contain_text(re.compile(r"\b(15|10) of 50 points"))
        points = status(page).locator(".measuring-part").filter(has_text="points")
        width = points.bounding_box()["width"]
        expect(page.get_by_role("tab", name=re.compile(r"being measured\s*Live sweep"))).to_be_visible()   # the file's title
        for i in range(3, 6):
            w.write(power=i, S21=np.full(5, float(i)))
        w.flush()
        w._beat_now(force=True)
        expect(status(page)).to_contain_text("30 of 50 points")
        assert points.bounding_box()["width"] == pytest.approx(width, abs=0.5)    # the line didn't move
    finally:
        w.close(stopped=True)
    expect(page.get_by_text("Finished: now live.lbd")).to_be_visible()
    expect(page.get_by_role("tab", name="Live sweep", exact=True)).to_be_visible()
    expect(status(page)).to_have_count(0)


def test_a_copy_measured_on_another_computer(viewer, new_page):
    w = sweep_writer(viewer, "copy.lbd")
    w.write(power=0, S21=np.zeros(5))
    w._abandon()                                     # here it's only a copy: no writer holds it
    beat = viewer.data / "copy.lbd.live"
    content = json.loads(beat.read_text(encoding="utf-8"))
    content["computer"] = "LAB-PC"
    beat.write_text(json.dumps(content), encoding="utf-8")
    page = new_page("Explore")
    frames(page, lambda: row(page, "copy.lbd.writing").dblclick())
    expect(status(page)).to_contain_text("Measuring on LAB-PC")
    expect(status(page).get_by_role("button")).to_have_count(0)          # no Recover while it may still run


def test_the_settings_choose_the_parts(viewer, new_page):
    w = sweep_writer(viewer, "parts.lbd")
    w.write(power=0, S21=np.zeros(5))
    w.flush()
    try:
        page = new_page("Explore")
        frames(page, lambda: row(page, "parts.lbd.writing").dblclick())
        expect(status(page)).to_contain_text("%")
        box = open_settings(page, "Measurements").get_by_label("Percentage")
        box.click()                                    # saved, then shown unchecked (the server's answer)
        expect(box).not_to_be_checked()
        page.keyboard.press("Escape")
        expect(status(page)).not_to_contain_text("%")
        expect(status(page)).to_contain_text("points")
    finally:
        w.close(stopped=True)


def test_a_measurement_finishing_while_selected_in_the_library_shows_no_error(viewer, new_page):
    """16.54: the Library's selected file is a measurement that finishes: its selection follows the
    finished file, and no red "This file can't be read" appears on the way."""
    from test_library_e2e import lib_row

    w = sweep_writer(viewer, "selected.lbd")
    w.write(power=0, S21=np.zeros(5))
    w.flush()
    page = new_page("Library")
    try:
        lib_row(page, "Live sweep").first.click(timeout=20_000)
        expect(page.locator(".library-detail .path-name")).to_have_text("selected.lbd.writing")
    finally:
        w.close(stopped=True)
    errors = []
    watch = page.locator(".library-detail .msg-problem")
    for _ in range(20):                                    # through the finish: never the red box
        if watch.count():
            errors.append(watch.first.inner_text())
        page.wait_for_timeout(150)
    assert not errors
    expect(page.locator(".library-detail .path-name")).to_have_text("selected.lbd", timeout=15_000)
    expect(page.locator(".library-detail .msg-problem")).to_have_count(0)


def test_the_display_controls_stay_still_while_a_measurement_grows(viewer, new_page):
    """16.55: while the file grows (read again each time), no control of the Display section
    disappears for a moment: their places stay the same."""
    w = sweep_writer(viewer, "grows.lbd", rows=30)
    for i in range(3):
        w.write(power=i, S21=np.full(5, float(i)))
    w.flush()
    try:
        page = new_page("Explore")
        frames(page, lambda: row(page, "grows.lbd.writing").dblclick())
        display = explore(page).locator("details.fold-card", has_text="Display").first
        if not display.evaluate("d => d.open"):
            display.locator(":scope > summary .fold-title").click()
        page.wait_for_timeout(1500)
        heights = []
        watch = ("d => { const out = []; const t = setInterval(() => out.push(d.getBoundingClientRect().height), 40);"
                 " window.__heights = out; window.__stop = () => clearInterval(t); }")
        display.evaluate(watch)
        for i in range(3, 9):                                     # the file grows six times
            w.write(power=i, S21=np.full(5, float(i)))
            w.flush()
            w._beat_now(force=True)
            page.wait_for_timeout(700)
        heights = page.evaluate("() => { window.__stop(); return window.__heights; }")
    finally:
        w.close(stopped=True)
    assert heights and max(heights) - min(heights) <= 2, sorted(set(round(h) for h in heights))



def test_live_updates_are_paced_and_the_last_one_is_shown(viewer, new_page, monkeypatch):
    """Plan 19 (19.15): a file written fast is opened again at most every max(2 s, twice as long as
    the last update took), never while the last update is still being drawn; pictures keep coming,
    and once writing stops the newest data is shown. An update (the session adding the new rows,
    19.15 step 2; or opening the file again) is made slow here (1.5 s, as a large file): without
    the pacing a new version came every 2 s (the page's check for changes)."""
    import time

    from lbd_viewer.explore import ExploreSession

    opening = ExploreSession.__init__

    def slow(self, *a, **k):
        time.sleep(1.5)
        opening(self, *a, **k)

    monkeypatch.setattr(ExploreSession, "__init__", slow)
    extending = ExploreSession.extend

    def slow_extend(self, *a, **k):
        time.sleep(1.5)
        return extending(self, *a, **k)

    monkeypatch.setattr(ExploreSession, "extend", slow_extend)

    w = sweep_writer(viewer, "fast.lbd", rows=400)
    w.write(power=0, S21=np.zeros(5))
    w.flush()
    w._beat_now(force=True)
    try:
        page = new_page("Explore")
        frames(page, lambda: row(page, "fast.lbd.writing").dblclick())
        opens, metas = [], []

        def seen(r):
            url = r.url.split("?")[0]
            if r.request.method == "POST" and (url.endswith("/api/explore") or url.endswith("/extend")):
                opens.append(time.monotonic())
            elif "/api/explore/" in url and url.endswith("/render") and r.ok:
                metas.append(json.loads(r.headers["x-lbd-frame"]))

        page.on("response", seen)
        start, i = time.monotonic(), 1
        while time.monotonic() - start < 14:                            # a row every 50 ms for 14 s
            w.write(power=i, S21=np.full(5, float(i)))
            w.flush()
            i += 1
            page.wait_for_timeout(50)                                   # (lets the page's events in)
        last = i - 1
        w._beat_now(force=True)
        assert len(opens) >= 2, f"pictures stopped coming: {len(opens)} updates in 14 s"
        gaps = np.diff(opens)
        assert (gaps > 2.9).all(), f"updates closer than twice the 1.5 s an update takes: {gaps.round(2).tolist()}"

        def shows_last():
            return any(np.max(np.ravel(m["full"])) >= last for m in metas[-3:])

        deadline = time.monotonic() + 20                                # writing stopped: the newest comes
        while not shows_last():
            assert time.monotonic() < deadline, "the newest data wasn't shown after writing stopped"
            page.wait_for_timeout(200)
    finally:
        w.close(stopped=True)


def test_a_measured_file_adds_its_new_rows_without_opening_it_again(viewer, new_page):
    """Plan 19 (19.15 step 2): a new version of a file being measured is added to the session
    (only the new rows are read), not opened anew; the picture shows the new data."""
    import time

    w = sweep_writer(viewer, "rows.lbd", rows=100)
    for i in range(3):
        w.write(power=i, S21=np.full(5, float(i)))
    w.flush()
    w._beat_now(force=True)
    try:
        page = new_page("Explore")
        frames(page, lambda: row(page, "rows.lbd.writing").dblclick())
        opens, extends, metas = [], [], []

        def seen(r):
            url = r.url.split("?")[0]
            if r.request.method == "POST" and url.endswith("/api/explore"):
                opens.append(url)
            elif url.endswith("/extend") and r.ok:
                extends.append(r.json())
            elif "/api/explore/" in url and url.endswith("/render") and r.ok:
                metas.append(json.loads(r.headers["x-lbd-frame"]))

        page.on("response", seen)
        for i in range(3, 30):
            w.write(power=i, S21=np.full(5, float(i)))
        w.flush()
        deadline = time.monotonic() + 20
        while not any(np.max(np.ravel(m["full"])) >= 29 for m in metas[-3:]):
            assert time.monotonic() < deadline, "the new rows weren't shown"
            page.wait_for_timeout(200)
        assert extends and all(e["extended"] for e in extends) and not opens, (len(extends), len(opens))
    finally:
        w.close(stopped=True)
