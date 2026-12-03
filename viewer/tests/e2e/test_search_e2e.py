"""The Library's search in a real browser (plan 22.4): one search state, the text. The left boxes
write their parts into the search box and show the parts typed the way they write them; chips
with × under the box; the Files sidebar's search joined to the Library's; the Recent list
searched by the viewer."""

import json
import re

import httpx
import lbd
from playwright.sync_api import Page, expect


def make_files(viewer):
    """Five small files in two folders, with tags: names say what they hold."""
    files = {
        "Alpha.lbd": ("Alpha", "2026-03-14T10:00:00+00:00", ["paper"]),
        "Beta.lbd": ("Beta", "2026-03-20T10:00:00+00:00", ["paper", "draft"]),
        "Alpha and Beta.lbd": ("Alpha and Beta", "2026-04-02T10:00:00+00:00", ["old"]),
        "Inner/Gamma.lbd": ("Gamma", "2026-04-10T10:00:00+00:00", []),
        "Inner/Beta again.lbd": ("Beta again", "2025-11-01T10:00:00+00:00", ["newspaper"]),
    }
    for f in viewer.data.rglob("*.lbd"):               # the fixture's example files: only these five here
        f.unlink()
    (viewer.data / "Inner").mkdir(exist_ok=True)
    for name, (title, when, _) in files.items():
        d = lbd.Dataset(title=title, created=when)
        d.add_axis("t", [0.0, 1.0])
        d.add_value("v", [1.0, 2.0], axes="t")
        d.save(viewer.data / name)
    api = f"http://127.0.0.1:{viewer.port}/api"
    headers = {"X-LBD-Token": viewer.state.token}
    import time

    end = time.monotonic() + 20
    while httpx.get(f"{api}/library/list", headers=headers, params={"limit": 50}).json()["total"] != len(files):
        assert time.monotonic() < end, "the index didn't list the files"
        time.sleep(0.2)
    for name, (_, _, tags) in files.items():
        if tags:
            r = httpx.post(f"{api}/library/labels", headers=headers, json={"paths": [str((viewer.data / name).resolve())], "add_tags": tags})
            r.raise_for_status()
    return files


def box(page: Page):
    return page.get_by_label("Search the files")


def titles(page: Page) -> list:
    return sorted(t.split("\n")[0].removeprefix("⚠ ").removeprefix("★ ") for t in page.locator(".library-row:not(.loading) .cell-name").all_inner_texts())


def lists(page: Page, want: list):
    """The Library lists exactly these titles (waits for the list to catch up)."""
    import time

    expect(page.locator(".library-status")).to_contain_text(re.compile(rf"^{len(want)}( of \d+)? files?"))
    end = time.monotonic() + 10
    while (got := titles(page)) != sorted(want):           # (the same count may still be the last answer)
        assert time.monotonic() < end, f"lists {got}, wanted {sorted(want)}"
        time.sleep(0.1)


def tags_tree(page: Page):
    return page.locator(".library-labels").get_by_role("tree", name="Tags")


def test_words_without_and_the_tags_box_both_ways(viewer, new_page):
    make_files(viewer)
    page = new_page("Library")
    lists(page, ["Alpha", "Beta", "Alpha and Beta", "Gamma", "Beta again"])
    box(page).fill("Beta -Alpha")                                      # with B, without A
    lists(page, ["Beta", "Beta again"])
    expect(page.locator(".library-status .search-chip .chip-text")).to_have_text(["Beta", "without Alpha"])
    box(page).fill("")
    # a tick writes the quoted label; a second tag added (Ctrl+click): any of them
    tags_tree(page).get_by_role("button", name="paper", exact=True).click()
    expect(box(page)).to_have_value('tag:"paper"')
    lists(page, ["Alpha", "Beta"])
    tags_tree(page).get_by_role("button", name="old", exact=True).click(modifiers=["ControlOrMeta"])
    expect(box(page)).to_have_value('tag:"old","paper"')                 # in the list's order
    lists(page, ["Alpha", "Beta", "Alpha and Beta"])
    # the chip's × removes the part, and the box unticks
    page.get_by_role("button", name='Remove tag:"old","paper" from the search').click()
    expect(box(page)).to_have_value("")
    expect(tags_tree(page).locator(".library-folder.active")).to_have_count(0)
    # typed the way a click writes it: ticked
    box(page).fill('tag:"draft"')
    expect(tags_tree(page).locator(".library-folder.active")).to_have_text(re.compile("draft"))
    lists(page, ["Beta"])
    # unquoted, part of a name: not a tick, but a typed filter (and it finds newspaper too)
    box(page).fill("tag:pap")
    lists(page, ["Alpha", "Beta", "Beta again"])
    expect(tags_tree(page).locator(".library-folder.active")).to_have_count(0)
    expect(page.locator(".library-labels .library-label-tree", has_text="Tags").locator(".typed-filters")).to_have_text("+ 1 typed filter")
    # without: crossed out, a click takes the part away
    box(page).fill('-tag:"paper"')
    lists(page, ["Alpha and Beta", "Gamma", "Beta again"])
    crossed = tags_tree(page).locator(".folder-name.crossed")
    expect(crossed).to_have_text(re.compile("⊘ paper"))
    crossed.click()
    expect(box(page)).to_have_value("")


def test_folders_dates_and_starred_write_and_show_their_parts(viewer, new_page):
    make_files(viewer)
    page = new_page("Library")
    lists(page, ["Alpha", "Beta", "Alpha and Beta", "Gamma", "Beta again"])
    folders = page.locator(".library-folders")
    folders.get_by_role("button", name="Inner", exact=True).click()
    sub = str((viewer.data / "Inner").resolve())
    expect(box(page)).to_have_value(re.compile(r'^in:".*Inner"$'))
    lists(page, ["Gamma", "Beta again"])
    folders.get_by_role("button", name="All folders").click()
    expect(box(page)).to_have_value("")
    # a folder typed with forward slashes selects it in the tree
    box(page).fill(f'in:"{sub.replace(chr(92), "/")}"')
    expect(folders.locator(".library-folder.active")).to_contain_text("Inner")
    lists(page, ["Gamma", "Beta again"])
    box(page).fill("")
    # the date tree writes date:, a range typed is a typed filter
    dates = page.locator(".library-dates")
    dates.get_by_role("button", name="Unfold 2026").click()
    dates.get_by_role("button", name="Mar", exact=True).click()
    expect(box(page)).to_have_value("date:2026-03")
    lists(page, ["Alpha", "Beta"])
    expect(dates.locator(".library-folder.active")).to_contain_text("Mar")
    box(page).fill("date:>=2026-04")
    lists(page, ["Alpha and Beta", "Gamma"])
    expect(dates.locator(".library-folder.active")).to_have_count(0)
    expect(dates.locator(".typed-filters")).to_have_text("+ 1 typed filter")
    # ★ Starred only: is:starred, both ways
    box(page).fill("")
    starred = page.locator(".library-labels").get_by_label("★ Starred only")
    starred.check()
    expect(box(page)).to_have_value("is:starred")
    expect(page.locator(".library-status")).to_contain_text(re.compile(r"^0 of \d+ files"))
    box(page).fill("Beta")
    expect(starred).not_to_be_checked()
    box(page).fill("is:starred Beta")
    expect(starred).to_be_checked()
    starred.uncheck()
    expect(box(page)).to_have_value("Beta")


def test_old_kept_filters_read_as_the_same_text(viewer, new_page, context):
    """A browser tab's filters kept before plan 22 (separate fields) are read once as the text."""
    make_files(viewer)
    old = {"folder": None, "q": "Beta", "date": "2026-03", "sort": "date", "order": "desc", "project": "",
           "tags": ["paper"], "users": [], "starred": False, "conflicts": False}
    context.add_init_script(f"try {{ sessionStorage.setItem('lbd-library-query', {json.dumps(json.dumps(old))}) }} catch (e) {{}}")
    page = new_page("Library")
    expect(box(page)).to_have_value('date:2026-03 tag:"paper" Beta')
    lists(page, ["Beta"])
    expect(tags_tree(page).locator(".library-folder.active")).to_have_text(re.compile("paper"))


def sidebar(page: Page):
    return page.locator(".files-sidebar")


def test_the_sidebar_search_joins_the_librarys_and_recent_is_searched(viewer, new_page):
    make_files(viewer)
    page = new_page("Library")
    box(page).fill("Beta OR Gamma")
    lists(page, ["Beta", "Alpha and Beta", "Gamma", "Beta again"])
    page.get_by_role("tab", name="Explore", exact=True).click()
    sidebar(page).get_by_label("Files listed").select_option("library")
    rows = sidebar(page).locator(".files-row .files-name")
    expect(rows).to_have_count(4)
    sidebar(page).get_by_label("Search in these files").fill("-Alpha")    # (Beta OR Gamma) -Alpha
    expect(rows).to_have_count(3)
    assert sorted(rows.all_inner_texts()) == ["Beta", "Beta again", "Gamma"]
    # Recent: the files opened, searched with the same rules
    for i in range(3):
        rows.nth(i).dblclick()
    sidebar(page).get_by_label("Files listed").select_option("recent")
    recent = sidebar(page).locator(".files-row .files-name")
    expect(recent).to_have_count(3)
    sidebar(page).get_by_label("Search in these files").fill("-Gamma")
    expect(recent).to_have_count(2)
    sidebar(page).get_by_label("Search in these files").fill('tag:"paper"')
    expect(recent).to_have_count(1)
    expect(recent).to_have_text("Beta")


def test_a_mistake_is_marked_and_said_and_the_list_still_answers(viewer, new_page):
    make_files(viewer)
    page = new_page("Library")
    box(page).fill("valu:Beta")
    note = page.locator(".library-middle .search-problems")
    expect(note).to_contain_text("no field 'valu'")
    expect(note).to_contain_text("searched as plain text")
    expect(page.locator(".library-middle .search-marks mark")).to_have_text("valu:Beta")   # the part underlined
    expect(page.locator(".library-status")).to_contain_text(re.compile(r"^0 of \d+ files"))  # answered, as text
    box(page).fill("Beta")
    expect(note).to_have_count(0)


def test_suggestions_while_typing_and_the_rules_with_examples(viewer, new_page):
    make_files(viewer)
    page = new_page("Library")
    lists(page, ["Alpha", "Beta", "Alpha and Beta", "Gamma", "Beta again"])
    box(page).click()
    box(page).press_sequentially("tag:dra")
    options = page.locator(".library-middle .search-suggestions [role=option]")
    expect(options.first).to_contain_text("draft")
    box(page).press("Enter")                                           # takes the one shown first
    expect(box(page)).to_have_value(re.compile(r'^tag:"?draft"? $'))
    expect(options).to_have_count(0)
    lists(page, ["Beta"])
    # ↓ ↑ choose, Esc closes
    box(page).fill("")
    box(page).press_sequentially("is:")
    expect(options.first).to_be_visible()
    box(page).press("ArrowDown")
    expect(options.nth(1)).to_have_attribute("aria-selected", "true")
    box(page).press("Escape")
    expect(options).to_have_count(0)
    box(page).press("Escape")                                          # a second Esc keeps the search (F-509)
    expect(box(page)).to_have_value("is:")
    # ⓘ: the rules, an example click puts it in the box
    box(page).fill("")
    page.locator(".library-middle").get_by_role("button", name="Search rules").click()
    rules = page.get_by_role("dialog", name="Search rules")
    expect(rules).to_contain_text("A word is a filter only with a colon straight after it")   # plan 32.3
    rules.get_by_role("button", name="-word", exact=True).click()
    expect(box(page)).to_have_value("-word")
    expect(rules).to_have_count(0)


def test_the_sidebar_search_marks_its_mistakes_too(viewer, new_page):
    make_files(viewer)
    page = new_page("Explore")
    sidebar(page).get_by_label("Files listed").select_option("library")
    sidebar(page).get_by_label("Search in these files").fill('"Beta')
    expect(sidebar(page).locator(".search-problems")).to_contain_text("quote")
    rows = sidebar(page).locator(".files-row .files-name")
    expect(rows).to_have_count(3)                                      # read as closed at the end: "Beta"
