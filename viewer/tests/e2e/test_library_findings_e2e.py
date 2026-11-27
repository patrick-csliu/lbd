"""What the user found in the Library (plan 28): copies that differ shown one row per copy, the
missing files panel giving way to a clicked file, the file's own facts apart from its metadata, the
grey file name after a title as an option, and a search box that grows while it has the focus."""

import shutil

import lbd
from playwright.sync_api import Page, expect
from test_library_e2e import rows
from test_library_labels_e2e import detail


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
    expect(copies.nth(1).locator(".conflict-differs")).to_contain_text("differs in description")
    # the choices are still there: show another copy, or decide about this one
    other = copies.nth(1).locator(".copy-place").get_attribute("title")
    copies.nth(1).get_by_role("button", name="Show it").click()
    expect(detail(page).locator(".path-line")).to_have_attribute("title", other)
    expect(box.get_by_role("button", name="They are the same measurement")).to_be_visible()
