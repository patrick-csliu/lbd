"""The Library's "Needs attention" fold (plan 29, item 3), in a real browser: it appears with
files that need a look, a click shows only that entry's files, Ctrl+click adds one, the parent
"Can't be read" chooses all its kinds, and a word typed in the search ticks its entry."""

import re
import shutil
import sys
from pathlib import Path

import h5py
import numpy as np
from playwright.sync_api import Page, expect
from test_library_e2e import rows, status

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
import broken  # noqa: E402  (the shared broken-file cases)


def fold(page: Page):
    return page.locator(".library-attention")


def entry(page: Page, name: str):
    return fold(page).locator(".folder-name", has_text=name)


def listed(page: Page, n: int):
    """The list shows n files of all (its rows are drawn as they come into view)."""
    expect(status(page)).to_have_text(re.compile(rf"^{n} of "), timeout=15_000)
    if n < 10:
        expect(rows(page)).to_have_count(n)


def test_the_needs_attention_fold_filters_the_list(viewer, new_page):
    broken.make_all(viewer.data / "cases")                       # cut off, left open, newer, format errors
    one = viewer.data / "curve.lbd"
    shutil.copyfile(one, viewer.data / "sub" / "curve copy.lbd")
    with h5py.File(viewer.data / "sub" / "curve copy.lbd", "a") as f:   # the same id, other data
        f["values/a"][...] = np.zeros(50)
    page = new_page("Library")
    expect(fold(page)).to_be_visible(timeout=20_000)
    head = fold(page).get_by_role("button", name="Needs attention")
    expect(head).to_have_attribute("aria-expanded", "true")
    expect(entry(page, "Copies that differ")).to_be_visible()
    expect(entry(page, "Can't be read")).to_be_visible()

    # the kinds are folded under "Can't be read"; unfolded, Cut off chooses its two files
    fold(page).get_by_role("button", name="Unfold the kinds of can't be read").click()
    entry(page, "Cut off").click()
    listed(page, 2)
    expect(page.get_by_label("Search the files")).to_have_value("unreadable:cut-off")
    expect(entry(page, "Cut off")).to_contain_text("✓")
    # Ctrl+click adds one: either of them
    entry(page, "Needs a newer LBD").click(modifiers=["ControlOrMeta"])
    listed(page, 3)
    expect(page.get_by_label("Search the files")).to_have_value("unreadable:cut-off OR unreadable:newer")
    # the parent chooses every kind at once
    unreadable = int(fold(page).locator("[data-entry=unreadable] .count").inner_text())
    entry(page, "Can't be read").click()
    listed(page, unreadable)
    expect(page.get_by_label("Search the files")).to_have_value("is:unreadable")

    # a word typed ticks its entry, and "without" shows ⊘
    box = page.get_by_label("Search the files")
    conflicts = int(fold(page).locator("[data-entry=conflict] .count").inner_text())
    box.fill("is:conflict")
    listed(page, conflicts)
    expect(entry(page, "Copies that differ")).to_contain_text("✓")
    box.fill("-is:conflict")
    expect(entry(page, "Copies that differ")).to_contain_text("⊘")
    entry(page, "Copies that differ").click()                     # a crossed entry clicked: its part goes
    expect(box).to_have_value("")
    # the switch is gone from the top of the labels
    expect(page.locator(".library-label-switches")).not_to_contain_text("Copies that differ")
