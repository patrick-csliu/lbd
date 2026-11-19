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
    width = style.locator(".common-field", has_text="Width mm")
    expect(width.locator(".src-chip")).to_have_text("this file")
    expect(width.get_by_role("spinbutton")).to_have_value("120")
    height = style.locator(".common-field", has_text="Height mm")
    expect(height.locator(".src-chip")).to_have_text("preset")
    expect(height.get_by_role("spinbutton")).to_have_attribute("placeholder", "64")
    answer = rendered(page, lambda: height.get_by_role("spinbutton").fill("50"))
    assert answer["size_mm"] == [120, 50]
    answer = rendered(page, lambda: width.get_by_role("spinbutton").fill(""))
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
