"""Plan 28 item 18: a drag (or a click) in a map's cuts moves a cursor along one direction only: in
the cut above the map across (x), in the cut beside it up and down (y)."""

from pageui import row
from playwright.sync_api import Page, expect
from test_explore_e2e import at, explore, frames, small_map  # noqa: F401  (fixture)
from test_reading_e2e import cursor_answer


def in_top_cut(page: Page, meta, x):
    """Page coordinates in the cut above the map at x (plot units, linear axis), half way down."""
    box = explore(page).locator(".explore-cut-top canvas").bounding_box()
    (x0, x1) = meta["xlim"]
    return box["x"] + (x - x0) / (x1 - x0) * box["width"], box["y"] + box["height"] / 2


def in_side_cut(page: Page, meta, y):
    box = explore(page).locator(".explore-cut-right canvas").bounding_box()
    (y0, y1) = meta["ylim"]
    return box["x"] + box["width"] / 2, box["y"] + box["height"] - (y - y0) / (y1 - y0) * box["height"]


def place(c):
    return c["x"], c["y"]


def last_answer(page: Page, action, quiet_ms=500):
    """Do `action`; the last /cursors answer it brings."""
    got = []

    def collect(r):
        if r.url.endswith("/cursors") and r.ok:
            got.append(r)
    page.on("response", collect)
    try:
        action()
        page.wait_for_timeout(quiet_ms)
        for _ in range(20):
            if got:
                break
            page.wait_for_timeout(200)
        seen = -1
        while seen != len(got):
            seen = len(got)
            page.wait_for_timeout(quiet_ms)
    finally:
        page.remove_listener("response", collect)
    assert got, "no cursors answer came"
    return got[-1].json()


def test_a_drag_in_a_cut_moves_the_cursor_along_it_only(small_map, new_page):
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "small_map.lbd").dblclick())
    a = cursor_answer(page, lambda: page.mouse.click(*at(page, meta, 4, 20)))
    assert place(a["cursors"][0]) == (4, 20)
    top = explore(page).locator(".explore-cut-top canvas")
    page.mouse.move(*in_top_cut(page, meta, 4))
    expect(top).to_have_css("cursor", "ew-resize")
    # the cut above: across only
    def across():
        page.mouse.move(*in_top_cut(page, meta, 4))
        page.mouse.down()
        page.mouse.move(*in_top_cut(page, meta, 15.5), steps=4)
        page.mouse.up()
    b = last_answer(page, across)
    assert place(b["cursors"][0]) == (16, 20)
    # the cut beside: up and down only
    def up():
        page.mouse.move(*in_side_cut(page, meta, 20))
        page.mouse.down()
        page.mouse.move(*in_side_cut(page, meta, 39), steps=4)
        page.mouse.up()
    expect(explore(page).locator(".explore-cut-right canvas")).to_have_css("cursor", "auto")   # not over it yet
    c = last_answer(page, up)
    assert place(c["cursors"][0]) == (16, 40)
    # a click in a cut moves it there
    d = last_answer(page, lambda: page.mouse.click(*in_top_cut(page, meta, 2.1)))
    assert place(d["cursors"][0]) == (2, 40)


def test_the_nearest_cursor_is_moved_and_a_line_moves_one_way(small_map, new_page):
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "small_map.lbd").dblclick())
    cursor_answer(page, lambda: page.mouse.click(*at(page, meta, 2, 10)))
    page.keyboard.down("Shift")
    cursor_answer(page, lambda: page.mouse.click(*at(page, meta, 16, 40)))
    page.keyboard.up("Shift")
    # near cursor 2's mark in the cut above: cursor 2 moves, cursor 1 stays
    a = last_answer(page, lambda: page.mouse.click(*in_top_cut(page, meta, 10)))
    assert place(a["cursors"][0]) == (2, 10) and place(a["cursors"][1]) == (8, 40)
    # near cursor 1's mark in the cut beside
    a = last_answer(page, lambda: page.mouse.click(*in_side_cut(page, meta, 19)))
    assert place(a["cursors"][0]) == (2, 20) and place(a["cursors"][1]) == (8, 40)
    # a vertical line moves in the cut above, and the cut beside does nothing for it
    insp = explore(page).locator(".explore-inspector")
    cursor_answer(page, lambda: insp.get_by_role("button", name="Vertical", exact=True).click())
    side = explore(page).locator(".explore-cut-right canvas")
    page.mouse.move(*in_side_cut(page, meta, 30))
    expect(side).not_to_have_css("cursor", "ns-resize")
    page.mouse.click(*in_side_cut(page, meta, 30))
    page.wait_for_timeout(600)
    a = last_answer(page, lambda: page.mouse.click(*in_top_cut(page, meta, 4.1)))
    assert a["cursors"][0]["x"] == 4 and a["cursors"][1]["x"] == 8              # cursor 1 (x 2) was nearer 4
