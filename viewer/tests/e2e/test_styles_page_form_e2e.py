"""The Styles page on the shared style form (plan 20.21, F1): it opens on the current default preset,
the form says what the preset sets, the preview shows a setting removed, Rename, the JSON window."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row

MM = 1 / 25.4


def styles(page):
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    expect(page.locator(".styles-page")).to_be_visible()
    return page.locator(".styles-page")


def test_opens_on_the_default_and_the_preview_shows_a_removal(viewer, new_page, cfg):
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [120 * MM, 64 * MM]}})
    cfg.set_default_style("paper")
    d = lbd.Dataset("ramp")
    d.add_axis("t", np.linspace(0, 1, 20))
    d.add_value("v", np.sin(np.linspace(0, 6, 20)), axes="t")
    d.save(viewer.data / "ramp.lbd")
    page = new_page("Figure")
    row(page, "ramp.lbd").dblclick()                                       # the preview's file
    expect(page.locator("main:not([hidden]) .figure img")).to_be_visible()
    s = styles(page)
    expect(s.locator(".style-editor h2")).to_contain_text("paper")         # the current default (bug 10)
    s.get_by_role("searchbox", name="Find a setting").fill("width")
    width = s.locator(".style-field").filter(has=page.locator(".style-field-name", has_text=re.compile(r"^Width \(mm\)$"))).first
    expect(width).to_have_class(re.compile(r"\brow-set\b"))                  # set by this preset
    # the preview draws the Curves sample (plan 21.4), with the style as edited; under load the
    # first preview's answer (still 120 mm) can come after the click, so wait for the one asked after it
    def after_removal(r):
        if not (r.url.endswith("/api/style-preview") and r.request.method == "POST"):
            return False
        return r.request.post_data_json["style"]["rcparams"]["figure.figsize"][0] != 120 * MM

    with page.expect_response(after_removal) as answer:
        width.get_by_role("button", name="Remove Width (mm) from this preset").click()   # the built-in value again
    assert answer.value.json()["size_mm"][0] == 85                         # the removal shows (bug 4)


def test_rename_and_edit_as_json(viewer, new_page, cfg):
    cfg.store.save("mine", {"rcparams": {"font.size": 11}})
    page = new_page("Figure")
    s = styles(page)
    s.locator(".style-list").get_by_role("button", name=re.compile("^mine")).click()
    expect(s.locator(".style-editor h2")).to_contain_text("mine")
    s.get_by_role("button", name="Rename…").click()
    dialog = page.locator("dialog.confirm-dialog")
    dialog.locator("input").fill("ours")
    dialog.get_by_role("button", name="OK").click()
    expect(s.locator(".style-editor h2")).to_contain_text("ours")
    expect(s.locator("aside.style-list")).not_to_contain_text("mine")
    assert cfg.store.preset("ours")["rcparams"] == {"font.size": 11}
    s.get_by_role("button", name="Edit as JSON…").click()
    w = page.locator(".floating")
    expect(w.locator(".cm-content")).to_contain_text('"font.size": 11')
