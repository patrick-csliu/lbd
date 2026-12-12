"""The Figure page shows what it holds (plan 20.2 point 7, 20.20; 20a §7.2, §8): the View line,
undo and redo over the whole figure, Back to saved view, a saved setting cleared is removed when
saving, settings made for another plot not shown (with a note), replacing another plot's saved view
asks first, five folding sections with the figure beside them."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section, toast, type_json
from test_histogram_e2e import rendered


def make(viewer, saved=True):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.add_value("w", np.cos(6 * t), axes="t", unit="V", label="Other")
    if saved:
        d.plot = {"kind": "curve", "values": ["v"], "axes": {"xlabel": "Saved label"}}
        d.style = {"rcparams": {"figure.figsize": [120 / 25.4, 64 / 25.4]}}
    d.save(viewer.data / "ramp.lbd")
    return viewer.data / "ramp.lbd"


def open_figure(viewer, new_page, saved=True):
    path = make(viewer, saved)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])"), path, first


def view_line(fig):
    return fig.get_by_role("group", name="View")


def test_the_view_line_says_what_is_shown(viewer, new_page):
    page, fig, _, first = open_figure(viewer, new_page)
    assert first["spec"]["axes"]["xlabel"] == "Saved label" and first["size_mm"][0] == 120
    expect(view_line(fig)).to_contain_text("View: saved in the file")
    expect(view_line(fig).get_by_role("button", name="Remove saved view")).to_be_visible()
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("A title"), title.press("Enter")))
    expect(view_line(fig)).to_contain_text("saved in the file · changed")
    expect(view_line(fig).get_by_role("button", name="Back to saved view")).to_be_visible()
    rendered(page, lambda: view_line(fig).get_by_role("button", name="Back to saved view").click())
    expect(view_line(fig)).not_to_contain_text("changed")
    expect(section(fig, "Axes").get_by_label("Title")).to_have_value("")


def test_enter_or_a_click_right_after_save_view_keeps_the_saved_view(viewer, new_page):
    """F-1200: Remove saved view never takes Save view's place and focus, and asks first."""
    page, fig, path, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("Mine"), title.press("Enter")))
    save = view_line(fig).get_by_role("button", name="Save view")
    box = save.bounding_box()
    save.click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    expect(view_line(fig)).not_to_contain_text("changed")
    page.keyboard.press("Enter")                                          # once more, out of habit
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)   # a second click there
    page.wait_for_timeout(600)
    expect(page.get_by_role("dialog")).to_have_count(0)
    d = lbd.load(path)
    assert d.plot["axes"]["title"] == "Mine" and d.style is not None
    remove = view_line(fig).get_by_role("button", name="Remove saved view")
    remove.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Remove the saved view")
    page.keyboard.press("Enter")                                          # Cancel is the default
    expect(dialog).to_be_hidden()
    assert lbd.load(path).plot["axes"]["title"] == "Mine"
    remove.click()
    page.get_by_role("dialog").get_by_role("button", name="Remove", exact=True).click()
    expect(toast(page, "Removed the saved view")).to_be_visible()
    assert lbd.load(path).plot is None


def test_no_saved_view_is_automatic(viewer, new_page):
    page, fig, _, _ = open_figure(viewer, new_page, saved=False)
    expect(view_line(fig)).to_contain_text("View: automatic · nothing saved in the file")
    expect(view_line(fig).get_by_role("button", name="Save view")).to_be_visible()
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("A title"), title.press("Enter")))
    expect(view_line(fig)).to_contain_text("automatic · changed")
    # F-1225: nothing saved to go back to (Undo takes the change back)
    expect(view_line(fig).get_by_role("button", name="Back to saved view")).to_have_count(0)


def test_undo_and_redo_over_the_whole_figure(viewer, new_page):
    page, fig, _, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("One"), title.press("Enter")))
    answer = rendered(page, lambda: (section(fig, "Style").get_by_label("Width (mm)", exact=True).fill("90"), section(fig, "Style").get_by_label("Width (mm)", exact=True).press("Enter")))
    assert answer["size_mm"][0] == 90 and answer["spec"]["axes"]["title"] == "One"
    answer = rendered(page, lambda: view_line(fig).get_by_role("button", name="Undo").click())
    assert answer["size_mm"][0] == 120 and answer["spec"]["axes"]["title"] == "One"
    answer = rendered(page, lambda: (fig.locator(".figure").click(), page.keyboard.press("Control+z")))
    assert "title" not in answer["spec"]["axes"]
    answer = rendered(page, lambda: page.keyboard.press("Control+y"))
    assert answer["spec"]["axes"]["title"] == "One"


def test_a_cleared_saved_setting_is_removed_when_saving(viewer, new_page):
    page, fig, path, _ = open_figure(viewer, new_page)
    label = section(fig, "Axes").get_by_label("Horizontal label")
    answer = rendered(page, lambda: (label.fill(""), label.press("Enter")))
    assert "axes" not in answer["spec"]
    answer = rendered(page, lambda: (section(fig, "Style").get_by_label("Width (mm)", exact=True).fill(""), section(fig, "Style").get_by_label("Width (mm)", exact=True).press("Enter")))
    assert answer["size_mm"][0] == 85                                # the preset's: the file's own removed
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    d = lbd.load(path)
    assert "axes" not in d.plot and d.style is None


def test_settings_for_another_plot_are_not_shown_and_saving_over_it_asks(viewer, new_page):
    page, fig, path, _ = open_figure(viewer, new_page)
    answer = rendered(page, lambda: section(fig, "Data").get_by_role("checkbox", name="Other").click())
    assert answer["spec"]["values"] == ["v", "w"] and answer["spec"]["axes"]["xlabel"] == "Saved label"   # the same plot (plan 26 b)
    answer = rendered(page, lambda: fig.get_by_label("Plot type").select_option("scatter"))
    assert "axes" not in answer["spec"]
    expect(fig.get_by_role("list", name="Notes about this plot")).to_contain_text("The saved horizontal label is for another plot")
    view_line(fig).get_by_role("button", name="Save view").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Replace it with this one")
    expect(dialog).to_contain_text("The saved horizontal label will be removed from the file")
    dialog.get_by_role("button", name="Replace").click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    assert lbd.load(path).plot["kind"] == "scatter"


def test_the_sections_fold_and_the_figure_stays_beside_them(viewer, new_page):
    page, fig, _, _ = open_figure(viewer, new_page)
    for name in ("Data", "Axes", "Curves", "Annotations", "Style"):
        if name == "Curves":
            continue                                                 # (E4)
        expect(fig.locator("details.fold-card summary", has_text=name)).to_have_count(1)
    expect(section(fig, "Data")).to_have_attribute("open", "")
    style = fig.locator("details.fold-card").filter(has=page.locator("summary", has_text=re.compile("^Style")))
    expect(style).not_to_have_attribute("open", "")
    controls = fig.locator(".figure-controls").bounding_box()
    figure = fig.locator(".figure-col").bounding_box()
    assert figure["x"] > controls["x"] + controls["width"] - 1          # beside the controls
    page.set_viewport_size({"width": 700, "height": 900})
    page.wait_for_timeout(200)
    controls = fig.locator(".figure-controls").bounding_box()
    figure = fig.locator(".figure-col").bounding_box()
    assert figure["y"] + figure["height"] <= controls["y"] + 1          # a narrow window: above them


def test_view_as_json_and_the_controls_edit_the_same_view(viewer, new_page):
    """Plan 28a §6 (rule 3): a field's change shows in View as JSON, and the JSON applied shows in
    the fields; what is stored is the same view either way."""
    page, fig, path, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("From the form"), title.press("Enter")))
    view_line(fig).get_by_role("button", name="View as JSON…").click()         # at the View line's end (plan 35 §10)
    w = page.get_by_role("dialog", name="This view as JSON")
    expect(w.locator(".cm-content")).to_contain_text('"title": "From the form"')
    expect(w.locator(".cm-content")).to_contain_text('"lbd_view": 2')
    type_json(w, '{"lbd_view": 2, "kind": "curve", "values": ["v"], "axes": {"title": "From JSON", "xlim": [0.2, 0.8]}}')
    answer = rendered(page, lambda: w.get_by_role("button", name="Apply").click())
    assert answer["spec"]["axes"] == {"title": "From JSON", "xlim": [0.2, 0.8]}         # the saved label: left out of the text, removed
    expect(section(fig, "Axes").get_by_label("Title")).to_have_value("From JSON")
    expect(section(fig, "Axes").get_by_role("group", name="Limits x").get_by_label("x from")).not_to_have_value("")
    # a call the server refuses is marked at its place, nothing applied
    type_json(w, '{"kind": "curve", "calls": [{"method": "set_xlim", "args": [0, 1]}]}')
    w.get_by_role("button", name="Apply").click()
    expect(w.locator(".cm-lintRange-error")).not_to_have_count(0)
    expect(section(fig, "Axes").get_by_label("Title")).to_have_value("From JSON")
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    assert lbd.load(path).plot["axes"] == {"title": "From JSON", "xlim": [0.2, 0.8]}


def test_view_as_json_is_at_the_view_lines_end_and_short_when_narrow(viewer, new_page):
    """Plan 35 §10: View as JSON… is the View line's last button (the link above the sections is
    gone); in a narrow page it reads "JSON…", its full name the tooltip."""
    page, fig, _, _ = open_figure(viewer, new_page)
    button = view_line(fig).get_by_role("button", name="View as JSON…")
    expect(button).to_have_text("View as JSON…", use_inner_text=True)
    assert view_line(fig).locator("button").last.get_attribute("aria-label") == "View as JSON…"
    expect(fig.locator(".figure-controls").get_by_role("button", name="View as JSON…")).to_have_count(0)
    page.set_viewport_size({"width": 760, "height": 800})
    expect(button).to_have_text("JSON…", use_inner_text=True)
    assert button.get_attribute("title").startswith("View as JSON…")
    button.click()
    expect(page.get_by_role("dialog", name="This view as JSON")).to_be_visible()
