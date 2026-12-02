"""Plan 29, item 12a, in a real browser: a stopped file with nothing measured offers no Recover…,
but Show in folder, and says "nothing to recover" once; a stopped file with points still offers
Recover…."""

import os
import shutil
import time

import lbd
from playwright.sync_api import expect
from test_library_labels_e2e import detail, find

import mock_live


def test_nothing_to_recover_is_said_once_and_recover_isnt_offered(viewer, new_page):
    w = lbd.Writer(viewer.data / "nothing yet.lbd", title="nothing yet")
    w.add_axis("t", unit="s", grows=True)
    w.add_value("T", axes="t", unit="K")
    w.start()
    empty = viewer.data / "nothing measured yet.lbd.writing"
    shutil.copyfile(w.writing_path, empty)              # no measurement writes the copy …
    w._abandon()
    w.writing_path.unlink()
    old = time.time() - 3600                            # … and it hasn't changed for an hour: stopped
    os.utime(empty, (old, old))
    mock_live.stopped(viewer.data)                      # "stopped sweep.lbd.writing", with points

    page = new_page("Library")
    find(page, '"nothing measured yet"')
    box = detail(page).get_by_role("status", name="Measurement")
    expect(box).to_contain_text("Stopped before its first point: nothing to recover")
    expect(box.get_by_role("button", name="Show in folder")).to_be_visible()
    expect(detail(page).get_by_role("button", name="Recover…")).to_have_count(0)
    expect(detail(page).get_by_text("nothing to recover")).to_have_count(1)
    expect(detail(page).locator(".msg-problem")).to_contain_text("nothing to show or recover")

    page.get_by_role("button", name="Clear all").click()
    page.locator(".library-row", has_text="stopped sweep").click()
    expect(detail(page).locator("h1")).to_contain_text("stopped sweep")
    expect(detail(page).get_by_role("button", name="Recover…")).to_be_visible()
