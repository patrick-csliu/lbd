"""A plugin's colour theme in a real browser (plan 30, 3c): Settings → General → Colours offers the
demo's "Demo sunset"; chosen, the page takes its colours at once and after a reload; the plugin
turned off, LBD's own colours come back with a note. Without plugins there is no Colours setting."""

from pageui import open_settings, toast
from playwright.sync_api import Page, expect

ACCENT = "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"


def accent(page: Page) -> str:
    return page.evaluate(ACCENT)


def wait_accent(page: Page, colour: str) -> None:
    """Until the page's --accent is `colour` (the page's CSP allows no string-made function)."""
    for _ in range(100):
        if accent(page) == colour:
            return
        page.wait_for_timeout(100)
    assert accent(page) == colour


def test_without_plugins_there_is_no_colours_setting(new_page):
    page = new_page("Explore")
    general = open_settings(page, "General")
    expect(general.locator("[data-setting=theme]")).to_have_count(1)
    expect(general.locator("[data-setting=plugin_theme]")).to_have_count(0)
    assert accent(page) == "#00649e"                                  # LBD's own Light colours


def test_the_demos_theme_chosen_used_and_turned_off(demo_viewer, new_page):
    page = new_page("Explore")
    general = open_settings(page, "General")
    colours = general.get_by_label("Colours", exact=True)
    colours.select_option(label="Demo sunset (LBD Demo)")
    wait_accent(page, "#c2571a")                    # at once
    page.reload()
    wait_accent(page, "#c2571a")                    # and after a reload

    plugins = open_settings(page, "Plugins")
    plugins.get_by_role("group", name="LBD Demo").get_by_role("switch", name="On").click()
    wait_accent(page, "#00649e")                    # LBD's own again
    note = "The theme 'sunset' of LBD Demo isn't used: the plugin is turned off"
    expect(toast(page, note)).to_be_visible()
    plugins.get_by_role("tab", name="General").click()                 # the dialog is still open
    expect(plugins.locator("[data-setting=plugin_theme]")).to_contain_text(note)
    expect(plugins.get_by_label("Colours", exact=True)).to_have_value("lbd-demo/sunset")   # kept, not available
