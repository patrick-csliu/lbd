"""The page's security header (plan 30, 0e2.1; server.UI_CSP): the page works as before under it.
Every workspace is used once (a figure drawn, a picture in Explore, the Library, the Styles page
with its preview) while the browser reports anything the header stopped: nothing may be."""

import re

from playwright.sync_api import expect

from pageui import open_file, row
from test_explore_e2e import frames
from test_styles_page_e2e import open_styles

# Collects what the browser stopped because of the header (the page's own reports)
WATCH = """window.__cspStopped = [];
document.addEventListener('securitypolicyviolation',
  e => window.__cspStopped.push(`${e.violatedDirective}: ${e.blockedURI || 'inline'}`));"""


def test_every_workspace_works_under_the_security_header(viewer, context):
    context.add_init_script(WATCH)
    page = context.new_page()
    with page.expect_response(lambda r: r.url.split("?")[0].rstrip("/") == viewer.url.split("?")[0].rstrip("/")) as first:
        page.goto(viewer.url)
    assert "script-src 'self'" in first.value.headers["content-security-policy"]
    expect(page).to_have_title(re.compile(r"Page \d+$"))

    with page.expect_response(lambda r: r.url.endswith("/api/render") and r.ok):
        open_file(page, "curve.lbd")                                    # Figure: the figure drawn
    expect(page.locator("main:not([hidden]) img[src^='blob:']").first).to_be_visible()

    page.get_by_role("tab", name="Explore", exact=True).click()         # Explore: a picture
    frames(page, lambda: row(page, "curve.lbd").dblclick())

    page.get_by_role("tab", name="Library", exact=True).click()         # Library: its files listed
    expect(page.locator(".library-row:not(.loading)").first).to_be_visible()

    open_styles(page)                                                   # Styles: the form and its preview
    expect(page.locator(".styles-preview img").first).to_be_visible()

    assert page.evaluate("window.__cspStopped") == []
