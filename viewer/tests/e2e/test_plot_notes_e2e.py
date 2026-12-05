"""Plan 30 §3d.1 (replaces plan 29 item 11's folding notes): a plot's notes float in one box at the
panel's top right and take none of the plot's room; the box closes by its × or by itself after a
countdown that waits while the pointer or the focus is on it; a message that asks for something
doesn't count down; a closed message doesn't come back and is in the Output panel; a problem that
leaves nothing to draw is in the plot area itself. Each note once, without the file's name."""

import json
import re

import h5py
import lbd
import numpy as np
from pageui import open_file, row, section
from playwright.sync_api import expect

BODY = "main:not([hidden]) .tab-body:not([hidden])"
NOTES = f"{BODY} .figure-notes"


def with_unknown_names(path, names=("title", "y_label"), values=("gain",)):
    """A file whose saved view has names a view doesn't have (as a Julia script once wrote them)."""
    d = lbd.Dataset(title="flat top")
    x = np.linspace(-1, 1, 41)
    d.add_axis("detuning", x, unit="Hz")
    for i, v in enumerate(values):
        d.add_value(v, 10 - x**2 + i, axes="detuning", unit="dB")
    d.save(path)
    spec = {"lbd_view": 2, "kind": "curve", "values": [values[0]], "x": "detuning", **{n: "a text" for n in names}}
    with h5py.File(path, "a") as f:
        plot = f.require_group("plot")
        plot.attrs["spec"] = json.dumps(spec)


def test_a_note_floats_over_the_figure_once_and_without_the_file_name(viewer, new_page):
    path = viewer.data / "flat_top.lbd"
    with_unknown_names(path)
    page = new_page()
    open_file(page, "flat_top.lbd")
    box = page.locator(NOTES)
    items = box.locator("li")
    expect(items).to_have_count(1)
    expect(items.first).to_contain_text("y_label")
    expect(items.first).to_contain_text("(the file format's rule: §1.5)")     # a file's message names its rule
    assert not items.first.inner_text().startswith("flat_top.lbd")
    expect(box.get_by_role("button", name="Think the file is fine? Report it")).to_be_visible()
    # it floats at the figure's top right, over it: the picture keeps its room
    fig = page.locator(f"{BODY} .figure")
    b, f = box.bounding_box(), fig.bounding_box()
    assert abs((b["x"] + b["width"]) - (f["x"] + f["width"])) < 20 and abs(b["y"] - f["y"]) < 20, (b, f)
    assert box.evaluate("e => getComputedStyle(e).position") == "absolute"
    img = page.locator(f"{BODY} .figure img")
    with_box = img.bounding_box()
    box.get_by_role("button", name=re.compile("^Close these notes")).click()  # its ×
    expect(box).to_have_count(0)
    page.wait_for_timeout(300)
    without = img.bounding_box()
    assert (without["width"], without["height"]) == (with_box["width"], with_box["height"])


def test_the_box_counts_down_waits_under_the_pointer_and_is_then_in_output(viewer, new_page):
    with_unknown_names(viewer.data / "flat_top.lbd")
    page = new_page()
    page.clock.install()
    open_file(page, "flat_top.lbd")
    box = page.locator(NOTES)
    expect(box).to_be_visible()
    expect(box).to_have_attribute("data-countdown", "running")
    box.hover()                                                                # the pointer on it: it waits
    expect(box).to_have_attribute("data-countdown", "paused")
    page.clock.run_for(20_000)
    expect(box).to_be_visible()
    page.mouse.move(2, 400)                                                    # away: it counts again
    expect(box).to_have_attribute("data-countdown", "running")
    box.get_by_role("button", name="Think the file is fine? Report it").focus()   # the focus on it: it waits
    expect(box).to_have_attribute("data-countdown", "paused")
    page.clock.run_for(20_000)
    expect(box).to_be_visible()
    page.locator(f"{BODY} .figure img").click()                                # the focus elsewhere
    page.mouse.move(2, 400)
    expect(box).to_have_attribute("data-countdown", "running")
    page.clock.run_for(9_000)                                                  # about 8 s
    expect(box).to_have_count(0)
    # it is in the Output panel (Your files and actions), and doesn't come back to the figure
    page.locator(".status-bar .output-button").click()
    out = page.get_by_role("region", name="Output")
    line = out.locator(".output-line", has_text="y_label")
    expect(line).to_have_count(1)
    expect(line).to_contain_text("Figure · flat_top.lbd")
    expect(line.locator(".output-channel")).to_have_text("[your file]")
    expect(page.locator(NOTES)).to_have_count(0)


def test_many_notes_scroll_inside_a_box_of_a_few_lines(viewer, new_page):
    """The floating box covers the plot: with many notes it stays a few lines tall (ui.css
    .msg-items max-height) and the rest scrolls inside it."""
    page = new_page()
    page.clock.install()                                                       # no countdown meanwhile

    def more_notes(route):
        answer = route.fetch()
        body = answer.json()
        body["warnings"] = [f"Note number {i}: something about the plot to look at." for i in range(14)]
        route.fulfill(response=answer, json=body)

    page.route("**/api/render", more_notes)
    open_file(page, "curve.lbd")
    box = page.locator(NOTES)
    expect(box.locator(".plot-messages-head")).to_have_text("⚠ 14 notes about this plot")
    items = box.locator(".msg-items")
    expect(items.locator("li")).to_have_count(14)
    height = items.evaluate("e => e.clientHeight")
    line = items.locator("li").first.evaluate("e => e.getBoundingClientRect().height")
    assert height <= 7 * line + 12, (height, line)                    # about 6 lines
    assert items.evaluate("e => e.scrollHeight > e.clientHeight")    # the rest scrolls inside


def test_report_it_shows_the_text_before_copying(viewer, new_page):
    with_unknown_names(viewer.data / "flat_top.lbd")
    page = new_page()
    open_file(page, "flat_top.lbd")
    page.locator(NOTES).get_by_role("button", name="Think the file is fine? Report it").click()
    dialog = page.get_by_role("dialog", name="Report it")
    text = dialog.get_by_role("textbox", name="Report it")
    expect(text).to_have_value(re.compile(r"Message: .*y_label"))
    expect(text).to_have_value(re.compile(r"gain: float64 \(41,\)"))
    expect(text).to_have_value(re.compile(r"LBD Viewer "))
    assert "9.9" not in text.input_value()                                       # never the data
    dialog.get_by_role("button", name="Close").click()
    expect(dialog).to_have_count(0)


def test_a_change_that_cant_be_drawn_floats_and_waits_for_undo(viewer, new_page):
    """It asks you to do something (Undo it): no countdown; the last figure stays."""
    page = new_page()
    page.clock.install()
    open_file(page, "curve.lbd")
    img = page.locator(f"{BODY} .figure img")
    expect(img).to_be_visible()
    page.route("**/api/render", lambda route: route.fulfill(status=400, json={"detail": "a test refusal", "cause": "your action"}))
    title = section(page.locator(BODY), "Axes").get_by_label("Title")
    title.fill("x")
    title.press("Enter")
    page.clock.run_for(2_000)
    box = page.locator(NOTES)
    expect(box).to_contain_text("This change can't be drawn: a test refusal")
    expect(box).to_have_attribute("data-countdown", "none")
    page.clock.run_for(40_000)
    expect(box).to_contain_text("This change can't be drawn")
    expect(img).to_be_visible()                                                 # the last figure stays
    page.unroute("**/api/render")
    box.get_by_role("button", name="Undo it").click()
    page.clock.run_for(2_000)
    expect(page.locator(NOTES).filter(has_text="can't be drawn")).to_have_count(0)


def test_nothing_to_draw_is_said_in_the_figures_place(viewer, new_page):
    page = new_page()
    page.route("**/api/render", lambda route: route.fulfill(status=400, json={"detail": "a test refusal", "cause": "your file"}))
    open_file(page, "curve.lbd")
    problem = page.locator(f"{BODY} .figure .figure-problem")
    expect(problem).to_contain_text("This figure can't be drawn: a test refusal")
    expect(problem.get_by_role("button", name="Think the file is fine? Report it")).to_be_visible()
    assert problem.bounding_box()["y"] >= page.locator(f"{BODY} .figure").bounding_box()["y"] - 1   # nothing above the figure


def test_explore_notes_float_one_box_per_panel(viewer, new_page):
    with_unknown_names(viewer.data / "two.lbd", values=("gain", "loss"))
    page = new_page("Explore")
    row(page, "two.lbd").dblclick()
    boxes = page.locator(f"{BODY} .explore-plot-notes")
    expect(boxes).to_have_count(2)                                               # one per panel
    for i in range(2):
        box = boxes.nth(i)
        expect(box).to_have_class(re.compile(r"\bmsg-warning\b"))
        expect(box.locator("li")).to_have_count(1)
        expect(box.locator("li").first).to_contain_text("y_label")
        assert not box.locator("li").first.inner_text().startswith("two.lbd")
        stage = box.locator("xpath=..").bounding_box()
        b = box.bounding_box()
        assert abs((b["x"] + b["width"]) - (stage["x"] + stage["width"])) < 12 and abs(b["y"] - stage["y"]) < 12
    boxes.first.get_by_role("button", name=re.compile("^Close these notes")).click()
    expect(boxes).to_have_count(1)                                               # the other panel's stays


def test_explore_nothing_to_draw_is_in_the_plot_area(viewer, new_page):
    page = new_page("Explore")
    page.route("**/api/explore", lambda route: route.fulfill(status=400, json={"detail": "a test refusal", "cause": "your file"}))
    row(page, "curve.lbd").dblclick()
    problem = page.locator(f"{BODY} .explore-error").first
    expect(problem).to_contain_text("This plot can't be shown")
    host = page.locator(f"{BODY} .explore-host").first
    p, h = problem.bounding_box(), host.bounding_box()
    assert abs(p["x"] - h["x"]) < 2 and abs(p["y"] - h["y"]) < 2 and abs(p["width"] - h["width"]) < 2   # where the picture would be
    expect(problem.get_by_role("button", name="Think the file is fine? Report it")).to_be_visible()
