"""Overlays shared by every page (plan 26, lane U): menus, pop-ups, floating windows, dialogs and
messages: which one is on top, where the focus goes when one closes, what Esc closes, and that
each can be used by keys."""

import json
import re
import time

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, tab
from test_histogram_e2e import rendered


def open_figure(viewer, new_page, name="ramp.lbd", size=None):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.save(viewer.data / name)
    page = new_page()
    if size:
        page.set_viewport_size(size)
    rendered(page, lambda: row(page, name).dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def place_window(page, kind, x, y, w, h):
    """Where a floating window of this kind opens (as if it had been left there)."""
    page.evaluate(f"localStorage.setItem('lbd-floating-2-{kind}', {json.dumps(json.dumps({'x': x, 'y': y, 'w': w, 'h': h}))})")


def annotations_window(page, figure):
    from pageui import section

    section(figure, "Annotations").get_by_role("button", name="Edit as JSON…").click()
    w = page.get_by_role("dialog", name="Annotations")
    expect(w).to_be_visible()
    return w


def on_top(page, locator):
    """Whether the element is the top one at its centre and its four corners (2 px inside)."""
    return locator.evaluate(
        """el => { const r = el.getBoundingClientRect();
           const pts = [[r.left + r.width / 2, r.top + r.height / 2], [r.left + 2, r.top + 2], [r.right - 2, r.top + 2],
                        [r.left + 2, r.bottom - 2], [r.right - 2, r.bottom - 2]];
           return pts.map(([x, y]) => el.contains(document.elementFromPoint(x, y))); }"""
    )


# ---- F-1802: one stacking order --------------------------------------------------------------

def test_a_menu_opened_under_a_json_window_is_drawn_over_it(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    place_window(page, "file-annotations-json", 0, 0, 900, 600)          # over the tabs
    annotations_window(page, figure)
    tab(page, "ramp.lbd").dispatch_event("contextmenu")
    menu = page.locator(".context-menu")
    expect(menu).to_be_visible()
    assert all(on_top(page, menu)), on_top(page, menu)


def test_a_message_shown_before_a_dialog_opens_can_still_be_closed(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    figure.get_by_role("button", name="Copy picture").click()            # a message (copied, or why not)
    toast = page.locator(".toast").first
    expect(toast).to_be_visible()
    page.locator("button[aria-label=Settings]").click()                   # a modal dialog
    settings = page.get_by_role("dialog", name="Settings")
    expect(settings).to_be_visible()
    assert all(on_top(page, toast)), on_top(page, toast)
    toast.get_by_role("button", name="Close").click()
    expect(page.locator(".toast")).to_have_count(0)
    expect(settings).to_be_visible()                                      # the dialog stays


# ---- F-1903: Esc gives the focus back to what opened the overlay ------------------------------

def mark_focus(page):
    """Mark what has the focus now (the opener)."""
    assert page.evaluate("(() => { const a = document.activeElement; if (!a || a === document.body) return false;"
                         " document.querySelectorAll('[data-opener]').forEach(e => e.removeAttribute('data-opener'));"
                         " a.setAttribute('data-opener', ''); return true; })()")


def focus_is_back(page):
    try:
        page.wait_for_function("document.activeElement && document.activeElement.hasAttribute('data-opener')", timeout=3000)
    except Exception:
        now = page.evaluate("document.activeElement ? document.activeElement.outerHTML.slice(0, 200) : null")
        opener = page.evaluate("(document.querySelector('[data-opener]') || {outerHTML: 'gone'}).outerHTML.slice(0, 200)")
        raise AssertionError(f"the focus is on {now}, not on the opener {opener}") from None


def test_esc_in_a_menu_gives_the_focus_back(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    tab(page, "ramp.lbd").locator(".tab-label").focus()
    mark_focus(page)
    page.keyboard.press("Shift+F10")
    expect(page.locator(".context-menu")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".context-menu")).to_have_count(0)
    focus_is_back(page)


def test_esc_in_a_floating_window_gives_the_focus_back(viewer, new_page):
    from pageui import section

    page, figure = open_figure(viewer, new_page)
    button = section(figure, "Annotations").get_by_role("button", name="Edit as JSON…")
    button.focus()
    mark_focus(page)
    page.keyboard.press("Enter")
    w = page.get_by_role("dialog", name="Annotations")
    expect(w).to_be_visible()
    page.keyboard.press("Escape")
    expect(w).to_be_hidden()
    focus_is_back(page)


def test_esc_in_dialogs_gives_the_focus_back(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    page.locator("button[aria-label=Settings]").focus()                  # ⚙
    mark_focus(page)
    page.keyboard.press("Enter")
    settings = page.get_by_role("dialog", name="Settings")
    expect(settings).to_be_visible()
    page.keyboard.press("Escape")
    expect(settings).to_be_hidden()
    focus_is_back(page)
    # a question opened from a menu: back to what opened the menu
    tab(page, "ramp.lbd").locator(".tab-label").focus()
    mark_focus(page)
    page.keyboard.press("Shift+F10")
    expect(page.locator(".context-menu")).to_contain_text("Rename")
    page.locator(".context-menu [role=menuitem]", has_text="Rename").press("Enter")
    question = page.locator("dialog.confirm-dialog[open]")
    expect(question).to_be_visible()
    page.keyboard.press("Escape")
    expect(question).to_have_count(0)
    focus_is_back(page)


def test_esc_closes_the_files_drawer_and_a_menu_in_it_one_at_a_time(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    page.set_viewport_size({"width": 1000, "height": 760})               # the Files bar is a drawer now
    # the left bar's Files icon (plan 30 §3b 3a.5: it replaced the tab bar's toggle)
    toggle = page.get_by_role("navigation", name="Left side bar views").get_by_role("button", name="Files", exact=True)
    toggle.focus()
    mark_focus(page)
    page.keyboard.press("Enter")
    drawer = page.locator("aside.sidebar")
    expect(drawer).to_be_visible()
    row(page, "ramp.lbd").focus()                                         # a file in the drawer
    page.keyboard.press("Shift+F10")
    expect(page.locator(".context-menu")).to_be_visible()
    page.keyboard.press("Escape")                                         # the menu only
    expect(page.locator(".context-menu")).to_have_count(0)
    expect(drawer).to_be_visible()
    page.keyboard.press("Escape")                                         # then the drawer
    expect(drawer).to_be_hidden()
    expect(toggle).to_be_focused()                                        # back on the icon that opened it


# ---- F-1910: a closed drawer is out of the Tab order; an open one keeps the focus -------------

def open_explore(viewer, new_page):
    from test_explore_e2e import explore, frames

    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.save(viewer.data / "ramp.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "ramp.lbd").dblclick())
    return page, explore(page)


FOCUS_SHOWN = """() => { const a = document.activeElement; if (!a || a === document.body) return 'nowhere';
  const r = a.getBoundingClientRect();
  if (r.width === 0 || r.right <= 0 || r.left >= innerWidth || r.bottom <= 0 || r.top >= innerHeight) return 'off screen: ' + a.outerHTML.slice(0, 80);
  const top = document.elementFromPoint(Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2)));
  return top && (a.contains(top) || top.contains(a)) ? 'shown' : 'covered: ' + a.outerHTML.slice(0, 80); }"""


def test_tab_skips_the_closed_controls_drawer_and_stays_in_the_open_one(viewer, new_page):
    page, ex = open_explore(viewer, new_page)
    page.set_viewport_size({"width": 860, "height": 760})
    toggle = ex.locator("button.controls-toggle")
    expect(toggle).to_be_visible()
    page.wait_for_timeout(300)                                            # after its slide
    toggle.focus()
    for _ in range(6):                                                     # closed: every stop can be seen
        page.keyboard.press("Tab")
        assert page.evaluate(FOCUS_SHOWN) == "shown"
    toggle.click()
    controls = ex.locator(".explore-controls")
    page.wait_for_timeout(300)
    for _ in range(30):                                                   # open: Tab goes round inside it
        page.keyboard.press("Tab")
        assert controls.evaluate("c => c.contains(document.activeElement)"), page.evaluate("document.activeElement.outerHTML.slice(0, 100)")
    page.keyboard.press("Escape")                                         # Esc closes it
    page.wait_for_timeout(300)
    left = ex.bounding_box()["x"]                     # the page's left edge, beside the left bar (plan 30 §3b 3a)
    assert controls.bounding_box()["x"] + controls.bounding_box()["width"] <= left + 1
    expect(toggle).to_be_focused()


def test_tab_stays_in_the_open_library_filters(viewer, new_page):
    page = new_page("Library")
    page.set_viewport_size({"width": 1000, "height": 760})
    page.locator(".library-middle").get_by_role("button", name="Show the sidebar").click()
    left = page.locator(".library-left")
    expect(left).to_be_visible()
    for _ in range(25):
        page.keyboard.press("Tab")
        assert left.evaluate("c => c.contains(document.activeElement)"), page.evaluate("document.activeElement.outerHTML.slice(0, 100)")


# ---- F-1217 (lane U's part): Esc closes the ? keys and Limits pop-ups; every Tab stop shows ---

RING = """() => { const a = document.activeElement; if (!a || a === document.body) return null;
  const shows = (e) => { const s = getComputedStyle(e);
    return (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 1) || (s.boxShadow && s.boxShadow !== 'none'); };
  // a hidden native input (switch, segmented choice) shows its focus on what is drawn for it
  const drawn = parseFloat(getComputedStyle(a).opacity) === 0 ? [a.nextElementSibling, a.parentElement] : [];
  return shows(a) || drawn.some(e => e && shows(e)) ? 'ring' : 'no ring: ' + a.outerHTML.slice(0, 120); }"""


def test_every_tab_stop_from_the_settings_button_to_the_plot_shows_the_focus(viewer, new_page):
    page, ex = open_explore(viewer, new_page)
    page.locator("button[aria-label=Settings]").focus()
    plot = ex.locator(".explore-overlay").first
    missing = []
    for _ in range(80):
        page.keyboard.press("Tab")
        r = page.evaluate(RING)
        if r and r != "ring":
            missing.append(r)
        if plot.evaluate("p => p === document.activeElement"):
            break
    else:
        raise AssertionError("the plot was not reached in 80 Tab presses")
    assert not missing, missing


def test_esc_closes_the_keys_and_limits_pop_ups_with_the_focus_on_their_button(viewer, new_page):
    page, ex = open_explore(viewer, new_page)
    limits = ex.get_by_role("button", name=re.compile("Limits")).first
    limits.click()                                                        # the focus stays on the button
    box = ex.get_by_role("dialog", name="Limits")
    expect(box).to_be_visible()
    page.keyboard.press("Escape")
    expect(box).to_have_count(0)
    expect(limits).to_be_focused()
    limits.click()
    expect(box).to_be_visible()
    ex.locator(".explore-overlay").first.focus()                          # the focus elsewhere
    page.keyboard.press("Escape")
    expect(box).to_have_count(0)
    ex.locator(".explore-overlay").first.press("?")                       # the keys list, by its key
    keys = ex.get_by_role("dialog", name="Mouse and keys")
    expect(keys).to_be_visible()
    page.keyboard.press("Escape")
    expect(keys).to_have_count(0)


# ---- F-1904: Esc in a floating window closes the innermost thing only -------------------------

def test_esc_in_a_style_field_puts_the_value_back_and_keeps_the_window(viewer, new_page):
    from test_style_form_e2e import field, open_form

    page, figure, w = open_form(viewer, new_page)
    w.get_by_role("searchbox", name="Find a setting").fill("width")
    box = field(w, "Width (mm)").get_by_role("textbox")
    box.fill("71")
    box.press("Escape")
    expect(w).to_be_visible()                                             # the window stays
    expect(box).to_have_value("")                                          # the value as it was
    box.press("Escape")                                                   # nothing typed: the window closes
    expect(w).to_be_hidden()


def test_esc_closes_the_json_search_panel_then_asks_then_closes(viewer, new_page):
    from pageui import section, type_json

    page, figure = open_figure(viewer, new_page)
    section(figure, "Style").get_by_role("button", name="Style changes as JSON…").click()
    w = page.get_by_role("dialog", name="Style changes for this file")
    content = w.locator(".cm-content")
    content.press("ControlOrMeta+f")
    search = w.locator(".cm-search")
    expect(search).to_be_visible()
    page.keyboard.press("Escape")                                         # the search panel only
    expect(search).to_have_count(0)
    expect(w).to_be_visible()
    type_json(content, '{"figure": {"width_mm": 70}}')
    content.press("Escape")                                               # not applied: asks
    keep = w.get_by_role("button", name="Keep editing")
    expect(keep).to_be_focused()
    page.keyboard.press("Escape")                                         # a second Esc: close
    expect(w).to_be_hidden()


# ---- F-1907 (lane U's part): a floating window's place and a column's width by keys -----------

def test_arrow_keys_on_a_window_title_move_it_and_shift_arrows_size_it(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = annotations_window(page, figure)
    start = w.bounding_box()
    title = w.locator(".floating-title")
    title.focus()
    expect(title).to_be_focused()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowDown")
    moved = w.bounding_box()
    assert moved["x"] < start["x"] - 5 and moved["y"] > start["y"] + 5, (start, moved)
    assert abs(moved["width"] - start["width"]) < 1
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    sized = w.bounding_box()
    assert sized["width"] > moved["width"] + 5 and sized["height"] > moved["height"] + 5, (moved, sized)
    assert abs(sized["x"] - moved["x"]) < 1


def test_a_library_column_width_is_typed_in_the_columns_menu(viewer, new_page):
    page = new_page("Library")
    date = page.locator(".library-head [role=columnheader][data-col=date]")
    expect(date).to_be_visible()
    date.get_by_role("button").focus()
    page.keyboard.press("Shift+F10")
    page.locator(".context-menu [role=menuitem]", has_text="Width of Date").press("Enter")
    question = page.locator("dialog.confirm-dialog[open]")
    expect(question).to_be_visible()
    box = question.get_by_role("textbox")
    box.fill("201")
    box.press("Enter")
    expect(question).to_have_count(0)
    head = page.locator(".library-head [data-col=date]")
    deadline = time.monotonic() + 5     # polled from here: the page's CSP refuses wait_for_function's eval
    while abs(head.bounding_box()["width"] - 201) >= 2:
        assert time.monotonic() < deadline, head.bounding_box()
        time.sleep(0.05)
    assert viewer.state.config.settings()["library"]["column_widths"]["date"] == 201
