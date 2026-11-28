"""A saved view of single numbers as bars is drawn on the Figure page, as lbd.plot draws it (plan 26,
F-1417); the numbers are listed too."""

from playwright.sync_api import expect

import lbd
from pageui import row
from test_histogram_e2e import rendered


def test_a_saved_view_of_single_numbers_as_bars_is_drawn(viewer, new_page):
    d = lbd.Dataset("coherence")
    for name, v in (("T1", 21e-6), ("T2", 14e-6), ("Q", 3e5), ("f", 5e9)):
        d.add_value(name, v, unit="s" if name.startswith("T") else "")
    d.plot = {"kind": "bars", "values": ["T1", "T2"], "axes": {"title": "Coherence times"}}
    d.save(viewer.data / "coherence.lbd")
    page = new_page("Figure")
    answer = rendered(page, lambda: row(page, "coherence.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    assert answer["spec"]["kind"] == "bars" and answer["spec"]["axes"]["title"] == "Coherence times"
    expect(fig.locator(".figure img")).to_be_visible()
    expect(fig).to_contain_text("T1 = ")                                        # the numbers listed


def test_only_single_numbers_without_a_saved_view_are_a_list(viewer, new_page):
    d = lbd.Dataset("numbers")
    d.add_value("T1", 21e-6, unit="s")
    d.save(viewer.data / "numbers.lbd")
    page = new_page("Figure")
    row(page, "numbers.lbd").dblclick()
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    expect(fig).to_contain_text("This file has only single numbers")
