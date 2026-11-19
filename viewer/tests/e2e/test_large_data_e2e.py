"""Plan 20, stage G: large data in a real browser. With a made-up memory size, something larger
than the free memory is asked about first (Try anyway draws, Cancel leaves it undone)."""

import lbd
import numpy as np
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames


def test_more_than_the_free_memory_asks_first(viewer, new_page, monkeypatch):
    from lbd_viewer import memory

    system = lambda: (4 * memory.GB, 1 << 20)                      # 1 MB free
    monkeypatch.setitem(memory._shared, "cache", memory.PartCache(memory.Memory(always_whole=0, system=system)))
    d = lbd.Dataset(title="Long axis")
    d.add_axis("t", np.arange(200_000.0))                          # 1.6 MB, read twice: more than is free
    d.add_value("v", np.sin(np.arange(200_000) / 1e3), axes="t")
    d.save(viewer.data / "long_axis.lbd")
    d.save(viewer.data / "long_axis_2.lbd")

    page = new_page("Explore")
    row(page, "long_axis.lbd").dblclick()
    question = explore(page).locator(".memory-question")
    expect(question).to_contain_text("needs about 3 MB; 1 MB is free")
    expect(question).to_contain_text("Your computer may slow down")
    question.get_by_role("button", name="Cancel").click()
    expect(question).to_have_count(0)
    expect(explore(page).locator(".explore-error")).to_contain_text("This plot can't be shown")
    explore(page).locator(".explore-error summary").click()
    expect(explore(page).locator(".explore-error")).to_contain_text("Not done, as asked (Cancel)")

    row(page, "long_axis_2.lbd").dblclick()
    expect(question).to_be_visible()
    meta = frames(page, lambda: question.get_by_role("button", name="Try anyway").click())
    assert meta["xlim"][1] > 190_000                                 # drawn: the whole axis
    expect(question).to_have_count(0)
