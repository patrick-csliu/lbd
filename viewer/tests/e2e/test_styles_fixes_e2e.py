"""The Styles page's fixes from the whole-project check (plan 23, lane F), in a real browser."""

import json
import re

from playwright.sync_api import Page, expect

from test_styles_page_e2e import confirm_dialog, open_styles


def test_a_preset_from_a_newer_lbd_can_be_previewed_and_saved(cfg, viewer, new_page):
    """F-700: the page edits what it knows, the preview draws it, Save keeps the rest."""
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "newer.lbd.json"
    path.write_text(json.dumps({"lbd_style": 2, "figure": {"width_mm": 90, "future_knob": 3},
                                "future_section": {"a": 1}}), encoding="utf-8")
    page = new_page()
    open_styles(page, "newer")
    kept = page.locator(".kept-settings")
    expect(kept).to_contain_text("Kept from a newer LBD")
    expect(kept).to_contain_text("future_knob")
    expect(page.locator(".styles-preview img")).to_be_visible()
    expect(page.locator(".styles-preview .error-box")).to_have_count(0)
    page.get_by_label("Description").fill("changed here")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".toast").filter(has_text='Saved style "newer"')).to_be_visible()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["description"] == "changed here"
    assert on_disk["figure"]["future_knob"] == 3 and on_disk["future_section"] == {"a": 1}
    assert on_disk["figure"]["width_mm"] == 90
