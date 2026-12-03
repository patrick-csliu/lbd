"""The property cycle as a table of entries on the Styles page (plan 29, item 5): any way of writing
`axes.prop_cycle` shows as one row per entry and one column per property, read by matplotlib on
the server; an edit writes the table back in one plain form; a text no edit touched stays as
written; a cycle matplotlib refuses shows its reason, never the layer below's colours."""

import json
import re
from pathlib import Path

from playwright.sync_api import expect

from test_styles_page_e2e import open_styles

CREAM = json.loads((Path(__file__).parents[1] / "data" / "cream.lbd.json").read_text(encoding="utf-8"))
CREAM_CYCLE = CREAM["rcparams"]["axes.prop_cycle"]


def colours(page):
    return page.locator(".style-field[data-common='colours']")


def save(page):
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()


def stored_after(page, action):
    """Do `action` and return the cycle's text the form writes (the server's answer to the table)."""
    with page.expect_response(lambda r: r.url.endswith("/api/style/cycle-text")) as answer:
        action()
    return answer.value.json()["text"]


def type_into(box, text):
    box.fill(text)
    box.press("Enter")


def test_the_cream_cycle_is_six_rows_and_a_changed_colour_keeps_the_line_styles(cfg, viewer, new_page):
    cfg.save_preset("cream", {k: v for k, v in CREAM.items() if k != "name"})
    page = new_page()
    open_styles(page, "cream")
    field = colours(page)
    expect(field.locator("tr.cycle-entry")).to_have_count(6)
    expect(field.get_by_label("Property cycle 1 color")).to_have_value("#D4A373")
    tan = field.locator("tr.cycle-entry").first.locator(".swatch")
    assert tan.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(212, 163, 115)"
    assert [field.get_by_label(f"Property cycle {i} linestyle").input_value() for i in range(1, 7)] == ["-", "-", ":", "--", "--", ":"]
    expect(field.locator(".cycle-field")).not_to_have_class(re.compile("inherited"))
    expected = CREAM_CYCLE.replace("'#D4A373', '#000000'", "'#112233', '#000000'", 1)
    with page.expect_request(lambda r: r.url.endswith("/api/style-preview") and "#112233" in (r.post_data or "")) as preview:
        assert stored_after(page, lambda: type_into(field.get_by_label("Property cycle 1 color"), "#112233")) == expected
    assert preview.value.post_data_json["style"]["rcparams"]["axes.prop_cycle"] == expected   # the line styles are kept
    expect(field.get_by_label("Property cycle 3 linestyle")).to_have_value(":")
    save(page)
    assert cfg.preset("cream")["rcparams"]["axes.prop_cycle"] == expected


def test_entries_and_properties_are_added_moved_and_removed(cfg, viewer, new_page):
    cfg.save_preset("two", {"rcparams": {"axes.prop_cycle": "cycler('color', ['#111111', '#222222'])"}})
    page = new_page()
    open_styles(page, "two")
    field = colours(page)
    rows = field.locator("tr.cycle-entry")
    expect(rows).to_have_count(2)
    # + Entry: a copy of the last entry
    assert stored_after(page, lambda: field.get_by_role("button", name="+ Entry").click()) == \
        "cycler('color', ['#111111', '#222222', '#222222'])"
    expect(rows).to_have_count(3)
    # an entry moved down: an earlier curve takes the next one's values
    assert stored_after(page, lambda: field.get_by_role("button", name="Move entry 1 down").click()) == \
        "cycler('color', ['#222222', '#111111', '#222222'])"
    expect(field.get_by_label("Property cycle 2 color")).to_have_value("#111111")
    # × removes that entry: a cross (an icon), with a tooltip saying what it removes
    remove = field.get_by_role("button", name="Remove entry 3")
    expect(remove).to_have_attribute("title", "Remove this entry")
    expect(remove.locator("svg")).to_have_count(1)
    assert stored_after(page, remove.click) == "cycler('color', ['#222222', '#111111'])"
    # + Property: a column filled from the style's matching setting (lines.marker), × removes it
    assert stored_after(page, lambda: field.get_by_label("Add a property to every entry").select_option("marker")) == \
        "cycler('color', ['#222222', '#111111']) + cycler('marker', ['None', 'None'])"
    stored_after(page, lambda: field.get_by_label("Property cycle 2 marker").select_option("o"))
    expect(field.get_by_label("Property cycle 2 marker")).to_have_value("o")
    assert stored_after(page, lambda: field.get_by_role("button", name="Remove the property marker").click()) == \
        "cycler('color', ['#222222', '#111111'])"
    # the last property and the last entry can't be removed
    stored_after(page, lambda: field.get_by_role("button", name="Remove entry 2").click())
    expect(field.get_by_role("button", name="Remove entry 1")).to_be_disabled()
    expect(field.get_by_role("button", name="Remove entry 1")).to_have_attribute("title", "A cycle needs at least one entry")
    expect(field.get_by_role("button", name="Remove the property color")).to_be_disabled()
    save(page)
    assert cfg.preset("two")["rcparams"]["axes.prop_cycle"] == "cycler('color', ['#222222'])"


def test_a_product_is_kept_as_written_until_edited(cfg, viewer, new_page):
    star = "cycler('color', ['r', 'g']) * cycler('linestyle', ['-', ':'])"
    cfg.save_preset("star", {"rcparams": {"axes.prop_cycle": star}})
    page = new_page()
    open_styles(page, "star")
    field = colours(page)
    expect(field.locator("tr.cycle-entry")).to_have_count(4)
    assert [field.get_by_label(f"Property cycle {i} color").input_value() for i in range(1, 5)] == ["r", "r", "g", "g"]
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()     # read, not rewritten
    text = stored_after(page, lambda: type_into(field.get_by_label("Property cycle 4 linestyle"), "--"))
    assert text == "cycler('color', ['r', 'r', 'g', 'g']) + cycler('linestyle', ['-', ':', '-', '--'])"
    expect(field.locator(".msg-note")).to_have_text(f"Written as a list of 4 entries (was: {star})")


def test_a_cycle_not_set_here_shows_the_layer_below_and_the_first_edit_copies_it(cfg, viewer, new_page):
    cfg.save_preset("paper", {"rcparams": {"font.size": 9}})
    page = new_page()
    open_styles(page, "paper")
    field = colours(page)
    expect(field.locator(".cycle-field.inherited")).to_be_visible()
    expect(field.locator(".src-chip")).to_have_text("built-in")
    expect(field.locator("tr.cycle-entry")).to_have_count(7)
    text = stored_after(page, lambda: type_into(field.get_by_label("Property cycle 1 color"), "tab:red"))
    assert text.startswith("cycler('color', ['tab:red', '#0072B2', '#E69F00'")
    expect(field.locator(".cycle-field.inherited")).to_have_count(0)


def test_a_refused_cell_says_why_beside_it_and_nothing_is_stored(cfg, viewer, new_page):
    cfg.save_preset("two", {"rcparams": {"axes.prop_cycle": "cycler('color', ['#111111', '#222222'])"}})
    page = new_page()
    open_styles(page, "two")
    field = colours(page)
    type_into(field.get_by_label("Property cycle 2 color"), "nocolour")
    expect(field.locator("tr.cycle-problem")).to_contain_text("entry 2, color")
    expect(field.locator("td.bad")).to_have_count(1)
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()


def test_a_cycle_matplotlib_refuses_shows_its_reason_and_no_swatches(cfg, viewer, new_page):
    """A refused text can't be saved in a preset, so the server's reading of one is put in its place."""
    cfg.save_preset("two", {"rcparams": {"axes.prop_cycle": "cycler('color', ['#111111', '#222222'])"}})
    page = new_page()
    def refused(route):                                   # this preset's text only, not the built-in one
        if "#111111" in (route.request.post_data or ""):
            route.continue_(post_data=json.dumps({"text": "cycler('colour', ['r'])"}))
        else:
            route.continue_()

    page.route("**/api/style/cycle", refused)
    open_styles(page, "two")
    field = colours(page)
    expect(field.locator(".cycle-refused")).to_contain_text("Unknown artist propert")
    expect(field.locator(".cycle-refused code")).to_have_text("cycler('color', ['#111111', '#222222'])")
    expect(field.locator(".cycle-table")).to_have_count(0)
    expect(field.locator(".swatch")).to_have_count(0)
    replace = field.get_by_role("button", name="Replace with the style below's cycle")
    expect(replace).to_have_attribute("title", re.compile("built-in's cycle"))
    replace.click()
    expect(field.locator(".cycle-field.inherited")).to_be_visible()
    save(page)
    assert "axes.prop_cycle" not in cfg.preset("two").get("rcparams", {})
