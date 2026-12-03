"""The open-files bar: its menus are within reach however many tabs are open.

- Right-click on the empty part of the bar, or the ⋯ button at its end: the menu for all tabs.
- Right-click on a tab: that tab, its file (Show in folder, Copy path, Rename…), and all tabs.
- Right-click on the file's header: the same as its tab.
"""

import re
import shutil

from pageui import exactly, menu, open_file, tab, tab_names
from playwright.sync_api import expect


def test_the_menu_for_all_tabs_is_reachable_with_many_tabs(viewer, new_page):
    for i in range(20):
        shutil.copy(viewer.data / "curve.lbd", viewer.data / f"run_{i:02d}.lbd")
    one = new_page()
    for i in range(20):
        open_file(one, f"run_{i:02d}.lbd")
    more = one.get_by_role("button", name="Menu for all tabs")
    expect(more).to_be_in_viewport()                    # not scrolled away with the tabs
    more.click()
    expect(menu(one, "Move all tabs to a new browser tab")).to_be_visible()
    menu(one, "Close all").click()
    expect(one.locator(".tab")).to_have_count(0)
    expect(more).to_have_count(0)                       # nothing to act on


def test_right_click_on_the_empty_bar(viewer, new_page):
    one = new_page()
    open_file(one, "a.lbd")
    open_file(one, "b.lbd")
    strip = one.locator("main:not([hidden]) .tabs")       # the Figure workspace's tab row
    box = strip.bounding_box()
    strip.click(button="right", position={"x": box["width"] - 10, "y": box["height"] / 2})
    expect(menu(one, "Close all")).to_be_visible()
    expect(menu(one, "Copy path")).to_have_count(0)     # no file: this menu is for all tabs
    one.keyboard.press("Escape")


def test_a_tab_menu_has_its_file_and_all_tabs(viewer, new_page):
    one = new_page()
    open_file(one, "a.lbd")
    open_file(one, "b.lbd")
    tab(one, "a.lbd").click(button="right")
    for label in ("Close", "Close others", "Move to a new browser tab", "Copy path", "Rename…", "Close all",
                  "Move all tabs to a new browser tab"):
        expect(menu(one, exactly(label))).to_be_visible()
    expect(menu(one, "Show in folder")).to_be_visible()
    menu(one, "Rename…").click()
    dialog = one.get_by_role("dialog")
    dialog.get_by_role("textbox").fill("renamed.lbd")
    dialog.get_by_role("button", name="Rename").click()
    expect(tab(one, "renamed.lbd")).to_be_visible()
    assert (viewer.data / "renamed.lbd").is_file() and not (viewer.data / "a.lbd").exists()


def test_right_click_on_the_file_header_opens_its_tab_menu(viewer, new_page):
    one = new_page()
    open_file(one, "a.lbd")
    open_file(one, "b.lbd")
    one.locator(".tab-body:not([hidden]) .file-head-bar h1").click(button="right")
    menu(one, exactly("Close")).click()
    expect(one.locator(".tab")).to_have_count(1)
    assert tab_names(one) == ["a.lbd"]


def test_move_all_tabs_to_another_page(viewer, new_page):
    one = new_page()
    two = new_page()
    open_file(one, "a.lbd")
    open_file(one, "b.lbd")
    one.get_by_role("button", name="Menu for all tabs").click()
    number = re.search(r"Page (\d+)", two.title()).group(1)
    menu(one, re.compile(rf"^Move all tabs to Page {number}")).click()
    expect(two.locator(".tab")).to_have_count(2)
    expect(one.locator(".tab")).to_have_count(0)


def test_explore_right_click_on_the_empty_bar_closes_all(viewer, new_page):
    """Plan 10: the empty part of the Explore tab bar has the menu for all tabs too."""
    from test_explore_e2e import frames
    from pageui import row

    page = new_page("Explore")
    for name in ("a.lbd", "b.lbd"):
        frames(page, lambda name=name: row(page, name).dblclick())
    strip = page.locator("main:not([hidden]) .tabs")
    box = strip.bounding_box()
    strip.click(button="right", position={"x": box["width"] - 10, "y": box["height"] / 2})
    menu(page, "Close all").click()
    expect(page.locator("main:not([hidden]) .tab")).to_have_count(0)


def test_the_tab_bar_keeps_its_height(viewer, new_page):
    """Plan 10: the bar is the same height with or without files, in Explore and in Figure."""
    from test_explore_e2e import frames
    from pageui import row

    page = new_page("Explore")
    bar = page.locator("main:not([hidden]) .tabbar")
    empty = bar.bounding_box()["height"]
    frames(page, lambda: row(page, "a.lbd").dblclick())
    assert bar.bounding_box()["height"] == empty == 30
    figure = new_page()
    open_file(figure, "a.lbd")
    assert figure.locator("main:not([hidden]) .tabbar").bounding_box()["height"] == 30


def test_a_preview_tab_is_as_tall_as_a_kept_one(viewer, new_page):
    """Plan 11: the preview tab (one click: in italics) has the height and the name's place of
    a kept tab (it once took the Library preview's margins, being called "preview" too)."""
    from test_explore_e2e import frames
    from pageui import row

    page = new_page("Explore")
    frames(page, lambda: row(page, "a.lbd").dblclick())
    frames(page, lambda: row(page, "b.lbd").click())
    tabs = page.locator("main:not([hidden]) .tabbar .tab")
    expect(tabs).to_have_count(2)
    kept, preview = tabs.nth(0), tabs.nth(1)
    expect(preview).to_have_class(re.compile(r"\bpreview\b"))
    assert preview.bounding_box()["height"] == kept.bounding_box()["height"]
    assert preview.locator(".tab-label").bounding_box()["y"] == kept.locator(".tab-label").bounding_box()["y"]


def test_tabs_keep_their_height_when_the_strip_scrolls(viewer, new_page):
    """28.15: the strip keeps a thin row under the tabs for its scroll bar, so many tabs (a scroll
    bar) don't make them lower; the mouse wheel over the strip scrolls it sideways."""
    for i in range(20):
        shutil.copy(viewer.data / "curve.lbd", viewer.data / f"run_{i:02d}.lbd")
    one = new_page()
    strip = one.locator("main:not([hidden]) .tabs")
    open_file(one, "run_00.lbd")
    height = tab(one, "run_00.lbd").bounding_box()["height"]
    assert strip.evaluate("s => s.scrollWidth <= s.clientWidth")      # one tab: nothing to scroll
    for i in range(1, 20):
        open_file(one, f"run_{i:02d}.lbd")
    assert strip.evaluate("s => s.scrollWidth > s.clientWidth")       # more than fit: a scroll bar
    assert tab(one, "run_00.lbd").bounding_box()["height"] == height
    assert strip.evaluate("s => s.offsetHeight - s.clientHeight") <= 4   # the bar is thin
    strip.evaluate("s => { s.scrollLeft = 0 }")
    box = strip.bounding_box()
    one.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    one.mouse.wheel(0, 200)
    one.wait_for_function("() => document.querySelector('main:not([hidden]) .tabs').scrollLeft > 0")


def _in_view(strip, item) -> bool:
    """Whether a tab is wholly inside the visible part of its scrolling row."""
    s, t = strip.bounding_box(), item.bounding_box()
    return t["x"] >= s["x"] - 1 and t["x"] + t["width"] <= s["x"] + s["width"] + 1


def test_the_wheel_scrolls_a_tab_row_and_the_active_tab_is_in_view(viewer, new_page):
    """Plan 29, item 2: with more tabs than fit, the mouse wheel over the row scrolls it sideways
    (down: right, up: left) and the page doesn't scroll; the scroll bar grows while the mouse is
    over the row, without moving the tabs; the last tab opened and the ⋯ list's choice are in view."""
    from pageui import row

    for i in range(12):
        shutil.copy(viewer.data / "curve.lbd", viewer.data / f"run_{i:02d}.lbd")
    page = new_page("Explore")
    strip = page.locator("main:not([hidden]) .tabs")
    for i in range(12):
        row(page, f"run_{i:02d}.lbd").dblclick()
        expect(tab(page, f"run_{i:02d}.lbd")).to_have_class(re.compile(r"\bactive\b"))
    assert strip.evaluate("s => s.scrollWidth > s.clientWidth")
    last = tab(page, "run_11.lbd")
    # the last one opened, also once its title has arrived and widened it (on macOS that came after
    # the first check: plan 33 item 3)
    page.wait_for_function("""() => {
        const s = document.querySelector('main:not([hidden]) .tabs'), t = s.querySelector('.tab.active');
        const a = s.getBoundingClientRect(), b = t.getBoundingClientRect();
        return b.left >= a.left - 1 && b.right <= a.right + 1;
    }""")
    assert _in_view(strip, last)

    # the ⋯ list's choice (the first tab, scrolled away) comes into view
    page.get_by_role("button", name="All Explore tabs").click()
    page.locator(".context-menu").get_by_role("menuitem").first.click()
    first = tab(page, "run_00.lbd")
    expect(first).to_have_class(re.compile(r"\bactive\b"))
    page.wait_for_function("() => document.querySelector('main:not([hidden]) .tabs').scrollLeft === 0")
    assert _in_view(strip, first)

    # the wheel: down scrolls to the right, up back to the left; nothing else scrolls
    def scrolled_elsewhere():
        return page.evaluate("""() => [...document.querySelectorAll('*')]
            .filter(e => !e.classList.contains('tabs') && (e.scrollTop > 0))
            .map(e => e.className)""")

    before = scrolled_elsewhere()
    # the scroll bar's height as styled (Playwright's Chromium hides scroll bars, so not measured)
    bar = "s => getComputedStyle(s, '::-webkit-scrollbar').height"
    thin = strip.evaluate(bar)
    tab_box = first.bounding_box()
    box = strip.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    assert (thin, strip.evaluate(bar)) == ("4px", "8px")               # easier to grab
    assert first.bounding_box() == tab_box                                  # the tabs didn't move
    page.mouse.wheel(0, 300)
    page.wait_for_function("() => document.querySelector('main:not([hidden]) .tabs').scrollLeft > 0")
    right = strip.evaluate("s => s.scrollLeft")
    page.mouse.wheel(0, -100)
    page.wait_for_function(f"() => document.querySelector('main:not([hidden]) .tabs').scrollLeft < {right}")
    assert scrolled_elsewhere() == before and page.evaluate("window.scrollY") == 0

    # away from the row the scroll bar is thin again
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 300)
    assert strip.evaluate(bar) == thin


def test_the_active_tab_widened_later_is_brought_into_view(viewer, new_page):
    """Plan 33 item 3: the active tab is kept in view when it gets wider after it was scrolled to (a
    title or a font arriving late), not only when a tab is opened or chosen."""
    from pageui import row

    for i in range(12):
        shutil.copy(viewer.data / "curve.lbd", viewer.data / f"run_{i:02d}.lbd")
    page = new_page("Explore")
    strip = page.locator("main:not([hidden]) .tabs")
    for i in range(12):
        row(page, f"run_{i:02d}.lbd").dblclick()
        expect(tab(page, f"run_{i:02d}.lbd")).to_have_class(re.compile(r"\bactive\b"))
    last = tab(page, "run_11.lbd")
    page.wait_for_timeout(300)
    assert _in_view(strip, last)
    last.evaluate("t => { t.style.paddingRight = '160px'; }")         # it widens: its right end leaves the row
    page.wait_for_timeout(300)
    assert _in_view(strip, last)
