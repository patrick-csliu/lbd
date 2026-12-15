"""Plan 41 (was plan 29, item 12b): when a panel's box changes (a second panel added), its old
picture is shown stretched to the new box until the picture for the new size comes, so the plot
changes size once: never cut off, never left at its old size and place, and the drag area follows
the picture as shown. Every panel kind shows its pictures this way (2D ones too); a 3D one is
slowest to draw."""

import threading
import time

import pytest
from lbd_viewer.explore import ExploreSession
from playwright.sync_api import expect

from pageui import row
from test_bars3d_e2e import files, open_bars
from test_explore_e2e import explore, frames

BOXES = """() => [...document.querySelectorAll('main:not([hidden]) .tab-body:not([hidden]) .panel')].map(p => {
  const host = p.querySelector('.explore-host').getBoundingClientRect();
  const pic = p.querySelector('.explore-picture').getBoundingClientRect();
  const ov = p.querySelector('.explore-overlay').getBoundingClientRect();
  return { host: [host.left, host.top, host.width, host.height], pic: [pic.left, pic.top, pic.width, pic.height],
           overlay: [ov.left, ov.top, ov.width, ov.height] };
})"""


@pytest.fixture
def slow(monkeypatch):
    """The server draws Explore's pictures `delay` seconds late while `on` is set."""
    state = {"on": threading.Event(), "delay": 2.5}
    render = ExploreSession.render

    def late(self, *a, **k):
        if state["on"].is_set():
            time.sleep(state["delay"])
        return render(self, *a, **k)

    monkeypatch.setattr(ExploreSession, "render", late)
    return state


def fills(box) -> bool:
    return all(abs(a - b) <= 1.5 for a, b in zip(box["pic"], box["host"]))


def fits(box) -> bool:
    hx, hy, hw, hh = box["host"]
    px, py, pw, ph = box["pic"]
    return px >= hx - 1 and py >= hy - 1 and px + pw <= hx + hw + 1 and py + ph <= hy + hh + 1


@pytest.mark.parametrize("kind", ["bars3d", "heatmap"])
def test_the_old_picture_is_stretched_to_the_new_box_while_the_new_one_comes(viewer, new_page, slow, kind):
    files(viewer)
    page = new_page("Explore")
    if kind == "bars3d":
        open_bars(page, "rho.lbd")
    else:
        frames(page, lambda: row(page, "rho.lbd").dblclick())
        frames(page, lambda: explore(page).get_by_label("Plot type").select_option("heatmap"))
    page.wait_for_timeout(800)
    before = page.evaluate(BOXES)[0]
    slow["on"].set()                                           # the next pictures come late
    explore(page).get_by_role("button", name="+ Panel").click()
    page.get_by_role("menuitem").first.click()
    page.wait_for_function("() => document.querySelectorAll('main:not([hidden]) .tab-body:not([hidden]) .panel').length === 2")
    page.wait_for_timeout(600)                                 # laid out; the new pictures are on their way
    during = page.evaluate(BOXES)[0]
    assert during["host"] != before["host"]                    # the first panel's box changed
    assert fills(during), during                               # its old picture fills the new box
    assert during["overlay"] == during["pic"]                  # the drag area follows the picture
    slow["on"].clear()
    page.wait_for_function(
        """() => { const p = document.querySelector('main:not([hidden]) .tab-body:not([hidden]) .panel');
                   const h = p.querySelector('.explore-host').getBoundingClientRect(), c = p.querySelector('.explore-picture');
                   return !c.style.transform && Math.abs(c.getBoundingClientRect().height - h.height) <= 2; }""",
        timeout=20_000,
    )                                                          # the new picture fills the box
    assert fits(page.evaluate(BOXES)[0])
