"""Saved ticks on the Figure page (plan 26; plan 28a §4): `axes.xticks` without texts never takes the
page down (F-1406); the ticks' own texts (`axes.xticklabels`, whole) stay while their positions do
(F-1410)."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def make(viewer, axes):
    d = lbd.Dataset("ticked")
    f = np.linspace(4.99e9, 5.01e9, 41)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("v", np.cos((f - 5e9) / 1e6), axes="f", unit="V", label="Signal")
    d.plot = {"kind": "curve", "values": ["v"], "axes": axes}
    d.save(viewer.data / "ticked.lbd")


def open_it(viewer, new_page, axes):
    make(viewer, axes)
    page = new_page("Figure")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    first = rendered(page, lambda: row(page, "ticked.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])"), first, errors


def test_ticks_without_texts_take_a_change(viewer, new_page):
    page, fig, _, errors = open_it(viewer, new_page, {"xticks": [4.995e9, 5e9, 5.005e9]})
    title = section(fig, "Axes").get_by_label("Title")
    answer = rendered(page, lambda: (title.fill("A title"), title.press("Enter")))
    assert answer["spec"]["axes"]["title"] == "A title"
    expect(section(fig, "Axes").get_by_label("x ticks")).to_have_value("4.995, 5, 5.005")
    assert errors == []
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_be_visible()     # the page is still there


def test_retyping_the_positions_keeps_the_tick_texts(viewer, new_page):
    at = [4.995e9, 5e9, 5.005e9]
    texts = ["−5 MHz", "f0", "+5 MHz"]
    page, fig, _, _ = open_it(viewer, new_page, {"xticks": at, "xticklabels": texts})
    axes = section(fig, "Axes")
    expect(axes.get_by_role("group", name="Ticks x")).to_contain_text("“f0”")
    box = axes.get_by_label("x ticks")
    box.fill("4.995, 5, 5.005")                                # the same positions: nothing changes
    box.press("Enter")
    title = axes.get_by_label("Title")
    answer = rendered(page, lambda: (title.fill("T"), title.press("Enter")))
    assert answer["spec"]["axes"] == {"xticks": at, "xticklabels": texts, "title": "T"}
    answer = rendered(page, lambda: (box.fill("4.995, 5.005"), box.press("Enter")))
    assert answer["spec"]["axes"] == {"xticks": [4.995e9, 5.005e9], "title": "T"}   # other positions: the texts go
