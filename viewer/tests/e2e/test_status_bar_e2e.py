"""Plan 35 §2.1: the window never scrolls as a whole (the root is fixed to the window; each part
scrolls inside itself), and the status bar's texts aren't selectable. Reproduced before the fix with
an element placed past the window's corner, as a translate extension's button beside a selection: a
drag-select past the edge scrolled the whole window by its size."""

import pytest
from playwright.sync_api import Page, expect

CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def item(page: Page):
    return page.locator(".status-bar .plugin-status")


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
