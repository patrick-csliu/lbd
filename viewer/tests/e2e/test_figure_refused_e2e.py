"""Clicks don't lead to a figure the server refuses (plan 21.5f, F-016): a value a plot type can't
draw isn't offered, a third unit on a bar chart replaces the plot as on curves, and a click on a
log axis that starts at 0 says why it can't place a mark."""

import re

from playwright.sync_api import expect

import mock_values as mock
from pageui import plot_type, row, section, toast
from test_histogram_e2e import rendered


def open_figure(viewer, new_page, make, name):
    make(True).save(viewer.data / name)
    page = new_page("Figure")
    rendered(page, lambda: row(page, name).dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def value_box(fig, label):
    return fig.locator("fieldset.field label.check").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).locator("input")


def no_error(fig):
    expect(fig.locator(".msg-problem")).to_have_count(0)


def test_bars_dont_offer_a_matrix_value(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.tomography, "tomography.lbd")
    rendered(page, lambda: plot_type(page).select_option("bars"))
    box = value_box(fig, "Covariance") if value_box(fig, "Covariance").count() else value_box(fig, "cov")
    expect(box).to_be_disabled()
    expect(fig.locator("label.check.cant").first).to_have_attribute("title", re.compile("Not in this plot type"))
    no_error(fig)


def test_a_heat_map_doesnt_offer_a_one_dimensional_value(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.single_shot_iq, "iq.lbd")
    rendered(page, lambda: plot_type(page).select_option("heatmap"))
    expect(value_box(fig, "Assignment fidelity")).to_be_disabled()
    no_error(fig)


def test_a_third_unit_replaces_a_bar_chart(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.many_values, "many.lbd")
    rendered(page, lambda: plot_type(page).select_option("bars"))
    checked = [v for v in ("Main pressure", "T mxc", "Still heater") if value_box(fig, v).is_checked()]
    if "Main pressure" not in checked:
        rendered(page, lambda: value_box(fig, "Main pressure").click())
    if "T mxc" not in checked:
        rendered(page, lambda: value_box(fig, "T mxc").click())
    answer = rendered(page, lambda: value_box(fig, "Still heater").click())
    assert answer["spec"]["values"] == ["heater"]
    no_error(fig)


def test_a_click_on_a_log_axis_from_zero_says_why(viewer, new_page):
    page, fig = open_figure(viewer, new_page, mock.density_matrix, "rho.lbd")
    answer = rendered(page, lambda: fig.get_by_role("group", name="Log scales").get_by_label("Log y").click())
    assert answer["spec"]["frame"]["yscale"] == "log"
    ann = section(fig, "Annotations")
    ann.get_by_role("button", name="─ line").click()
    fig.locator(".figure img").click()
    expect(toast(page, "has no position")).to_be_visible()
    expect(ann.get_by_role("list", name="Annotations")).to_have_count(0)
    no_error(fig)
