"""Seeded random runs on the Library page (random_walk.py): every check-2 fixture file listed,
searched with good and broken texts, filtered, sorted, selected and walked with the keys, shown as
rows and as pictures. After every step the shared oracles hold.

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import pytest
from random_walk import Walk, change_a_control, click_a_button, fixtures, press_a_key, seeds, steps, write_files

pytestmark = pytest.mark.slow

# Searches a user types: fields with units, metadata, patterns, and mistakes the page must explain.
SEARCHES = ["unit:Hz", "unit:dBm", "series looks", "meta.T_mK:<20", "meta.Ω_load:50", "name:/R0/", "R1",
            "(unit:V OR unit:K) AND -loud", "date:2026", "points:>1000", "AND", "meta.:5", '"unclosed', ""]


def select_a_file(walk):
    rows = walk.page.locator(".library-row:not(.loading)")
    if not rows.count():
        return None
    k = walk.rng.randrange(rows.count())
    rows.nth(k).click()
    return rows.nth(k).inner_text().splitlines()[0][:60]


def search(walk):
    text = walk.pick(SEARCHES)
    box = walk.page.get_by_label("Search the files")
    box.fill(text)
    box.press("Enter")
    return repr(text)


def sort_by_a_column(walk):
    heads = walk.page.get_by_role("columnheader").get_by_role("button")
    if not heads.count():
        return None
    k = walk.rng.randrange(heads.count())
    name = heads.nth(k).inner_text()
    heads.nth(k).click()
    return name


def filter_by_a_box(walk):
    return change_a_control(walk, ".library-left")


def walk_the_list_by_keys(walk):
    rows = walk.page.locator(".library-row:not(.loading)")
    if not rows.count():
        return None
    return press_a_key(walk, ["ArrowDown", "ArrowUp", "End", "Home", "PageDown"], rows.first)


def rows_or_pictures(walk):
    middle = walk.page.locator(".library-middle")
    buttons = middle.locator("button[aria-pressed]")
    if not buttons.count():
        return None
    k = walk.rng.randrange(buttons.count())
    buttons.nth(k).click()
    return buttons.nth(k).get_attribute("title")


def hide_or_show_the_sidebar(walk):
    return click_a_button(walk, walk.page.locator(".library-left, .library-middle"), ["Hide the sidebar", "Show the sidebar"])


ACTIONS = [(4, select_a_file), (4, search), (2, sort_by_a_column), (3, filter_by_a_box),
           (2, walk_the_list_by_keys), (1, rows_or_pictures), (1, hide_or_show_the_sidebar)]


# Every fixture file but R22 until F-1302 is fixed: R22 (its metadata has a group with an entry
# named "array") can break the selected file's panel, so a seed that reaches it fails, and whether
# it does depends on timing (seed 2 always did, seed 4 once). The case runs on its own below
# (test_library_with_R22); when that test passes, add R22 back here.
FILES = [fid for fid in fixtures.FILES if fid != "R22"]


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5]))
def test_library(seed, viewer, new_page, request):
    write_files(viewer.data, FILES)
    page = new_page("Library")
    page.locator(".library-row:not(.loading)").first.wait_for()       # the Library has read the folder
    walk = Walk(page, seed, steps(), request.node.nodeid)
    walk.settle()
    walk.run(ACTIONS)


@pytest.mark.xfail(strict=True, reason="F-1302, plan 26")
def test_library_with_R22(viewer, new_page, request):
    """Seed 2 with every fixture file, up to the step where it met R22 (11 steps; it did so in
    every run): a search, the list sorted by name, End. The selected file's panel takes R22's group
    `det: {array: "A3", gain: 2}` for a large array's summary: "Cannot read properties of undefined
    (reading 'join')" (F-1302)."""
    write_files(viewer.data)
    page = new_page("Library")
    page.locator(".library-row:not(.loading)").first.wait_for()
    walk = Walk(page, 2, 11, request.node.nodeid)
    walk.settle()
    walk.run(ACTIONS)
