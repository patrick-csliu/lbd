"""Values of two units in one Explore panel, in a real browser (check 3, F-3108 to F-3114): the
right-hand axis in Limits and under the mouse, a dashed curve's mark, and the table of every trace."""

import re

import lbd
import numpy as np
import pytest
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import at, explore, frames
from test_reading_e2e import cursor_answer


@pytest.fixture
def two_units(viewer):
    """A level in V and a phase in rad over a drive of 0 to 0.5 V."""
    x = np.linspace(0, 0.5, 101)
    d = lbd.Dataset(title="Two units")
    d.add_axis("drive", x, unit="V", label="Drive")
    d.add_value("level", 0.0123456789 + 0.04 * np.sin(12 * x), axes="drive", unit="V", label="Reflected level")
    d.add_value("phase", 0.1123456789 + x / 3, axes="drive", unit="rad", label="Phase")
    d.plot = {"kind": "curve", "values": ["level", "phase"]}
    d.save(viewer.data / "two units.lbd")


def both_shown(page):
    frames(page, lambda: row(page, "two units.lbd").dblclick())
    phase = explore(page).get_by_role("checkbox", name="Phase")
    if not phase.is_checked():
        return frames(page, phase.check)
    return frames(page, lambda: explore(page).get_by_role("button", name="Reset view").click())


def test_limits_name_each_axis_and_take_the_right_one(two_units, new_page):
    page = new_page("Explore")
    both_shown(page)
    explore(page).get_by_role("button", name="Limits").click()
    limits = explore(page).locator(".explore-limits")
    expect(limits.locator(".number-range > span:first-child")).to_have_text(
        ["Horizontal Drive (mV)", "Left Reflected level (mV)", "Right Phase (rad)"])
    expect(limits).to_contain_text("The left and the right axis move together.")
    # every number is read whole in its box
    for box in limits.get_by_role("textbox").all():
        assert box.evaluate("e => e.scrollWidth <= e.clientWidth"), box.input_value()
    to = limits.get_by_label("Right to")
    to.fill("0.5")
    meta = frames(page, lambda: to.press("Enter"))
    right = meta["right"]
    assert (meta["ylim"][1] - right["offset"]) / right["scale"] == pytest.approx(0.5)
    expect(to).to_have_value("0.5")


def test_the_number_under_the_mouse_is_written_as_the_axes_write_it(two_units, new_page):
    page = new_page("Explore")
    meta = both_shown(page)
    (x0, x1), (y0, y1) = meta["xlim"], meta["ylim"]
    page.mouse.move(*at(page, meta, x0 + (x1 - x0) / 2, y0 + (y1 - y0) / 2))
    under = explore(page).locator(".mouse-at")
    expect(under).to_have_text(re.compile(r"^x = 2(49|50|51)(\.\d+)? mV, left = −?[\d.]+ mV, right = [\d.]+ rad$"))
    # beside the cursors' numbers, not over the picture
    box, plot = under.bounding_box(), explore(page).locator(".explore-host").bounding_box()
    assert box["y"] + box["height"] <= plot["y"] + 1


def test_a_dashed_curve_keeps_its_dashes_and_the_table_names_every_trace(two_units, new_page):
    page = new_page("Explore")
    page.add_init_script("""(() => {
      const set = CanvasRenderingContext2D.prototype.setLineDash;
      window.dashes = [];
      CanvasRenderingContext2D.prototype.setLineDash = function (d) {
        if (this.canvas.classList.contains("explore-overlay")) window.dashes.push([...d]);
        return set.call(this, d);
      };
    })()""")
    page.reload()
    meta = both_shown(page)
    explore(page).get_by_role("button", name="Vertical").click()
    (x0, x1), _ = meta["xlim"], meta["ylim"]
    cursor_answer(page, lambda: page.mouse.click(*at(page, meta, x0 + (x1 - x0) / 3, meta["ylim"][0])))
    page.keyboard.down("Shift")
    a = cursor_answer(page, lambda: page.mouse.click(*at(page, meta, x0 + (x1 - x0) / 2, meta["ylim"][1])))
    page.keyboard.up("Shift")
    dash = next(c["line_dash"] for c in a["cursors"] if c["trace"] == 1)
    page.wait_for_function("d => window.dashes.some(e => JSON.stringify(e) === JSON.stringify(d))", arg=dash)
    panel = explore(page).locator(".cursor-panel")
    expect(panel.locator(".cursor-line-head")).to_contain_text("Every trace at the cursors")
    table = panel.locator(".cursor-table")
    expect(table.locator("thead th")).to_have_text(["Trace", "1", "2", "Δ"])
    assert table.evaluate("e => e.scrollWidth <= e.clientWidth")                 # no column cut off
