"""Plan 39 in the page: an earlier version of what LBD replaced is brought back from the file's details, and a file says how
many results aren't saved."""

import re

import lbd
import numpy as np
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import frames

from lbd_viewer import files


def a_file(folder):
    d = lbd.Dataset(title="Kept")
    d.add_axis("x", np.arange(20.0), unit="Hz")
    d.add_value("y", np.arange(20.0), axes="x", unit="V")
    d.plot = {"kind": "curve", "x": "x", "values": ["y"], "axes": {"title": "first"}}
    return d.save(folder / "kept.lbd")


def test_a_view_replaced_is_brought_back_from_the_files_details(viewer, new_page):
    p = a_file(viewer.data)
    page = new_page("Explore")
    frames(page, lambda: row(page, "kept.lbd").dblclick())
    page.get_by_role("tab", name="About", exact=True).click()
    about = page.get_by_role("tabpanel", name="About")
    expect(about.locator(".file-earlier")).to_have_count(0)              # nothing was replaced yet

    def second(f):
        f["plot"].attrs["spec"] = f["plot"].attrs["spec"].replace("first", "second")
    files.edit_data_file(p, second, done="Save view")
    box = about.locator(".file-earlier")
    expect(box).to_contain_text("1 on this computer", timeout=15_000)
    box.get_by_role("button", name="1 on this computer").click()
    expect(box.locator(".plugin-part")).to_contain_text(re.compile("Saved view: curve, y · until .* \\(Save view\\)"))
    box.get_by_role("button", name=re.compile("^Bring back saved view")).click()
    page.get_by_role("dialog").get_by_role("button", name="Bring back").click()
    expect(page.locator(".toast").filter(has_text="Saved view brought back")).to_be_visible()
    assert lbd.info(p).plot["axes"]["title"] == "first"
    expect(box).to_contain_text("2 on this computer")                    # what was there is one now too
