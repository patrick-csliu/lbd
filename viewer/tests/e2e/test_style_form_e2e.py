"""The style form (StyleForm.tsx, plan 20.21a, 28a §6) on the Figure page's "All style settings…"
window: each setting shows where its value comes from (matplotlib's default, built-in, the preset,
this file), an empty field takes the value below, LBD's words store matplotlib's values (rule 3), a
value a field can't show is "set in JSON", search and Only changed, the calls' arguments, fixed scales."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered

MM = 1 / 25.4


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


def search(w, text):
    w.get_by_role("searchbox", name="Search settings").fill(text)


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


def test_width_in_mm_stores_figsize_in_inches_and_says_where_it_comes_from(viewer, new_page):
    page, figure, w = open_form(viewer, new_page, style={"rcparams": {"font.size": 9}})
    search(w, "width")
    width = field(w, "Width (mm)")
    expect(width.locator(".src-chip")).to_contain_text("preset")
    assert width.get_by_role("textbox").get_attribute("placeholder") == "85"
    style = sent_style(page, lambda: (width.get_by_role("textbox").fill("70"), width.get_by_role("textbox").press("Enter")))
    assert style["rcparams"]["figure.figsize"] == [70 * MM, 64 * MM]       # the whole pair, in inches
    expect(width.locator(".src-chip")).to_contain_text("this file")
    search(w, "height")
    expect(field(w, "Height (mm)").locator(".src-chip")).to_contain_text("this file")
    search(w, "width")
    answer = rendered(page, lambda: field(w, "Width (mm)").locator("button.src-chip").click())   # the value below again
    assert answer["size_mm"][0] == 85


def test_automatic_and_from_the_layers_below_are_two_states(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    search(w, "bars3d cmap")
    size = field(w, "Colour map")
    auto = size.get_by_role("checkbox", name="auto")
    expect(auto).to_be_checked()                                   # the built-in value is automatic
    expect(size.locator(".src-chip")).to_contain_text("preset")
    box = size.get_by_role("combobox")                             # a text box offering the colour maps
    rendered(page, lambda: box.fill("magma"))
    expect(auto).not_to_be_checked()
    rendered(page, lambda: auto.check())
    expect(size.locator(".src-chip")).to_contain_text("this file")  # automatic, said by this figure
    expect(box).to_have_attribute("placeholder", "automatic")


def test_search_by_matplotlib_name_and_only_changed(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    search(w, "legend.frameon")
    expect(w.locator(".style-field")).to_have_count(2)              # Common's Frame and matplotlib's own
    rc = w.locator(".style-field[data-rcparam='legend.frameon']")
    expect(rc.locator(".style-field-words")).to_have_text("Legend frame")
    style = sent_style(page, lambda: rc.get_by_role("combobox").select_option("true"))
    assert style["rcparams"] == {"legend.frameon": True}
    expect(field(w, "Frame").get_by_role("combobox")).to_have_value("true")   # both edit the same setting
    search(w, "")
    w.get_by_role("checkbox", name="Only changed (1)").check()
    expect(w.locator(".style-field")).to_have_count(2)
    expect(rc).to_be_visible()


def test_a_refused_setting_is_shown_with_its_reason_and_never_as_an_input(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    search(w, "usetex")
    usetex = w.locator(".style-field[data-rcparam='text.usetex']")
    expect(usetex).to_contain_text("not allowed")
    expect(usetex).to_contain_text("it runs LaTeX")
    expect(usetex.locator("input, select")).to_have_count(0)
    search(w, "svg.fonttype")
    expect(w.locator(".style-field[data-rcparam='svg.fonttype']")).to_contain_text("set by LBD")


def test_colours_write_the_property_cycle_and_fixed_scales_refuse_a_name_twice(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    search(w, "colours")
    colours = field(w, "Colours")
    first = colours.get_by_role("textbox").first
    first.fill("tab:orange")
    style = sent_style(page, lambda: first.press("Enter"))
    assert style["rcparams"]["axes.prop_cycle"].startswith("cycler('color', ['tab:orange', '#0072B2'")
    swatch = colours.locator(".swatch").first
    assert swatch.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(255, 127, 14)"
    search(w, "quantities")
    w.get_by_role("button", name="+ Fixed scale").click()
    w.get_by_role("button", name="+ Fixed scale").click()
    names = w.get_by_role("textbox", name="Quantity name")
    names.nth(1).fill("quantity1")
    names.nth(1).blur()
    expect(w.get_by_role("alert")).to_contain_text("already in the list")
    names.nth(1).fill("")
    names.nth(1).blur()
    expect(w.get_by_role("alert")).to_contain_text("needs a name")


def test_a_number_applies_on_enter_and_only_in_its_range(viewer, new_page):
    """21.5k (F-006): a number is a draft until Enter or leaving the field."""
    page, figure, w = open_form(viewer, new_page)
    search(w, "width")
    box = field(w, "Width (mm)").get_by_role("textbox")
    sent = []
    page.on("request", lambda r: sent.append(r) if r.url.endswith("/api/render") else None)
    box.press_sequentially("5", delay=100)
    box.press("Enter")
    expect(box).to_have_attribute("aria-invalid", "true")
    expect(box).to_have_attribute("title", "Outside the range: from 10 to 1000")
    page.wait_for_timeout(600)
    assert sent == []
    box.press_sequentially("0", delay=100)                              # 50
    style = sent_style(page, lambda: box.press("Enter"))
    assert style["rcparams"]["figure.figsize"][0] == 50 * MM and len(sent) == 1


def test_a_value_the_field_cant_show_is_set_in_json_until_changed(viewer, new_page):
    """Rule 3 (§6): legend.loc "(0.5, 0.5)" is shown as set in JSON; Where writes a place, and
    outside right is matplotlib's figure legend (kwargs.legend.loc)."""
    page, figure, w = open_form(viewer, new_page, style={"rcparams": {"legend.loc": "(0.5, 0.5)"}})
    search(w, "legend")
    where = field(w, "Where")
    expect(where).to_contain_text('set in JSON: "(0.5, 0.5)"')
    style = sent_style(page, lambda: where.get_by_role("combobox").select_option("outside right"))
    assert style["kwargs"] == {"legend": {"loc": "outside right upper"}}
    assert style["rcparams"]["legend.loc"] == "(0.5, 0.5)"            # left as it is: another setting
    style = sent_style(page, lambda: where.get_by_role("combobox").select_option("upper left"))
    assert style["rcparams"]["legend.loc"] == "upper left" and "kwargs" not in style


def test_a_call_argument_is_added_by_its_name(viewer, new_page):
    page, figure, w = open_form(viewer, new_page)
    search(w, "legend")
    group = w.locator("details[data-group='kwargs.legend']")
    new = group.get_by_role("combobox", name="New argument of legend")
    new.fill("nope")
    new.press("Enter")
    expect(group.get_by_role("alert")).to_contain_text("takes no argument 'nope'")
    new.fill("ncols")
    new.press("Enter")
    box = group.get_by_role("textbox", name="legend ncols")
    box.fill("2")
    style = sent_style(page, lambda: box.press("Enter"))
    assert style["kwargs"] == {"legend": {"ncols": 2}}                 # a number: JSON
