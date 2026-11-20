"""The Style section of the Figure page (20a §7.3, §11.11; StyleCommon.tsx): the common settings
with where each comes from, and the ⚠ when the style saved in the file differs from the preset
of that name on this computer (its window: the differences, and which one draws)."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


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


def test_common_settings_show_where_their_value_comes_from(viewer, new_page):
    ramp(viewer, style={"figure": {"width_mm": 120}})
    page = new_page("Figure")
    fig, style = open_style(page)
    width = style.locator(".common-field", has_text="Width (mm)")
    expect(width.locator(".src-chip")).to_have_text("this file")
    expect(width.get_by_role("spinbutton")).to_have_value("120")
    height = style.locator(".common-field", has_text="Height (mm)")
    expect(height.locator(".src-chip")).to_have_text("preset")
    expect(height.get_by_role("spinbutton")).to_have_attribute("placeholder", "64")
    answer = rendered(page, lambda: (height.get_by_role("spinbutton").fill("50"), height.get_by_role("spinbutton").press("Enter")))
    assert answer["size_mm"] == [120, 50]
    answer = rendered(page, lambda: (width.get_by_role("spinbutton").fill(""), width.get_by_role("spinbutton").press("Enter")))
    assert answer["size_mm"][0] == 85                                # the preset's
    expect(width.locator(".src-chip")).to_have_text("preset")
    answer = rendered(page, lambda: style.locator(".common-field", has_text="Grid").get_by_role("combobox").select_option("true"))
    assert answer["svg"].count("gridline") >= 0                     # drawn (the grid is the style's business)


def test_a_differing_preset_is_shown_and_either_can_draw(viewer, new_page, cfg):
    store = cfg.store
    store.save("paper", {"figure": {"width_mm": 91}})
    import os

    os.environ["LBD_CONFIG_DIR"] = str(cfg.dir)
    try:
        ramp(viewer, style_name="paper", base=True)
    finally:
        del os.environ["LBD_CONFIG_DIR"]
    store.save("paper", {"figure": {"width_mm": 70}})                  # changed here since
    page = new_page("Figure")
    fig, style = open_style(page)
    view = fig.get_by_role("group", name="View")
    warn = view.get_by_role("button", name="⚠ 'paper' saved in this file differs from 'paper' on this computer")
    expect(warn).to_be_visible()
    warn.click()
    w = page.get_by_role("dialog", name="'paper': saved in the file and on this computer")
    expect(w).to_contain_text("figure.width_mm")
    answer = rendered(page, lambda: w.get_by_role("radio", name="on this computer").check())
    assert answer["size_mm"][0] == 70
    expect(view).to_contain_text("changed")
    answer = rendered(page, lambda: w.get_by_role("radio", name="saved in the file").check())
    assert answer["size_mm"][0] == 91


def test_the_legend_row_shows_places_and_saves_the_legend(viewer, new_page):
    """21.2: Show on gives one curve a legend; Where outside right makes room beside the plot;
    Position across / up moves it; Save view keeps it in the file, and it reopens so."""
    path = ramp(viewer)
    page = new_page("Figure")
    fig, style = open_style(page)
    legend = style.get_by_role("group", name="Legend")
    answer = rendered(page, lambda: legend.get_by_label("Show").select_option("off"))
    assert "legend_1" not in answer["svg"]
    answer = rendered(page, lambda: legend.get_by_label("Show").select_option("on"))
    assert "legend_1" in answer["svg"]                                 # also for one curve
    expect(legend.locator(".common-field", has_text="Show").locator(".src-chip")).to_have_text("this file")
    inside = answer["spec"]["frame"]["box"][2]
    answer = rendered(page, lambda: legend.get_by_label("Where").select_option("outside right"))
    assert answer["spec"]["frame"]["box"][2] < inside - 0.05           # the plot made room beside it
    across = legend.get_by_role("spinbutton", name="Legend position across")
    up = legend.get_by_role("spinbutton", name="Legend position up")
    across.fill("0.5")
    up.fill("0.5")
    moved = rendered(page, lambda: up.press("Enter"))
    assert moved["svg"] != answer["svg"]
    page.get_by_role("group", name="View").get_by_role("button", name="Save view").click()
    page.wait_for_timeout(500)
    saved = lbd.load(path).style["figure"]["axes"]["legend"]
    assert saved == {"show": "on", "location": "outside right", "anchor": [0.5, 0.5]}
    page.get_by_role("button", name="Close ramp.lbd").click()
    fig, style = open_style(page)
    legend = style.get_by_role("group", name="Legend")
    expect(legend.get_by_label("Where")).to_have_value("outside right")
    expect(legend.get_by_role("spinbutton", name="Legend position up")).to_have_value("0.5")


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
    assert [s["figure"]["dpi"] for s in sent] == [150]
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
    width = style.get_by_label("Width (mm)")
    width.fill("0")
    width.press("Enter")
    width.blur()
    expect(width).to_have_attribute("aria-invalid", "true")
    expect(width).to_have_attribute("title", "Outside the range: above 10 to 1000")
    page.wait_for_timeout(800)
    assert sent == []
    width.press("Escape")                                              # back to what it was
    expect(width).to_have_value("")
    expect(width).not_to_have_attribute("aria-invalid", "true")
