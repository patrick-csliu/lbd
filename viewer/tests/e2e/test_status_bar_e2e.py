"""Plan 35 §2: the status bar.

§2.1: the window never scrolls as a whole (the root is fixed to the window; each part scrolls inside
itself), and the status bar's texts aren't selectable. Reproduced before the fix with an element
placed past the window's corner, as a translate extension's button beside a selection: a drag-select
past the edge scrolled the whole window by its size.

§2.2 + §18: a click on a plugin's status item opens its box (above the item; Esc, a click outside
or a second click closes it; ▴ on the item while open): its counts, LBD-counted over the whole
Library and kept current (a file starred: the count and the item's `text` follow), a click on a
count opens the Library with that search; the function's state rows; its buttons."""

import sys
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from test_library_e2e import every_file, lib_row, shows

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plugin_helpers import make_plugin  # noqa: E402

CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def item(page: Page):
    """The demo's first status item. Its second (hidden while no copies differ) shows "?" until the
    Library has read the folders once (review p35-install #3)."""
    return page.locator(".status-bar .plugin-status", has_text="starred")


def box(page: Page):
    return page.get_by_role("dialog", name="LBD Demo")


def count_row(page: Page, title: str):
    return box(page).locator(".plugin-status-row", has_text=title)


@pytest.mark.parametrize("size", [(1280, 800), (1920, 1080)])
def test_the_window_never_scrolls_and_the_status_bar_isnt_selectable(demo_viewer, new_page, size):
    page = new_page("Library")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    expect(item(page)).to_be_visible(timeout=CALL_MS)
    # nothing of LBD's own reaches past the window's edge
    assert page.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == list(size)
    assert page.evaluate("getComputedStyle(document.querySelector('.status-bar')).userSelect") == "none"
    # a button placed past the window's corner (as a translate extension's beside a selection)
    page.evaluate("""() => { const d = document.createElement('div'); d.style.cssText =
      'position:absolute;width:30px;height:30px;left:' + (innerWidth - 10) + 'px;top:' + (innerHeight - 10) + 'px';
      document.body.appendChild(d); }""")
    for start in (item(page), page.locator(".library-status")):        # the bar's text; a selectable text
        b = start.bounding_box()
        page.mouse.move(b["x"] + 2, b["y"] + b["height"] / 2)
        page.mouse.down()
        for _ in range(8):                                             # dragged past the corner, held there
            page.mouse.move(size[0] + 40, size[1] + 40, steps=3)
            page.wait_for_timeout(50)
        page.mouse.up()
        assert page.evaluate("[scrollX, scrollY, document.scrollingElement.scrollTop, document.scrollingElement.scrollLeft]") == [0, 0, 0, 0]
    assert "Demo" not in page.evaluate("String(getSelection())")       # the item's text wasn't selected
    page.keyboard.press("Escape")


def test_a_status_items_box_its_counts_kept_current_and_a_count_opens_the_library(demo_viewer, new_page):
    page = new_page("Library")
    n = every_file(demo_viewer)
    shows(page, n)
    # the item's text: `text` with LBD's count; the tooltip holds it (the text isn't selectable)
    expect(item(page)).to_have_text("Demo: 0 starred", timeout=CALL_MS)
    expect(item(page)).to_have_attribute("title", "Demo: 0 starred\nLBD Demo · Click: its box")
    expect(page.locator(".status-bar .plugin-status", has_text="copies differ")).to_have_count(0)   # its second item: none, so hidden
    item(page).click()
    expect(item(page)).to_have_text("Demo: 0 starred ▴")
    expect(box(page)).to_contain_text("plugin · lbd-demo")
    expect(count_row(page, "Starred files")).to_have_text("Starred files0")
    expect(count_row(page, "Files without a tag")).to_have_text(f"Files without a tag{n}")
    # a count from the function's answer (it depends on its setting), and its state row
    expect(count_row(page, "More than 4 points")).to_be_visible(timeout=CALL_MS)
    expect(box(page).get_by_role("row", name="Digits shown 4")).to_be_visible()
    # its buttons: the plugin's own command and window, by their titles
    expect(box(page).get_by_role("button", name="Say hello")).to_have_attribute("title", "Runs “Say hello”")
    expect(box(page).get_by_role("button", name="Demo window")).to_have_attribute("title", "Opens the window “Demo window”")
    # Esc closes it; a second click on the item closes it; a click outside closes it
    page.keyboard.press("Escape")
    expect(box(page)).to_have_count(0)
    expect(item(page)).to_have_text("Demo: 0 starred")
    item(page).click()
    expect(box(page)).to_be_visible()
    item(page).click()
    expect(box(page)).to_have_count(0)
    item(page).click()
    page.get_by_label("Search the files").click()
    expect(box(page)).to_have_count(0)

    # a file starred in the Library: the count and the item's text follow, pushed (no timer)
    lib_row(page, "cube").click()                                      # (a.lbd's copies would be starred too)
    page.locator(".library-detail").get_by_role("button", name="Star", exact=True).click()
    expect(item(page)).to_have_text("Demo: 1 starred")
    item(page).click()
    expect(count_row(page, "Starred files")).to_have_text("Starred files1")
    # a click on a count opens the Library with that search (and closes the box)
    count_row(page, "Starred files").get_by_role("button").click()
    expect(box(page)).to_have_count(0)
    expect(page.get_by_label("Search the files")).to_have_value("is:starred")
    expect(page.locator(".library-row")).to_have_count(1)


def test_a_count_opens_the_library_from_another_page_and_a_button_runs_its_command(demo_viewer, new_page):
    page = new_page("Figure")
    expect(item(page)).to_have_text("Demo: 0 starred", timeout=CALL_MS)
    item(page).click()
    box(page).get_by_role("button", name="Say hello").click()
    expect(box(page)).to_have_count(0)
    expect(page.locator(".toast", has_text="LBD Demo: command ran")).to_be_visible(timeout=CALL_MS)
    item(page).click()
    count_row(page, "Files without a tag").get_by_role("button").click()
    expect(page.get_by_role("tab", name="Library", exact=True)).to_have_attribute("aria-selected", "true")
    expect(page.get_by_label("Search the files")).to_have_value("no:tag")
    shows_found = every_file(demo_viewer)
    expect(page.locator(".library-row")).to_have_count(shows_found)


TICKS = '''
from lbd.plugins import PluginError

asked = 0


def ticks(ctx=None):
    """Asked on its `refresh`: the first answer, then a failure (not asked again on the timer)."""
    global asked
    asked += 1
    if asked >= 2:
        raise PluginError("the ticks can't be read")
    return f"Ticks: {asked}"
'''

ITEMS = '''
[[contributions.status_items]]
name = "ticks"
title = "Ticks"
function = "PACKAGE.calls:ticks"
refresh = 10

[[contributions.status_items]]
name = "starred"
title = "Starred"
text = "Starred: {starred}"
hide_when_zero = "starred"
counts = [{ name = "starred", title = "Starred files", search = "is:starred" }]
'''


def test_refresh_asks_on_its_timer_not_after_a_failure_and_hide_when_zero(viewer, new_page, tmp_path):
    folder = make_plugin(tmp_path / "plugins", "lbd-ticks", TICKS, ITEMS, name="LBD Ticks")
    viewer.state.plugins.use_options(dev_folders=[folder])
    page = new_page("Library")
    page.clock.install()                          # the page's timers: run on by the test, not waited for
    asks = []                                     # the page's calls of the item's function
    page.on("request", lambda r: asks.append(r) if r.url.endswith("/api/plugins/lbd-ticks/call") else None)
    ticks = page.locator(".status-bar .plugin-status-item", has_text="Ticks")
    expect(ticks).to_have_text("Ticks: 1", timeout=CALL_MS)
    # `hide_when_zero`: hidden while no file is starred, shown (counted by LBD, no call) once one is
    starred = page.locator(".status-bar .plugin-status", has_text="Starred")
    expect(starred).to_have_count(0)
    lib_row(page, "cube").click()
    page.locator(".library-detail").get_by_role("button", name="Star", exact=True).click()
    expect(starred).to_have_text("Starred: 1")
    # `refresh = 10`: asked again on its timer; that call fails, and it isn't asked on the timer again
    failed = page.locator(".status-bar .plugin-status.failed")
    page.clock.run_for(10_000)
    expect(failed).to_have_text("⚠ LBD Ticks", timeout=CALL_MS)
    asked = len(asks)                             # the failed call was seen (the first may have gone before)
    assert asked >= 1
    page.clock.run_for(35_000)                    # three more periods of `refresh`: a timer would have asked
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.wait_for_timeout(300)                    # ...and its call been sent by now (React asks in an effect)
    assert len(asks) == asked, [r.post_data for r in asks]
    expect(failed).to_have_text("⚠ LBD Ticks")
    log = viewer.state.plugins.logs.files()["lbd-ticks"].read_text(encoding="utf-8")
    assert log.count("asked: status_items/ticks") == 2


PATTERN_ITEMS = '''
[[contributions.status_items]]
name = "found"
title = "Found"
text = "Found: {found}"
counts = [{ name = "found", title = "Files named cube", search = "name:/cube/" }]
'''


def test_a_count_a_pattern_couldnt_finish_shows_no_number_but_why(viewer, new_page, tmp_path, monkeypatch):
    """Safety review 1: a count whose /pattern/ left files unchecked would be too low. The bar shows
    "?" and the box ⚠, its tooltip saying why; never a number that is too low."""
    from lbd_viewer.library import LibraryIndex

    monkeypatch.setattr(LibraryIndex, "count", lambda self, q, if_free=False:
                        (None, "the pattern took too long: 3 files not checked"))
    folder = make_plugin(tmp_path / "plugins", "lbd-found", "", PATTERN_ITEMS, name="LBD Found")
    viewer.state.plugins.use_options(dev_folders=[folder])
    page = new_page("Library")
    found = page.locator(".status-bar .plugin-status", has_text="Found")
    expect(found).to_have_text("Found: ?", timeout=CALL_MS)
    found.click()
    row = page.get_by_role("dialog", name="Found").locator(".plugin-status-row", has_text="Files named cube")
    expect(row.locator(".plugin-status-count")).to_have_text("⚠")
    expect(row.locator(".plugin-status-count")).to_have_attribute(
        "title", "Not counted now: the pattern took too long: 3 files not checked. LBD counts it again shortly.")
