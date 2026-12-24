"""Plan 43: over a plot the mouse pointer is LBD's own cross (dark arms on a light edge), not the
system's crosshair, which Windows can draw as a thin white cross, unseen on the white picture.

The mouse is moved, as a person does: Explore chooses the pointer again at every move (3.3.0 went back
to the system's crosshair at the first one)."""

import re

from pageui import LBDS_CROSS, row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames, small_map  # noqa: F401 - the fixture


def test_the_pointer_over_an_explore_plot_is_lbds_own(small_map, new_page):  # noqa: F811
    page = new_page("Explore")
    frames(page, lambda: row(page, "small_map.lbd").dblclick())
    overlay = explore(page).locator(".explore-overlay").first
    expect(overlay).to_have_css("cursor", LBDS_CROSS)
    box = overlay.bounding_box()

    def move(fx, fy):
        page.mouse.move(box["x"] + fx * box["width"], box["y"] + fy * box["height"], steps=3)

    for place in ((0.5, 0.5), (0.4, 0.6), (0.45, 0.4)):
        move(*place)
        expect(overlay).to_have_css("cursor", LBDS_CROSS)
    move(0.5, 0.985)                                             # over the axis' numbers, and back
    expect(overlay).to_have_css("cursor", "ew-resize")
    move(0.5, 0.5)
    expect(overlay).to_have_css("cursor", LBDS_CROSS)
    frames(page, lambda: explore(page).get_by_label("Plot type").select_option("curve"))
    move(0.45, 0.5)
    expect(overlay).to_have_css("cursor", LBDS_CROSS)
    page.mouse.down()                                            # a click puts a cursor there: over its line, its own pointer
    page.mouse.up()
    expect(explore(page).locator(".explore-pick")).to_be_visible()
    explore(page).get_by_role("button", name="Vertical", exact=True).click()
    own = set()
    for _ in range(3):                                           # (it stands on the nearest point; its answer may come late)
        box = overlay.bounding_box()                             # the cursors' panel opened: the plot is smaller
        for k in range(100):
            move(0.2 + 0.007 * k, 0.3)
            own.add(overlay.evaluate("e => e.style.cursor"))
        if "ew-resize" in own:
            break
    assert own == {"", "ew-resize"}
    move(0.2, 0.3)
    expect(overlay).to_have_css("cursor", LBDS_CROSS)

    # what the browser is given is a picture it can draw, dark arms on a light edge
    pointer = overlay.evaluate("e => getComputedStyle(e).cursor")
    assert "%23111" in pointer and "%23fff" in pointer
    size = page.evaluate("""async (url) => { const i = new Image(); i.src = url; await i.decode(); return [i.width, i.height]; }""",
                         re.match(r'url\("(.*)"\)', pointer).group(1))
    assert size == [24, 24]
