"""The Style section of the Figure page (20a §7.3, §11.11; plan 28a §6; StyleCommon.tsx): the common
settings (the Styles page's Common fields, in LBD's words over matplotlib's values) with where each
comes from, the legend row, and the ⚠ when the style saved in the file differs from the preset of
that name on this computer (its window: the differences, and which one draws)."""

import re

import numpy as np
import pytest
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered

MM = 1 / 25.4


def ramp(viewer, style=None, style_name=None, base=False):
    d = lbd.Dataset("ramp")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("v", np.sin(6 * t), axes="t", unit="V", label="Voltage")
    d.plot = {"kind": "curve"}
    if style:
        d.style = style
    if base:
        d.set_style(style_name)
    d.save(viewer.data / "ramp.lbd")
    return viewer.data / "ramp.lbd"


def open_style(page):
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    return fig, section(fig, "Style")


def field(style, common):
    return style.locator(f"[data-common='{common}']")


def save_view(page):
    save = page.get_by_role("group", name="View").get_by_role("button", name="Save view")
    save.click()
    expect(save).to_be_disabled()                                      # saved: nothing left to save


def test_common_settings_show_where_their_value_comes_from(viewer, new_page):
    path = ramp(viewer, style={"rcparams": {"font.size": 12}})
    page = new_page("Figure")
    fig, style = open_style(page)
    size = field(style, "font-size")
    expect(size).to_have_class(re.compile(r"\brow-set\b"))                   # saved in the file
    expect(size.get_by_label("Font size (pt)", exact=True)).to_have_value("12")
    height = field(style, "height")
    expect(height.locator(".row-src")).to_contain_text("preset")
    expect(height.get_by_label("Height (mm)", exact=True)).to_have_attribute("placeholder", "64")
    box = height.get_by_label("Height (mm)", exact=True)
    answer = rendered(page, lambda: (box.fill("50"), box.press("Enter")))
    assert answer["size_mm"] == [85, 50]                               # the width as shown, written with it
    box = size.get_by_label("Font size (pt)", exact=True)
    rendered(page, lambda: (box.fill(""), box.press("Enter")))
    expect(size).to_have_class(re.compile(r"\brow-unsaved\b"))               # removed, until Save view
    expect(size.get_by_role("button", name="Font size (pt): back to 12")).to_have_attribute("title", re.compile("^Not saved: removed from this file"))
    grid = field(style, "grid").get_by_label("Grid", exact=True)
    rendered(page, lambda: grid.select_option("true"))
    save_view(page)
    saved = lbd.load(path).style["rcparams"]                           # matplotlib's names and values
    assert saved["axes.grid"] is True and "font.size" not in saved
    assert saved["figure.figsize"] == pytest.approx([85 * MM, 50 * MM])


def test_a_differing_preset_is_shown_and_either_can_draw(viewer, new_page, cfg):
    store = cfg.store
    store.save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [91 * MM, 64 * MM]}})
    import os

    os.environ["LBD_CONFIG_DIR"] = str(cfg.dir)
    try:
        ramp(viewer, style_name="paper", base=True)
    finally:
        del os.environ["LBD_CONFIG_DIR"]
    store.save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [70 * MM, 64 * MM]}})   # changed here since
    page = new_page("Figure")
    fig, style = open_style(page)
    view = fig.get_by_role("group", name="View")
    warn = view.get_by_role("button", name="⚠ 'paper' saved in this file differs from 'paper' on this computer")
    expect(warn).to_be_visible()
    warn.click()
    w = page.get_by_role("dialog", name="'paper': saved in the file and on this computer")
    expect(w).to_contain_text("figure.figsize")
    answer = rendered(page, lambda: w.get_by_role("radio", name="on this computer").check())
    assert answer["size_mm"][0] == 70
    expect(view).to_contain_text("changed")
    answer = rendered(page, lambda: w.get_by_role("radio", name="saved in the file").check())
    assert answer["size_mm"][0] == 91


def test_the_legend_row_shows_places_and_saves_the_legend(viewer, new_page):
    """21.2, plan 28a D4: Show on gives one curve a legend; Where outside right makes room beside the
    plot (matplotlib's figure legend, kwargs.legend.loc); Save view keeps it in the file, and it
    reopens so; back inside, the figure legend goes."""
    path = ramp(viewer)
    page = new_page("Figure")
    fig, style = open_style(page)
    legend = style.get_by_role("group", name="Legend")
    answer = rendered(page, lambda: legend.get_by_label("Show", exact=True).select_option("off"))
    assert "legend_1" not in answer["svg"]
    answer = rendered(page, lambda: legend.get_by_label("Show", exact=True).select_option("on"))
    assert "legend_1" in answer["svg"]                                 # also for one curve
    expect(field(legend, "legend-show")).to_have_class(re.compile(r"\brow-unsaved\b"))
    inside = answer["spec"]["frame"]["box"][2]
    answer = rendered(page, lambda: legend.get_by_label("Where", exact=True).select_option("outside right"))
    assert answer["spec"]["frame"]["box"][2] < inside - 0.05           # the plot made room beside it
    save_view(page)
    saved = lbd.load(path).style
    assert saved["lbd"]["legend"] == {"show": "on"}
    assert saved["kwargs"]["legend"] == {"loc": "outside right upper"}
    page.get_by_role("button", name="Close ramp.lbd").click()
    expect(page.get_by_role("button", name="Close ramp.lbd")).to_have_count(0)     # closed, before it is opened again
    fig, style = open_style(page)
    legend = style.get_by_role("group", name="Legend")
    expect(legend.get_by_label("Where", exact=True)).to_have_value("outside right")
    answer = rendered(page, lambda: legend.get_by_label("Where", exact=True).select_option("upper left"))
    assert answer["spec"]["frame"]["box"][2] > inside - 0.05           # inside again: no room beside it


def renders_sent(page):
    """The style of each render request the page sends from now on (a list that fills up)."""
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json["style"]) if r.url.endswith("/api/render") else None)
    return sent


def test_a_number_applies_when_you_leave_the_field_as_one_step(viewer, new_page):
    """21.5k (F-006): typing 150 into DPI at a person's pace sent 150, then refused 1 and 15 with a
    red error each, and made three undo steps."""
    ramp(viewer)
    page = new_page("Figure")
    fig, style = open_style(page)
    page.wait_for_timeout(600)
    sent = renders_sent(page)
    dpi = style.get_by_label("DPI (PNG/JPG)")
    dpi.press_sequentially("150", delay=150)
    page.wait_for_timeout(600)
    assert sent == []                                                  # nothing while typing
    expect(dpi).not_to_have_attribute("aria-invalid", "true")
    rendered(page, lambda: dpi.press("Enter"))
    assert [s["rcparams"]["savefig.dpi"] for s in sent] == [150]
    expect(fig.locator(".error-text, [role=alert]")).to_have_count(0)
    undo = fig.get_by_role("group", name="View").get_by_role("button", name="Undo")
    rendered(page, lambda: undo.click())
    expect(dpi).to_have_value("")                                      # one step back: the preset's again
    expect(undo).to_be_disabled()


def test_a_number_outside_its_range_is_marked_and_not_sent(viewer, new_page):
    ramp(viewer)
    page = new_page("Figure")
    fig, style = open_style(page)
    page.wait_for_timeout(600)
    sent = renders_sent(page)
    width = style.get_by_label("Width (mm)", exact=True)
    width.fill("0")
    width.press("Enter")
    width.blur()
    expect(width).to_have_attribute("aria-invalid", "true")
    expect(width).to_have_attribute("title", "Outside the range: from 10 to 1000")
    page.wait_for_timeout(800)
    assert sent == []
    width.press("Escape")                                              # back to what it was
    expect(width).to_have_value("")
    expect(width).not_to_have_attribute("aria-invalid", "true")
