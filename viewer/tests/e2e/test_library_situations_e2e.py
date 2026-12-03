"""Folders and files that go away (plan 29, item 4), in a real browser: the notice of an open
folder that can't be found (Check again, Choose its new place…, Remove from the Library…), its
rows marked "not reachable"; Discard all in Missing files; Rebuild the Library in Settings."""

import re

import lbd
from pageui import open_settings
from playwright.sync_api import Page, expect
from test_library_e2e import lib_row, rows, status

from lbd_viewer import library_labels, server


def confirm(page: Page):
    return page.locator("dialog.confirm-dialog")


def small(path, title):
    path.parent.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title)
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    d.save(path)


def test_an_open_folder_that_cant_be_found_has_a_notice_and_follows_its_new_place(viewer, new_page, tmp_path, monkeypatch):
    far = tmp_path / "Far away"
    small(far / "far one.lbd", "Far one")
    viewer.state.config.add_root(str(far))
    lib = viewer.state.library
    lib.scan()
    library_labels.set_labels(lib, [str(far / "far one.lbd")], {"add_tags": ["far"]})
    lib.stop()                                     # (its watch holds the folder open on Windows: scanned by hand)
    moved = tmp_path / "Far away, moved"
    far.rename(moved)
    lib.scan()

    page = new_page("Library")
    notice = page.get_by_label("Folders that can't be reached")
    expect(notice).to_contain_text("Far away can't be found (since ")
    expect(notice).to_contain_text("reconnect it, choose its new place, or remove it from the Library")
    row = lib_row(page, "Far one")
    expect(row).to_contain_text("not reachable")
    row.dblclick()                                 # opening one says why
    expect(page.get_by_text("can't be reached now", exact=False).first).to_be_visible()
    expect(page.get_by_role("tab", name="Library", exact=True)).to_have_attribute("aria-selected", "true")
    # Check again: still away
    notice.get_by_role("button", name="Check again").click()
    expect(notice).to_contain_text("Far away can't be found")
    # Remove from the Library… asks first (cancelled here)
    notice.get_by_role("button", name="Remove from the Library…").click()
    expect(confirm(page)).to_contain_text('Remove "Far away" from the Library?')
    confirm(page).get_by_role("button", name="Cancel").click()
    # Choose its new place…: its file and labels follow, nothing read again
    monkeypatch.setattr(server, "native_folder_dialog", lambda: str(moved))
    notice.get_by_role("button", name="Choose its new place…").click()
    expect(notice).to_have_count(0)
    expect(lib_row(page, "Far one")).not_to_contain_text("not reachable")
    page.get_by_label("Search the files").fill('tag:"far"')
    expect(rows(page)).to_have_count(1)
    assert str(moved.resolve()) in viewer.state.config.settings()["roots"]


def test_discard_all_missing_files_and_rebuild_the_library(viewer, new_page):
    lib = viewer.state.library
    for name in ("gone 1.lbd", "gone 2.lbd"):
        small(viewer.data / "sub" / name, name)
    lib.scan()
    library_labels.set_labels(lib, [str(viewer.data / "sub" / n) for n in ("gone 1.lbd", "gone 2.lbd")], {"add_tags": ["gone"]})
    for name in ("gone 1.lbd", "gone 2.lbd"):
        (viewer.data / "sub" / name).unlink()
    lib.scan()

    page = new_page("Library")
    page.get_by_role("button", name="Missing files: 2").click()
    panel = page.get_by_label("Missing files", exact=True)
    panel.get_by_role("button", name="Discard all…").click()
    expect(confirm(page)).to_contain_text("Discard the labels of all 2 missing files?")
    expect(confirm(page)).to_contain_text("sub")
    confirm(page).get_by_role("button", name="Discard all").click()
    expect(panel).to_contain_text("None: every labelled file was found")
    expect(page.get_by_role("button", name=re.compile("^Missing files"))).to_have_count(0)

    # Rebuild the Library: asks, saying what is lost; the list comes back
    n = lib.facets()["total"]
    d = open_settings(page, "Library")
    d.get_by_role("button", name="Rebuild the Library…").click()
    expect(confirm(page)).to_contain_text("What is lost")
    confirm(page).get_by_role("button", name="Rebuild").click()
    page.keyboard.press("Escape")
    expect(status(page)).to_have_text(re.compile(rf"^{n} files"), timeout=20_000)
