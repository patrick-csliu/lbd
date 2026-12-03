"""Changing one column's width without moving the others (plan 32, item 9, option B), in a real
browser: dragging a border changes only the column left of it, the room freed is at the right end
and a column added next takes it; Shift + drag trades width with the neighbour; a narrower window
takes the free room first, then every column shrinks; ← / Shift + ← on a focused border the same;
the Files sidebar's columns follow the same rule."""

import time

from playwright.sync_api import Page, expect
from test_files_sidebar_e2e import put_library, sidebar
from test_library_e2e import every_file, library_settings, shows


def titles(page: Page):
    return page.locator(".library-head [role=columnheader]")


def widths(page: Page) -> list:
    return [b["width"] for b in (titles(page).nth(i).bounding_box() for i in range(titles(page).count()))]


def free_room(page: Page) -> float:
    """The empty space after the last column, in the list's head."""
    head = page.locator(".library-head").bounding_box()
    last = titles(page).last.bounding_box()
    return head["x"] + head["width"] - (last["x"] + last["width"])


def settled(page: Page, done, timeout: float = 10.0) -> list:
    """The column widths once `done(widths)` is true (a drag is saved, then drawn from the settings)."""
    end = time.monotonic() + timeout
    while not done(ws := widths(page)):
        assert time.monotonic() < end, ws
        time.sleep(0.1)
    return ws


def head_width(page: Page) -> float:
    return page.locator(".library-head").bounding_box()["width"]


def drag_border(page: Page, i: int, dx: float, shift: bool = False) -> None:
    edge = titles(page).nth(i).locator(".col-resize").bounding_box()
    x, y = edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2
    page.mouse.move(x, y)
    if shift:
        page.keyboard.down("Shift")
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=8)
    page.mouse.up()
    if shift:
        page.keyboard.up("Shift")


def near(a: float, b: float, slack: float = 2.5) -> bool:
    return abs(a - b) <= slack


def test_a_border_changes_only_its_column_and_the_room_is_at_the_right_end(viewer, library_files, new_page):
    library_settings(viewer, columns=["name", "date", "sweep"])
    page = new_page("Library")
    page.set_viewport_size({"width": 1600, "height": 800})            # (narrower than 1280 the filters become a drawer)
    shows(page, every_file(viewer), 20_000)
    w0 = widths(page)
    assert near(free_room(page), 0)                                    # at first the columns fill the list
    tip = titles(page).first.locator(".col-resize").get_attribute("title")
    for words in ("Drag: this column's width", "Shift + drag: with its neighbour", "double-click: its own width"):
        assert words in tip, tip

    # Name 120 px narrower: Date and Sweep size keep their widths, 120 px free at the right end
    drag_border(page, 0, -120)

    w1 = settled(page, lambda ws: near(ws[0], w0[0] - 120))
    assert near(w1[1], w0[1]) and near(w1[2], w0[2]), (w0, w1)
    assert near(free_room(page), 120, 3)
    saved = library_settings(viewer)["column_widths"]
    assert near(saved["name"], w0[0] - 120, 1.5) and near(saved["date"], w0[1], 1.5)   # widths in px

    # a column added next takes that room; the others stay as they are
    titles(page).first.click(button="right")
    page.get_by_role("menuitem", name="Values").click()
    expect(titles(page)).to_have_count(4)
    w2 = settled(page, lambda ws: len(ws) == 4 and near(ws[3], 120, 3))
    assert all(near(a, b) for a, b in zip(w1, w2[:3])), (w1, w2)
    assert near(free_room(page), 0, 3)

    # Shift + drag: Name and its neighbour trade width, the others don't move
    drag_border(page, 0, 40, shift=True)
    w3 = settled(page, lambda ws: near(ws[0], w2[0] + 40))
    assert near(w3[1], w2[1] - 40) and near(w3[2], w2[2]) and near(w3[3], w2[3]), (w2, w3)

    # keys on a focused border: ← this column only; Shift + ← with its neighbour
    titles(page).first.locator(".col-resize").focus()
    page.keyboard.press("ArrowLeft")
    w4 = settled(page, lambda ws: near(ws[0], w3[0] - 10))
    assert all(near(a, b) for a, b in zip(w3[1:], w4[1:])), (w3, w4)
    assert near(free_room(page), 10, 3)
    page.keyboard.press("Shift+ArrowLeft")
    w5 = settled(page, lambda ws: near(ws[0], w4[0] - 10))
    assert near(w5[1], w4[1] + 10) and near(w5[2], w4[2]) and near(w5[3], w4[3]), (w4, w5)

    # a narrower window: the free room goes first (60 px here), then every column shrinks
    drag_border(page, 3, -50)                                         # Values 50 px narrower: 60 px free
    w6 = settled(page, lambda ws: near(ws[3], w5[3] - 50))
    room, h6 = free_room(page), head_width(page)
    assert near(room, 60, 3)
    page.set_viewport_size({"width": 1560, "height": 800})
    end = time.monotonic() + 10
    while (h7 := head_width(page)) > h6 - 5:                             # the list got narrower
        assert time.monotonic() < end, (h6, h7)
        time.sleep(0.1)
    page.wait_for_timeout(500)
    h7 = head_width(page)
    assert h6 - h7 < room                                              # (by less than the free room)
    w7 = widths(page)
    assert all(near(a, b) for a, b in zip(w6, w7)), (w6, w7)          # every column as it was
    assert near(free_room(page), room - (h6 - h7), 3)                  # the free room went
    page.set_viewport_size({"width": 1290, "height": 800})
    w8 = settled(page, lambda ws: ws[0] < w7[0] - 5)
    assert all(b < a for a, b in zip(w7, w8)), (w7, w8)               # each narrower, in proportion
    assert near(free_room(page), 0, 3)
    scroller = page.locator(".library-list")
    assert scroller.evaluate("el => el.scrollWidth <= el.clientWidth + 1")   # never scrolled sideways


def test_the_files_sidebar_columns_follow_the_same_rule(viewer, library_files, new_page):
    put_library(viewer, sidebar_layout="columns", sidebar_main="title", sidebar_fields=["date", "sweep", "size"])
    page = new_page("Explore")
    sidebar(page).get_by_label("Files listed").select_option("library")
    head = sidebar(page).locator(".files-colhead .files-colcell")
    expect(head).to_have_count(4)

    def side_widths():
        return [head.nth(i).bounding_box()["width"] for i in range(4)]

    w0 = side_widths()
    tip = head.first.locator(".col-resize").get_attribute("title")
    assert "Shift + drag: with its neighbour" in tip and "double-click: its own width" in tip, tip
    # drag: only Name, the others keep their widths
    edge = head.first.locator(".col-resize").bounding_box()
    x, y = edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y, steps=6)
    page.mouse.up()
    page.wait_for_timeout(200)
    w1 = side_widths()
    assert near(w1[0], w0[0] + 30) and all(near(a, b) for a, b in zip(w0[1:], w1[1:])), (w0, w1)
    # Shift + →: Name and Date trade 10 px
    head.first.locator(".col-resize").focus()
    page.keyboard.press("Shift+ArrowRight")
    page.wait_for_timeout(200)
    w2 = side_widths()
    assert near(w2[0], w1[0] + 10) and near(w2[1], w1[1] - 10) and near(w2[2], w1[2]), (w1, w2)
    # double-click: its own width again
    head.first.locator(".col-resize").dblclick()
    page.wait_for_timeout(200)
    assert near(side_widths()[0], 190)
