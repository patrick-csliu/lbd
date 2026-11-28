"""Leaving the page with unsaved Figure changes asks first (plan 21.5l, F-007): reloading or
closing the browser tab raises the browser's own question while a Figure tab has unsaved
changes; without them it doesn't. Tabs aren't restored after a reload."""

import json

import lbd
import numpy as np
from pageui import open_file
from playwright.sync_api import Page, expect


def sweep(viewer):
    d = lbd.Dataset(title="Sweep")
    d.add_axis("t", np.arange(10.0), unit="s", label="Time")
    d.add_value("v", np.arange(10.0), axes="t", unit="V", label="Signal")
    d.save(viewer.data / "sweep.lbd")


def reload_asks(page: Page) -> bool:
    """Reload; True when the page asked first (the question is answered with Leave)."""
    asked = []

    def answer(dialog):
        asked.append(dialog.type)
        dialog.accept()

    page.on("dialog", answer)
    try:
        page.reload()
        expect(page.get_by_role("tab", name="Figure", exact=True)).to_be_visible()
    finally:
        page.remove_listener("dialog", answer)
    assert all(t == "beforeunload" for t in asked)
    return bool(asked)


def test_reload_asks_only_with_unsaved_changes(viewer, new_page):
    sweep(viewer)
    page = new_page()
    with page.expect_response(lambda r: r.url.endswith("/api/render")):
        open_file(page, "sweep.lbd")
    fig = page.locator(".tab-body:not([hidden])")
    page.mouse.click(5, 5)                                      # the browser asks only after a click on the page
    assert not reload_asks(page)                                # nothing changed: no question

    page.get_by_role("tab", name="Figure", exact=True).click()
    open_file(page, "sweep.lbd")
    title = fig.get_by_label("Title", exact=True)
    with page.expect_response(lambda r: r.url.endswith("/api/render") and json.loads(r.request.post_data)["spec"].get("axes", {}).get("title") == "Mine"):
        title.fill("Mine")
        title.press("Enter")
    expect(fig.get_by_role("group", name="View")).to_contain_text("changed")
    page.mouse.click(5, 5)                                      # the browser asks only after a click on the page
    assert reload_asks(page)
