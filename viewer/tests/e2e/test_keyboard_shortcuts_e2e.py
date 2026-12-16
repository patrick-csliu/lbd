"""Plan 35 §1: ☰ → Keyboard shortcuts… lists every key LBD knows, by page (from keys.ts, the same
list as an Explore plot's "?"), and under each page the plugins' functions that allow a key
(`shortcut = true`: LBD Demo's file action "Fit this file…"). Only the user gives keys: Set key…
(press them) and Remove; a key without Ctrl or Alt, one LBD uses on the function's pages or on
every page, or one another function has is refused, saying which has it. The key is kept in LBD's
settings; it works only on the pages where its function is offered (a file action: the Library's
one selected file, the file open in Explore or Figure), as its menu entry does; a plugin that is
off keeps its key, greyed "plugin off", and the key does nothing."""

import sys

from pageui import app_menu, open_file, row, toast, settles
from playwright.sync_api import Page, expect
from test_library_e2e import lib_row

FIT = "Fit this file…"
FORM = f"LBD Demo: {FIT}"


def shortcuts(page: Page):
    app_menu(page).get_by_role("menuitem", name="Keyboard shortcuts…").click()
    return page.get_by_role("dialog", name="Keyboard shortcuts")


def section(box, title: str):
    return box.get_by_role("region", name=title, exact=True)


def press_and_was_taken(page: Page, keys: str) -> bool:
    """Press `keys` and say whether the page took them (LBD runs a key's function only after it has
    taken the key: preventDefault, in the same keydown). Known at once, so "the key does nothing" is
    checked without waiting for something not to come. A listener on the window after LBD's reads it."""
    page.evaluate("""() => {
      window.__lbdTaken = null;
      if (!window.__lbdTakenProbe) {
        window.__lbdTakenProbe = true;
        window.addEventListener("keydown", (e) => { if (e.ctrlKey || e.altKey || e.metaKey) window.__lbdTaken = e.defaultPrevented; });
      }
    }""")
    page.keyboard.press(keys)
    taken = page.evaluate("window.__lbdTaken")
    assert taken is not None, "the key never reached the page"
    return taken


def set_key(box, page: Page, keys: str, where: str = "Library"):
    section(box, where).get_by_role("button", name=f"Set key… for {FIT}").click()
    page.keyboard.press(keys)


def test_every_key_by_page_from_one_list(viewer, new_page):
    page = new_page("Library")
    box = shortcuts(page)
    for title in ("Every page", "Library", "Explore", "Figure"):
        expect(section(box, title)).to_be_visible()
    expect(section(box, "Every page")).to_contain_text("opens Settings")
    expect(section(box, "Figure")).to_contain_text("Save view")
    expect(section(box, "Library")).to_contain_text("selects every file loaded in the list")
    # an Explore plot's "?" list is the same list
    expect(section(box, "Explore")).to_contain_text("cursor 1 to the max, min, peak")
    expect(box.get_by_role("button", name=f"Set key… for {FIT}")).to_have_count(0)            # no plugin, no rows
    page.keyboard.press("Escape")
    expect(box).to_have_count(0)


def test_a_plugin_function_gets_a_key_only_the_user_gives_and_clashes_are_refused(demo_viewer, new_page):
    page = new_page("Library")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()                        # the plugins are read
    box = shortcuts(page)
    for where in ("Library", "Explore", "Figure"):                                              # where a file action is offered
        expect(section(box, where).locator('[data-plugin="lbd-demo"]')).to_contain_text(FIT)
    expect(section(box, "Every page").locator('[data-plugin="lbd-demo"]')).to_have_count(0)
    expect(section(box, "Library").locator('[data-plugin="lbd-demo"]')).to_contain_text("no key")

    set_key(box, page, "Shift+K")
    expect(box.get_by_role("alert")).to_contain_text("Use Ctrl or Alt with a key")
    page.keyboard.press("Control+S")                                                            # Figure's Save view
    expect(box.get_by_role("alert")).to_contain_text("Ctrl+S is LBD's key on Figure: Save view")
    page.keyboard.press("Control+Comma")                                                        # Settings, on every page
    expect(box.get_by_role("alert")).to_contain_text("Ctrl+, is LBD's key on every page: opens Settings")
    page.keyboard.press("Control+A")                                                            # the Library's
    expect(box.get_by_role("alert")).to_contain_text("Ctrl+A is LBD's key")
    page.keyboard.press("Control+Shift+F")
    for where in ("Library", "Explore", "Figure"):
        expect(section(box, where).locator('[data-plugin="lbd-demo"] kbd')).to_have_text("Ctrl+Shift+F")
    assert demo_viewer.state.config.plugin_keys() == [{"plugin": "lbd-demo", "function": "file_actions/fit_file", "key": "Ctrl+Shift+F"}]

    set_key(box, page, "Escape")                                                                 # Esc cancels, the key stays
    expect(section(box, "Library").locator('[data-plugin="lbd-demo"] kbd')).to_have_text("Ctrl+Shift+F")
    expect(box).to_be_visible()
    section(box, "Figure").get_by_role("button", name=f"Remove the key of {FIT}").click()
    expect(section(box, "Library").locator('[data-plugin="lbd-demo"]')).to_contain_text("no key")
    assert demo_viewer.state.config.plugin_keys() == []


def test_a_key_another_function_has_is_refused_naming_it_and_a_removed_plugins_key_stays(demo_viewer, new_page):
    demo_viewer.state.config.set_plugin_keys([{"plugin": "lbd-gone", "function": "actions/run", "key": "Alt+R"}])
    page = new_page("Library")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()
    box = shortcuts(page)
    gone = section(box, "Library").locator('[data-plugin="lbd-gone"]')
    expect(gone).to_contain_text("plugin off")                                                   # greyed, kept
    shown = "⌥+R" if sys.platform == "darwin" else "Alt+R"                                      # as macOS writes Alt
    expect(gone.locator("kbd")).to_have_text(shown)
    set_key(box, page, "Alt+R")
    expect(box.get_by_role("alert")).to_contain_text(f"{shown} is already the key of “run” of lbd-gone")


def test_the_key_runs_the_function_on_its_pages_only_and_not_while_its_plugin_is_off(demo_viewer, new_page):
    demo_viewer.state.config.set_plugin_keys([{"plugin": "lbd-demo", "function": "file_actions/fit_file", "key": "Ctrl+Shift+F"}])
    page = new_page("Figure")
    expect(page.locator(".status-bar .plugin-status").first).to_be_visible()

    def taken():                                                # (once the page has read the keys, just after it opens)
        assert press_and_was_taken(page, "Control+Shift+F")
    settles(page, taken)                                                                        # Figure, no file open
    expect(toast(page, "“Fit this file…” works on one file: none is chosen; open it in Figure")).to_be_visible()
    open_file(page, "a.lbd")
    assert press_and_was_taken(page, "Control+Shift+F")                                         # as its menu entry: the form first
    form = page.get_by_role("dialog", name=FORM)
    expect(form).to_be_visible()
    form.get_by_role("button", name="Cancel").click()

    page.get_by_role("tab", name="Explore", exact=True).click()
    row(page, "b.lbd").dblclick()
    page.keyboard.press("Control+Shift+F")
    expect(page.get_by_role("dialog", name=FORM)).to_be_visible()
    page.get_by_role("dialog", name=FORM).get_by_role("button", name="Cancel").click()

    page.get_by_role("tab", name="Library", exact=True).click()                                 # the Library's selected file
    lib_row(page, "c.lbd").click()
    page.keyboard.press("Control+Shift+F")
    expect(page.get_by_role("dialog", name=FORM)).to_be_visible()
    page.get_by_role("dialog", name=FORM).get_by_role("button", name="Cancel").click()

    page.get_by_role("tab", name="Styles").click() if page.get_by_role("tab", name="Styles").count() else \
        page.get_by_role("navigation", name="Settings pages").get_by_role("button", name="Styles").click()
    expect(page.get_by_role("tab", name="Library", exact=True)).not_to_have_attribute("aria-selected", "true")
    assert not press_and_was_taken(page, "Control+Shift+F")                                     # not offered here: nothing
    expect(page.get_by_role("dialog", name=FORM)).to_have_count(0)

    demo_viewer.state.plugins.turn_off("lbd-demo")                                             # off: kept, greyed, does nothing
    expect(page.locator(".status-bar .plugin-status")).to_have_count(0)
    page.get_by_role("tab", name="Library", exact=True).click()
    lib_row(page, "c.lbd").click()
    assert not press_and_was_taken(page, "Control+Shift+F")                                     # off: not taken
    expect(page.get_by_role("dialog", name=FORM)).to_have_count(0)
    box = shortcuts(page)
    demo = section(box, "Library").locator('[data-plugin="lbd-demo"]')
    expect(demo).to_contain_text("plugin off")
    expect(demo.locator("kbd")).to_have_text("Ctrl+Shift+F")
