"""Plan 35 §4: the Settings side list in groups, as Obsidian's. **LBD** (its sections, each with an
icon), then **Plugins**: one entry per plugin found, on or off, each opening that plugin's own
page (its information, on/off, Check, Report…, then its settings and automations). Settings →
Plugins shows a card per plugin, information only, with Save as file…, Remove… and links to its
page and to the keys its functions can have. Settings' search finds a plugin and its settings;
☰ → Tools → <plugin> → "<plugin> settings…" and the crash question open its page. Without
plugins the Plugins group isn't shown. Plus plan 30 leftover #17: a file field's Choose…."""

import re
import sys
from pathlib import Path

from pageui import app_menu, open_settings, plugin_page, toast
from playwright.sync_api import Page, expect

from lbd_viewer import server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plugin_helpers import commands, make_plugin  # noqa: E402

LBD_SECTIONS = ["General", "Display", "Library", "Files sidebar", "Explore", "Memory", "Measurements", "Plugins", "About"]


def settings(page: Page):
    return page.get_by_role("dialog", name="Settings")


def test_the_side_list_in_groups_and_without_plugins_no_plugins_group(viewer, new_page):
    page = new_page("Explore")
    dialog = open_settings(page, "General")
    lbd = dialog.get_by_role("tablist", name="LBD")
    expect(lbd.get_by_role("tab")).to_have_text([re.compile(rf"^.{re.escape(t)}●?$") for t in LBD_SECTIONS])   # LBD's own, Plugins before About
    expect(lbd.locator(".settings-icon")).to_have_count(len(LBD_SECTIONS))   # an icon each
    expect(dialog.locator(".settings-list-title")).to_have_text(["LBD"])     # no Plugins group without plugins
    expect(dialog.get_by_role("tablist", name="Plugins")).to_have_count(0)


def test_a_plugin_has_its_own_page_off_too_and_its_settings_are_set_while_off(demo_viewer, new_page):
    page = new_page("Explore")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()    # the plugins were read
    dialog = open_settings(page, "General")
    expect(dialog.locator(".settings-list-title")).to_have_text(["LBD", "Plugins"])
    entry = dialog.get_by_role("tablist", name="Plugins").get_by_role("tab", name="LBD Demo", exact=True)
    expect(entry.locator(".settings-icon")).to_have_text("L")            # no icon in its manifest: its first letter
    own = plugin_page(page, "LBD Demo")
    expect(dialog.get_by_role("tabpanel")).to_have_attribute("aria-label", "LBD Demo")
    # its information and LBD's buttons; Remove and Save as file only on its card
    expect(own).to_contain_text("What it adds")
    for name in ("Check", "Report…"):
        expect(own.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(own.get_by_role("button", name="Remove…")).to_have_count(0)
    expect(own.get_by_role("button", name="Save as file…")).to_have_count(0)
    own.get_by_role("button", name="Check", exact=True).click()
    expect(own).to_contain_text("Checked: LBD Demo 0.1.0 can be used by this LBD")
    # then its settings and its automations
    expect(own.get_by_role("heading", name="Its settings")).to_be_visible()
    expect(own.get_by_role("group", name="Demo note of each new file")).to_be_visible()

    own.get_by_role("switch", name="On").click()                         # off: still listed, its settings still set
    expect(own.get_by_role("switch", name="On")).not_to_be_checked()
    expect(entry).to_be_visible()
    expect(entry.locator(".settings-icon")).to_have_text("L")
    expect(own.get_by_role("group", name="Demo note of each new file")).to_have_count(0)   # off means gone
    digits = own.get_by_label("Digits shown in results")
    digits.fill("7")
    digits.press("Enter")
    expect(own.locator(".src-chip.changed")).to_be_visible()
    assert demo_viewer.state.plugins.get_settings("lbd-demo")["values"]["decimals"] == 7   # saved (the chip shows the answer)


def test_a_plugins_own_icon_shows_in_the_list_on_and_off(demo_viewer, new_page):
    """The manifest's `icon` (a file of its package) is shown for a plugin that is off too: no code of
    the plugin runs to read it."""
    found = demo_viewer.state.plugins.get("lbd-demo")
    object.__setattr__(found.manifest, "icon", "ui/runs.svg")
    try:
        page = new_page("Explore")
        expect(page.locator(".status-bar .plugin-status").first).to_be_visible()
        dialog = open_settings(page, "General")
        entry = dialog.get_by_role("tablist", name="Plugins").get_by_role("tab", name="LBD Demo", exact=True)
        expect(entry.locator(".settings-icon img")).to_be_visible()
        plugin_page(page, "LBD Demo").get_by_role("switch", name="On").click()
        expect(plugin_page(page, "LBD Demo").get_by_role("switch", name="On")).not_to_be_checked()
        page.reload()
        dialog = open_settings(page, "General")
        entry = dialog.get_by_role("tablist", name="Plugins").get_by_role("tab", name="LBD Demo", exact=True)
        expect(entry.locator(".settings-icon img")).to_be_visible()                # off: still its icon
    finally:
        object.__setattr__(found.manifest, "icon", None)


def test_the_card_is_information_with_links_to_its_page_and_its_keys(demo_viewer, new_page):
    page = new_page("Library")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()
    card = open_settings(page, "Plugins").get_by_role("group", name="LBD Demo")
    expect(card).to_contain_text("What it adds")
    expect(card.get_by_text("Its settings", exact=True)).to_have_count(0)         # the settings: on its page
    expect(card.get_by_role("button", name="Turn on for a folder…")).to_have_count(0)
    expect(card.get_by_label("Digits shown in results")).to_have_count(0)
    for name in ("Check", "Report…", "Save as file…", "Remove…"):
        expect(card.get_by_role("button", name=name, exact=True)).to_be_visible()
    save = card.get_by_role("button", name="Save as file…")
    expect(save).to_be_disabled()                                        # --plugin-dev: from its project folder
    expect(save).to_have_attribute("title", "Used from its project folder (development): make its file there (uv build makes its wheel)")

    card.get_by_role("button", name="1 function can have a key").click()    # its file action allows a key
    keys = page.get_by_role("dialog", name="Keyboard shortcuts")
    expect(keys).to_be_visible()
    expect(keys.get_by_role("button", name="Set key… for Fit this file…").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(keys).to_have_count(0)

    card.get_by_role("button", name="Settings…").click()
    expect(settings(page).get_by_role("tabpanel", name="LBD Demo").get_by_label("Digits shown in results")).to_be_visible()
    expect(settings(page).get_by_role("tablist", name="Plugins").get_by_role("tab", name="LBD Demo")).to_have_attribute("aria-selected", "true")


def test_a_plugin_without_settings_has_settings_on_its_card_too(viewer, new_page, tmp_path):
    """Every plugin has its own page (its information and buttons), so every card links to it."""
    project = make_plugin(tmp_path / "projects", "lbd-plain", "def hello(ctx=None):\n    return 'hello'\n", commands("hello"), name="Plain")
    viewer.state.plugins.use_options(dev_folders=[project])
    page = new_page("Explore")
    card = open_settings(page, "Plugins").get_by_role("group", name="Plain")
    card.get_by_role("button", name="Settings…").click()
    expect(settings(page).get_by_role("tablist", name="Plugins").get_by_role("tab", name="Plain")).to_have_attribute("aria-selected", "true")
    expect(plugin_page(page, "Plain").get_by_role("heading", name="Its settings")).to_have_count(0)


def test_search_finds_a_plugin_and_its_settings(demo_viewer, new_page):
    page = new_page("Explore")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()
    dialog = open_settings(page, "General")
    find = dialog.get_by_label("Find a setting")
    find.fill("digits")
    found = dialog.get_by_role("list", name="Settings found")
    expect(found).to_contain_text("Digits shown in results · LBD Demo")
    found.get_by_role("button", name="Digits shown in results · LBD Demo").click()
    field = dialog.locator('[data-field="decimals"]')
    expect(field).to_have_class("style-field found")                      # shown and lit up for a moment
    expect(dialog.get_by_role("tabpanel")).to_have_attribute("aria-label", "LBD Demo")
    find.fill("lbd demo")                                               # the plugin itself, by its name
    expect(found.get_by_role("button", name="LBD Demo · LBD Demo")).to_be_visible()


def test_tools_menu_and_the_address_open_its_page(demo_viewer, new_page):
    page = new_page("Explore")
    app_menu(page, "Tools", "LBD Demo").get_by_role("menuitem", name="LBD Demo settings…").click()
    expect(settings(page).get_by_role("tabpanel", name="LBD Demo").get_by_label("Digits shown in results")).to_be_visible()
    page.keyboard.press("Escape")
    page.evaluate("location.hash = '#settings/plugin:lbd-demo'")
    expect(settings(page).get_by_role("tabpanel", name="LBD Demo")).to_be_visible()


def test_a_file_field_has_choose_starting_in_your_folders(viewer, new_page, tmp_path, monkeypatch):
    project = make_plugin(tmp_path / "projects", "lbd-filer", "def hello(ctx=None):\n    return 'hello'\n", commands("hello") + '''
        [settings.reference]
        type = "string"
        x-lbd-kind = "file"
        title = "Reference file"
        default = ""
        ''', name="Filer")
    viewer.state.plugins.use_options(dev_folders=[project])
    chosen = viewer.data / "a.lbd"
    asked = []
    monkeypatch.setattr(server, "native_pick_file_dialog", lambda folder: asked.append(Path(folder)) or str(chosen))
    page = new_page("Explore")
    own = plugin_page(page, "Filer")
    own.get_by_role("button", name="Choose a file for Reference file").click()
    expect(own.get_by_label("Reference file", exact=True)).to_have_value(str(chosen))
    expect(own.locator(".src-chip.changed")).to_be_visible()             # saved as the plugin's setting
    assert [p.resolve() for p in asked] == [viewer.data.resolve()]       # your first folder
    monkeypatch.setattr(server, "native_pick_file_dialog", lambda folder: (_ for _ in ()).throw(
        server.HTTPException(501, "no file dialog on this system; type or paste the file's path")))
    own.get_by_role("button", name="Choose a file for Reference file").click()
    expect(toast(page, "No file was chosen: no file dialog on this system")).to_be_visible()
    expect(own.get_by_label("Reference file", exact=True)).to_have_value(str(chosen))   # kept
