"""A file being measured (name.lbd.writing) never opens on the Figure page, in a real browser
(plan 20 follow-up): every way into Figure shows it in Explore with a message, and each "Open in
Figure" is disabled with the reason, until the measurement has finished; a stopped file the same."""

import re

import lbd
import numpy as np
import pytest
from pageui import deliver, menu, row, tab, toast
from playwright.sync_api import Page, expect
from test_explore_e2e import explore
from test_library_e2e import lib_row
from test_live_e2e import status, sweep_writer

TIP = "Not finished: open it in Figure once the measurement has finished (a stopped one after Recover)."


def message(name: str) -> str:
    return f"{name} is a measurement that hasn't finished: it opens in Explore. Open it in Figure once it has finished (a stopped one after Recover)."


def figure_tabs(page: Page):
    """The tabs of the Figure page (its tab strip is the second workspace's)."""
    return page.locator("main.main").nth(1).locator(".tab")


def explore_tab(page: Page, title: str):
    return page.get_by_role("tablist", name="Files in Explore").get_by_role("tab", name=re.compile(re.escape(title)))


def measuring(viewer, name="live.lbd"):
    w = sweep_writer(viewer, name)
    w.write(power=0, S21=np.zeros(5))
    w.flush()
    return w


def stopped(viewer, name="stopped.lbd"):
    """A measurement that ended without finishing its file: it stays name.lbd.writing."""
    with pytest.warns(lbd.LBDWarning, match="stopped with RuntimeError"):
        with pytest.raises(RuntimeError):
            with lbd.Writer(viewer.data / name, title="Stopped sweep") as s:
                s.add_axis("x", np.arange(3.0))
                s.add_value("y", axes="x")
                s.write(x=0, y=2.0)
                raise RuntimeError("instrument did not answer")


def test_a_double_click_in_figure_opens_it_in_explore(viewer, new_page):
    w = measuring(viewer)
    try:
        page = new_page("Figure")
        row(page, "live.lbd.writing").dblclick()
        expect(toast(page, message("live.lbd.writing"))).to_be_visible()
        expect(page.get_by_role("tab", name="Explore", exact=True)).to_have_attribute("aria-selected", "true")
        expect(explore_tab(page, "Live sweep")).to_be_visible()
        expect(status(page)).to_contain_text("Measuring")
        expect(figure_tabs(page)).to_have_count(0)
        # Explore's Open in Figure (its header, and the tab's menu) waits, saying why
        button = explore(page).locator(".file-head-bar").get_by_role("button", name="Open in Figure")
        expect(button).to_be_disabled()
        expect(button).to_have_attribute("title", TIP)
        explore_tab(page, "Live sweep").click(button="right")
        expect(menu(page, "Open in Figure")).to_be_disabled()
        expect(menu(page, "Open in Figure")).to_have_attribute("title", TIP)
        page.keyboard.press("Escape")
    finally:
        w.close()
    # finished: now live.lbd, and Open in Figure works
    expect(page.get_by_text("Finished: now live.lbd")).to_be_visible()
    expect(button).to_be_enabled()
    button.click()
    # the dialog comes when the hand-over has something to say (e.g. a zoom while the data grew)
    dialog = page.get_by_role("dialog", name=re.compile("in the Figure page"))
    expect(tab(page, "live.lbd").or_(dialog).first).to_be_visible()       # either, or both at once
    if dialog.is_visible():
        dialog.get_by_role("button", name="Open in Figure").click()
    expect(tab(page, "live.lbd")).to_be_visible()


def test_the_library_waits_with_open_in_figure(viewer, new_page):
    w = measuring(viewer)
    try:
        page = new_page("Library")
        lib_row(page, "Live sweep").first.click(timeout=20_000)
        expect(page.locator(".library-detail .path-name")).to_have_text("live.lbd.writing")
        button = page.locator(".library-detail").get_by_role("button", name="Open in Figure")
        expect(button).to_be_disabled()
        expect(button).to_have_attribute("title", TIP)
        lib_row(page, "Live sweep").first.click(button="right")
        expect(menu(page, "Open in Figure")).to_be_disabled()
        expect(menu(page, "Open in Figure")).to_have_attribute("title", TIP)
        page.keyboard.press("Escape")
        # Shift+Enter (the keys for Open in Figure): Explore, saying why
        lib_row(page, "Live sweep").first.click()
        page.keyboard.press("Shift+Enter")
        expect(toast(page, message("live.lbd.writing"))).to_be_visible()
        expect(explore_tab(page, "Live sweep")).to_be_visible()
        expect(figure_tabs(page)).to_have_count(0)
    finally:
        w.close()
    page.get_by_role("tab", name="Library", exact=True).click()
    expect(page.locator(".library-detail .path-name")).to_have_text("live.lbd", timeout=15_000)
    expect(button).to_be_enabled()


def test_a_stopped_file_opens_in_explore_too(viewer, new_page):
    stopped(viewer)
    page = new_page("Figure")
    row(page, "stopped.lbd.writing").dblclick()
    expect(toast(page, message("stopped.lbd.writing"))).to_be_visible()
    expect(explore_tab(page, "Stopped sweep")).to_be_visible()
    expect(figure_tabs(page)).to_have_count(0)
    button = explore(page).locator(".file-head-bar").get_by_role("button", name="Open in Figure")
    expect(button).to_be_disabled()
    row(page, "stopped.lbd.writing").click(button="right")
    expect(menu(page, "Open in Figure")).to_be_disabled()


def test_a_file_from_explorer_opens_in_explore(viewer, new_page):
    """Data files from Explorer / Finder open in Figure in these tests (conftest): not a measured
    one. (The viewer sends it as a file for Explore; a viewer that granted it as a Figure file is
    answered the same way by the page, which gives it back.)"""
    w = measuring(viewer)
    try:
        page = new_page("Figure")
        deliver(viewer, "live.lbd.writing")
        expect(explore_tab(page, "Live sweep")).to_be_visible()
        expect(toast(page, message("live.lbd.writing"))).to_be_visible()
        expect(figure_tabs(page)).to_have_count(0)
    finally:
        w.close()
