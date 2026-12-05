"""Plan 30 §3b, §3d.3: the status bar's ≣ Output counts new warnings and errors (red for a new
error) and opens the Output panel (☰ → Help → Output too); the panel's views, level, cause and text
filters show the right lines; Clear hides them until Show them again; it follows new lines; it lies
over the Inspector at the bottom and closes."""

import re

from lbd.io import LBD_BUG, YOUR_ACTION, YOUR_FILE
from lbd_viewer import log
from pageui import open_file
from playwright.sync_api import expect


def output(page):
    return page.get_by_role("region", name="Output")


def lines(page):
    return output(page).locator(".output-line")


def button(page):
    return page.locator(".status-bar .output-button")


def test_the_count_rises_resets_on_looking_and_is_red_for_an_error(viewer, new_page):
    page = new_page()
    expect(button(page)).to_have_text(re.compile(r"^\s*≣\s*Output\s*$"))          # what was there: not new
    log.write("Warning", "a warning for the count", cause=YOUR_FILE)
    expect(button(page)).to_contain_text("⚠ 1", timeout=30_000)                  # the long poll brings it
    expect(button(page)).not_to_have_class(re.compile("has-errors"))
    log.write("Error", "an error for the count", cause=LBD_BUG)
    expect(button(page)).to_contain_text("⊗ 1", timeout=30_000)
    expect(button(page)).to_have_class(re.compile("has-errors"))
    button(page).click()                                                         # looked at
    expect(output(page)).to_be_visible()
    expect(button(page)).not_to_contain_text("⚠")
    expect(button(page)).not_to_have_class(re.compile("has-errors"))
    output(page).get_by_role("button", name="Close the Output panel").click()
    expect(output(page)).to_have_count(0)


def test_help_output_in_the_menu_opens_it(viewer, new_page):
    page = new_page()
    page.get_by_role("button", name="App menu").click()
    page.get_by_role("group", name="Help").get_by_role("menuitem", name=re.compile("^Output")).click()
    expect(output(page)).to_be_visible()


def test_views_levels_causes_and_text_filter_the_lines(viewer, new_page):
    log.write("Warning", "fv one about a file", cause=YOUR_FILE)
    log.write("Info", "fv two about an action", cause=YOUR_ACTION)
    log.write("Error", "fv three a bug", cause=LBD_BUG)
    page = new_page()
    button(page).click()
    view = output(page).get_by_label("View")
    texts = lambda: [t for t in lines(page).locator(".output-text").all_inner_texts() if t.startswith("fv ")]  # noqa: E731
    expect(view).to_have_value("files")                                            # Your files and actions first
    expect(lines(page).filter(has_text="fv one")).to_have_count(1)
    assert texts() == ["fv one about a file", "fv two about an action"]
    view.select_option(label="LBD")
    expect(lines(page).filter(has_text="fv three")).to_have_count(1)
    assert texts() == ["fv three a bug"]
    view.select_option(label="All")
    expect(lines(page).filter(has_text="fv ")).to_have_count(3)
    # the text filter: words, and !words to leave out
    box = output(page).get_by_role("searchbox", name="Find in the lines")
    box.fill("fv, !bug")
    expect(lines(page)).to_have_count(2)
    box.fill("")
    # the cause filter
    output(page).get_by_label("Cause").select_option(label="Your file")
    expect(lines(page).filter(has_text="fv ")).to_have_count(1)
    output(page).get_by_label("Cause").select_option(label="Every cause")
    # levels: Info hidden
    output(page).get_by_role("button", name=re.compile("^Levels")).click()
    output(page).get_by_role("checkbox", name="Info").uncheck()
    expect(output(page).get_by_role("button", name=re.compile(r"^Levels \(3 hidden\)"))).to_be_visible()
    expect(lines(page).filter(has_text="fv two")).to_have_count(0)
    expect(lines(page).filter(has_text="fv one")).to_have_count(1)
    # the Levels box closes as other pop-ups do (plan 30h, finding 9): Escape, a click elsewhere
    levels = output(page).locator(".output-level-menu")
    expect(levels).to_be_visible()
    page.keyboard.press("Escape")
    expect(levels).to_have_count(0)
    expect(output(page)).to_be_visible()                                # the Escape closed only the box
    output(page).get_by_role("button", name=re.compile("^Levels")).click()
    expect(levels).to_be_visible()
    box.click()
    expect(levels).to_have_count(0)


def test_clear_and_show_them_again_and_follow(viewer, new_page):
    log.write("Warning", "before the clear", cause=YOUR_FILE)
    page = new_page()
    button(page).click()
    expect(lines(page).filter(has_text="before the clear")).to_have_count(1)
    output(page).get_by_role("button", name="Clear").click()
    expect(lines(page)).to_have_count(0)
    expect(output(page)).to_contain_text("the log keeps them")
    log.write("Warning", "after the clear", cause=YOUR_FILE)
    expect(lines(page).filter(has_text="after the clear")).to_have_count(1, timeout=30_000)   # new lines arrive
    expect(lines(page).filter(has_text="before the clear")).to_have_count(0)
    output(page).get_by_role("button", name="Show them again").click()
    expect(lines(page).filter(has_text="before the clear")).to_have_count(1)
    # follow: at the end as lines come
    for i in range(60):
        log.write("Warning", f"many {i}", cause=YOUR_FILE)
    expect(lines(page).filter(has_text="many 59")).to_have_count(1, timeout=30_000)
    body = output(page).locator(".output-body")
    page.wait_for_timeout(300)
    assert body.evaluate("e => e.scrollHeight - e.scrollTop - e.clientHeight") < 10


def test_it_covers_the_inspector_at_the_bottom_and_closes(viewer, new_page):
    page = new_page()
    open_file(page, "curve.lbd")
    page.set_viewport_size({"width": 820, "height": 700})                         # narrow: the Inspector at the bottom
    panel = page.locator("main:not([hidden]) .tab-body:not([hidden]) .side-panel").first
    expect(panel).to_be_visible()
    button(page).click()
    out = output(page)
    p, o = panel.bounding_box(), out.bounding_box()
    assert o["y"] < p["y"] + p["height"] and o["y"] + o["height"] > p["y"]       # over it
    hit = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y)?.closest('.output-panel')",
                        [p["x"] + p["width"] / 2, p["y"] + p["height"] - 4])
    assert hit                                                                    # on top of it
    out.get_by_role("button", name="Close the Output panel").click()
    expect(out).to_have_count(0)
