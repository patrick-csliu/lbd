"""Plan 35 §9 and §18, with the example plugin lbd-fit (examples/plugins/lbd-fit) loaded for
development: its status item shows "Not fitted: N" (a count LBD makes from a Library search),
and its box the counts "Not fitted yet" and "Fit failed" and the plugin's rows; its setting "Your
fit scripts" is a list of files, each chosen with Choose…, and the status item's rows follow the
saved setting."""

import re
from pathlib import Path

from pageui import plugin_page
from playwright.sync_api import expect

from lbd_viewer import server

FIT = Path(__file__).resolve().parents[3] / "examples" / "plugins" / "lbd-fit"
CALL_MS = 60_000                       # the plugin's first call starts its process (scipy loads)

SCRIPT = '''import numpy as np
title = "Exponential rise"
def model(x, amplitude, rate):
    return amplitude * (1 - np.exp(-rate * x))
'''


def test_the_status_item_counts_and_the_fit_scripts_setting(viewer, new_page, tmp_path, monkeypatch):
    viewer.state.plugins.use_options(dev_folders=[FIT])
    script = tmp_path / "rise.py"
    script.write_text(SCRIPT, encoding="utf-8")
    monkeypatch.setattr(server, "native_pick_file_dialog", lambda folder: str(script))
    page = new_page("Explore")

    item = page.locator(".status-bar .plugin-status", has_text="Not fitted")
    expect(item).to_have_text(re.compile(r"^Not fitted: [1-9]\d*$"), timeout=CALL_MS)   # no file has fit metadata
    item.click()
    box = page.get_by_role("dialog", name="Fitting")
    counts = box.get_by_role("region", name="Files in the Library")
    expect(counts.locator(".plugin-status-row")).to_have_count(2)
    expect(counts.get_by_role("button", name="Not fitted yet")).to_be_visible()
    expect(counts.locator(".plugin-status-row", has_text="Fit failed").locator(".plugin-status-count")).to_have_text("0")
    state = box.get_by_role("region", name="State")
    expect(state.locator("tr", has_text="Built-in models")).to_contain_text("10", timeout=CALL_MS)
    expect(state.locator("tr", has_text="Your fit scripts")).to_contain_text("0")
    expect(box.get_by_role("button", name="Propose fit metadata…")).to_be_visible()
    expect(box.get_by_role("button", name="Check your fit scripts")).to_be_visible()
    page.keyboard.press("Escape")

    own = plugin_page(page, "Fit")
    scripts = own.get_by_role("list", name="Your fit scripts")
    scripts.get_by_role("button", name="+ Add").click()
    scripts.get_by_role("button", name="Choose a file for Your fit scripts 1").click()
    expect(scripts.get_by_label("Your fit scripts 1", exact=True)).to_have_value(str(script))
    expect(own.locator(".src-chip.changed")).to_be_visible()                  # saved as the plugin's setting
    page.keyboard.press("Escape")

    item.click()                                                              # asked again after the save
    expect(page.get_by_role("dialog", name="Fitting").get_by_role("region", name="State")
           .locator("tr", has_text="Your fit scripts")).to_contain_text("1", timeout=CALL_MS)
    assert viewer.state.plugins.get_settings("lbd-fit")["values"]["scripts"] == [str(script)]
