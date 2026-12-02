"""Plan 31: a file whose measured data was changed on request shows "Data edited" with its details,
in the Library and in Explore; a file as measured shows nothing of it."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row


def make_edited(viewer):
    p = viewer.data / "edited.lbd"
    d = lbd.Dataset("Edited ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V")
    d.save(p)
    d.values["v"].data = d.values["v"].data * 2
    d.save(p, overwrite=True)
    return p


def test_the_library_and_explore_show_data_edited(viewer, new_page):
    make_edited(viewer)
    page = new_page("Library")
    page.locator(".library-row", has_text="Edited ramp").click(timeout=20_000)
    detail = page.locator(".library-detail")
    edited = detail.locator("dd.data-edited")
    expect(edited).to_contain_text("(values/v)")
    assert "Measured data changed on request" in edited.get_attribute("title")
    page.locator(".library-row", has_text="a.lbd").first.click()                  # a file as measured
    expect(detail.locator("dd.data-edited")).to_have_count(0)

    page.get_by_role("tab", name="Explore", exact=True).click()
    row(page, "edited.lbd").dblclick()
    explore = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    explore.get_by_role("button", name="File contents").first.click() if explore.get_by_role(
        "button", name="File contents").count() else None
    expect(page.locator("dd.data-edited").first).to_contain_text("(values/v)")
