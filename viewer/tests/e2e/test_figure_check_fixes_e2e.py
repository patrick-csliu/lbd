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


def test_f212_a_figure_above_the_free_memory_asks_and_try_anyway_draws_it(viewer, new_page, monkeypatch):
    """Lane C made a Figure picture ask first (409 with `ask`) when it needs more than the free
    memory; the page asks Try anyway / Cancel, as Explore does, instead of a red error."""
    from lbd_viewer import memory
    from lbd_viewer.memory import GB, Memory, PartCache

    d = lbd.Dataset(title="map")
    d.add_axis("y", np.linspace(0, 1, 600))
    d.add_axis("x", np.linspace(0, 1, 800))
    d.add_value("z", np.random.default_rng(1).normal(size=(600, 800)), axes=["y", "x"])   # 3.7 MB
    d.plot = {"kind": "heatmap"}
    d.save(viewer.data / "big map.lbd")
    monkeypatch.setitem(memory._shared, "cache", PartCache(Memory(system=lambda: (16 * GB, 1 << 20), always_whole=0)))
    page = new_page("Figure")
    from pageui import row

    row(page, "big map.lbd").dblclick()
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    question = fig.get_by_role("alertdialog", name="More than the free memory")
    expect(question).to_contain_text("needs about")
    expect(fig.locator(".error-box[role=alert]")).to_have_count(0)
    rendered(page, lambda: question.get_by_role("button", name="Try anyway").click())
    expect(question).to_have_count(0)
    no_error(fig)


def test_bars_keep_only_the_values_that_share_their_groups(viewer, new_page):
    """D1 seed 39 (the 2026-11-23 replays): Plot type → Bars with two values on other axes was
    offered and refused ("'S21' has no axis 'power', so it can't share the groups with 'Q'")."""
    page, fig = open_figure(viewer, new_page, mock.variable_sweep(True), "sweep2.lbd")
    rendered(page, lambda: plot_type(page).select_option("curve"))
    for v in fig.locator("fieldset.field label.check input").all():
        if v.is_enabled() and not v.is_checked() and v.get_attribute("type") == "checkbox":
            rendered(page, lambda v=v: v.click())
    answer = rendered(page, lambda: plot_type(page).select_option("bars"))
    assert answer["spec"]["kind"] == "bars"
    no_error(fig)


def test_bars_offer_no_value_that_would_go_over_the_bar_limit(viewer, new_page):
    """D1 seed 28 (the 2026-11-23 replays): on Bars, ticking a second value of 2,000 points was
    offered and refused ("Bars show at most 2,000 bars; this has 4,000")."""
    import lbd.plot.bars as bars

    t = np.arange(float(bars.MOST))
    d = lbd.Dataset("long")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("a", np.sin(t), axes="t", label="First")
    d.add_value("b", np.cos(t), axes="t", label="Second")
    d.plot = {"kind": "bars", "values": ["a"]}
    page, fig = open_figure(viewer, new_page, d, "long.lbd")
    expect(value_box(fig, "Second")).to_be_disabled()
    expect(fig.locator("label.check.cant").filter(has_text="Second")).to_have_attribute("title", re.compile("at most 2,000 bars"))
    no_error(fig)


def test_the_page_knows_the_bar_limit():
    from pathlib import Path

    import lbd.plot.bars as bars

    for name in ("BarsControls.tsx", "DataForm.tsx"):
        src = (Path(__file__).resolve().parents[3] / "viewer/web/src" / name).read_text(encoding="utf-8")
        assert f"const BARS_MOST = {bars.MOST};" in src, name


def test_bars_from_curves_keep_only_as_many_values_as_fit(viewer, new_page):
    """D1 seed 14 (the final replays): four values of 2,000 points on Curves, then Plot type →
    Bars: 8,000 bars, refused. Bars keep as many values as fit in 2,000 bars."""
    import lbd.plot.bars as bars

    t = np.arange(float(bars.MOST))
    d = lbd.Dataset("four")
    d.add_axis("t", t, unit="s", label="Time")
    for i in range(4):
        d.add_value(f"v{i}", np.sin(t + i), axes="t", label=f"Value {i}")
    d.plot = {"kind": "curve", "values": ["v0", "v1", "v2", "v3"]}
    page, fig = open_figure(viewer, new_page, d, "four.lbd")
    answer = rendered(page, lambda: plot_type(page).select_option("bars"))
    assert answer["spec"]["kind"] == "bars" and len(answer["spec"]["values"]) == 1
    no_error(fig)
