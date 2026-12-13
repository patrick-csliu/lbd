"""Plan 30d step 2b: Settings → Plugins. A card per plugin (on/off, what it adds, its settings read
back by the plugin, Check, Report, Remove, its crashes with the crash question asked again), adding
a plugin from its project folder (what it adds is listed before anything is added or run; it is
off when added), and Start without plugins. Plugins loaded as with `lbd-view --plugin-dev`."""

import re
from pathlib import Path

from pageui import app_menu, open_settings, plugin_page, toast
from playwright.sync_api import Page, expect

from lbd_viewer import server

REPO = Path(__file__).resolve().parents[3]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"


def card(page: Page, name: str):
    return open_settings(page, "Plugins").get_by_role("group", name=name)


def test_the_cards_on_off_and_a_setting_read_back_by_the_plugin(demo_viewer, new_page):
    page = new_page("Explore")
    demo = card(page, "LBD Demo")
    expect(demo).to_contain_text("lbd-demo development")                # --plugin-dev: "development"
    adds = demo.get_by_text("☰ → Tools → LBD Demo").first               # what it adds, from its manifest
    expect(adds).to_be_hidden()                                        # folded, so many cards stay a short list
    demo.get_by_text(re.compile(r"^What it adds · \d+ parts · ")).click()
    expect(adds).to_be_visible()
    on = demo.get_by_role("switch", name="On")
    expect(on).to_be_checked()
    on.click()                                                          # it follows the viewer's answer
    expect(on).not_to_be_checked()
    expect(page.locator(".status-bar .plugin-status")).to_have_count(0)  # off means gone
    on.click()
    expect(page.locator(".status-bar .plugin-status").first).to_have_text("Demo: 0 starred")

    own = plugin_page(page, "LBD Demo")                                 # its settings: on its own page (plan 35 §4)
    digits = own.get_by_label("Digits shown in results")
    digits.fill("6")
    digits.press("Enter")
    expect(own.locator(".src-chip.changed")).to_be_visible()                 # set by you, not the default
    page.keyboard.press("Escape")                                       # the Settings dialog closes
    menu = app_menu(page, "Tools", "LBD Demo")                          # ☰ → Tools → LBD Demo
    menu.get_by_role("menuitem", name="Show its settings").click()
    expect(toast(page, "LBD Demo: digits 6, start from cursors")).to_be_visible()


def test_check_report_and_remove(demo_viewer, new_page):
    page = new_page("Explore")
    demo = card(page, "LBD Demo")
    demo.get_by_role("button", name="Check").click()
    expect(demo).to_contain_text(re.compile(r"Checked: LBD Demo 0\.1\.0 can be used by this LBD"))
    demo.get_by_role("button", name="Report…").click()
    report = page.get_by_role("dialog", name="Report about LBD Demo")
    expect(report.get_by_role("textbox")).to_have_value(re.compile(r"About the LBD plugin LBD Demo \(lbd-demo\) 0\.1\.0"))
    expect(report.get_by_role("textbox")).to_have_value(re.compile(r"loaded for development"))   # its log's lines
    page.keyboard.press("Escape")                                       # only the report closes
    expect(report).to_have_count(0)
    expect(page.get_by_role("dialog", name="Settings")).to_be_visible()
    remove = demo.get_by_role("button", name="Remove…")
    expect(remove).to_be_disabled()                                     # given with --plugin-dev
    expect(remove).to_have_attribute("title", re.compile("--plugin-dev"))


def test_its_crashes_and_dont_ask_again_undone(demo_viewer, new_page):
    plugins = demo_viewer.state.plugins
    page = new_page("Explore")
    expect(page.locator(".status-bar .plugin-status").first).to_have_text("Demo: 0 starred")  # the plugins were read
    plugins.state.record_crash("lbd-demo")
    plugins.state.set_muted("lbd-demo", True)                           # as the crash question's answer does
    demo = card(page, "LBD Demo")                                       # opened: read again
    expect(demo).to_contain_text("Stopped working 1 time.")
    expect(demo).to_contain_text("Don't ask again")
    demo.get_by_role("button", name="Ask again").click()
    expect(demo.get_by_role("button", name="Ask again")).to_have_count(0)
    expect(demo).to_contain_text("Stopped working 1 time.")             # still counted
    assert plugins.state.entry("lbd-demo")["muted"] is False


def test_adding_a_plugin_lists_what_it_adds_first_and_it_is_off(viewer, new_page, monkeypatch):
    page = new_page("Explore")
    settings = open_settings(page, "Plugins")
    expect(settings).to_contain_text("No plugin is added.")
    settings.get_by_role("button", name="Add a plugin…").click()
    add = page.get_by_role("dialog", name="Add a plugin")
    expect(add).to_be_visible()
    page.keyboard.press("Escape")                                       # only the Add dialog closes
    expect(add).to_have_count(0)
    expect(settings).to_be_visible()
    settings.get_by_role("button", name="Add a plugin…").click()
    expect(add.get_by_role("button", name="Add", exact=True)).to_be_disabled()
    monkeypatch.setattr(server, "native_folder_dialog", lambda title="": str(HELLO))
    add.get_by_role("button", name="Choose folder…").click()
    hello = add.get_by_role("group", name="Hello")
    expect(hello).to_contain_text("☰ → Tools → Hello")             # read from its manifest
    expect(hello).to_contain_text("Internet: uses it")
    assert viewer.state.plugins.listing()["plugins"] == []             # nothing added (nor run) yet
    add.get_by_role("button", name="Add", exact=True).click()
    expect(add).to_have_count(0)
    expect(toast(page, "Added Hello: off until you turn it on")).to_be_visible()
    hello_card = settings.get_by_role("group", name="Hello")
    expect(hello_card.get_by_role("switch", name="On")).not_to_be_checked()
    expect(hello_card.get_by_role("button", name="Remove…")).to_be_enabled()   # an added folder: forgotten on Remove
    hello_card.get_by_role("button", name="Remove…").click()
    page.locator("dialog.confirm-dialog").get_by_role("button", name="Remove").click()
    expect(settings).to_contain_text("No plugin is added.")
    assert HELLO.is_dir()


def test_a_folder_that_isnt_a_plugin_says_why(viewer, new_page, tmp_path):
    page = new_page("Explore")
    app_menu(page, "Plugins").get_by_role("menuitem", name="Add a plugin…").click()   # ☰ → Plugins → Add a plugin…
    add = page.get_by_role("dialog", name="Add a plugin")
    add.get_by_label("Plugin file or folder").fill(str(tmp_path))
    add.get_by_role("button", name="Read it").click()
    expect(add.get_by_role("alert")).to_contain_text("not a plugin project")
    expect(add.get_by_role("button", name="Add", exact=True)).to_be_disabled()
    add.get_by_role("button", name="Cancel").click()
    expect(add).to_have_count(0)


def test_start_without_plugins(demo_viewer, new_page):
    page = new_page("Explore")
    other = new_page("Explore")
    expect(other.locator(".status-bar .plugin-status").first).to_have_text("Demo: 0 starred")
    app_menu(page, "Plugins").get_by_role("menuitem", name="Start without plugins…").click()
    page.locator("dialog.confirm-dialog").get_by_role("button", name="Start without plugins").click()
    expect(toast(page, "LBD runs without plugins until it is started again")).to_be_visible()
    expect(other.locator(".status-bar .plugin-status")).to_have_count(0)    # gone in every tab
    expect(open_settings(other, "Plugins")).to_contain_text("LBD runs without plugins")
    other.keyboard.press("Escape")
    menu = app_menu(other, "Plugins")
    expect(menu.get_by_role("menuitem", name="LBD runs without plugins until it is started again")).to_be_disabled()
    expect(menu.get_by_role("menuitem", name="LBD Demo")).to_have_count(0)


def test_automations_that_can_t_be_read_are_said_and_turn_on_stays_off(demo_viewer, new_page):
    """Review 30e #9: a failed listing is never "no automation is on" (one may run): the card says
    it couldn't read them, and Turn on stays off."""
    page = new_page("Explore")
    page.route("**/api/plugin-automations", lambda route: route.fulfill(
        status=500, content_type="application/json", body='{"detail": "the settings can\'t be read now"}'))
    demo = plugin_page(page, "LBD Demo")                                # its automations: on its own page (plan 35 §4)
    expect(demo.get_by_role("alert")).to_contain_text("Couldn't read the automations: the settings can't be read now")
    expect(demo.get_by_role("button", name="Turn on for a folder…")).to_be_disabled()
