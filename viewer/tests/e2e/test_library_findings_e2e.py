"""What the user found in the Library (plan 28): copies that differ shown one row per copy, the
missing files panel giving way to a clicked file, the file's own facts apart from its metadata, the
grey file name after a title as an option, and a search box that grows while it has the focus."""

import re
import shutil

import lbd
from playwright.sync_api import Page, expect
from test_library_e2e import rows
from pageui import as_another_program
from test_library_labels_e2e import api_rows, detail, eventually, find, pick


def make_copies_that_differ(viewer, n: int):
    """One measurement in n places, deep folders, each copy changed after copying."""
    first = viewer.data / "a rather long folder name" / "with more folders" / "copies 0" / "copied.lbd"
    first.parent.mkdir(parents=True)
    d = lbd.Dataset(title="Copied sweep", description="original", created="2026-10-29T09:00:00+08:00")
    d.add_axis("x", [1.0, 2.0, 3.0])
    d.add_value("y", [1.0, 4.0, 9.0], axes="x")
    d.save(first)
    paths = [first]
    for i in range(1, n):
        p = viewer.data / "a rather long folder name" / "with more folders" / f"copies {i}" / "copied.lbd"
        p.parent.mkdir(parents=True)
        shutil.copy2(first, p)
        d = lbd.load(p)
        d.description = f"edited after copying, {i}"
        d.save(p)
        paths.append(p)
    return paths


def test_copies_that_differ_are_one_row_each_with_the_place_on_one_line(viewer, new_page):
    paths = make_copies_that_differ(viewer, 8)
    page = new_page("Library")
    page.get_by_label("Search the files").fill("Copied sweep")
    expect(page.locator(".library-row.conflict")).to_have_count(8, timeout=20_000)
    rows(page).first.click()
    box = detail(page).get_by_role("region", name="Copies of one measurement that differ")
    copies = box.locator(".conflict-copy")
    expect(copies).to_have_count(8)                                         # this file and every other copy
    expect(copies.first).to_contain_text("This file")
    # each place on one line, the whole path on hover; only what differs, per copy
    for i in range(8):
        place = copies.nth(i).locator(".copy-place")
        line = place.evaluate("e => parseFloat(getComputedStyle(e).lineHeight) || e.firstElementChild.getBoundingClientRect().height")
        assert place.bounding_box()["height"] < 1.6 * line
        assert place.get_attribute("title") in {str(p) for p in paths}
    expect(copies.nth(1).locator(".conflict-differs")).to_contain_text("Different: description")
    expect(copies.nth(1)).to_contain_text("The measured data is the same.")
    # the choices are still there: show another copy, or decide about this one
    other = copies.nth(1).locator(".copy-place").get_attribute("title")
    copies.nth(1).get_by_role("button", name="Show it").click()
    expect(detail(page).locator(".path-line")).to_have_attribute("title", other)
    expect(box.get_by_role("button", name="They are the same measurement")).to_be_visible()


def test_a_file_clicked_while_the_missing_files_show_is_shown(viewer, library_files, new_page):
    page = new_page("Library")
    find(page, "Late resonator sweep")
    pick(page, "Add a tag", "keep me")
    eventually(lambda: len(api_rows(viewer, tags="keep me")), 1)
    target = next(viewer.data.rglob("late resonator.lbd"))
    as_another_program(target.unlink)
    missing = page.locator(".library-labels").get_by_role("button", name=re.compile(r"Missing files: 1"))
    expect(missing).to_be_visible(timeout=15_000)
    missing.click()
    expect(detail(page)).to_contain_text("Labels of files that can't be found")
    page.get_by_label("Search the files").fill("")
    expect(rows(page).first).to_be_visible()
    rows(page).first.click()                                 # another file: shown, the panel gives way
    expect(detail(page)).not_to_contain_text("Labels of files that can't be found")
    expect(detail(page).locator(".path-line")).to_be_visible()
    # the panel opens again, and the keys move to a file the same way
    missing.click()
    expect(detail(page)).to_contain_text("Labels of files that can't be found")
    page.locator(".library-list").focus()
    page.keyboard.press("ArrowDown")
    expect(detail(page)).not_to_contain_text("Labels of files that can't be found")


def test_what_wrote_the_file_is_with_its_facts_not_its_metadata(viewer, library_files, new_page):
    page = new_page("Library")
    find(page, "Late resonator sweep")
    facts = detail(page).locator(".file-facts")
    written = facts.locator(".file-written")                 # with Created, Size, Id
    expect(written).to_contain_text("File (written by, format)")
    assert written.evaluate("e => e.open") is False
    expect(detail(page).locator(".details .file-written")).to_have_count(0)   # nothing of it under METADATA
    metadata = detail(page).locator(".details h3", has_text="Metadata")
    assert written.bounding_box()["y"] < metadata.bounding_box()["y"]
    written.locator("summary").click()
    expect(written).to_contain_text("Written by")
    expect(written).to_contain_text("file format")


def test_the_file_name_after_a_title_can_be_turned_off(viewer, library_files, new_page):
    page = new_page("Library")
    marks = page.locator(".library-row .mark-file")
    expect(marks.first).to_be_visible(timeout=20_000)            # shown by default
    other = new_page("Library")                                 # a second browser tab: the same setting
    expect(other.locator(".library-row .mark-file").first).to_be_visible(timeout=20_000)
    page.locator(".library-head").click(button="right")
    entry = page.locator(".context-menu").get_by_role("menuitem", name=re.compile("File name after the title"))
    expect(entry).to_contain_text("✓")
    entry.click()
    expect(marks).to_have_count(0)
    expect(other.locator(".library-row .mark-file")).to_have_count(0, timeout=10_000)
    assert viewer.state.config.settings()["library"]["file_beside"] is False
    page.reload()
    expect(rows(page).first).to_be_visible(timeout=20_000)
    expect(marks).to_have_count(0)
    # from the keys too (Shift+F10 on a title), and on again
    page.locator(".library-head button").first.focus()
    page.keyboard.press("Shift+F10")
    entry = page.locator(".context-menu").get_by_role("menuitem", name=re.compile("File name after the title"))
    expect(entry).not_to_contain_text("✓")
    entry.click()
    expect(marks.first).to_be_visible()


LONG = " ".join(f"word{i:02d}" for i in range(60))      # several lines in the box


def elsewhere(page: Page):
    """A click outside the search box (the grown box covers the rows under it): the right pane."""
    page.locator(".library-detail").click(position={"x": 10, "y": 10})


def test_the_search_box_grows_while_focused_and_list_pictures_sit_in_the_status_row(viewer, library_files, new_page):
    page = new_page("Library")
    expect(rows(page).first).to_be_visible(timeout=20_000)
    box = page.get_by_label("Search the files")
    # List / Pictures: at the right end of the status row, not in the search row
    switch = page.locator(".library-status-row .list-view-switch")
    expect(switch).to_be_visible()
    expect(page.locator(".library-search-row .list-view-switch")).to_have_count(0)
    before, at = box.bounding_box(), switch.bounding_box()

    box.fill(LONG)                                                          # focused: grows downward
    page.wait_for_timeout(100)
    grown = box.bounding_box()
    assert grown["height"] > 2.5 * before["height"]
    assert abs(grown["y"] - before["y"]) < 1 and abs(grown["width"] - before["width"]) < 1
    assert "\n" not in box.input_value()
    expect(page.locator(".library-status .search-chip")).to_have_count(60)       # the search is searched
    assert abs(switch.bounding_box()["y"] - at["y"]) < 1                         # notes came: it stays
    # the grown box floats over the list: one line again (a click elsewhere), the list hasn't moved
    list_top = page.locator(".library-list").bounding_box()["y"]
    elsewhere(page)
    assert abs(box.bounding_box()["height"] - before["height"]) < 1
    assert abs(page.locator(".library-list").bounding_box()["y"] - list_top) < 1
    box.click()
    # Enter makes no new line; suggestions open under the grown box
    box.evaluate("e => e.setSelectionRange(e.value.length, e.value.length)")   # the end (Ctrl+End is not that on macOS)
    box.press("Enter")
    assert "\n" not in box.input_value()
    page.keyboard.type(" is:")
    suggestions = page.get_by_role("listbox", name="Suggestions")
    expect(suggestions).to_be_visible()
    assert suggestions.bounding_box()["y"] >= box.bounding_box()["y"] + box.bounding_box()["height"] - 1
    page.keyboard.press("Escape")

    elsewhere(page)                    # a click elsewhere: one line again
    folded = box.bounding_box()
    assert abs(folded["height"] - before["height"]) < 1 and abs(folded["y"] - before["y"]) < 1
    shown = page.locator(".library-search .search-folded")
    assert shown.evaluate("e => e.scrollWidth > e.clientWidth && getComputedStyle(e).textOverflow === 'ellipsis'")
    box.click()                                                             # focused again: grown again
    assert box.bounding_box()["height"] > 2.5 * before["height"]

    elsewhere(page)
    switch.get_by_role("button", name="Pictures", exact=True).click()       # still switches
    expect(page.locator(".library-list.pictures")).to_be_visible()
    switch.get_by_role("button", name="List", exact=True).click()
    expect(page.locator(".library-list.pictures")).to_have_count(0)
