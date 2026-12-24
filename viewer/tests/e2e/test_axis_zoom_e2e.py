"""Plan 37 (6): the mouse on an axis changes only that axis. The wheel over its numbers zooms it, a
drag moves it, a double-click shows all of it; the other axis' limits stay exactly the same. Inside the
plot everything is as before. (The wheel over the numbers zoomed both axes, around a place outside the plot.)"""

import lbd
import numpy as np
import pytest
from pageui import LBDS_CROSS, row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames, small_map  # noqa: F401 - the fixture


def spot(page, meta, where, n=0):
    """A place on the page: "x", "y", "right" (on that axis' numbers) or "plot" (its middle)."""
    box = explore(page).locator(".explore-overlay").nth(n).bounding_box()
    left, top, w, h = (v / meta["dpr"] for v in meta["plot"])
    x, y = box["x"] + left, box["y"] + top
    return {"x": (x + w * 0.3, y + h + 14), "y": (x - 18, y + h * 0.3), "right": (x + w + 18, y + h * 0.3),
            "plot": (x + w / 2, y + h / 2), "corner": (x - 18, y + h + 14)}[where]


def wheel(page, meta, where, dy=-400, n=0):
    page.mouse.move(*spot(page, meta, where, n))
    return frames(page, lambda: page.mouse.wheel(0, dy))


def drag(page, start, by):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + by[0] / 2, start[1] + by[1] / 2)
    page.mouse.move(start[0] + by[0], start[1] + by[1])
    return frames(page, lambda: (page.mouse.move(start[0] + by[0] + 1, start[1] + by[1] + 1), page.mouse.up()))


def span(lim):
    return lim[1] - lim[0]


@pytest.mark.parametrize("kind", ["heatmap", "curve"])
def test_the_wheel_a_drag_and_a_double_click_on_an_axis_change_only_it(small_map, new_page, kind):  # noqa: F811
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "small_map.lbd").dblclick())
    if kind == "curve":
        meta = frames(page, lambda: explore(page).get_by_label("Plot type").select_option("curve"))
    follow = explore(page).get_by_role("button", name="Follow the data")
    expect(follow).to_have_attribute("aria-pressed", "true")

    one = wheel(page, meta, "y")
    assert one["xlim"] == meta["xlim"] and span(one["ylim"]) < 0.8 * span(meta["ylim"])
    place = meta["ylim"][1] - 0.3 * span(meta["ylim"])                   # the number under the mouse stays under it
    assert one["ylim"][1] - 0.3 * span(one["ylim"]) == pytest.approx(place, abs=0.02 * span(meta["ylim"]))
    expect(follow).to_have_attribute("aria-pressed", "false")            # a zoom of one's own
    two = wheel(page, one, "x")
    assert two["ylim"] == one["ylim"] and span(two["xlim"]) < 0.8 * span(meta["xlim"])

    moved = drag(page, spot(page, two, "y"), (40, 50))                   # (what moves sideways doesn't count)
    assert moved["xlim"] == two["xlim"] and span(moved["ylim"]) == pytest.approx(span(two["ylim"])) and moved["ylim"][0] > two["ylim"][0]
    expect(explore(page).locator(".explore-pick")).to_have_count(0)      # no cursor, no box

    back = frames(page, lambda: page.mouse.dblclick(*spot(page, moved, "y")))
    assert back["ylim"] == pytest.approx(meta["ylim"]) and back["xlim"] == moved["xlim"]
    expect(follow).to_have_attribute("aria-pressed", "false")            # as it was
    page.mouse.click(*spot(page, back, "x"))
    page.wait_for_timeout(400)
    expect(explore(page).locator(".explore-pick")).to_have_count(0)


def test_the_pointer_says_so_and_inside_the_plot_nothing_changed(small_map, new_page):  # noqa: F811
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "small_map.lbd").dblclick())
    overlay = explore(page).locator(".explore-overlay")
    for where, cursor in (("x", "ew-resize"), ("y", "ns-resize")):
        page.mouse.move(*spot(page, meta, where))
        expect(overlay).to_have_css("cursor", cursor)
        assert "double-click: show all of it" in overlay.get_attribute("title")
    page.mouse.move(*spot(page, meta, "plot"))
    expect(overlay).to_have_css("cursor", LBDS_CROSS)
    assert not overlay.get_attribute("title")
    both = wheel(page, meta, "plot")
    assert span(both["xlim"]) < span(meta["xlim"]) and span(both["ylim"]) < span(meta["ylim"])
    page.keyboard.down("Alt")
    one = wheel(page, both, "plot")
    page.keyboard.up("Alt")
    assert one["xlim"] == both["xlim"] and span(one["ylim"]) < span(both["ylim"])
    page.mouse.click(*spot(page, one, "plot"))
    expect(explore(page).locator(".explore-pick")).to_be_visible()


def test_a_log_axis_a_right_hand_axis_and_a_panel_that_follows(viewer, new_page):
    x = np.logspace(0, 3, 61)
    d = lbd.Dataset(title="Two units")
    d.add_axis("t", x, unit="s")
    d.add_value("v", 1 + np.sin(x / 100), axes="t", unit="V")
    d.add_value("i", 5 + np.cos(x / 100), axes="t", unit="A")
    d.plot = {"kind": "curve", "x": "t", "values": ["v", "i"], "axes": {"xscale": "log"}}
    d.save(viewer.data / "units.lbd")
    page = new_page("Explore")
    meta = frames(page, lambda: row(page, "units.lbd").dblclick())
    assert meta["xscale"] == "log" and meta["right"]
    one = wheel(page, meta, "right")                                     # left and right move together
    assert one["xlim"] == meta["xlim"] and span(one["ylim"]) < span(meta["ylim"])
    two = wheel(page, one, "x", -300)
    assert two["ylim"] == one["ylim"] and two["xlim"][0] > 0
    assert np.log(two["xlim"][1] / two["xlim"][0]) < 0.9 * np.log(meta["xlim"][1] / meta["xlim"][0])

    # a second panel on the same axis follows along x, not along y (the sync as it starts)
    explore(page).get_by_role("button", name="+ Panel ▾").click()
    frames(page, lambda: page.get_by_role("menuitem").first.click())
    expect(explore(page).locator(".panel")).to_have_count(2)
    page.wait_for_timeout(500)
    shown = [explore(page).locator(".panel").nth(k) for k in (0, 1)]
    asked = []
    page.on("request", lambda r: asked.append(r.post_data_json) if r.url.endswith("/render") else None)
    box = shown[1].locator(".explore-overlay").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] - 12)
    page.mouse.wheel(0, -300)
    page.wait_for_timeout(900)
    lims = [a["xlim"] for a in asked if a.get("xlim")]
    assert len(lims) >= 2 and max(span(v) for v in lims[-2:]) == pytest.approx(min(span(v) for v in lims[-2:]), rel=1e-3)


def test_data_outside_the_view_is_said_never_a_blank_plot(small_map, new_page):  # noqa: F811
    """With a zoom kept (Follow the data off), Scale 0 to 1 moved the data out of the view: an empty plot, no word."""
    page = new_page("Explore")
    frames(page, lambda: row(page, "small_map.lbd").dblclick())
    meta = frames(page, lambda: explore(page).get_by_label("Plot type").select_option("curve"))
    wheel(page, meta, "y", -200)
    fold = explore(page).get_by_role("button", name="+ Add operation ▾")
    if not fold.is_visible():
        explore(page).get_by_text("Processing", exact=True).click()
    fold.click()
    frames(page, lambda: page.get_by_role("menuitem", name="Scale 0 to 1").click())
    hint = explore(page).locator(".out-of-view")
    expect(hint).to_contain_text("The data is outside what is in view.")
    shown = frames(page, lambda: hint.get_by_role("button", name="Show all").click())
    assert shown["ylim"][0] <= 0 and shown["ylim"][1] >= 1
    expect(hint).to_have_count(0)
