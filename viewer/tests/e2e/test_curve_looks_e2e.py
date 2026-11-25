"""A curve look belongs to its curve (plan 21.5g, F-003): when the curve is no longer drawn the
look goes in the same step (Undo brings it back), without a warning, and it never moves to
another curve; Save view never writes a look for a curve that isn't there."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import plot_type, row, section
from test_histogram_e2e import rendered


def make(viewer):
    d = lbd.Dataset("looks")
    t = np.linspace(0, 1, 20)
    d.add_axis("p", [1.0, 2.0, 3.0], unit="V", label="Power")
    d.add_axis("f", [10.0, 20.0], unit="Hz", label="Flux")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("a", np.ones((3, 2, 20)) * t, axes=["p", "f", "t"], unit="V", label="Value a")
    d.add_value("b", 2 + np.ones((3, 2, 20)) * t, axes=["p", "f", "t"], unit="V", label="Value b")
    d.plot = {"kind": "curve", "values": ["a", "b"], "series": "none"}
    d.save(viewer.data / "looks.lbd")


def open_figure(viewer, new_page):
    make(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "looks.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def value_box(fig, label):
    return fig.locator("fieldset.field label.check").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).locator("input")


def notes(fig):
    return fig.get_by_role("list", name="Notes about this plot")


def test_a_look_goes_with_its_curve_and_undo_brings_it_back(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    curves = section(fig, "Curves")
    answer = rendered(page, lambda: curves.get_by_label("Marker of Value b").select_option("o"))
    assert answer["spec"]["curves"] == [{"value": "b", "marker": "o"}]
    answer = rendered(page, lambda: value_box(fig, "Value b").click())
    assert "curves" not in answer["spec"]
    expect(notes(fig)).to_have_count(0)                               # no "matches no curve"
    answer = rendered(page, lambda: fig.get_by_role("group", name="View").get_by_role("button", name="Undo").click())
    assert answer["spec"]["curves"] == [{"value": "b", "marker": "o"}]


def test_a_look_of_one_curve_of_a_series_doesnt_move_to_another_series(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    rendered(page, lambda: value_box(fig, "Value b").click())
    rendered(page, lambda: fig.get_by_label("One curve per").select_option("p"))
    curves = section(fig, "Curves")
    answer = rendered(page, lambda: curves.locator("select[aria-label^='Marker of']").nth(1).select_option("s"))
    assert answer["spec"]["curves"] == [{"value": "a", "index": 1, "marker": "s"}]
    answer = rendered(page, lambda: fig.get_by_label("One curve per").select_option("f"))
    assert "curves" not in answer["spec"]
    expect(notes(fig)).to_have_count(0)


def test_save_view_doesnt_write_a_look_for_a_curve_that_isnt_there(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    curves = section(fig, "Curves")
    rendered(page, lambda: curves.get_by_label("Marker of Value b").select_option("o"))
    rendered(page, lambda: plot_type(page).select_option("scatter"))
    rendered(page, lambda: plot_type(page).select_option("curve"))
    view = fig.get_by_role("group", name="View")
    save = view.get_by_role("button", name="Save view")
    if save.is_enabled():                       # back on the saved type: maybe the saved view again (plan 26)
        save.click()
        if page.get_by_role("dialog").count():
            page.get_by_role("dialog").get_by_role("button", name="Replace").click()
    expect(view).not_to_contain_text("changed")
    saved = lbd.load(viewer.data / "looks.lbd").plot
    for look in saved.get("curves", []):
        assert look["value"] in saved["values"]
