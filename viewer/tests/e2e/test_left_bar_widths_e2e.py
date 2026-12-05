"""The left bar (plan 30 §3b: the Files icon and plugins' views) takes 40 px beside Explore and
Figure; the width rules don't count it, so the pages lay out at the same window widths as before
the bar (plan 30h, review-today F1-F3): the inspector stays at the right, the controls stay beside
the plot, the Export row stays one line."""

import pytest
from playwright.sync_api import expect

from pageui import row
from test_explore_e2e import explore, frames
from test_histogram_e2e import rendered


def area(page):
    """The width Explore's inspector place is chosen by (its body), and whether the left bar is there."""
    return page.evaluate(
        """() => {
          const frame = [...document.querySelectorAll('.work-frame')].find((f) => !f.hidden);
          const body = document.querySelector('main:not([hidden]) .explore-body');
          return { page: body.clientWidth, bar: frame.classList.contains('has-left-bar') };
        }"""
    )


@pytest.mark.parametrize("width,files", [(1420, "beside"), (1120, "closed")])
def test_the_inspector_stays_at_the_right_as_without_the_bar(viewer, new_page, width, files):
    page = new_page("Explore")
    frames(page, lambda: row(page, "a.lbd").dblclick())               # opened at 1280×800, then resized
    page.set_viewport_size({"width": width, "height": 900})
    page.wait_for_timeout(600)
    sidebar = page.locator("aside.sidebar")
    if files == "beside":
        expect(sidebar).to_be_visible()
    else:
        expect(sidebar).to_be_hidden()                  # a narrow window: Files floats, closed
    a = area(page)
    assert a["bar"] and 1060 <= a["page"] < 1100        # under 1100 px only because of the bar
    expect(explore(page).get_by_label("Width of the inspector")).to_be_visible()
    expect(explore(page).get_by_label("Height of the inspector")).to_have_count(0)
    expect(explore(page).locator(".controls-toggle")).to_be_hidden()      # the controls beside the plot


def test_the_figure_toolbar_is_one_line_at_1440_with_files_beside(viewer, new_page):
    page = new_page("Figure")
    page.set_viewport_size({"width": 1440, "height": 900})
    rendered(page, lambda: row(page, "a.lbd").dblclick())
    expect(page.locator("aside.sidebar")).to_be_visible()
    fig = page.locator("main:not([hidden]) .tab-body:not([hidden])")
    tops = [round(fig.get_by_label("Zoom").bounding_box()["y"] + fig.get_by_label("Zoom").bounding_box()["height"] / 2)]
    for name in ("PDF", "Copy picture"):
        b = fig.get_by_role("button", name=name).bounding_box()
        tops.append(round(b["y"] + b["height"] / 2))
    assert max(tops) - min(tops) <= 4, tops             # Zoom, PDF and Copy picture on one line
