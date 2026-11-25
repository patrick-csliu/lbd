"""Overlays shared by every page (plan 26, lane U): menus, pop-ups, floating windows, dialogs and
messages: which one is on top, where the focus goes when one closes, what Esc closes, and that
each can be used by keys."""

import json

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
