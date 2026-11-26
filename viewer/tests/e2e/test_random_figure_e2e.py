"""Seeded random runs on the Figure page (random_walk.py): files with full saved views (the
check-2 fixtures), opened, changed by any control, typed into, undone, saved and taken back to
their saved view, in any order. After every step the shared oracles hold.

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import pytest
from pageui import row, section
from random_walk import Walk, change_a_control, click_a_button, seeds, steps, type_in_a_field, write_files

pytestmark = pytest.mark.slow

# R14 is left out until F-1406 is fixed (test_figure_changes_a_file_with_ticks_in_the_list_form)
FILES = ["R01", "R04", "R06", "R08", "R10", "R11", "R24", "poison-curve"]
CONTROLS = "main:not([hidden]) .tab-body:not([hidden]) .figure-controls"


def figure(page):
    return page.locator("main:not([hidden]) .tab-body:not([hidden])")


def open_a_file(walk):
    name = walk.pick(walk.names)
    row(walk.page, name).dblclick()
    return name


def change_a_choice(walk):
    return change_a_control(walk, CONTROLS)


def type_a_setting(walk):
    """A title, a label, limits or ticks: words that fit and words that don't."""
    return type_in_a_field(walk, CONTROLS, ["", "Resonance", "0, 1", "-5, 5", "1e-3", "abc", "5.0001 GHz"])


def fold_a_section(walk):
    summaries = figure(walk.page).locator("details.figure-section > summary")
    if not summaries.count():
        return None
    k = walk.rng.randrange(summaries.count())
    text = summaries.nth(k).inner_text().splitlines()[0]
    summaries.nth(k).click()
    return text


def use_the_view_line(walk):
    view = figure(walk.page).get_by_role("group", name="View")
    return click_a_button(walk, view, ["Undo", "Redo", "Back to saved view", "Save view"])


def undo_by_key(walk):
    fig = figure(walk.page).locator(".figure")
    if not fig.count():
        return None
    fig.first.click()
    walk.page.keyboard.press(walk.pick(["Control+z", "Control+y"]))
    return "Ctrl+Z / Ctrl+Y on the figure"


def switch_tab(walk):
    tabs = walk.page.locator("main:not([hidden]) .tab")
    if tabs.count() < 2:
        return None
    k = walk.rng.randrange(tabs.count())
    tabs.nth(k).click()
    return tabs.nth(k).inner_text()


def answer_a_question(walk):
    """A question the page asked (Replace the saved view?, …): either answer."""
    dialog = walk.page.get_by_role("dialog")
    if not dialog.count() or not dialog.first.is_visible():
        return None
    buttons = dialog.first.get_by_role("button")
    k = walk.rng.randrange(buttons.count())
    name = buttons.nth(k).inner_text()
    buttons.nth(k).click()
    return name


ACTIONS = [(2, open_a_file), (6, change_a_choice), (2, type_a_setting), (1, fold_a_section),
           (2, use_the_view_line), (1, undo_by_key), (1, switch_tab), (2, answer_a_question)]


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5]))
def test_figure(seed, viewer, new_page, request):
    names = write_files(viewer.data, FILES)
    page = new_page("Figure")
    walk = Walk(page, seed, steps(), request.node.nodeid)
    walk.names = names
    open_a_file(walk)
    walk.settle()
    walk.run(ACTIONS)


@pytest.mark.xfail(strict=True, reason="F-1406, plan 26")
def test_figure_changes_a_file_with_ticks_in_the_list_form(viewer, new_page):
    """The oracles of every step, on the step seed 1 met: R14 (saved ticks in the documented list
    form, `"x": [1, 100, …]`) opened and any setting changed: the page goes blank with "p.at.map is
    not a function" (F-1406). R14 is left out of the runs until then, so no seed's outcome depends
    on whether it gets there; add it back to FILES when this passes."""
    names = write_files(viewer.data, ["R14"])
    page = new_page("Figure")
    walk = Walk(page, 0, 0, "viewer/tests/e2e/test_random_figure_e2e.py::test_figure_changes_a_file_with_ticks_in_the_list_form")
    walk.names = names
    open_a_file(walk)
    walk.settle()
    title = section(figure(page), "Axes").get_by_label("Title")       # the finding's first example
    title.fill("A title")
    title.press("Enter")
    walk.settle()
    assert not walk.problems()
