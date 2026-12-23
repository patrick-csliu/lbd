"""The Inspector of Explore and Figure (plan 29, items 10c and 8; ui/SidePanel): one panel on both
pages, at the right of a wide page area and at the bottom of a narrow one, with tabs (Explore:
About, Cursors, Values & axes, Metadata, Labels; Figure: the same without Cursors), the same button,
Escape and resize handle. Explore's is open at first (on Cursors), Figure's closed (on About); each
page remembers its own. Values and Axes fold, remembered for every file and both pages.
Screenshots: LBD_SHOTS=<folder>."""

import os
import re
from pathlib import Path

import lbd
import numpy as np
import pytest
from playwright.sync_api import expect

from pageui import open_inspector, row, settles
from test_histogram_e2e import rendered

FIGURE = "main:not([hidden]) .tab-body:not([hidden])"
EXPLORE = "main:not([hidden])"


def shot(page, name):
    folder = os.environ.get("LBD_SHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(folder) / f"{name}.png"))


def make(viewer, name="ramp.lbd", description="A ramp and its cosine, for the panel's tests."):
    d = lbd.Dataset("ramp", description=description)
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.add_value("w", np.cos(6 * t), axes="t", unit="V", label="Other")
    d.save(viewer.data / name)


def figure(viewer, new_page, width=1920, height=1000, scheme="light", name="ramp.lbd"):
    make(viewer, name)
    page = new_page("Figure")
    page.emulate_media(color_scheme=scheme)
    rendered(page, lambda: row(page, name).dblclick())           # the folder tree is beside a wide page
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(400)
    return page, page.locator(FIGURE)


def explore(viewer, new_page, width=1920, height=1000, name="ramp.lbd"):
    make(viewer, name)
    page = new_page("Explore")
    row(page, name).dblclick()
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(400)
    return page, page.locator(EXPLORE)


def tabs_of(panel):
    return panel.get_by_role("tab").all_inner_texts()


def page_scrolls(page):
    return page.evaluate("document.scrollingElement.scrollHeight > window.innerHeight + 1")


def _assert(ok, what=None):
    assert ok, what


def box_once_still(page, locator):
    """The locator's box once it stops changing (the same in two reads 100 ms apart): the place to
    start measuring a drag or a key from."""
    def still():
        a = locator.bounding_box()
        page.wait_for_timeout(100)
        b = locator.bounding_box()
        assert a == b, (a, b)
        return b
    return settles(page, still)


def height_becomes(page, locator, want, abs):
    """Wait until the locator is `want` px high (± abs) and return its box."""
    def check():
        box = locator.bounding_box()
        assert box and box["height"] == pytest.approx(want, abs=abs), box     # None: being drawn again
        return box
    return settles(page, check)


def width_becomes(page, locator, want, abs):
    def check():
        box = locator.bounding_box()
        assert box and box["width"] == pytest.approx(want, abs=abs), box
        return box
    return settles(page, check)


def test_explore_opens_on_cursors_with_about_first_and_the_head_info_opens_about(viewer, new_page):
    page, ex = explore(viewer, new_page)
    panel = ex.get_by_role("complementary", name="The Inspector")
    expect(panel).to_be_visible()                                                     # open at first
    assert tabs_of(panel) == ["About", "Cursors", "Values & axes", "Metadata", "Labels"]
    expect(panel.get_by_role("tab", name="Cursors")).to_have_attribute("aria-selected", "true")
    ex.locator(".file-head-bar").get_by_role("button", name="File info").click()      # ⓘ: About
    about = panel.get_by_role("tabpanel", name="About")
    expect(about).to_contain_text("A ramp and its cosine")
    for words in ("Created", "Written by", "Size", "Format", "Id"):
        expect(about).to_contain_text(words)
    box = box_once_still(page, panel)
    assert box["x"] + box["width"] > 1920 - 10 and box["height"] > 400                 # at the right
    page.reload()                                                                     # the tab last chosen stays
    row(page, "ramp.lbd").dblclick()
    expect(page.locator(EXPLORE).get_by_role("tab", name="About")).to_have_attribute("aria-selected", "true")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_figure_is_closed_at_first_and_opens_on_about(cfg, viewer, new_page, scheme):
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    page, fig = figure(viewer, new_page, scheme=scheme)
    panel = fig.get_by_role("complementary", name="The Inspector")
    expect(panel.get_by_role("tabpanel")).to_have_count(0)                            # closed at first
    expect(fig.locator(".controls-col")).not_to_contain_text("Metadata")
    before = box_once_still(page, fig.locator(".figure img"))["width"]
    shot(page, f"panel-1920-{scheme}-closed")
    fig.get_by_role("button", name="Show the Inspector").click()
    assert tabs_of(panel) == ["About", "Values & axes", "Metadata", "Labels"]          # no cursors here
    expect(panel.get_by_role("tab", name="About")).to_have_attribute("aria-selected", "true")
    expect(panel.get_by_role("tabpanel", name="About")).to_contain_text("A ramp and its cosine")
    box = box_once_still(page, panel)
    assert box["x"] + box["width"] > 1920 - 40 and box["height"] > 400                 # at the right
    settles(page, lambda: _assert(fig.locator(".figure img").bounding_box()["width"] < before))   # the figure fits what is left
    assert not page_scrolls(page)
    shot(page, f"panel-1920-{scheme}-open")
    panel.get_by_role("tab", name="Metadata").click()
    panel.get_by_role("tabpanel").click()
    page.keyboard.press("Escape")                                                     # Esc closes it
    expect(panel.get_by_role("tabpanel")).to_have_count(0)
    expect(fig.get_by_role("button", name="Show the Inspector")).to_be_focused()
    fig.get_by_role("button", name="Show the Inspector").click()                       # the tab last chosen
    expect(panel.get_by_role("tab", name="Metadata")).to_have_attribute("aria-selected", "true")
    page.reload()                                                                     # open is remembered
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    expect(page.locator(FIGURE).get_by_role("tabpanel", name="Metadata")).to_be_visible()


def test_a_file_without_a_description_says_so(viewer, new_page):
    page, fig = figure(viewer, new_page, name="plain.lbd")
    make(viewer, "plain.lbd", description="")
    fig.locator(".file-head-bar").get_by_role("button", name="File info").click()
    expect(fig.get_by_role("tabpanel", name="About").locator(".file-description.muted")).to_have_text("No description")


@pytest.mark.parametrize("width", [1920, 1000])
def test_values_and_axes_fold_for_every_file_and_both_pages(viewer, new_page, width):
    page, ex = explore(viewer, new_page, width=width, height=900)
    make(viewer, "other.lbd")
    panel = ex.get_by_role("complementary", name="The Inspector")
    panel.get_by_role("tab", name="Values & axes").click()
    body = panel.get_by_role("tabpanel", name="Values & axes")
    axes = body.locator("[data-fold=axes]")
    head = axes.get_by_role("button", name="Axes")
    expect(head).to_have_attribute("aria-expanded", "true")                           # open at first
    expect(axes.locator("table")).to_be_visible()
    head.click()
    expect(head).to_have_attribute("aria-expanded", "false")
    expect(axes.locator("table")).to_have_count(0)
    expect(head).to_contain_text(re.compile(r"Axess*· 1"))                                        # the count, folded
    expect(body.locator("[data-fold=values]").get_by_role("button", name="Values")).to_have_attribute("aria-expanded", "true")
    page.reload()                                                                     # after a reload, in another file
    page.set_viewport_size({"width": 1920, "height": 900})                            # the Files list beside
    row(page, "other.lbd").dblclick()
    page.set_viewport_size({"width": width, "height": 900})
    p2 = page.locator(EXPLORE).get_by_role("complementary", name="The Inspector")
    expect(p2.get_by_role("tabpanel", name="Values & axes").locator("[data-fold=axes] button")).to_have_attribute("aria-expanded", "false")
    page.get_by_role("tab", name="Figure", exact=True).click()                       # and on the other page
    page.set_viewport_size({"width": 1920, "height": 900})
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    page.set_viewport_size({"width": width, "height": 900})
    fig = page.locator(FIGURE)
    fig.get_by_role("button", name="Show the Inspector").click()
    fig.get_by_role("tab", name="Values & axes").click()
    fold = fig.get_by_role("tabpanel", name="Values & axes").locator("[data-fold=axes] button")
    expect(fold).to_have_attribute("aria-expanded", "false")
    fold.click()                                                                      # opened there: open in Explore too
    page.get_by_role("tab", name="Explore", exact=True).click()
    expect(page.locator(EXPLORE).get_by_role("tabpanel", name="Values & axes").locator("[data-fold=axes] button")).to_have_attribute("aria-expanded", "true")


@pytest.mark.parametrize("page_name", ["Explore", "Figure"])
def test_narrow_the_panel_is_at_the_bottom_and_resized_by_its_handle(viewer, new_page, page_name):
    if page_name == "Explore":
        page, where = explore(viewer, new_page, width=1000, height=800)
        open_inspector(where)                                                          # (folded under several panels)
    else:
        page, where = figure(viewer, new_page, width=1000, height=800)
        where.get_by_role("button", name="Show the Inspector").click()
    panel = where.get_by_role("complementary", name="The Inspector")
    expect(panel.get_by_role("tabpanel")).to_be_visible()
    box = box_once_still(page, panel)
    assert box["width"] > 500 and box["y"] > 300                                       # at the bottom
    assert not page_scrolls(page)
    handle = where.get_by_label("Height of the Inspector")
    h0 = box["height"]
    hb = handle.bounding_box()
    page.mouse.move(hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
    page.mouse.down()
    page.mouse.move(hb["x"] + hb["width"] / 2, hb["y"] - 60, steps=5)
    page.mouse.up()
    height_becomes(page, panel, h0 + 60, abs=4)                                       # dragged
    handle.focus()
    page.keyboard.press("ArrowDown")                                                  # the keys
    height_becomes(page, panel, h0 + 40, abs=4)
    handle.dblclick()                                                                 # the default again
    height_becomes(page, panel, h0, abs=4)
    where.get_by_role("button", name="Hide the Inspector").click()
    expect(panel.get_by_role("tabpanel")).to_have_count(0)
    settles(page, lambda: _assert(panel.bounding_box()["height"] < 40))               # closed: its slim bar


@pytest.mark.parametrize("width,height,place", [(1920, 1000, "side"), (1280, 800, "beside the controls"), (820, 700, "under all")])
def test_figure_panel_lies_along_the_window_edge_as_explores(viewer, new_page, width, height, place):
    """The user, 2026-12-03: Figure's panel was a box inside the page's margins. As Explore's, it lies
    along the window's right edge from the head down; at the bottom it is under the figure at the
    right of the controls (which reach the bottom), or under both when the controls are under the
    figure (a narrow window); always to the window's right edge and down to the status bar (plan 30
    §3d.3: the status bar is at the window's bottom on every page), open and closed."""
    page, tab = figure(viewer, new_page, width, height)
    bottom = page.locator(".status-bar").bounding_box()["y"]                 # the status bar's top
    view = tab.locator(".file-view.figure-mode")
    panel = view.locator(".figure-inspector")
    def lies_along_the_edge():
        p, head = panel.bounding_box(), view.locator(".file-head-box").bounding_box()
        controls, fig = view.locator(".controls-col").bounding_box(), view.locator(".figure-col").bounding_box()
        assert ("side" if place == "side" else "bottom") in (panel.get_attribute("class") or "")
        assert abs(p["x"] + p["width"] - width) <= 1, (p, width)               # at the right edge
        assert abs(p["y"] + p["height"] - bottom) <= 1, (p, bottom)            # down to the status bar
        if place == "side":
            assert abs(p["y"] - (head["y"] + head["height"])) <= 1, (p, head)  # from the head down
        elif place == "beside the controls":
            assert abs(p["x"] - fig["x"]) <= 1 and p["x"] > controls["x"] + controls["width"], (p, controls)
            assert abs(controls["y"] + controls["height"] - bottom) <= 1, (controls, bottom)
        else:
            assert abs(p["x"] - head["x"]) <= 1, (p, head)                     # as wide as the head
        assert panel.evaluate("el => getComputedStyle(el).borderTopLeftRadius") == "0px"
        assert not page_scrolls(page)

    for tabpanels in (0, 1):                                      # closed, then open
        expect(panel.get_by_role("tabpanel")).to_have_count(tabpanels)
        settles(page, lies_along_the_edge)
        if not tabpanels:
            panel.locator(".side-panel-toggle").click()


LAYOUT = """() => {
  const body = [...document.querySelectorAll('main')].find(m => !m.hidden);
  const ctl = body.querySelector('.controls-col, .explore-controls'), fig = body.querySelector('.figure-col, .panels');
  const panel = body.querySelector('.side-panel');
  const c = ctl.getBoundingClientRect(), f = fig.getBoundingClientRect();
  const column = getComputedStyle(ctl).position !== 'absolute' && c.right <= f.left + 1;   // Explore's drawer is absolute
  return [panel.classList.contains('side') ? 'side' : 'bottom', column ? 'controls at the left' : 'controls not a column'];
}"""


@pytest.mark.parametrize("width,expected", [(1100, ["side", "controls at the left"]), (1099, ["bottom", "controls at the left"]),
                                            (900, ["bottom", "controls at the left"]), (899, ["bottom", "controls not a column"])])
def test_both_pages_change_at_the_same_widths_of_their_area(viewer, new_page, width, expected):
    """Plan 32 item 1: one rule by one measure on both pages: the panel at the right from 1100 px of
    the page's area (the Files sidebar hidden), and the panel full width at the bottom exactly where
    the controls stop being a column at the left (Explore: a drawer; Figure: under the figure),
    below 900 px of the area. The left bar (plan 30 §3b 3a) isn't counted in the area (plan 30h,
    review-today F1): the pages change at the same window widths as without it."""
    page, _ = explore(viewer, new_page, 1920, 800)
    page.get_by_role("tab", name="Figure", exact=True).click()
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    page.locator(".sidebar").get_by_role("button", name="Hide the sidebar").click()
    assert page.locator(".activity-bar.left").bounding_box()["width"] == 40
    page.set_viewport_size({"width": width, "height": 800})
    for name in ("Explore", "Figure"):
        page.get_by_role("tab", name=name, exact=True).click()
        expect(page.get_by_role("tab", name=name, exact=True)).to_have_attribute("aria-selected", "true")
        settles(page, lambda: _assert(page.evaluate(LAYOUT) == expected, (name, page.evaluate(LAYOUT))))


def test_moving_the_panel_between_its_places_keeps_its_tab_and_sizes(viewer, new_page):
    """Plan 32 item 1: the panel is in the controls' grid at the bottom and beside the page at the
    right; moving between them keeps it open, on its tab, with the width and height chosen in each."""
    page, fig = figure(viewer, new_page, 1920, 900)
    panel = fig.get_by_role("complementary", name="The Inspector")
    fig.get_by_role("button", name="Show the Inspector").click()
    panel.get_by_role("tab", name="Metadata").click()
    fig.get_by_label("Width of the Inspector").focus()
    page.keyboard.press("ArrowLeft")                                                  # wider by 20
    width = width_becomes(page, panel, 360, abs=2)["width"]
    page.set_viewport_size({"width": 1000, "height": 800})                           # to the bottom
    expect(panel).to_have_class(re.compile(r"\bbottom\b"))
    expect(panel.get_by_role("tab", name="Metadata")).to_have_attribute("aria-selected", "true")
    fig.get_by_label("Height of the Inspector").focus()
    page.keyboard.press("ArrowUp")                                                    # taller by 20
    height = height_becomes(page, panel, 260, abs=2)["height"]
    panel.get_by_role("tabpanel").click()
    page.keyboard.press("Escape")                                                     # Esc closes it there too
    expect(panel.get_by_role("tabpanel")).to_have_count(0)
    expect(fig.get_by_role("button", name="Show the Inspector")).to_be_focused()
    fig.get_by_role("button", name="Show the Inspector").click()
    page.set_viewport_size({"width": 1920, "height": 900})                           # back to the right
    expect(panel).to_have_class(re.compile(r"\bside\b"))
    expect(panel.get_by_role("tab", name="Metadata")).to_have_attribute("aria-selected", "true")
    width_becomes(page, panel, width, abs=1)
    page.set_viewport_size({"width": 1000, "height": 800})
    expect(panel).to_have_class(re.compile(r"\bbottom\b"))
    height_becomes(page, panel, height, abs=1)


def test_a_short_window_the_closed_bar_keeps_its_tabs_inside(viewer, new_page):
    """Closed at the right in a short window, Explore's five tabs don't run off the window's bottom:
    the column of tabs scrolls, and the last one is reached and opens the panel."""
    page, ex = explore(viewer, new_page, 1440, 420)
    panel = ex.get_by_role("complementary", name="The Inspector")
    ex.get_by_role("button", name="Hide the Inspector").click()
    expect(panel.get_by_role("tabpanel")).to_have_count(0)
    tabs = panel.get_by_role("tablist").bounding_box()
    assert tabs["y"] + tabs["height"] <= 420 + 1, tabs
    assert not page.evaluate("(el => el.scrollHeight > el.clientHeight + 1)([...document.querySelectorAll('.tab-body')].find(b => b.offsetParent))")
    panel.get_by_role("tab", name="Labels").click()                                   # scrolled into view
    expect(panel.get_by_role("tabpanel", name="Labels")).to_be_visible()


def test_a_plugins_right_bar_isnt_counted_in_the_panels_rule(demo_viewer, new_page):
    """Recheck N6: the panel's rule counts only the left bar, as the CSS width rules do (plan 32
    item 1 ties them): with a plugin's right bar (LBD's test plugin has one on Figure) the panel is
    at the right exactly when the page's area and the left bar are 1100 px wide or more."""
    page = new_page("Figure")
    page.set_viewport_size({"width": 1920, "height": 800})
    rendered(page, lambda: row(page, "a.lbd").dblclick())
    page.locator(".sidebar").get_by_role("button", name="Hide the sidebar").click()
    expect(page.get_by_role("navigation", name="Right side bar views")).to_be_visible()
    measure = """() => {
      const body = [...document.querySelectorAll('main')].find(m => !m.hidden);
      const frame = body.querySelector('.figure-frame');
      return [frame.clientWidth, frame.classList.contains('side') ? 'side' : 'bottom'];
    }"""
    seen = set()
    for width in (1200, 1180, 1160, 1150, 1140, 1120):
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(400)
        area, place = page.evaluate(measure)
        assert place == ("side" if area + 40 >= 1100 else "bottom"), (width, area, place)
        seen.add(place)
    assert seen == {"side", "bottom"}                    # the rule was crossed with the right bar there
