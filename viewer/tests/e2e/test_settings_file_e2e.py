"""Settings → General → For another computer (plan 39 step 8): saved to a file, taken from one after seeing what changes; and where each
folder is kept, asked in the Library and changed in Settings → Library (step 7)."""

import json
import re

from pageui import open_settings
from playwright.sync_api import expect


def test_settings_go_to_a_file_and_come_from_one(viewer, cfg, new_page, tmp_path):
    cfg.save_preset("mine", {"rcparams": {"lines.linewidth": 3.0}})
    page = new_page("Library")
    dialog = open_settings(page, "General")
    with page.expect_download() as got:
        dialog.get_by_role("button", name="Save to a file…").click()
    path = tmp_path / got.value.suggested_filename
    got.value.save_as(path)
    assert path.name.startswith("LBD settings ") and path.name.endswith(".lbd-settings.json")
    given = json.loads(path.read_text(encoding="utf-8"))
    given["settings"]["theme"] = "dark"
    path.write_text(json.dumps(given), encoding="utf-8")
    cfg.save_preset("mine", {"rcparams": {"lines.linewidth": 5.0}})                 # another one of that name, here
    box = dialog.get_by_label("A file with LBD's settings")
    box.set_input_files(path)
    ask = page.locator("dialog.confirm-dialog")
    expect(ask).to_contain_text("1 setting changes here")
    expect(ask).to_contain_text("Theme: light → dark")
    expect(ask).to_contain_text("mine 2 (another “mine” is here already; both are kept)")
    ask.get_by_role("button", name="Take them").click()
    expect(ask).to_be_hidden()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert cfg.settings()["theme"] == "dark" and {"mine", "mine 2"} <= set(cfg.style_names())
    box.set_input_files(path)
    expect(page.get_by_text("is here already")).to_be_visible()                     # nothing left to take: said
    other = tmp_path / "other.json"
    other.write_text("{}")
    box.set_input_files(other)
    expect(page.get_by_text("isn't a file with LBD's settings")).to_be_visible()


def test_a_folder_is_added_with_where_it_is_kept_and_this_can_be_changed(viewer, cfg, new_page, tmp_path):
    (tmp_path / "more").mkdir()
    root = str((tmp_path / "more").resolve())
    page = new_page("Library")
    page.get_by_role("button", name="Add folder").first.click()
    page.get_by_label("A folder's path").fill(root)
    page.keyboard.press("Enter")
    add = page.get_by_role("button", name="Add this folder")
    expect(add).to_be_disabled()
    page.get_by_role("radio", name=re.compile("^Online only")).check()
    add.click()
    expect(page.get_by_role("treeitem").filter(has_text="more").first).to_be_visible()
    assert cfg.folder_kinds()[root] == "online"
    dialog = open_settings(page, "Library")
    row = dialog.locator(".folder-kinds li", has_text="more")
    row.get_by_role("button", name="Online only").click()
    ask = page.locator("dialog.confirm-dialog")
    expect(ask.get_by_role("radio", name=re.compile("^Online only"))).to_be_checked()
    ask.get_by_role("radio", name=re.compile("^Synced")).check()
    ask.get_by_role("button", name="Change").click()
    expect(row.get_by_role("button", name="Synced with other computers")).to_be_visible()
    assert cfg.folder_kinds()[root] == "synced"
