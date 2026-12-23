"""The Figure page bugs the recheck of plan 21 found (plan 22.9): F-020, F-022, F-021, F-003,
F-023, F-009. Each from its reproduction in planning/project-check/findings.md."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
import mock_values as mock
from pageui import plot_type, row, section
from test_histogram_e2e import rendered


def open_figure(viewer, new_page, data, name):
    data.save(viewer.data / name)
    page = new_page("Figure")
    rendered(page, lambda: row(page, name).dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def value_box(fig, label):
    return fig.locator("fieldset.field label.check").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).locator("input")


def notes(fig):
    return fig.get_by_role("list", name="Notes about this plot")


def no_error(fig):
    expect(fig.locator(".msg-problem")).to_have_count(0)


def test_f020_values_off_the_horizontal_values_axes_are_not_offered(viewer, new_page):
    d = lbd.Dataset("pair")
    p, f = np.linspace(-60, 0, 7), np.linspace(1, 2, 30)
    d.add_axis("p", p, unit="dBm", label="Level")
    d.add_axis("f", f, unit="Hz", label="Rate")
    d.add_value("width", 1 + p / 100, axes="p", unit="Hz", label="Width")
    d.add_value("centre", 1 + p / 200, axes="p", unit="Hz", label="Centre")
    d.add_value("ref", np.sin(f), axes="f", unit="V", label="Reference")
    d.plot = {"kind": "curve", "values": ["width"]}
    page, fig = open_figure(viewer, new_page, d, "pair.lbd")
    rendered(page, lambda: fig.get_by_label("Horizontal axis").select_option("centre"))
    expect(value_box(fig, "Reference")).to_be_disabled()
    expect(fig.locator("label.check.cant").filter(has_text="Reference")).to_have_attribute("title", re.compile("horizontal axis"))
    no_error(fig)


def test_f022_a_slider_axis_chosen_as_horizontal_leaves_the_slider(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.single_shot_iq(True), "iq.lbd")
    rendered(page, lambda: plot_type(page).select_option("curve"))
    slider = fig.get_by_label(re.compile(r"Readout power position"))
    if slider.count():
        rendered(page, lambda: slider.press("ArrowRight"))
    answer = rendered(page, lambda: fig.get_by_label("Horizontal axis").select_option("readout_power"))
    assert "readout_power" not in (answer["spec"].get("index") or {})
    no_error(fig)


def test_f021_right_axis_limits_go_when_the_plot_has_no_right_axis(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.many_values(True), "many.lbd")
    for label in ("Main pressure", "T mxc"):
        if not value_box(fig, label).is_checked():
            rendered(page, lambda label=label: value_box(fig, label).click())
    for label in ("T 50K", "T 4K", "T still", "Still pressure", "Still heater", "Flow"):
        if value_box(fig, label).is_checked():
            rendered(page, lambda label=label: value_box(fig, label).click())
    right = section(fig, "Axes").get_by_role("group", name="Limits right")
    rendered(page, lambda: (right.get_by_label("right from").fill("1"), right.get_by_label("right from").press("Enter")))
    answer = rendered(page, lambda: plot_type(page).select_option("bars"))
    assert "right_axes" not in answer["spec"]
    expect(notes(fig).filter(has_text="isn't used")).to_have_count(0)


def test_f003_a_series_curve_look_goes_with_its_curve(viewer, new_page):
    """It stays while its curve is drawn, also beside a second value (which keeps One curve per, plan 45)."""
    d = lbd.Dataset("series")
    p, t = np.array([1.0, 2.0, 3.0]), np.linspace(0, 1, 20)
    d.add_axis("p", p, unit="V", label="Level")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("a", np.outer(p, t), axes=["p", "t"], unit="V", label="First")
    d.add_value("b", np.outer(p, 1 - t), axes=["p", "t"], unit="V", label="Second")
    d.plot = {"kind": "curve", "values": ["a"], "series": "p"}
    page, fig = open_figure(viewer, new_page, d, "series.lbd")
    curves = section(fig, "Curves")
    answer = rendered(page, lambda: curves.locator("select[aria-label^='Marker of']").nth(2).select_option("o"))
    assert answer["spec"]["lines"] == [{"value": "a", "index": 2, "marker": "o"}]
    answer = rendered(page, lambda: value_box(fig, "Second").click())
    assert answer["spec"]["lines"] == [{"value": "a", "index": 2, "marker": "o"}] and answer["spec"]["series"] == "p"
    answer = rendered(page, lambda: fig.get_by_label("One curve per", exact=True).select_option("none"))
    assert "lines" not in answer["spec"]
    expect(notes(fig).filter(has_text="isn't used")).to_have_count(0)


def test_f023_the_view_line_says_saving_not_changed(viewer, new_page):
    d = lbd.Dataset("save")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", t, axes="t", unit="V", label="Voltage")
    page, fig = open_figure(viewer, new_page, d, "save.lbd")
    view = fig.get_by_role("group", name="View")
    page.route("**/api/file/plot", lambda route: (page.wait_for_timeout(700), route.continue_()))
    view.get_by_role("button", name="Save view").click()
    expect(view).to_contain_text("saving…")
    expect(view).to_contain_text("saved in the file")
    expect(view).not_to_contain_text("changed")
    page.unroute("**/api/file/plot")


def test_f009_the_values_table_doesnt_push_the_tab_sideways(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.many_values(True), "many.lbd")
    page.set_viewport_size({"width": 360, "height": 800})
    page.wait_for_timeout(400)
    over = fig.evaluate("el => el.scrollWidth - el.clientWidth")
    assert over <= 1
