"""No sideways page scroll in a narrow window (plan 21.5j, F-009): below 700 px the top bar folds
Styles, Language modules and Help into a ⋯ menu (room for wider fonts, as Linux's DejaVu Sans),
and below 600 px a file's header puts its actions under the title and its path on one line (cut
with an ellipsis, the whole path in the tooltip)."""

import lbd
import numpy as np
import pytest
from pageui import open_file, row
from playwright.sync_api import Page, expect

LONG = "a folder with a rather long name for a narrow window"


@pytest.fixture
def deep_file(viewer):
    folder = viewer.data / LONG
    folder.mkdir()
    d = lbd.Dataset(title="A measurement with a title of some length")
    d.add_axis("t", np.arange(10.0), unit="s", label="Time")
    d.add_value("v", np.arange(10.0), axes="t", unit="V", label="Signal")
    d.save(folder / "sweep.lbd")
    return folder / "sweep.lbd"


def no_sideways_scroll(page: Page):
    page.wait_for_timeout(300)                                  # the layout after the resize
    width, inner = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert width <= inner, f"the page is {width} px wide in a {inner} px window"


@pytest.mark.parametrize("width", [360, 480, 600, 720])
def test_narrow_windows_have_no_sideways_scroll(deep_file, new_page, width):
    page = new_page()
    page.set_viewport_size({"width": 1280, "height": 800})       # the Files bar beside the page
    row(page, LONG).locator(".row-label").first.click()          # unfold the folder
    open_file(page, "sweep.lbd")
    head = page.locator(".tab-body:not([hidden]) .file-head-bar")
    expect(head.locator(".path-line")).to_have_attribute("title", str(deep_file))
    page.set_viewport_size({"width": width, "height": 800})
    no_sideways_scroll(page)
    # the head is one line at every width (plan 29, 10a): the path gives way first, then the title
    assert head.bounding_box()["height"] <= 44
    if width <= 520:
        expect(head.locator(".path-line")).to_be_hidden()
    # Explore's header too
    head.get_by_role("button", name="Open in Explore").click()
    expect(page.locator("main:not([hidden]) .file-head-bar")).to_be_visible()
    no_sideways_scroll(page)
    if width <= 480:
        # the settings pages through the ⋯ menu: the bar is measured, so it folds only where it must
        expect(page.get_by_role("button", name="Styles", exact=True)).to_have_count(0)
        page.get_by_role("button", name="More pages").click()
        page.get_by_role("menuitem", name="Styles").click()
        expect(page.get_by_role("button", name="More pages")).to_have_class("top-more active")
        no_sideways_scroll(page)
    else:
        expect(page.get_by_role("button", name="Styles", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="More pages")).to_have_count(0)
