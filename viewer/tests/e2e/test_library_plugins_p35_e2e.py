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

from pageui import app_menu, menu, row, toast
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


def test_the_selected_files_actions_are_one_line_under_its_head(demo_viewer, new_page):
    """Plan 36 D: above the labels and the comment, every button one size, no "…" in their names."""
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    group = actions(page)
    expect(group.get_by_role("button", name="Fit this file", exact=True)).to_be_visible()
    top = group.bounding_box()
    labels = detail(page).locator(".library-labels-rows").bounding_box()
    head = detail(page).locator(".file-head-bar").bounding_box()
    assert head["y"] + head["height"] <= top["y"] and top["y"] + top["height"] <= labels["y"]
    boxes = [b.bounding_box() for b in group.get_by_role("button").all() if b.is_visible()]
    assert len({(round(b["y"]), round(b["height"])) for b in boxes}) == 1               # one line, one size
    assert not [t for t in group.get_by_role("button").all_inner_texts() if "…" in t]
    expect(group.get_by_role("button", name="Convert to .lbd")).to_have_count(0)        # no converter takes .lbd files


def many(demo_viewer, tmp_path, n):
    from conftest import DEMO_PLUGIN

    extra = [make_plugin(tmp_path / "plugins", f"lbd-more{k}", "def act(ctx, path):\n    return 'ran'\n",
                         file_action(k), name=f"More {k}") for k in range(1, n + 1)]
    demo_viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN, *extra])


def test_with_many_plugins_the_actions_stay_one_line_and_a_star_puts_one_on_it(demo_viewer, tmp_path, new_page):
    """F-3022: 5 plugins took 326 px. Starred ones show, else the two used last; All lists every one by
    plugin, with a search from ten on."""
    many(demo_viewer, tmp_path, 8)                                     # 3 of the demo's and 8
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    group = actions(page)
    every = group.get_by_role("button", name="All (11)")
    expect(every).to_be_visible()
    assert group.bounding_box()["height"] < 34
    every.click()
    listing = page.get_by_role("dialog", name="All actions")
    expect(listing.get_by_role("region")).to_have_count(9)             # a part per plugin, named
    search = listing.get_by_role("searchbox", name="Find an action")
    search.fill("more 7")
    expect(listing.get_by_role("region")).to_have_count(1)
    title = listing.get_by_role("region", name="More 7").locator(".actions-entry").inner_text()
    listing.get_by_role("button", name=f"Star {title}").click()
    page.keyboard.press("Escape")
    expect(listing).to_have_count(0)
    shown = group.locator(".fit-item:not(.fit-out)")
    expect(shown).to_have_text([title])                                # the starred one only
    page.reload()
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    expect(actions(page).locator(".fit-item:not(.fit-out)")).to_have_text([title])      # remembered in this browser
    # the right-click menu: the starred one, the others by plugin in one submenu
    lib_row(page, "a.lbd").click(button="right")
    expect(menu(page, title)).to_be_visible()
    menu(page, "Plugin actions").click()
    expect(page.locator(".context-menu .context-menu").first.get_by_role("menuitem")).to_have_count(9)


def test_an_action_used_from_the_list_is_on_the_line_next_time(demo_viewer, tmp_path, new_page):
    many(demo_viewer, tmp_path, 3)
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    lib_row(page, "a.lbd").click()
    actions(page).get_by_role("button", name="All (6)").click()
    entry = page.get_by_role("dialog", name="All actions").get_by_role("region", name="More 3").locator(".actions-entry")
    title = entry.inner_text()
    entry.click()
    expect(toast(page, "ran")).to_be_visible(timeout=CALL_MS)
    expect(actions(page).locator(".fit-item").first).to_have_text(title)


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
    page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name="Demo page").click()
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
    page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name="Demo page").click()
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


def test_convert_all_uses_the_converter_of_each_file_and_shows_the_new_files(demo_viewer, tmp_path, new_page):
    """F-3212: one converter was asked for all, and the other plugins' files were left out. F-3223: the
    new files are named, and shown in the Library."""
    from conftest import DEMO_PLUGIN

    code = """
        import lbd
        def convert(ctx, path):
            d = lbd.Dataset(title="other")
            d.add_value("v", 1.0)
            return d
    """
    other = make_plugin(tmp_path / "plugins", "lbd-other", code, SECOND.replace(".demo.txt", ".other.txt"), name="Other")
    demo_viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN, other])
    (demo_viewer.data / "one.demo.txt").write_text(TABLE, encoding="utf-8")
    (demo_viewer.data / "two.other.txt").write_text("x", encoding="utf-8")
    page = new_page("Library")
    expect(note(page)).to_contain_text("2 files can be converted", timeout=CALL_MS)
    note(page).get_by_role("button", name="Show…").click()
    page.get_by_role("button", name="Convert all 2 to .lbd…").click()
    ask = page.get_by_role("dialog", name="Convert 2 files to .lbd")
    expect(ask.get_by_role("listitem").filter(has_text="two.other.txt")).to_contain_text("with Other table (Other)")
    ask.get_by_role("button", name="Convert", exact=True).click()
    said = toast(page, "2 files written: one.lbd, two.lbd")
    expect(said).to_be_visible(timeout=CALL_MS)
    page.get_by_role("button", name="Show in Library").click()
    expect(lib_row(page, "one.lbd")).to_be_visible()
    expect(lib_row(page, "two.lbd")).to_be_visible()
    expect(lib_row(page, "a.lbd")).to_have_count(0)


def test_a_plugins_form_stays_open_until_what_it_needs_is_filled_in(demo_viewer, tmp_path, new_page):
    """F-3213: Run closed the form, then said a field was needed, and what was typed was lost."""
    command = """
[[contributions.commands]]
name = "greet"
title = "Greet"
function = "PACKAGE.calls:greet"
  [contributions.commands.parameters.who]
  type = "string"
  title = "Whom"
  [contributions.commands.parameters.times]
  type = "integer"
  title = "How often"
  default = 1
  minimum = 1
  maximum = 3
"""
    code = "def greet(who, times=1, ctx=None):\n    return 'hello ' * times + who\n"
    other = make_plugin(tmp_path / "plugins", "lbd-other", code, command, name="Other")
    demo_viewer.state.plugins.use_options(dev_folders=[other])
    page = new_page("Library")
    app_menu(page, "Tools", "Other").get_by_role("menuitem", name="Greet").click()
    form = page.get_by_role("dialog", name="Other: Greet")
    often = form.get_by_label("How often")
    often.fill("9")
    often.press("Tab")
    expect(form.locator(".field-why")).to_have_text("Outside the range: from 1 to 3. Not used.")      # F-3214
    often.fill("2")
    often.press("Tab")
    form.get_by_role("button", name="Run").click()
    expect(form).to_contain_text("Fill in “Whom” first.")
    expect(often).to_have_value("2")
    form.get_by_label("Whom").fill("you")
    form.get_by_label("Whom").press("Tab")
    form.get_by_role("button", name="Run").click()
    expect(toast(page, "hello hello you")).to_be_visible(timeout=CALL_MS)
