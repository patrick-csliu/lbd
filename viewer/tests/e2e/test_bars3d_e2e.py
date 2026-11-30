"""3D bars in a real browser: dragging turns the picture, the wheel zooms, keys turn, a click reads
a bar, and nothing of a flat plot is left on the page."""

import lbd
import mock_values as mock
import numpy as np
from pageui import open_file, open_in_figure, plot_type, row
from playwright.sync_api import Page, expect
from test_explore_e2e import explore, frames


def files(viewer):
    mock.density_matrix(False).save(viewer.data / "rho.lbd")
    mock.assignment_matrix(True).save(viewer.data / "assign.lbd")


def open_bars(page: Page, name: str = "assign.lbd"):
    frames(page, lambda: row(page, name).dblclick())
    meta = frames(page, lambda: explore(page).get_by_label("Plot type").select_option("bars3d"))
    # the page has taken the first picture's angle (the angle to turn from): a drag before that
    # turns nothing (on a slow machine the picture arrives a moment before the page uses it)
    expect(explore(page).get_by_label("Elevation")).to_have_value("35")
    return meta


# the part of the first panel's picture that is seen: the picture as clipped by its panel (a
# picture of the layout before can still be taller than its panel for a moment)
SEEN = """el => { const a = el.getBoundingClientRect(), p = (el.closest('.panel') || el).getBoundingClientRect();
  const x0 = Math.max(a.left, p.left), x1 = Math.min(a.right, p.right);
  const y0 = Math.max(a.top, p.top), y1 = Math.min(a.bottom, p.bottom);
  return {x: x0, y: y0, width: x1 - x0, height: y1 - y0}; }"""


def middle(page: Page):
    """The middle of the picture as seen, once it stays where it is (on a busy computer the
    panel's layout settles later, 16.3: a drag that starts before would be measured from
    elsewhere, or start in the next panel)."""
    overlay = explore(page).locator(".explore-overlay").first
    box = None
    for _ in range(40):
        was, box = box, overlay.evaluate(SEEN)
        if was == box:
            break
        page.wait_for_timeout(150)
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def drag(page: Page, dx: float, dy: float):
    x, y = middle(page)
    page.mouse.move(x, y)
    page.mouse.down()
    for k in (1, 2, 3, 4):
        page.mouse.move(x + dx * k / 4, y + dy * k / 4)
        page.wait_for_timeout(60)
    page.mouse.up()


def turned(page: Page, azim: int):
    """Wait until the page shows the angle a drag turned to: on a slow machine the drag's last
    picture comes after a moment without one (frames' wait), and an action then starts too soon."""
    expect(explore(page).get_by_label("Azimuth")).to_have_value(str(azim))


def wheel(page: Page, by: float):
    page.mouse.move(*middle(page))
    page.mouse.wheel(0, by)


def test_the_type_is_in_the_menu_and_greyed_above_the_limit(viewer, new_page):
    d = lbd.Dataset(title="Big")
    d.add_axis("a", np.arange(70.0))
    d.add_axis("b", np.arange(70.0))
    d.add_value("v", np.ones((70, 70)), axes=["a", "b"])
    d.save(viewer.data / "big.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "big.lbd").dblclick())
    option = explore(page).get_by_label("Plot type").locator("option[value=bars3d]")
    expect(option).to_have_attribute("disabled", "")
    expect(option).to_have_attribute("title", "3D bars show at most 64 × 64 cells; this has 70 × 70. Use Matrix.")


def test_a_drag_turns_the_picture(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    first = open_bars(page)
    assert first["angle"] == {"elev": 35, "azim": -50, "zoom": 1}
    last = frames(page, lambda: drag(page, 100, 50))
    assert last["angle"]["azim"] == -90 and last["angle"]["elev"] == 55
    assert last["draft"] is False                           # the sharp picture at rest


def quiet(page: Page, arrived: list, still_ms: int = 1000, limit_ms: int = 20_000):
    """Wait until no picture has arrived for `still_ms` (the panels have settled): a fixed wait
    let a new panel's late pictures count as the turn's (plan 19, 19.2)."""
    waited, last, count = 0, 0, len(arrived)
    while waited < limit_ms:
        page.wait_for_timeout(100)
        waited += 100
        if len(arrived) != count:
            count, last = len(arrived), waited
        elif waited - last >= still_ms:
            return
    raise AssertionError("the pictures didn't settle")


def test_turning_never_moves_another_panel(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page, "rho.lbd")
    arrived = []
    page.on("response", lambda r: arrived.append(r.headers.get("x-lbd-frame", "")) if r.url.endswith("/render") else None)
    explore(page).get_by_role("button", name="+ Panel").click()
    with page.expect_response(lambda r: r.url.endswith("/render")):
        page.get_by_role("menuitem").first.click()
    quiet(page, arrived)                                    # both panels drawn, sizes settled
    # the 3D panel made the active one first (the new panel is): on a slow machine the switch, and
    # what it redraws, came during the drag
    explore(page).locator(".panel").first.locator(".panel-title").click()
    expect(explore(page).get_by_label("Azimuth")).to_have_value("-50")
    quiet(page, arrived)
    before = len(arrived)
    with page.expect_response(lambda r: r.url.endswith("/render"), timeout=30_000):
        drag(page, 40, 0)                                   # its first picture (over 1 s on a slow machine)
    quiet(page, arrived)
    seen = arrived[before:]
    assert seen and all('"angle"' in s for s in seen if s)  # only the turned 3D panel drew


def test_the_boxes_follow_and_set_the_angle(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    elevation, azimuth = explore(page).get_by_label("Elevation"), explore(page).get_by_label("Azimuth")
    expect(elevation).to_have_value("35")
    frames(page, lambda: drag(page, 100, 0))
    expect(azimuth).to_have_value("-90")

    def type_it():
        elevation.fill("10")
        elevation.press("Enter")

    assert frames(page, type_it)["angle"]["elev"] == 10
    meta = frames(page, lambda: explore(page).get_by_role("button", name="Default angle").click())
    assert meta["angle"] == {"elev": 35, "azim": -50, "zoom": 1}


def test_the_wheel_zooms_and_stops_at_its_limits(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    assert frames(page, lambda: wheel(page, -200))["angle"]["zoom"] > 1
    assert frames(page, lambda: wheel(page, -5000))["angle"]["zoom"] == 3
    assert frames(page, lambda: wheel(page, 9000))["angle"]["zoom"] == 0.5


def test_keys_turn_and_home_resets(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    overlay = explore(page).locator(".explore-overlay").first
    overlay.focus()
    assert frames(page, lambda: page.keyboard.press("ArrowRight"))["angle"]["azim"] == -55
    assert frames(page, lambda: page.keyboard.press("Shift+ArrowUp"))["angle"]["elev"] == 50
    assert frames(page, lambda: page.keyboard.press("Home"))["angle"] == {"elev": 35, "azim": -50, "zoom": 1}


def test_reset_view_resets_the_angle(viewer, new_page):
    """⟲ Reset view brings the default angle back (a double-click on the plot no longer does: its
    first click reads a bar, plan 20.14)."""
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    frames(page, lambda: drag(page, 50, 0))
    meta = frames(page, lambda: explore(page).get_by_role("button", name="Reset view").click())
    assert meta["angle"]["azim"] == -50


def test_a_click_reads_a_bar(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    meta = open_bars(page)
    # the tall bars run along the picture's diagonal: the panel's middle holds a bar's top or nothing,
    # so ask the server where a top is by trying a few places
    numbers = explore(page).locator(".cursor-numbers")
    box = explore(page).locator(".explore-overlay").first.bounding_box()
    for fx in (0.3, 0.4, 0.5, 0.6):
        for fy in (0.2, 0.3, 0.4, 0.5, 0.6):
            with page.expect_response(lambda r: r.url.endswith("/pick")) as answer:
                page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
            if answer.value.json()["pick"]:
                pick = answer.value.json()["pick"]
                expect(numbers).to_contain_text(f"Prepared = {pick['row']}")
                expect(numbers).to_contain_text(f"Measured = {pick['column']}")
                expect(numbers).to_contain_text("Probability = ")
                return
    assert False, f"no bar found in {meta['plot']}"


def test_nothing_2d_is_shown(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    main = explore(page)
    expect(main.get_by_role("button", name="Cuts", exact=True)).to_have_count(0)
    expect(main.get_by_role("button", name="Limits", exact=True)).to_have_count(0)
    expect(main.get_by_role("button", name="Crosshair")).to_have_count(0)
    page.mouse.move(*middle(page))
    expect(main.locator(".mouse-at")).to_have_count(0)


def test_the_angle_is_remembered(viewer, cfg, new_page):
    cfg.set_explore({"keep": {"zoom": True}})                          # the view, its angle too (16.44)
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    frames(page, lambda: drag(page, 100, 0))
    turned(page, -90)
    page.wait_for_timeout(1500)                             # remembered a moment later
    page.reload()
    meta = frames(page, lambda: row(page, "assign.lbd").dblclick())
    assert meta["angle"]["azim"] == -90


def test_a_slider_keeps_the_angle(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page, "rho.lbd")
    frames(page, lambda: drag(page, 100, 0))
    turned(page, -90)
    slider = explore(page).locator(".controls").locator("input[type=range]")
    meta = frames(page, lambda: slider.fill("1"))
    assert meta["angle"]["azim"] == -90


def test_two_panels_on_complex_data_turn_together(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    meta = open_bars(page, "rho.lbd")
    assert meta["note"] == "4 × 4 bars"
    expect(explore(page).get_by_label("Complex values")).to_have_value("re_im")
    assert frames(page, lambda: drag(page, 50, 0))["angle"]["azim"] == -70


def test_figure_has_3d_bars_with_angle_boxes(viewer, new_page):
    files(viewer)
    page = new_page("Figure")
    open_file(page, "assign.lbd")
    with page.expect_response(lambda r: "/api/render" in r.url and r.ok):
        plot_type(page).select_option("bars3d")
    body = page.locator(".tab-body:not([hidden])")
    elevation = body.get_by_label("Elevation")
    expect(elevation).to_have_value("35")
    with page.expect_response(lambda r: "/api/render" in r.url and r.ok) as answer:
        elevation.fill("10")
        elevation.press("Enter")
    assert answer.value.json()["spec"]["kwargs"]["view_init"] == {"elev": 10}       # plan 28a §4
    expect(body.get_by_text("Log x")).to_have_count(0)


def test_open_in_figure_keeps_the_angle(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    frames(page, lambda: drag(page, 100, 0))
    turned(page, -90)
    open_in_figure(page, choose=["3D angle"])                       # optional (20.2 point 9)
    body = page.locator(".tab-body:not([hidden])")
    expect(plot_type(page)).to_have_value("bars3d")
    expect(body.get_by_label("Azimuth")).to_have_value("-90")


def test_only_shape_keeping_operations(viewer, new_page):
    files(viewer)
    page = new_page("Explore")
    open_bars(page)
    explore(page).locator(".operations").get_by_role("button", name="+ Add operation ▾").click()
    expect(page.get_by_role("menuitem", name="Subtract the mean")).to_be_visible()
    expect(page.get_by_role("menuitem", name="FFT")).to_have_count(0)
