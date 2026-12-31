"""What a page does with an answer that comes late, a list only partly read, or a file changed
meanwhile (the code review of 2026-12), in a real browser."""

import re

import lbd
from pageui import row, tab, toast
from playwright.sync_api import Page, expect
from test_explore_e2e import frames, sweep  # noqa: F401  (a fixture)
from test_figure_view_e2e import open_figure, view_line
from test_files_sidebar_e2e import choose, sidebar
from test_pages_e2e import menu
from test_plugin_explore_e2e import CALL_MS, analysis, processing
from test_styles_page_e2e import confirm_dialog, open_styles


def many_files(viewer, n: int):
    folder = viewer.data / "Many"
    folder.mkdir()
    for k in range(n):
        d = lbd.Dataset(title=f"File {k:03d}", created="2026-03-01T10:00:00+00:00")
        d.add_axis("t", [0.0, 1.0])
        d.add_value("v", [1.0, 2.0], axes="t")
        d.save(folder / f"file {k:03d}.lbd")


def picked(page: Page):
    return page.locator(".library-row.selected")


def library_of(viewer, new_page, n: int) -> Page:
    many_files(viewer, n)
    page = new_page("Library")
    page.locator(".library-folders").get_by_role("button", name="Many", exact=True).click(timeout=30_000)
    expect(page.locator(".library-status")).to_contain_text(f"{n} ", timeout=30_000)
    page.locator("[role=columnheader][data-col=name] button").first.click()
    expect(page.locator(".library-row:not(.loading)").first).to_contain_text(re.compile(r"(File|file) 000"))
    return page


def test_ctrl_click_takes_one_file_out_of_the_selection(viewer, new_page):
    page = library_of(viewer, new_page, 5)
    rows = page.locator(".library-row:not(.loading)")
    rows.nth(0).click()
    for i in (1, 2, 3):
        rows.nth(i).click(modifiers=["ControlOrMeta"])
    expect(picked(page)).to_have_count(4)
    rows.nth(1).click(modifiers=["ControlOrMeta"])                    # not the last one clicked
    expect(picked(page)).to_have_count(3)
    rows.nth(3).click(modifiers=["ControlOrMeta"])                    # the last one clicked
    expect(picked(page)).to_have_count(2)
    rows.nth(0).click(modifiers=["ControlOrMeta"])
    rows.nth(2).click(modifiers=["ControlOrMeta"])
    expect(picked(page)).to_have_count(0)


def test_shift_click_selects_files_the_list_has_not_read_yet(viewer, new_page):
    page = library_of(viewer, new_page, 420)
    rows = page.locator(".library-row:not(.loading)")
    rows.nth(0).click()
    page.locator(".library-list").evaluate("el => { el.scrollTop = el.scrollHeight; }")
    last = page.locator(".library-row:not(.loading)", has_text=re.compile("(File|file) 419"))
    last.click(modifiers=["Shift"])
    expect(page.locator("body")).to_contain_text(re.compile(r"420 (files )?selected"), timeout=15_000)


def test_a_late_answer_about_another_style_is_left_out(cfg, viewer, new_page):
    cfg.save_preset("aaa", {"rcparams": {"lines.linewidth": 3}})
    cfg.save_preset("bbb", {"rcparams": {"lines.linewidth": 5}})
    page = new_page()
    open_styles(page)
    held = []
    page.route(re.compile(r"/api/styles/aaa($|\?)"), lambda r: held.append(r))
    names = page.locator(".style-list")
    names.get_by_role("button", name=re.compile("^aaa")).click()
    names.get_by_role("button", name=re.compile("^bbb")).click()
    expect(page.locator("fieldset.until-loaded")).to_be_enabled()
    for r in held:
        with page.expect_response(re.compile(r"/api/styles/aaa($|\?)")):
            r.continue_()
    page.wait_for_timeout(300)
    page.get_by_role("button", name="Edit as JSON…").click()
    text = page.get_by_role("dialog").locator(".cm-content, textarea").first
    expect(text).to_be_visible()
    shown = text.evaluate("e => e.value ?? e.innerText")
    assert re.search(r'"lines\.linewidth": 5', shown), shown


def test_removing_the_saved_view_asks_again_when_the_file_has_changed(viewer, new_page):
    page, fig, path, _ = open_figure(viewer, new_page)
    page.route("**/api/changes*", lambda r: r.abort())                # this page isn't told of it yet
    page.route("**/api/file?*", lambda r: r.abort())
    d = lbd.load(path)
    d.plot = {**d.plot, "axes": {**d.plot["axes"], "title": "Someone else's"}}
    d.save(path)
    view_line(fig).get_by_role("button", name="Remove saved view").click()
    dialog = confirm_dialog(page)
    dialog.get_by_role("button", name="Remove", exact=True).click()
    expect(dialog).to_contain_text("The file was changed")
    assert lbd.load(path).plot["axes"]["title"] == "Someone else's"
    dialog.get_by_role("button", name="Remove", exact=True).click()
    expect(toast(page, "Removed the saved view")).to_be_visible()
    assert not lbd.load(path).plot


def test_a_file_opened_again_while_it_closes_opens(viewer, new_page):
    page = new_page("Figure")
    row(page, "curve.lbd").dblclick()
    expect(tab(page, "curve.lbd")).to_be_visible()
    held = []
    page.route("**/release*", lambda r: held.append(r))
    page.get_by_role("button", name="Close curve.lbd").click()
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the page tells the viewer it closed the file"
    row(page, "curve.lbd").dblclick()
    page.wait_for_timeout(300)
    for r in held:
        r.continue_()
    page.wait_for_timeout(1000)
    expect(tab(page, "curve.lbd")).to_be_visible()


def test_the_recent_list_follows_a_renamed_file(viewer, new_page):
    page = new_page("Figure")
    row(page, "curve.lbd").dblclick()
    expect(tab(page, "curve.lbd")).to_be_visible()
    row(page, "a.lbd").dblclick()                                     # curve.lbd isn't the one shown
    expect(tab(page, "a.lbd")).to_be_visible()
    row(page, "curve.lbd").click(button="right")
    menu(page, "Rename…").click()
    dialog = confirm_dialog(page)
    dialog.get_by_role("textbox").fill("renamed.lbd")
    dialog.get_by_role("button", name="Rename").click()
    expect(tab(page, "renamed.lbd")).to_be_visible()
    choose(page, "recent")
    expect(sidebar(page).locator(".files-row", has_text="renamed")).to_have_count(1)


def test_a_reopened_panel_keeps_its_analyses(demo_viewer, sweep, new_page):  # noqa: F811
    page = new_page("Explore")
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    analysis(page, "Demo peak fit")
    page.wait_for_timeout(1500)                                       # remembered a moment after the change
    page.get_by_role("button", name="Close sweep.lbd").click()
    expect(tab(page, "sweep.lbd")).to_have_count(0)
    frames(page, lambda: row(page, "sweep.lbd").dblclick())
    expect(processing(page).get_by_role("group", name="Demo peak fit", exact=True)).to_be_visible(timeout=CALL_MS)
