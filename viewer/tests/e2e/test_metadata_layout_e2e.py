"""The metadata of a file in the Library and in Explore (22.10b): plain entries first, in columns,
key and value as one row; then each group as a full-width block with its heading and count.
Folding or opening a group changes only its own block: the plain entries don't move."""

import lbd
import numpy as np
from playwright.sync_api import Page, expect


def write_file(path):
    """A file like the user's "Rabi amplitude 11.lbd": two plain entries and one group."""
    d = lbd.Dataset(title="Grouped metadata")
    d.add_axis("t", np.linspace(0, 1, 21))
    d.add_value("v", np.sin(np.linspace(0, 6, 21)), axes="t")
    d.meta["operator"] = "Bob"
    d.meta["project_hint"] = "Fridge"
    d.meta["fridge"] = {"T_mK": 10.0}
    d.save(path)


def boxes(meta):
    """The boxes of the plain entries of the top level, from the metadata's top left corner (the
    pane may scroll when a group folds; the entries must not move within the metadata)."""
    return meta.evaluate("""m => {
        const o = m.getBoundingClientRect();
        return [...m.querySelectorAll(':scope > .meta-plain > li')].map(li => {
            const r = li.getBoundingClientRect();
            return {x: r.x - o.x, y: r.y - o.y, width: r.width, height: r.height};
        });
    }""")


def check_groups_move_nothing(page: Page, meta):
    expect(meta.locator(".meta-group")).to_have_count(1)
    plain = boxes(meta)
    assert len(plain) == 2
    # key and value read as a row: the same top, the value right of its key
    for i in range(2):
        li = meta.locator(":scope > .meta-plain > li").nth(i)
        k, v = li.locator(".meta-key").bounding_box(), li.locator(".meta-val").bounding_box()
        assert abs(k["y"] - v["y"]) < 3 and v["x"] > k["x"] + k["width"] - 1
    # the keys line up: every value starts at the same x within a column
    xs = {round(meta.locator(":scope > .meta-plain > li .meta-val").nth(i).bounding_box()["x"]) for i in range(2)}
    lefts = {round(b["x"]) for b in plain}
    assert len(xs) <= len(lefts)
    group = meta.locator(".meta-group").first
    heading = group.locator("summary")
    expect(heading).to_contain_text("fridge")
    expect(heading).to_contain_text("1 entry")
    # the heading is below every plain entry (never beside one), across the whole width
    head_y = heading.bounding_box()["y"] - meta.bounding_box()["y"]
    assert head_y >= max(b["y"] + b["height"] for b in plain) - 1
    assert group.bounding_box()["width"] >= meta.bounding_box()["width"] - 2
    expect(group.locator(".meta-val")).to_have_text("10")
    heading.click()                                        # fold
    expect(group.locator(".meta-val")).to_be_hidden()
    assert boxes(meta) == plain
    heading.click()                                        # open again
    expect(group.locator(".meta-val")).to_be_visible()
    assert boxes(meta) == plain


def test_a_group_folds_without_moving_the_plain_entries_in_the_library(viewer, browser):
    write_file(viewer.data / "grouped.lbd")
    c = browser.new_context(viewport={"width": 1280, "height": 900})
    try:
        page = c.new_page()
        page.goto(viewer.url)
        page.get_by_role("tab", name="Library", exact=True).click()
        page.locator('.library-row[title$="grouped.lbd"]').click()
        meta = page.locator(".library-detail .details.library > .meta")
        expect(meta).to_be_visible(timeout=20_000)
        check_groups_move_nothing(page, meta)
    finally:
        c.close()


def test_a_group_folds_without_moving_the_plain_entries_in_explore(viewer, browser):
    write_file(viewer.data / "grouped.lbd")
    c = browser.new_context(viewport={"width": 960, "height": 900})
    try:
        page = c.new_page()
        page.goto(viewer.url)
        page.get_by_role("tab", name="Library", exact=True).click()
        page.locator('.library-row[title$="grouped.lbd"]').click()
        page.get_by_role("button", name="Open in Explore").click()
        main = page.locator("main:not([hidden])")
        main.get_by_role("tab", name="Metadata", exact=True).click()
        meta = main.locator(".details.library > .meta")
        expect(meta).to_be_visible(timeout=20_000)
        check_groups_move_nothing(page, meta)
    finally:
        c.close()
