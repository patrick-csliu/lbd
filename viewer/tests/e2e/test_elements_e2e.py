"""Elements and data points (format 1.2, plan 6a) in a real browser: a slider over a data point's
dimension shows and takes its element, and the axes table lists elements."""

import lbd
import numpy as np
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import explore, frames


def shown(page):
    return explore(page).locator(".tab-body:not([hidden])")


def test_a_slider_shows_and_takes_an_element(viewer, new_page):
    """An axis with elements on a slider (a matrix's entries are curves since 19.16, no slider)."""
    d = lbd.Dataset(title="Quadratures")
    d.add_axis("quadrature", elements=["I", "Q"], label="Quadrature")
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_axis("f", np.linspace(0, 1, 6))
    d.add_value("v", np.zeros((2, 5, 6)), axes=["quadrature", "t", "f"])
    d.plot = {"kind": "heatmap", "x": "f", "y": "t"}
    d.save(viewer.data / "quadratures.lbd")
    page = new_page("Explore")
    frames(page, lambda: row(page, "quadratures.lbd").dblclick())
    box = shown(page).get_by_label("Quadrature value")
    expect(box).to_have_value("I")
    box.fill("q")
    frames(page, lambda: box.press("Enter"))
    expect(box).to_have_value("Q")
    expect(shown(page).get_by_text("(point 2 of 2)")).to_be_visible()
    box.fill("nonsense")
    box.press("Enter")
    expect(shown(page).get_by_text("Type one of: I, Q")).to_be_visible()
    expect(box).to_have_value("Q")


def test_the_axes_table_lists_elements(viewer, values_files, new_page):
    page = new_page("Library")
    page.locator('.library-row[title$="12 tomography.lbd"]').click(timeout=20_000)
    table = page.locator(".library-detail")
    # plan 19 (19.16): a data point is described with its value; only the sweep is an axis
    expect(table.get_by_text("vector of 3: x, y, z")).to_be_visible(timeout=10_000)
    expect(table.get_by_text("2 × 2 matrix: row I, Q × column I, Q")).to_be_visible()
    expect(table.get_by_role("columnheader", name="Data point")).to_be_visible()
    expect(table.locator("code", has_text="bloch[1]")).to_have_count(0)
    page.locator('.library-row[title$="11 single shot iq.lbd"]').click()
    expect(table.get_by_text("ground, excited")).to_be_visible(timeout=10_000)
