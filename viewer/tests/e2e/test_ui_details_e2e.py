"""Shared UI details (plan 26, lane U, the S4 findings): menus that fit the window, readable
colours in both themes, folding signs, windows that stay whole on screen, dialog titles and first
focus, focus that never disappears, and text that can be read whole."""

import json
import re
from datetime import date

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section, tab
from test_histogram_e2e import rendered
from test_overlays_e2e import FOCUS_SHOWN, annotations_window, open_explore, open_figure, place_window


def menu_items(page):
    return page.locator(".context-menu [role=menuitem]")


# ---- F-1812: a menu taller than the window scrolls --------------------------------------------

def test_a_menu_taller_than_the_window_scrolls_and_every_item_can_be_clicked(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    page.set_viewport_size({"width": 1000, "height": 140})
    tab(page, "ramp.lbd").dispatch_event("contextmenu")
    menu = page.locator(".context-menu")
    expect(menu).to_be_visible()
    box = menu.bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= 140, box
    items = menu_items(page)
    assert items.count() * 28 > 140                                       # taller than the window
    last = items.last
    last.scroll_into_view_if_needed()
    b = last.bounding_box()
    assert 0 <= b["y"] and b["y"] + b["height"] <= 140
    assert last.evaluate("e => { const r = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(r.left + 5, r.top + r.height / 2)); }")
    page.mouse.move(box["x"] + 20, box["y"] + 20)
    page.mouse.wheel(0, 100)                                              # a wheel turn in the menu scrolls it
    expect(menu).to_be_visible()


# ---- F-1803: a menu near the right edge keeps every item on one line ---------------------------

def test_a_menu_opened_at_the_right_edge_keeps_its_items_on_one_line(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    width = page.viewport_size["width"]
    page.get_by_role("button", name="Menu for all tabs").click()          # ⋯ at the right edge
    expect(page.locator(".context-menu")).to_be_visible()
    heights = menu_items(page).evaluate_all("bs => bs.map(b => b.getBoundingClientRect().height)")
    assert max(heights) < 1.5 * min(heights), heights
    box = page.locator(".context-menu").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width


# ---- F-1909: a focused menu item has a clear ring -----------------------------------------------

def test_a_focused_menu_item_shows_a_ring_in_both_themes(cfg, viewer, new_page):
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    page, figure = open_figure(viewer, new_page)
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        expect(page.locator("html")).to_have_attribute("data-theme", scheme)
        tab(page, "ramp.lbd").locator(".tab-label").focus()
        page.keyboard.press("Shift+F10")
        page.keyboard.press("ArrowDown")
        style = page.evaluate("(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, s.outlineWidth, s.outlineColor]; })()")
        assert style[0] == "solid" and float(style[1].rstrip("px")) >= 2, style
        page.keyboard.press("Escape")


# ---- F-1804: text over the contrast rule in both themes ----------------------------------------

CONTRAST = """(html) => {
  const lum = (c) => { const m = c.match(/[\\d.]+/g).slice(0, 3).map(Number).map(v => v / 255)
      .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]; };
  const bg = (e) => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor;
      if (c && !c.startsWith('rgba(0, 0, 0, 0)') && c !== 'transparent') return c; } return getComputedStyle(document.body).backgroundColor; };
  const host = document.createElement('div'); host.className = 'contrast-probe'; host.innerHTML = html; document.body.appendChild(host);
  const out = [...host.querySelectorAll('[data-probe]')].map(e => { const a = lum(getComputedStyle(e).color), b = lum(bg(e));
      return [e.dataset.probe, (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)]; });
  host.remove(); return out; }"""

PROBES = """
<div style="background: var(--panel)">
  <button class="danger" data-probe="danger button">Move to Recycle Bin</button>
  <span class="cursor-tag c1" data-probe="cursor tag 1">1</span>
  <span class="cursor-tag c2" data-probe="cursor tag 2">2</span>
  <span class="ops-not-applied" data-probe="not applied">not applied</span>
  <span class="star-button on" data-probe="star on">★ Starred</span>
  <div class="explore-tab"><div class="panel active"><div class="panel-title"><span class="panel-num" data-probe="active panel number">1</span></div></div></div>
</div>
<div style="background: var(--accent-soft)"><span style="color: var(--accent)" data-probe="accent on pale accent">All folders</span></div>
<div style="background: var(--accent-selected)"><span style="color: var(--accent)" data-probe="accent on selected">Date ▾</span></div>
<div class="library-card"><div class="card-picture"><span class="muted" data-probe="no preview on a card">No preview</span></div></div>
"""


def test_text_meets_the_contrast_rule_in_both_themes(cfg, viewer, new_page):
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    page = new_page("Library")
    low = []
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        expect(page.locator("html")).to_have_attribute("data-theme", scheme)
        for name, ratio in page.evaluate(CONTRAST, PROBES):
            if ratio < 4.5:
                low.append(f"{scheme}: {name} {ratio:.2f}")
    assert not low, low


# ---- F-1805: dark theme: the notes box is dark; Explore's pictures follow one rule -------------

def test_dark_theme_notes_and_warning_messages_are_dark(cfg, viewer, new_page):
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    page = new_page("Library")
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    colours = page.evaluate("""() => { const d = document.createElement('div');
      d.innerHTML = '<ul class="warn-box">a note</ul><div class="toast warning">careful</div>'; document.body.appendChild(d);
      const r = [...d.children].map(e => getComputedStyle(e).backgroundColor); d.remove(); return r; }""")
    for c in colours:
        r, g, b = (int(x) for x in re.findall(r"\d+", c)[:3])
        assert r + g + b < 3 * 100, colours                                  # a dark surface


def test_dark_theme_explore_pictures_are_never_inverted(cfg, viewer, new_page):
    cfg.set_theme("system")      # follows the computer's light or dark mode (the default is light, plan 32 item 10)
    page, ex = open_explore(viewer, new_page)
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    filters = ex.locator(".explore-picture").evaluate_all("ps => ps.map(p => getComputedStyle(p).filter)")
    assert filters and all(f == "none" for f in filters), filters


# ---- F-1807: style groups show a fold sign -----------------------------------------------------

def test_style_groups_show_a_fold_sign(viewer, new_page):
    from test_style_form_e2e import open_form

    page, figure, w = open_form(viewer, new_page)
    signs = w.locator("details.style-group > summary").evaluate_all(
        "ss => ss.map(s => [s.parentElement.open, s.querySelector('.fold-mark').classList.contains('open')])")
    # FoldMark (plan 29 item 10b) draws ▾ / ▸ with CSS (its `open` class), so the heading's text is only its title
    assert signs and all(shown == o for o, shown in signs), signs


# ---- F-1809: a floating window stays whole on screen when the browser window narrows -----------

def test_a_json_window_moves_in_when_the_browser_window_narrows(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    page.set_viewport_size({"width": 1440, "height": 900})
    place_window(page, "file-annotations-json", 440, 100, 560, 500)
    w = annotations_window(page, figure)
    page.set_viewport_size({"width": 600, "height": 800})
    page.wait_for_timeout(150)
    b = w.bounding_box()
    assert b["x"] >= 0 and b["x"] + b["width"] <= 600, b
    expect(w.get_by_role("button", name="Close")).to_be_in_viewport()


# ---- F-1810: one title style for dialogs; the reminder's first focus is Remind later -----------

def test_dialog_titles_look_alike(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    page.locator("button[aria-label=Settings]").click()
    settings_title = page.get_by_role("dialog", name="Settings").locator("h2, h3").first
    look = lambda h: h.evaluate("h => { const s = getComputedStyle(h); return [s.fontSize, s.textTransform, s.color]; }")
    a = look(settings_title)
    page.keyboard.press("Escape")
    tab(page, "ramp.lbd").locator(".tab-label").focus()
    page.keyboard.press("Shift+F10")
    page.locator(".context-menu [role=menuitem]", has_text="Rename").click()
    b = look(page.locator("dialog.confirm-dialog[open] h3"))
    assert a == b, (a, b)


def test_enter_in_the_update_reminder_reminds_later(viewer, context):
    viewer.state.updates.automatic = True
    viewer.state.config.set_updates({"latest": "99.0.0", "url": "https://example.invalid/v99"})
    page = context.new_page()
    page.goto(viewer.url)
    dialog = page.get_by_role("dialog", name="LBD 99.0.0 is available")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Remind later")).to_be_focused()
    page.keyboard.press("Enter")
    expect(dialog).to_have_count(0)
    page.wait_for_timeout(300)
    assert viewer.state.config.settings()["updates"]["remind"] == {"later": date.today().isoformat()}


# ---- F-1911: the focused thing doesn't disappear -------------------------------------------------

def test_a_message_stays_while_its_button_has_the_focus(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    figure.get_by_role("button", name="Copy picture").click()            # copied (3.5 s) or why not (8 s)
    toast = page.locator(".toast").first
    expect(toast).to_be_visible()
    toast.get_by_role("button", name="Close").focus()
    page.wait_for_timeout(9000)
    expect(toast).to_be_visible()                                         # kept while it has the focus
    figure.get_by_role("button", name="Copy picture").focus()             # the focus leaves: it goes later
    expect(page.locator(".toast")).to_have_count(0, timeout=12000)


def test_stepping_to_the_end_keeps_the_focus_on_a_step_button(viewer, new_page):
    d = lbd.Dataset(title="Power sweep")
    d.add_axis("power", np.arange(3.0), unit="dBm", label="Power")
    d.add_axis("freq", np.linspace(7e9, 7.01e9, 11), unit="Hz", label="Frequency")
    d.add_value("S21", np.ones((3, 11)), axes=["power", "freq"])
    d.plot = {"kind": "curve", "series": "none"}
    d.save(viewer.data / "power_sweep.lbd")
    page = new_page()
    rendered(page, lambda: row(page, "power_sweep.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    nxt = fig.get_by_role("button", name="Power next point")
    nxt.focus()
    for _ in range(3):
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
    expect(fig.locator(".slice-head", has_text="Power")).to_contain_text("point 3 of 3")
    assert page.evaluate("document.activeElement && document.activeElement.classList.contains('slice-step')")


# ---- F-1906: Enter in a one-line field keeps the focus there -------------------------------------

def test_enter_in_the_title_applies_and_keeps_the_focus(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    title = section(figure, "Axes").get_by_label("Title")
    title.fill("A new title")
    answer = rendered(page, lambda: title.press("Enter"))
    assert answer["spec"]["axes"]["title"] == "A new title"
    expect(title).to_be_focused()


# ---- F-1806 / F-1219: text cut with … can be read whole ------------------------------------------

def test_a_long_file_title_can_be_read_whole(viewer, new_page):
    long = "A rather long measurement title that does not fit the header of a narrow window at all"
    d = lbd.Dataset(long)
    d.add_axis("t", np.linspace(0, 1, 5), label="t")
    d.add_value("v", np.arange(5.0), axes="t")
    d.save(viewer.data / "long.lbd")
    page = new_page()
    rendered(page, lambda: row(page, "long.lbd").dblclick())
    page.set_viewport_size({"width": 960, "height": 760})
    h1 = page.locator("main:not([hidden]) .tab-body:not([hidden]) .file-head-bar h1")
    expect(h1).to_have_attribute("title", long)


def test_a_floating_window_name_can_be_read_whole(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = annotations_window(page, figure)
    expect(w.locator(".floating-name")).to_have_attribute("title", "Annotations")


def test_a_long_message_wraps_instead_of_running_off(viewer, new_page):
    page = new_page("Library")
    page.set_viewport_size({"width": 600, "height": 700})
    width = page.evaluate("""() => { const d = document.createElement('div'); d.className = 'toasts';
      d.innerHTML = '<div class="toast info"><span>Saved C:\\\\Users\\\\someone\\\\Documents\\\\measurements\\\\2026\\\\a_very_long_folder_name\\\\data\\\\cut_of_the_map.lbd</span></div>';
      document.body.appendChild(d); const t = d.firstChild.getBoundingClientRect(); const s = d.firstChild.firstChild;
      const r = [t.right, s.getBoundingClientRect().right <= t.right, s.getBoundingClientRect().height > 30]; d.remove(); return r; }""")
    assert width[0] <= 600 and width[1] and width[2], width                # inside, on several lines
