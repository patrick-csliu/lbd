"""The Library workspace in a real browser (plan 8a): every data file under the open folders as
one list, with the folders and a date tree to filter, search, sortable columns that are
remembered, the keyboard, the selected file on the right, unreadable files shown with the
reason, files that appear while it is shown, and the setting for not reading headers."""

import re
import shutil

import httpx
import lbd
import mock_library
from pageui import open_settings
from playwright.sync_api import Page, expect
from test_explore_e2e import explore


def rows(page: Page):
    return page.locator(".library-row:not(.loading)")


def lib_row(page: Page, text: str):
    return page.locator(".library-row", has_text=text)


def status(page: Page):
    return page.locator(".library-status")


def shows(page: Page, n: int, timeout: int = 10_000):
    """The list shows n files, without a filter ("n files", not "k of n files")."""
    expect(status(page)).to_have_text(re.compile(rf"^{n} files"), timeout=timeout)


def every_file(viewer) -> int:
    return sum(1 for _ in viewer.data.rglob("*.lbd"))


def test_folders_dates_and_search_filter_the_list(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    shared = sum(1 for _ in (viewer.data / "Shared").rglob("*.lbd"))
    page.locator(".library-folders").get_by_role("button", name="Shared", exact=True).click()
    shows(page, shared)
    page.locator(".library-folders").get_by_role("button", name="All folders").click()
    shows(page, every_file(viewer))
    # the date tree: 2026 → Mar → 14 (in the file's own time zone: 23:30 +08:00 is still the 14th)
    dates = page.locator(".library-dates")
    dates.get_by_role("button", name="Unfold 2026").click()
    dates.get_by_role("button", name="Unfold Mar 2026").click()
    dates.get_by_role("button", name="14 Mar 2026").click()
    expect(lib_row(page, "Late resonator sweep")).to_be_visible()
    # Date is in this computer's time zone, the same moment in any other (Settings → Show dates in)
    here = page.evaluate("new Date('2026-03-14T23:30:00+08:00').toLocaleString('sv-SE').slice(0, 16)")
    expect(lib_row(page, "Late resonator sweep")).to_contain_text(here)
    expect(lib_row(page, "Late resonator sweep")).not_to_contain_text("+08")
    expect(status(page)).to_contain_text("date: 2026-03-14")                    # the date tree wrote it into the search
    expect(page.get_by_label("Search the files")).to_have_value("date:2026-03-14")
    page.get_by_role("button", name="Any date").first.click()
    # search: words in the description, a metadata value
    box = page.get_by_label("Search the files")
    box.fill("re-cooling")
    expect(status(page).locator(".search-chip .chip-text")).to_have_text("re-cooling")
    expect(status(page)).to_contain_text(re.compile(r"\d+ of \d+ files"))
    n = int(re.search(r"(\d+) of", status(page).inner_text()).group(1))
    assert 0 < n < every_file(viewer)
    box.fill("alice")                                                     # meta: operator = Alice
    expect(status(page).locator(".search-chip .chip-text")).to_have_text("alice")
    expect(rows(page).first).to_be_visible()


def test_dates_are_in_one_time_zone_or_as_written(viewer, new_page):
    """Plan 14: the same moment written in two zones shows the same; Settings changes the zone or
    shows the dates as written; the tooltip gives the other form."""
    for title, when in (("Written in UTC", "2026-03-14T15:30:00+00:00"), ("Written in Taipei", "2026-03-14T23:30:00+08:00")):
        d = lbd.Dataset(title=title, created=when)
        d.add_axis("t", [0.0, 1.0])
        d.add_value("v", [1.0, 2.0], axes="t")
        d.save(viewer.data / f"{title}.lbd")
    page = new_page("Library")
    expect(lib_row(page, "Written in UTC")).to_be_visible()
    here = page.evaluate("new Date('2026-03-14T15:30:00Z').toLocaleString('sv-SE').slice(0, 16)")
    expect(lib_row(page, "Written in UTC")).to_contain_text(here)
    expect(lib_row(page, "Written in Taipei")).to_contain_text(here)
    dialog = open_settings(page, "Library")
    dialog.get_by_label("Show dates in").select_option(label="Another time zone")
    dialog.get_by_label("Time zone", exact=True).select_option("Europe/Paris")
    page.keyboard.press("Escape")
    expect(lib_row(page, "Written in UTC")).to_contain_text("2026-03-14 16:30")
    expect(lib_row(page, "Written in Taipei")).to_contain_text("2026-03-14 16:30")
    dialog = open_settings(page, "Library")
    dialog.get_by_label("Show dates in").select_option(label="As written in the file")
    page.keyboard.press("Escape")
    expect(lib_row(page, "Written in UTC")).to_contain_text("2026-03-14 15:30")
    expect(lib_row(page, "Written in Taipei")).to_contain_text("2026-03-14 23:30")
    dialog = open_settings(page, "Library")
    dialog.get_by_label("Show dates in").select_option("local")
    page.keyboard.press("Escape")
    expect(lib_row(page, "Written in UTC").locator("[title*='in the file']")).to_have_attribute("title", re.compile(r"2026-03-14 15:30 \+00"))


def test_columns_sorting_keyboard_and_the_selected_file(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    page.get_by_role("columnheader", name=re.compile("Name")).get_by_role("button").click()
    expect(page.get_by_role("columnheader", name=re.compile("Name"))).to_have_attribute("aria-sort", "ascending")
    top = httpx.get(f"http://127.0.0.1:{viewer.port}/api/library/list", headers={"X-LBD-Token": viewer.state.token},
                    params={"sort": "name", "order": "asc", "limit": "2"}).json()["rows"]
    # (an unreadable file's name starts with ⚠)
    # (a title that differs from the file name has the file name beside it: F-1212)
    for k in (0, 1):
        main = ("⚠ " if top[k]["error"] else "") + (top[k]["title"] or top[k]["name"])
        expect(rows(page).nth(k).locator(".cell-name")).to_have_text(
            re.compile("^" + re.escape(main) + "( · " + re.escape(top[k]["name"]) + ")?$"))
    # the column menu: Values added, remembered after a reload
    page.locator(".library-head").click(button="right")
    page.locator(".context-menu").get_by_role("menuitem", name=re.compile("Values")).click()
    expect(page.get_by_role("columnheader", name=re.compile("Values"))).to_be_visible()
    page.reload()
    expect(page.get_by_role("columnheader", name=re.compile("Values"))).to_be_visible(timeout=10_000)
    # the selected file on the right: its axes
    page.get_by_label("Search the files").fill("late resonator")
    lib_row(page, "Late resonator sweep").click()
    detail = page.locator(".library-detail")
    expect(detail.locator("h1")).to_have_text("Late resonator sweep")
    expect(detail).to_contain_text("Frequency")
    expect(detail).to_contain_text("power")
    # ↓ selects the next file; Enter opens it in Explore
    page.get_by_label("Search the files").fill("")
    shows(page, every_file(viewer))
    rows(page).nth(0).click()
    first = detail.locator("h1")
    expect(first).not_to_have_text("Late resonator sweep")
    before = first.inner_text()
    page.keyboard.press("ArrowDown")
    expect(first).not_to_have_text(before)
    expect(rows(page).nth(1)).to_have_attribute("aria-selected", "true")
    page.keyboard.press("Enter")
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    expect(explore(page).locator(".tab-label")).to_have_count(1)


def test_an_unreadable_file_and_a_new_file(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    broken = lib_row(page, "broken.lbd")
    page.get_by_label("Search the files").fill("broken")
    expect(broken).to_have_class(re.compile("unreadable"))
    expect(broken).to_have_attribute("title", re.compile("Can't be read"))
    broken.click()
    expect(page.locator(".library-detail .msg-problem")).to_contain_text("can't be read")
    page.get_by_label("Search the files").fill("")
    # a file written while the Library is shown appears by itself
    d = lbd.Dataset(title="Measured just now", created="2026-10-29T10:00:00+08:00")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [3.0, 4.0], axes="x")
    d.save(viewer.data / "just now.lbd")
    expect(lib_row(page, "Measured just now")).to_be_visible(timeout=15_000)


def test_check_folders_now_says_what_it_found(viewer, new_page, tmp_path):
    """Check folders now: what it found, and a folder it couldn't read, named; how the folders
    are watched, in the status line."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    expect(status(page)).to_contain_text("New files: noticed at once")              # how the folders are watched
    page.get_by_role("button", name="Check folders now").click()
    outcome = page.get_by_role("status", name="Check folders now")
    expect(outcome).to_contain_text("Nothing new")
    other = tmp_path / "Unplugged drive"
    other.mkdir()
    httpx.post(f"http://127.0.0.1:{viewer.port}/api/roots", headers={"X-LBD-Token": viewer.state.token}, json={"path": str(other)}).raise_for_status()
    other.rmdir()
    page.get_by_role("button", name="Check folders now").click()
    expect(outcome).to_contain_text("Couldn't read")
    expect(outcome).to_contain_text("Unplugged drive")
    outcome.get_by_role("button", name="Close").click()
    expect(outcome).to_have_count(0)


def test_names_only(viewer, library_files, new_page):
    viewer.state.config.set_library({"read_headers": False})            # before the first index
    page = new_page("Library")
    expect(status(page)).to_contain_text("names only")
    shows(page, every_file(viewer), 20_000)
    page.get_by_label("Search the files").fill("late resonator")       # names only: the file name is found
    late = lib_row(page, "late resonator.lbd")                           # no title read: the file name
    expect(late.locator(".cell-date")).to_have_attribute("title", re.compile("no date of its own"))   # the file's date, greyed
    late.click()
    expect(page.locator(".library-detail")).to_contain_text("Frequency")   # read when selected ...
    # ... and its row fills in, at 23:30 Taipei time shown in this computer's time zone
    here = page.evaluate("new Date('2026-03-14T23:30:00+08:00').toLocaleString('sv-SE').slice(0, 16)")
    expect(lib_row(page, "Late resonator sweep")).to_contain_text(here, timeout=10_000)
    # on again: the details are read (the first start asks about cloud folders now, 18.8: no notice)
    viewer.state.config.set_library({"read_headers": True})
    page.reload()
    expect(status(page)).to_contain_text("files", timeout=10_000)


def test_the_panes_are_dragged_wider_and_the_sidebar_hidden(viewer, new_page):
    """The filters and the selected file are dragged at their edges (remembered after a reload);
    the sidebar's toggle is inside it while it is open and at its edge while it is closed."""
    page = new_page("Library")
    expect(rows(page).first).to_be_visible(timeout=20_000)
    left = page.locator(".library-left")
    detail = page.locator(".library-detail")
    before = (left.bounding_box()["width"], detail.bounding_box()["width"])
    for handle, dx in ((".filters-handle", 80), (".detail-handle", -100)):
        box = page.locator(handle).bounding_box()
        page.mouse.move(box["x"] + 3, 300)
        page.mouse.down()
        page.mouse.move(box["x"] + 3 + dx, 300, steps=5)
        page.mouse.up()
    after = (left.bounding_box()["width"], detail.bounding_box()["width"])
    assert after[0] > before[0] + 60 and after[1] > before[1] + 80
    page.reload()
    page.get_by_role("tab", name="Library", exact=True).click()
    expect(rows(page).first).to_be_visible()
    assert abs(left.bounding_box()["width"] - after[0]) < 2 and abs(detail.bounding_box()["width"] - after[1]) < 2
    # the toggle: in the sidebar while open, at the list's edge while closed
    left.get_by_role("button", name="Hide the sidebar").click()
    expect(left).to_be_hidden()
    page.locator(".library-middle").get_by_role("button", name="Show the sidebar").click()
    expect(left).to_be_visible()
    # the same in Explore: the Files sidebar hides with its own button, the left bar's Files icon
    # shows it again (plan 30 §3b 3a.5: the left bar replaced the tab bar's toggle)
    page.get_by_role("tab", name="Explore", exact=True).click()
    page.locator(".sidebar").get_by_role("button", name="Hide the sidebar").click()
    expect(page.locator(".sidebar")).to_be_hidden()
    page.get_by_role("navigation", name="Left side bar views").get_by_role("button", name="Files", exact=True).click()
    expect(page.locator(".sidebar")).to_be_visible()


def test_the_selected_file_fits_its_pane(viewer, new_page):
    """The selected file's pane chooses its layout by its own width: the preview and the file's
    facts side by side when wide, one column when narrow; what wrote the file is folded with its
    facts; columns empty in every row are left out of the tables."""
    page = new_page("Library")
    page.set_viewport_size({"width": 1920, "height": 1080})
    rows(page).filter(has_text="sweep").first.click(timeout=20_000)
    top = page.locator(".library-detail .file-top")
    expect(page.locator(".library-detail .file-facts")).to_contain_text("Created")
    assert top.evaluate("e => getComputedStyle(e).flexDirection") == "row"
    preview, facts = page.locator(".library-detail .file-top > .library-preview"), page.locator(".library-detail .file-facts")
    assert facts.bounding_box()["x"] > preview.bounding_box()["x"] + preview.bounding_box()["width"] - 1   # beside it
    written = page.locator(".library-detail .file-facts .file-written")
    expect(written).to_contain_text("File (written by, format)")
    assert written.evaluate("e => e.open") is False                    # folded
    page.set_viewport_size({"width": 960, "height": 1080})
    page.wait_for_timeout(300)
    assert top.evaluate("e => getComputedStyle(e).flexDirection") == "column"
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


def test_an_open_folder_is_removed_from_its_menu_after_a_question(viewer, library_files, new_page, tmp_path):
    """No × on the rows (counts line up); right-click or ⋯ → Remove from the Library… asks first,
    saying how many files leave it, and Cancel keeps it."""
    other = tmp_path / "Other data"
    other.mkdir()
    shutil.copy2(library_files["Lab data"][0], other / "copied.lbd")
    httpx.post(f"http://127.0.0.1:{viewer.port}/api/roots", headers={"X-LBD-Token": viewer.state.token}, json={"path": str(other)}).raise_for_status()
    page = new_page("Library")
    shows(page, every_file(viewer) + 1, 20_000)
    folders = page.locator(".library-folders")
    expect(folders.get_by_role("button", name=re.compile("^Remove .* from the list$"))).to_have_count(0)
    rights = {round(b["x"] + b["width"]) for b in (c.bounding_box() for c in folders.locator(".count").all()) if b}
    assert len(rights) == 1, rights                                                   # every count in one column
    row = folders.locator(".library-folder.root", has_text="Other data")
    row.click(button="right")
    page.get_by_role("menuitem", name="Remove from the Library…").click()
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("1 file leaves the Library")
    expect(dialog).to_contain_text("Nothing on disk is changed")
    expect(dialog.get_by_role("button", name="Cancel")).to_be_focused()               # Enter changes nothing
    dialog.get_by_role("button", name="Cancel").click()
    expect(row).to_be_visible()
    row.hover()
    row.get_by_role("button", name="More for Other data").click()                     # the same menu from ⋯
    page.get_by_role("menuitem", name="Remove from the Library…").click()
    page.locator("dialog").get_by_role("button", name="Remove").click()
    expect(row).to_have_count(0)
    shows(page, every_file(viewer), 20_000)
    assert (other / "copied.lbd").exists()                                             # nothing on disk changed


def library_settings(viewer, **changes):
    r = httpx.put(f"http://127.0.0.1:{viewer.port}/api/settings", headers={"X-LBD-Token": viewer.state.token}, json={"library": changes})
    r.raise_for_status()
    return r.json()["library"]


def width_near(locator, want: float, slack: float = 5, timeout: float = 10.0):
    import time

    end = time.monotonic() + timeout
    while abs((got := locator.bounding_box()["width"]) - want) > slack:
        assert time.monotonic() < end, f"width {got}, wanted about {want}"
        time.sleep(0.1)


def test_columns_are_moved_and_resized_by_dragging_their_titles(viewer, library_files, new_page):
    library_settings(viewer, columns=["star", "name", "date"])
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    titles = page.locator(".library-head [role=columnheader]")
    expect(titles).to_have_text(["★", re.compile("^Name"), re.compile("^Date")])        # the order chosen: ★ first
    # drag Date in front of Name
    date, name = titles.nth(2).bounding_box(), titles.nth(1).bounding_box()
    page.mouse.move(date["x"] + 20, date["y"] + date["height"] / 2)
    page.mouse.down()
    page.mouse.move(name["x"] + 10, name["y"] + name["height"] / 2, steps=8)
    page.mouse.up()
    expect(titles).to_have_text(["★", re.compile("^Date"), re.compile("^Name")])
    assert library_settings(viewer)["columns"] == ["star", "date", "name"]
    # a click still sorts
    titles.nth(2).get_by_role("button").click()
    expect(titles.nth(2)).to_have_attribute("aria-sort", "ascending")
    # drag Date's right edge 80 px wider; the rows follow
    before = titles.nth(1).bounding_box()["width"]
    edge = titles.nth(1).locator(".col-resize").bounding_box()
    page.mouse.move(edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2)
    page.mouse.down()
    page.mouse.move(edge["x"] + 80, edge["y"] + edge["height"] / 2, steps=8)
    page.mouse.up()
    width_near(titles.nth(1), before + 80)
    cell = rows(page).first.locator("> div").nth(1).bounding_box()
    assert abs(cell["width"] - titles.nth(1).bounding_box()["width"]) <= 1           # the rows follow
    page.reload()
    shows(page, every_file(viewer), 20_000)
    expect(titles).to_have_text(["★", re.compile("^Date"), re.compile("^Name")])     # kept
    width_near(titles.nth(1), before + 80)
    # double-click the edge: as wide as its title (its text, the sort arrow and padding), not its contents
    titles.nth(1).locator(".col-resize").dblclick()
    title = titles.nth(1).evaluate("c => c.querySelector('button').scrollWidth + parseFloat(getComputedStyle(c).paddingLeft) + parseFloat(getComputedStyle(c).paddingRight)")
    width_near(titles.nth(1), title + 2)
    # every chosen column stays shown, however far an edge is dragged (plan 28, item 14): the
    # border moves, the next column shrinks to its title's first letter, nothing hidden or scrolled
    edge = titles.nth(1).locator(".col-resize").bounding_box()
    page.mouse.move(edge["x"] + edge["width"] / 2, edge["y"] + edge["height"] / 2)
    page.mouse.down()
    page.mouse.move(edge["x"] + 3000, edge["y"] + edge["height"] / 2, steps=8)
    page.mouse.up()
    expect(titles).to_have_text(["★", re.compile("^Date"), re.compile("^Name")])
    assert 20 <= titles.nth(2).bounding_box()["width"] <= 40                          # "N" still shows
    head = page.locator(".library-head")
    assert head.evaluate("h => h.parentElement.scrollWidth <= h.parentElement.clientWidth + 1")   # no sideways scroll
    expect(page.locator(".library-head .hidden-columns")).to_have_count(0)
    # the menu: move without the mouse, and reset
    titles.nth(2).click(button="right")
    page.get_by_role("menuitem", name="Move Name to the start").click()
    expect(titles).to_have_text([re.compile("^Name"), "★", re.compile("^Date")])
    titles.first.click(button="right")
    page.get_by_role("menuitem", name="Reset columns (order and widths)").click()
    expect(titles).to_have_text([re.compile("^Name"), re.compile("^Date"), re.compile("^Sweep size")])
    assert library_settings(viewer)["column_widths"] == {}


def test_a_file_is_found_by_the_id_in_a_csv(viewer, new_page):
    """Plan 12: a line copied from a CSV's comments, pasted into the Library's search."""
    d = lbd.Dataset(title="Only one")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("v", [1.0, 2.0], axes="x")
    d.save(viewer.data / "only one.lbd")
    page = new_page("Library")
    box = page.get_by_label("Search the files")
    expect(page.locator(".library-row").filter(has_text="Only one")).to_have_count(1)
    box.fill(f"# id: {lbd.info(viewer.data / 'only one.lbd').id}")
    expect(page.locator(".library-row")).to_have_count(1)
    expect(page.locator(".library-row")).to_contain_text("Only one")
    box.fill("00000000-0000-7000-8000-000000000000")
    expect(page.locator(".library-empty")).to_contain_text("No file with this id in the open folders")


def test_a_variable_sweep_s_table_counts_per_step(viewer, values_files, new_page):
    """16.42 and 16.40: the Values & axes table of a variable sweep: the value's real axes and its
    shape in steps; the inner axis counts its points per step and says what it depends on."""
    page = new_page("Library")
    page.get_by_label("Search the files").fill("triangle")
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()
    detail = page.locator(".library-detail")
    expect(detail.locator("td[data-label='Axes']", has_text="A, B")).to_have_count(1)
    expect(detail.locator("td[data-label='Shape']").first).to_contain_text("steps ×")
    expect(detail.locator("td[data-label='Points']", has_text="per step")).to_have_count(1)
    expect(detail.locator("td[data-label='Label']", has_text="variable sweep: depends on A")).to_have_count(1)
