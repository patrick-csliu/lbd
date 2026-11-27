"""The Library's filter lists in a real browser (plan 28 items 7 and 8): one rule in every list. A
click chooses one entry, Ctrl+click (⌘ on macOS) adds or takes away one, Shift+click chooses the
range from the last clicked to this one in the order the list shows, Ctrl+Shift+click adds that
range. The chosen entries of a list are one part of the search, joined by OR; typed that way, the
list marks them."""

import re
import time

import httpx
import lbd
from playwright.sync_api import Page, expect

from test_search_e2e import box, lists, make_files, tags_tree

ADD = ["ControlOrMeta"]
RANGE = ["Shift"]
ADD_RANGE = ["ControlOrMeta", "Shift"]


def more_files(viewer):
    """The five files of test_search_e2e, and one more in each of two more folders: Other, Zeta."""
    make_files(viewer)
    for folder, title, when in (("Other", "Delta", "2026-01-05T10:00:00+00:00"), ("Zeta", "Epsilon", "2025-06-01T10:00:00+00:00")):
        (viewer.data / folder).mkdir(exist_ok=True)
        d = lbd.Dataset(title=title, created=when)
        d.add_axis("t", [0.0, 1.0])
        d.add_value("v", [1.0, 2.0], axes="t")
        d.save(viewer.data / folder / f"{title}.lbd")
    api = f"http://127.0.0.1:{viewer.port}/api"
    headers = {"X-LBD-Token": viewer.state.token}
    end = time.monotonic() + 20
    while httpx.get(f"{api}/library/list", headers=headers, params={"limit": 50}).json()["total"] != 7:
        assert time.monotonic() < end, "the index didn't list the files"
        time.sleep(0.2)


EVERY = ["Alpha", "Beta", "Alpha and Beta", "Gamma", "Beta again", "Delta", "Epsilon"]


def marked(tree, names: list):
    """The list marks exactly these entries (by their names, in the order shown)."""
    expect(tree.locator(".library-folder.active .folder-name")).to_have_text(names)


def test_folders_ctrl_shift_and_typed_or(viewer, new_page):
    more_files(viewer)
    page = new_page("Library")
    lists(page, EVERY)
    folders = page.locator(".library-folders")
    root = viewer.data.name
    name = lambda n: folders.get_by_role("button", name=n, exact=True)  # noqa: E731
    # a click: one folder; Ctrl+click adds one, the list marks both, the search has both joined by OR
    name("Inner").click()
    expect(box(page)).to_have_value(re.compile(r'^in:"[^"]*Inner"$'))
    name("Zeta").click(modifiers=ADD)
    expect(box(page)).to_have_value(re.compile(r'^in:"[^"]*Inner" OR in:"[^"]*Zeta"$'))
    marked(folders, ["Inner", "Zeta"])
    lists(page, ["Gamma", "Beta again", "Epsilon"])
    # Ctrl+Shift+click: the range from Zeta (last clicked) to Other added to Inner
    name("Other").click(modifiers=ADD_RANGE)
    expect(box(page)).to_have_value(re.compile(r'^in:"[^"]*Inner" OR in:"[^"]*Other" OR in:"[^"]*Zeta"$'))
    marked(folders, ["Inner", "Other", "Zeta"])
    # Ctrl+click takes one away
    name("Other").click(modifiers=ADD)
    marked(folders, ["Inner", "Zeta"])
    # Shift+click: the range from the last clicked (Other) to the open folder, in the order shown
    name(root).click(modifiers=RANGE)
    marked(folders, [root, "Inner", "Other"])
    lists(page, EVERY)
    # beside other words the OR is in brackets; a plain click chooses one again
    box(page).fill("Beta")
    lists(page, ["Beta", "Alpha and Beta", "Beta again"])
    name("Zeta").click()
    expect(box(page)).to_have_value(re.compile(r'^Beta in:"[^"]*Zeta"$'))
    name("Inner").click(modifiers=ADD)
    expect(box(page)).to_have_value(re.compile(r'^Beta \(in:"[^"]*Inner" OR in:"[^"]*Zeta"\)$'))
    marked(folders, ["Inner", "Zeta"])
    lists(page, ["Beta again"])
    name("Other").click(modifiers=ADD)
    expect(box(page)).to_have_value(re.compile(r'^Beta \(in:"[^"]*Inner" OR in:"[^"]*Other" OR in:"[^"]*Zeta"\)$'))
    name("Other").click()
    expect(box(page)).to_have_value(re.compile(r'^Beta in:"[^"]*Other"$'))
    # All folders clears them
    folders.get_by_role("button", name="All folders").click()
    expect(box(page)).to_have_value("Beta")
    marked(folders, ["All folders"])
    # typed as OR: the list marks both (and lists the files of both)
    inner, other = (str((viewer.data / f).resolve()) for f in ("Inner", "Other"))
    box(page).fill(f'in:"{inner}" OR in:"{other}"')
    marked(folders, ["Inner", "Other"])
    lists(page, ["Gamma", "Beta again", "Delta"])


def test_dates_ranges_and_ors(viewer, new_page):
    more_files(viewer)
    page = new_page("Library")
    lists(page, EVERY)
    dates = page.locator(".library-dates")
    entry = lambda n: dates.get_by_role("button", name=n, exact=True)  # noqa: E731
    dates.get_by_role("button", name="Unfold 2026").click()
    # Shift+click from Apr to Mar: written as a range, both marked
    entry("Apr").click()
    entry("Mar").click(modifiers=RANGE)
    expect(box(page)).to_have_value("date:2026-03..2026-04")
    marked(dates, ["Apr", "Mar"])
    lists(page, ["Alpha", "Beta", "Alpha and Beta", "Gamma"])
    # Ctrl+click Jan: no file between, still a range
    entry("Jan").click(modifiers=ADD)
    expect(box(page)).to_have_value("date:2026-01..2026-04")
    # Ctrl+click takes Mar away: files lie between, so any of them
    entry("Mar").click(modifiers=ADD)
    expect(box(page)).to_have_value("date:2026-04,2026-01")
    marked(dates, ["Apr", "Jan"])
    lists(page, ["Alpha and Beta", "Gamma", "Delta"])
    # days: the insides of unfolded months count in the order shown
    dates.get_by_role("button", name="Unfold Apr 2026").click()
    dates.get_by_role("button", name="Unfold Mar 2026").click()
    entry("10 Apr 2026").click()
    expect(box(page)).to_have_value("date:2026-04-10")
    entry("14 Mar 2026").click(modifiers=ADD)
    expect(box(page)).to_have_value("date:2026-04-10,2026-03-14")
    lists(page, ["Alpha", "Gamma"])
    # Ctrl+Shift+click: the range from 14 Mar (last clicked) to Jan added
    entry("Jan").click(modifiers=ADD_RANGE)
    expect(box(page)).to_have_value("date:2026-04-10,2026-03-14,2026-01")
    marked(dates, ["10", "14", "Jan"])
    # Shift+click: that range alone, a range of dates
    entry("Jan").click(modifiers=RANGE)
    expect(box(page)).to_have_value("date:2026-01..2026-03-14")
    marked(dates, ["14", "Jan"])
    lists(page, ["Alpha", "Delta"])
    # typed: an OR of days, and a range, are marked in the tree
    box(page).fill("date:2026-03-20 OR date:2026-04-02")
    marked(dates, ["2", "20"])
    lists(page, ["Beta", "Alpha and Beta"])
    box(page).fill("date:2026-03-14..2026-04-02")
    marked(dates, ["2", "20", "14"])
    expect(dates.locator(".typed-filters")).to_have_count(0)
    # Any date clears them
    dates.get_by_role("button", name="Any date").click()
    expect(box(page)).to_have_value("")


def test_tags_ctrl_shift_and_typed_or(viewer, new_page):
    more_files(viewer)
    page = new_page("Library")
    lists(page, EVERY)
    tags = tags_tree(page)
    tag = lambda n: tags.get_by_role("button", name=n, exact=True)  # noqa: E731
    expect(tags.locator(".label-name")).to_have_text(["draft", "newspaper", "old", "paper"])
    tag("draft").click()
    tag("old").click(modifiers=RANGE)
    expect(box(page)).to_have_value('tag:"draft","newspaper","old"')
    lists(page, ["Beta", "Alpha and Beta", "Beta again"])
    tag("newspaper").click(modifiers=ADD)
    expect(box(page)).to_have_value('tag:"draft","old"')
    expect(tags.locator(".library-folder.active .label-name")).to_have_text(["draft", "old"])
    # Ctrl+Shift+click: newspaper (last clicked) to paper, added
    tag("paper").click(modifiers=ADD_RANGE)
    expect(box(page)).to_have_value('tag:"draft","newspaper","old","paper"')
    # a click chooses one
    tag("paper").click()
    expect(box(page)).to_have_value('tag:"paper"')
    lists(page, ["Alpha", "Beta"])
    # typed as OR: both marked
    box(page).fill('tag:"paper" OR tag:"old"')
    expect(tags.locator(".library-folder.active .label-name")).to_have_text(["old", "paper"])
    lists(page, ["Alpha", "Beta", "Alpha and Beta"])
    # a click there writes the list's own part in its place
    tag("draft").click(modifiers=ADD)
    expect(box(page)).to_have_value('tag:"draft","old","paper"')
