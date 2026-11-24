"""File safety on one computer in a real browser (plan 24): files left behind by a stopped program
shown beside the Library's status line and moved to the Recycle Bin only when asked (decision
14); Move to Recycle Bin on a network drive asks with what may happen (decision 11)."""

import os
import re
import time

import lbd
from pageui import menu, row
from playwright.sync_api import expect
from test_library_e2e import lib_row, status

from lbd_viewer import library_watch

HOURS_AGO = time.time() - 2 * 3600


def left_behind(path, size):
    path.write_bytes(b"x" * size)
    os.utime(path, (HOURS_AGO, HOURS_AGO))
    return path


def test_files_left_behind_are_shown_and_moved_to_the_recycle_bin_when_asked(viewer, new_page):
    a = left_behind(viewer.data / "a.lbd.tmp-4711", 3000)
    b = left_behind(viewer.data / "sub" / ".lbd-library.json.tmp-12", 100)
    page = new_page("Library")
    page.get_by_role("button", name="Check folders now").click()
    note = status(page).locator(".library-left-behind")
    expect(note).to_contain_text("Left after a program stopped: 2 files, 3.0 KB.")
    time.sleep(1.5)                                                      # shown, never removed by itself
    assert a.exists() and b.exists()
    note.get_by_role("button", name=re.compile(r"^Move them to the (Recycle Bin|Trash)\?$")).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(str(a))
    expect(dialog).to_contain_text(str(b))
    expect(dialog).to_contain_text("You can restore them")
    dialog.get_by_role("button", name=re.compile(r"^Move to")).click()
    expect(note).to_have_count(0)
    assert not a.exists() and not b.exists()                             # (the tests' trash deletes)
    assert (viewer.data / "a.lbd").exists()


# the decided words (plan 24 decision 11); on macOS and Linux the Trash
NETWORK = re.compile(r"This folder is on a network drive\. There may be no (Recycle Bin|Trash) there \(the NAS may have "
                     r"its own\), so the file may be deleted for good\. Delete it\?")


def a_file_of_its_own(viewer):
    """A file the Library lists by its own title (a, b and c are copies of 'curve')."""
    d = lbd.Dataset("Kept on the share")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    return d.save(viewer.data / "share.lbd")


def test_move_to_recycle_bin_on_a_network_drive_says_it_may_be_deleted_for_good(viewer, new_page, monkeypatch):
    p = a_file_of_its_own(viewer)
    page = new_page("Library")
    # a local folder: the usual question
    lib_row(page, "Kept on the share").click(button="right")
    menu(page, re.compile(r"^Move to .*…$")).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("You can restore it from there.")
    dialog.get_by_role("button", name="Cancel").click()

    monkeypatch.setattr(library_watch, "on_network_drive", lambda path: True)
    lib_row(page, "Kept on the share").click(button="right")             # the Library
    menu(page, re.compile(r"^Move to .*…$")).click()
    expect(dialog).to_contain_text(NETWORK)
    dialog.get_by_role("button", name="Cancel").click()
    assert p.exists()

    figure = new_page("Figure")                                          # the Folders panel
    row(figure, "share.lbd").click(button="right")
    menu(figure, re.compile(r"^Move to .*…$")).click()
    dialog = figure.get_by_role("dialog")
    expect(dialog).to_contain_text(NETWORK)
    dialog.get_by_role("button", name=re.compile(r"^Move to")).click()
    expect(row(figure, "share.lbd")).to_have_count(0)
    assert not p.exists()
