"""When is a saved figure "this plot"? (plan 26, decision 1 b; by the paths of view_paths.json, plan
28a §4): only another plot type or another horizontal axis is another plot. Adding or removing
values keeps the saved title, labels and calls (values are compared as a set); a choice set back
gives the saved view again (F-1404); another horizontal axis (F-1403) or complex mode (F-1402)
leaves out what was made for the old one, with a note; a type's own choices come back with the
type (F-1412)."""

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section, toast
from test_annotations_section_e2e import click_at
from test_histogram_e2e import rendered

BAND = {"method": "axvspan", "args": [1.2e9, 1.4e9], "kwargs": {"label": "pass band", "alpha": 0.15}}
LINE = {"method": "axhline", "args": [-3], "kwargs": {"label": "−3 dB"}}


def two_filters(viewer):
    """Like the user's file: two curves, a title, a vertical label, a band and a line."""
    d = lbd.Dataset("filters")
    f = np.linspace(1e9, 2e9, 50)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_axis("n", np.arange(3.0), label="Repeat")
    d.add_value("max", np.tile(-3 * ((f - 1.5e9) / 5e8) ** 2, (3, 1)), axes=["n", "f"], unit="dB", label="max 3dB")
    d.add_value("flat", np.tile(np.sin(f / 1e8), (3, 1)), axes=["n", "f"], unit="dB", label="flat ±1.0 dB")
    d.plot = {"kind": "curve", "values": ["max", "flat"], "x": "f", "axes": {"title": "Filters", "ylabel": "Gain"},
              "calls": [BAND, LINE], "lbd": {"bars": {"layout": "stacked"}}}
    path = viewer.data / "filters.lbd"
    d.save(path)
    return path


def open_it(viewer, new_page, make=two_filters, name="filters.lbd"):
    path = make(viewer)
    page = new_page("Figure")
    first = rendered(page, lambda: row(page, name).dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])"), path, first


def view_line(fig):
    return fig.get_by_role("group", name="View")


def notes(fig):
    return fig.get_by_role("list", name="Notes about this plot")


def tick(page, fig, label):
    return rendered(page, lambda: section(fig, "Data").get_by_role("checkbox", name=label).click())


def test_other_values_keep_the_title_label_and_calls(viewer, new_page):
    page, fig, path, first = open_it(viewer, new_page)
    answer = tick(page, fig, "max 3dB")                                   # untick one value
    assert answer["spec"]["values"] == ["flat"]
    assert answer["spec"]["axes"] == {"title": "Filters", "ylabel": "Gain"}
    assert answer["spec"]["calls"] == [BAND, LINE]
    expect(notes(fig)).to_have_count(0)
    # tick it back (now after the other one): the saved view again
    answer = tick(page, fig, "max 3dB")
    assert sorted(answer["spec"]["values"]) == ["flat", "max"] and answer["spec"]["calls"] == [BAND, LINE]
    expect(view_line(fig)).to_contain_text("View: saved in the file")
    expect(view_line(fig)).not_to_contain_text("changed")
    # F-1405: saving other values asks nothing and keeps the saved settings
    tick(page, fig, "flat ±1.0 dB")
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    saved = lbd.load(path).plot
    assert saved["values"] == ["max"] and saved["axes"]["title"] == "Filters" and saved["calls"] == [BAND, LINE]


def test_a_call_added_with_a_value_unticked_joins_the_saved_ones(viewer, new_page):
    """F-1407: the sequence ends with three calls."""
    page, fig, _, _ = open_it(viewer, new_page)
    answer = tick(page, fig, "max 3dB")
    ann = section(fig, "Annotations")
    ann.get_by_role("button", name="─ line", exact=True).click()
    answer = rendered(page, lambda: click_at(page, fig, answer, 1.5e9, 0))
    assert len(answer["spec"]["calls"]) == 3
    answer = tick(page, fig, "max 3dB")
    assert answer["spec"]["calls"][:2] == [BAND, LINE] and len(answer["spec"]["calls"]) == 3


def test_another_plot_type_leaves_them_out_with_a_note_and_keeps_the_title(viewer, new_page):
    page, fig, _, _ = open_it(viewer, new_page)
    answer = rendered(page, lambda: fig.get_by_label("Plot type").select_option("scatter"))
    assert answer["spec"]["kind"] == "scatter" and answer["spec"]["axes"] == {"title": "Filters"}
    assert "calls" not in answer["spec"]
    expect(notes(fig)).to_contain_text("The saved vertical label, annotations are for another plot")
    answer = rendered(page, lambda: fig.get_by_label("Plot type").select_option("curve"))
    assert answer["spec"]["calls"] == [BAND, LINE] and answer["spec"]["lbd"]["bars"] == {"layout": "stacked"}   # F-1412
    expect(view_line(fig)).not_to_contain_text("changed")


def test_log_x_on_and_off_is_the_saved_view(viewer, new_page):
    """F-1404: off is the same as the saved view's missing scale."""
    page, fig, _, _ = open_it(viewer, new_page)
    log_x = section(fig, "Data").get_by_role("checkbox", name="Log x")
    answer = rendered(page, lambda: log_x.click())
    assert answer["spec"]["axes"]["xscale"] == "log"
    expect(view_line(fig)).to_contain_text("changed")
    rendered(page, lambda: log_x.click())
    expect(view_line(fig)).not_to_contain_text("changed")


def flux_map(viewer):
    """A heat map over flux × frequency, complex, with limits made for its axes and dB."""
    d = lbd.Dataset("map")
    flux = np.linspace(-0.5, 0.5, 21)
    f = np.linspace(4e9, 6e9, 31)
    d.add_axis("flux", flux, unit="", label="Flux")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", np.exp(1j * np.add.outer(flux, f / 1e9)) * 0.5, axes=["flux", "freq"], label="S21")
    d.plot = {"kind": "heatmap", "values": ["S21"], "x": "flux", "y": "freq", "complex": "db",
              "axes": {"xlim": [-0.4, 0.4], "xlabel": "Flux (Φ0)"}, "mappable": {"clim": [-20, 0]}}
    d.save(viewer.data / "map.lbd")
    return viewer.data / "map.lbd"


def test_another_horizontal_axis_leaves_out_its_limits_and_label(viewer, new_page):
    """F-1403: back on the saved axis they are used again."""
    page, fig, _, first = open_it(viewer, new_page, flux_map, "map.lbd")
    assert first["spec"]["axes"]["xlim"] == [-0.4, 0.4]
    horizontal = section(fig, "Data").get_by_label("Horizontal axis")
    answer = rendered(page, lambda: horizontal.select_option("freq"))
    assert answer["spec"]["x"] == "freq" and "axes" not in answer["spec"] and "mappable" not in answer["spec"]
    expect(notes(fig)).to_contain_text("The saved horizontal limits, horizontal label, colour limits are for another plot")
    answer = rendered(page, lambda: horizontal.select_option("flux"))
    assert answer["spec"]["axes"] == {"xlim": [-0.4, 0.4], "xlabel": "Flux (Φ0)"} and answer["spec"]["y"] == "freq"
    assert answer["spec"]["mappable"] == {"clim": [-20, 0]}
    expect(notes(fig)).to_have_count(0)
    expect(view_line(fig)).not_to_contain_text("changed")


def test_another_complex_mode_leaves_out_the_colour_limits(viewer, new_page):
    """F-1402: as lp.plot does; back in dB they are used again."""
    page, fig, _, _ = open_it(viewer, new_page, flux_map, "map.lbd")
    mode = section(fig, "Data").get_by_label("Complex values")
    answer = rendered(page, lambda: mode.select_option("phase"))
    assert answer["spec"]["axes"]["xlim"] == [-0.4, 0.4] and "mappable" not in answer["spec"]
    expect(notes(fig)).to_contain_text("The saved colour limits are for Magnitude (dB)")
    answer = rendered(page, lambda: mode.select_option("db"))
    assert answer["spec"]["mappable"] == {"clim": [-20, 0]}
    expect(notes(fig)).to_have_count(0)
