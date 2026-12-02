"""Plan 29, items 10h and 11: a plot's notes are a Warning (ui/messages) on both pages: each note
once, without the file's name on its own page, folded under "⚠ N notes about this plot",
remembered folded for this file while the notes are the same, at most a few lines tall."""

import json

import h5py
import lbd
import numpy as np
from pageui import open_file, row
from playwright.sync_api import expect

NOTES = "main:not([hidden]) .tab-body:not([hidden]) .figure-notes"


def with_unknown_names(path, names=("title", "y_label")):
    """A file whose saved view has names a view doesn't have (as a Julia script once wrote them)."""
    d = lbd.Dataset(title="flat top")
    x = np.linspace(-1, 1, 41)
    d.add_axis("detuning", x, unit="Hz")
    d.add_value("gain", 10 - x**2, axes="detuning", unit="dB")
    d.save(path)
    spec = {"lbd_view": 2, "kind": "curve", "values": ["gain"], "x": "detuning", **{n: "a text" for n in names}}
    with h5py.File(path, "a") as f:
        plot = f.require_group("plot")
        plot.attrs["spec"] = json.dumps(spec)


def test_a_note_is_said_once_without_the_file_name_and_its_box_folds(viewer, new_page):
    path = viewer.data / "flat_top.lbd"
    with_unknown_names(path)
    page = new_page()
    open_file(page, "flat_top.lbd")
    box = page.locator(NOTES)
    items = box.locator("li")
    expect(items).to_have_count(1)                                   # read and drawn: one note
    expect(items.first).to_contain_text("y_label")
    assert not items.first.inner_text().startswith("flat_top.lbd")  # no file name on its own page
    head = box.get_by_role("button", name="⚠ 1 note about this plot")
    expect(head).to_have_attribute("aria-expanded", "true")         # new notes: open
    figure = page.locator("main:not([hidden]) .tab-body:not([hidden]) .figure img")
    tall = figure.bounding_box()["height"]
    head.click()
    expect(head).to_have_attribute("aria-expanded", "false")
    expect(items).to_have_count(0)
    expect(box.locator(".msg-first")).to_contain_text("y_label")    # folded: the first note's start
    page.wait_for_timeout(600)
    assert figure.bounding_box()["height"] >= tall - 1               # the figure keeps its room

    page.reload()
    open_file(page, "flat_top.lbd")
    expect(page.locator(NOTES).get_by_role("button", name="⚠ 1 note about this plot")).to_have_attribute("aria-expanded", "false")

    # a different note opens it again
    page.close()
    with_unknown_names(path, ("title", "y_label", "colour"))
    page = new_page()
    open_file(page, "flat_top.lbd")
    expect(page.locator(NOTES).locator("li")).to_have_count(1)
    expect(page.locator(NOTES).locator("li").first).to_contain_text("colour")
    expect(page.locator(NOTES).locator(".msg-head")).to_have_attribute("aria-expanded", "true")


def test_many_notes_scroll_inside_a_box_of_a_few_lines(viewer, new_page):
    page = new_page()

    def more_notes(route):
        answer = route.fetch()
        body = answer.json()
        body["warnings"] = [f"Note number {i}: something about the plot to look at." for i in range(14)]
        route.fulfill(response=answer, json=body)

    page.route("**/api/render", more_notes)
    open_file(page, "curve.lbd")
    box = page.locator(NOTES)
    expect(box.get_by_role("button", name="⚠ 14 notes about this plot")).to_be_visible()
    items = box.locator(".msg-items")
    height = items.evaluate("e => e.clientHeight")
    line = items.locator("li").first.evaluate("e => e.getBoundingClientRect().height")
    assert height <= 7 * line + 12, (height, line)                    # about 6 lines
    assert items.evaluate("e => e.scrollHeight > e.clientHeight")    # the rest scrolls inside


def test_explore_shows_a_plot_note_as_the_same_warning(viewer, new_page):
    with_unknown_names(viewer.data / "flat_top.lbd")
    page = new_page("Explore")
    row(page, "flat_top.lbd").dblclick()
    notes = page.locator("main:not([hidden]) .explore-plot-notes").first
    expect(notes).to_have_class(__import__("re").compile(r"\bmsg-warning\b"))
    expect(notes.locator("li")).to_have_count(1)
    expect(notes.locator("li").first).to_contain_text("y_label")
    assert not notes.locator("li").first.inner_text().startswith("flat_top.lbd")
