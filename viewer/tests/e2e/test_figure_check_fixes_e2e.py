"""The Figure page bugs the whole-project check found (plan 23, lane G): F-020 (again), F-027, F-028.
Each from its reproduction in planning/project-check/findings.md."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
import mock_values as mock
from pageui import plot_type
from test_figure_recheck_e2e import no_error, open_figure, value_box
from test_histogram_e2e import rendered


def test_f020_the_value_used_as_horizontal_axis_is_not_offered_to_draw(viewer, new_page):
    """D1 seeds 28, 76, 100: the value chosen as the horizontal axis was offered in the value list,
    and ticking it gave a red error (a value can't be drawn and be x at once)."""
    d = lbd.Dataset("pair")
    p = np.linspace(-60, 0, 7)
    d.add_axis("p", p, unit="dBm", label="Level")
    d.add_value("width", 1 + p / 100, axes="p", unit="Hz", label="Width")
    d.add_value("centre", 1 + p / 200, axes="p", unit="Hz", label="Centre")
    d.plot = {"kind": "curve", "values": ["width"]}
    page, fig = open_figure(viewer, new_page, d, "pair.lbd")
    rendered(page, lambda: fig.get_by_label("Horizontal axis").select_option("centre"))
    expect(value_box(fig, "Centre")).to_be_disabled()
    expect(fig.locator("label.check.cant").filter(has_text="Centre")).to_have_attribute("title", re.compile("is the horizontal axis"))
    rendered(page, lambda: fig.get_by_label("Horizontal axis").select_option("p"))
    expect(value_box(fig, "Centre")).to_be_enabled()
    no_error(fig)


def test_f027_a_slider_position_goes_when_the_plot_type_changes(viewer, new_page):
    """D1 seed 39: a slider of the old plot type stayed in `index`; Bars has no such axis."""
    page, fig = open_figure(viewer, new_page, mock.variable_sweep(True), "sweep.lbd")
    sliders = fig.locator("input[type=range]")
    if sliders.count():
        rendered(page, lambda: sliders.first.press("ArrowRight"))
    answer = rendered(page, lambda: plot_type(page).select_option("bars"))
    assert not answer["spec"].get("index")
    no_error(fig)


def test_f028_a_slider_on_the_new_types_x_axis_goes_when_the_plot_type_changes(viewer, new_page):
    """D1 seed 43: a heat map's slider fixed the axis the scatter plot then draws across."""
    page, fig = open_figure(viewer, new_page, mock.spectroscopy_3d(True), "s3d.lbd")
    sliders = fig.locator("input[type=range]")
    if sliders.count():
        rendered(page, lambda: sliders.first.press("ArrowRight"))
    rendered(page, lambda: plot_type(page).select_option("scatter"))
    no_error(fig)
