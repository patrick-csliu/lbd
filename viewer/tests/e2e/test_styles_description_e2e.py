"""The Styles page's Description box and remove buttons (plan 29, item 9): the description is one
line at rest ending in "…" (its tooltip the whole text) and grows over the settings below while
edited; Enter applies, Escape puts it back. The remove buttons show × (not a lone "?", which looked
like a help link) and say what they remove."""

import json
import re
from pathlib import Path

from playwright.sync_api import expect

from test_styles_page_e2e import open_styles

CREAM = json.loads((Path(__file__).parents[1] / "data" / "cream.lbd.json").read_text(encoding="utf-8"))


def to_end(box):
    """The caret at the end of the text: Control+End does it on Windows and Linux, not on macOS
    (the 3.1.0 release run), so it is set directly."""
    box.evaluate("e => e.setSelectionRange(e.value.length, e.value.length)")


def save_cream(cfg):
    cfg.save_preset("cream", {k: v for k, v in CREAM.items() if k != "name"})


def test_the_description_is_one_line_at_rest_and_grows_over_the_settings_while_edited(cfg, viewer, new_page):
    save_cream(cfg)
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page, "cream")
    field = page.locator(".style-field.description-field")
    box = field.get_by_label("Description")
    text = CREAM["description"]
    # as wide as the form, not the 16em of a short setting
    form_width = page.locator(".styles-form .style-form-body").evaluate("e => e.clientWidth")
    assert field.locator(".grow-field").evaluate("e => e.getBoundingClientRect().width") > 0.9 * form_width
    # at rest: one line, cut with "…", the whole text in its tooltip
    folded = field.locator(".grow-folded")
    expect(folded).to_have_text(text)
    assert folded.evaluate("e => e.scrollWidth > e.clientWidth && getComputedStyle(e).textOverflow === 'ellipsis'")
    assert field.locator(".grow-field").get_attribute("title") == text
    one_line = box.evaluate("e => e.getBoundingClientRect().height")
    # the form's font, not the JSON editor's monospace
    assert box.evaluate("e => getComputedStyle(e).fontFamily") == page.locator(".style-field-name").first.evaluate("e => getComputedStyle(e).fontFamily")
    below = page.locator(".style-group").first
    top_below = below.evaluate("e => e.getBoundingClientRect().top")
    # with the focus: the whole text shows, the box floats over what is below, which doesn't move
    box.click()
    expect(folded).to_have_count(0)
    page.wait_for_function("h => document.activeElement.getBoundingClientRect().height > h * 2", arg=one_line)
    assert box.evaluate("e => e.scrollHeight <= e.clientHeight + 1")
    assert below.evaluate("e => e.getBoundingClientRect().top") == top_below
    # Escape puts the stored text back; Enter applies
    to_end(box)
    box.type(" More.")
    box.press("Escape")
    expect(box).to_have_value(text)
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    box.click()
    to_end(box)
    box.type(" More.")
    box.press("Enter")
    expect(box).to_have_value(text + " More.")
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("cream")["description"] == text + " More."


def test_the_remove_buttons_show_a_cross_and_say_what_they_remove(cfg, viewer, new_page):
    cfg.save_preset("three", {"rcparams": {"axes.prop_cycle": "cycler('color', ['#111111', '#222222', '#333333'])"},
                              "kwargs": {"scatter": {"alpha": 0.5}}})
    page = new_page()
    open_styles(page, "three")
    page.get_by_role("searchbox", name="Find a setting").fill("alpha")
    arg = page.locator(".style-field[data-argument='scatter.alpha']")
    remove = arg.get_by_role("button", name="Remove scatter alpha")
    expect(remove).to_have_attribute("title", "Remove it here: the value below again")
    expect(remove.locator("svg")).to_have_count(1)
    expect(remove).to_have_text("")
    remove.click()
    expect(remove).to_have_count(0)                     # the value below again: its chip says where from
    expect(arg.locator(".src-chip")).to_have_text("built-in")


def test_the_default_styles_description_is_the_built_in_one(cfg, viewer, new_page):
    """Plan 33 item 2: Default's description belongs to the built-in style, so its chip says
    "built-in" (it said "this preset", as if written by hand); another preset shows the text in grey
    until it writes its own."""
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page, "default")
    field = page.locator(".style-field.description-field")
    expect(field.locator(".src-chip")).to_have_text("built-in")
    expect(field.locator(".src-chip")).not_to_contain_text("this preset")
    expect(field.get_by_label("Description")).to_have_value("")
    expect(field.get_by_label("Description")).to_have_attribute("placeholder", re.compile(r"^built-in: Journal figure for APS and AIP"))

    cfg.save_preset("plain", {"rcparams": {"font.size": 9}})
    page.reload()
    open_styles(page, "plain")
    expect(field.locator(".src-chip")).to_have_text("built-in")
    expect(field.get_by_label("Description")).to_have_attribute("placeholder", re.compile(r"^built-in: Journal figure"))
