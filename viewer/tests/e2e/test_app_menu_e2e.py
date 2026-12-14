"""The ☰ app menu (plan 30d step 2b, laid out again by plan 35 §1): Add a folder…, Open a file…,
Check folders now, Rebuild the Library…; Plugins ▸ (Manage plugins…, Add a plugin…, Start without
plugins…; no per-plugin on/off any more); Tools ▸ <plugin> ▸ its commands, actions and pages; then
Output, Documentation, Keyboard shortcuts…, Report a problem; Check for updates, About. No Pages
section (Styles and Language modules are in the top bar). Its submenus cascade as in every LBD
menu (one component with the right-click and tab menus): hover, click or → opens a submenu beside
its entry, ← and Esc close it; one that doesn't fit on the right opens on the left, and in a
narrow window every box stays inside it. Without plugins, Tools says none adds tools
(test_plugins_store_e2e.py)."""

import re
import time

from pageui import menu, row, toast
from playwright.sync_api import Page, expect

import lbd_viewer.server as server


def app_menu(page: Page):
    page.get_by_role("button", name="App menu").click()
    return page.get_by_role("menu", name="App menu")


def labels(box) -> list:
    """The entries of one menu box (not its open submenu's), by their labels."""
    return box.locator(":scope > button .menu-label").all_inner_texts()


def test_the_menu_as_laid_out(demo_viewer, new_page):
    page = new_page("Explore")
    menu_ = app_menu(page)
    assert labels(menu_) == ["Add a folder…", "Open a file…", "Check folders now", "Rebuild the Library…", "Plugins", "Tools",
                             "Output", "Documentation", "Keyboard shortcuts…", "Report a problem", "Check for updates",
                             "About LBD Viewer"]
    expect(menu_.locator(":scope > [role=separator]")).to_have_count(3)                         # sections: plain lines
    expect(menu_.get_by_role("menuitem", name="Styles", exact=True)).to_have_count(0)           # no Pages section (1.2)
    expect(menu_.get_by_role("menuitemcheckbox")).to_have_count(0)                              # no on/off per plugin (1.3)
    expect(menu_.get_by_role("menuitem", name="Plugins", exact=True)).to_have_attribute("aria-haspopup", "menu")


def test_plugins_submenu_and_tools(demo_viewer, new_page):
    page = new_page("Explore")
    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Plugins", exact=True).click()                                        # Plugins ▸ (1.4)
    plugins = page.get_by_role("menu", name="Plugins")
    assert labels(plugins) == ["Manage plugins…", "Add a plugin…", "Start without plugins…"]
    plugins.get_by_role("menuitem", name="Manage plugins…").click()
    expect(page.get_by_role("dialog", name="Settings").get_by_role("group", name="LBD Demo")).to_be_visible()
    page.keyboard.press("Escape")

    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Tools", exact=True).click()                                          # Tools ▸ LBD Demo ▸ (1.5)
    page.get_by_role("menu", name="Tools").get_by_role("menuitem", name="LBD Demo").click()
    demo = page.get_by_role("menu", name="LBD Demo")
    expect(demo.get_by_role("menuitem", name="Demo page page")).to_be_visible()                  # its pages too
    demo.get_by_role("menuitem", name="Fit every selected file…").click()
    expect(toast(page, "works on the selected files: select them in the Library first")).to_be_visible()   # none is (F-3225)
    expect(page.get_by_role("menu", name="App menu")).to_have_count(0)                           # a choice closes it all

    demo_viewer.state.plugins.turn_off("lbd-demo")                                              # off: its tools go
    expect(page.locator(".status-bar .plugin-status")).to_have_count(0)
    app_menu(page).get_by_role("menuitem", name="Tools", exact=True).click()
    tools = page.get_by_role("menu", name="Tools")
    expect(tools.get_by_role("menuitem", name="LBD Demo")).to_have_count(0)
    expect(tools.get_by_role("menuitem", name="No plugin adds tools")).to_be_disabled()


def test_submenus_by_keyboard_and_hover(demo_viewer, new_page):
    page = new_page("Library")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()                     # the plugins are read
    menu_ = app_menu(page)
    expect(menu_.get_by_role("menuitem", name="Add a folder…")).to_be_focused()
    page.keyboard.press("End")
    expect(menu_.get_by_role("menuitem", name="About LBD Viewer")).to_be_focused()
    tools = menu_.get_by_role("menuitem", name="Tools", exact=True)
    tools.focus()
    page.keyboard.press("ArrowRight")                                                            # → opens, the focus goes in
    expect(tools).to_have_attribute("aria-expanded", "true")
    expect(page.get_by_role("menu", name="Tools").get_by_role("menuitem", name="LBD Demo")).to_be_focused()
    page.keyboard.press("ArrowRight")                                                            # a submenu's submenu
    expect(page.get_by_role("menu", name="LBD Demo").get_by_role("menuitem").first).to_be_focused()
    page.keyboard.press("ArrowLeft")                                                             # ← closes that one
    expect(page.get_by_role("menu", name="LBD Demo")).to_have_count(0)
    expect(page.get_by_role("menu", name="Tools").get_by_role("menuitem", name="LBD Demo")).to_be_focused()
    page.keyboard.press("Escape")                                                                # Esc closes one box
    expect(page.get_by_role("menu", name="Tools")).to_have_count(0)
    expect(tools).to_be_focused()
    page.keyboard.press("Escape")                                                                # and then the menu
    expect(page.get_by_role("menu", name="App menu")).to_have_count(0)
    expect(page.get_by_role("button", name="App menu")).to_be_focused()

    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Plugins", exact=True).hover()                                       # hover opens it
    expect(page.get_by_role("menu", name="Plugins")).to_be_visible()
    menu_.get_by_role("menuitem", name="Output logs").hover()                                        # and another entry closes it
    expect(page.get_by_role("menu", name="Plugins")).to_have_count(0)


def test_a_submenu_beside_its_menu_on_the_left_when_no_room_and_inside_a_narrow_window(demo_viewer, new_page):
    page = new_page("Library")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()                     # the plugins are read
    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Tools", exact=True).click()
    outer, sub = menu_.bounding_box(), page.get_by_role("menu", name="Tools").bounding_box()
    assert sub["x"] >= outer["x"] + outer["width"] - 4, (outer, sub)                            # on the right of its menu
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")

    # a menu at the window's right edge (as a right-click there opens one): its submenu on the left
    menu_ = app_menu(page)
    page.evaluate("""() => { const m = document.querySelector('[role=menu][aria-label="App menu"]'); m.style.left = (innerWidth - m.offsetWidth - 4) + 'px' }""")
    menu_.get_by_role("menuitem", name="Tools", exact=True).click()
    outer, sub = menu_.bounding_box(), page.get_by_role("menu", name="Tools").bounding_box()
    assert sub["x"] + sub["width"] <= outer["x"] + 4, (outer, sub)

    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    narrow = 360
    page.set_viewport_size({"width": narrow, "height": 760})                                     # a narrow window: it still fits
    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Tools", exact=True).click()
    page.get_by_role("menu", name="Tools").get_by_role("menuitem", name="LBD Demo").click()
    for name in ("App menu", "Tools", "LBD Demo"):
        b = page.get_by_role("menu", name=name).bounding_box()
        assert b["x"] >= 0 and b["x"] + b["width"] <= narrow, (name, b)


def test_right_click_menus_are_the_same_menu(demo_viewer, new_page):
    page = new_page("Figure")
    row(page, "a.lbd").click(button="right")
    expect(menu(page, "Fit this file…")).to_be_visible()                                        # the plugin's entry in it
    expect(page.locator(".context-menu").first.get_by_role("menuitem").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(".context-menu")).to_have_count(0)


def test_file_entries_open_their_tools(viewer, new_page):
    page = new_page("Explore")
    app_menu(page).get_by_role("menuitem", name="Add a folder…").click()
    expect(page.get_by_role("tab", name="Library", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.get_by_label("A folder's path")).to_be_focused()           # the Library's Add folder form

    app_menu(page).get_by_role("menuitem", name="Check folders now").click()
    expect(page.get_by_role("status", name="Check folders now")).to_contain_text(re.compile(r"Nothing new|new file"))

    app_menu(page).get_by_role("menuitem", name="Rebuild the Library…").click()
    question = page.locator("dialog.confirm-dialog")
    expect(question).to_contain_text("What is lost")
    question.get_by_role("button", name="Cancel").click()
    expect(question).to_have_count(0)


# ---- ☰ → Open a file… (plan 35 §1.1) ----------------------------------------------------------------


def test_open_a_file_shows_the_systems_dialog_and_opens_the_file_in_explore(viewer, new_page, monkeypatch, tmp_path):
    asked = []
    outside = tmp_path / "elsewhere" / "far.lbd"                     # a file outside the folders
    outside.parent.mkdir()
    outside.write_bytes((viewer.data / "curve.lbd").read_bytes())

    def dialog(kinds):
        asked.append(kinds)
        return str(outside)

    monkeypatch.setattr(server, "native_open_file_dialog", dialog)
    page = new_page("Library")
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.locator('.tab[data-file="far.lbd"]')).to_be_visible()
    expect(page.locator(".explore-overlay").first).to_be_visible()                              # read and drawn
    assert asked[0][0] == ("LBD data files", ["*.lbd", "*.lbd.writing"])                       # data files first


def test_open_a_file_offers_what_the_plugins_readers_open(demo_viewer, new_page, monkeypatch):
    asked = []
    monkeypatch.setattr(server, "native_open_file_dialog", lambda kinds: asked.append(kinds))   # cancelled
    page = new_page("Figure")
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()
    deadline = time.monotonic() + 10
    while not asked and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert asked[0][0][0] == "LBD data files"
    assert ("Demo text table (LBD Demo)", ["*.demo.txt", "*.demo"]) in asked[0]
    expect(page.get_by_role("tab", name="Figure", exact=True)).to_have_attribute("aria-selected", "true")   # cancelled: nothing changes


def test_open_a_file_only_a_plugins_reader_opens_opens_it_read_only_in_explore(demo_viewer, new_page, monkeypatch, tmp_path):
    """A file that only a plugin's reader opens (the demo's text table), chosen in the dialog: it opens
    in Explore through that reader, read-only, as from the Files view."""
    table = tmp_path / "run.demo.txt"
    table.write_text("# demo-table 1\n# created 2026-01-02T03:04:05+00:00\n0 1.5\n1 2.5\n2 4.0\n", encoding="utf-8")
    monkeypatch.setattr(server, "native_open_file_dialog", lambda kinds: str(table))
    page = new_page("Library")
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.locator('.tab[data-file="run.demo.txt"]')).to_be_visible()
    inspector = page.locator(".explore-inspector")
    inspector.get_by_role("tab", name="Labels").click()
    expect(inspector.locator(".read-only-labels")).to_contain_text("opened read-only through LBD Demo", timeout=40_000)
    expect(page.locator(".explore-overlay").first).to_be_visible()                              # read and drawn


def test_without_a_dialog_a_path_box(viewer, new_page, monkeypatch):
    def none(kinds):
        raise server.HTTPException(501, "no file dialog on this system; type or paste the file's path")

    monkeypatch.setattr(server, "native_open_file_dialog", none)
    page = new_page("Figure")
    app_menu(page).get_by_role("menuitem", name="Open a file…").click()
    box = page.locator("dialog.confirm-dialog")
    expect(box).to_contain_text("No file dialog on this system; type or paste the file's path: it opens in Explore.")
    box.get_by_role("textbox").fill(viewer.path("b.lbd"))
    box.get_by_role("button", name="Open").click()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.locator('.tab[data-file="b.lbd"]')).to_be_visible()

    app_menu(page).get_by_role("menuitem", name="Open a file…").click()                        # a path that isn't there
    box.get_by_role("textbox").fill(viewer.path("nothing.lbd"))
    box.get_by_role("button", name="Open").click()
    expect(box.locator(".dialog-error")).to_be_visible()                                         # said, the box stays
