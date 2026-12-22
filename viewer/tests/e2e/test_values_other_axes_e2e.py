"""Plan 43: Z0 of named models along 241 widths and Z0 of a simulation along 18 widths (both in m)
couldn't be shown together: ticking the second replaced the first without a word. Now a value along
another axis of the same unit joins the plot; each value chooses its own One curve per, each series
axis has its own Curves shown list; a value that still can't join says why before a click."""

import re

import numpy as np
import pytest
from playwright.sync_api import expect

import lbd
from pageui import open_file, row


@pytest.fixture
def models(viewer):
    d = lbd.Dataset(title="Models")
    d.add_axis("W", np.linspace(2e-6, 3e-4, 41), unit="m", label="Strip width")
    d.add_axis("W_hfss", np.linspace(2e-6, 3e-4, 6), unit="m", label="Strip width (HFSS points)")
    d.add_axis("model", np.arange(3), elements=["a", "b", "c"], label="Model")
    d.add_axis("case", np.arange(2), elements=["PEC", "Nb"], label="HFSS case")
    d.add_axis("f", [1e9, 2e9], unit="Hz", label="Frequency")
    d.add_value("Z0", np.outer([1.0, 2.0, 3.0], np.linspace(20, 1, 41)), axes=["model", "W"], unit="Ohm")
    d.add_value("Z0_hfss", np.outer([1.5, 2.5], np.linspace(20, 1, 6)), axes=["case", "W_hfss"], unit="Ohm",
                label="Z0 (HFSS)")
    d.add_value("other", np.ones((2, 2)), axes=["case", "f"], unit="Ohm")
    d.plot = {"kind": "curve", "values": ["Z0"], "series": "model"}
    d.save(viewer.data / "models.lbd")


def check_form(where, tip):
    z0 = where.get_by_role("checkbox", name="Z0 (Ohm)", exact=True)
    hfss = where.get_by_role("checkbox", name="Z0 (HFSS) (Ohm)", exact=True)
    expect(z0).to_be_checked()
    # a value without an axis in m says why before a click would replace the plot
    other = where.get_by_role("checkbox", name="other (Ohm)", exact=True).locator("xpath=..")
    expect(other).to_have_attribute("title", tip)
    hfss.locator("xpath=..").click()
    expect(hfss).to_be_checked()
    expect(z0).to_be_checked()                             # it joined: Z0 stays
    expect(where.get_by_label("One curve per", exact=True)).to_have_value("model")
    own = where.get_by_label("One curve per, Z0 (HFSS)")
    expect(own).to_have_value("case")
    expect(where.get_by_text("Curves shown (Model)")).to_be_visible()
    expect(where.get_by_text("Curves shown (HFSS case)")).to_be_visible()
    own.select_option("none")                              # one curve of it, a slider for its case
    expect(where.locator(".slice-head", has_text="HFSS case")).to_be_visible()
    expect(where.get_by_text("Curves shown (HFSS case)")).to_have_count(0)


def test_the_figure_page_shows_values_along_two_axes(models, new_page):
    page = new_page()
    open_file(page, "models.lbd")
    check_form(page.locator(".tab-body:not([hidden])"), "Replaces the plot: it has no axis Strip width and not exactly "
                                                        "one other axis in m to be drawn along")


def test_explore_shows_values_along_two_axes(models, new_page, cfg):
    cfg.set_explore({"new_panels": 1})
    page = new_page("Explore")
    row(page, "models.lbd").dblclick()
    where = page.locator("main:not([hidden])")
    expect(where.get_by_role("checkbox", name="Z0 (Ohm)", exact=True)).to_be_checked(timeout=15_000)
    check_form(where, re.compile("Different axis: clicking shows it here instead"))   # Explore's own tip (16.46)
