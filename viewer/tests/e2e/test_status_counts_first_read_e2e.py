"""Review p35-install #3: a plugin's status counts before the Library has read the folders once.

An index made afresh holds no file until its first read of the open folders ends, so a count then
would read 0, too low. The bar shows "?" (the box's ⚠ says why: the Library is still reading your
folders), an item with `hide_when_zero` shows meanwhile (it is hidden only by a count known to be 0),
and the counts follow when the read ends."""

import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plugin_helpers import make_plugin  # noqa: E402

CALL_MS = 40_000

ITEMS = '''
[[contributions.status_items]]
name = "starred"
title = "Starred"
text = "Starred: {starred}"
hide_when_zero = "starred"
counts = [{ name = "starred", title = "Starred files", search = "is:starred" }]
'''


@pytest.fixture
def first_read(monkeypatch):
    """The Library's reads of the folders wait until the test lets them (`set()`)."""
    from lbd_viewer.library import LibraryIndex

    gate = threading.Event()
    real = LibraryIndex.scan

    def scan(self, folders=None):
        gate.wait(120)
        return real(self, folders)

    monkeypatch.setattr(LibraryIndex, "scan", scan)
    yield gate
    gate.set()


def test_no_count_before_the_librarys_first_read_and_hide_when_zero_only_on_a_known_zero(first_read, viewer, new_page,
                                                                                       tmp_path):
    assert viewer.state.library.status["scans"] == 0
    folder = make_plugin(tmp_path / "plugins", "lbd-starred", "", ITEMS, name="LBD Starred")
    viewer.state.plugins.use_options(dev_folders=[folder])
    page = new_page("Library")
    starred = page.locator(".status-bar .plugin-status", has_text="Starred")
    expect(starred).to_have_text("Starred: ?", timeout=CALL_MS)            # not hidden on an unknown count
    starred.click()
    row = page.get_by_role("dialog", name="Starred").locator(".plugin-status-row", has_text="Starred files")
    expect(row.locator(".plugin-status-count")).to_have_text("⚠")
    expect(row.locator(".plugin-status-count")).to_have_attribute(
        "title", "Not counted now: the Library is still reading your folders. LBD counts it again shortly.")
    page.keyboard.press("Escape")
    first_read.set()                                                       # the read ends: no file is starred
    expect(starred).to_have_count(0, timeout=CALL_MS)
