"""Plan 26 item 4 and the findings of its root (F-1500, F-1505, F-1503, F-1502, F-1506): every
reset to "all of the data" shows the data as it is shown (after the operations and equations),
never the stored data's range; a new equation shows its axis whole; a change of only an axis's
unit prefix converts the view and the cursors; a refused picture is asked for once."""

import re

import lbd
import numpy as np
import pytest
from pageui import row
from playwright.sync_api import Page, expect
from test_explore_e2e import at, explore, frames


def fits(meta, axes=(0, 1), margin=0.25):
    """The view holds every shown point (`full`: the server's range of the data as shown) and no
    more than a margin around it."""
    for a in axes:
        lo, hi = sorted(meta["xlim"] if a == 0 else meta["ylim"])
        f0, f1 = sorted(meta["full"][a])
        span = f1 - f0
        assert lo <= f0 + 1e-9 * span and hi >= f1 - 1e-9 * span, (a, meta["xlim"], meta["ylim"], meta["full"])
        assert hi - lo <= span * (1 + margin), (a, meta["xlim"], meta["ylim"], meta["full"])


def processing(page: Page):
    view = explore(page)
    for s in view.locator("details.fold-card").all():
        if not s.evaluate("d => d.open"):
            s.locator(":scope > summary .fold-title").click()
    return view.locator(".operations")


def add_operation(page: Page, name: str):
    ops = processing(page)
    ops.get_by_role("button", name="+ Add operation ▾").click()
    return frames(page, lambda: page.locator(".context-menu").get_by_role("menuitem", name=name, exact=True).click())


def equation(page: Page, axis: str, text: str):
    ops = processing(page)
    if not ops.locator(".equations").evaluate("d => d.open"):
        ops.locator(".equations > summary").click()
    box = ops.get_by_label(f"Equation for {axis}")
    box.fill(text)
    return frames(page, lambda: box.press("Enter"))


@pytest.fixture()
def iq(viewer):
    """Two clouds of I/Q shots, far from 0 and tilted: a rotation moves them a lot (readout_iq)."""
    rng = np.random.default_rng(7)
    centers = np.array([0.6 + 0.2j, -0.1 + 0.55j])
    shots = centers[:, None] + 0.05 * (rng.normal(size=(2, 400)) + 1j * rng.normal(size=(2, 400)))
    d = lbd.Dataset(title="Readout I/Q")
    d.add_axis("prep", [0.0, 1.0], label="Prepared state")
    d.add_axis("shot", np.arange(400.0), label="Shot")
    d.add_value("IQ", shots, axes=["prep", "shot"], unit="V", label="Readout")
    d.plot = {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}
    d.save(viewer.data / "iq.lbd")


@pytest.fixture()
def wiggle(viewer):
    """2 V with a 5 mV wiggle, five traces: Subtract the mean moves it to ±5 mV."""
    t = np.linspace(0, 1e-6, 200)
    d = lbd.Dataset(title="Wiggle")
    d.add_axis("power", np.arange(5.0) * 10 - 40, unit="dBm")
    d.add_axis("t", t, unit="s")
    d.add_value("v", 2 + 5e-3 * np.sin(np.outer(np.arange(1.0, 6.0), t) * 2e7), axes=["power", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "power"}
    d.save(viewer.data / "wiggle.lbd")


def test_equal_axes_on_and_off_with_auto_rotate_fit_the_rotated_points(iq, new_page):
    """Item 4, as the user saw it: Equal axes on, then off, showed the stored points' range."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "iq.lbd").dblclick())
    view = explore(page)
    rotated = add_operation(page, "Auto-rotate each trace")
    fits(rotated)
    equal = view.get_by_role("checkbox", name="Equal axes")
    on = frames(page, lambda: equal.click())
    assert on["equal"]
    for a in (0, 1):                                             # every point in view …
        lo, hi = sorted(on["xlim"] if a == 0 else on["ylim"])
        assert lo <= min(on["full"][a]) + 1e-9 and hi >= max(on["full"][a]) - 1e-9

    def tight(a):
        try:
            fits(on, axes=(a,))
            return True
        except AssertionError:
            return False
    assert tight(0) or tight(1)                                  # … one axis fits them, the other is widened
    off = frames(page, lambda: equal.click())
    fits(off)


def test_another_plot_type_and_back_with_an_operation(wiggle, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "wiggle.lbd").dblclick())
    fits(add_operation(page, "Subtract the mean"))
    kind = explore(page).get_by_label("Plot type")
    fits(frames(page, lambda: kind.select_option("heatmap")))
    fits(frames(page, lambda: kind.select_option("curve")))


def test_another_plot_type_and_back_with_an_equation(wiggle, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "wiggle.lbd").dblclick())
    fits(equation(page, "y", "y * 1000 + 50"))
    kind = explore(page).get_by_label("Plot type")
    frames(page, lambda: kind.select_option("heatmap"))
    fits(frames(page, lambda: kind.select_option("curve")))


def test_following_the_data_another_trace_choice_with_an_operation(wiggle, new_page):
    page = new_page("Explore")
    frames(page, lambda: row(page, "wiggle.lbd").dblclick())
    add_operation(page, "Subtract the mean")
    fits(frames(page, lambda: explore(page).get_by_label("One curve per").select_option("none")))


def test_a_new_equation_shows_its_axis_whole_and_keeps_the_other_zoom(wiggle, new_page):
    """F-1505: after a zoom (Follow off) `x = x * 3` kept the old numbers: an empty plot."""
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "wiggle.lbd").dblclick())
    page.mouse.move(*at(page, meta, sum(meta["xlim"]) / 2, sum(meta["ylim"]) / 2))
    zoomed = frames(page, lambda: page.mouse.wheel(0, -500))
    expect(explore(page).get_by_role("button", name="Follow the data")).to_have_attribute("aria-pressed", "false")
    after = equation(page, "x", "x * 3")
    fits(after, axes=(0,))                                       # x: all of the new numbers
    assert after["ylim"] == pytest.approx(zoomed["ylim"])        # y: the zoom kept


def test_follow_off_a_prefix_change_keeps_the_view(viewer, cfg, new_page):
    """F-1503 and F-1502: another value of the same quantity in another prefix (V → mV), Follow
    off: the same numbers stay in view. The plot draws the file's numbers (plan 28a, D1): only the
    tick labels' prefix changes, so nothing is converted."""
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="Two values")
    d.add_axis("t", np.linspace(0, 1, 100), unit="s")
    d.add_value("big", 5 + np.sin(np.linspace(0, 6, 100)), axes="t", unit="V")
    d.add_value("small", 2e-3 * np.sin(np.linspace(0, 6, 100)), axes="t", unit="V")
    d.plot = {"kind": "curve", "values": ["big"]}
    d.save(viewer.data / "two.lbd")
    page = new_page("Explore")
    first = frames(page, lambda: row(page, "two.lbd").dblclick())
    explore(page).get_by_role("button", name="Follow the data").click()
    view = explore(page)
    frames(page, lambda: view.get_by_role("checkbox", name=re.compile(r"^small")).click())
    after = frames(page, lambda: view.get_by_role("checkbox", name=re.compile(r"^big")).click())
    assert after["shown"]["y"]["factor"] / first["shown"]["y"]["factor"] == pytest.approx(1000)   # V, then mV
    assert after["ylim"] == pytest.approx(first["ylim"])


def test_a_cursor_stays_when_only_the_prefix_changes(viewer, cfg, new_page):
    """F-1502: Subtract the mean (shown in mV), operations off (V again), Follow off: only the
    prefix changed, yet the cursors were removed."""
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset(title="Volts")
    d.add_axis("t", np.linspace(0, 1, 200), unit="s")
    d.add_value("v", 5 + 1e-3 * np.sin(np.linspace(0, 12, 200)), axes="t", unit="V")
    d.save(viewer.data / "volts.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "volts.lbd").dblclick())
    mean = add_operation(page, "Subtract the mean")
    explore(page).get_by_role("button", name="Follow the data").click()
    page.mouse.click(*at(page, mean, 0.5, 0))
    pick = explore(page).locator(".explore-pick").first
    expect(pick).to_contain_text("t = ")
    where = re.search(r"t = [\d.]+ \w?s", pick.inner_text()).group(0)
    off = frames(page, lambda: processing(page).get_by_role("checkbox", name="on", exact=True).click())
    assert off["shown"]["y"]["factor"] / mean["shown"]["y"]["factor"] == pytest.approx(1e-3)   # mV, then V
    expect(pick).to_contain_text(where)                                   # the cursor stayed, at the same point
    expect(explore(page).locator(".explore-readout")).not_to_contain_text("Cursors removed")


def test_a_cursor_goes_when_the_axis_shows_another_quantity(wiggle, new_page):
    """F-1502: a cursor on an FFT spectrum stayed, clamped to the time axis, after FFT was off."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "wiggle.lbd").dblclick())
    fft = add_operation(page, "FFT")
    page.mouse.click(*at(page, fft, sum(fft["xlim"]) / 3, sum(fft["ylim"]) / 2))
    expect(explore(page).locator(".explore-pick").first).to_be_visible()
    ops = processing(page)
    frames(page, lambda: ops.get_by_role("checkbox", name=re.compile("^FFT")).first.click())
    expect(explore(page).locator(".explore-pick")).to_have_count(0)
    expect(explore(page).locator(".explore-readout")).to_contain_text("Cursors removed: the horizontal axis shows another quantity now.")


def test_a_refused_picture_is_asked_for_once(viewer, new_page):
    """F-1506: numbers the drawing can't take (1e300 and more, in a unit without a prefix): the
    page asked for the refused picture again without end, hundreds of times a second."""
    d = lbd.Dataset(title="Huge")
    d.add_axis("x", np.arange(10.0), unit="mm")
    d.add_value("h", np.linspace(1.0e300, 1.5e300, 10), axes="x", unit="mm")
    d.save(viewer.data / "huge.lbd")
    page = new_page("Explore")
    asked = []
    page.on("request", lambda r: asked.append(r) if r.url.endswith("/render") else None)
    row(page, "huge.lbd").dblclick()
    expect(explore(page).locator(".explore-error")).to_be_visible()
    page.wait_for_timeout(1500)
    assert len(asked) <= 2
    explore(page).locator(".explore-error summary").click()
    expect(explore(page).locator(".explore-error")).to_contain_text("too large to draw")
    expect(explore(page).locator(".explore-error")).not_to_contain_text("type limits")
