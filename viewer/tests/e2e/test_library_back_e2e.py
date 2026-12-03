"""Back to the Library from another page (plan 32, item 7), in a real browser: the rows, the total
and the counts last shown are kept for the browser tab, so coming back draws them at once, at the
same place, without "Loading" rows and without reading the list again when nothing changed; a
file added meanwhile is in the list after coming back (the pages in view read again in place)."""

import time
from datetime import datetime, timezone

import lbd
import numpy as np
from playwright.sync_api import Page, expect
from test_library_e2e import every_file, rows, shows

# set in the page before the Library tab is clicked: whether a "Loading" row (or card) is ever drawn
WATCH_LOADING = """() => {
  window.__loadingSeen = false;
  const seen = () => { if (document.querySelector('.library-row.loading, .library-card.loading')) window.__loadingSeen = true; };
  new MutationObserver(seen).observe(document.body, { childList: true, subtree: true });
}"""


def scroller(page: Page):
    return page.locator(".library-list")


def count_requests(page: Page, part: str) -> list:
    """The URLs of the requests containing `part` made from now on (the list grows)."""
    seen: list = []
    page.on("request", lambda r: part in r.url and seen.append(r.url))
    return seen


def to_explore(page: Page) -> None:
    page.get_by_role("tab", name="Explore", exact=True).click()
    expect(scroller(page)).to_have_count(0)                        # the Library page is gone


def back_to_library(page: Page) -> None:
    page.evaluate(WATCH_LOADING)
    page.get_by_role("tab", name="Library", exact=True).click()
    expect(page.locator(".library-row:not(.loading), .library-card:not(.loading)").first).to_be_visible()


def test_coming_back_shows_the_kept_rows_without_reading_them_again(viewer, library_files, new_page):
    page = new_page("Library")
    shows(page, every_file(viewer), 20_000)
    scroller(page).evaluate("el => { el.scrollTop = 900; el.dispatchEvent(new Event('scroll')); }")
    page.wait_for_timeout(500)                                     # the rows there arrive
    first_shown = rows(page).first.locator(".cell-name").inner_text()
    counts_before = page.locator(".library-folders").inner_text()

    to_explore(page)
    page.wait_for_timeout(2500)                                    # the index's state asked for meanwhile
    lists = count_requests(page, "/api/library/list")
    facets = count_requests(page, "/api/library/facets")
    statuses = count_requests(page, "/api/library/status")
    back_to_library(page)
    assert rows(page).first.locator(".cell-name").inner_text() == first_shown
    assert scroller(page).evaluate("el => el.scrollTop") == 900
    shows(page, every_file(viewer))
    assert page.locator(".library-folders").inner_text() == counts_before   # the counts, at once
    page.wait_for_timeout(2500)                                    # the index answered: nothing changed
    assert statuses, "the page asks whether anything changed"
    assert lists == [], lists
    assert facets == [], facets
    assert page.evaluate("window.__loadingSeen") is False

    # Pictures: the pictures drawn are kept too
    page.get_by_role("button", name="Pictures", exact=True).click()
    expect(page.locator(".library-card img").first).to_be_visible(timeout=20_000)
    expect(page.locator(".library-card", has_text="Drawing…")).to_have_count(0, timeout=30_000)
    page.wait_for_timeout(2500)                                    # (the index's state after drawing them)
    to_explore(page)
    previews = count_requests(page, "/api/library/preview?")
    back_to_library(page)
    expect(page.locator(".library-card img").first).to_be_visible()
    page.wait_for_timeout(1500)
    assert previews == [], previews
    assert page.evaluate("window.__loadingSeen") is False
    page.get_by_role("button", name="List", exact=True).click()


def test_a_file_added_meanwhile_is_listed_after_coming_back(viewer, library_files, new_page):
    page = new_page("Library")
    n = every_file(viewer)
    shows(page, n, 20_000)

    to_explore(page)
    before = viewer.state.library.generation
    added = lbd.Dataset(title="Added meanwhile", created=datetime(2030, 1, 1, tzinfo=timezone.utc))  # the newest: first
    added.add_axis("x", np.arange(3.0))
    added.add_value("y", np.arange(3.0), axes="x")
    added.save(viewer.data / "added.lbd")
    deadline = time.monotonic() + 20
    while viewer.state.library.generation == before:               # the index noticed it
        assert time.monotonic() < deadline, "the index didn't notice the new file"
        time.sleep(0.1)
    back_to_library(page)
    shows(page, n + 1)
    expect(rows(page).first.locator(".cell-name")).to_contain_text("Added meanwhile")
    assert page.evaluate("window.__loadingSeen") is False          # refreshed in place, no empty list
