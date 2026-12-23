"""The first start's questions (plan 18, 18.8; plan 39): asked until answered, never closed; folders and, in the same place, where
each is kept, the edit choice for a synced folder, and the check for new versions. Settings from
before them, with folders, get only the version question."""

import re

from playwright.sync_api import expect


def first_start(page):
    return page.get_by_role("dialog", name="Welcome to LBD Viewer")


def fresh(cfg):
    """Settings as on a first start: no answers yet (the viewer fixture answers them)."""
    s = cfg.settings()
    s["first_start_done"], s["check_updates"] = False, None
    cfg._save_settings(s)


def say_where(dialog, kind):
    """Every folder in the list gets this answer."""
    expect(dialog.locator(".first-start-folders li").first).to_be_visible()
    for item in dialog.locator(".first-start-folders li").all():
        link = item.locator("button.link")
        if link.get_attribute("aria-expanded") != "true":               # (one without an answer is open: plan 44)
            link.click()
        dialog.get_by_role("radio", name=re.compile(f"^{kind}")).check()
        dialog.get_by_role("button", name="Done").click()


def add_folder(dialog, path, kind="Only on this computer"):
    """Type a folder's path, say where it is kept, add it."""
    dialog.get_by_label("A folder's path").fill(str(path))
    dialog.locator(".folder-add").get_by_role("button", name="Add…").click()
    dialog.get_by_role("radio", name=re.compile(f"^{kind}")).check()
    dialog.get_by_role("button", name="Add this folder").click()


def test_a_first_start_asks_until_answered(viewer, cfg, context):
    fresh(cfg)
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")                                       # can't be closed
    expect(dialog).to_be_visible()
    page.reload()                                                       # nor left: asked again
    expect(first_start(page)).to_be_visible()
    dialog = first_start(page)
    # the folder: the viewer's data folder is open already (the fixture); another is typed
    expect(dialog.locator(".first-start-folders li")).not_to_have_count(0)
    # where each folder is kept, said in the same place: nothing is chosen, and Next waits for it
    expect(dialog.locator(".first-start-buttons").get_by_role("button", name="Next")).to_be_disabled()
    expect(dialog).to_contain_text("Say first where")
    expect(dialog.locator(".first-start-buttons").get_by_role("button", name="Next")).to_have_attribute("title", re.compile("^Say first where"))
    for box in dialog.get_by_role("radio").all():
        expect(box).not_to_be_checked()
    expect(dialog).to_contain_text("LBD reads your files to list and search them")         # why it matters, and what each means
    expect(dialog).to_contain_text("opening one downloads it")
    say_where(dialog, "Synced with other computers")
    dialog.locator(".first-start-folders li").first.locator("button.link").click()
    # what a sync tool must do (plan 24, reminder R1), with the Help page
    expect(dialog).to_contain_text("Use a sync tool that keeps both copies")
    expect(dialog).to_contain_text("one that keeps only the newest can lose another computer's change")
    link = dialog.get_by_role("link", name="Help → Several computers")
    expect(link).to_have_attribute("href", "/docs/getting-started/several-computers.html")
    dialog.get_by_role("button", name="Done").click()
    dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    # a synced folder: the edit choice, both explained, the first one chosen
    expect(dialog).to_contain_text("power cut")
    expect(dialog.get_by_role("radio", name="In place")).to_be_checked()
    dialog.get_by_role("radio", name="Copy and swap").check()
    dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    # previews: not every file (that reads every file)
    dialog.get_by_role("radio", name="Only when I click Show preview").check()
    dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    dialog.get_by_role("radio", name="No, never go online").check()
    dialog.get_by_role("button", name="Start").click()
    expect(dialog).to_be_hidden()
    s = cfg.settings()
    assert s["first_start_done"] is True and s["check_updates"] is False
    assert s["library"]["data_file_edits"] == "copy_and_swap" and s["library"]["read_headers"] is True
    assert s["library"]["previews"] == "off" and set(cfg.folder_kinds().values()) == {"synced"}
    page.reload()
    expect(first_start(page)).to_have_count(0)


def test_a_folder_kept_online_only_is_that_folders_answer(viewer, cfg, context):
    """It switched reading off in every folder (plan 39, G15)."""
    fresh(cfg)
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    say_where(dialog, "Online only")
    dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()                  # no synced folder: no edit question
    expect(dialog.get_by_role("radio", name="Every file (in the background)")).to_be_checked()
    expect(dialog).to_contain_text("drawn only when you select them")
    dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    expect(dialog.get_by_role("radio", name="Yes, check for new versions")).to_be_checked()
    dialog.get_by_role("button", name="Start").click()
    expect(dialog).to_be_hidden()
    s = cfg.settings()
    assert s["library"]["read_headers"] is True and s["check_updates"] is True and s["library"]["previews"] == "all"
    assert s["library"]["data_file_edits"] == "in_place" and cfg.online_folders() == s["roots"]


def test_folders_are_kept_until_start_and_can_be_removed(viewer, cfg, context, tmp_path):
    fresh(cfg)
    before = cfg.settings()["roots"]
    other = tmp_path / "more data"
    other.mkdir()
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    expect(page.get_by_role("tab", name="Library")).to_have_count(0)    # nothing else runs meanwhile
    say_where(dialog, "Only on this computer")
    dialog.get_by_label("A folder's path").fill(str(other))
    dialog.locator(".folder-add").get_by_role("button", name="Add…").click()
    expect(dialog.locator(".folder-add-path")).to_have_text(str(other.resolve()))
    add = dialog.get_by_role("button", name="Add this folder")
    expect(add).to_be_disabled()                                        # not without an answer
    dialog.get_by_role("radio", name=re.compile("^Only on this computer")).check()
    add.click()
    expect(dialog.locator(".first-start-folders li")).to_have_count(len(before) + 1)
    assert cfg.settings()["roots"] == before                            # not saved yet
    for r in before:                                                    # a folder added by mistake
        dialog.get_by_role("button", name=f"Remove {r}").click()
    expect(dialog.locator(".first-start-folders li")).to_have_count(1)
    for _ in range(2):                                                  # folders, previews
        dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    dialog.get_by_role("button", name="Start").click()
    expect(dialog).to_be_hidden()
    assert [p.lower() for p in cfg.settings()["roots"]] == [str(other.resolve()).lower()]


def test_a_folder_gone_since_it_was_added_is_named_at_start(viewer, cfg, context, tmp_path):
    fresh(cfg)
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    gone = tmp_path / "missing"
    gone.mkdir()
    say_where(dialog, "Only on this computer")
    add_folder(dialog, gone)
    expect(dialog.locator(".first-start-folders li", has_text="missing")).to_be_visible()
    gone.rmdir()
    for _ in range(2):                                                  # folders, previews
        dialog.locator(".first-start-buttons").get_by_role("button", name="Next").click()
    dialog.get_by_role("button", name="Start").click()
    expect(dialog.get_by_role("alert")).to_contain_text("missing")
    expect(dialog).to_contain_text("Which folders")                     # back on the folders, to fix it
    assert cfg.settings()["first_start_done"] is False


def test_an_upgrade_gets_only_the_version_question(viewer, cfg, context):
    s = cfg.settings()
    s["check_updates"] = None                                           # folders, but not asked yet
    cfg._save_settings(s)
    page = context.new_page()
    page.goto(viewer.url)
    dialog = page.get_by_role("dialog", name="Welcome to LBD Viewer")
    expect(dialog).to_contain_text("One question")
    expect(dialog).not_to_contain_text("Which folders")
    dialog.get_by_role("radio", name="No, never go online").check()
    dialog.get_by_role("button", name="OK").click()
    expect(dialog).to_be_hidden()
    assert cfg.settings()["check_updates"] is False and cfg.settings()["first_start_done"] is True


def test_the_version_check_is_turned_on_and_off_in_about(viewer, cfg, new_page):
    from pageui import open_settings

    page = new_page("Library")
    dialog = open_settings(page, "About")
    box = dialog.get_by_label("Check for new versions online")
    expect(box).not_to_be_checked()                                     # the fixture answered no
    box.click()
    expect(box).to_be_checked()
    assert cfg.settings()["check_updates"] is True


def test_a_typed_folder_is_checked_at_once_and_may_be_in_quotes(viewer, cfg, context, tmp_path):
    """F-3113: a wrong path joined the list and was refused only at Start; Windows' "Copy as path" quotes it."""
    fresh(cfg)
    other = tmp_path / "more data"
    other.mkdir()
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    say_where(dialog, "Only on this computer")
    folders = dialog.locator(".first-start-folders li")
    expect(folders).not_to_have_count(0)
    before = folders.count()
    box = dialog.get_by_label("A folder's path")
    box.fill(str(tmp_path / "nope"))
    dialog.locator(".folder-add").get_by_role("button", name="Add…").click()
    expect(dialog).to_contain_text("not a folder")
    expect(folders).to_have_count(before)
    add_folder(dialog, f'"{other}"')
    expect(folders).to_have_count(before + 1)
    expect(folders.last.locator("span")).to_have_text(str(other.resolve()))


def two_folders(cfg, tmp_path):
    """Settings as after `lbd-view one two` on a first start: two folders, none answered."""
    fresh(cfg)
    s = cfg.settings()
    s["roots"], s["folder_kinds"] = [], []
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        s["roots"].append(str((tmp_path / name).resolve()))
    cfg._save_settings(s)
    return s["roots"]


def test_a_folder_is_shown_once_and_its_question_is_open_from_the_start(viewer, cfg, context, tmp_path):
    """Plan 44: with the question open the path stood in the list and again as its heading, like two
    folders; and Next was grey until a small link was found."""
    one, two = two_folders(cfg, tmp_path)
    page = context.new_page()
    page.goto(viewer.url)
    dialog = first_start(page)
    rows = dialog.locator(".first-start-folders li")
    question = dialog.get_by_role("group", name=f"Where {one} is kept")
    expect(question).to_be_visible()                                    # nothing to click first
    expect(rows.first.get_by_role("group", name=f"Where {one} is kept")).to_be_visible()   # in its folder's row
    expect(dialog.get_by_text(one, exact=True)).to_have_count(1)
    question.get_by_role("radio", name=re.compile("^Only on this computer")).check()
    question.get_by_role("button", name="Done").click()
    expect(dialog.get_by_role("group", name=f"Where {two} is kept")).to_be_visible()       # the next one without an answer
    say_where(dialog, "Only on this computer")
    expect(dialog.get_by_role("radio")).to_have_count(0)
    for path in (one, two):
        expect(dialog.get_by_text(path, exact=True)).to_have_count(1)                      # closed: once too
    expect(dialog.locator(".first-start-buttons").get_by_role("button", name="Next")).to_be_enabled()


def test_a_listed_folder_says_what_syncs_it_and_an_answer_given_stays(viewer, cfg, context, tmp_path):
    """Plan 44: only a folder chosen in the window was asked about; one given at the start wasn't."""
    one, two = two_folders(cfg, tmp_path)
    page = context.new_page()
    page.route("**/api/check-folder", lambda r: r.fulfill(
        json={"path": r.request.post_data_json["path"], "network": False, "sync": "Some Drive"}))
    page.goto(viewer.url)
    dialog = first_start(page)
    synced = dialog.get_by_role("radio", name=re.compile("^Synced with other computers"))
    expect(dialog).to_contain_text("your system says Some Drive syncs it")
    expect(synced).to_be_checked()
    dialog.get_by_role("radio", name=re.compile("^Only on this computer")).check()
    row = dialog.locator(".first-start-folders li").first.locator("button.link")
    row.click()                                                         # closed and opened: asked again
    row.click()
    expect(dialog).to_contain_text("your system says Some Drive syncs it")
    expect(dialog.get_by_role("radio", name=re.compile("^Only on this computer"))).to_be_checked()
