"""Several pages and the app shell (plan 26, lane P): what one page does reaches the others as it
should (renames, the Recycle Bin, labels), the viewer stopping, files opened from outside."""

import re
import time

import httpx
from pageui import deliver, open_file, row, section, tab, toast, type_json
from playwright.sync_api import expect


def call(viewer, method: str, path: str, **kw):
    r = httpx.request(method, f"http://127.0.0.1:{viewer.port}{path}", headers={"X-LBD-Token": viewer.state.token},
                      timeout=15, **kw)
    r.raise_for_status()
    return r.json()


def shown(page):
    return page.locator(".tab-body:not([hidden])")


def title_box(page):
    return section(shown(page), "Axes").get_by_label("Title")


def set_title(page, text: str):
    title = title_box(page)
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
    add_tag(viewer, "a.lbd", "tagged")
    written_into_the_file(viewer, "a.lbd")
    time.sleep(2.5)                                        # the tab has seen the file since
    call(viewer, "POST", "/api/file/rename", json={"path": viewer.path("a.lbd"), "name": "renamed.lbd"})
    expect(tab(one, "renamed.lbd")).to_be_visible()
    time.sleep(2.5)                                        # its check for changed files has run
    expect(title_box(one)).to_have_value("Kept title")
    expect(toast(one, "unsaved plot settings were dropped")).to_have_count(0)


def test_a_save_after_the_viewer_stopped_shows_the_stopped_banner_at_once(viewer, new_page):
    """F-2003: for 20–30 s after the viewer stopped, every page looked normal and a save said only
    "Failed to fetch"; the banner came with the third missed heartbeat."""
    one = new_page()
    open_file(one, "a.lbd")
    # drawn before the viewer stops (a figure still being drawn then is shown as "can't be drawn")
    with one.expect_response(lambda r: "/api/render" in r.url and "Not saved" in (r.request.post_data or ""),
                             timeout=20_000):
        set_title(one, "Not saved")
    viewer.server.should_exit = True                       # the viewer stops (lbd-view --stop)
    viewer.thread.join(timeout=10)
    shown(one).get_by_role("button", name="Save view").click(force=True)
    expect(one.locator(".stopped-banner")).to_contain_text("The viewer has stopped.", timeout=3_000)
    expect(one.locator(".toast", has_text="Failed to fetch")).to_have_count(0)
    expect(title_box(one)).to_have_value("Not saved")   # still there to copy


def test_a_stopped_measurements_tab_dot_and_words_agree(viewer, new_page):
    """F-1222: the file's tab kept its green dot after "Stopped before finishing", and the line
    said "100 %" for a measurement that stopped."""
    import lbd
    import numpy as np
    import pytest

    w = lbd.Writer(viewer.data / "live.lbd", title="Live sweep")
    w.add_axis("power", np.arange(4.0), unit="dBm")
    w.add_value("S21", axes=["power"])
    for i in range(4):
        w.write(power=i, S21=float(i))                      # every point: it reached its total
    w.flush()
    w._beat_now(force=True)
    page = new_page("Explore")
    row(page, "live.lbd.writing").dblclick()
    line = page.locator("main:not([hidden]) .measuring-status")
    dot = page.locator("main:not([hidden]) .tab .tab-measuring")
    expect(line).to_contain_text("Measuring")
    expect(dot).not_to_have_class(re.compile(r"\bstopped\b"))
    with pytest.warns(lbd.LBDWarning, match="stopped with RuntimeError"):
        w.__exit__(RuntimeError, RuntimeError("instrument did not answer"), None)   # it stops, unfinished
    expect(line).to_contain_text("Stopped before finishing", timeout=15_000)
    expect(dot).to_have_class(re.compile(r"\bstopped\b"))
    expect(line).to_contain_text("4 points written")
    expect(line).not_to_contain_text("%")


def test_a_file_opened_from_outside_closes_the_files_slide_over(viewer, context):
    """F-1811: below 1280 px a switch to Figure with no file opens the Files slide-over; a file
    then opened from Explorer (or another page) showed under it."""
    page = context.new_page()
    page.set_viewport_size({"width": 960, "height": 800})
    page.goto(viewer.url)
    expect(page).to_have_title(re.compile(r"Page \d+$"))
    page.get_by_role("tab", name="Figure", exact=True).click()
    sidebar = page.locator("aside.sidebar")
    expect(sidebar).to_be_visible()                        # the slide-over, to choose a file
    assert deliver(viewer, "a.lbd")["delivered"]
    expect(tab(page, "a.lbd")).to_be_visible()
    expect(sidebar).to_be_hidden()                         # the controls are free
    expect(page.locator(".drawer-backdrop")).to_have_count(0)


def test_a_new_page_slow_to_open_its_file_stays_connected(viewer, context, monkeypatch):
    """F-2007: a new page opened its files before it first listened; when that took longer than
    the viewer waits for a new page's first poll (a slow or busy computer), the page was dropped
    and its tab said 🔒 "this viewer page is no longer connected … Close this tab"."""
    from urllib.parse import quote

    acquire = viewer.state.pages.acquire

    def slow(*args):
        time.sleep(viewer.state.pages.offline_grace + 1.5)   # longer than a new page may stay silent
        return acquire(*args)

    monkeypatch.setattr(viewer.state.pages, "acquire", slow)
    page = context.new_page()
    page.goto(f"{viewer.url}&open={quote(viewer.path('a.lbd'))}&in=figure")
    expect(tab(page, "a.lbd")).to_be_visible(timeout=15_000)
    expect(tab(page, "a.lbd")).not_to_have_class(re.compile(r"\blocked\b"))
    expect(page.locator(".tab-label", has_text="🔒")).to_have_count(0)
    pages = call(viewer, "GET", "/api/pages")["pages"]
    assert [[f.replace("\\", "/").rsplit("/", 1)[-1] for f in p["files"]] for p in pages] == [["a.lbd"]]


def test_ctrl_comma_opens_the_settings(viewer, new_page):
    """F-1217: no key opened the settings."""
    page = new_page("Library")
    page.keyboard.press("ControlOrMeta+Comma")
    expect(page.get_by_role("dialog", name="Settings")).to_be_visible()


def add_tag(viewer, name: str, tag: str, seconds: float = 20):
    """Tag a file as another page does (the Library may still be reading the folder: 409)."""
    deadline = time.monotonic() + seconds
    while True:
        r = httpx.post(f"http://127.0.0.1:{viewer.port}/api/library/labels", headers={"X-LBD-Token": viewer.state.token},
                       json={"paths": [viewer.path(name)], "add_tags": [tag]}, timeout=15)
        if r.status_code != 409 or time.monotonic() > deadline:
            r.raise_for_status()
            return
        time.sleep(0.3)


def test_explores_labels_tab_follows_a_tag_added_in_another_page(viewer, new_page):
    """F-2009: the Labels tab read the labels once; a tag added in another page didn't show (and
    a comment typed there then overwrote the other page's)."""
    new_page()
    two = new_page("Explore")
    row(two, "c.lbd").dblclick()
    main = two.locator("main:not([hidden])")
    main.get_by_role("button", name="Labels", exact=True).first.click()
    body = main.locator(".side-panel-body")
    expect(body.get_by_role("button", name="Add a tag")).to_be_visible()
    add_tag(viewer, "c.lbd", "from-page-one")
    expect(body.get_by_label("Tags", exact=True)).to_contain_text("from-page-one", timeout=2_000)


def test_a_file_recycled_from_another_page_closes_its_explore_tab_here(viewer, new_page):
    """F-2002: only Figure tabs of a recycled file were closed; an Explore tab of it stayed, with
    no note."""
    one = new_page()
    two = new_page("Explore")
    row(two, "b.lbd").dblclick()
    explore_tab = two.locator("main:not([hidden]) .tab")
    expect(explore_tab).to_have_count(1)
    call(viewer, "POST", "/api/file/trash", json={"path": viewer.path("b.lbd")})
    expect(explore_tab).to_have_count(0)
    expect(toast(two, "b.lbd was moved to the Recycle Bin / Trash; its tab was closed.")).to_be_visible()
    expect(toast(one, "its tab was closed")).to_have_count(0)    # a page without it: nothing to say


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
    # the larger JSON window lies over the controls: press Undo without a pointer click through it
    shown(two).get_by_role("button", name="Undo", exact=True).dispatch_event("click")   # Undo still knows the first title
    expect(title_box(two)).to_have_value("First")


def test_closing_a_figure_tab_with_unsaved_changes_asks_first(viewer, new_page):
    """F-1401: the tab's × dropped unsaved changes without a question."""
    page = new_page()
    open_file(page, "a.lbd")
    set_title(page, "Not saved")
    page.get_by_role("button", name="Close a.lbd").click()
    dialog = page.get_by_role("dialog", name="Close a tab with unsaved changes?")
    expect(dialog).to_be_visible()
    page.keyboard.press("Enter")                         # Cancel has the focus: the tab stays
    expect(dialog).to_be_hidden()
    expect(tab(page, "a.lbd")).to_be_visible()
    expect(title_box(page)).to_have_value("Not saved")
    page.get_by_role("button", name="Close a.lbd").click()
    page.get_by_role("button", name="Close without saving").click()
    expect(tab(page, "a.lbd")).to_have_count(0)
