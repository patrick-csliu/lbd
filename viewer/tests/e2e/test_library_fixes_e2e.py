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
    title = rows(page).nth(0).locator(".cell-name").inner_text().strip()
    rows(page).nth(0).click()
    rows(page).nth(1).click(modifiers=["ControlOrMeta"])
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    page.get_by_label("Search the files").fill(f'title:"{title}"')
    expect(rows(page)).to_have_count(1)
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    expect(detail(page).get_by_role("note")).to_contain_text("in the list now")
    pick(page, "Add a tag", "both of them")
    eventually(lambda: len(api_rows(viewer, tags="both of them")), 2)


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
