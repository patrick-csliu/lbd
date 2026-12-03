"""After a preset changes, the Styles page offers to update the Library's files saved with it (plan
20a §11.11, F2): a banner, a checklist (untick one), only the ticked files' saved style updated."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd


def saved_with(viewer, name, cfg, *files):
    import os

    os.environ["LBD_CONFIG_DIR"] = str(cfg.dir)
    try:
        for f in files:
            d = lbd.Dataset(f)
            d.add_axis("t", np.linspace(0, 1, 10))
            d.add_value("v", np.linspace(0, 1, 10), axes="t")
            d.plot = {"kind": "curve"}
            d.set_style(name)
            d.save(viewer.data / f"{f}.lbd")
    finally:
        del os.environ["LBD_CONFIG_DIR"]


def test_the_banner_and_the_checklist_update_only_the_ticked_files(viewer, new_page, cfg):
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [91 / 25.4, 64 / 25.4]}})
    saved_with(viewer, "paper", cfg, "one", "two")
    page = new_page("Library")
    expect(page.get_by_role("gridcell", name="one")).to_be_visible()     # indexed
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    s = page.locator(".styles-page")
    s.locator("aside.style-list").get_by_role("button", name=re.compile("^paper")).click()
    expect(s.locator(".style-editor h2")).to_contain_text("paper")
    s.get_by_role("searchbox", name="Find a setting").fill("width")
    width = s.locator(".style-field").filter(has=page.locator(".style-field-name", has_text=re.compile(r"^Width \(mm\)$"))).first
    width.get_by_role("textbox").fill("70")
    width.get_by_role("textbox").press("Enter")
    s.get_by_role("button", name="Save", exact=True).click()
    bar = s.locator(".styles-notice", has_text="saved with 'paper'")
    expect(bar).to_contain_text("2 files in your Library were saved with 'paper'")
    bar.get_by_role("button", name="Choose files…").click()
    w = page.get_by_role("dialog", name="Files saved with 'paper'")
    expect(w.get_by_role("checkbox", name="one.lbd")).to_be_checked()
    w.get_by_role("checkbox", name="two.lbd").uncheck()                  # e.g. a published paper's
    w.get_by_role("button", name="Update 1 file").click()
    expect(w).to_contain_text("Updated 1 file")
    assert round(lbd.load(viewer.data / "one.lbd").style_base["rcparams"]["figure.figsize"][0] * 25.4, 6) == 70
    assert round(lbd.load(viewer.data / "two.lbd").style_base["rcparams"]["figure.figsize"][0] * 25.4, 6) == 91
