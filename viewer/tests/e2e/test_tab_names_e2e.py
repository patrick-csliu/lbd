"""The file tabs' names (plan 28, item 27): one setting for the Explore and Figure pages,
⚙ Settings → Display → Tab names. Title (the default): the file's title, its file name in the
tooltip, and two open files of the same title told apart by their file names; File name: the file
name, the title in the tooltip. Every browser tab follows the setting at once."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import open_settings, row


def write(path, title):
    d = lbd.Dataset(title=title)
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s")
    d.add_value("v", t, axes="t", unit="V")
    d.save(path)


def labels(page, workspace):
    """The tab texts of one page's workspace ("explore" or "figure")."""
    index = {"explore": 0, "figure": 1}[workspace]
    return page.locator("main.main").nth(index).locator(".tab-label")


def open_in(page, workspace, name):
    page.get_by_role("tab", name=workspace.capitalize(), exact=True).click()
    row(page, name).dblclick()


def test_tabs_show_titles_by_default_and_file_names_by_the_setting(viewer, cfg, new_page):
    write(viewer.data / "first.lbd", "First run")
    write(viewer.data / "twin_a.lbd", "Twin")
    write(viewer.data / "twin_b.lbd", "Twin")
    page = new_page()
    for workspace in ("figure", "explore"):
        for name in ("first.lbd", "twin_a.lbd", "twin_b.lbd"):
            open_in(page, workspace, name)
        # by default the titles; the two of the same title with their file names
        expect(labels(page, workspace)).to_have_text(["First run", "Twin · twin_a.lbd", "Twin · twin_b.lbd"])
        # the file name (in its path) is in the tooltip
        first_tab = page.locator("main.main").nth({"explore": 0, "figure": 1}[workspace]).locator(".tab").first
        expect(first_tab).to_have_attribute("title", re.compile(r"First run\n.*first\.lbd"))
    other = new_page("Explore")        # another browser tab follows the setting
    open_in(other, "explore", "first.lbd")
    expect(labels(other, "explore")).to_have_text(["First run"])

    d = open_settings(page, "Display")
    d.get_by_role("radiogroup", name="Tab names").get_by_text("File name", exact=True).click()
    d.get_by_role("button", name="Close the settings").click()
    for workspace in ("figure", "explore"):
        expect(labels(page, workspace)).to_have_text(["first.lbd", "twin_a.lbd", "twin_b.lbd"])
    expect(labels(other, "explore")).to_have_text(["first.lbd"])
    assert cfg.settings()["display"]["tab_names"] == "file_name"

    # back to titles: both pages and the other browser tab again
    d = open_settings(page, "Display")
    d.get_by_role("radiogroup", name="Tab names").get_by_text("Title", exact=True).click()
    d.get_by_role("button", name="Close the settings").click()
    expect(labels(page, "figure")).to_have_text(["First run", "Twin · twin_a.lbd", "Twin · twin_b.lbd"])
    expect(labels(other, "explore")).to_have_text(["First run"])


def test_a_file_without_a_title_shows_its_file_name(viewer, new_page):
    write(viewer.data / "untitled.lbd", "")
    page = new_page()
    open_in(page, "figure", "untitled.lbd")
    expect(labels(page, "figure")).to_have_text(["untitled.lbd"])
