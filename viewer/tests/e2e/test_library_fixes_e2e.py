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
    rows(page).first.click()
    expect(detail(page).locator("h3", has_text="Axes").locator("xpath=following-sibling::*[1]")).to_have_text("None: single numbers only")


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
