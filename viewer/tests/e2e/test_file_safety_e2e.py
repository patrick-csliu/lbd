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
