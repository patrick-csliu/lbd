"""'100% (print size)' the same real size on every screen (plan 22.11): a screen is calibrated
once in ⚙ Settings → Display (physical pixels per mm, kept in the viewer's settings, so every
browser shares it); a screen without a calibration says "approximate", and keeps 96 dpi at the
pixel ratio it was first seen at (28.19), so a zoom cancels out there too."""

import re
import time

import pytest
from playwright.sync_api import expect

from lbd_viewer import screen as system_screen

SCREEN = {"width": 1920, "height": 1080}
PHYSICAL = 5.0          # the calibration made here: 5 physical pixels per mm


@pytest.fixture(autouse=True)
def system_says(monkeypatch):
    """The size the system reports for the screen: none, unless a test sets one (the computer
    running the tests has a screen of its own)."""
    said = {"size": None}
    monkeypatch.setattr(system_screen, "_query", lambda: lambda: said["size"])
    return said


def open_page(browser, viewer, dpr, screen=SCREEN):
    c = browser.new_context(viewport={"width": 1280, "height": 800}, screen=screen, device_scale_factor=dpr)
    page = c.new_page()
    page.goto(viewer.url)
    expect(page).to_have_title(re.compile(r"Page \d+$"))
    return c, page


def real_calibrations(cfg):
    """The screens calibrated by hand: without the automatic approximate values (28.19)."""
    return {k: v for k, v in cfg.settings()["display"]["screens"].items()
            if not (isinstance(v, dict) and v.get("approximate"))}


def wait_for(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("the viewer's settings didn't change in time")
        time.sleep(0.05)


def display_settings(page):
    page.get_by_role("button", name="Settings", exact=True).click()
    d = page.get_by_role("dialog", name="Settings")
    d.get_by_role("tab", name="Display").click()
    return d


def calibrate(page):
    """Settings → Display: the bar measured as bar × pixel ratio ÷ PHYSICAL mm."""
    d = display_settings(page)
    state = d.locator("[data-setting='display.calibration']")
    expect(state).to_contain_text("100% (approximate)")
    bar = float(d.locator(".calibration-bar").get_attribute("data-css-px"))
    # drawn as long as it says (once the dialog's opening animation is over)
    page.wait_for_function("b => Math.abs(document.querySelector('.calibration-bar').getBoundingClientRect().width - b) < 0.5", arg=bar)
    dpr = page.evaluate("devicePixelRatio")
    d.get_by_label("Measured length of the bar in mm").fill(f"{bar * dpr / PHYSICAL:.6f}")
    d.get_by_role("button", name="Save for this screen").click()
    expect(state).to_contain_text("100% (print size)")
    d.get_by_role("button", name="Close the settings").click()


def test_a_calibration_keeps_this_screens_physical_pixels_per_mm(viewer, browser, cfg):
    c, page = open_page(browser, viewer, 1.5)
    try:
        calibrate(page)
    finally:
        c.close()
    kept = cfg.settings()["display"]["screens"]["1920x1080"]
    assert abs(kept["px_per_mm"] - PHYSICAL) < 1e-4 and kept["physical"] == "2880x1620"   # 1920 × 1.5
    # the same screen at another zoom or display scaling: still calibrated, the bar a card's width
    c, page = open_page(browser, viewer, 2)
    try:
        d = display_settings(page)
        expect(d.locator("[data-setting='display.calibration']")).to_contain_text("100% (print size)")
        bar = float(d.locator(".calibration-bar").get_attribute("data-css-px"))
        assert abs(bar * 2 / PHYSICAL - 85.6) < 0.5          # in device pixels: 85.6 mm
    finally:
        c.close()


def test_after_a_display_scaling_change_the_calibration_is_found_again(viewer, browser, cfg):
    """F-705: 2880 × 1620 pixels calibrated at 150 %, then the system set to 200 %: the browser
    reports 1440 × 810, and the calibration of that physical screen is used."""
    cfg.set_display({"screens": {"1920x1080": {"px_per_mm": PHYSICAL, "physical": "2880x1620"}}})
    c, page = open_page(browser, viewer, 2, screen={"width": 1440, "height": 810})
    try:
        d = display_settings(page)
        expect(d.locator("[data-setting='display.calibration']")).to_contain_text("100% (print size)")
    finally:
        c.close()


def test_an_old_calibration_without_its_size_still_works(viewer, browser, cfg):
    cfg.set_display({"screens": {"1920x1080": PHYSICAL}})
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        expect(d.locator("[data-setting='display.calibration']")).to_contain_text("100% (print size)")
    finally:
        c.close()


def test_the_systems_size_of_another_monitor_is_not_offered(viewer, browser, cfg, system_says):
    """F-710: the system says its primary monitor's size; this page is on a screen of other pixels."""
    system_says["size"] = (597.0, 336.0, 2560, 1440)
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        expect(d.locator(".calibration-bar")).to_be_visible()
        expect(d.get_by_text("Your screen says it is")).to_have_count(0)
    finally:
        c.close()


def test_the_systems_size_is_the_bars_starting_length_never_saved_by_itself(viewer, browser, cfg, system_says):
    system_says["size"] = (480.0, 270.0, 1920, 1080)     # 1920 CSS px over 480 mm: 4 px per mm
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        expect(d.get_by_text("Your screen says it is 480 mm wide")).to_be_visible()
        expect(d.locator(".calibration-bar")).to_have_attribute("data-css-px", str(round(85.6 * 4)))
        expect(d.locator("[data-setting='display.calibration']")).to_contain_text("100% (approximate)")
    finally:
        c.close()
    assert real_calibrations(cfg) == {}


def test_a_wrong_length_is_said_and_not_saved(viewer, browser, cfg):
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        field = d.get_by_label("Measured length of the bar in mm")
        field.fill("0")
        expect(d.get_by_text("a number above 0")).to_be_visible()
        expect(d.get_by_role("button", name="Save for this screen")).to_be_disabled()
        field.fill("0.01")
        expect(d.get_by_text("which no screen has")).to_be_visible()
        expect(d.get_by_role("button", name="Save for this screen")).to_be_disabled()
    finally:
        c.close()
    assert real_calibrations(cfg) == {}


def test_reset_forgets_this_screen_only(viewer, browser, cfg):
    cfg.set_display({"screens": {"1920x1080": 5.0, "2560x1440": 6.0}})
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        state = d.locator("[data-setting='display.calibration']")
        expect(state).to_contain_text("100% (print size)")
        d.locator(".calibration-actions").get_by_role("button", name="Reset", exact=True).click()
        expect(state).to_contain_text("100% (approximate)")
        # the other screen's calibration stays; this one has its approximate value again (28.19)
        wait_for(lambda: "1920x1080" in cfg.settings()["display"]["screens"])
        assert real_calibrations(cfg) == {"2560x1440": 6.0}
        assert cfg.settings()["display"]["screens"]["1920x1080"]["approximate"] is True
    finally:
        c.close()


def test_resetting_the_display_section_says_every_screen_is_forgotten(viewer, browser, cfg):
    """F-709: the section's reset forgets other monitors' calibrations too: the question says so."""
    cfg.set_display({"screens": {"1920x1080": 5.0, "2560x1440": 6.0}})
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        d.get_by_role("button", name="Reset this section…").click()
        ask = page.locator("dialog.confirm-dialog")
        expect(ask).to_contain_text("calibration of every screen is forgotten")
        ask.get_by_role("button", name="Cancel").click()
    finally:
        c.close()
    assert len(cfg.settings()["display"]["screens"]) == 2


# ---- the Styles page's Real size

def styles(page):
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    expect(page.locator(".styles-page")).to_be_visible()
    return page.locator(".styles-page")


def real_size(page):
    """The Styles page on the preset "wide" (120 × 70 mm) at Real size."""
    s = styles(page)
    s.locator(".style-list").get_by_role("button", name=re.compile("^wide")).click()
    expect(s.locator(".style-editor h2")).to_contain_text("wide")
    s.get_by_role("button", name="Real size").click()
    expect(s.locator(".styles-preview img")).to_be_visible()
    return s


def test_after_a_calibration_real_size_is_the_same_at_every_pixel_ratio(viewer, browser, cfg):
    """The picture's width in device pixels ÷ the screen's physical pixels per mm is the style's
    width in mm, whatever the pixel ratio (a browser zoom, the system's display scaling)."""
    cfg.store.save("wide", {"lbd_style": 4, "rcparams": {"figure.figsize": [120 / 25.4, 70 / 25.4]}})
    c, page = open_page(browser, viewer, 1)
    try:
        calibrate(page)
    finally:
        c.close()
    for dpr in (1, 1.5, 2):
        c, page = open_page(browser, viewer, dpr)
        try:
            s = real_size(page)
            expect(s.locator(".print-scale")).to_contain_text("100% (print size)")
            # the picture itself (its content box: the frame and padding around it are the page's)
            mm = s.locator(".styles-preview img").evaluate("e => parseFloat(getComputedStyle(e).width)") * dpr / PHYSICAL
            assert abs(mm - 120) < 0.5, f"at pixel ratio {dpr} the picture is {mm:.2f} mm wide, not 120"
        finally:
            c.close()


def test_on_a_screen_without_a_calibration_real_size_is_approximate(viewer, browser, cfg):
    cfg.store.save("wide", {"lbd_style": 4, "rcparams": {"figure.figsize": [120 / 25.4, 70 / 25.4]}})
    cfg.set_display({"screens": {"2560x1440": 6.0}})     # another screen's calibration
    c, page = open_page(browser, viewer, 1)
    try:
        s = real_size(page)
        note = s.locator(".print-scale")
        expect(note).to_contain_text("100% (approximate)")
        width = s.locator(".styles-preview img").evaluate("e => parseFloat(getComputedStyle(e).width)")
        assert abs(width - 120 * 96 / 25.4) < 1                      # 96 pixels per inch
        note.get_by_role("button", name="Calibrate this screen").click()
        d = page.get_by_role("dialog", name="Settings")
        expect(d.get_by_role("tab", name="Display")).to_have_attribute("aria-selected", "true")
    finally:
        c.close()


def test_on_a_screen_not_calibrated_a_zoom_leaves_real_size_unchanged(viewer, browser, cfg):
    """28.19: the first sight of a screen keeps 96 dpi at that pixel ratio (marked approximate), so a
    later browser zoom (an emulated pixel ratio) leaves the picture's size × ratio unchanged, as on
    a calibrated screen; it still says approximate."""
    cfg.store.save("wide", {"lbd_style": 4, "rcparams": {"figure.figsize": [120 / 25.4, 70 / 25.4]}})
    device_px = []
    for dpr in (1, 1.5, 2):
        c, page = open_page(browser, viewer, dpr)
        try:
            wait_for(lambda: "1920x1080" in cfg.settings()["display"]["screens"])
            s = real_size(page)
            expect(s.locator(".print-scale")).to_contain_text("100% (approximate)")
            # the picture once the page has the kept value (it first draws at 96 dpi of this zoom)
            page.wait_for_function(
                "([d, w]) => Math.abs(parseFloat(getComputedStyle(document.querySelector('.styles-preview img')).width) * d - w) < 1",
                arg=[dpr, 120 * 96 / 25.4])
            device_px.append(s.locator(".styles-preview img").evaluate("e => parseFloat(getComputedStyle(e).width)") * dpr)
        finally:
            c.close()
    assert max(device_px) - min(device_px) < 1, device_px
    kept = cfg.settings()["display"]["screens"]["1920x1080"]
    assert kept["approximate"] is True and abs(kept["px_per_mm"] - 96 / 25.4) < 1e-6 and kept["physical"] == "1920x1080"
    # Settings → Display says so; a calibration replaces it
    c, page = open_page(browser, viewer, 1)
    try:
        d = display_settings(page)
        expect(d.locator("[data-setting='display.calibration']")).to_contain_text("Not calibrated: about 96 dpi")
        d.get_by_role("button", name="Close the settings").click()
        calibrate(page)
    finally:
        c.close()
    assert "approximate" not in cfg.settings()["display"]["screens"]["1920x1080"]


def test_the_figure_pages_100_percent_is_the_printed_size(viewer, browser, cfg):
    """The Figure page's Zoom 100 % uses the same calibration (plan 22.11, lane A's hookup)."""
    import numpy as np

    import lbd
    from pageui import row
    from test_histogram_e2e import rendered

    d = lbd.Dataset("print")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s")
    d.add_value("v", t, axes="t", unit="V")
    d.style = {"rcparams": {"figure.figsize": [120 / 25.4, 70 / 25.4]}}
    for n in (1, 2):                                    # a file per page: one page owns an open file
        d.save(viewer.data / f"print{n}.lbd")
    c, page = open_page(browser, viewer, 1)
    try:
        calibrate(page)
    finally:
        c.close()
    for dpr in (1, 2):
        c = browser.new_context(viewport={"width": 1280, "height": 800}, screen=SCREEN, device_scale_factor=dpr)
        c.add_init_script("try { sessionStorage.setItem('lbd-sidebar-scope', 'folders') } catch (e) {}")
        page = c.new_page()
        page.goto(viewer.url)
        try:
            expect(page).to_have_title(re.compile(r"Page \d+$"))
            page.get_by_role("tab", name="Figure", exact=True).click()
            rendered(page, lambda: row(page, f"print{dpr}.lbd").dblclick())
            fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
            zoom = fig.get_by_label("Zoom")
            zoom.select_option("1")
            expect(zoom.locator("option[value='1']")).to_have_text("100% (print size)")
            mm = fig.locator(".figure img").evaluate("e => parseFloat(getComputedStyle(e).width)") * dpr / PHYSICAL
            assert abs(mm - 120) < 0.5, f"at pixel ratio {dpr} the figure is {mm:.2f} mm wide, not 120"
        finally:
            c.close()
