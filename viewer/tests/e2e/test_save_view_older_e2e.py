"""Save view over what an older LBD saved in a file (recheck R-8): that view and style aren't read
or shown, so Save view asks first, naming them, and says after saving that they were replaced."""

import json

import h5py
import numpy as np
import pytest
from pageui import open_file
from playwright.sync_api import expect

import lbd


def older_file(folder):
    d = lbd.Dataset("older")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s")
    d.add_value("a", np.sin(t), axes="t", unit="V")
    p = folder / "older.lbd"
    d.save(p)
    with h5py.File(p, "r+") as f:                       # as LBD 2.0 wrote them
        g = f.require_group("plot")
        g.attrs["spec"] = json.dumps({"kind": "curve", "values": ["a"], "x_scale": "log"})
        g.attrs["style"] = json.dumps({"figure": {"width_mm": 90}})
    return p


def save_view(page):
    page.locator(".tab-body:not([hidden])").get_by_role("button", name="Save view").click()


def test_save_view_asks_before_replacing_an_older_view_and_style_and_says_so(viewer, new_page):
    p = older_file(viewer.data)
    page = new_page("Figure")
    open_file(page, p.name)
    save_view(page)
    dialog = page.locator("dialog.confirm-dialog")
    expect(dialog).to_contain_text("Replace what an older LBD saved?")
    expect(dialog).to_contain_text("An older LBD saved its saved view and its own style changes in this file")
    dialog.get_by_role("button", name="Cancel").click()
    with pytest.warns(lbd.LBDWarning):                 # lbd.load says what it doesn't read
        assert lbd.load(p).plot_older                   # nothing replaced
    save_view(page)
    with page.expect_response(lambda r: "/api/file/plot" in r.url and r.request.method == "PUT" and r.ok):
        page.locator("dialog.confirm-dialog").get_by_role("button", name="Replace").click()
    expect(page.locator(".toast").filter(has_text="It replaced its saved view and its own style changes, made by an older LBD")).to_be_visible()
    d = lbd.load(p)
    assert not d.plot_older and not d.style_older and d.plot["values"] == ["a"]
