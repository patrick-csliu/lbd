"""Plan 36 C: what the pages show of a plugin follows it as it is turned on and off, and a file only a
plugin's reader can open never goes to Figure as a broken image."""

import re
from urllib.parse import quote

import pytest
from pageui import open_file, plot_type, row, section, toast
from playwright.sync_api import expect
from test_library_plugins_p35_e2e import TABLE
from test_plugin_plot_types_e2e import CALL_MS, polar  # noqa: F401 - a fixture


def turn(viewer, page, on):
    page.evaluate("""async on => { const t = new URL(location.href).searchParams.get('token') ?? sessionStorage.getItem('lbd-token');
                     await fetch('/api/plugins/lbd-demo/' + (on ? 'on' : 'off'), {method: 'POST', headers: t ? {'X-LBD-Token': t} : {}}) }""", on)


def figure(page):
    return page.locator("main:not([hidden]) .tab-body:not([hidden])")


def test_figures_plot_types_follow_the_plugin_and_it_can_be_turned_on_there(demo_viewer, polar, new_page):  # noqa: F811
    """F-3210: the menu kept offering a turned-off plugin's types; F-3219: the mark said "needs", where
    the plugin was only off."""
    page = new_page()
    open_file(page, "polar.lbd")
    expect(plot_type(page)).to_have_value("lbd-demo:polar", timeout=CALL_MS)
    turn(demo_viewer, page, False)
    mark = figure(page).locator(".drawn-as")
    expect(mark).to_contain_text("drawn as Curves: LBD Demo 0.1.0 is turned off", timeout=CALL_MS)
    expect(plot_type(page).locator("option", has_text="Steps (demo)")).to_have_count(0)
    mark.get_by_role("button", name="Turn it on").click()
    expect(mark).to_have_count(0, timeout=CALL_MS)
    expect(plot_type(page)).to_have_value("lbd-demo:polar")
    expect(plot_type(page).locator("option", has_text="Steps (demo)")).to_have_count(1)


def test_a_saved_plugin_type_opens_with_its_own_controls(demo_viewer, polar, new_page):  # noqa: F811
    """F-3211: it opened with a curve's Grid, Equal axes and Show points."""
    page = new_page()
    open_file(page, "polar.lbd")
    expect(plot_type(page)).to_have_value("lbd-demo:polar", timeout=CALL_MS)
    data = section(figure(page), "Data")
    expect(data.get_by_label("Log y")).to_be_visible()
    for name in ("Grid", "Equal axes", "Show points"):
        expect(data.get_by_label(name, exact=True)).to_have_count(0)


@pytest.fixture
def table(demo_viewer):
    path = demo_viewer.data / "run 1.demo.txt"
    path.write_text(TABLE, encoding="utf-8")
    return path


def test_a_readers_file_opens_in_explore_from_a_new_browser_tab(demo_viewer, table, new_page):
    """F-3201: every way but a double-click made a Figure tab with "Can't show this image"."""
    page = new_page("Library")
    for where in ("", "&in=figure"):
        page.goto(f"{demo_viewer.url}&open={quote(str(table))}{where}")
        expect(page.get_by_role("tab", name="Explore", exact=True).or_(page.locator("nav.pages .active", has_text="Explore")).first).to_be_visible(timeout=CALL_MS)
        expect(page.locator(".explore-tab")).to_contain_text("run 1", timeout=CALL_MS)
        expect(page.get_by_text("not a supported image type")).to_have_count(0)
    expect(toast(page, re.compile("isn't an .lbd file: it opens in Explore, read-only"))).to_be_visible()


def test_open_in_figure_of_a_readers_file_is_greyed_with_why(demo_viewer, table, new_page):
    page = new_page("Library")
    page.goto(f"{demo_viewer.url}&open={quote(str(table))}")
    expect(page.locator(".explore-tab")).to_contain_text("run 1", timeout=CALL_MS)
    page.get_by_role("tablist", name="Files in Explore").get_by_role("tab").first.click(button="right")
    entry = page.get_by_role("menuitem", name="Open in Figure")
    expect(entry).to_be_disabled()
    expect(entry).to_have_attribute("title", "Figure draws .lbd files: convert this one first (Convert to .lbd…).")


def test_an_explore_panel_of_a_plugins_type_follows_the_plugin(demo_viewer, polar, new_page):  # noqa: F811
    """F-3202: it kept the picture of a plugin that is off, and stayed broken when it was on again.
    F-3203: another type, Curves too, can be chosen then. F-3224: a type without cursors asks for no click."""
    page = new_page("Explore")
    row(page, "polar.lbd").dblclick()
    tab = page.locator(".explore-tab:visible")
    kind = tab.get_by_label("Plot type")
    expect(kind).to_have_value("lbd-demo:polar", timeout=CALL_MS)
    readout = tab.locator(".explore-readout")
    expect(readout).to_be_visible()
    expect(readout).not_to_contain_text("Click the plot")
    expect(tab.get_by_text("This plot type has no cursors in Explore.")).to_be_visible()
    turn(demo_viewer, page, False)
    expect(kind.locator("option:checked")).to_have_text(re.compile("LBD Demo is off"), timeout=CALL_MS)
    problem = tab.locator(".explore-error")
    expect(problem).to_contain_text("its plot type is of the plugin LBD Demo, which is off", timeout=CALL_MS)
    problem.get_by_role("button", name="Turn it on").click()
    expect(kind.locator("option:checked")).not_to_have_text(re.compile("is off"), timeout=CALL_MS)
    expect(problem).to_have_count(0, timeout=CALL_MS)
    turn(demo_viewer, page, False)
    expect(kind.locator("option:checked")).to_have_text(re.compile("LBD Demo is off"), timeout=CALL_MS)
    expect(problem).to_contain_text("which is off", timeout=CALL_MS)       # the panel has taken it in: then choose
    kind.select_option("curve")
    expect(kind).to_have_value("curve")
    expect(problem).to_have_count(0, timeout=CALL_MS)


def test_a_readers_file_says_read_only_in_its_head_as_long_as_it_is_open(demo_viewer, table, new_page):
    """F-3218: it was a warning that closed, and Open in Figure was offered."""
    page = new_page("Library")
    page.goto(f"{demo_viewer.url}&open={quote(str(table))}")
    head = page.locator(".explore-tab:visible .file-head-bar")
    expect(head.locator(".file-read-only")).to_contain_text("read-only", timeout=CALL_MS)
    expect(head.get_by_role("button", name="Open in Figure")).to_be_disabled()
    head.get_by_role("button", name="Convert to .lbd…").click()
    expect(page.get_by_role("dialog").first).to_be_visible()
