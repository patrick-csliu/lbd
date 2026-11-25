"""Seeded random runs on the Explore page (random_walk.py): the check-2 fixture files opened,
their plot changed by any control, zoomed with the wheel, reset, read with cursors and keys, in any
order. After every step the shared oracles hold.

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import pytest
from pageui import row
from random_walk import Walk, change_a_control, plot_point, press_a_key, seeds, steps, visible_one, write_files

pytestmark = pytest.mark.slow

FILES = ["R01", "R04", "R06", "R07", "R08", "R10", "R11", "R13", "R14", "R26", "families"]
CONTROLS = "main:not([hidden]) .explore-controls"


def explore(page):
    return page.locator("main:not([hidden])")


def overlay(walk):
    """A plot of the tab on show (the plots of the other tabs are hidden)."""
    return visible_one(walk, explore(walk.page).locator(".explore-overlay"))


def open_a_file(walk):
    name = walk.pick(walk.names)
    row(walk.page, name).dblclick()
    return name


def change_a_choice(walk):
    return change_a_control(walk, CONTROLS)


def zoom_with_the_wheel(walk):
    plot = overlay(walk)
    if plot is None:
        return None
    walk.page.mouse.move(*plot_point(walk, plot))
    dy = walk.pick([-600, -300, 300])
    walk.page.mouse.wheel(0, dy)
    return "in" if dy < 0 else "out"


def place_a_cursor(walk):
    plot = overlay(walk)
    if plot is None:
        return None
    walk.page.mouse.click(*plot_point(walk, plot))
    return "click on the plot"


def press_a_plot_key(walk):
    plot = overlay(walk)
    if plot is None:
        return None
    return press_a_key(walk, ["ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "k", "c", "0", "+", "-", "Escape"], plot)


def reset_the_view(walk):
    button = visible_one(walk, explore(walk.page).get_by_role("button", name="Reset view"))
    if button is None:
        return None
    twice = walk.rng.random() < 0.3                     # a double-click also turns Follow the data on
    button.dblclick() if twice else button.click()
    return "Reset view, double-click" if twice else "Reset view"


def switch_tab(walk):
    tabs = explore(walk.page).locator(".tab")
    if tabs.count() < 2:
        return None
    k = walk.rng.randrange(tabs.count())
    tabs.nth(k).click()
    return tabs.nth(k).inner_text()


ACTIONS = [(2, open_a_file), (7, change_a_choice), (3, zoom_with_the_wheel), (2, place_a_cursor),
           (2, press_a_plot_key), (2, reset_the_view), (1, switch_tab)]


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5]))
def test_explore(seed, viewer, cfg, new_page, request):
    cfg.set_explore({"new_panels": 1})                  # one panel per file: each step is quick
    names = write_files(viewer.data, FILES)
    page = new_page("Explore")
    walk = Walk(page, seed, steps(), request.node.nodeid)
    walk.names = names
    open_a_file(walk)
    walk.settle()
    walk.run(ACTIONS)
