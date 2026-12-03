"""Open in Figure asks what goes with it (plan 20.2 points 5, 7, 9; OpenInFigure.tsx): the panel's
data always; the zoom only when ticked (off at first, remembered), in the data's own unit; looks
and what a figure can't draw named; the Figure tab's unsaved changes asked about in the dialog; the
Figure page then says "from Explore"."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row
from test_explore_e2e import at, explore, frames
from test_histogram_e2e import rendered


def notch(viewer):
    d = lbd.Dataset("notch")
    f = np.linspace(6.99e9, 7.01e9, 201)
    p = np.array([-60.0, -30.0, 0.0])
    d.add_axis("p", p, unit="dBm", label="Power")
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("v", np.outer(np.ones(3), 1 - 0.5 / (1 + ((f - 7e9) / 1e6) ** 2)), axes=["p", "f"], unit="V", label="Signal")
    d.plot = {"kind": "curve", "series": "p", "axes": {"title": "Saved title"}}
    d.save(viewer.data / "notch.lbd")


def open_explore(viewer, new_page, cfg):
    cfg.set_explore({"new_panels": 1})
    notch(viewer)
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "notch.lbd").dblclick())
    return page, meta


def dialog(page):
    d = page.get_by_role("dialog", name=re.compile("in the Figure page"))
    expect(d).to_be_visible()
    return d


def test_data_always_zoom_when_ticked_and_remembered(viewer, new_page, cfg):
    page, meta = open_explore(viewer, new_page, cfg)
    ex = explore(page)
    meta = frames(page, lambda: ex.get_by_label("One curve per").select_option("none"))
    mid = [sum(meta["xlim"]) / 2, sum(meta["ylim"]) / 2]                # the middle of what is shown
    page.mouse.move(*at(page, meta, *mid))
    frames(page, lambda: page.mouse.wheel(0, -600))                    # zoomed: the zoom can go along
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    d = dialog(page)
    expect(d).to_contain_text("Always taken")
    expect(d).to_contain_text("Signal")
    zoom = d.get_by_role("checkbox", name=re.compile("Zoom"))
    expect(zoom).not_to_be_checked()                                   # off at first
    # the zoom in the units the axes show, prefix included (21.5p): Hz shown as GHz
    expect(d).to_contain_text(re.compile(r"x [\d.]+–[\d.]+ GHz, y −?[\d.e−-]+–[\d.e−-]+ m?V"))
    with page.expect_response(lambda r: r.url.endswith("/api/render")) as answer:
        d.get_by_role("button", name="Open in Figure").click()
    spec = answer.value.json()["spec"]
    assert "xlim" not in spec.get("axes", {}) and spec.get("series") in (None, "none")
    assert spec["axes"]["title"] == "Saved title"                       # the same plot: its saved settings stay
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    view = fig.get_by_role("group", name="View")
    expect(view).to_contain_text("from Explore")
    expect(view).to_contain_text("not saved")
    # again, with the zoom (and the dialog remembers it)
    page.get_by_role("tab", name="Explore", exact=True).click()
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    d = dialog(page)
    d.get_by_role("checkbox", name=re.compile("Zoom")).check()
    expect(d).to_contain_text("unsaved changes")                         # the figure was changed (from Explore)
    expect(d).to_contain_text("Open in Figure replaces them")
    with page.expect_response(lambda r: r.url.endswith("/api/render")) as answer:
        d.get_by_role("button", name="Open in Figure").click()
    lim = answer.value.json()["spec"]["axes"]["xlim"]
    assert 6.98e9 < lim[0] < lim[1] < 7.02e9                           # the zoom, in Hz
    page.get_by_role("tab", name="Explore", exact=True).click()
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    expect(dialog(page).get_by_role("checkbox", name=re.compile("Zoom"))).to_be_checked()   # remembered
    dialog(page).get_by_role("button", name="Cancel").click()


def test_operations_are_named_and_keeping_the_figure_cancels(viewer, new_page, cfg):
    page, _ = open_explore(viewer, new_page, cfg)
    ops = explore(page).locator(".operations")
    if not ops.is_visible():
        explore(page).locator("details.fold-card > summary", has_text="Processing").locator(".fold-title").click()
    ops.get_by_role("button", name="+ Add operation ▾").click()
    frames(page, lambda: page.get_by_role("menuitem", name="Subtract the mean").click())
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    d = dialog(page)
    expect(d).to_contain_text("Can't be drawn in a figure")
    expect(d).to_contain_text("operations: Subtract the mean")              # the page's name (F-1512)
    expect(d.get_by_role("checkbox", name=re.compile("Zoom"))).to_have_count(0)    # other numbers than stored
    d.get_by_role("button", name="Open in Figure").click()
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    title = fig.get_by_label("Title", exact=True)
    rendered(page, lambda: (title.fill("Mine"), title.press("Enter")))
    page.get_by_role("tab", name="Explore", exact=True).click()
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    d = dialog(page)
    expect(d).to_contain_text("Open in Figure replaces them (Undo there brings them back); Cancel keeps the figure as it is")
    expect(d.get_by_role("radio")).to_have_count(0)                     # no choice that does nothing (21.5p)
    expect(d.get_by_role("button", name="Open in Figure")).to_be_enabled()
    d.get_by_role("button", name="Cancel").click()
    page.get_by_role("tab", name="Figure", exact=True).click()
    expect(fig.get_by_label("Title", exact=True)).to_have_value("Mine")             # Cancel kept the figure's changes


def test_replacing_the_figures_changes_can_be_undone(viewer, new_page, cfg):
    """Open in Figure over a Figure tab with unsaved changes: one step, Undo brings them back (21.5p)."""
    page, _ = open_explore(viewer, new_page, cfg)
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    dialog(page).get_by_role("button", name="Open in Figure").click()
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    title = fig.get_by_label("Title", exact=True)
    rendered(page, lambda: (title.fill("Mine"), title.press("Enter")))
    page.get_by_role("tab", name="Explore", exact=True).click()
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    rendered(page, lambda: dialog(page).get_by_role("button", name="Open in Figure").click())
    expect(fig.get_by_label("Title", exact=True)).not_to_have_value("Mine")
    # Explore's panel draws the saved view: the View line says so (F-1225)
    expect(fig.get_by_role("group", name="View")).to_contain_text("saved in the file")
    answer = rendered(page, lambda: fig.get_by_role("group", name="View").get_by_role("button", name="Undo").click())
    assert answer["spec"]["axes"]["title"] == "Mine"
    expect(fig.get_by_label("Title", exact=True)).to_have_value("Mine")


def test_undo_of_open_in_figure_takes_back_from_explore(viewer, new_page, cfg):
    """F-1414: Undo past the hand-over: the View line no longer says "from Explore"; Redo: again."""
    page, _ = open_explore(viewer, new_page, cfg)
    page.get_by_role("tab", name="Figure", exact=True).click()          # the file open in Figure first
    rendered(page, lambda: row(page, "notch.lbd").dblclick())
    page.get_by_role("tab", name="Explore", exact=True).click()
    frames(page, lambda: explore(page).get_by_label("One curve per").select_option("none"))
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    rendered(page, lambda: dialog(page).get_by_role("button", name="Open in Figure").click())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    view = fig.get_by_role("group", name="View")
    expect(view).to_contain_text("from Explore")
    rendered(page, lambda: view.get_by_role("button", name="Undo").click())
    expect(view).to_contain_text("View: saved in the file")
    expect(view).not_to_contain_text("changed")
    rendered(page, lambda: view.get_by_role("button", name="Redo").click())
    expect(view).to_contain_text("from Explore")


def test_a_figure_from_explore_equal_to_the_saved_view_says_saved(viewer, new_page, cfg):
    """F-1225: nothing differs from the saved view: the View line says so, Save view has nothing to do."""
    page, _ = open_explore(viewer, new_page, cfg)
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    rendered(page, lambda: dialog(page).get_by_role("button", name="Open in Figure").click())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    view = fig.get_by_role("group", name="View")
    expect(view).to_contain_text("View: saved in the file")
    expect(view).not_to_contain_text("from Explore")
    expect(view.get_by_role("button", name="Save view")).to_be_disabled()


def test_the_data_is_named_as_the_axis_names_it_and_enter_opens(viewer, new_page, cfg):
    """F-1223: "Data: S21 (db)" while the axis says "|S21| (dB)"; F-1512: Equal axes is taken (a
    figure draws it), not listed among the looks; F-1217: Enter presses Open in Figure."""
    cfg.set_explore({"new_panels": 1})
    d = lbd.Dataset("complex")
    f = np.linspace(6.99e9, 7.01e9, 101)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.5 / (1 + 2j * (f - 7e9) / 1e6), axes=["f"], label="S21")
    d.plot = {"kind": "curve", "complex": "db"}
    d.save(viewer.data / "complex.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "complex.lbd").dblclick())
    frames(page, lambda: explore(page).get_by_role("checkbox", name="Equal axes").click())
    explore(page).get_by_role("button", name="Open in Figure").first.click()
    dlg = dialog(page)
    expect(dlg).to_contain_text("Data: |S21| (dB)")
    expect(dlg).not_to_contain_text("Equal axes")
    with page.expect_response(lambda r: r.url.endswith("/api/render")) as answer:
        page.keyboard.press("Enter")
    axes = answer.value.json()["spec"]["axes"]
    assert axes["aspect"] == "equal" and axes["adjustable"] == "datalim"   # plan 28a D8
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_have_attribute("aria-selected", "true")
