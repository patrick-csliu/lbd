"""Labels in the Library, in a real browser (plan 8b): star, project, users, tags and a comment on
one or several files; the label trees filter the list and search finds labels; copies of one
measurement share labels; copies that differ are explained and resolved; a file duplicated as a
new measurement; labels whose file disappeared are listed as missing and discarded."""

import re
import shutil

import httpx
import lbd
from pageui import as_another_program
from playwright.sync_api import Page, expect
from test_library_e2e import every_file, lib_row, rows, shows, status


def detail(page: Page):
    return page.locator(".library-detail")


def eventually(get, want, timeout=10.0):
    """Wait until get() returns `want` (the index and the page catch up within seconds)."""
    import time

    end = time.monotonic() + timeout
    while (got := get()) != want:
        assert time.monotonic() < end, f"still {got!r}, wanted {want!r}"
        time.sleep(0.2)


def api_rows(viewer, **params):
    return httpx.get(f"http://127.0.0.1:{viewer.port}/api/library/list", headers={"X-LBD-Token": viewer.state.token},
                     params={"limit": "500", **params}).json()["rows"]


def find(page: Page, text: str):
    """Search for `text` and select the one row found."""
    page.get_by_label("Search the files").fill(text)
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()


def pick(page: Page, button: str, label: str):
    """Open a label picker in the right column, type a label and choose it."""
    detail(page).get_by_role("button", name=button).click()
    box = detail(page).get_by_role("combobox", name="Label", exact=True)
    box.fill(label)
    box.press("Enter")


def test_labels_on_one_and_several_files_filter_and_search(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    detail(page).get_by_role("button", name="Star", exact=True).click()      # the ☆ in front of the title
    expect(rows(page).first).to_contain_text("★")
    expect(detail(page).get_by_role("button", name="Starred (click: unstar)")).to_be_visible()
    pick(page, "Add a tag", "flux/bias")
    expect(detail(page).get_by_label("Tags", exact=True)).to_contain_text("flux › bias")
    pick(page, "Set the project", "Qubit A/Device 3")
    expect(detail(page).get_by_label("Project", exact=True)).to_contain_text("Qubit A › Device 3")
    pick(page, "Add a user", "Lab A/Qubit team/Patrick")
    comment = detail(page).get_by_label("Comment")
    comment.fill("punch-out seen at high power")
    comment.blur()
    eventually(lambda: [r["comment"] for r in api_rows(viewer, q="punch-out") if r["comment"]], ["punch-out seen at high power"])

    # the label trees on the left filter the list (a parent includes its children)
    page.get_by_label("Search the files").fill("")
    shows(page, every_file(viewer))
    tags = page.locator(".library-labels").get_by_role("tree", name="Tags")
    tags.get_by_role("button", name="flux", exact=True).click()
    expect(status(page)).to_contain_text(re.compile(r"^1 of \d+ files"))
    tags.get_by_role("button", name="flux", exact=True).click()                   # again: cleared
    page.locator(".library-labels").get_by_role("tree", name="Project").get_by_role("button", name="Qubit A", exact=True).click()
    expect(rows(page)).to_have_count(1)
    expect(page.get_by_label("Search the files")).to_have_value('project:"Qubit A"')        # the tick wrote its part
    page.get_by_role("button", name='Remove project:"Qubit A" from the search').click()   # its chip × unticks it
    page.locator(".library-labels").get_by_label("★ Starred only").check()
    expect(rows(page)).to_have_count(1)
    page.locator(".library-labels").get_by_label("★ Starred only").uncheck()
    page.get_by_label("Search the files").fill("seen at high power")              # the comment is searched
    expect(rows(page)).to_have_count(1)

    # several files at once: Ctrl+click, Space stars them, a tag on both
    page.get_by_label("Search the files").fill("Rabi amplitude")
    expect(rows(page).nth(1)).to_be_visible()
    rows(page).nth(0).click()
    rows(page).nth(1).click(modifiers=["ControlOrMeta"])
    expect(detail(page).locator("h1")).to_have_text("2 files selected")
    page.keyboard.press("Space")
    expect(rows(page).nth(0)).to_contain_text("★")
    expect(rows(page).nth(1)).to_contain_text("★")
    pick(page, "Add a tag", "both")
    eventually(lambda: len(api_rows(viewer, tags="both")), 2)


def make_copies(viewer):
    a, b = viewer.data / "copies A", viewer.data / "copies B"
    a.mkdir()
    b.mkdir()
    d = lbd.Dataset(title="Copied sweep", description="original", created="2026-10-29T09:00:00+08:00")
    d.add_axis("x", [1.0, 2.0, 3.0])
    d.add_value("y", [1.0, 4.0, 9.0], axes="x")
    d.save(a / "copied.lbd")
    shutil.copy2(a / "copied.lbd", b / "copied.lbd")                             # a backup elsewhere
    return a / "copied.lbd", b / "copied.lbd"


def test_copies_share_labels_and_copies_that_differ_are_explained(viewer, library_files, new_page):
    first, second = make_copies(viewer)
    page = new_page("Library")
    page.get_by_label("Search the files").fill("Copied sweep")
    expect(rows(page)).to_have_count(2, timeout=20_000)
    expect(rows(page).first).to_contain_text("2 copies")
    rows(page).first.click()
    expect(detail(page).get_by_role("note", name="Copies")).to_contain_text("an identical copy; labels are shared")
    pick(page, "Add a tag", "shared")
    eventually(lambda: sorted(len(r["tags"]) for r in api_rows(viewer, q="Copied sweep")), [1, 1])   # both

    # one copy edited after copying: both rows warn, the box explains
    d = lbd.load(second)
    d.description = "edited after copying"
    d.save(second)
    expect(page.locator(".library-row.conflict")).to_have_count(2, timeout=15_000)
    expect(page.locator(".library-conflicts")).to_contain_text("look like copies of each other but differ")
    rows(page).first.click()
    box = detail(page).get_by_role("region", name="Copies of one measurement that differ")
    expect(box).to_contain_text("hidden identity")
    expect(box.locator(".conflict-differs")).to_contain_text("description")
    box.get_by_role("button", name="They are the same measurement").click()
    expect(page.locator(".library-row.conflict")).to_have_count(0, timeout=10_000)

    # changed again: asked again; this time it becomes a separate measurement (loaded again: the
    # viewer wrote labels into it meanwhile, and a save over a changed file keeps both, plan 24)
    d = lbd.load(second)
    d.description = "edited once more"
    d.save(second)
    expect(page.locator(".library-row.conflict")).to_have_count(2, timeout=15_000)
    page.locator(".library-row.conflict").first.click()
    detail(page).get_by_role("button", name="Make this a new measurement").click()
    page.locator(".confirm-dialog").get_by_role("button", name="Make it a new measurement").click()
    expect(page.locator(".library-row.conflict")).to_have_count(0, timeout=10_000)
    assert lbd.info(first).id != lbd.info(second).id


def test_duplicate_as_new_measurement_and_missing_labels(viewer, library_files, new_page):
    first, _ = make_copies(viewer)
    page = new_page("Library")
    page.get_by_label("Search the files").fill("Copied sweep")
    expect(rows(page)).to_have_count(2, timeout=20_000)
    lib_row(page, "Copied sweep").first.click(button="right")
    page.locator(".context-menu").get_by_role("menuitem", name="Duplicate as new measurement").click()
    expect(rows(page)).to_have_count(3, timeout=10_000)
    copies = [p for p in viewer.data.rglob("copied (copy).lbd")]
    assert len(copies) == 1 and lbd.info(copies[0]).parent_id == lbd.info(first).id

    # a labelled file deleted outside LBD: its labels are listed as missing, then discarded
    page.get_by_label("Search the files").fill("Late resonator sweep")
    expect(rows(page)).to_have_count(1)
    rows(page).first.click()
    pick(page, "Add a tag", "keep me")
    eventually(lambda: len(api_rows(viewer, tags="keep me")), 1)
    target = next(viewer.data.rglob("late resonator.lbd"))
    as_another_program(target.unlink)               # once its labels are written into it
    missing = page.locator(".library-labels").get_by_role("button", name=re.compile(r"Missing files: 1"))
    expect(missing).to_be_visible(timeout=15_000)
    missing.click()
    panel = detail(page)
    expect(panel).to_contain_text("late resonator.lbd")
    expect(panel).to_contain_text("tag keep me")
    panel.get_by_role("button", name="Discard").click()
    page.locator(".confirm-dialog").get_by_role("button", name="Discard").click()
    expect(missing).to_have_count(0, timeout=10_000)


def test_labels_are_made_given_by_dragging_moved_and_renamed(viewer, library_files, new_page):
    """The label headings show even before any file has one; + New makes a label kept without a
    file; files dragged onto it get it; a label dragged onto another moves into it; the menu
    renames it on every file. Each asks first, saying how many files it changes."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    tags = page.locator(".library-tree[aria-label='Tags']")
    expect(page.locator(".library-label-tree", has_text="Tags")).to_contain_text("No tags yet")
    def new_tag(name):
        page.get_by_role("button", name="New tags").click()
        page.locator("dialog input").fill(name)
        page.locator("dialog").get_by_role("button", name="Make it").click()
        expect(tags.locator(".library-folder", has_text=name)).to_be_visible()
    new_tag("cooldown-7")
    expect(tags.locator(".library-folder", has_text="cooldown-7").locator(".count")).to_have_text("0")
    # two files dragged onto it
    rows(page).nth(1).click()
    rows(page).nth(2).click(modifiers=["Shift"])
    rows(page).nth(1).drag_to(tags.locator(".library-folder", has_text="cooldown-7"))
    expect(page.locator("dialog h3")).to_have_text('Give the tag "cooldown-7" to 2 files?')
    page.locator("dialog").get_by_role("button", name="Give the tag").click()
    # (identical copies of those files elsewhere share their labels: the count can be more)
    expect(tags.locator(".library-folder", has_text="cooldown-7").locator(".count")).not_to_have_text("0")
    # moved into another tag by dragging
    new_tag("fridge")
    tags.locator(".library-folder", has_text="cooldown-7").drag_to(tags.locator(".library-folder", has_text="fridge"))
    expect(page.locator("dialog")).to_contain_text(re.compile(r'it becomes "fridge/cooldown-7" on \d+ files'))
    page.locator("dialog").get_by_role("button", name="Move").click()
    # renamed with the menu, the label inside it following
    expect(tags.get_by_role("button", name="Unfold fridge")).to_be_visible()      # it holds cooldown-7 now
    tags.locator(".library-folder", has_text="fridge").first.click(button="right")
    page.get_by_role("menuitem", name="Rename…").click()
    expect(page.locator("dialog")).to_contain_text(re.compile(r"renamed on \d+ files, with the labels inside it"))
    page.locator("dialog input").fill("fridge 2")
    page.locator("dialog").get_by_role("button", name="Rename").click()
    tags.get_by_role("button", name="Unfold fridge 2").click()
    expect(tags.locator(".library-folder", has_text="cooldown-7")).to_be_visible()
    page.get_by_label("Search the files").fill("fridge 2/cooldown-7")            # labels are searched
    expect(status(page)).not_to_contain_text("0 of")


def test_a_label_picker_closes_on_a_click_elsewhere_and_on_escape(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    picker = page.get_by_role("dialog", name="Pick a label")
    add_tag = detail(page).get_by_role("button", name="Add a tag")
    add_tag.click()
    expect(picker).to_be_visible()
    page.locator(".library-list").click(position={"x": 5, "y": 5})                  # elsewhere
    expect(picker).to_have_count(0)
    detail(page).get_by_role("button", name="Set the project").click()
    expect(picker).to_be_visible()
    picker.get_by_role("button", name="Close").focus()                               # the focus off the text box
    page.keyboard.press("Escape")
    expect(picker).to_have_count(0)
    expect(detail(page).get_by_role("button", name="Set the project")).to_be_focused()
    expect(page.locator(".library-row[aria-selected=true]")).not_to_have_count(0)        # the file stays selected
    add_tag.click()
    expect(picker).to_be_visible()
    add_tag.click()                                                                  # the button toggles it
    expect(picker).to_have_count(0)


def test_labels_are_one_pill_each_with_the_x_inside(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    long_tag = "quality/redo/" + "a very long tag about the averages and the attenuation in the line " * 2
    pick(page, "Add a tag", "flux/bias")
    pick(page, "Add a tag", long_tag.strip())
    chips = detail(page).get_by_label("Tags", exact=True).locator(".label-chip")
    expect(chips).to_have_count(2)                                                    # two tags, two pills
    heights = set()
    for i in range(2):
        chip, x = chips.nth(i).bounding_box(), chips.nth(i).locator(".chip-x").bounding_box()
        assert chip["x"] <= x["x"] and x["x"] + x["width"] <= chip["x"] + chip["width"] + 0.5   # the × inside its pill
        heights.add(round(chip["height"]))
    assert len(heights) == 1                                                          # the long one stays one line
    expect(chips.nth(1)).to_have_attribute("title", " › ".join(long_tag.strip().split("/")))
    expect(chips.nth(1).locator(".chip-text")).to_contain_text("…")                   # shortened in the middle


def test_the_label_sections_fold_and_line_up(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    pick(page, "Add a tag", "flux/bias")
    pick(page, "Add a tag", "noise")
    side = page.locator(".library-left")
    tags_head = side.get_by_role("button", name=re.compile(r"^Tags · \d+$"))
    expect(tags_head).to_have_attribute("aria-expanded", "true")
    tree = side.get_by_role("tree", name="Tags")
    tree.get_by_role("button", name="noise", exact=True).click()                      # chosen: a filter
    tags_head.click()                                                                  # fold the tags away
    expect(tree).to_have_count(0)
    expect(side.locator(".label-tree-chosen .label-chip")).to_have_text(re.compile("noise"))   # the filter still shows
    page.reload()
    expect(page.locator(".library-left").get_by_role("button", name=re.compile(r"^Tags · \d+$"))).to_have_attribute("aria-expanded", "false")
    page.locator(".library-left").get_by_role("button", name=re.compile(r"^Tags · \d+$")).click()
    expect(page.locator(".library-left").get_by_role("tree", name="Tags")).to_be_visible()
    # every count ends at the same x (once the sidebar has settled)
    def rights():
        boxes = (c.bounding_box() for c in page.locator(".library-dates .count, .library-labels .library-folder .count").all())
        return {round(b["x"] + b["width"]) for b in boxes if b}
    eventually(lambda: len(rights()), 1)


def test_project_users_and_tags_are_under_labels(viewer, library_files, new_page):
    """Plan 14: indented under the heading, with no line above them like a section's."""
    page = new_page("Library")
    page.set_viewport_size({"width": 1600, "height": 900})
    shows(page, every_file(viewer), 20_000)
    heading = page.locator(".library-labels .panel-head h2")
    title = page.locator(".label-tree-title").first
    expect(title).to_be_visible()
    assert title.locator(".fold-mark").bounding_box()["x"] > heading.bounding_box()["x"]
    assert page.locator(".library-label-tree").first.evaluate("e => getComputedStyle(e).borderTopStyle") == "none"


def test_the_label_pop_out_stays_inside_the_pane(viewer, library_files, new_page):
    """Plan 14: the box opens at the right edge of the window: it moves left, the pane doesn't scroll."""
    page = new_page("Library")
    page.set_viewport_size({"width": 1920, "height": 1080})
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    pane = detail(page)
    for button in ("Set the project", "Add a user", "Add a tag"):
        pane.get_by_role("button", name=button).click()
        box = page.locator(".label-picker")
        expect(box).to_be_visible()
        edge = pane.bounding_box()
        b = box.bounding_box()
        assert b["x"] + b["width"] <= edge["x"] + edge["width"] and b["x"] >= edge["x"]
        assert pane.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollLeft === 0")
        page.keyboard.press("Escape")
        expect(box).to_have_count(0)


def test_long_label_lists_are_typed_into_never_scrolled(viewer, many_labels_files, new_page):
    """Hundreds of users and tags: each level shows at most 12 (then Show N more), Find a label
    narrows the trees, and the New and Move dialogs and the pickers take a typed path with at
    most 8 suggestions of the next level, instead of a list of every label."""
    page = new_page("Library")
    side = page.locator(".library-left")
    users = side.get_by_role("tree", name="Users")
    expect(users.get_by_role("button", name="Lab A", exact=True)).to_be_visible(timeout=20_000)
    users.get_by_role("button", name="Unfold Lab A").click()
    users.get_by_role("button", name="Unfold Lab A/Qubit team").click()
    expect(users.get_by_role("button", name=re.compile(r"^Show \d+ more…$"))).to_be_visible()    # not all of them
    # Find a label
    side.get_by_label("Find a label").fill("TWPA")
    tags = side.get_by_role("tree", name="Tags")
    expect(tags).to_contain_text("TWPA")
    expect(users.locator(".library-folder")).to_have_count(0)
    side.get_by_label("Find a label").fill("")
    # the sticky heading: scrolled into the tags, their heading is at the top of the sidebar
    tags.get_by_role("button", name=re.compile(r"^Show \d+ more…$")).last.click()      # all the top-level tags
    side.evaluate("e => e.scrollTop = e.scrollHeight")
    head = side.locator(".label-tree-head", has_text="Tags")
    assert abs(head.bounding_box()["y"] - side.bounding_box()["y"]) < 4
    # New user: a typed path, the next level only
    side.get_by_role("button", name="New users").click()
    dialog = page.locator("dialog")
    expect(dialog.locator("select")).to_have_count(0)                                 # no list of every group
    box = dialog.get_by_role("combobox")
    box.fill("Lab A/")
    options = dialog.get_by_role("option")
    expect(options).to_have_count(5)                                                   # Lab A's teams
    expect(options.first).to_contain_text("Lab A ›")
    box.fill("Lab A/Qu")
    box.press("Tab")                                                                   # into the Qubit team
    expect(box).to_have_value("Lab A/Qubit team/")
    assert options.count() <= 8
    expect(dialog.get_by_text(re.compile(r"and \d+ more: keep typing"))).to_be_visible()
    box.press_sequentially("Dana Z.")
    expect(dialog).to_contain_text("A new user under Lab A › Qubit team.")
    dialog.get_by_role("button", name="Make it").click()
    expect(users.get_by_role("button", name="Dana Z.", exact=True)).to_be_visible()
    # Move into: the same box
    users.locator(".library-folder", has_text="Dana Z.").click(button="right")
    page.get_by_role("menuitem", name="Move into…").click()
    box = page.locator("dialog").get_by_role("combobox")
    expect(box).to_have_value("Lab A/Qubit team/")
    box.fill("Lab B/Theory")
    expect(page.locator("dialog")).to_contain_text('It becomes "Lab B › Theory › Dana Z."')
    page.locator("dialog").get_by_role("button", name="Move").click()
    expect(page.locator("dialog")).to_have_count(0)
    # a picker: Used most first, a long label one line
    find(page, "Late resonator sweep")
    detail(page).get_by_role("button", name="Add a tag").click()
    picker = page.get_by_role("dialog", name="Pick a label")
    expect(picker).to_contain_text("Used most")
    assert picker.get_by_role("option").count() <= 8
    picker.get_by_role("combobox").fill("very long tag")
    option = picker.get_by_role("option").first
    assert option.bounding_box()["height"] < 34                                      # one line


def test_labels_are_written_into_the_data_file_a_moment_after_an_edit(viewer, library_files, new_page):
    """Plan 17: a star given in the Library is in the .lbd file about 2 s later, and the file's
    version stays the same for the page (nothing open on it is read again)."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    find(page, "Late resonator sweep")
    path = next(r["path"] for r in api_rows(viewer) if r["title"] == "Late resonator sweep")
    version = httpx.get(f"http://127.0.0.1:{viewer.port}/api/file", headers={"X-LBD-Token": viewer.state.token},
                        params={"path": path}).json()["version"]
    detail(page).get_by_role("button", name="Star", exact=True).click()
    expect(rows(page).first).to_contain_text("★")
    eventually(lambda: bool((lbd.labels(path) or lbd.Labels()).star), True)
    after = httpx.get(f"http://127.0.0.1:{viewer.port}/api/file", headers={"X-LBD-Token": viewer.state.token},
                      params={"path": path}).json()["version"]
    assert after == version
    expect(detail(page).locator(".library-labels-note")).to_have_count(0)


def test_a_change_that_waits_its_turn_says_so_and_a_refusal_says_it_was_not_made(viewer, new_page, monkeypatch):
    """Another program holding the folder's labels (the server slowed here): after a second the
    Library says it is saving; a change refused in the end says it was not made, and why."""
    import threading

    from lbd_viewer import labels

    real_update, go_on = labels.update, threading.Event()

    def slow_update(*args, **kwargs):                  # waits its turn, then saves
        go_on.wait(20)
        return real_update(*args, **kwargs)
    monkeypatch.setattr(labels, "update", slow_update)
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    rows(page).first.click()
    detail(page).get_by_role("button", name="Star", exact=True).click()
    expect(status(page)).to_contain_text("Saving labels…")
    go_on.set()
    expect(status(page)).not_to_contain_text("Saving labels…")
    expect(rows(page).first).to_contain_text("★")

    def busy(folder, *args, **kwargs):                 # still busy after the wait: refused
        raise labels.LabelsError(f"The labels in {folder} were not changed: another LBD program was changing "
                                 "them and didn't finish within 15 s. Try again in a moment.")
    monkeypatch.setattr(labels, "update", busy)
    detail(page).get_by_role("button", name=re.compile("Starred")).click()
    expect(page.locator(".toast.error")).to_contain_text("were not changed: another LBD program")
    expect(rows(page).first).to_contain_text("★")


def test_project_users_and_tags_line_up_with_starred_only(viewer, library_files, new_page):
    """18.1: their fold arrows sit in the column of Starred only's checkbox, their icons in its
    star's, so they read as its equals, not as items inside it."""
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    places = page.evaluate("""() => {
        const left = e => Math.round(e.getBoundingClientRect().left);
        const box = [...document.querySelectorAll('input[type=checkbox]')].find(e => e.closest('label')?.textContent.includes('Starred only'));
        const text = [...box.closest('label').childNodes].find(n => n.nodeType === 3);
        const r = document.createRange(); r.setStart(text, 0); r.setEnd(text, 1);
        return {box: left(box), star: Math.round(r.getBoundingClientRect().left),
                titles: [...document.querySelectorAll('.label-tree-title')].filter(t => t.querySelector('svg')).map(t => [left(t.querySelector('.fold-mark')), left(t.querySelector('svg'))])};
    }""")
    assert len(places["titles"]) == 3
    for twisty, icon in places["titles"]:
        assert abs(twisty - places["box"]) <= 1 and abs(icon - places["star"]) <= 2, places
