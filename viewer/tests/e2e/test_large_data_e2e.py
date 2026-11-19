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


def test_preparing_large_data_says_why_and_cancel_offers_try_again(viewer, new_page, monkeypatch):
    """20.19: a map larger than the memory LBD may use is prepared each time it opens: the wait
    says why, with progress and Cancel; after Cancel the panel says so, with Try again."""
    import time

    from lbd_viewer import memory, summaries

    system = lambda: (4 * memory.GB, 100_000)                      # 100 kB free
    monkeypatch.setitem(memory._shared, "cache", memory.PartCache(memory.Memory(always_whole=0, system=system)))
    d = lbd.Dataset(title="Big map")
    d.add_axis("y", np.linspace(10, 40, 300))
    d.add_axis("x", np.linspace(1, 16, 400))
    d.add_value("value", np.zeros((300, 400)), axes=["y", "x"])
    d.plot = {"kind": "heatmap", "x": "x", "y": "y"}
    d.save(viewer.data / "big_map.lbd")
    real = summaries.Job.step
    slow = {"on": True}

    def step(self, fraction):
        if slow["on"]:
            time.sleep(3)                                          # long enough to see it and cancel
        real(self, fraction)

    monkeypatch.setattr(summaries.Job, "step", step)

    page = new_page("Explore")
    row(page, "big_map.lbd").dblclick()
    wait = explore(page).locator(".summary-progress")
    expect(wait).to_contain_text("This file is larger than the memory LBD may use")
    expect(wait).to_contain_text("each time it is opened")
    wait.get_by_role("button", name="Cancel").click()
    note = explore(page).locator(".prepare-cancelled")
    expect(note).to_contain_text("Not drawn: preparing it for drawing was cancelled")
    slow["on"] = False
    meta = frames(page, lambda: note.get_by_role("button", name="Try again").click())
    assert meta["width"] > 0
    expect(note).to_have_count(0)
