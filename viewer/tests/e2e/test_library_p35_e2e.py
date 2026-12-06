"""The Library's points of plan 35 that are LBD's own, in a real browser: the labels of several
files say where they differ (§14), and a click on the list's empty space or Esc clears the
selection (§15)."""

import httpx
from playwright.sync_api import Page, expect
from test_library_e2e import rows, shows


def detail(page: Page):
    return page.locator(".library-detail")


def label(viewer, paths, **changes):
    httpx.post(f"http://127.0.0.1:{viewer.port}/api/library/labels", headers={"X-LBD-Token": viewer.state.token},
               json={"paths": [str(p) for p in paths], **changes}).raise_for_status()


def row_of(page: Page, path):
    return page.locator(".library-row").and_(page.get_by_title(str(path), exact=True))


def select_three(viewer, page: Page):
    """curve.lbd, sweep.lbd and cube.lbd (the folder's other files are copies of curve.lbd)."""
    data = viewer.data
    row_of(page, data / "curve.lbd").click()
    row_of(page, data / "sub" / "sweep.lbd").click(modifiers=["ControlOrMeta"])
    row_of(page, data / "sub" / "deeper" / "cube.lbd").click(modifiers=["ControlOrMeta"])
    expect(detail(page)).to_contain_text("3 files selected")


def test_labels_of_several_files_say_where_they_differ(viewer, new_page):
    data = viewer.data
    curve, sweep, cube = data / "curve.lbd", data / "sub" / "sweep.lbd", data / "sub" / "deeper" / "cube.lbd"
    page = new_page("Library")
    shows(page, 6, 20_000)
    label(viewer, [curve], add_tags=["f"], star=True, comment="first", project="A")
    label(viewer, [sweep], comment="second", project="B")
    select_three(viewer, page)
    editor = detail(page).locator(".library-labels-editor")
    # the heading's ⓘ: how labels of several files work
    head = editor.locator("h3")
    expect(head).to_contain_text("Labels of 3 files")
    info = head.get_by_role("img")
    expect(info).to_have_attribute("aria-label", "You are changing the labels of 3 files at once. A change you make here goes to all 3: a tag or user you "
                                   "add is given to each, × takes it off each, Set gives each the project, and a comment you type replaces each "
                                   "file's comment. Labels you don't touch stay as each file has them.")
    # reached with Tab, its words show too (not only when pointed at)
    info.focus()
    expect(info).to_be_focused()
    assert page.evaluate("getComputedStyle(document.activeElement, '::after').content").strip('"').startswith("You are changing")
    # a tag only one file has
    chip = editor.get_by_label("Tags", exact=True).locator(".label-chip", has_text="f")
    expect(chip).to_contain_text("f · 1 of 3")
    expect(chip.locator(".chip-extra span")).to_have_attribute("title", "1 of the 3 files has it: × removes it from that file; + Add gives a tag to all 3")
    # projects that differ (A, B and none): the count, then Set with what it does
    expect(editor.get_by_label("Project", exact=True)).to_contain_text("3 different")
    expect(editor.get_by_role("button", name="Set the project")).to_have_attribute("title", "Set gives all 3 files one project")
    # the star: one of three
    expect(editor.locator(".star-line")).to_contain_text("1 of 3")
    # comments that differ: a note under the box, staying while typing
    note = editor.locator(".comment-differ")
    expect(note).to_contain_text("3 different comments · typing replaces all")
    expect(note.get_by_role("img")).to_have_attribute(
        "aria-label", "These 3 files have different comments: what you type here replaces all of them, when you leave the box.")
    editor.get_by_label("Comment", exact=True).fill("all the same")
    expect(note).to_be_visible()
    # leaving the box replaces each file's comment: the note goes, nothing else changed
    head.click()
    expect(note).to_have_count(0)
    expect(editor.get_by_label("Project", exact=True)).to_contain_text("3 different")
    expect(chip).to_contain_text("f · 1 of 3")


def test_labels_of_files_that_agree_show_no_notes(viewer, new_page):
    data = viewer.data
    page = new_page("Library")
    shows(page, 6, 20_000)
    label(viewer, [data / "curve.lbd", data / "sub" / "sweep.lbd", data / "sub" / "deeper" / "cube.lbd"],
          add_tags=["f"], comment="same", project="A", star=True)
    select_three(viewer, page)
    editor = detail(page).locator(".library-labels-editor")
    expect(editor.get_by_label("Tags", exact=True)).to_contain_text("f")
    expect(editor.get_by_label("Tags", exact=True)).not_to_contain_text("of 3")
    expect(editor.locator(".comment-differ")).to_have_count(0)
    expect(editor.locator(".labels-differ-note")).to_have_count(0)


def test_a_click_on_empty_space_or_esc_clears_the_selection(viewer, new_page):
    page = new_page("Library")
    shows(page, 6, 20_000)
    listing = page.locator(".library-list")
    empty = detail(page).get_by_role("heading", name="No file selected")
    expect(empty).to_be_visible()                       # as the list starts
    select_three(viewer, page)
    # a click on a column title sorts; it isn't empty space
    page.locator(".library-head").get_by_role("button", name="Name").click()
    expect(detail(page)).to_contain_text("3 files selected")
    # a click below the last row: no file selected
    box = listing.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] - 20)
    expect(empty).to_be_visible()
    expect(page.locator(".library-row.selected")).to_have_count(0)
    # one file, then Esc in the list
    rows(page).first.click()
    expect(empty).to_have_count(0)
    listing.press("Escape")
    expect(empty).to_be_visible()
    expect(page.locator(".library-row.selected")).to_have_count(0)
    # in Pictures too: a click beside the pictures, below them
    page.get_by_role("button", name="Pictures", exact=True).click()
    page.locator(".library-card").first.click()
    expect(empty).to_have_count(0)
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] - 20)
    expect(empty).to_be_visible()


def test_esc_closes_a_menu_first_and_leaves_the_selection(viewer, new_page):
    page = new_page("Library")
    shows(page, 6, 20_000)
    rows(page).first.click(button="right")
    menu = page.get_by_role("menu")
    expect(menu).to_be_visible()
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    expect(page.locator(".library-row.selected")).to_have_count(1)     # only the menu closed
