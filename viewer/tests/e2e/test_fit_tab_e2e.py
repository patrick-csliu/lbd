"""Plan 36 E2, the Fit tab: an analysis in a tab of Explore's Inspector, here the example plugin
lbd-fit. Where it starts is drawn at once; one curve gives numbers with errors and nothing to save; every
curve of a sweep gives its numbers over the swept axis, follows the curve chosen, and is saved in the file
as numbers (never the curves); opened again, the saved results are there. Results are one folded line in
the list of values, and their errors are never listed."""

import json
import re
import shutil
from pathlib import Path

import h5py
import lbd
import numpy as np
import pytest
from pageui import row
from playwright.sync_api import expect
from test_explore_e2e import frames

from lbd_viewer import analysis_tab

FIT = Path(__file__).resolve().parents[3] / "examples" / "plugins" / "lbd-fit"
CALL_MS = 60_000                       # the plugin's first call starts its process (scipy loads)
X = np.linspace(0.0, 10.0, 201)
CENTRES = np.array([3.0, 4.0, 5.0, 6.0])


def noise(shape, seed=3, size=0.02):
    return size * np.random.default_rng(seed).standard_normal(shape)


def peak(centre, width=0.7):
    return 0.3 + 2.0 * np.exp(-0.5 * ((X - centre) / width) ** 2)


@pytest.fixture
def fit(viewer, new_page):
    """Opens a file in Explore on the Fit tab: fit("peak") → (page, tab)."""
    viewer.state.plugins.use_options(dev_folders=[FIT])
    files = viewer.data

    d = lbd.Dataset(title="One peak")
    d.add_axis("t", X, unit="s")
    d.add_value("v", peak(4.0) + noise(201), axes="t", unit="V")
    d.plot = {"kind": "curve", "x": "t"}
    d.save(files / "peak.lbd")

    d = lbd.Dataset(title="Peaks")
    d.add_axis("B", np.arange(4.0), unit="T")
    d.add_axis("t", X, unit="s")
    v = np.stack([peak(c) for c in CENTRES]) + noise((4, 201))
    v[2] = noise(201, seed=9)                                    # one curve of noise alone
    d.add_value("v", v, axes=["B", "t"], unit="V")
    d.plot = {"kind": "heatmap", "x": "t", "y": "B"}
    d.save(files / "peaks.lbd")

    def opened(name, page=None):
        page = page or new_page("Explore")
        frames(page, lambda: row(page, f"{name}.lbd").dblclick())
        page.get_by_role("tab", name="Fit", exact=True).click()
        tab = page.locator(".analysis-tab")
        expect(tab.get_by_role("table", name="Numbers")).to_be_visible(timeout=CALL_MS)
        return page, tab

    return opened


def numbers(tab, name):
    return tab.get_by_role("table", name="Numbers").locator("tr", has=tab.page.get_by_role("rowheader", name=name, exact=True))


def every(tab):
    """The line that says how the fits of all curves ended."""
    return tab.get_by_role("status", name="All curves")


def value(tab, name):
    text = numbers(tab, name).locator("td.num").inner_text()
    return float(re.match(r"[−\-\d.]+", text)[0].replace("−", "-"))


def test_one_curve_starts_drawn_is_fitted_and_its_form_folds(fit):
    page, tab = fit("peak")
    expect(tab.locator(".tab-start")).to_be_visible()                        # the start, before any fit
    expect(page.get_by_label("Show fit")).to_be_checked()
    expect(tab.get_by_label("Model").locator("option").first).to_have_text("Gaussian")   # no "(Gaussian)" beside it
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.found")).to_be_visible(timeout=CALL_MS)
    assert abs(value(tab, "centre") - 4.0) < 0.02
    expect(numbers(tab, "centre")).to_contain_text("±")
    expect(tab.locator(".tab-form > summary")).to_have_text(re.compile("Gaussian"))      # one line: the result has the room
    expect(tab.get_by_label("Model")).to_be_hidden()
    expect(tab.get_by_role("button", name="Copy numbers")).to_be_visible()
    expect(tab.get_by_role("button", name="Save in file…")).to_be_visible()              # the whole file was fitted


def test_hold_a_number_with_its_unit_and_a_changed_setting_greys_the_result(fit):
    page, tab = fit("peak")
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.found")).to_be_visible(timeout=CALL_MS)
    tab.get_by_role("button", name="Hold centre at this value").click()
    expect(tab.locator(".tab-verdict.stale")).to_be_visible()
    tab.get_by_role("button", name="Set centre").click()
    box = tab.get_by_label("centre: held at")
    box.fill("three")
    box.press("Enter")
    expect(tab.locator(".quantity-box .error-text")).to_have_text("Not a number")
    box.fill("3900 ms")
    box.press("Enter")
    tab.locator(".tab-run .primary").click()
    expect(numbers(tab, "centre")).to_contain_text("held", timeout=CALL_MS)
    assert value(tab, "centre") == 3.9


def test_models_show_only_their_own_settings(fit):
    _, tab = fit("peak")
    expect(tab.get_by_label("Degree")).to_have_count(0)
    tab.get_by_label("Model").select_option(label="Polynomial")
    expect(tab.get_by_label("Degree")).to_be_visible()
    expect(tab.get_by_label("Number of peaks")).to_have_count(0)
    expect(tab.get_by_label("Refits for the errors")).to_have_count(0)                   # folded
    tab.get_by_text("More settings").click()
    expect(tab.get_by_label("Refits for the errors")).to_be_visible()
    expect(tab.get_by_role("button", name="Set a range")).to_be_visible()


def test_one_curve_of_a_sweep_is_shown_and_never_saved(fit):
    _, tab = fit("peaks")
    tab.get_by_role("button", name="This curve", exact=True).click()
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.found")).to_be_visible(timeout=CALL_MS)
    expect(tab.locator(".tab-where")).to_contain_text("B = 0 T")                         # which curve, in words
    expect(tab.get_by_role("button", name="Copy numbers")).to_be_visible()
    expect(tab.get_by_role("button", name="Save in file…")).to_have_count(0)


def test_every_curve_is_fitted_looked_through_saved_and_there_again(fit, viewer):
    page, tab = fit("peaks")
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    over = tab.get_by_role("region", name="Every curve")
    expect(every(tab)).to_contain_text("3 found, 1 to check", timeout=CALL_MS)
    every(tab).get_by_role("button", name="Go to the first to check").click()            # the curve of noise
    expect(tab.locator(".tab-where")).to_contain_text("B = 2 T")
    expect(tab.locator(".tab-verdict.look")).to_be_visible()

    # one folded line in the values, its errors not listed
    values = page.get_by_role("group", name="Value")
    results = values.locator(".result-set")
    expect(results).to_have_count(1)
    expect(values.get_by_text("centre")).to_be_hidden()
    results.locator("summary").click()
    expect(results.get_by_text("centre")).to_be_visible()
    expect(results.get_by_text(re.compile("error"))).to_have_count(0)

    over.get_by_role("button", name="Save in file…").click()
    ask = page.get_by_role("dialog")
    expect(ask.get_by_label(re.compile("Also as metadata"))).to_be_checked()
    ask.get_by_role("button", name="Save", exact=True).click()
    expect(over).to_contain_text("Saved in the file", timeout=CALL_MS)
    with h5py.File(viewer.data / "peaks.lbd") as f:
        part = f["plugins/lbd-fit"]
        sizes = []
        part.visititems(lambda _, o: sizes.append(o.size) if isinstance(o, h5py.Dataset) else None)
        assert sizes and max(sizes) <= 4                                                 # never an array along t
        np.testing.assert_allclose(f["plugins/lbd-fit/v_along_t/centre"][[0, 1, 3]], CENTRES[[0, 1, 3]], atol=0.02)
    assert lbd.load(viewer.data / "peaks.lbd").meta["fit"]["curves"] == 4

    analysis_tab.store().forget_all()                                                    # as a viewer started anew
    page.reload()
    page, tab = fit("peaks", page)
    over = tab.get_by_role("region", name="Every curve")
    expect(every(tab)).to_contain_text("3 found, 1 to check", timeout=CALL_MS)
    expect(over).to_contain_text("Saved in the file")
    expect(page.get_by_label("Show fit")).to_be_checked()


def test_a_number_opens_over_the_swept_axis_as_a_panel(fit):
    page, tab = fit("peaks")
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    over = tab.get_by_role("region", name="Every curve")
    expect(over.get_by_label("Number shown over the curves")).to_have_value("centre", timeout=CALL_MS)
    frames(page, lambda: over.get_by_role("button", name="With parameters").click())
    expect(page.locator(".panel-title .panel-name").nth(1)).to_contain_text("centre")


def test_noise_is_not_called_a_good_fit(fit, viewer):
    d = lbd.Dataset(title="Noise")
    d.add_axis("f", np.linspace(5.99e9, 6.01e9, 201), unit="Hz")
    d.add_value("v", noise(201, seed=11), axes="f", unit="V")
    d.plot = {"kind": "curve", "x": "f"}
    d.save(viewer.data / "noise.lbd")
    _, tab = fit("noise")
    tab.get_by_label("Model").select_option(label="Exponential decay")
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.look")).to_be_visible(timeout=CALL_MS)
    wide = tab.evaluate("e => [e.querySelector('.tab-numbers').offsetWidth, e.offsetWidth]")
    assert wide[0] <= wide[1], "the table stays inside the tab, whatever the numbers"


# ---- plan 37: the curve you see, and a direction --------------------------------------------------------


def test_this_curve_is_the_one_shown(fit):
    """With one curve ticked, the tab worked on the first of the file and drew its start over the other."""
    page, tab = fit("peaks")
    page.get_by_label("Plot type").select_option(label="Curves")
    where = tab.locator(".tab-where")
    expect(where).to_contain_text("B = 0 T")
    page.get_by_role("button", name=re.compile("Curves shown")).click()
    page.get_by_role("button", name="None", exact=True).click()
    expect(tab).to_contain_text("No curve is shown")
    expect(tab.locator(".tab-run .primary")).to_be_disabled()
    page.get_by_role("checkbox", name="B 3", exact=True).check()
    expect(where).to_contain_text("B = 3 T")
    tab.locator(".tab-run .primary").click()
    expect(tab.get_by_role("row", name=re.compile("^centre"))).to_contain_text("6.0", timeout=CALL_MS)
    expect(page.get_by_label("Show fit")).to_be_enabled()
    # a point of the small plot chooses a curve that isn't shown: it is shown then
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    chart = tab.get_by_role("slider")
    expect(chart).to_be_visible(timeout=CALL_MS)
    chart.press("ArrowLeft")
    expect(where).to_contain_text("B = 2 T")
    expect(page.get_by_role("checkbox", name="B 2", exact=True)).to_be_checked()


def test_a_fit_has_a_direction_and_each_is_kept(fit, viewer):
    page, tab = fit("peaks")
    along = tab.get_by_label("Fit along")
    expect(along).to_have_value("t")
    expect(tab.locator(".tab-direction")).to_contain_text("One fit per B: 4")
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    over = tab.get_by_role("region", name="Every curve")
    expect(every(tab)).to_contain_text("All 4 curves", timeout=CALL_MS)
    along.select_option("B")                                             # the plot turns with it
    expect(page.get_by_label("Horizontal axis")).to_have_value("B")
    expect(tab.locator(".tab-direction")).to_contain_text("One fit per t: 201")
    expect(tab.locator(".tab-run .primary")).to_have_text(re.compile("201 curves|this curve"))
    expect(over).to_have_count(0)                                        # nothing of the other direction
    expect(tab.locator(".tab-elsewhere")).to_contain_text("along t (not saved)")
    tab.get_by_role("button", name="along t", exact=True).click()
    expect(every(tab)).to_contain_text("All 4 curves")
    expect(along).to_have_value("t")


# ---- plan 37: numbers you can trust (F-3303, F-3314, F-3318, F-3320, F-3321) ------------------------------


def test_a_number_without_a_value_is_never_held_at_zero(fit, viewer):
    d = lbd.Dataset(title="Holes")
    d.add_axis("B", np.arange(2.0), unit="T")
    d.add_axis("t", X, unit="s")
    v = np.stack([peak(c) for c in (3.0, 4.0)]) + noise((2, 201))
    v[0, 4:] = np.nan                                                    # four points: no fit of four parameters
    d.add_value("v", v, axes=["B", "t"], unit="V")
    d.plot = {"kind": "heatmap", "x": "t", "y": "B"}
    d.save(viewer.data / "holes.lbd")
    _, tab = fit("holes")
    tab.get_by_role("button", name="All 2 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(every(tab)).to_contain_text("1 without a result", timeout=CALL_MS)
    tab.get_by_role("button", name="This curve", exact=True).click()
    expect(tab.locator(".tab-verdict.failed")).to_be_visible()
    tab.get_by_role("button", name="Hold centre at this value").click()
    box = tab.get_by_label("centre: held at")                            # asked for, not held at 0
    expect(box).to_have_value("")
    expect(tab.get_by_role("button", name="Hold centre at this value")).to_have_attribute("aria-pressed", "false")
    box.fill("3.5 s")
    box.press("Enter")
    expect(tab.get_by_role("button", name="Let centre change")).to_have_attribute("aria-pressed", "true")
    expect(tab.get_by_label("centre: held at")).to_have_value("3.5")


def test_limits_that_cant_be_are_said_at_the_box(fit):
    _, tab = fit("peak")
    tab.get_by_role("button", name="Set sigma").click()
    low, high = tab.get_by_label("sigma: lowest"), tab.get_by_label("sigma: highest")
    for box, text in ((low, "500 ms"), (high, "400 ms")):
        box.fill(text)
        box.press("Enter")
    expect(tab.locator(".quantity-box .error-text")).to_have_text(re.compile("must be above the lowest"))
    high.fill("2 s")
    high.press("Enter")
    expect(tab.locator(".quantity-box .error-text")).to_have_count(0)
    # the limits are the Gaussian's: another model has its own, and they are back with it
    tab.get_by_label("Model").select_option(label="Lorentzian")
    expect(numbers(tab, "fwhm")).to_be_visible(timeout=CALL_MS)
    tab.get_by_label("Model").select_option(label="Gaussian")
    expect(numbers(tab, "sigma")).to_be_visible(timeout=CALL_MS)
    expect(tab.get_by_role("button", name="Set sigma")).to_have_class(re.compile(r"\bon\b"))


def test_the_ends_of_a_range_never_swap(fit):
    _, tab = fit("peak")
    tab.get_by_text("More settings").click()
    expect(tab.locator(".schema-more .badge")).to_have_count(0)          # nothing is set
    tab.get_by_role("button", name="Set a range").click()
    start, end = tab.get_by_label("Range from"), tab.get_by_label("Range to")
    start.fill("12 s")
    start.press("Enter")
    expect(start).to_have_value("12")
    expect(tab).to_contain_text("The range's start must be below its end")
    expect(tab.locator(".tab-run .primary")).to_be_disabled()
    end.fill("14 s")
    end.press("Enter")
    expect(tab.locator(".tab-run .primary")).to_be_enabled()


# ---- plan 37: no error without a reason (F-3305, F-3306, F-3313) ------------------------------------------


def test_a_fitted_number_a_plot_cant_draw_is_grey_and_shown_as_curves(fit):
    """It was offered in the heat map: "This plot can't be shown", until the plot type was changed."""
    page, tab = fit("peaks")
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    results = page.get_by_role("group", name="Value").locator(".result-set")
    results.locator("summary").click(timeout=CALL_MS)
    centre = results.locator(".value-row", has_text="centre")
    expect(centre.locator("input")).to_be_disabled()
    expect(centre.locator("label")).to_have_attribute("title", re.compile("has one axis \\(B\\); a heat map needs two"))
    with page.expect_response(lambda r: r.url.endswith("/api/explore/remembered") and r.request.method == "PUT"
                              and "/centre" in (r.request.post_data or "")):
        centre.get_by_role("button", name="as curves").click()
    expect(page.locator(".panel")).to_have_count(2)
    expect(page.locator(".explore-error")).to_have_count(0)
    # opened again: both panels are there
    page.reload()
    frames(page, lambda: row(page, "peaks.lbd").dblclick())
    expect(page.locator(".panel")).to_have_count(2)
    expect(page.locator(".toast")).to_have_count(0)


def test_a_refused_change_leaves_the_plot_and_its_controls_as_they_were(fit):
    page, _ = fit("peaks")
    page.route("**/spec", lambda r: r.fulfill(status=400, json={"detail": "this can't be drawn", "cause": "your action"}))
    kind = page.get_by_label("Plot type")
    kind.select_option(label="Curves")
    expect(page.locator(".toast.error")).to_contain_text("This can't be drawn. The plot stays as it was.")
    expect(kind).to_have_value("heatmap")
    expect(page.locator(".explore-error")).to_have_count(0)
    page.unroute("**/spec")
    kind.select_option(label="Curves")                                   # and nothing is stuck
    expect(page.get_by_label("One curve per")).to_have_value("B")


def test_save_and_copy_are_of_the_result_shown(fit):
    _, tab = fit("peak")
    tab.locator(".tab-run .primary").click()
    save = tab.get_by_role("button", name="Save in file…")
    expect(save).to_be_enabled(timeout=CALL_MS)
    tab.locator(".tab-form > summary").click()
    tab.get_by_label("Model").select_option(label="Line")
    expect(save).to_be_disabled()
    expect(save).to_have_attribute("title", re.compile("The settings changed since"))


# ---- plan 37: the parameters over the other axes, joined with their curves (F-3307 to F-3309) ---------------


@pytest.fixture
def four(fit, viewer):
    """A (2) × B (3) × C (4) × t, fitted along t: the centre says where a curve is."""
    a, b, c = np.arange(2.0), np.arange(3.0), np.arange(4.0)
    centre = 3.0 + a[:, None, None] * 1.5 + b[None, :, None] * 0.5 + c[None, None, :] * 0.1
    d = lbd.Dataset(title="Four")
    for name, data, unit in (("A", a, "V"), ("B", b, "T"), ("C", c, "K")):
        d.add_axis(name, data, unit=unit)
    d.add_axis("t", X, unit="s")
    d.add_value("v", 0.3 + 2.0 * np.exp(-0.5 * ((X - centre[..., None]) / 0.7) ** 2) + noise((2, 3, 4, 201), size=0.01),
                axes=["A", "B", "C", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "C", "values": ["v"]}
    d.save(viewer.data / "four.lbd")
    page, tab = fit("four")
    expect(tab.locator(".tab-direction")).to_contain_text("One fit per A, B, C: 2 × 3 × 4 = 24")
    tab.get_by_role("button", name="All 24 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(every(tab)).to_contain_text("24 found", timeout=CALL_MS)
    return page, tab, centre


def test_a_point_of_the_parameters_shows_its_curve_and_a_curve_marks_its_point(four):
    page, tab, centre = four
    tab.get_by_role("button", name="With parameters").click()
    panels = page.locator(".panel")
    expect(panels).to_have_count(2)
    expect(panels.nth(0)).to_have_class(re.compile("active"))            # still about the curves
    where, beside = tab.locator(".tab-where"), panels.nth(1)
    expect(beside.locator(".panel-title")).to_contain_text("centre")
    page.wait_for_timeout(800)
    # a point of the map of centres: its curve, by the sliders and the curve's own axis, and the tab's numbers
    plot = beside.locator(".explore-overlay")
    box = plot.bounding_box()
    plot.click(position={"x": box["width"] * 0.45, "y": box["height"] * 0.3})
    expect(beside).to_have_class(re.compile("active"))
    expect(where).not_to_contain_text("B = 0 T")
    text = where.inner_text()
    at = {n: float(re.search(rf"{n} = ([\d.]+)", text)[1]) for n in "ABC"}
    i = tuple(int(at[n]) for n in "ABC")
    assert i != (0, 0, 0)
    expect(numbers(tab, "centre")).to_contain_text(f"{centre[i]:.1f}"[:3])
    assert abs(value(tab, "centre") - centre[i]) < 0.02
    # the other way: another curve, by the tab's small plot, marks its point
    panels.nth(0).locator(".panel-title").click()
    expect(panels.nth(0)).to_have_class(re.compile("active"))
    tab.get_by_label("Over", exact=True).select_option("A")
    tab.get_by_role("slider").press("ArrowRight" if i[0] == 0 else "ArrowLeft")
    other = (1 - i[0], *i[1:])
    expect(where).to_contain_text(f"A = {other[0]} V")
    panels.nth(1).locator(".panel-title").click()
    page.get_by_role("tab", name="Cursors", exact=True).click()
    read = page.get_by_role("tabpanel", name="Cursors").get_by_text(re.compile(r"^[\d.]+ s$")).first
    expect(read).to_be_visible()
    assert abs(float(read.inner_text().split()[0]) - centre[other]) < 0.02


def test_the_number_shown_beside_is_changed_in_its_panel_and_taken_away(four):
    page, tab, _ = four
    tab.get_by_role("button", name="With parameters").click()
    panels = page.locator(".panel")
    expect(panels).to_have_count(2)
    tab.get_by_label("Number shown over the curves").select_option(label="sigma")
    expect(panels.nth(1).locator(".panel-title")).to_contain_text("sigma")
    expect(panels).to_have_count(2)                                      # the same panel, not another
    tab.get_by_role("button", name="Curve and fit").click()
    expect(panels).to_have_count(1)


def test_a_panel_of_parameters_alone_offers_its_curves(four):
    page, tab, _ = four
    tab.get_by_role("button", name="With parameters").click()
    panels = page.locator(".panel")
    expect(panels).to_have_count(2)
    panels.nth(0).get_by_role("button", name=re.compile("Remove|Close")).first.click()
    expect(panels).to_have_count(1)
    expect(tab).to_contain_text("This plot shows a result of the fit of v along t")
    tab.get_by_role("button", name="Show its curves").click()
    expect(panels).to_have_count(2)
    expect(tab.get_by_label("Fit along")).to_have_value("t")


# ---- plan 38: one curve or all of them, and fits that are seen ---------------------------------------------


def test_all_curves_names_no_single_one(fit):
    """"x = −5 mm" and one curve's numbers stayed there with every curve chosen."""
    page, tab = fit("peaks")
    tab.get_by_role("button", name="All 4 curves").click()
    expect(tab.locator(".tab-where")).to_have_count(0)                   # … also before any fit
    expect(tab.locator(".tab-start")).to_contain_text("Press Fit for the results of all")
    expect(numbers(tab, "centre").locator("td.num")).to_have_text("")
    tab.get_by_role("button", name="Hold offset at this value").click()  # nothing to hold it at: asked for
    held = tab.get_by_label("offset: held at")
    expect(held).to_have_value("")
    held.fill("0.3 V")
    held.press("Enter")
    expect(numbers(tab, "offset").locator("td.num")).to_contain_text("held")
    tab.get_by_role("button", name="Let offset change").click()
    tab.locator(".tab-run .primary").click()
    expect(every(tab)).to_contain_text("All 4 curves: 3 found, 1 to check", timeout=CALL_MS)
    expect(tab.locator(".tab-where")).to_have_count(0)
    low, high = (float(n) for n in re.findall(r"[\d.]+", numbers(tab, "centre").locator("td.num").inner_text()))
    assert abs(low - 3) < 0.02 and abs(high - 6) < 0.02                  # of the three found, not the one of noise
    expect(tab.locator(".tab-chart .here")).to_have_count(0)
    # a place on the map chooses its row: the tab is about that curve, and nothing is fitted
    plot = page.locator(".explore-overlay").first
    box = plot.bounding_box()
    plot.click(position={"x": box["width"] * 0.4, "y": box["height"] * 0.2})
    expect(tab.locator(".tab-where")).to_have_text("B = 3 T")
    assert abs(value(tab, "centre") - 6) < 0.02
    expect(tab.locator(".tab-chart .here")).to_have_count(1)
    expect(every(tab)).to_contain_text("3 found, 1 to check")            # (still there, below)
    tab.get_by_role("button", name="All 4 curves").click()               # and back, with the cursor where it is
    expect(tab.locator(".tab-where")).to_have_count(0)
    expect(tab.locator(".tab-run .primary")).to_have_text("Fit all 4 curves")


ROWS = """c => { const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, rows = [];
  for (let y = 0; y < c.height; y++) { let n = 0; for (let x = 0; x < c.width; x++) { const i = 4 * (y * c.width + x);
    if (d[i + 3] > 150 && Math.abs(d[i] - 217) < 12 && Math.abs(d[i + 1] - 72) < 12 && d[i + 2] < 40) n++; } rows.push(n); } return rows; }"""


def lines_drawn(page):
    """How thick (in rows of the screen's pixels) each flat line in the fit's full colour is."""
    out, thick = [], 0
    for n in [*page.locator(".explore-overlay").first.evaluate(ROWS), 0]:
        if n > 100:
            thick += 1
        elif thick:
            out.append(thick)
            thick = 0
    return out


def white(page):
    """How many pixels of the fits' drawing are white: the edge of the one curve the tab is about."""
    return page.locator(".explore-overlay").first.evaluate("""c => { const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
      let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 150 && d[i] > 230 && d[i + 1] > 230 && d[i + 2] > 230) n++; return n; }""")


def test_the_fit_of_every_curve_is_seen_however_many(fit, viewer):
    """Above 12 curves each was a line at 30 % strength, lying on its data: its colour couldn't be seen."""
    d = lbd.Dataset(title="Steps")
    d.add_axis("B", np.arange(20.0), unit="T")
    d.add_axis("t", X, unit="s")
    d.add_value("v", np.arange(20.0)[:, None] + noise((20, 201), size=1e-3), axes=["B", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "B"}
    d.save(viewer.data / "steps.lbd")
    page, tab = fit("steps")
    tab.get_by_label("Model").select_option(label="Line")
    tab.get_by_role("button", name="All 20 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(every(tab)).to_contain_text("All 20 curves", timeout=CALL_MS)
    page.wait_for_timeout(500)
    drawn = lines_drawn(page)
    assert len(drawn) == 20 and max(drawn) - min(drawn) <= 1             # all alike
    assert white(page) == 0                                              # none with an edge, as one curve's has
    tab.get_by_role("button", name="This curve", exact=True).click()
    page.wait_for_timeout(300)
    assert len(lines_drawn(page)) == 20
    assert white(page) > 300                                                   # only the curve the tab is about has an edge


def test_what_isnt_saved_says_so_and_is_saved_from_there(fit, viewer):
    page, tab = fit("peaks")
    run = tab.locator(".tab-run .primary")
    tab.get_by_role("button", name="All 4 curves").click()
    run.click()
    expect(every(tab)).to_contain_text("All 4 curves", timeout=CALL_MS)
    tab.get_by_label("Fit along").select_option("B")
    tab.get_by_role("button", name="All 201 curves", exact=True).click()
    tab.locator(".tab-form > summary").click()
    tab.get_by_label("Model").select_option(label="Line")
    run.click()
    expect(every(tab)).to_contain_text("All 201 curves", timeout=CALL_MS)
    sets = page.get_by_role("group", name="Value").locator(".result-set > summary")
    expect(sets).to_have_count(2)
    expect(sets.locator(".badge")).to_have_text(["not saved", "not saved"])
    tab.get_by_role("region", name="Every curve").get_by_role("button", name="Save in file…").click()
    ask = page.get_by_role("dialog", name="Save “Fit of v along B: Line” in peaks.lbd?")
    expect(ask).to_contain_text("Not saved yet: “Fit of v along t: Gaussian”")
    ask.get_by_role("button", name="Save", exact=True).click()
    expect(sets.locator(".badge")).to_have_count(1)
    expect(sets.filter(has_text="along t")).to_contain_text("not saved")
    also = tab.locator(".tab-elsewhere")
    expect(also).to_contain_text("along t (not saved)")
    also.get_by_role("button", name=re.compile("^Save the fit along t")).click()
    ask = page.get_by_role("dialog", name="Save “Fit of v along t: Gaussian” in peaks.lbd?")
    expect(ask).not_to_contain_text("Not saved yet")
    ask.get_by_role("button", name="Save", exact=True).click()
    expect(also).to_contain_text("along t (saved)")
    expect(sets.locator(".badge")).to_have_count(0)
    expect(tab.get_by_label("Fit along")).to_have_value("B")             # the plot wasn't turned
    assert {"v_along_t", "v_along_B"} <= set(lbd.plugin_data(viewer.data / "peaks.lbd", "lbd-fit"))


def test_the_dots_on_a_map_are_explained_while_they_are_there(fit):
    page, tab = fit("peaks")
    note = page.locator(".results-dots")
    expect(note).to_have_count(0)                                        # before a fit there are none
    tab.get_by_role("button", name="This curve", exact=True).click()
    tab.locator(".tab-run .primary").click()
    expect(tab.locator(".tab-verdict.found")).to_be_visible(timeout=CALL_MS)
    expect(note).to_have_count(0)                                        # nor after one curve's
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(note).to_have_text(re.compile(r"^\s*centre of each row \(fit\)\s*to check$"), timeout=CALL_MS)
    show = page.get_by_label("Show fit")
    show.uncheck()
    expect(note).to_have_count(0)
    show.check()
    expect(note).to_have_count(1)
    page.get_by_role("button", name=re.compile("Rows in the map")).click()
    page.get_by_role("checkbox", name="B 2", exact=True).uncheck()       # the noise, the only one to check
    expect(note).to_have_text(re.compile(r"^\s*centre of each row \(fit\)$"))
    page.get_by_label("Plot type").select_option(label="Curves")
    expect(note).to_have_count(0)                                        # curves have lines, no dots


def drawn_with_data(page, change):
    """Whether the picture that comes after `change` has the data in it."""
    return frames(page, change)["data"]


def test_the_fits_are_looked_at_without_the_data(fit):
    page, tab = fit("peaks")
    data, shown = page.get_by_label("Show data"), page.get_by_label("Show fit")
    expect(data).to_be_checked()
    expect(data).to_be_disabled()                                        # only where it would start is drawn
    expect(page.locator("label", has=data)).to_have_attribute("title", re.compile("only where the fit would start"))
    tab.get_by_role("button", name="All 4 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(data).to_be_enabled(timeout=CALL_MS)
    page.wait_for_timeout(500)
    assert drawn_with_data(page, data.uncheck) is False                  # a map: its dots alone
    expect(page.locator(".results-dots")).to_be_visible()
    # the fits gone, the data is there again: a plot is never empty because of this box
    assert drawn_with_data(page, shown.uncheck) is True
    expect(data).to_be_disabled()
    expect(data).to_be_checked()
    expect(page.locator("label", has=data)).to_have_attribute("title", re.compile("Show fit is off"))
    assert drawn_with_data(page, shown.check) is False
    # as curves, and a cursor still reads the data
    page.get_by_label("Plot type").select_option(label="Curves")
    expect(data).to_be_enabled()
    expect(data).not_to_be_checked()
    page.wait_for_timeout(800)
    plot = page.locator(".explore-overlay").first
    box = plot.bounding_box()
    plot.click(position={"x": box["width"] * 0.4, "y": box["height"] * 0.5})
    expect(page.locator(".explore-readout")).to_contain_text("of the data (hidden)")
    # another model: what is drawn is only where it starts, so the data is back until it is fitted
    tab.locator(".tab-form > summary").click()
    tab.get_by_label("Model").select_option(label="Line")
    expect(data).to_be_disabled(timeout=CALL_MS)
    expect(page.locator(".explore-readout")).not_to_contain_text("hidden")
    page.get_by_label("Model").select_option(label="Gaussian")
    expect(data).to_be_enabled(timeout=CALL_MS)
    assert drawn_with_data(page, data.check) is True


def test_a_curve_without_a_fit_is_counted_while_the_data_is_hidden(fit, viewer):
    d = lbd.Dataset(title="Holes")
    d.add_axis("B", np.arange(3.0), unit="T")
    d.add_axis("t", X, unit="s")
    v = np.stack([peak(c) for c in (3.0, 4.0, 5.0)]) + noise((3, 201))
    v[0, 4:] = np.nan
    d.add_value("v", v, axes=["B", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "B"}
    d.save(viewer.data / "holes3.lbd")
    page, tab = fit("holes3")
    tab.get_by_role("button", name="All 3 curves").click()
    tab.locator(".tab-run .primary").click()
    expect(page.get_by_label("Show data")).to_be_enabled(timeout=CALL_MS)
    expect(page.get_by_text("1 curve has no fit")).to_have_count(0)
    page.get_by_label("Show data").uncheck()
    expect(page.get_by_text("1 curve has no fit")).to_be_visible()


def test_only_the_panel_with_fits_loses_its_data(four):
    page, tab, _ = four
    tab.get_by_role("button", name="With parameters").click()
    expect(page.locator(".panel")).to_have_count(2)
    page.wait_for_timeout(2500)                                          # (the new panel's last picture has come)
    seen = []
    page.on("response", lambda r: seen.append((r.url, json.loads(r.headers["x-lbd-frame"])["data"], r.request.post_data)) if r.url.endswith("/render") and r.status == 200 else None)
    page.get_by_label("Show data").uncheck()
    page.wait_for_timeout(1000)
    assert [data for _, data, _ in seen] == [False]                      # one picture: the curves'


def test_a_plugin_that_doesnt_ask_for_it_has_no_show_data(fit, viewer, tmp_path):
    other = tmp_path / "lbd-fit"
    shutil.copytree(FIT, other, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", ".venv"))
    manifest = next(other.rglob("lbd-plugin.toml"))
    text = manifest.read_text(encoding="utf-8")
    assert text.count("hide_data = true") == 2
    manifest.write_text(re.sub(r"(?m)^hide_data = true.*$", "", text), encoding="utf-8")
    viewer.state.plugins.use_options(dev_folders=[other])
    page, _ = fit("peak")
    expect(page.get_by_label("Show fit")).to_be_visible()
    expect(page.get_by_label("Show data")).to_have_count(0)
