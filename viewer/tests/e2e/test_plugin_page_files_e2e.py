"""Plan 35 §11: a plugin page's Files view, with LBD's test plugin (tests/plugins/lbd-demo,
`demo_viewer`), whose "Demo page" declares `files_list = "folders"`:
- it opens on Folders the first time; then the user's choice on that page is kept, apart from
  Explore's and Figure's;
- with Folders turned off, one line says so, with the way to Settings → Files sidebar;
- the Library selection and Starred list data files only; Folders and Recent the page's kinds;
- `empty_folders = "hide"` (a copy of the plugin): a folder shows once LBD finds a file of the page's
  kinds in it or below it; a file added later shows its folder."""

import shutil

from conftest import DEMO_PLUGIN
from pageui import row
from playwright.sync_api import Page, expect

PAGE = "Demo page"


def page_button(page: Page):
    return page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name=PAGE)


def sidebar(page: Page):
    return page.locator(".files-sidebar")


def offered(page: Page):
    return sidebar(page).locator(".files-scope option")


def test_the_page_opens_on_folders_and_keeps_its_own_choice(demo_viewer, new_page):
    (demo_viewer.data / "run.demo.txt").write_text("demo", encoding="utf-8")
    page = new_page("Explore")
    scope = sidebar(page).get_by_label("Files listed")
    scope.select_option("library")                                            # Explore: the Library selection
    page_button(page).click()
    expect(scope).to_have_value("folders")                                    # files_list = "folders"
    expect(row(page, "run.demo.txt")).to_be_visible()
    scope.select_option("recent")                                             # the page's own choice
    page.get_by_role("tab", name="Explore", exact=True).click()
    expect(scope).to_have_value("library")                                    # Explore keeps its own
    page_button(page).click()
    expect(scope).to_have_value("recent")                                     # and the page its own


def test_with_folders_off_one_line_says_where_to_turn_it_on(demo_viewer, new_page):
    (demo_viewer.data / "run.demo.txt").write_text("demo", encoding="utf-8")
    demo_viewer.state.config.set_library({"sidebar_scopes": ["library"]})
    page = new_page("Library")
    page_button(page).click()
    note = sidebar(page).get_by_role("note")
    expect(note).to_have_text("This page lists its files in Folders, which is off: Settings → Files sidebar.")
    expect(sidebar(page).locator(".files-filters")).to_be_visible()           # it opens on what is offered
    note.get_by_role("button", name="Settings → Files sidebar").click()
    dialog = page.get_by_role("dialog", name="Settings")
    dialog.get_by_label("Folders").check()
    page.keyboard.press("Escape")
    expect(note).to_have_count(0)                                             # the line goes once Folders is on
    expect(sidebar(page).get_by_label("Files listed")).to_have_value("folders")
    expect(row(page, "run.demo.txt")).to_be_visible()


def test_the_library_selection_and_starred_list_data_files_only(demo_viewer, new_page):
    (demo_viewer.data / "run.demo.txt").write_text("demo", encoding="utf-8")
    page = new_page("Library")
    page_button(page).click()
    expect(row(page, "run.demo.txt")).to_be_visible()                         # Folders: the page's kinds
    expect(offered(page)).to_have_text(["Library selection", "Folders", "Starred", "Recent"])
    sidebar(page).get_by_label("Files listed").select_option("library")
    expect(sidebar(page).locator(".files-row:not(.loading)").first).to_be_visible()
    expect(sidebar(page).locator(".files-row", has_text="demo")).to_have_count(0)


HIDING = 'file_kinds = [".demo.txt"]\nempty_folders = "hide"'


def hiding_plugin(tmp_path):
    """A copy of LBD's test plugin whose page lists only its own kind and hides the folders without it."""
    copy = tmp_path / "lbd-demo"
    shutil.copytree(DEMO_PLUGIN, copy, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    toml = next(copy.rglob("lbd-plugin.toml"))
    text = toml.read_text(encoding="utf-8")
    old = 'file_kinds = ["lbd", "image", ".demo.txt"]'
    assert old in text
    toml.write_text(text.replace(old, HIDING, 1), encoding="utf-8")
    return copy


def test_hidden_empty_folders_show_once_a_file_of_its_kinds_is_found(demo_viewer, new_page, tmp_path):
    demo_viewer.state.plugins.use_options(dev_folders=[hiding_plugin(tmp_path)])
    data = demo_viewer.data
    (data / "tables" / "old").mkdir(parents=True)
    (data / "tables" / "old" / "run.demo.txt").write_text("demo", encoding="utf-8")
    (data / "nothing").mkdir()
    page = new_page("Library")
    page_button(page).click()
    # without "lbd": only Folders and its own Recent
    expect(offered(page)).to_have_text(["Folders", "Recent"])
    expect(row(page, "tables")).to_be_visible()                               # holds one, two folders down
    expect(page.get_by_text("Looking through folders…")).to_have_count(0)     # done looking
    for gone in ("sub", "nothing", "curve.lbd"):                              # data files only / nothing: hidden
        expect(row(page, gone)).to_have_count(0)
    row(page, "tables").click()
    expect(row(page, "old")).to_be_visible()
    row(page, "old").click()
    expect(row(page, "run.demo.txt")).to_be_visible()
    # a file of its kinds added later: its folder shows when LBD looks again (every ten seconds)
    (data / "sub" / "deeper" / "new.demo.txt").write_text("demo", encoding="utf-8")
    expect(row(page, "sub")).to_be_visible(timeout=25_000)
