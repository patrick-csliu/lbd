"""Plan 30d step 2d: the Library's and the file panel's places for plugins, with LBD's test plugin
(tests/plugins/lbd-demo, loaded as with `--plugin-dev`). Files reach a plugin only through the
parameter its manifest declares (`x-lbd-kind = "file"` / `"files"`): a file action on a
right-clicked or selected file gets that file's path, an action on several selected files gets
every path; any other parameter is asked in a form first. A Library section sits after Needs
attention and starts folded; a panel tab shows on the pages the manifest names. Off means gone."""

import re

import httpx
from pageui import open_settings, row, toast
from playwright.sync_api import Page, expect
from test_library_e2e import every_file, lib_row, shows

DEMO = "LBD Demo"
CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def section(page: Page):
    return page.get_by_role("group", name="Demo groups")


def search_box(page: Page):
    return page.get_by_label("Search the files")


def detail(page: Page):
    return page.locator(".library-detail")


def context_menu(page: Page):
    return page.locator(".context-menu")


def form(page: Page):
    return page.get_by_role("dialog", name=f"{DEMO}: Fit this file…")


def turn(viewer, on: bool):
    r = httpx.post(f"http://127.0.0.1:{viewer.port}/api/plugins/lbd-demo/{'on' if on else 'off'}", headers={"X-LBD-Token": viewer.state.token}, timeout=15)
    r.raise_for_status()


def test_the_library_section_comes_after_needs_attention_folded_and_its_rows_search(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    labels = page.locator(".library-labels")
    expect(labels.locator(":scope > .library-label-tree").last).to_have_attribute("aria-label", "Demo groups")  # the last fold
    head = section(page).get_by_role("button", name="Demo groups")
    expect(head).to_have_attribute("aria-expanded", "false")             # out of the way: folded
    expect(section(page).get_by_role("tree")).to_have_count(0)            # and not asked yet
    head.click()
    tree = section(page).get_by_role("tree", name="Demo groups")
    expect(tree).to_contain_text("Library section: fitted", timeout=CALL_MS)           # the plugin's answer, drawn by LBD
    expect(tree.get_by_role("treeitem").first.locator(".count")).to_have_text("59")
    tree.get_by_role("button", name="Library section: fitted").click()  # a row with a search: into the search
    expect(search_box(page)).to_have_value("tag:fitted")
    expect(tree.get_by_role("treeitem").first).to_have_attribute("aria-selected", "true")
    tree.get_by_role("button", name="Library section: fitted").click()  # again: out of it
    expect(search_box(page)).to_have_value("")
    tree.get_by_role("button", name="Not fitted yet").click()          # a search "without" works the same
    expect(search_box(page)).to_have_value("-tag:fitted")
    expect(tree.get_by_role("treeitem").nth(1)).to_have_attribute("aria-selected", "true")
    tree.get_by_role("button", name="Not fitted yet").click()
    expect(search_box(page)).to_have_value("")
    expect(tree.get_by_role("button", name="Fit failed")).to_have_count(0)  # a row without a search is text

    page.reload()                                                         # the fold is remembered
    expect(section(page).get_by_role("button", name="Demo groups")).to_have_attribute("aria-expanded", "true")
    expect(section(page).get_by_role("tree")).to_contain_text("Not fitted yet")

    turn(demo_viewer, False)                                              # off means gone
    expect(section(page)).to_have_count(0)


def test_a_file_action_gets_the_right_clicked_file_and_asks_its_other_parameters(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "b.lbd").click(button="right")                         # the Library's right-click
    entry = context_menu(page).get_by_role("menuitem", name="Fit this file…")
    expect(entry).to_have_attribute("title", DEMO)                       # after LBD's own; named by its plugin
    entry.click()
    expect(form(page)).to_be_visible()                                   # its other parameter: a form
    form(page).get_by_role("button", name="Cancel").click()              # Cancel: nothing runs
    expect(form(page)).to_have_count(0)
    expect(toast(page, "file action ran")).to_have_count(0)

    lib_row(page, "b.lbd").click(button="right")
    context_menu(page).get_by_role("menuitem", name="Fit this file…").click()
    form(page).get_by_role("button", name="Run").click()
    expect(toast(page, "LBD Demo: file action ran on b.lbd (peak)")).to_be_visible(timeout=CALL_MS)

    page.get_by_role("tab", name="Explore", exact=True).click()           # the Files view's right-click
    row(page, "c.lbd").click(button="right")
    context_menu(page).get_by_role("menuitem", name="Fit this file…").click()
    form(page).get_by_label("Model").select_option("line")
    form(page).get_by_role("button", name="Run").click()
    expect(toast(page, "LBD Demo: file action ran on c.lbd (line)")).to_be_visible(timeout=CALL_MS)


def test_the_selected_files_actions_box_and_several_files(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    box = detail(page).get_by_role("group", name=DEMO)                   # the selected file's actions box
    box.get_by_role("button", name="Fit this file…").click()
    form(page).get_by_role("button", name="Run").click()
    expect(toast(page, "LBD Demo: file action ran on a.lbd (peak)")).to_be_visible(timeout=CALL_MS)
    expect(box.get_by_role("button", name="Count the selected files")).to_have_count(0)  # one file: its file actions

    lib_row(page, "b.lbd").click(modifiers=["ControlOrMeta"])
    lib_row(page, "c.lbd").click(modifiers=["ControlOrMeta"])
    expect(detail(page).locator("h1")).to_have_text("3 files selected")
    box = detail(page).get_by_role("group", name=DEMO)                   # several: the actions on them
    expect(box.get_by_role("button", name="Fit this file…")).to_have_count(0)
    box.get_by_role("button", name="Count the selected files").click()
    expect(toast(page, "LBD Demo: 3 files")).to_be_visible(timeout=CALL_MS)
    expect(toast(page, "LBD Demo: 3 files")).to_have_count(0)            # (gone, so the next one is told apart)

    lib_row(page, "b.lbd").click(button="right")                         # the selection's right-click
    context_menu(page).get_by_role("menuitem", name="Count the selected files").click()
    expect(toast(page, "LBD Demo: 3 files")).to_be_visible(timeout=CALL_MS)
    expect(toast(page, "LBD Demo: 3 files")).to_have_count(0)

    page.get_by_role("button", name="App menu").click()                  # ☰ → Tools: the Library's selection
    menu = page.get_by_role("menu", name="App menu")
    menu.get_by_role("menuitem", name=DEMO).click()
    menu.get_by_role("menuitem", name="Count the selected files").click()
    expect(toast(page, "LBD Demo: 3 files")).to_be_visible(timeout=CALL_MS)


def test_an_action_on_selected_files_with_none_selected_says_so(demo_viewer, new_page):
    page = new_page("Explore")
    page.get_by_role("button", name="App menu").click()
    menu = page.get_by_role("menu", name="App menu")
    menu.get_by_role("menuitem", name=DEMO).click()
    menu.get_by_role("menuitem", name="Count the selected files").click()
    expect(toast(page, "works on the selected files: select them in the Library first")).to_be_visible(timeout=CALL_MS)


def test_the_panel_tab_is_about_the_open_file_on_explore_and_figure(demo_viewer, new_page):
    page = new_page("Explore")
    row(page, "a.lbd").dblclick()
    tabs = page.locator(".explore-inspector").get_by_role("tab")
    expect(tabs.last).to_have_text("Demo")                               # after LBD's tabs
    tabs.last.click()
    facts = page.locator(".explore-inspector .plugin-facts")
    expect(facts).to_contain_text("a.lbd", timeout=CALL_MS)                             # the open file, given by LBD

    page.get_by_role("tab", name="Figure", exact=True).click()
    row(page, "b.lbd").dblclick()
    panel = page.locator(".figure-inspector")
    panel.get_by_role("button", name=re.compile("^Show the inspector")).click()
    panel.get_by_role("tab", name="Demo").click()
    expect(panel.locator(".plugin-facts")).to_contain_text("b.lbd")

    turn(demo_viewer, False)                                              # off means gone, on both pages
    expect(panel.get_by_role("tab", name="Demo")).to_have_count(0)
    expect(panel.get_by_role("tab", name="About")).to_have_attribute("aria-selected", "true")
    page.get_by_role("tab", name="Explore", exact=True).click()
    expect(page.locator(".explore-inspector").get_by_role("tab", name="Demo")).to_have_count(0)


def test_without_plugins_the_library_and_panels_have_no_plugin_part(viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer))
    expect(page.locator(".library-plugin-section")).to_have_count(0)
    lib_row(page, "a.lbd").click()
    lib_row(page, "b.lbd").click(modifiers=["ControlOrMeta"])
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    expect(detail(page).locator(".plugin-box")).to_have_count(0)
    lib_row(page, "b.lbd").click(button="right")
    expect(context_menu(page).get_by_role("menuitem", name="Count the selected files")).to_have_count(0)
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Explore", exact=True).click()
    row(page, "a.lbd").dblclick()
    expect(page.locator(".explore-inspector").get_by_role("tab")).to_have_count(5)
    expect(open_settings(page, "Plugins")).to_contain_text("No plugin is added.")
