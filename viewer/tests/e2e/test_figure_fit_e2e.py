"""Zoom: Fit shows the whole figure, its width and its height (plan 26, F-1215: on a laptop at
1366 × 768 it fitted the width only, and the figure's bottom was out of view)."""

import pytest

from pageui import row, section
from test_figure_view_e2e import make
from test_histogram_e2e import rendered


@pytest.mark.parametrize("width,height", [(1366, 768), (1100, 600), (800, 700)])
def test_fit_shows_the_whole_figure(viewer, new_page, width, height):
    make(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "ramp.lbd").dblclick())
    page.set_viewport_size({"width": width, "height": height})
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    # a tall figure: its height is what limits it
    h = section(fig, "Style").get_by_label("Height (mm)", exact=True)
    rendered(page, lambda: (h.fill("150"), h.press("Enter")))
    page.wait_for_timeout(300)
    box = fig.locator(".figure").bounding_box()
    img = fig.locator(".figure img").bounding_box()
    assert img["height"] <= box["height"] + 1 and img["width"] <= box["width"] + 1
    assert img["y"] + img["height"] <= height + 1                                  # in the window
