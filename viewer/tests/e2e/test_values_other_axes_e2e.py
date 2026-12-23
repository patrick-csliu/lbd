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


# ---- plan 45: played through, as the user did: what is ticked is what is asked for, and nothing is refused --


class Played:
    """A page's form, with what it asked the server for (the newest settings) and what was refused."""

    def __init__(self, page, where, explore):
        self.page, self.where, self.explore, self.spec, self.refused = page, where, explore, {}, []
        page.on("request", self._asked)
        page.on("response", lambda r: self.refused.append(r.url) if r.status >= 400 else None)

    def _asked(self, r):
        if r.method != "POST" or not re.search(r"/api/(render|explore/[^/]+/(spec|render))$", r.url):
            return
        body = r.post_data_json or {}
        if "spec" in body:
            self.spec = body["spec"] or {}
        if self.explore and "settings" in body:
            self.spec = {**self.spec, "select": (body["settings"] or {}).get("select")}

    def value(self, name):
        return self.where.get_by_role("checkbox", name=name, exact=True)

    def tick(self, name):
        self.value(name).locator("xpath=..").click()

    def curves(self, axis):
        return self.where.locator("fieldset.axis-select").filter(has_text=f"Curves shown ({axis})")

    def unfold(self, axis):
        self.curves(axis).locator("button.fold").click()
        expect(self.curves(axis).locator("li").first).to_be_visible()

    def chosen(self, axis, n):
        expect(self.curves(axis).locator("li.on")).to_have_count(n)

    def asked(self, **want):
        """The newest settings asked for have these (None: not given)."""
        for _ in range(100):
            if all((self.spec.get(k) or None) == v for k, v in want.items()):
                return
            self.page.wait_for_timeout(50)
        assert {k: self.spec.get(k) for k in want} == want

    def says(self, words):
        expect(self.where.locator(".explore-empty:visible, .figure-nothing:visible")).to_have_text(words)

    def shows(self):
        expect(self.where.locator(".explore-empty:visible, .figure-nothing:visible")).to_have_count(0)


@pytest.fixture(params=["Explore", "Figure"])
def played(request, models, new_page, cfg):
    if request.param == "Figure":
        page = new_page()
        open_file(page, "models.lbd")
        where = page.locator(".tab-body:not([hidden])")
    else:
        cfg.set_explore({"new_panels": 1})
        page = new_page("Explore")
        row(page, "models.lbd").dblclick()
        where = page.locator("main:not([hidden])")
    p = Played(page, where, request.param == "Explore")
    expect(p.value("Z0 (Ohm)")).to_be_checked(timeout=15_000)
    return p


def test_the_lists_open_name_their_points_and_keep_their_choices(played):
    p = played
    p.unfold("Model")
    expect(p.curves("Model").locator("li")).to_have_text(["0 a", "1 b", "2 c"])     # the number and the name
    p.curves("Model").get_by_role("checkbox", name="Model 1 b").uncheck()
    p.asked(select={"model": [0, 2]})
    p.tick("Z0 (HFSS) (Ohm)")
    p.unfold("HFSS case")                                                   # the second list opens too
    p.chosen("Model", 2)                                                    # and the first keeps its choice
    p.curves("HFSS case").get_by_role("checkbox", name="HFSS case 0 PEC").uncheck()
    p.asked(select={"model": [0, 2], "case": [1]})
    # one value's One curve per changes that value only
    p.where.get_by_label("One curve per", exact=True).select_option("none")
    p.chosen("HFSS case", 1)
    expect(p.where.get_by_label("One curve per, Z0 (HFSS)")).to_have_value("case")
    p.where.get_by_label("One curve per", exact=True).select_option("model")
    p.chosen("HFSS case", 1)
    p.where.get_by_label("One curve per, Z0 (HFSS)").select_option("none")
    expect(p.where.get_by_label("One curve per", exact=True)).to_have_value("model")
    p.tick("Z0 (HFSS) (Ohm)")
    expect(p.curves("Model")).to_be_visible()
    assert not p.refused


def test_none_ticked_leaves_an_empty_plot_that_says_so(played):
    p = played
    p.tick("Z0 (HFSS) (Ohm)")
    p.unfold("Model")
    p.unfold("HFSS case")
    p.curves("Model").get_by_role("button", name="None").click()
    p.asked(select={"model": []})
    p.shows()                                                               # the other value's curves are drawn
    p.curves("HFSS case").get_by_role("button", name="None").click()
    p.says("No curve is ticked.")
    if not p.explore:
        expect(p.where.get_by_role("button", name="PDF", exact=True)).to_be_disabled()
        expect(p.where.get_by_role("button", name="Save view")).to_be_disabled()
    p.curves("Model").get_by_role("checkbox", name="Model 2 c").check()
    p.asked(select={"model": [2], "case": []})
    p.shows()
    # the first value unticked: the next stays, along its own axis; then the last one too
    p.tick("Z0 (Ohm)")
    expect(p.value("Z0 (Ohm)")).not_to_be_checked()
    expect(p.value("Z0 (HFSS) (Ohm)")).to_be_checked()
    p.curves("HFSS case").get_by_role("button", name="All").click()
    p.asked(values=["Z0_hfss"], x="W_hfss", series="case", select=None)
    p.tick("Z0 (HFSS) (Ohm)")
    p.says("No value is ticked.")
    expect(p.value("Z0 (HFSS) (Ohm)")).not_to_be_checked()
    p.tick("Z0 (Ohm)")
    p.shows()
    p.asked(values=["Z0"])
    if not p.explore:
        expect(p.where.get_by_role("button", name="PDF", exact=True)).to_be_enabled()
    assert not p.refused


def test_bars_and_scatter_may_be_empty_too(played):
    p = played
    for kind in ("Bars", "Scatter"):
        p.where.get_by_label("Plot type").first.select_option(label=kind)
        if not p.value("Z0 (Ohm)").is_checked():
            p.tick("Z0 (Ohm)")
        expect(p.value("Z0 (Ohm)")).to_be_checked()
        p.shows()
        p.tick("Z0 (Ohm)")
        p.says("No value is ticked.")
    assert not p.refused


def test_an_explore_panel_left_empty_opens_empty_again(models, new_page, cfg):
    cfg.set_explore({"new_panels": 1})
    page = new_page("Explore")
    row(page, "models.lbd").dblclick()
    p = Played(page, page.locator("main:not([hidden])"), True)
    expect(p.value("Z0 (Ohm)")).to_be_checked(timeout=15_000)
    with page.expect_response(lambda r: r.url.endswith("/api/explore/remembered") and r.request.method == "PUT"
                              and (r.request.post_data_json["state"]["panels"][0]["spec"].get("values") == [])):
        p.tick("Z0 (Ohm)")
    page.reload()
    if not p.where.locator(".explore-stage").count():
        row(page, "models.lbd").dblclick()
    p.says("No value is ticked.")
    p.tick("Z0 (Ohm)")
    expect(p.value("Z0 (Ohm)")).to_be_checked()
    p.shows()
    assert not p.refused
