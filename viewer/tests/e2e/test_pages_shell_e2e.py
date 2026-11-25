"""Several pages and the app shell (plan 26, lane P): what one page does reaches the others as it
should (renames, the Recycle Bin, labels), the viewer stopping, files opened from outside."""

import re
import time

import httpx
from pageui import open_file, section, tab, toast, type_json
from playwright.sync_api import expect


def call(viewer, method: str, path: str, **kw):
    r = httpx.request(method, f"http://127.0.0.1:{viewer.port}{path}", headers={"X-LBD-Token": viewer.state.token},
                      timeout=15, **kw)
    r.raise_for_status()
    return r.json()


def shown(page):
    return page.locator(".tab-body:not([hidden])")


def set_title(page, text: str):
    title = shown(page).get_by_label("Title")
    title.fill(text)
    title.press("Enter")
    expect(title).to_have_value(text)


def written_into_the_file(viewer, name: str, seconds: float = 15):
    """Wait until LBD wrote the labels into the data file (about 2 s after the edit)."""
    path = viewer.path(name)
    deadline = time.monotonic() + seconds
    import lbd

    while time.monotonic() < deadline:
        try:
            found = lbd.labels(path)
            if found is not None and found.tags:
                return
        except Exception:
            pass
        time.sleep(0.2)
    raise AssertionError("the labels were never written into the file")


def test_a_rename_after_a_label_change_keeps_the_unsaved_settings(viewer, new_page):
    """F-2005: LBD's own label write was recorded by path; after a rename the file looked changed,
    so an open Figure tab dropped its unsaved settings ("changed on disk while this tab was being
    moved")."""
    one = new_page()
    open_file(one, "a.lbd")
    set_title(one, "Kept title")
    call(viewer, "POST", "/api/library/labels", json={"paths": [viewer.path("a.lbd")], "add_tags": ["tagged"]})
    written_into_the_file(viewer, "a.lbd")
    time.sleep(2.5)                                        # the tab has seen the file since
    call(viewer, "POST", "/api/file/rename", json={"path": viewer.path("a.lbd"), "name": "renamed.lbd"})
    expect(tab(one, "renamed.lbd")).to_be_visible()
    time.sleep(2.5)                                        # its check for changed files has run
    expect(shown(one).get_by_label("Title")).to_have_value("Kept title")
    expect(toast(one, "unsaved plot settings were dropped")).to_have_count(0)


def test_a_rename_from_another_page_keeps_the_open_json_window_and_undo(viewer, new_page):
    """F-2001: the tab's view was made anew under the new name: the Annotations JSON window closed
    with its typed text, and Undo started again."""
    one, two = new_page(), new_page()
    open_file(two, "a.lbd")
    set_title(two, "First")
    set_title(two, "Second")
    section(shown(two), "Annotations").get_by_role("button", name="Edit as JSON…").click()
    window = two.get_by_role("dialog", name="Annotations")
    type_json(window.locator(".cm-content"), '[{"on": "axes", "method": "text"')
    call(viewer, "POST", "/api/file/rename", json={"path": viewer.path("a.lbd"), "name": "renamed.lbd"})
    expect(tab(two, "renamed.lbd")).to_be_visible()
    expect(window).to_be_visible()
    expect(window.locator(".cm-content")).to_contain_text('"method": "text"')
    shown(two).get_by_role("button", name="Undo", exact=True).click()   # Undo still knows the first title
    expect(shown(two).get_by_label("Title")).to_have_value("First")
