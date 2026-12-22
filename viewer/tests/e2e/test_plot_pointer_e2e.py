"""Plan 43: over a plot the mouse pointer is LBD's own cross (dark arms on a light edge), not the
system's crosshair, which Windows can draw as a thin white cross, unseen on the white picture."""

from pageui import row
from test_explore_e2e import explore, frames, small_map  # noqa: F401 - the fixture


def test_the_pointer_over_an_explore_plot_is_lbds_own(small_map, new_page):  # noqa: F811
    page = new_page("Explore")
    frames(page, lambda: row(page, "small_map.lbd").dblclick())
    pointer = explore(page).locator(".explore-overlay").first.evaluate("e => getComputedStyle(e).cursor")
    assert pointer.startswith('url("data:image/svg+xml,') and pointer.endswith("12 12, crosshair")
    assert "%23111" in pointer and "%23fff" in pointer          # dark arms on a light edge
