"""The Library keeps its place (plan 29, item 1), in a real browser: scrolled to a row, that file
opened in Explore, back to the Library: the same row at the same height; a new search starts at
the top; the Pictures view keeps its own place; in a smaller window the selected file is in view."""

from playwright.sync_api import Page, expect
from test_library_e2e import every_file, rows, shows


def scroller(page: Page):
    return page.locator(".library-list")


def scroll_to(page: Page, top: int) -> None:
    scroller(page).evaluate(f"el => {{ el.scrollTop = {top}; el.dispatchEvent(new Event('scroll')); }}")
    page.wait_for_timeout(300)                     # the rows there arrive


def row_in_middle(page: Page):
    """The row in the middle of the list's window: (its name, its top on the screen)."""
    box = scroller(page).bounding_box()
    y = box["y"] + box["height"] / 2
    for i in range(rows(page).count()):
        b = rows(page).nth(i).bounding_box()
        if b and b["y"] <= y < b["y"] + b["height"]:
            return rows(page).nth(i).locator(".cell-name").inner_text(), b["y"]
    raise AssertionError("no row in the middle of the list")


def library_tab(page: Page):
    page.get_by_role("tab", name="Library", exact=True).click()
    expect(scroller(page)).to_be_visible()


def test_the_library_keeps_its_place(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    scroll_to(page, 1000)
    name, y = row_in_middle(page)
    page.locator(".library-row", has_text=name).first.dblclick()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    library_tab(page)
    expect(page.locator(".library-row", has_text=name).first).to_be_visible()
    page.wait_for_timeout(300)
    after = page.locator(".library-row", has_text=name).first.bounding_box()["y"]
    assert abs(after - y) <= 2, (y, after)
    assert scroller(page).evaluate("el => el.scrollTop") == 1000

    # a new search: from the top
    page.get_by_label("Search the files").fill("Rabi")
    expect(rows(page).first).to_be_visible()
    page.wait_for_timeout(500)
    assert scroller(page).evaluate("el => el.scrollTop") == 0
    page.get_by_role("button", name="Clear all").click()
    shows(page, every_file(viewer))

    # the Pictures view: its own place
    page.get_by_role("button", name="Pictures", exact=True).click()
    expect(page.locator(".library-card").first).to_be_visible()
    scroll_to(page, 900)
    page.get_by_role("tab", name="Explore", exact=True).click()
    library_tab(page)
    expect(page.locator(".library-card").first).to_be_visible()
    page.wait_for_timeout(500)
    assert scroller(page).evaluate("el => el.scrollTop") == 900
    page.get_by_role("button", name="List", exact=True).click()


def test_the_selected_file_is_in_view_in_a_smaller_window(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    scroll_to(page, 600)
    box = scroller(page).bounding_box()
    # the last row fully in the list's window: selected, then the window gets smaller
    last = None
    for i in range(rows(page).count()):
        b = rows(page).nth(i).bounding_box()
        if b and b["y"] + b["height"] <= box["y"] + box["height"]:
            last = i
    name = rows(page).nth(last).locator(".cell-name").inner_text()
    rows(page).nth(last).click()
    page.get_by_role("tab", name="Explore", exact=True).click()
    page.set_viewport_size({"width": 1280, "height": 500})
    library_tab(page)
    row = page.locator(".library-row", has_text=name).first
    expect(row).to_be_visible()
    page.wait_for_timeout(500)
    b, box = row.bounding_box(), scroller(page).bounding_box()
    assert box["y"] <= b["y"] and b["y"] + b["height"] <= box["y"] + box["height"] + 1, (b, box)
