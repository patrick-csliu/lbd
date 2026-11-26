"""Seeded random runs on two viewer pages at once (random_walk.py): the check-2 fixture files
opened in either page, changed there, moved between the pages, closed; either page switched to
another workspace; the questions answered either way. After every step the shared oracles hold in
both pages, and each file is open in at most one page, as the viewer says (C17, pages.py's rule).

Replay a failing seed with the command its message prints; LBD_RANDOM_SEEDS tries others.
"""

import re
import time
from pathlib import Path

import httpx
import pytest
from pageui import row, tab_names
from random_walk import Walk, change_a_control, seeds, steps, write_files

# serial, as the other tests of several pages (test_pages_robust_e2e.py): their short page
# timeouts need the computer to themselves
pytestmark = [pytest.mark.slow, pytest.mark.serial]

FILES = ["R01", "R04", "R08", "R11", "poison-curve"]
CONTROLS = "main:not([hidden]) .tab-body:not([hidden]) .figure-controls"


def a_page(walk):
    walk.page = walk.pick(walk.pages)
    return walk.page


def number(page):
    return int(re.search(r"Page (\d+)$", page.title()).group(1))


def open_a_file(walk):
    page = a_page(walk)
    page.get_by_role("tab", name="Figure", exact=True).click()
    name = walk.pick(walk.names)
    row(page, name).dblclick()
    return f"Page {number(page)}: {name}"


def change_a_choice(walk):
    page = a_page(walk)
    did = change_a_control(walk, CONTROLS, page)
    return did and f"Page {number(page)}: {did}"


def move_a_tab(walk):
    page = a_page(walk)
    names = tab_names(page)
    if not names:
        return None
    name = walk.pick(names)
    page.locator(".tab").filter(has=page.locator(".tab-label", has_text=re.compile(rf"{re.escape(name)}$"))).click(button="right")
    entries = [e for e in page.locator(".context-menu").get_by_role("menuitem", name=re.compile(r"^Move to Page")).all() if e.is_enabled()]
    entry = walk.pick(entries)
    if entry is None:
        page.keyboard.press("Escape")
        return None
    text = entry.inner_text()
    entry.click()
    return f"Page {number(page)}: {name} → {text}"


def close_a_tab(walk):
    page = a_page(walk)
    names = tab_names(page)
    if not names:
        return None
    name = walk.pick(names)
    page.locator(".tab").filter(has=page.locator(".tab-label", has_text=re.compile(rf"{re.escape(name)}$"))).click(button="right")
    page.locator(".context-menu").get_by_role("menuitem", name=re.compile(r"^Close$")).click()
    return f"Page {number(page)}: close {name}"


def switch_workspace(walk):
    page = a_page(walk)
    name = walk.pick(["Library", "Explore", "Figure"])
    page.get_by_role("tab", name=name, exact=True).click()
    return f"Page {number(page)}: {name}"


def answer_a_question(walk):
    for page in walk.pages:
        dialog = page.get_by_role("dialog")
        if dialog.count() and dialog.first.is_visible():
            buttons = [b for b in dialog.first.get_by_role("button").all() if b.is_enabled()]
            button = walk.pick(buttons)
            if button is not None:
                name = button.inner_text()
                button.click()
                return f"Page {number(page)}: {name}"
    return None


ACTIONS = [(3, open_a_file), (3, change_a_choice), (3, move_a_tab), (1, close_a_tab), (1, switch_workspace),
           (2, answer_a_question)]


def server_pages(viewer) -> dict:
    """Page number -> its files' names, as the viewer sees them."""
    r = httpx.get(f"http://127.0.0.1:{viewer.port}/api/pages", headers={"X-LBD-Token": viewer.state.token})
    return {p["number"]: sorted(Path(f).name for f in p["files"]) for p in r.json()["pages"]}


def one_page_per_file(walk):
    """C17 / pages.py: each file is open in at most one page, and each page shows exactly the
    files the viewer says it owns. Moves take a moment: waited for, a few seconds at most."""
    deadline = time.monotonic() + 8
    while True:
        problems = []
        shown = {}
        for page in walk.pages:
            for name in tab_names(page):
                if name in shown:
                    problems.append(f"C17 {name} is open in Page {shown[name]} and Page {number(page)}")
                shown[name] = number(page)
        owned = server_pages(walk.viewer)
        for page in walk.pages:
            if sorted(tab_names(page)) != owned.get(number(page), []):
                problems.append(f"C17 Page {number(page)} shows {sorted(tab_names(page))}, the viewer says {owned.get(number(page))}")
        if not problems or time.monotonic() > deadline:
            return problems
        time.sleep(0.3)


@pytest.mark.parametrize("seed", seeds([1, 2, 3, 4, 5]))
def test_two_pages(seed, viewer, new_page, request):
    walk_names = write_files(viewer.data, FILES)
    pages = [new_page("Figure"), new_page("Figure")]
    walk = Walk(pages[0], seed, steps(), request.node.nodeid, pages=pages)
    walk.names, walk.viewer = walk_names, viewer
    walk.settle()
    walk.run(ACTIONS, extra_checks=[one_page_per_file])
