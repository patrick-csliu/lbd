"""The style form (StyleForm.tsx, plan 20.21a, b, f; 20a §7.3, §11.10), on the Figure page's
"All style settings…" window: each setting shows where its value comes from, an empty field takes
the value below, automatic is its own state, search and Only changed, lists and fixed scales."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def open_form(viewer, new_page, style=None):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    if style:
        d.style = style
    d.save(viewer.data / "ramp.lbd")
    page = new_page()
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    figure = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    section(figure, "Style").get_by_role("button", name="All style settings…").click()
    w = page.get_by_role("dialog", name="All style settings")
    expect(w.get_by_role("searchbox", name="Search settings")).to_be_visible()
    return page, figure, w


def field(w, name):
    label = w.page.locator(".style-field-name", has_text=re.compile(f"^{re.escape(name)}$"))
    return w.locator(".style-field").filter(has=label).first


def test_a_field_shows_where_its_value_comes_from_and_edits_redraw(viewer, new_page):
    page, figure, w = open_form(viewer, new_page, style={"figure": {"height_mm": 50}})
    w.get_by_role("searchbox", name="Search settings").fill("width")
    width = field(w, "Width (mm)")
    expect(width.locator(".src-chip")).to_contain_text("preset")
    assert width.get_by_role("textbox").get_attribute("placeholder") == "85"
    answer = rendered(page, lambda: (width.get_by_role("textbox").fill("70"), width.get_by_role("textbox").press("Enter")))
    assert answer["size_mm"][0] == 70
    expect(width.locator(".src-chip")).to_contain_text("this file")
    w.get_by_role("searchbox", name="Search settings").fill("height")
    expect(field(w, "Height (mm)").locator(".src-chip")).to_contain_text("this file")
    w.get_by_role("searchbox", name="Search settings").fill("width")
    answer = rendered(page, lambda: field(w, "Width (mm)").locator("button.src-chip").click())   # back to the value below
    assert answer["size_mm"][0] == 85


def test_automatic_and_from_preset_are_two_states(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Search settings").fill("axes.title size")
    size = field(w, "Size (pt)")
    auto = size.get_by_role("checkbox", name="auto")
    expect(auto).to_be_checked()                                 # the built-in value is automatic
    expect(size.locator(".src-chip")).to_contain_text("preset")
    rendered(page, lambda: (size.get_by_role("textbox").fill("14"), size.get_by_role("textbox").press("Enter")))
    expect(auto).not_to_be_checked()
    rendered(page, lambda: auto.check())
    expect(size.locator(".src-chip")).to_contain_text("this file")   # automatic, said by this figure
    expect(size.get_by_role("textbox")).to_have_attribute("placeholder", "automatic")


def test_search_and_only_changed(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Search settings").fill("legend.location")
    expect(w.locator(".style-field")).to_have_count(1)
    rendered(page, lambda: field(w, "Location").get_by_role("combobox").select_option("upper left"))
    w.get_by_role("searchbox", name="Search settings").fill("")
    w.get_by_role("checkbox", name="Only changed (1)").check()
    expect(w.locator(".style-field")).to_have_count(1)
    expect(w.locator(".style-field")).to_contain_text("Location")


def test_colours_accept_matplotlib_names_and_fixed_scales_refuse_a_name_twice(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Search settings").fill("colors")
    colours = field(w, "Colors")
    first = colours.get_by_role("textbox").first
    rendered(page, lambda: first.fill("tab:orange"))
    swatch = colours.locator(".swatch").first
    assert swatch.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(255, 127, 14)"
    w.get_by_role("searchbox", name="Search settings").fill("quantities")
    w.get_by_role("button", name="+ Fixed scale").click()
    w.get_by_role("button", name="+ Fixed scale").click()
    names = w.get_by_role("textbox", name="Quantity name")
    names.nth(1).fill("quantity1")
    names.nth(1).blur()
    expect(w.get_by_role("alert")).to_contain_text("already in the list")
    names.nth(1).fill("")
    names.nth(1).blur()
    expect(w.get_by_role("alert")).to_contain_text("needs a name")


def sent_style(page, action):
    """Do `action` and return the style of the last render request it sends."""
    sent = []

    def collect(r):
        if r.url.endswith("/api/render"):
            sent.append(r.post_data_json)

    page.on("request", collect)
    try:
        rendered(page, action)
    finally:
        page.remove_listener("request", collect)
    return sent[-1]["style"]


def test_a_number_applies_on_enter_and_only_in_its_range(viewer, new_page):
    """21.5k (F-006): as in the Style section, a number is a draft until Enter or leaving the field."""
    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Search settings").fill("width")
    box = field(w, "Width (mm)").get_by_role("textbox")
    sent = []
    page.on("request", lambda r: sent.append(r) if r.url.endswith("/api/render") else None)
    box.press_sequentially("5", delay=100)
    box.press("Enter")
    expect(box).to_have_attribute("aria-invalid", "true")
    expect(box).to_have_attribute("title", "Outside the range: above 10 to 1000")
    page.wait_for_timeout(600)
    assert sent == []
    box.press_sequentially("0", delay=100)                              # 50
    style = sent_style(page, lambda: box.press("Enter"))
    assert style["figure"]["width_mm"] == 50 and len(sent) == 1


def test_the_legend_position_is_two_numbers_applied_together(viewer, new_page):
    """21.2a: across and up; nothing is sent until both are numbers in range, then on leaving."""
    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Search settings").fill("legend position")
    position = field(w, "Position")
    across, up = position.get_by_role("spinbutton", name="Position across"), position.get_by_role("spinbutton", name="Position up")
    across.fill("0.3")
    up.focus()                                                   # one of two: kept, marked, nothing sent
    expect(up).to_have_class(re.compile("bad"))
    up.fill("5")
    across.focus()
    expect(up).to_have_attribute("title", re.compile("Outside the range"))
    up.fill("0.4")
    style = sent_style(page, lambda: up.press("Enter"))
    assert style["figure"]["axes"]["legend"]["anchor"] == [0.3, 0.4]
    expect(position.locator(".src-chip")).to_contain_text("this file")
    across.fill("")
    up.fill("")
    style = sent_style(page, lambda: up.press("Enter"))           # both empty: the value below again
    assert "anchor" not in style.get("figure", {}).get("axes", {}).get("legend", {})
