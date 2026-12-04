"""After a preset changes, the Styles page offers to update the Library's files saved with it (plan
20a §11.11, F2): a banner, a checklist (untick one), only the ticked files' saved style updated.
Plan 30 §3c: the files grouped by their settings (the same as this preset, or other settings, those
unticked with a warning), the update a job in Jobs; the Figure page's notice links here."""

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


def width_mm(path):
    return round(lbd.load(path).style_base["rcparams"]["figure.figsize"][0] * 25.4, 6)


def open_preset(page, name):
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    s = page.locator(".styles-page")
    s.locator("aside.style-list").get_by_role("button", name=re.compile(f"^{name}")).click()
    expect(s.locator(".style-editor h2")).to_contain_text(name)
    return s


def test_the_banner_and_the_checklist_update_only_the_ticked_files(viewer, new_page, cfg):
    """Changed by plan 30 §3c: after the preset changed, the files carry other settings than it, so
    they are unticked at first, with a warning; Update runs in Jobs and says how it ended."""
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [91 / 25.4, 64 / 25.4]}})
    saved_with(viewer, "paper", cfg, "one", "two")
    page = new_page("Library")
    expect(page.get_by_role("gridcell", name="one")).to_be_visible()     # indexed
    s = open_preset(page, "paper")
    s.get_by_role("searchbox", name="Find a setting").fill("width")
    width = s.locator(".style-field").filter(has=page.locator(".style-field-name", has_text=re.compile(r"^Width \(mm\)$"))).first
    width.get_by_role("textbox").fill("70")
    width.get_by_role("textbox").press("Enter")
    s.get_by_role("button", name="Save", exact=True).click()
    bar = s.locator(".styles-notice", has_text="saved with 'paper'")
    expect(bar).to_contain_text("2 files in your Library were saved with 'paper'")
    bar.get_by_role("button", name="Choose files…").click()
    w = page.get_by_role("dialog", name="Files saved with 'paper'")
    expect(w).to_contain_text("2 files were saved with a 'paper' that has other settings than this computer's")
    other = w.get_by_role("region", name="Other settings: 2 files")
    expect(other.get_by_role("list", name="What updating changes")).to_contain_text("rcparams.figure.figsize")
    expect(w.get_by_role("checkbox", name="one.lbd")).not_to_be_checked()
    expect(w.get_by_role("button", name="Update 0 files")).to_be_disabled()
    w.get_by_role("checkbox", name="one.lbd").check()                    # two.lbd stays: e.g. a published paper's
    w.get_by_role("button", name="Update 1 file").click()
    expect(w).to_be_hidden()
    expect(page.locator(".toast", has_text="Updated 1 file to 'paper'")).to_be_visible()
    assert width_mm(viewer.data / "one.lbd") == 70
    assert width_mm(viewer.data / "two.lbd") == 91
    page.locator(".jobs-item").get_by_role("button", name=re.compile("^Jobs")).click()
    expect(page.get_by_role("dialog", name="Jobs").get_by_role("listitem", name="Update files to 'paper'")).to_contain_text("Done")


def test_the_warning_shows_only_when_it_applies(viewer, new_page, cfg):
    """Plan 30 §3c item 3: files with the same settings as the preset are ticked and no warning is
    said; a file saved with another computer's 'paper' (other settings) is unticked, with the warning."""
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [91 / 25.4, 64 / 25.4]}})
    saved_with(viewer, "paper", cfg, "one", "two")
    page = new_page("Library")
    expect(page.get_by_role("gridcell", name="two")).to_be_visible()     # indexed
    s = open_preset(page, "paper")
    s.get_by_role("button", name="Files using it…").click()
    w = page.get_by_role("dialog", name="Files saved with 'paper'")
    same = w.get_by_role("region", name="The same settings as 'paper' on this computer: 2 files")
    expect(same).to_contain_text("Updating changes no setting")
    expect(w.get_by_role("checkbox", name="one.lbd")).to_be_checked()
    expect(w.locator(".msg-warning")).to_have_count(0)
    w.get_by_role("button", name="Cancel").click()
    expect(w).to_be_hidden()

    cfg.store.save("paper", {"rcparams": {"figure.figsize": [80 / 25.4, 64 / 25.4]}})   # another computer's 'paper'
    saved_with(viewer, "paper", cfg, "three")
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [91 / 25.4, 64 / 25.4]}})   # this computer's, as before
    page.reload()
    s = page.locator(".styles-page")
    s.locator("aside.style-list").get_by_role("button", name=re.compile("^paper")).click()
    expect(s.locator(".style-editor h2")).to_contain_text("paper")
    for _ in range(50):                                                   # the Library has indexed three.lbd
        page.get_by_role("button", name="Files using it…").click()
        w = page.get_by_role("dialog", name="Files saved with 'paper'")
        expect(w.get_by_role("checkbox", name="one.lbd")).to_be_visible()
        if w.get_by_role("checkbox", name="three.lbd").count():
            break
        w.get_by_role("button", name="Cancel").click()
        page.wait_for_timeout(200)
    expect(w).to_contain_text("1 file was saved with a 'paper' that has other settings than this computer's")
    expect(w.get_by_role("checkbox", name="three.lbd")).not_to_be_checked()
    expect(w.get_by_role("checkbox", name="one.lbd")).to_be_checked()
    expect(w.get_by_role("region", name="Other settings: 1 file")).to_contain_text("[3.149606")   # 80 mm, in inches
    w.get_by_role("button", name="Cancel").click()                       # changes nothing
    assert width_mm(viewer.data / "three.lbd") == 80


def test_the_figure_pages_notice_links_to_files_using_it(viewer, new_page, cfg):
    """Plan 30 §3c item 5: the "saved in the file and on this computer" window points to Files using
    it… on the Styles page, which opens with that preset and its list; the file and its drawing are
    unchanged."""
    from test_style_section_e2e import open_style

    cfg.store.save("paper", {"rcparams": {"figure.figsize": [91 / 25.4, 64 / 25.4]}})
    saved_with(viewer, "paper", cfg, "ramp")
    cfg.store.save("paper", {"rcparams": {"figure.figsize": [70 / 25.4, 64 / 25.4]}})   # changed here since
    page = new_page("Library")
    expect(page.get_by_role("gridcell", name="ramp")).to_be_visible()    # indexed
    page.get_by_role("tab", name="Figure", exact=True).click()
    fig, _ = open_style(page)
    warn = fig.get_by_role("group", name="View").get_by_role("button", name="⚠ 'paper' saved in this file differs from 'paper' on this computer")
    warn.click()
    d = page.get_by_role("dialog", name="'paper': saved in the file and on this computer")
    expect(d).to_contain_text("To check every file saved with 'paper', use Files using it… on the Styles page.")
    d.get_by_role("button", name="Files using it…").click()
    expect(d).to_be_hidden()
    expect(page.locator(".styles-page .style-editor h2")).to_contain_text("paper")
    w = page.get_by_role("dialog", name="Files saved with 'paper'")
    expect(w.get_by_role("region", name="Other settings: 1 file")).to_be_visible()
    expect(w.get_by_role("checkbox", name="ramp.lbd")).not_to_be_checked()
    assert width_mm(viewer.data / "ramp.lbd") == 91
