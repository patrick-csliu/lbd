"""Plan 30d step 2b: the ☰ app menu. File's entries open LBD's own tools (the Library's Add folder
and Check folders now, the Files view to open a file, Rebuild the Library's question); Plugins
manages them; Tools has one submenu per plugin, whose commands run and answer named by the plugin.
Without plugins, Tools says none adds tools (test_plugins_store_e2e.py)."""

import re

from pageui import toast
from playwright.sync_api import Page, expect


def app_menu(page: Page):
    page.get_by_role("button", name="App menu").click()
    return page.get_by_role("menu", name="App menu")


def test_file_entries_open_their_tools(viewer, new_page):
    page = new_page("Explore")
    app_menu(page).get_by_role("menuitem", name="Add a folder…").click()
    expect(page.get_by_role("tab", name="Library", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.get_by_label("Folder path")).to_be_focused()           # the Library's Add folder form

    app_menu(page).get_by_role("menuitem", name="Check folders now").click()
    expect(page.get_by_role("status", name="Check folders now")).to_contain_text(re.compile(r"Nothing new|new file"))

    page.get_by_role("tab", name="Figure", exact=True).click()
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()  # the Files view, on the page shown
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.locator(".sidebar").first).to_be_visible()

    app_menu(page).get_by_role("menuitem", name="Rebuild the Library…").click()
    question = page.locator("dialog.confirm-dialog")
    expect(question).to_contain_text("What is lost")
    question.get_by_role("button", name="Cancel").click()
    expect(question).to_have_count(0)


def test_open_a_file_from_the_library_goes_to_explore(viewer, new_page):
    page = new_page("Library")
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.locator(".sidebar").first).to_be_visible()


def test_plugins_and_tools(demo_viewer, new_page):
    page = new_page("Explore")
    menu = app_menu(page)
    plugins = menu.get_by_role("group", name="Plugins")
    expect(plugins.get_by_role("menuitemcheckbox", name=re.compile("LBD Demo"))).to_have_attribute("aria-checked", "true")
    menu.get_by_role("menuitem", name="LBD Demo").click()              # Tools ▸ LBD Demo
    menu.get_by_role("menuitem", name="Fit every selected file…").click()
    expect(toast(page, "LBD Demo: command “Fit every selected file” ran")).to_be_visible()

    app_menu(page).get_by_role("menuitem", name="Manage plugins…").click()
    expect(page.get_by_role("dialog", name="Settings").get_by_role("group", name="LBD Demo")).to_be_visible()
    page.keyboard.press("Escape")

    plugins = app_menu(page).get_by_role("group", name="Plugins")
    plugins.get_by_role("menuitemcheckbox", name=re.compile("LBD Demo")).click()   # off: its tools go
    expect(page.locator(".status-bar .plugin-status")).to_have_count(0)
    tools = app_menu(page).get_by_role("group", name="Tools")
    expect(tools.get_by_role("menuitem", name="LBD Demo")).to_have_count(0)
