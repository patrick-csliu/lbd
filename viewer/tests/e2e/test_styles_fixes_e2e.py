"""The Styles page's fixes from the whole-project check (plan 23, lane F), in a real browser."""

import json
import re
import pytest

from playwright.sync_api import Page, expect

from test_styles_page_e2e import change_description, confirm_dialog, open_styles


def test_a_preset_from_a_newer_lbd_can_be_previewed_and_saved(cfg, viewer, new_page):
    """F-700: the page edits what it knows, the preview draws it, Save keeps the rest."""
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "newer.lbd.json"
    path.write_text(json.dumps({"lbd_style": 5, "rcparams": {"font.size": 9, "future.knob": 3},
                                "future_section": {"a": 1}}), encoding="utf-8")
    page = new_page()
    open_styles(page, "newer")
    kept = page.locator(".kept-settings")
    expect(kept).to_contain_text("Kept from a newer LBD")
    expect(kept).to_contain_text("future.knob")
    expect(page.locator(".styles-preview img")).to_be_visible()
    expect(page.locator(".styles-preview .error-box")).to_have_count(0)
    page.get_by_label("Description", exact=True).fill("changed here")
    page.get_by_label("Description", exact=True).press("Enter")   # applies (plan 29 item 9a)
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".toast").filter(has_text='Saved style "newer"')).to_be_visible()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["description"] == "changed here"
    assert on_disk["rcparams"]["future.knob"] == 3 and on_disk["future_section"] == {"a": 1}
    assert on_disk["rcparams"]["font.size"] == 9


def test_renaming_the_default_preset_keeps_it_the_default(cfg, viewer, new_page):
    """F-703: the badge stayed with nothing; `default` became the default style."""
    cfg.save_preset("paper", {"rcparams": {"font.size": 9}})
    cfg.set_default_style("paper")
    page = new_page()
    open_styles(page, "paper")
    page.get_by_role("button", name="Rename…").click()
    dialog = confirm_dialog(page)
    dialog.get_by_role("textbox").fill("paper2")
    dialog.get_by_role("button", name="OK").click()
    expect(page.locator(".style-editor h2")).to_contain_text("paper2")
    item = page.locator(".style-list li", has_text="paper2")
    expect(item.locator(".badge.accent")).to_have_text("default")
    assert cfg.settings()["default_style"] == "paper2"
    assert cfg.store.renamed_from("paper2") == ["paper"]


def test_new_after_the_unsaved_question_asks_for_the_name(cfg, viewer, new_page):
    """F-704: + New → Unsaved changes → Save (or Discard): the name question follows."""
    cfg.save_preset("paper", {})
    page = new_page()
    open_styles(page, "paper")
    for answer in ("Save", "Discard"):
        change_description(page, f"before {answer}")   # Save enabled: the change is seen as unsaved
        page.get_by_role("button", name="+ New").first.click()
        expect(confirm_dialog(page)).to_contain_text("Unsaved changes")
        confirm_dialog(page).get_by_role("button", name=answer).click()
        expect(confirm_dialog(page)).to_contain_text("New style")
        confirm_dialog(page).get_by_role("textbox").fill(f"made after {answer.lower()}")
        confirm_dialog(page).get_by_role("button", name="OK").click()
        expect(page.locator(".style-editor h2")).to_contain_text(f"made after {answer.lower()}")
        open_styles(page, "paper")
    assert cfg.preset("paper")["description"] == "before Save"
    assert {"made after save", "made after discard"} <= set(cfg.style_names())


@pytest.mark.parametrize("group,sample", [("lbd.matrix", "Matrix"), ("lbd.bars", "Bars"), ("lbd.bars3d", "3D bars")])
def test_a_plot_types_settings_open_its_sample(cfg, viewer, new_page, group, sample):
    """F-706, then plan 32 item 4: Bars, 3D bars and Matrix had no sample figure (opening their
    settings said so); now every plot type of the Figure page has one, and opening its settings
    shows it."""
    page = new_page()
    open_styles(page)
    page.locator(".styles-form details[data-group='lbd'] > summary").click()     # LBD's own choices
    page.locator(f".styles-form details[data-group='{group}']").first.evaluate("d => { d.open = true; }")
    expect(page.locator(".preview-picks").get_by_role("button", name=sample, exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".styles-preview .sticky-picture img")).to_be_visible()
    expect(page.locator(".no-sample")).to_have_count(0)


def test_a_new_preset_made_meanwhile_in_another_tab_is_not_replaced(cfg, viewer, new_page):
    """F-708: the name question checks this page's list; another tab made that name since."""
    page = new_page()
    open_styles(page)
    cfg.save_preset("other", {"rcparams": {"font.size": 11}})      # made elsewhere after the list was read
    page.get_by_role("button", name="+ New").first.click()
    confirm_dialog(page).get_by_role("textbox").fill("other")
    confirm_dialog(page).get_by_role("button", name="OK").click()
    expect(page.locator(".toast.error")).to_contain_text("already exists")
    assert cfg.preset("other")["rcparams"]["font.size"] == 11


def test_a_fixed_scale_takes_decimals_and_minus_typed_key_by_key(cfg, viewer, new_page):
    """F-702: 2 . 5 typed one key at a time is 2.5 (it was 25), and - doesn't store the text "-"."""
    cfg.save_preset("paper", {})
    page = new_page()
    open_styles(page, "paper")
    page.get_by_role("searchbox", name="Find a setting").fill("quantities")
    page.get_by_role("button", name="+ Fixed scale").click()
    vmin = page.get_by_role("textbox", name="quantity1 vmin")
    vmin.click()
    vmin.press_sequentially("-0.5")
    expect(vmin).to_have_value("-0.5")
    vmin.press("Enter")
    vmax = page.get_by_role("textbox", name="quantity1 vmax")
    vmax.click()
    vmax.press_sequentially("2.5")
    expect(vmax).to_have_value("2.5")
    vmax.press("Tab")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".toast").filter(has_text='Saved style "paper"')).to_be_visible()
    q = cfg.preset("paper")["quantities"]["quantity1"]
    assert (q["vmin"], q["vmax"]) == (-0.5, 2.5)
    # a half-typed number is marked, never stored
    vmin.fill("-")
    expect(vmin).to_have_attribute("aria-invalid", "true")
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
