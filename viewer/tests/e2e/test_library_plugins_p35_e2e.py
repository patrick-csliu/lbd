"""The Library's plugin points of plan 35, in a real browser, with LBD's test plugin
(tests/plugins/lbd-demo, as with `--plugin-dev`):

- §12: the selected file's actions are one quiet group, **Actions**: a line per plugin, its name
  small and grey, its buttons side by side; after about 4 lines the rest fold under "+ N more",
  remembered in the browser.
- §13: the status line's note names the plugin and has **Show…**: a list of the files a converter
  takes (folder, plugin, **Convert to .lbd…** one or all; a double-click opens one read-only in
  Explore); LBD offers **Convert to .lbd…** by itself in a file's right-click menu (once, also when
  the plugin adds its own); with several converters the dialog asks which; Explore's read-only note
  has a **Convert to .lbd…** button. The Library lists .lbd files only, and without plugins it is as
  before."""

from pageui import menu, row, toast
from playwright.sync_api import Page, expect
from plugin_helpers import make_plugin
from test_library_e2e import every_file, lib_row, shows

DEMO = "LBD Demo"
CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)
TABLE = "# demo-table 1\n# created 2026-01-02T03:04:05+00:00\n0 1.5\n1 2.5\n2 4.0\n"
NOTE = "1 file can be converted to .lbd (LBD Demo)."


def detail(page: Page):
    return page.locator(".library-detail")


def actions(page: Page):
    return detail(page).get_by_role("group", name="Actions")


def note(page: Page):
    return page.locator(".library-convertible")


def file_action(n: int) -> str:
    return (f'\n[[contributions.file_actions]]\nname = "act{n}"\ntitle = "Act {n}"\nfunction = "PACKAGE.calls:act"\n'
            f'  [contributions.file_actions.parameters.path]\n  x-lbd-kind = "file"\n  title = "The file"\n')


def test_the_selected_files_actions_are_one_quiet_group(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    group = actions(page)
    expect(group).to_be_visible()
    expect(group.locator(".label-name")).to_have_text("Actions")
    line = group.get_by_role("group", name=DEMO)                        # a line per plugin, named small and grey
    expect(line.locator(".plugin-action-name")).to_have_text(DEMO)
    expect(line.get_by_role("button", name="Fit this file…")).to_be_visible()
    expect(detail(page).locator(".plugin-box")).to_have_count(0)        # no cards
    expect(group.get_by_role("button", name="Convert to .lbd…")).to_have_count(0)   # no converter takes .lbd files


def test_after_about_four_lines_the_rest_fold_and_it_is_remembered(demo_viewer, tmp_path, new_page):
    extra = [make_plugin(tmp_path / "plugins", f"lbd-more{k}", "def act(ctx, path):\n    return 'ran'\n",
                         file_action(k), name=f"More {k}") for k in range(1, 6)]
    from conftest import DEMO_PLUGIN

    demo_viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN, *extra])
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    group = actions(page)
    expect(group.locator(".plugin-action-line")).to_have_count(4)      # 6 plugins: 4 lines shown
    more = group.get_by_role("button", name="+ 2 more")                 # the 2 actions of the 2 lines folded
    expect(more).to_be_visible()
    # the plugins' order is Settings → Plugins' (by id), each plugin's actions in its manifest's
    expect(group.locator(".plugin-action-name")).to_have_text([DEMO, "More 1", "More 2", "More 3"])
    more.click()
    expect(group.locator(".plugin-action-line")).to_have_count(6)
    page.reload()
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    expect(actions(page).locator(".plugin-action-line")).to_have_count(6)   # remembered in this browser
    actions(page).get_by_role("button", name="Fewer").click()
    expect(actions(page).locator(".plugin-action-line")).to_have_count(4)


def test_the_note_names_the_plugin_and_shows_the_files_to_convert(demo_viewer, new_page):
    data = demo_viewer.data
    (data / "sub" / "run 1.demo.txt").write_text(TABLE, encoding="utf-8")
    page = new_page("Library")
    shows(page, every_file(demo_viewer))                                 # the Library lists .lbd files only
    expect(note(page)).to_contain_text(NOTE, timeout=CALL_MS)
    note(page).get_by_role("button", name="Show…").click()
    listing = page.get_by_role("dialog", name="Files that can be converted to .lbd")
    item = listing.get_by_role("listitem").filter(has_text="run 1.demo.txt")
    expect(item).to_contain_text(str(data / "sub"))                     # its folder
    expect(item).to_contain_text(DEMO)                                   # the plugin that takes it
    item.get_by_role("button", name="Convert to .lbd…").click()
    ask = page.get_by_role("dialog", name="Convert run 1.demo.txt to .lbd")
    expect(ask).to_be_visible()
    ask.get_by_role("button", name="Convert").click()
    expect(toast(page, "1 file written")).to_be_visible(timeout=CALL_MS)
    expect(note(page)).to_have_count(0, timeout=CALL_MS)                # converted: the note goes
    expect(lib_row(page, "run 1.lbd")).to_be_visible()


def test_a_double_click_in_the_list_opens_the_file_read_only_in_explore(demo_viewer, new_page):
    (demo_viewer.data / "run 1.demo.txt").write_text(TABLE, encoding="utf-8")
    page = new_page("Library")
    expect(note(page)).to_contain_text(NOTE, timeout=CALL_MS)
    note(page).get_by_role("button", name="Show…").click()
    listing = page.get_by_role("dialog", name="Files that can be converted to .lbd")
    listing.get_by_role("listitem").filter(has_text="run 1.demo.txt").dblclick()
    expect(listing).to_have_count(0)
    expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
    inspector = page.locator(".explore-inspector")
    inspector.get_by_role("tab", name="Labels").click()
    said = inspector.locator(".read-only-labels")
    expect(said).to_contain_text("opened read-only through LBD Demo", timeout=CALL_MS)
    said.get_by_role("button", name="Convert to .lbd…").click()          # E: converted from Explore's note
    expect(page.get_by_role("dialog", name="Convert run 1.demo.txt to .lbd")).to_be_visible()


def test_lbd_offers_convert_once_in_the_right_click_menu(demo_viewer, new_page):
    (demo_viewer.data / "run.demo.txt").write_text(TABLE, encoding="utf-8")
    page = new_page("Library")
    page.get_by_role("navigation", name="Settings pages").get_by_role("button", name="Demo page").click()
    row(page, "run.demo.txt").click(button="right")
    # LBD's own, and lbd-demo's file action naming its converter adds nothing twice
    expect(menu(page, "Convert to .lbd…")).to_have_count(1)
    menu(page, "Convert to .lbd…").click()
    expect(page.get_by_role("dialog", name="Convert run.demo.txt to .lbd")).to_be_visible()
    page.keyboard.press("Escape")
    row(page, "curve.lbd").click(button="right")                          # no converter takes .lbd files
    expect(menu(page, "Convert to .lbd…")).to_have_count(0)


SECOND = '''
[[contributions.converters]]
name = "other_table"
title = "Other table"
suffixes = [".demo.txt"]
function = "PACKAGE.calls:convert"
'''


def test_with_several_converters_the_dialog_asks_which(demo_viewer, tmp_path, new_page):
    from conftest import DEMO_PLUGIN

    other = make_plugin(tmp_path / "plugins", "lbd-other", "def convert(ctx, path):\n    return []\n", SECOND, name="Other")
    demo_viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN, other])
    (demo_viewer.data / "run.demo.txt").write_text(TABLE, encoding="utf-8")
    page = new_page("Library")
    expect(note(page)).to_contain_text("1 file can be converted to .lbd (LBD Demo, Other).", timeout=CALL_MS)
    page.get_by_role("navigation", name="Settings pages").get_by_role("button", name="Demo page").click()
    row(page, "run.demo.txt").click(button="right")
    expect(menu(page, "Convert to .lbd…")).to_have_count(1)
    menu(page, "Convert to .lbd…").click()
    ask = page.get_by_role("dialog", name="Convert run.demo.txt to .lbd")
    expect(ask.get_by_label("Converter")).to_contain_text("Demo text table (LBD Demo)")
    expect(ask.get_by_label("Converter")).to_contain_text("Other table (Other)")


def test_without_plugins_nothing_says_files_can_be_converted(viewer, new_page):
    (viewer.data / "run.demo.txt").write_text(TABLE, encoding="utf-8")
    page = new_page("Library")
    shows(page, every_file(viewer))
    lib_row(page, "a.lbd").click()
    expect(actions(page)).to_have_count(0)
    expect(note(page)).to_have_count(0)
    expect(page.locator(".library-status")).not_to_contain_text("converted")
