"""One data form for Explore and the Figure page (plan 20.2 point 8, 20.5d; DataForm.tsx): the same
controls and rules on both pages, each page with its own settings; on the Figure page, which
values go on the right-hand axis (20.1)."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row
from test_explore_e2e import explore, frames
from test_histogram_e2e import rendered


def bias(viewer):
    """A voltage and a current against time, and a map (bias × time)."""
    d = lbd.Dataset("bias")
    t = np.linspace(0, 1, 40)
    b = np.linspace(0, 1, 5)
    d.add_axis("b", b, unit="V", label="Bias")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("V", np.outer(1 + b, 2 + np.sin(6 * t)), axes=["b", "t"], unit="V", label="Voltage")
    d.add_value("I", np.outer(1 + b, 2 + np.cos(6 * t)) * 1e-3, axes=["b", "t"], unit="A", label="Current")
    d.plot = {"kind": "curve"}
    d.save(viewer.data / "bias.lbd")


def figure_tab(page):
    return page.locator("main:not([hidden]) .tab-body:not([hidden])")


def test_both_pages_have_the_same_data_form(viewer, new_page):
    bias(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "bias.lbd").dblclick())
    fig = figure_tab(page)
    for name in ("Plot type", "Horizontal axis", "One curve per"):
        expect(fig.get_by_label(name)).to_have_count(1)
    expect(fig.get_by_role("group", name="Axes")).to_be_visible()
    frames(page, lambda: fig.get_by_role("button", name="Open in Explore").click())
    ex = explore(page)
    for name in ("Plot type", "Horizontal axis", "One curve per"):
        expect(ex.get_by_label(name)).to_have_count(1)
    expect(ex.get_by_role("group", name="Axes")).to_be_visible()


def test_a_change_on_one_page_leaves_the_other(viewer, new_page):
    bias(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "bias.lbd").dblclick())
    fig = figure_tab(page)
    expect(fig.get_by_label("One curve per")).to_have_value("b")
    frames(page, lambda: fig.get_by_role("button", name="Open in Explore").click())
    ex = explore(page)
    frames(page, lambda: ex.get_by_label("One curve per").select_option("none"))
    expect(ex.get_by_label("One curve per")).to_have_value("none")
    page.get_by_role("tab", name="Figure", exact=True).click()          # the Figure page as it was
    expect(figure_tab(page).get_by_label("One curve per")).to_have_value("b")


def test_the_figure_page_chooses_the_axis_of_each_value(viewer, new_page):
    bias(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "bias.lbd").dblclick())
    fig = figure_tab(page)
    # read back by name: Current is plotted first (20.5b)
    answer = rendered(page, lambda: fig.get_by_role("checkbox", name="Voltage").click())
    assert answer["spec"]["values"] == ["I", "V"] and "right" not in answer["spec"]
    expect(fig.get_by_label("Axis of Voltage").locator("option:checked")).to_have_text("right (by unit)")
    assert "mA" in answer["svg"]                                    # each side its own unit prefix
    answer = rendered(page, lambda: fig.get_by_label("Axis of Current").select_option("right"))
    assert answer["spec"]["right"] == ["I"]                        # the sides swap: one unit each
    answer = rendered(page, lambda: fig.get_by_label("Axis of Current").select_option("auto"))
    assert "right" not in answer["spec"]
    answer = rendered(page, lambda: fig.get_by_role("checkbox", name="Log right").click())
    assert answer["spec"]["right_axes"]["yscale"] == "log"
    frames(page, lambda: fig.get_by_role("button", name="Open in Explore").click())
    ex = explore(page)
    frames(page, lambda: ex.get_by_role("checkbox", name="Voltage").click())
    expect(ex.get_by_label("Axis of Voltage")).to_have_count(0)       # the Figure page only (Explore: its own rule)
