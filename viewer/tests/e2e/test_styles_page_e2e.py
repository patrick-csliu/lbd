"""The Styles page in a real browser (plan 20.21, bugs 1-3): unsaved changes are never lost
silently (switching preset, + New, leaving the page ask first), and a preset saved or deleted in
another tab is seen here without replacing unsaved changes; a save from an outdated copy asks
before overwriting."""

import re

from playwright.sync_api import Page, expect


def open_styles(page: Page, preset: str = "default", shown: str | None = None) -> None:
    """The Styles page with `preset` shown, once its settings have arrived (typing earlier would be
    replaced by them). `shown`: what its list entry starts with, when not the name (a plugin's
    preset shows its title, plan 35 §16)."""
    def loaded(r):
        return r.request.method == "GET" and r.url.split("?")[0].endswith(f"/api/styles/{preset}")

    with page.expect_response(loaded):
        page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
        if preset != "default":
            page.locator(".style-list").get_by_role("button", name=re.compile(rf"^{re.escape(shown or preset)}")).click()
    expect(page.locator(".style-editor h2")).to_contain_text(preset)


def change_description(page: Page, text: str) -> None:
    page.get_by_label("Description", exact=True).fill(text)
    page.get_by_label("Description", exact=True).press("Enter")   # applies (plan 29 item 9a)
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_enabled()


def confirm_dialog(page: Page):
    return page.locator("dialog.confirm-dialog")


def test_unsaved_changes_ask_before_another_preset_or_page(cfg, viewer, new_page):
    cfg.save_preset("paper", {"rcparams": {"font.size": 9}})
    page = new_page()
    open_styles(page)
    change_description(page, "my change")
    # another preset: asks; Cancel keeps the change here
    page.locator(".style-list").get_by_role("button", name=re.compile("^paper")).click()
    expect(confirm_dialog(page)).to_contain_text("Unsaved changes")
    confirm_dialog(page).get_by_role("button", name="Cancel").click()
    expect(page.get_by_label("Description", exact=True)).to_have_value("my change")
    # another page: asks too; Discard goes on and drops the change
    page.get_by_role("tab", name="Library", exact=True).click()
    expect(confirm_dialog(page)).to_contain_text("Unsaved changes")
    confirm_dialog(page).get_by_role("button", name="Discard").click()
    expect(page.locator(".styles-page")).to_have_count(0)
    open_styles(page)
    expect(page.get_by_label("Description", exact=True)).not_to_have_value("my change")


def test_save_from_the_question_saves_then_goes_on(cfg, viewer, new_page):
    cfg.save_preset("paper", {"rcparams": {"font.size": 9}})
    page = new_page()
    open_styles(page, "paper")
    change_description(page, "kept")
    page.locator(".style-list").get_by_role("button", name=re.compile("^default")).click()
    confirm_dialog(page).get_by_role("button", name="Save").click()
    expect(page.locator(".style-editor h2")).to_contain_text("default")
    assert cfg.preset("paper")["description"] == "kept"


def test_a_save_in_another_tab_is_seen_and_never_overwritten_silently(cfg, viewer, new_page):
    cfg.save_preset("paper", {"rcparams": {"font.size": 9}})
    a, b = new_page(), new_page()
    open_styles(a, "paper")
    open_styles(b, "paper")
    # b has no unsaved changes: a's save simply shows up there
    change_description(a, "from a")
    a.get_by_role("button", name="Save", exact=True).click()
    expect(b.get_by_label("Description", exact=True)).to_have_value("from a")
    # b changes something, then a saves again: b says so and keeps its change
    change_description(b, "from b")
    change_description(a, "from a, again")
    a.get_by_role("button", name="Save", exact=True).click()
    expect(b.locator(".styles-notice")).to_contain_text("changed in another tab")
    expect(b.get_by_label("Description", exact=True)).to_have_value("from b")
    # Keep mine, then Save: the outdated copy asks before overwriting
    b.locator(".styles-notice").get_by_role("button", name="Keep mine").click()
    b.get_by_role("button", name="Save", exact=True).click()
    expect(confirm_dialog(b)).to_contain_text("changed elsewhere")
    confirm_dialog(b).get_by_role("button", name="Overwrite").click()
    expect(b.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("paper")["description"] == "from b"


def test_import_takes_an_mplstyle_file_and_says_the_lines_it_left_out(cfg, viewer, new_page, tmp_path):
    """Import… also takes matplotlib's .mplstyle (plan 28a fix X1): its usable settings become the
    preset's rcparams; each line that can't be used is said in words, naming its setting, once."""
    f = tmp_path / "thesis.mplstyle"
    f.write_text("font.size: 11\naxes.grid: True\ntext.usetex: True\nnot.a.setting: 3\n", encoding="utf-8")
    page = new_page()
    open_styles(page)
    page.locator("input[type=file]").set_input_files(str(f))
    dialog = confirm_dialog(page)
    expect(dialog.get_by_role("textbox")).to_have_value("thesis")
    dialog.get_by_role("button", name="OK").click()
    expect(page.locator(".toast").filter(has_text='Imported "thesis"')).to_be_visible()
    expect(page.locator(".style-editor h2")).to_contain_text("thesis")
    usetex = page.locator(".toast").filter(has_text="text.usetex")
    expect(usetex).to_have_count(1)
    expect(usetex).to_contain_text("line 3")
    expect(page.locator(".toast").filter(has_text="not.a.setting")).to_have_count(1)
    assert cfg.preset("thesis")["rcparams"] == {"font.size": 11.0, "axes.grid": True}
