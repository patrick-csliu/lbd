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
