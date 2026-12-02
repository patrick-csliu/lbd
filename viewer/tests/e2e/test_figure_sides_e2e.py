"""The left / right choice never builds a split the figure refuses (plan 21.5e, F-001): every
route the Figure page check found draws a figure, with each side showing one unit."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row
from test_histogram_e2e import rendered


def make(viewer):
    """Two pressures (one unit) and a temperature (another), against time."""
    d = lbd.Dataset("sides")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("P_main", 1 + t, axes="t", unit="mbar", label="Main pressure")
    d.add_value("P_still", 2 + t, axes="t", unit="mbar", label="Still pressure")
    d.add_value("T_mxc", 3 + t, axes="t", unit="K", label="Mixing temperature")
    d.plot = {"kind": "curve", "values": ["P_main", "P_still"]}
    d.save(viewer.data / "sides.lbd")


def open_figure(viewer, new_page):
    make(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "sides.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def value_box(fig, label):
    return fig.locator("fieldset.field label.check").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).locator("input")


def side(fig, label):
    return fig.get_by_label(f"Axis of {label}")


def drawn(page, action):
    answer = rendered(page, action)
    expect(page.locator("main:not([hidden]) .tab-body:not([hidden]) .msg-problem")).to_have_count(0)
    return answer["spec"]


def test_left_with_one_unit_draws_one_axis(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    side(fig, "Main pressure").select_option("left")
    # already on the left (one unit): nothing changes, so nothing is drawn again (plan 26, F-1404)
    page.wait_for_timeout(600)
    expect(fig.get_by_role("group", name="View")).not_to_contain_text("changed")
    spec = drawn(page, lambda: side(fig, "Main pressure").select_option("right"))
    assert spec["right"] == ["P_main"]
    assert "right" not in drawn(page, lambda: side(fig, "Main pressure").select_option("left"))


def test_back_to_the_left_with_one_unit(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    assert drawn(page, lambda: side(fig, "Main pressure").select_option("right"))["right"] == ["P_main"]
    assert "right" not in drawn(page, lambda: side(fig, "Main pressure").select_option("left"))


def test_unticking_the_value_on_the_left(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    drawn(page, lambda: side(fig, "Main pressure").select_option("right"))
    spec = drawn(page, lambda: value_box(fig, "Still pressure").click())
    assert spec["values"] == ["P_main"] and "right" not in spec


def test_a_ticked_value_joins_the_side_of_its_unit(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    drawn(page, lambda: value_box(fig, "Still pressure").click())                      # Main pressure only
    drawn(page, lambda: value_box(fig, "Mixing temperature").click())
    assert drawn(page, lambda: side(fig, "Main pressure").select_option("right"))["right"] == ["P_main"]
    spec = drawn(page, lambda: value_box(fig, "Still pressure").click())               # mbar: right, with Main
    assert spec["right"] == ["P_main", "P_still"]
