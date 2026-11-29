"""Seeded random runs on the Styles page (random_walk.py): presets chosen, their settings changed
by any control or typed (good values and bad), saved, discarded, duplicated and made default, in
any order, with the questions answered either way. After every step the shared oracles hold.

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import pytest
from random_walk import Walk, change_a_control, click_a_button, seeds, steps, type_in_a_field

pytestmark = pytest.mark.slow

EDITOR = ".style-editor"


def open_styles(page):
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    page.locator(EDITOR).wait_for()


def choose_a_preset(walk):
    presets = walk.page.locator(".style-list").get_by_role("button")
    if not presets.count():
        return None
    k = walk.rng.randrange(presets.count())
    name = presets.nth(k).inner_text().splitlines()[0]
    presets.nth(k).click()
    return name


def change_a_setting(walk):
    return change_a_control(walk, EDITOR)


def type_a_setting(walk):
    return type_in_a_field(walk, EDITOR, ["", "90", "12", "0.5", "-1", "abc", "1e9", "#ff0000"])


def press_a_button(walk):
    return click_a_button(walk, walk.page.locator(".styles-page"), ["Save", "Discard", "Duplicate", "Make default", "+ New"])


def answer_a_question(walk):
    """A question or a name the page asks for: type a name sometimes, then any of its buttons."""
    dialog = walk.page.get_by_role("dialog")
    if not dialog.count() or not dialog.first.is_visible():
        return None
    field = dialog.first.locator("input[type=text]")
    if field.count() and walk.rng.random() < 0.7:
        field.first.fill(walk.pick(["mine", "lab copy", "a/b", "default", ""]))
    buttons = [b for b in dialog.first.get_by_role("button").all() if b.is_enabled()]
    button = walk.pick(buttons)
    if button is None:
        return None
    name = button.inner_text()
    button.click()
    return name


ACTIONS = [(2, choose_a_preset), (5, change_a_setting), (3, type_a_setting), (2, press_a_button), (2, answer_a_question)]


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5]))
def test_styles(seed, viewer, new_page, request):
    page = new_page("Figure")
    open_styles(page)
    walk = Walk(page, seed, steps(), request.node.nodeid)
    walk.settle()
    walk.run(ACTIONS)
