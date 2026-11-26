"""Library fixes of plan 26 (lane L), in a real browser: the selected files' panel when a search
takes them out of the list, and the other Library findings of the second whole-project check."""

from playwright.sync_api import Page, expect
from test_library_e2e import every_file, rows, shows
from test_library_labels_e2e import api_rows, detail, eventually, find, pick


def test_a_selected_file_keeps_its_labels_when_a_search_takes_it_out_of_the_list(viewer, library_files, new_page):
    """F-1208: the right side keeps the file's star and labels (and says why it isn't listed);
    several selected files keep their count and a change reaches every one."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    pick(page, "Add a tag", "kept here")
    expect(detail(page).get_by_label("Tags", exact=True)).to_contain_text("kept here")
    page.get_by_label("Search the files").fill("Rabi amplitude")          # the file leaves the list
    expect(rows(page).first).to_be_visible()
    expect(detail(page).get_by_label("Tags", exact=True)).to_contain_text("kept here")
    expect(detail(page).get_by_role("button", name="Star", exact=True)).to_be_visible()
    expect(detail(page).get_by_role("note").filter(has_text="the search leaves this file out")).to_be_visible()

    # several: one in the list, one taken out by the next search; a tag reaches both
    title = rows(page).nth(0).locator(".cell-name").inner_text().split(" · ")[0].strip()
    rows(page).nth(0).click()
    rows(page).nth(1).click(modifiers=["ControlOrMeta"])
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    page.get_by_label("Search the files").fill(f'title:"{title}"')
    expect(rows(page)).to_have_count(1)
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    expect(detail(page).get_by_role("note")).to_contain_text("in the list now")
    pick(page, "Add a tag", "both of them")
    eventually(lambda: len(api_rows(viewer, tags="both of them")), 2)


def test_one_name_rule_title_with_the_file_name_beside_and_tabs_told_apart(viewer, new_page):
    """F-1212: a title that differs from the file name has the file name beside it in the list;
    two Explore tabs of the same title show their file names."""
    import lbd

    for name in ("series 057.lbd", "series 207.lbd"):
        d = lbd.Dataset(title="Power = -10 dBm")
        d.add_axis("x", [1.0, 2.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        d.save(viewer.data / name)
    page = new_page("Library")
    page.get_by_label("Search the files").fill('"Power = -10 dBm"')
    expect(rows(page)).to_have_count(2)
    names = page.locator(".library-row .cell-name")
    expect(names.filter(has_text="series 057.lbd")).to_have_count(1)
    for k in (0, 1):
        rows(page).nth(k).dblclick()
        expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
        page.locator(".tab.active .tab-label").first.dblclick()              # kept open (not a preview tab)
        page.get_by_role("tab", name="Library", exact=True).click()
    page.get_by_role("tab", name="Explore", exact=True).click()
    labels = page.locator(".tab-label").filter(has_text="Power = -10 dBm")
    expect(labels).to_have_count(2)
    expect(labels.filter(has_text="series 057.lbd")).to_have_count(1)
    expect(labels.filter(has_text="series 207.lbd")).to_have_count(1)


def test_a_file_renamed_outside_lbd_is_followed_by_the_selected_file(viewer, new_page):
    """F-1609 (Library part): the right side follows the file to its new name (found by its id)
    and says so; it never waits for ever."""
    import os

    import lbd

    d = lbd.Dataset(title="Follow me")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    d.save(viewer.data / "gone test.lbd")
    page = new_page("Library")
    page.get_by_label("Search the files").fill('"Follow me"')
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()
    expect(detail(page).locator("h1")).to_have_text("Follow me")
    os.replace(viewer.data / "gone test.lbd", viewer.data / "renamed outside.lbd")
    note = detail(page).get_by_role("note").filter(has_text="Renamed outside LBD")
    expect(note).to_contain_text("renamed outside.lbd", timeout=20_000)
    expect(detail(page)).not_to_contain_text("waiting for the list")


def _small(viewer, name, title, meta=None, axes=True):
    import lbd

    d = lbd.Dataset(title=title)
    if axes:
        d.add_axis("f", [8e9, 6e9, 4e9], unit="Hz")
        d.add_value("y", [1.0, 2.0, 3.0], axes="f")
    else:
        d.add_value("a", 1.5)
        d.add_value("b", 2.5)
    d.meta = meta or {}
    d.save(viewer.data / name)


def test_folding_the_last_metadata_group_keeps_its_heading_in_place(viewer, new_page):
    """F-1610: at 960 px, scrolled to the end, a click on the last group's heading folds it and
    the heading stays under the pointer (within 1 px)."""
    meta = {f"group {k:02d}": {f"entry {i}": i * 1.5 for i in range(12)} for k in range(8)}
    _small(viewer, "zoo.lbd", "Metadata zoo", meta)
    page = new_page("Library")
    page.set_viewport_size({"width": 960, "height": 700})
    page.get_by_label("Search the files").fill('"Metadata zoo"')
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()
    last = detail(page).locator(".meta-group summary").last
    expect(last).to_be_visible()
    page.locator(".library-detail").evaluate("el => { el.scrollTop = el.scrollHeight }")
    before = last.bounding_box()["y"]
    last.click()
    page.wait_for_timeout(300)
    assert abs(last.bounding_box()["y"] - before) <= 1
    expect(detail(page).locator(".meta-group details").last).not_to_have_attribute("open", "")


def test_the_axes_tables_from_and_to_and_a_file_without_axes(viewer, new_page):
    """F-1605: From / To are the first and last points with a unit prefix (a decreasing axis: 8 GHz
    first); F-1608: a file of single numbers says None under Axes, with no empty table."""
    _small(viewer, "down.lbd", "Decreasing axis")
    _small(viewer, "singles.lbd", "Single numbers", axes=False)
    page = new_page("Library")
    page.get_by_label("Search the files").fill('"Decreasing axis"')
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()
    axes = detail(page).locator("h3", has_text="Axes").locator("xpath=following-sibling::table[1]")
    expect(axes.locator("td[data-label=From]")).to_have_text("8 GHz")
    expect(axes.locator("td[data-label=To]")).to_have_text("4 GHz")
    page.get_by_label("Search the files").fill('"Single numbers"')
    expect(rows(page)).to_have_count(1)
    expect(rows(page).first).to_contain_text("Single numbers")
    rows(page).first.click()
    expect(detail(page).locator("h1")).to_have_text("Single numbers")
    expect(detail(page).locator("h3", has_text="Axes").locator("xpath=following-sibling::*[1]")).to_have_text("None: single numbers only")


def test_one_pane_a_double_click_on_a_row_explores_the_file(viewer, library_files, new_page):
    """F-1801: below 900 px the selected file opens over the list only after a double-click's
    time; a double-click explores the file and its comment box never gets the second click."""
    page = new_page("Library")
    page.set_viewport_size({"width": 600, "height": 800})
    shows(page, every_file(viewer), 20_000)
    page.get_by_label("Search the files").fill("Late resonator sweep")
    expect(rows(page)).to_have_count(1)
    rows(page).first.dblclick()
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    # a single click: the file over the list, after a moment
    page.get_by_role("tab", name="Library", exact=True).click()
    if detail(page).get_by_role("button", name="← Back to the list").is_visible():
        detail(page).get_by_role("button", name="← Back to the list").click()
    rows(page).first.click()
    expect(detail(page).get_by_role("button", name="Open in Explore")).to_be_visible()
    expect(detail(page).get_by_label("Comment")).not_to_be_focused()


def test_a_comment_being_typed_is_kept_when_the_labels_change_elsewhere(viewer, library_files, new_page):
    """A comment typed in the box is never replaced by a label change from another page: the box
    keeps it, says what changed, and saves it when left (or takes the other one when asked)."""
    import httpx

    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    path = api_rows(viewer, q='"Late resonator sweep"')[0]["path"]
    box = detail(page).get_by_label("Comment")
    box.click()
    box.type("typed here, not saved yet")
    httpx.post(f"http://127.0.0.1:{viewer.port}/api/library/labels", headers={"X-LBD-Token": viewer.state.token},
               json={"paths": [path], "comment": "set on another page"}).raise_for_status()
    note = detail(page).get_by_role("status").filter(has_text="changed on another page")
    expect(note).to_contain_text("set on another page", timeout=10_000)
    expect(box).to_have_value("typed here, not saved yet")
    box.blur()
    eventually(lambda: api_rows(viewer, q='"Late resonator sweep"')[0]["comment"], "typed here, not saved yet")
    expect(note).to_have_count(0)


def test_the_column_titles_work_with_keys(viewer, library_files, new_page):
    """F-1902: Enter on a column title sorts by it (the page stays the Library), Space stars
    nothing, Shift+F10 opens the columns menu."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    rows(page).first.click()
    starred = len(api_rows(viewer, q="is:starred"))
    title = page.locator(".library-head").get_by_role("button", name="Name")
    title.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".library-head [data-col=name]")).to_have_attribute("aria-sort", "ascending")
    expect(page.locator(".library-list")).to_be_visible()                      # still the Library
    title.focus()
    page.keyboard.press("Space")
    expect(page.locator(".library-head [data-col=name]")).to_have_attribute("aria-sort", "descending")
    assert len(api_rows(viewer, q="is:starred")) == starred
    title.focus()
    page.keyboard.press("Shift+F10")
    expect(page.get_by_role("menuitem", name="Reset columns (order and widths)")).to_be_visible()


def test_a_label_boxs_heading_counts_labels_not_groups(viewer, many_labels_files, new_page):
    """F-1607: projects nested in chips and wafers ("Chip 1/Wafer 2/Die 3"): the heading counts the
    projects, not the groups they are in."""
    import httpx

    page = new_page("Library")
    head = page.locator(".library-label-tree", has_text="Project").locator(".label-tree-count").first
    expect(head).not_to_have_text("· 0", timeout=20_000)
    facets = httpx.get(f"http://127.0.0.1:{viewer.port}/api/library/facets", headers={"X-LBD-Token": viewer.state.token},
                       params={"q": ""}).json()

    def leaves(nodes):
        return sum(leaves(n["children"]) if n["children"] else 1 for n in nodes)

    def every(nodes):
        return sum(1 + every(n["children"]) for n in nodes)

    assert leaves(facets["projects"]) < every(facets["projects"])                 # (there are groups)
    expect(head).to_have_text(f"· {leaves(facets['projects'])}")


def test_the_search_rules_name_folders(viewer, library_files, new_page):
    """F-1221: the (i) rules give folder: and in: (the folder tree writes in:)."""
    page = new_page("Library")
    page.locator(".library-middle").get_by_role("button", name="Search rules").click()
    rules = page.get_by_role("dialog", name="Search rules")
    expect(rules.get_by_role("button", name="folder:2026/03", exact=True)).to_be_visible()
    rules.get_by_role("button", name='in:"D:/Data/2026"', exact=True).click()
    expect(page.get_by_label("Search the files")).to_have_value('in:"D:/Data/2026"')


def test_the_left_boxes_under_a_search_say_none_in_these_results_and_keep_a_chosen_date(viewer, library_files, new_page):
    """F-1209: an empty box under a search says so (not "No tags yet"); a chosen month the search
    leaves without files stays in the date tree, with 0, so it can be unticked there."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    pick(page, "Add a tag", "only here")
    page.get_by_label("Search the files").fill("")
    dates = page.locator(".library-dates")
    dates.get_by_role("button", name="Unfold 2026").click()
    dates.get_by_role("button", name="Mar", exact=True).click()             # date:2026-03
    expect(page.get_by_label("Search the files")).to_have_value("date:2026-03")
    page.get_by_label("Search the files").fill("date:2026-03 no-such-word-anywhere")
    expect(page.locator(".library-empty")).to_contain_text("No file matches")
    labels = page.locator(".library-labels")
    expect(labels.locator(".library-label-tree", has_text="Users")).to_contain_text("None in these results")
    expect(labels).not_to_contain_text("No users yet")
    month = dates.locator(".library-folder.active")
    expect(month).to_contain_text("Mar")
    expect(month.locator(".count")).to_have_text("0")
