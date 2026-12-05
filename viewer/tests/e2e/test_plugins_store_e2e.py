"""Plan 30d step 2a: the page's plugin store. Every part a plugin adds is drawn by LBD from the
server's manifests, and follows the plugins in every browser tab without a reload: turning LBD's
test plugin (tests/plugins/lbd-demo, loaded as with `--plugin-dev`) off in one tab removes its
parts from another at once (off means gone), and turning it on brings them back."""

import re

from pageui import open_settings, row
from playwright.sync_api import Page, expect


def status_item(page: Page):
    return page.locator(".status-bar .plugin-status")


def left_view_button(page: Page):
    return page.get_by_role("navigation", name="Left side bar views").get_by_role("button", name="Demo runs")


def demo_card(page: Page):
    return open_settings(page, "Plugins").get_by_role("group", name="LBD Demo")


def test_turning_the_demo_off_and_on_in_one_tab_shows_in_another(demo_viewer, new_page):
    one = new_page("Explore")
    other = new_page("Explore")
    expect(status_item(other)).to_have_text("Demo: 0 starred")
    left_view_button(other).click()                                   # its view, drawn from its answer
    view = other.get_by_role("complementary", name="Demo runs")
    expect(view).to_contain_text("Left view: group A")
    expect(view).to_contain_text("LBD Demo")

    card = demo_card(one)
    expect(card).to_contain_text("(development)")
    expect(card).to_contain_text("The left bar (Explore, Library, Demo page): “Demo runs”")       # what it adds, from its manifest
    card.get_by_role("switch", name="On", exact=True).click()
    expect(status_item(other)).to_have_count(0)                       # off means gone, in every tab
    expect(view).to_have_count(0)
    expect(left_view_button(other)).to_have_count(0)

    card.get_by_role("switch", name="On", exact=True).click()
    expect(status_item(other)).to_have_text("Demo: 0 starred")
    expect(left_view_button(other)).to_be_visible()


def test_its_command_runs_from_tools_and_its_tab_shows_in_explore(demo_viewer, new_page):
    page = new_page("Explore")
    page.get_by_role("button", name="App menu").click()
    menu = page.get_by_role("menu", name="App menu")
    menu.get_by_role("menuitem", name="LBD Demo").click()            # ☰ → Tools → LBD Demo
    menu.get_by_role("menuitem", name="Say hello").click()
    expect(page.get_by_text("LBD Demo: command ran")).to_be_visible()

    row(page, "a.lbd").dblclick()                                     # the Inspector's tab, after LBD's
    tabs = page.locator(".explore-inspector").get_by_role("tab")
    expect(tabs.last).to_have_text("Demo")
    tabs.last.click()
    expect(page.locator(".plugin-facts")).to_contain_text("Panel tab")


def test_the_right_bar_shows_only_for_its_page(demo_viewer, new_page):
    page = new_page("Figure")
    bar = page.get_by_role("navigation", name="Right side bar views")
    expect(bar.get_by_role("button", name="Demo results")).to_have_attribute("title", "Demo results (LBD Demo)")
    page.get_by_role("tab", name="Explore", exact=True).click()       # the demo's right view is on Figure only
    expect(bar).to_have_count(0)


def test_without_plugins_no_plugin_part_shows(viewer, new_page):
    page = new_page("Explore")
    expect(page.get_by_role("navigation", name="Right side bar views")).to_have_count(0)
    expect(page.locator(".status-bar .plugin-status")).to_have_count(0)
    page.get_by_role("button", name="App menu").click()
    expect(page.get_by_role("menu", name="App menu").get_by_role("menuitem", name=re.compile("No plugin adds tools"))).to_be_disabled()
    page.keyboard.press("Escape")
    expect(open_settings(page, "Plugins")).to_contain_text("No plugin is added.")
