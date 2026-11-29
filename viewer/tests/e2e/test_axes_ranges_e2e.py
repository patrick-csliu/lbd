"""Limits and ticks on the Figure page (plan 20a §12, 20.20; AxesRanges.tsx): typed and shown in
the units the axes show, stored as the file's numbers in matplotlib's settings (axes.xlim, axes.yticks,
plan 28a §6), each with where its range comes from."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def sweep(viewer, style=None):
    d = lbd.Dataset("notch")
    f = np.linspace(6.99e9, 7.01e9, 101)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("v", 1 - 0.5 / (1 + ((f - 7e9) / 1e6) ** 2), axes="f", unit="V", label="Signal")
    d.plot = {"kind": "curve"}
    if style:
        d.style = style
    d.save(viewer.data / "notch.lbd")
    return viewer.data / "notch.lbd"


def open_axes(viewer, new_page, style=None):
    path = sweep(viewer, style)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "notch.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    return page, section(fig, "Axes"), path, first


def test_limits_are_typed_in_shown_units_and_stored_in_base_units(viewer, new_page):
    page, axes, path, first = open_axes(viewer, new_page)
    assert first["spec"]["shown"]["x"]["unit"] == "GHz"
    x = axes.get_by_role("group", name="Limits x")
    expect(x).to_contain_text("(GHz)")
    expect(x.locator(".src-chip")).to_have_text("automatic")
    rendered(page, lambda: (x.get_by_label("x from").fill("6.995"), x.get_by_label("x from").press("Enter")))
    answer = rendered(page, lambda: (x.get_by_label("x to").fill("7.005"), x.get_by_label("x to").press("Enter")))
    assert answer["spec"]["axes"]["xlim"] == [6.995e9, 7.005e9]
    expect(x.locator(".src-chip")).to_have_text("this plot")
    expect(x.get_by_label("x from")).to_have_value("6.995")
    page.get_by_role("group", name="View").get_by_role("button", name="Save view").click()
    page.wait_for_timeout(500)
    assert lbd.load(path).plot["axes"]["xlim"] == [6.995e9, 7.005e9]


def test_ticks_at_chosen_values_and_a_bad_number_is_refused(viewer, new_page):
    page, axes, _, _ = open_axes(viewer, new_page)
    y = axes.get_by_role("group", name="Ticks y")
    # the y axis shows mV here (the data are 0.5 … 1 V)
    answer = rendered(page, lambda: (y.get_by_label("y ticks").fill("600, 800, 1000"), y.get_by_label("y ticks").press("Enter")))
    assert answer["spec"]["axes"]["yticks"] == [0.6, 0.8, 1]
    expect(y.get_by_label("y ticks")).to_have_value("600, 800, 1000")
    box = y.get_by_label("y ticks")
    box.fill("0.5, x")
    box.press("Enter")
    expect(box).to_have_class("bad")


def test_a_fixed_scale_is_shown_as_where_the_range_comes_from(viewer, new_page):
    page, axes, _, first = open_axes(viewer, new_page, style={"quantities": {"v": {"vmin": 0, "vmax": 2}}})
    y = axes.get_by_role("group", name="Limits y")
    expect(y.locator(".src-chip")).to_have_text("fixed scale")
    factor = first["spec"]["shown"]["y"]["factor"]                  # 2 V, in the unit shown (mV here)
    expect(y.get_by_label("y to")).to_have_attribute("placeholder", f"{2 * factor:g}")
    axes.screenshot(path=str(viewer.data.parent / "axes.png"))
