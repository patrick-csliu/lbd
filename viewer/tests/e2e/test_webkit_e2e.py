"""The page in Safari's engine (plan 40): on a Mac, LBD's own window shows the viewer with WebKit.

Some of the browser tests, run once more in Playwright's WebKit: the Library, Explore (reading,
zooming), Figure's tabs and their menus, the Styles page and Settings. Their own files run them in
Chromium; here `new_page` opens WebKit pages (this module's fixture wins over conftest's), so the
same test functions run unchanged. Skipped without Playwright's WebKit (`playwright install webkit`).
"""

import re

import pytest
from playwright import sync_api

from conftest import TIMEOUT_MS
from test_explore_e2e import small_map  # noqa: F401 - a fixture of the tests taken below
from test_explore_e2e import test_explore_reads_zooms_and_resets as test_webkit_explore_reads_zooms_and_resets  # noqa: F401
from test_explore_e2e import test_the_library_shows_a_file_and_opens_it as test_webkit_library_shows_a_file_and_opens_it  # noqa: F401
from test_styles_page_e2e import test_unsaved_changes_ask_before_another_preset_or_page as test_webkit_styles_ask_before_leaving  # noqa: F401
from test_tab_bar_e2e import test_a_tab_menu_has_its_file_and_all_tabs as test_webkit_a_tab_menu  # noqa: F401
from test_tab_bar_e2e import test_move_all_tabs_to_another_page as test_webkit_move_all_tabs  # noqa: F401


@pytest.fixture(scope="module")
def webkit(playwright):
    """WebKit from the run's one Playwright (conftest)."""
    try:
        b = playwright.webkit.launch()
    except sync_api.Error as e:
        pytest.skip(f"WebKit for Playwright is missing (uv run playwright install webkit): {e}")
    yield b
    b.close()


@pytest.fixture
def context(webkit, viewer):
    """As conftest's `context`, in WebKit."""
    c = webkit.new_context(viewport={"width": 1280, "height": 800})
    c.add_init_script("try { if (!sessionStorage.getItem('lbd-sidebar-scope')) sessionStorage.setItem('lbd-sidebar-scope', 'folders') } catch (e) {}")
    c.add_init_script("try { if (!localStorage.getItem('lbd-explore-sections')) localStorage.setItem('lbd-explore-sections', '{\"data\":true,\"display\":true,\"processing\":true}'); if (!localStorage.getItem('lbd-explore-inspector-open')) localStorage.setItem('lbd-explore-inspector-open', 'yes') } catch (e) {}")
    c.set_default_timeout(TIMEOUT_MS)
    sync_api.expect.set_options(timeout=TIMEOUT_MS)
    yield c
    c.close()


@pytest.fixture
def new_page(context, viewer):
    def open_page(workspace: str = "Figure"):
        page = context.new_page()
        page.goto(viewer.url)
        sync_api.expect(page).to_have_title(re.compile(r"Page \d+$"))
        page.get_by_role("tab", name=workspace, exact=True).click()
        return page

    return open_page
