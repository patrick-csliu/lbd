"""The view of plan 28a (`lbd_view: 2`): its groups, the leave-out rule by paths, the order LBD
applies a view in (§5), and the unit prefix on the tick labels with the file's numbers drawn (D1)."""

import json
from pathlib import Path

import numpy as np
import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import lbd  # noqa: E402
import lbd.plot as lp  # noqa: E402
from lbd.plot import render, ticks, view  # noqa: E402
from lbd.plot.render import RenderError  # noqa: E402


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def text(axis, numbers):
    """The tick labels `axis` writes for these file's numbers, as plain text."""
    out = axis.get_major_formatter().format_ticks(list(numbers))
    return [t.replace("$\\mathdefault{", "").replace("}$", "").replace("−", "-") for t in out]


def a_map(unit="V", scale=1e-3):
    d = lbd.Dataset("map")
    d.add_axis("flux", np.linspace(-1, 1, 11), label="Flux")
    d.add_axis("freq", np.linspace(6.99e9, 7.01e9, 21), unit="Hz", label="Frequency")
    d.add_value("amp", scale * np.linspace(1, 9, 231).reshape(11, 21), axes=["flux", "freq"], unit=unit, label="Signal")
    return d


def a_curve():
    d = lbd.Dataset("curve")
    d.add_axis("freq", np.linspace(6.99e9, 7.01e9, 41), unit="Hz", label="Frequency")
    d.add_value("v", -1e-3 * np.linspace(1, 3, 41), axes="freq", unit="V", label="Signal")
    return d


# ---- the leave-out paths (view_paths.json, shared with the Figure page) ------------------------


def test_every_path_of_the_view_has_a_class():
    """Every key of the view, every allowed axes, right_axes and mappable property, and every view
    call's arguments: one of kind-free, plot-own or a plot type's own data choice."""
    lists = view.path_classes()
    assert set(lists) == {"kind_free", "plot_own", "one_complex_mode"}
    paths = list(view.DATA_KEYS) + list(view.GROUPS)
    paths += [f"axes.{p}" for p in view.axes_properties()] + [f"right_axes.{p}" for p in view.axes_properties(True)]
    paths += [f"mappable.{p}" for p in view.MAPPABLE_KEYS] + [f"kwargs.{c}.x" for c in view.VIEW_CALLS]
    for p in paths:
        assert view.path_class(p) in ("kind_free", "plot_own", "kind_own"), p
    for p in lists["kind_free"] + lists["plot_own"] + lists["one_complex_mode"]:
        group = p.split(".")[0]
        assert group in view.VIEW_KEYS, p                                # no path for a key the view hasn't


def test_the_classes_the_plan_names():
    c = view.path_class
    assert c("axes.title") == c("axes.xscale") == c("axes.facecolor") == c("lbd") == c("values") == "kind_free"
    assert c("axes.xlim") == c("axes.xlabel") == c("axes.aspect") == c("axes.adjustable") == "plot_own"
    assert c("right_axes.yscale") == c("mappable.clim") == c("kwargs.colorbar.ticks") == c("calls") == "plot_own"
    assert c("x") == c("series") == c("index") == "kind_own"
    assert view.made_for_one_complex_mode("kwargs.colorbar.ticks") and view.made_for_one_complex_mode("mappable.norm")
    assert not view.made_for_one_complex_mode("axes.xlim")


def test_the_json_file_is_plain_json():
    data = json.loads(Path(view.__file__).with_name("view_paths.json").read_text(encoding="utf-8"))
    assert isinstance(data["about"], str)


def test_another_plot_type_keeps_the_kind_free_paths_only():
    d = a_map()
    d.plot = {"kind": "heatmap", "x": "freq", "axes": {"title": "T", "xlim": [7e9, 7.005e9], "facecolor": "#eeeeee"},
              "mappable": {"clim": [0, 0.005], "cmap": "magma"}, "kwargs": {"colorbar": {"extend": "min"}}}
    r = render.resolve_spec(d, {"kind": "curve", "values": ["amp"]})
    assert r["axes"] == {"title": "T", "facecolor": "#eeeeee"} and r["mappable"] == {"cmap": "magma"}
    assert "kwargs" not in r


# ---- the groups ---------------------------------------------------------------------------------


def test_a_group_given_goes_over_the_saved_one_property_by_property():
    d = a_curve()
    d.plot = {"kind": "curve", "axes": {"title": "Saved", "xlim": [6.995e9, 7.005e9]}}
    r = render.resolve_spec(d, {"axes": {"title": "Mine"}})
    assert r["axes"] == {"title": "Mine", "xlim": [6.995e9, 7.005e9]}


def test_the_views_colour_bar_arguments_go_over_the_styles():
    fig = lp.plot(a_map(), "heatmap", "amp", x="freq", y="flux",
                  kwargs={"colorbar": {"extend": "min", "label": "Typed"}})
    cb = fig.axes[1]._colorbar
    assert cb.extend == "min" and cb.ax.get_ylabel() == "Typed"          # a typed label: whole (D2)


def test_mappable_sets_the_colours_from_the_data():
    fig = lp.plot(a_map(), "heatmap", "amp", x="freq", y="flux",
                  mappable={"clim": [0.002, 0.008], "norm": "log", "cmap": "magma", "alpha": 0.5})
    mesh = fig.axes[0].collections[0]
    assert (mesh.norm.vmin, mesh.norm.vmax) == (0.002, 0.008) and isinstance(mesh.norm, matplotlib.colors.LogNorm)
    assert mesh.cmap.name == "magma" and mesh.get_alpha() == 0.5
    with pytest.raises(RenderError, match="a log norm shows only numbers above 0"):
        lp.plot(a_map(), "heatmap", "amp", mappable={"clim": [0, 1], "norm": "log"})


# ---- the order (§5) and the unit prefix (D1) ------------------------------------------------------


def test_curves_draw_the_files_numbers_and_show_the_prefix():
    ax = lp.plot(a_curve(), "curve", "v").axes[0]
    assert ax.lines[0].get_xdata()[0] == 6.99e9 and ax.lines[0].get_ydata()[0] == pytest.approx(-1e-3)
    assert ax.get_xlabel() == "Frequency (GHz)" and ax.get_ylabel() == "Signal (mV)"
    assert text(ax.xaxis, [6.99e9, 7e9, 7.01e9]) == ["6.99", "7.00", "7.01"]
    assert text(ax.yaxis, [-3e-3, -2e-3, -1e-3]) == ["-3", "-2", "-1"]


def test_a_map_and_its_colour_bar_show_their_prefixes():
    fig = lp.plot(a_map(), "heatmap", "amp", x="freq", y="flux")
    ax, bar = fig.axes[0], fig.axes[1]._colorbar
    assert ax.collections[0].get_array().max() == pytest.approx(9e-3)     # the file's numbers
    assert bar.ax.get_ylabel() == "Signal (mV)" and text(bar.long_axis, [0.002, 0.004]) == ["2", "4"]


def test_a_log_colour_bar_shows_its_prefix():
    fig = lp.plot(a_map(scale=1e-6), "heatmap", "amp", mappable={"norm": "log", "clim": [1e-6, 1e-4]})
    bar = fig.axes[1]._colorbar
    assert isinstance(bar.long_axis.get_major_formatter(), ticks.LogLabels)
    assert bar.long_axis.get_major_formatter().factor == 1e6 and bar.ax.get_ylabel() == "Signal (µV)"


def test_a_fixed_prefix_shows_the_offset_text_as_matplotlib_does():
    """S1 of the review: the prefix formatter is matplotlib's own class, so the ×10ⁿ offset stays."""
    d = lbd.Dataset()
    d.add_axis("f", np.linspace(1e12, 3e12, 5), unit="Hz", label="Frequency")
    d.add_value("v", np.ones(5), axes="f")
    fig = lp.plot(d, "curve", "v", style={"quantities": {"f": {"prefix": "M"}}})
    fig.canvas.draw()
    ax = fig.axes[0]
    assert ax.get_xlabel() == "Frequency (MHz)" and ax.xaxis.get_offset_text().get_text() != ""


def test_a_scale_set_again_puts_matplotlibs_formatter_back_and_use_prefixes_mends_it():
    """§5 / the spike: Explore sets scales on a live figure; after each, LBD's ticks and then the
    prefix formatters go on again."""
    ax = lp.plot(a_curve(), "curve", "v").axes[0]
    ax.set_xscale("linear")
    assert type(ax.xaxis.get_major_formatter()) is matplotlib.ticker.ScalarFormatter
    ticks.use_lbd_ticks([ax])
    ticks.use_prefixes([ax])
    assert text(ax.xaxis, [6.99e9, 7e9, 7.01e9]) == ["6.99", "7.00", "7.01"]


def test_typed_tick_labels_give_the_axis_its_stored_unit():
    """The settings give the formatter (axes.xticklabels): no prefix, so the label shows Hz."""
    ax = lp.plot(a_curve(), "curve", "v", axes={"xticks": [6.995e9, 7e9], "xticklabels": ["a", "f0"]}).axes[0]
    assert ax.get_xlabel() == "Frequency (Hz)" and [t.get_text() for t in ax.get_xticklabels()] == ["a", "f0"]


def test_lines_come_before_the_right_axis_colour_match():
    """S3 of the review: the right axis takes the colour a lines record gives its curve."""
    d = lbd.Dataset()
    d.add_axis("t", np.linspace(0, 1, 5), unit="s")
    d.add_value("V", np.ones(5), axes="t", unit="V")
    d.add_value("I", np.ones(5) * 1e-3, axes="t", unit="A")
    ax = lp.plot(d, "curve", ["V", "I"], lines=[{"value": "I", "color": "#D55E00"}]).axes[0]
    right = lp.right_axis(ax)
    assert right.yaxis.label.get_color() == "#D55E00"


def test_the_shown_answer_gives_the_prefix_factor():
    _, resolved = render.render_dataset(a_curve(), {"kind": "curve"}, lp.Style(), fmt="svg")
    assert resolved["shown"]["x"] == {"factor": 1e-9, "unit": "GHz", "fixed": None}
    assert resolved["shown"]["y"]["factor"] == 1e3


@pytest.mark.parametrize("group, value", [
    ("calls", [{"method": "axvline", "args": [0.5], "kwargs": {"url": "http://x"}}]),
    ("calls", [{"method": "text", "args": [0, 0, "t"], "kwargs": {"gid": "g"}}]),
    ("kwargs", {"colorbar": {"url": "http://x"}}),
])
def test_an_object_argument_in_a_view_is_said_to_be_the_views(group, value):
    """28a recheck R-10: a view's call or kwargs with url/gid is refused as a view's, not a style's."""
    with pytest.raises(RenderError, match="so a view can't hold it") as e:
        (view.check_calls if group == "calls" else view.check_kwargs)(value)
    assert "style" not in str(e.value)


def test_an_object_argument_in_a_style_is_said_to_be_the_styles():
    from lbd.plot.style import StyleError, from_dict

    with pytest.raises(StyleError, match=r"kwargs\.scatter\.url: .*so a style can't hold it"):
        from_dict({"kwargs": {"scatter": {"url": "http://x"}}})
