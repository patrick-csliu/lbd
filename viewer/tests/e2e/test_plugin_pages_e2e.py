"""Plan 30d step 2c: a plugin's own page (plan 30 §3b 3a.8), with LBD's test plugin
(tests/plugins/lbd-demo, `demo_viewer`): its "Demo page" is a work page with Files, listing data
files, images and its own `.demo.txt` files. It is in the top bar after LBD's pages and in ☰ → Tools;
switching to it with no file open opens Files; its tabs follow Figure's rule (a file is open in
one browser tab at a time): a click previews, a double-click keeps, Move takes a tab to another
browser tab, which shows it on the same page. Without plugins the top bar is as before."""

from pageui import app_menu, menu, row, tab
from playwright.sync_api import Page, expect

PAGE = "Demo page"


def page_button(page: Page):
    return page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name=PAGE)


def page_tabs(page: Page):
    return page.get_by_role("tablist", name=f"Files in {PAGE}")


def test_without_plugins_the_top_bar_has_no_plugin_page(viewer, new_page):
    page = new_page("Library")
    expect(page.get_by_role("navigation", name="Settings pages").get_by_role("button")).to_have_count(2)
    expect(page.get_by_role("navigation", name="Plugin pages")).to_have_count(0)
    expect(page.locator(".topbar .pages-sep")).to_have_count(0)                   # no plugin page: no line


SETTINGS_LIKE = """
[[contributions.pages]]
name = "notes_page"
title = "Notes page"
ui = "ui/index.html"
kind = "settings"
"""


def test_a_work_page_after_figure_a_settings_like_page_after_lbds_behind_a_line(demo_viewer, new_page, tmp_path):
    """Plan 35 §3.2: the button follows the page's kind; a thin line between LBD's pages and the
    plugins' in each group; the tooltip says whose page it is; a narrow window folds the plugins'
    pages into ⋯ and never Library, Explore or Figure."""
    import shutil
    from conftest import DEMO_PLUGIN
    copy = tmp_path / "lbd-demo"
    shutil.copytree(DEMO_PLUGIN, copy, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    toml = next(copy.rglob("lbd-plugin.toml"))
    toml.write_text(toml.read_text(encoding="utf-8") + SETTINGS_LIKE, encoding="utf-8")
    demo_viewer.state.plugins.use_options(dev_folders=[copy])
    page = new_page("Library")
    work = page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name=PAGE)
    expect(work).to_have_attribute("title", "A page of LBD Demo")
    settings = page.get_by_role("navigation", name="Settings pages")
    expect(settings.get_by_role("button")).to_have_text(["Styles", "Language modules", "Notes page"])
    expect(settings.get_by_role("button", name="Notes page")).to_have_attribute("title", "A page of LBD Demo")
    expect(page.locator(".topbar .pages-sep")).to_have_count(2)                 # one in each group
    figure = page.get_by_role("tab", name="Figure", exact=True).bounding_box()
    line = page.locator(".topbar .pages-sep").first.bounding_box()
    assert figure["x"] + figure["width"] <= line["x"] <= work.bounding_box()["x"]  # Figure, the line, the work page
    styles_box = settings.get_by_role("button", name="Language modules").bounding_box()
    assert styles_box["x"] < page.locator(".topbar .pages-sep").nth(1).bounding_box()["x"] < settings.get_by_role("button", name="Notes page").bounding_box()["x"]

    page.set_viewport_size({"width": 480, "height": 760})                       # no room: folded into ⋯
    expect(page.get_by_role("navigation", name="Plugin pages")).to_have_count(0)
    for name in ("Library", "Explore", "Figure"):
        expect(page.get_by_role("tab", name=name, exact=True)).to_be_visible()
    page.get_by_role("button", name="More pages").click()
    for name in ("Styles", "Language modules", PAGE, "Notes page"):
        expect(menu(page, name)).to_be_visible()


def test_a_plugin_page_lists_its_kinds_and_opens_files_in_its_tabs(demo_viewer, new_page):
    (demo_viewer.data / "run.demo.txt").write_text("demo", encoding="utf-8")
    page = new_page("Library")
    page_button(page).click()
    expect(page_button(page)).to_have_attribute("aria-current", "page")
    sidebar = page.locator("aside.sidebar")
    expect(sidebar).to_be_visible()                                           # no file open: Files opens
    expect(page.locator(".plugin-page-body h2", has_text=PAGE)).to_be_visible()
    expect(row(page, "run.demo.txt")).to_be_visible()                          # its own kind is listed
    expect(row(page, "curve.lbd")).to_be_visible()
    row(page, "run.demo.txt").click()                                          # a preview tab
    expect(page_tabs(page).locator('.tab.preview[data-file="run.demo.txt"]')).to_be_visible()
    row(page, "curve.lbd").dblclick()                                          # kept; replaces the preview
    expect(page_tabs(page).locator('.tab[data-file="curve.lbd"]:not(.preview)')).to_be_visible()
    expect(page_tabs(page).locator(".tab")).to_have_count(1)
    expect(page.locator(".plugin-page-body", has_text="Open here: curve.lbd")).to_be_visible()
    # the file is this browser tab's: Figure in another one offers to show it here
    other = new_page("Figure")
    row(other, "curve.lbd").dblclick()
    expect(other.get_by_role("dialog").get_by_text("Already open in Page 1")).to_be_visible()
    other.keyboard.press("Escape")
    # Close gives it back
    page_tabs(page).locator('.tab[data-file="curve.lbd"]').get_by_role("button", name="Close curve.lbd").click()
    expect(page_tabs(page).locator(".tab")).to_have_count(0)
    row(other, "curve.lbd").dblclick()
    expect(tab(other, "curve.lbd")).to_be_visible()


def test_open_in_the_page_and_move_to_another_browser_tab(demo_viewer, new_page):
    page = new_page("Explore")
    expect(page_button(page)).to_be_visible()                                  # the plugins are read
    row(page, "curve.lbd").click(button="right")
    menu(page, f"Open in {PAGE}").click()
    expect(page_button(page)).to_have_attribute("aria-current", "page")
    expect(page_tabs(page).locator('.tab[data-file="curve.lbd"]')).to_be_visible()
    other = new_page("Library")                                                # Page 2
    page.bring_to_front()
    page_tabs(page).locator('.tab[data-file="curve.lbd"]').click(button="right")
    menu(page, "Move to Page 2").click()
    expect(page_tabs(page).locator(".tab")).to_have_count(0)
    expect(other.get_by_role("tablist", name=f"Files in {PAGE}").locator('.tab[data-file="curve.lbd"]')).to_be_visible()
    expect(other.get_by_role("navigation", name="Plugin pages").get_by_role("button", name=PAGE)).to_have_attribute("aria-current", "page")


def test_the_page_is_in_the_app_menu_and_closes_when_its_plugin_is_turned_off(demo_viewer, new_page):
    page = new_page("Library")
    app_menu(page, "Tools", "LBD Demo").get_by_role("menuitem", name=PAGE).click()   # ☰ → Tools → LBD Demo
    expect(page_button(page)).to_have_attribute("aria-current", "page")
    demo_viewer.state.plugins.turn_off("lbd-demo")
    expect(page_button(page)).to_have_count(0)
    expect(page.get_by_role("tab", name="Library", exact=True)).to_have_attribute("aria-selected", "true")


def test_in_a_narrow_window_the_page_is_in_the_more_menu(demo_viewer, new_page):
    page = new_page("Library")
    page.set_viewport_size({"width": 480, "height": 760})
    page.get_by_role("button", name="More pages").click()
    menu(page, PAGE).click()
    expect(page.get_by_role("button", name="More pages")).to_have_class("top-more active")
    expect(page.locator(".plugin-page-body h2", has_text=PAGE)).to_be_visible()


def test_a_file_open_in_figure_and_on_the_page_stays_this_browser_tabs_until_both_close_it(demo_viewer, new_page):
    page = new_page("Figure")
    expect(page_button(page)).to_be_visible()                                  # the plugins are read
    row(page, "curve.lbd").dblclick()
    expect(tab(page, "curve.lbd")).to_be_visible()
    row(page, "curve.lbd").click(button="right")
    menu(page, f"Open in {PAGE}").click()
    on_page = page_tabs(page).locator('.tab[data-file="curve.lbd"]')
    expect(on_page).to_be_visible()
    on_page.click(button="right")
    expect(menu(page, "Move to a new browser tab")).to_be_disabled()           # open in Figure here too
    page.keyboard.press("Escape")
    on_page.get_by_role("button", name="Close curve.lbd").click()              # Figure still holds it
    other = new_page("Figure")
    row(other, "curve.lbd").dblclick()
    expect(other.get_by_role("dialog").get_by_text("Already open in Page 1")).to_be_visible()


# a 1×1 PNG: an image the page lists (file_kinds "image") and Figure shows
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def test_the_pages_tabs_are_figures_and_its_recent_opens_in_figure_and_explore(demo_viewer, new_page):
    """Plan 30d review: the page's tab row and tab menu are Figure's own (one component): Ctrl+click
    selects several and the menu acts on them. Its Recent offers Open in Figure for every kind
    Figure shows, Open in Explore for data files."""
    (demo_viewer.data / "pic.png").write_bytes(PNG)
    page = new_page("Library")
    page_button(page).click()
    row(page, "curve.lbd").dblclick()
    row(page, "pic.png").dblclick()
    tabs = page_tabs(page)
    expect(tabs.locator(".tab")).to_have_count(2)
    tabs.locator('.tab[data-file="curve.lbd"] .tab-label').click(modifiers=["ControlOrMeta"])   # with the shown one
    expect(tabs.locator(".tab.selected")).to_have_count(2)
    tabs.locator('.tab[data-file="pic.png"]').click(button="right")
    expect(menu(page, "Close 2 tabs")).to_be_visible()
    expect(menu(page, "Move 2 tabs to a new browser tab")).to_be_visible()
    page.keyboard.press("Escape")

    sidebar = page.locator(".files-sidebar")
    sidebar.get_by_label("Files listed").select_option("recent")
    sidebar.locator(".files-row", has_text="pic.png").click(button="right")
    expect(menu(page, "Open in Figure")).to_be_enabled()                       # an image: Figure shows it
    expect(menu(page, "Open in Explore")).to_have_count(0)
    page.keyboard.press("Escape")
    sidebar.locator(".files-row", has_text="curve").click(button="right")
    expect(menu(page, "Open in Explore")).to_be_visible()
    menu(page, "Open in Figure").click()
    expect(tab(page, "curve.lbd")).to_be_visible()
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_have_attribute("aria-selected", "true")
