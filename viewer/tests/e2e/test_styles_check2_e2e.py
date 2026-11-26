"""The Styles page's and the Settings dialog's fixes from check 2 (plan 26, lane S), in a real browser."""

import json

from playwright.sync_api import expect

from test_styles_page_e2e import confirm_dialog, open_styles


def test_duplicate_keeps_the_settings_kept_from_a_newer_lbd(cfg, viewer, new_page):
    """F-1701: Duplicate of a preset from a newer LBD: the copy keeps them, with the form's unsaved change."""
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "newer.lbd.json").write_text(json.dumps({"lbd_style": 2, "figure": {"width_mm": 90, "future_knob": 3},
                                                       "future_section": {"a": 1}}), encoding="utf-8")
    page = new_page()
    open_styles(page, "newer")
    page.get_by_label("Description").fill("unsaved here")
    page.get_by_role("button", name="Duplicate").click()
    dialog = confirm_dialog(page)
    dialog.get_by_role("textbox").fill("newer dup")
    dialog.get_by_role("button", name="OK").click()
    expect(page.locator(".style-editor h2")).to_contain_text("newer dup")
    expect(page.locator(".kept-settings")).to_contain_text("future_knob")
    assert cfg.store.kept("newer dup") == cfg.store.kept("newer") == {"figure": {"future_knob": 3}, "future_section": {"a": 1}}
    assert cfg.preset("newer dup")["description"] == "unsaved here"
    assert "description" not in cfg.preset("newer")


def rename_in_another_page(cfg, new_page):
    """Page b shows "lab" with an unsaved description; page a renames "lab" to "group"."""
    cfg.save_preset("lab", {"figure": {"width_mm": 90}})
    a, b = new_page(), new_page()
    open_styles(a, "lab")
    open_styles(b, "lab")
    b.get_by_label("Description").fill("mine, unsaved")
    a.get_by_role("button", name="Rename…").click()
    confirm_dialog(a).get_by_role("textbox").fill("group")
    confirm_dialog(a).get_by_role("button", name="OK").click()
    return b


def test_a_rename_in_another_page_names_the_new_name(cfg, viewer, new_page):
    """F-1702: page b's bar said "was deleted"; Save it again made "lab" again beside "group"."""
    b = rename_in_another_page(cfg, new_page)
    bar = b.locator(".notice-bar.warning")
    expect(bar).to_contain_text('"lab" was renamed to "group" in another tab or program')
    expect(bar.get_by_role("button", name="Save it again")).to_have_count(0)
    # Save as group (yours): page b's settings go into "group"; no "lab" is made again
    bar.get_by_role("button", name="Save as group (yours)").click()
    expect(b.locator(".style-editor h2")).to_contain_text("group")
    expect(b.get_by_label("Description")).to_have_value("mine, unsaved")
    expect(b.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("group")["description"] == "mine, unsaved"
    assert "lab" not in cfg.style_names()


def test_show_the_new_name_after_a_rename_elsewhere(cfg, viewer, new_page):
    """F-1702: Show group drops the unsaved change and opens the renamed preset."""
    b = rename_in_another_page(cfg, new_page)
    b.locator(".notice-bar.warning").get_by_role("button", name="Show group").click()
    expect(b.locator(".style-editor h2")).to_contain_text("group")
    expect(b.get_by_label("Description")).not_to_have_value("mine, unsaved")
    expect(b.locator(".notice-bar.warning")).to_have_count(0)
