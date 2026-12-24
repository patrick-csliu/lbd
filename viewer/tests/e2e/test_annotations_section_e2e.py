"""The Annotations section of the Figure page (plan 20a §11.4, 20.20; plan 28a §4; AnnotationsSection.tsx):
the view's calls, Add then click on the figure (positions in the file's numbers), ✎ and ×, Esc cancels."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import LBDS_CROSS, row, section
from test_histogram_e2e import rendered


def notch(viewer):
    d = lbd.Dataset("notch")
    f = np.linspace(6.99e9, 7.01e9, 101)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("v", 1 - 0.5 / (1 + ((f - 7e9) / 1e6) ** 2), axes="f", unit="V", label="Signal")
    d.plot = {"kind": "curve"}
    d.save(viewer.data / "notch.lbd")


def open_annotations(viewer, new_page):
    notch(viewer)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, "notch.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    return page, fig, section(fig, "Annotations"), first


def click_at(page, fig, answer, x, y):
    """Click the figure where the data point (x, y) is, in the file's numbers (the frame's)."""
    img = fig.locator(".figure img")
    box = img.bounding_box()
    f = answer["spec"]["frame"]
    left, top, w, h = f["box"]
    tx = (x - f["xlim"][0]) / (f["xlim"][1] - f["xlim"][0])
    ty = (y - f["ylim"][0]) / (f["ylim"][1] - f["ylim"][0])
    page.mouse.click(box["x"] + box["width"] * (left + tx * w), box["y"] + box["height"] * (top + (1 - ty) * h))


def test_a_line_placed_by_clicking_is_in_the_file_numbers(viewer, new_page):
    page, fig, ann, first = open_annotations(viewer, new_page)
    assert first["spec"]["frame"]["xscale"] == "linear"
    ann.get_by_role("button", name="│ line").click()
    expect(ann.get_by_role("status")).to_contain_text("Click where the vertical line goes")
    box = fig.locator(".figure img").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=3)
    expect(fig.locator(".figure img")).to_have_css("cursor", LBDS_CROSS)            # LBD's own pointer (plan 43)
    answer = rendered(page, lambda: click_at(page, fig, first, 7.0e9, 0.8))       # the file's numbers: Hz, V
    call = answer["spec"]["calls"][0]
    assert call["method"] == "axvline" and abs(call["args"][0] - 7.0e9) < 2e5     # within a pixel or two
    assert call["kwargs"]["linestyle"] == ":" and "color" in call["kwargs"]        # the frame's colour, written in (D7)
    # in the units shown; rounded to a thousandth of the axis span (a click is as exact as a pixel)
    expect(ann.get_by_role("list", name="Annotations")).to_contain_text(re.compile(r"line at x = (7|7\.0000\d|6\.9999\d) GHz"))


def test_a_band_takes_two_clicks_and_esc_cancels(viewer, new_page):
    page, fig, ann, first = open_annotations(viewer, new_page)
    ann.get_by_role("button", name="▭ band").click()
    click_at(page, fig, first, 6.995e9, 0.8)
    expect(ann.get_by_role("status")).to_contain_text("2 of 2")
    page.keyboard.press("Escape")
    expect(ann.get_by_role("status")).to_have_count(0)
    ann.get_by_role("button", name="▭ band").click()
    click_at(page, fig, first, 7.005e9, 0.8)
    answer = rendered(page, lambda: click_at(page, fig, first, 6.995e9, 0.8))
    call = answer["spec"]["calls"][0]
    assert call["method"] == "axvspan"
    lo, hi = call["args"]
    assert abs(lo - 6.995e9) < 2e5 and abs(hi - 7.005e9) < 2e5


def test_change_and_remove_a_call(viewer, new_page):
    page, fig, ann, first = open_annotations(viewer, new_page)
    answer = rendered(page, lambda: ann.get_by_role("button", name="(a) letter").click())
    letter = {"method": "annotate", "args": ["(a)", [0.02, 0.98]],
              "kwargs": {"xycoords": "axes fraction", "va": "top", "ha": "left", "fontweight": "bold"}}
    assert answer["spec"]["calls"] == [letter]
    ann.get_by_role("button", name='Change T "(a)" (in parts of the plot)').click()
    box = ann.get_by_label("Text")
    answer = rendered(page, lambda: (box.fill("(b)"), box.press("Enter")))
    assert answer["spec"]["calls"] == [{**letter, "args": ["(b)", [0.02, 0.98]]}]   # its other arguments stay
    answer = rendered(page, lambda: ann.get_by_role("button", name='Remove T "(b)" (in parts of the plot)').click())
    assert "calls" not in answer["spec"]


def test_a_line_is_moved_in_the_units_shown(viewer, new_page):
    """✎ on a line: its position typed in GHz, stored in Hz; its look arguments stay."""
    page, fig, ann, first = open_annotations(viewer, new_page)
    ann.get_by_role("button", name="│ line").click()
    answer = rendered(page, lambda: click_at(page, fig, first, 7.0e9, 0.8))
    kwargs = answer["spec"]["calls"][0]["kwargs"]
    ann.get_by_role("button", name=re.compile(r"^Change │ line")).click()
    box = ann.get_by_label("x (GHz)")
    answer = rendered(page, lambda: (box.fill("7.004"), box.press("Enter")))
    assert answer["spec"]["calls"] == [{"method": "axvline", "args": [7.004e9], "kwargs": kwargs}]
