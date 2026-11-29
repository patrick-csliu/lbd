"""The JSON box in a floating window (plan 20a §7.4, §11.12): the window is moved, sized and kept
on screen; the text is checked only on Apply (format first, then the settings), each problem
marked at its line, nothing applied; Format; Esc with unapplied text asks; suggestions."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section, type_json
from test_histogram_e2e import rendered


def open_figure(viewer, new_page):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.save(viewer.data / "ramp.lbd")
    page = new_page()
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def style_window(page, figure):
    section(figure, "Style").get_by_role("button", name="Style changes as JSON…").click()
    w = page.get_by_role("dialog", name="Style changes for this file")
    expect(w).to_be_visible()
    return w


def test_the_window_moves_resizes_and_opens_where_it_was(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    start = w.bounding_box()
    t = w.locator(".floating-title").bounding_box()
    page.mouse.move(t["x"] + 40, t["y"] + 10)
    page.mouse.down()
    page.mouse.move(t["x"] - 60, t["y"] + 70, steps=4)
    page.mouse.up()
    moved = w.bounding_box()
    assert abs(moved["x"] - (start["x"] - 100)) < 3 and abs(moved["y"] - (start["y"] + 60)) < 3
    corner = w.locator(".floating-se").bounding_box()
    page.mouse.move(corner["x"] + 5, corner["y"] + 5)
    page.mouse.down()
    page.mouse.move(corner["x"] + 85, corner["y"] + 45, steps=4)
    page.mouse.up()
    sized = w.bounding_box()
    assert abs(sized["width"] - (moved["width"] + 80)) < 3 and abs(sized["height"] - (moved["height"] + 40)) < 3
    w.get_by_role("button", name="Close").click()
    expect(w).to_be_hidden()
    w = style_window(page, figure)
    again = w.bounding_box()
    assert abs(again["x"] - sized["x"]) < 3 and abs(again["width"] - sized["width"]) < 3
    page.set_viewport_size({"width": 500, "height": 400})            # the browser window shrinks
    page.wait_for_timeout(100)
    small = w.bounding_box()
    assert small["x"] + 40 <= 500 and small["y"] + 30 <= 400 and small["width"] <= 500


def test_apply_and_ctrl_enter_redraw(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    type_json(w, '{"rcparams": {"figure.figsize": [3, 2]}}')
    answer = rendered(page, lambda: w.get_by_role("button", name="Apply").click())
    assert answer["size_mm"][0] == 76.2
    type_json(w, '{"rcparams": {"figure.figsize": [4, 2]}}')
    answer = rendered(page, lambda: w.locator(".cm-content").press("ControlOrMeta+Enter"))
    assert answer["size_mm"][0] == 101.6


def test_a_json_error_and_a_setting_error_are_marked_and_nothing_applied(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/check/" in r.url or r.url.endswith("/api/render") else None)
    type_json(w, '{\n  "rcparams": {\n    "font.size": 9,\n  }\n}')
    page.wait_for_timeout(300)
    assert not asked                                               # nothing checked before Apply
    w.get_by_role("button", name="Apply").click()
    expect(w.get_by_role("alert")).to_contain_text("Line 4")
    expect(w.get_by_role("alert")).to_contain_text("comma before the end")
    assert not asked                                               # not JSON: the server isn't asked
    type_json(w, '{\n  "rcparams": {\n    "font.sise": 9\n  }\n}')
    with page.expect_response(lambda r: r.url.endswith("/api/check/style")) as answer:
        w.get_by_role("button", name="Apply").click()
    assert answer.value.status == 400
    expect(w.get_by_role("alert")).to_contain_text("font.sise")
    expect(w.locator(".cm-lintRange-error")).to_have_count(1)
    assert w.locator(".cm-lintRange-error").inner_text() == '"font.sise"'    # marked at matplotlib's name itself
    assert not [u for u in asked if u.endswith("/api/render")]     # nothing applied


def test_format_keeps_key_order_and_short_lists_and_leaves_bad_json_alone(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    type_json(w, '{"rcparams":{"font.size":9,"figure.figsize":[3,2]}}')
    w.get_by_role("button", name="Format").click()
    text = w.locator(".cm-content").inner_text()
    assert text.index("font.size") < text.index("figure.figsize") and '[3, 2]' in text
    type_json(w, '{"rcparams": {"font.size": 9')
    w.get_by_role("button", name="Format").click()
    assert w.locator(".cm-content").inner_text() == '{"rcparams": {"font.size": 9'
    expect(w.get_by_role("alert")).to_be_visible()


def test_esc_with_unapplied_text_asks(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    type_json(w, '{"rcparams": {"font.size": 9}}')
    w.locator(".cm-content").press("Escape")
    expect(w.get_by_role("alert")).to_contain_text("applied")
    w.get_by_role("button", name="Keep editing").click()
    expect(w.get_by_role("alert")).to_have_count(0)
    w.locator(".cm-content").press("Escape")
    w.get_by_role("alert").get_by_role("button", name="Close").click()
    expect(w).to_be_hidden()


def test_a_change_made_elsewhere_shows_in_the_open_window(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    rendered(page, lambda: (section(figure, "Style").get_by_label("Width (mm)").fill("66"), section(figure, "Style").get_by_label("Width (mm)").press("Enter")))
    expect(w.locator(".cm-content")).to_contain_text("figure.figsize")


def test_suggestions_for_a_style_key_an_rcparams_key_and_a_method(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = style_window(page, figure)
    content = w.locator(".cm-content")
    type_json(content, '{"lbd": {"le')
    content.press("End")
    content.press("Control+Space")
    expect(page.locator(".cm-tooltip-autocomplete")).to_contain_text("legend")
    type_json(content, '{"kwargs": {"scatter": {"alp')
    content.press("End")
    content.press("Control+Space")
    expect(page.locator(".cm-tooltip-autocomplete")).to_contain_text("alpha")
    type_json(content, '{"rcparams": {"xtick.major.p')
    content.press("End")
    content.press("Control+Space")
    expect(page.locator(".cm-tooltip-autocomplete")).to_contain_text("xtick.major.pad")
    section(figure, "Annotations").get_by_role("button", name="Edit as JSON…").click()
    a = page.get_by_role("dialog", name="Annotations")
    c = a.locator(".cm-content")
    type_json(c, '[{"on": "xaxis", "method": "set_major_')
    c.press("End")
    c.press("Control+Space")
    expect(page.locator(".cm-tooltip-autocomplete")).to_contain_text("set_major_formatter")


ANNOTATIONS = (
    '[{"method": "axhspan", "args": [-1, 1], "kwargs": {"label": "G(0) ± 1.0 dB", "alpha": 0.2, "color": "0.5"}},'
    ' {"method": "axhline", "args": [0], "kwargs": {"color": "C1", "linestyle": "--", "label": "a longer label than the first one has"}}]'
)


def annotations_window(page, figure):
    section(figure, "Annotations").get_by_role("button", name="Edit as JSON…").click()
    w = page.get_by_role("dialog", name="Annotations")
    expect(w).to_be_visible()
    return w


def line_heights(w):
    return w.locator(".cm-line").evaluate_all("ls => ls.map(l => l.getBoundingClientRect().height)")


def test_every_kwargs_on_its_own_lines_and_no_line_wrapped(viewer, new_page):
    """Plan 26 item 2: objects are always one key per line, long lines scroll sideways."""
    page, figure = open_figure(viewer, new_page)
    w = annotations_window(page, figure)
    type_json(w, ANNOTATIONS)
    rendered(page, lambda: w.get_by_role("button", name="Apply").click())
    w.get_by_role("button", name="Close").click()
    w = annotations_window(page, figure)                  # opened again: the text as written for it
    text = w.locator(".cm-content").inner_text()
    lines = text.split("\n")
    assert sum(1 for l in lines if l.strip() == '"kwargs": {') == 2, text
    assert not [l for l in lines if re.search(r"\{.*:.*\}", l)], text
    heights = line_heights(w)
    assert max(heights) < 1.5 * min(heights), heights      # no line broken in two
    # a long line scrolls sideways instead
    type_json(w, '[{"method": "axhline", "kwargs": {"label": "' + "x" * 300 + '"}}]')
    assert w.locator(".cm-scroller").evaluate("e => e.scrollWidth > e.clientWidth + 100")
    heights = line_heights(w)
    assert max(heights) < 1.5 * min(heights), heights


def test_the_json_window_opens_about_90_characters_wide(viewer, new_page):
    page, figure = open_figure(viewer, new_page)
    w = annotations_window(page, figure)
    box = w.bounding_box()
    vw = page.viewport_size["width"]
    ch = w.locator(".cm-content").evaluate(
        "e => { const s = document.createElement('span'); s.textContent = 'x'.repeat(100);"
        " e.appendChild(s); const w = s.getBoundingClientRect().width / 100; s.remove(); return w; }")
    assert box["width"] >= min(85 * ch, 0.9 * vw) - 2, (box, ch)
    assert box["width"] <= 0.9 * vw + 1


def test_the_page_does_not_grow_while_an_editor_is_open(viewer, new_page):
    """Plan 26 item 3: the suggestions' container on the body had the editor's height (100 %)."""
    page, figure = open_figure(viewer, new_page)
    height = page.viewport_size["height"]
    for opener, start in ((annotations_window, '[{"m'), (style_window, '{"rcparams": {"fo')):
        w = opener(page, figure)
        assert page.evaluate("document.documentElement.scrollHeight") == height
        c = w.locator(".cm-content")
        type_json(c, start)
        c.press("End")
        c.press("Control+Space")
        tip = page.locator(".cm-tooltip-autocomplete")
        expect(tip).to_be_visible()
        # CodeMirror draws the list off screen (top −10000) and places it on its next frame
        page.wait_for_function("() => { const t = document.querySelector('.cm-tooltip-autocomplete');"
                               " return t && t.getBoundingClientRect().top >= 0; }")
        b = tip.bounding_box()
        assert b["height"] > 10 and b["y"] >= 0 and b["y"] + b["height"] <= height
        assert page.evaluate("document.documentElement.scrollHeight") == height
        c.press("Escape")                                   # the suggestions
        expect(tip).to_be_hidden()
        c.press("Escape")                                   # the window: asks (text not applied)
        w.get_by_role("alert").get_by_role("button", name="Close").click()
        expect(w).to_be_hidden()
