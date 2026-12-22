"""The ‹ › step buttons beside a slider (plan 21.1, SliceControl), on the Figure page and in
Explore: each moves one point, they are disabled at the ends, and holding one walks on, in Explore
never faster than the answers come back (no queue of requests)."""

import numpy as np
import pytest
from playwright.sync_api import Page, expect

import lbd
from pageui import open_file, row

POWERS = np.arange(-70.0, 1.0, 5.0)                       # 15 points: -70, -65, -60 …


@pytest.fixture
def sweep(viewer):
    d = lbd.Dataset(title="Power sweep")
    d.add_axis("power", POWERS, unit="dBm", label="Power")
    d.add_axis("freq", np.linspace(7e9, 7.01e9, 51), unit="Hz", label="Frequency")
    d.add_value("S21", np.outer(POWERS, np.ones(51)), axes=["power", "freq"])
    d.plot = {"kind": "curve", "series": "none"}           # one curve: power is a slider
    d.save(viewer.data / "power_sweep.lbd")

    # a larger map per power (Explore draws each step anew)
    n = 6
    d = lbd.Dataset(title="Maps")
    d.add_axis("power", np.arange(n, dtype=float), unit="dBm", label="Power")
    d.add_axis("y", np.arange(300.0), label="Y")
    d.add_axis("x", np.arange(400.0), label="X")
    d.add_value("v", np.random.default_rng(0).normal(size=(n, 300, 400)), axes=["power", "y", "x"])
    d.plot = {"kind": "heatmap", "x": "x", "y": "y"}
    d.save(viewer.data / "maps.lbd")


def check_steps(where, slider: str, values, length: int):
    """‹ disabled at point 1; › twice: point 3 and its value; holding › walks to the end."""
    prev = where.get_by_role("button", name=f"{slider} previous point")
    nxt = where.get_by_role("button", name=f"{slider} next point")
    box = where.get_by_label(f"{slider} value")
    head = where.locator(".slice-head", has_text=slider)
    expect(head).to_contain_text(f"point 1 of {length}")
    expect(prev).to_be_disabled()                          # at point 1
    expect(prev).to_have_attribute("title", "Previous point")
    expect(nxt).to_have_attribute("title", "Next point")
    nxt.click()
    nxt.click()
    expect(head).to_contain_text(f"point 3 of {length}")
    expect(box).to_have_value(values[2])
    prev.click()
    expect(head).to_contain_text(f"point 2 of {length}")
    # holding › walks on and stops at the end
    nxt.hover()
    where.page.mouse.down()
    expect(head).to_contain_text(f"point {length} of {length}", timeout=15_000)
    where.page.mouse.up()
    expect(nxt).to_be_disabled()
    expect(prev).to_be_enabled()
    # the keyboard: one step per press
    prev.focus()
    where.page.keyboard.press("Enter")
    expect(head).to_contain_text(f"point {length - 1} of {length}")


def test_figure_page_steps(sweep, new_page):
    page = new_page()
    open_file(page, "power_sweep.lbd")
    check_steps(page.locator(".tab-body:not([hidden])"), "Power", ["-70", "-65", "-60"], len(POWERS))


def test_explore_steps_and_holding_never_queues_requests(sweep, new_page, cfg):
    cfg.set_explore({"new_panels": 1})
    page = new_page("Explore")
    row(page, "maps.lbd").dblclick()
    where = page.locator("main:not([hidden])")
    expect(where.locator(".slice-head", has_text="Power")).to_contain_text("point 1 of 6", timeout=15_000)

    # every slider request (a new spec) counted, and how many were on their way at once
    open_now, most, sent = [0], [0], [0]

    def is_spec(r):
        return "/api/explore/" in r.url and r.url.endswith("/spec")

    def started(r):
        if is_spec(r):
            sent[0] += 1
            open_now[0] += 1
            most[0] = max(most[0], open_now[0])

    def ended(r):
        if is_spec(r):
            open_now[0] -= 1

    page.on("request", started)
    page.on("requestfinished", ended)
    page.on("requestfailed", ended)
    check_steps(where, "Power", ["0", "1", "2"], 6)
    page.wait_for_timeout(500)
    assert most[0] <= 2                                   # two quick clicks may overlap; holding never queues
    assert sent[0] <= 8                                   # 2 clicks + 1 back + at most 4 held steps + 1 key


def check_steps_after_a_drag(where, slider: str, length: int):
    """Plan 43: after the slider is dragged (or a value typed), ‹ › step from the point shown, not
    from where the buttons last went (› to the second last point, drag back to 1, › went to the end;
    from the end, › did nothing)."""
    nxt = where.get_by_role("button", name=f"{slider} next point")
    drag = where.get_by_label(f"{slider} position")
    head = where.locator(".slice-head", has_text=slider)
    drag.fill("0")
    expect(head).to_contain_text(f"point 1 of {length}")
    for _ in range(length - 2):
        nxt.click()
    expect(head).to_contain_text(f"point {length - 1} of {length}")
    drag.fill("0")
    expect(head).to_contain_text(f"point 1 of {length}")
    nxt.click()
    expect(head).to_contain_text(f"point 2 of {length}")
    # from the end: dragged back, › moves on
    drag.fill(str(length - 1))
    expect(head).to_contain_text(f"point {length} of {length}")
    drag.fill("1")
    expect(head).to_contain_text(f"point 2 of {length}")
    nxt.click()
    expect(head).to_contain_text(f"point 3 of {length}")
    # quick clicks still each count
    nxt.click()
    nxt.click()
    expect(head).to_contain_text(f"point 5 of {length}")


def test_figure_page_steps_after_a_drag(sweep, new_page):
    page = new_page()
    open_file(page, "power_sweep.lbd")
    check_steps_after_a_drag(page.locator(".tab-body:not([hidden])"), "Power", len(POWERS))


def test_explore_steps_after_a_drag(sweep, new_page, cfg):
    cfg.set_explore({"new_panels": 1})
    page = new_page("Explore")
    row(page, "maps.lbd").dblclick()
    where = page.locator("main:not([hidden])")
    expect(where.locator(".slice-head", has_text="Power")).to_contain_text("point 1 of 6", timeout=15_000)
    check_steps_after_a_drag(where, "Power", 6)
