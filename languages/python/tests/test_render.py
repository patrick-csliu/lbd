"""Plot spec resolution and drawing (lbd.plot.render): strict checks, warnings, every branch."""

import hashlib
import warnings

import matplotlib
import matplotlib.colors as mcolors
import numpy as np
import pytest

pytest.importorskip("matplotlib")

import lbd  # noqa: E402
import lbd.plot as lp  # noqa: E402
from lbd.plot import render as rnd  # noqa: E402
from lbd.plot.render import RenderError, RenderWarning, resolve_spec  # noqa: E402
from lbd.plot.style import Style, from_dict  # noqa: E402
from lbd.plot.units import UnitWarning  # noqa: E402


def sweep():
    f = np.linspace(4e9, 8e9, 21)
    p = np.arange(-40, 1, 10.0)
    d = lbd.Dataset(title="sweep")
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", np.exp(1j * np.outer(p, f) * 1e-10), axes=["power", "freq"])
    d.add_value("T", np.outer(np.ones(len(p)), f) * 1e-12, axes=["power", "freq"], unit="s")
    d.add_value("Q", 7.0)
    return d


def cube():
    d = lbd.Dataset()
    for n, k in (("a", 2), ("b", 3), ("c", 4)):
        d.add_axis(n, np.arange(k, dtype=float))
    d.add_value("T", np.arange(24.0).reshape(2, 3, 4), axes=["a", "b", "c"])
    return d


def quiet():
    w = warnings.catch_warnings()
    w.__enter__()
    warnings.simplefilter("error")
    return w


# ---- spec checks ----------------------------------------------------------------------------


@pytest.mark.parametrize("spec, match", [
    ({"knd": "curve"}, "unknown plot setting"),
    ({"kind": "pie"}, "unknown plot kind"),
    ({"values": ["S12"]}, "no value named 'S12'"),
    ({"values": [3]}, "value name"),
    ({"values": []}, "value name"),
    ({"complex": "dbm"}, "unknown complex mode"),
    ({"complex": "iq"}, "only exists for scatter"),
    ({"axes": {"xscale": "logarithmic"}}, r"axes.xscale: only 'linear' and 'log'"),
    ({"axes": {"xbound": [0, 1]}}, "one spelling for a setting: use axes.xlim"),
    ({"axes": {"transform": 1}}, "needs a Python object"),
    ({"axes": {"fc": "red"}}, "write it as 'facecolor'"),
    ({"axes": {"xlimit": [0, 1]}}, "no property 'xlimit'; did you mean 'xlim'"),
    ({"axes": {"xticklabels": ["a"]}}, "one text for each tick"),
    ({"axes": {"facecolor": "nocolour"}}, "axes.facecolor"),
    ({"right_axes": {"xlim": [0, 1]}}, "shares the plot's horizontal axis"),
    ({"mappable": {"array": [1]}}, "takes clim, norm, cmap, alpha"),
    ({"mappable": {"norm": "symlog"}}, "only 'linear' and 'log'"),
    ({"kwargs": {"legend": {"ncols": 2}}}, "the legend is the style's"),
    ({"kwargs": {"scatter": {"s": 2}}}, "the style's; a view's kwargs are"),
    ({"kwargs": {"set_box_aspect": {"zoom": 0}}}, "a number above 0"),
    ({"lbd": {"legend": {"show": "on"}}}, r"lbd.legend is the style's"),
    ({"lbd": {"bars": {"width": 0.5}}}, r"lbd.bars.width is the style's"),
    ({"lbd": {"pie": {}}}, "no plot type 'pie'"),
    ({"lbd_view": 1}, "a view of an older LBD"),
    ({"x_scale": "log"}, "unknown plot setting"),
    ({"x": "nope"}, "horizontal axis"),
    ({"kind": "heatmap", "y": "freq"}, "vertical axis"),
    ({"kind": "curve", "series": "nope"}, "series"),
    ({"index": {"nope": 1}}, "no axis named 'nope'"),
    ({"index": [1]}, "must be a dict"),
    ({"kind": "curve", "series": "none", "index": {"power": 99}}, "out of range"),
    ({"kind": "curve", "series": "none", "index": {"power": 1.5}}, "whole number"),
    ({"kind": "curve", "series": "none", "index": {"power": "2"}}, "whole number"),
    ({"kind": "curve", "series": "none", "index": {"power": True}}, "whole number"),
    ({"kind": "scalar"}, "kind='scalar' was removed"),
    ({"values": "Q", "kind": "curve"}, r"'Q' \(7\) is a single number; it can't be plotted"),
    ({"values": ["S21", "Q"]}, "single number"),
    ({"axes": {"title": 5}}, "axes.title: text"),
])
def test_invalid_specs_raise(spec, match):
    with pytest.raises(RenderError, match=match):
        resolve_spec(sweep(), spec)


def test_spec_must_be_a_dict():
    with pytest.raises(RenderError):
        resolve_spec(sweep(), [1])


def test_no_values():
    with pytest.raises(RenderError, match="no values"):
        resolve_spec(lbd.Dataset(), {})


def test_heatmap_needs_two_dimensions():
    d = lbd.Dataset()
    d.add_axis("t", [0.0, 1.0])
    d.add_value("v", [1.0, 2.0], axes="t")
    with pytest.raises(RenderError, match="a heat map needs two"):
        resolve_spec(d, {"kind": "heatmap"})


def test_auto_kinds():
    d = sweep()
    assert resolve_spec(d, {})["kind"] == "heatmap"
    assert resolve_spec(d, {"kind": "curve"})["values"] == ["S21"]      # never the single number Q


def test_negative_index_counts_from_the_end():
    r = resolve_spec(sweep(), {"kind": "curve", "series": "none", "index": {"power": -1}})
    assert r["index"] == {"power": 4}


def test_resolved_slices_describe_the_fixed_axes():
    r = resolve_spec(cube(), {"index": {"a": 1}})
    assert r["x"] == "c" and r["y"] == "b"
    assert r["slices"] == [{"axis": "a", "index": 1, "length": 2, "label": "a", "unit": "", "value": 1.0}]


# ---- warnings for settings that don't apply ----------------------------------------------------


@pytest.mark.parametrize("spec, match", [
    ({"kind": "curve", "color": "power"}, "not used by a curve"),
    ({"kind": "heatmap", "series": "power"}, "not used by a heatmap"),
    ({"kind": "heatmap", "values": ["S21", "T"]}, "one value"),
    ({"kind": "curve", "index": {"freq": 2}}, r"index for \['freq'\] is ignored"),
    ({"kind": "curve", "mappable": {"cmap": "magma"}}, "not used by a curve"),
    ({"kind": "scatter", "values": ["S21"], "complex": "iq", "x": "power"}, "I/Q plane"),
    ({"values": ["T"], "complex": "db"}, "has no effect"),
])
def test_unused_settings_warn(spec, match):
    with pytest.warns(RenderWarning, match=match):
        resolve_spec(sweep(), spec)


def test_unused_settings_can_be_ignored_silently():
    w = quiet()
    try:
        resolve_spec(sweep(), {"kind": "curve", "color": "power", "y": "x"}, warn_unused=False)
    finally:
        w.__exit__(None, None, None)


# ---- the saved view is lenient -------------------------------------------------------------------


def test_saved_view_with_missing_value_warns_and_falls_back():
    d = sweep()
    d.plot = {"values": ["gone"], "kind": "curve"}
    with pytest.warns(RenderWarning, match="saved view.*no value named 'gone'"):
        r = resolve_spec(d, {})
    assert r["values"] == ["S21"] and r["kind"] == "curve"


def test_saved_view_bad_index_warns():
    d = sweep()
    d.plot = {"kind": "curve", "series": "none", "index": {"power": 99, "nope": 1}}
    with pytest.warns(RenderWarning) as rec:
        r = resolve_spec(d, {})
    assert r["index"] == {"power": 0}
    assert any("out of range" in str(w.message) for w in rec)


def test_explicit_settings_win_over_saved_view():
    d = sweep()
    d.plot = {"kind": "curve", "complex": "phase"}
    assert resolve_spec(d, {"complex": "db"})["complex"] == "db"
    assert resolve_spec(d, {})["complex"] == "phase"


def test_choosing_the_saved_series_as_x_swaps_them_without_a_warning():
    """Found by the user: with a saved view of one curve per power, choosing power as the
    horizontal axis warned "'power' can't be used as series". The two simply swap."""
    d = sweep()
    d.plot = {"kind": "curve", "values": ["T"], "x": "freq", "series": "power"}
    w = quiet()                                      # any warning fails
    try:
        curve = resolve_spec(d, {"x": "power"})
        d.plot = {"kind": "heatmap", "values": ["T"], "x": "freq", "y": "power"}
        heat = resolve_spec(d, {"x": "power"})
    finally:
        w.__exit__(None, None, None)
    assert curve["x"] == "power" and curve["series"] == "freq"
    assert heat["x"] == "power" and heat["y"] == "freq"


def test_another_plot_kind_takes_only_the_kind_free_settings_of_the_saved_view():
    """Found while watching a session: a saved scatter view (Q against I) made every switch to
    Curves warn "saved view: 'I' can't be used as horizontal axis". The view isn't wrong; it
    was made for a scatter plot."""
    d = lbd.Dataset()
    d.add_axis("prep", [0.0, 1.0])
    d.add_axis("shot", np.arange(50.0))
    for name in ("I", "Q"):
        d.add_value(name, np.ones((2, 50)), axes=["prep", "shot"], unit="V")
    d.plot = {"kind": "scatter", "values": ["Q"], "x": "I", "color": "prep", "complex": "abs",
              "axes": {"yscale": "log", "title": "Readout", "xlabel": "I (V)", "xlim": [0, 1]}, "index": {"shot": 3}}
    w = quiet()
    try:
        curve = resolve_spec(d, {"kind": "curve"})
        heat = resolve_spec(d, {"kind": "heatmap"})
    finally:
        w.__exit__(None, None, None)
    # kept: values, scales, title; dropped: x, colour, slice, axis label (they belong to the scatter)
    assert curve["values"] == ["Q"] and curve["axes"] == {"yscale": "log", "title": "Readout"}
    assert curve["x"] == "shot" and curve["series"] == "prep"
    assert heat["x"] == "shot" and heat["y"] == "prep"
    # the same kind still uses the whole saved view
    assert resolve_spec(d, {"kind": "scatter"})["x"] == "I"


def test_other_values_keep_the_saved_labels_and_marks_another_horizontal_axis_leaves_them_out():
    """Plan 26, decision 1 b (the same rule as the Figure page): values are the same plot, compared
    as a set; another horizontal axis is another plot, so what was made for the old one is left
    out (F-1403). Another plot type keeps the saved options (F-1412)."""
    d = sweep()
    d.plot = {"kind": "curve", "values": ["T"], "x": "freq", "series": "power",
              "axes": {"title": "Saved", "ylabel": "Mine", "xlim": [1, 2], "xticks": [1.5], "facecolor": "#eeeeee"},
              "calls": [{"method": "axvline", "args": [1.5]}], "lbd": {"matrix": {"numbers": True}}}
    w = quiet()
    try:
        same = resolve_spec(d, {"values": ["T"]})
        other_x = resolve_spec(d, {"x": "power"})
        auto_x = dict(d.plot)
        del auto_x["x"]
        d.plot = auto_x                                   # no x saved: the one it draws by itself
        other_auto = resolve_spec(d, {"x": "power"})
        same_auto = resolve_spec(d, {"x": resolve_spec(d, {})["x"]})
        d.plot = {**auto_x, "kind": "heatmap"}
        other_kind = resolve_spec(d, {"kind": "curve"})
    finally:
        w.__exit__(None, None, None)
    assert same["axes"]["xlim"] == [1, 2] and same["calls"] and same["axes"]["ylabel"] == "Mine"
    for r in (other_x, other_auto):
        assert r["axes"] == {"title": "Saved", "facecolor": "#eeeeee"} and r["series"] == "freq"   # looks stay
        assert "calls" not in r
    assert same_auto["axes"]["xlim"] == [1, 2]
    assert other_kind["lbd"] == {"matrix": {"numbers": True}} and other_kind["axes"]["title"] == "Saved"


def test_values_in_another_order_are_the_saved_values():
    d = sweep()
    d.plot = {"kind": "curve", "values": ["T", "S21"], "x": "freq", "index": {"power": 99}}
    with pytest.warns(RenderWarning, match="out of range"):    # a fault of the saved view: said
        resolve_spec(d, {"values": ["S21", "T"]})


def test_a_saved_value_that_cant_make_the_new_kind_is_left_out_quietly():
    d = sweep()
    d.plot = {"kind": "scalar", "values": ["Q"]}
    w = quiet()
    try:
        r = resolve_spec(d, {"kind": "heatmap"})
    finally:
        w.__exit__(None, None, None)
    assert r["values"] == ["S21"]


def test_other_values_drop_a_saved_axis_that_doesnt_fit_quietly():
    """t1_noise.lbd: the saved view draws P1 over delay; choosing S_V (over frequency) must not
    complain that the saved horizontal axis 'delay' doesn't fit S_V."""
    d = lbd.Dataset()
    d.add_axis("delay", np.linspace(0, 1e-4, 5), unit="s")
    d.add_axis("f", np.logspace(0, 5, 6), unit="Hz")
    d.add_value("P1", np.ones(5), axes="delay")
    d.add_value("S_V", np.ones(6), axes="f", unit="V²/Hz")
    d.plot = {"kind": "curve", "values": ["P1"], "x": "delay", "axes": {"xscale": "log"}}
    w = quiet()
    try:
        r = resolve_spec(d, {"values": ["S_V"]})
    finally:
        w.__exit__(None, None, None)
    assert r["x"] == "f" and r["axes"]["xscale"] == "log"   # the scale still applies
    d.plot = {"kind": "curve", "values": ["P1"], "x": "gone"}
    with pytest.warns(RenderWarning, match="saved view"):       # the view's own plot: still told
        resolve_spec(d, {})


# ---- axes with a single point are fixed parameters ---------------------------------------------


def one_power(order):
    """S21 over freq at one fixed power: power is an axis of length 1 (not swept)."""
    d = lbd.Dataset()
    d.add_axis("power", [-40.0], unit="dBm", label="Power")
    d.add_axis("freq", np.linspace(7e9, 7.01e9, 11), unit="Hz", label="Frequency")
    data = np.ones((1, 11)) if order[0] == "power" else np.ones((11, 1))
    d.add_value("S21", data, axes=order)
    return d


@pytest.mark.parametrize("order", [["power", "freq"], ["freq", "power"]])
def test_a_single_point_axis_is_a_fixed_parameter(order):
    for spec in ({}, {"kind": "curve"}):
        r = resolve_spec(one_power(order), spec)
        assert r["kind"] == "curve" and r["x"] == "freq" and "series" not in r
        assert r["slices"] == [{"axis": "power", "index": 0, "length": 1, "label": "Power", "unit": "dBm",
                                "value": -40.0}]
    with pytest.raises(RenderError, match=r"2 axes with more than one point.*\['power'\] is a single point"):
        resolve_spec(one_power(order), {"kind": "heatmap"})


def test_a_single_point_axis_can_still_be_chosen():
    r = resolve_spec(one_power(["power", "freq"]), {"kind": "curve", "x": "power", "series": "freq"})
    assert r["x"] == "power" and r["series"] == "freq"


# ---- scatter ------------------------------------------------------------------------------------


def test_scatter_checks():
    d = sweep()
    with pytest.raises(RenderError, match="not complex"):
        resolve_spec(d, {"kind": "scatter", "values": ["T"], "complex": "iq"})
    with pytest.raises(RenderError, match="horizontal axis"):
        resolve_spec(d, {"kind": "scatter", "values": ["T"], "x": "nope"})
    with pytest.raises(RenderError, match="colour the points"):
        resolve_spec(d, {"kind": "scatter", "values": ["T"], "color": "nope"})
    with pytest.raises(RenderError, match="which is the horizontal axis"):
        resolve_spec(d, {"kind": "scatter", "values": ["T"], "index": {"freq": 1}})
    with pytest.raises(RenderError, match="which is the colour"):
        resolve_spec(d, {"kind": "scatter", "values": ["T"], "color": "power", "index": {"power": 1}})
    r = resolve_spec(d, {"kind": "scatter", "values": ["T"], "color": "none"})
    assert "color" not in r


def test_scatter_colour_needs_matching_values():
    d = sweep()
    d.add_axis("other", np.arange(21.0))
    d.add_value("U", np.ones(21), axes="freq")
    with pytest.raises(RenderError, match="needs every value"):
        resolve_spec(d, {"kind": "scatter", "values": ["T", "U"], "color": "power"})


# ---- drawing ------------------------------------------------------------------------------------


def draw(d, spec, style=None):
    style = style or Style()
    data, resolved = rnd.render_dataset(d, spec, style, fmt="png")
    assert data.startswith(b"\x89PNG")
    return resolved


@pytest.mark.parametrize("spec", [
    {"kind": "curve", "values": ["S21"], "complex": mode} for mode in ("abs", "db", "phase", "phase_deg", "real", "imag")
] + [
    {"kind": "heatmap", "complex": "db", "axes": {"title": "t"}, "kwargs": {"colorbar": {"label": "z"}}},
    {"kind": "scatter", "values": ["S21"], "complex": "iq", "color": "power"},
    {"kind": "scatter", "values": ["T"], "x": "S21", "complex": "abs"},
    {"kind": "scatter", "values": ["T"], "color": "T", "axes": {"xscale": "log"}},
    {"kind": "curve", "values": ["T"], "series": "none", "index": {"power": 2}, "axes": {"yscale": "log"}},
])
def test_every_kind_draws(spec):
    draw(sweep(), spec)


def test_many_series_get_a_colour_bar():
    d = lbd.Dataset()
    d.add_axis("n", np.arange(12.0))
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_value("v", np.ones((12, 5)), axes=["n", "t"])
    fig, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve"}), Style())
    assert len(fig.axes) == 2       # plot + colour bar


def named_curves(n, legend=None):
    """n curves, one per named point (an axis with elements), drawn with LBD's style."""
    d = lbd.Dataset()
    d.add_axis("model", np.arange(n), elements=[f"model {k}" for k in range(n)], label="Model")
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_value("v", np.outer(np.arange(n) + 1.0, np.ones(5)), axes=["model", "t"])
    style = Style() if legend is None else Style.model_validate({"lbd_style": 4, "lbd": {"legend": {"show": legend}}})
    return rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "series": "model"}), style)


def test_curves_of_named_points_get_a_legend_of_their_names_however_many():
    """Plan 43: 8 named models (more than the style's 7 colours, more than the legend's 6 entries)
    got colours along the colour map and a colour bar of their numbers 0 … 7: no curve could be
    told by its name."""
    fig, ax = named_curves(8)
    assert len(fig.axes) == 1                             # no colour bar
    legend = ax.get_legend() or fig.legends[0]
    assert [t.get_text() for t in legend.get_texts()] == [f"Model = model {k}" for k in range(8)]
    looks = [(line.get_color(), line.get_linestyle()) for line in ax.get_lines()]
    assert len(set(looks)) == 8                           # every curve differs from the others
    colours = list(Style().colors)
    assert looks[7] == (colours[0], "--")                 # past the colours: the first again, dashed
    fig, ax = named_curves(5)
    assert all(line.get_linestyle() == "-" for line in ax.get_lines())    # few: the colours alone


def test_named_curves_legend_follows_off():
    fig, ax = named_curves(8, legend="off")
    assert ax.get_legend() is None and not fig.legends


def test_nan_on_series_axis_does_not_crash():
    d = lbd.Dataset()
    d.add_axis("n", [1.0, 2.0])
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_value("v", np.ones((2, 5)), axes=["n", "t"])
    d.axes["n"].data = np.array([1.0, np.nan])
    rnd.build_figure(d, resolve_spec(d, {"kind": "curve"}), Style())


def test_mixed_units_go_on_two_axes():
    d = sweep()
    d.add_value("V", np.ones((5, 21)), axes=["power", "freq"], unit="V")
    with warnings.catch_warnings():
        warnings.simplefilter("error")                 # no note that the axis shows no unit
        fig = lp.plot(d, "curve", ["T", "V"], series="none")
    assert lp.right_axis(fig.axes[0]) is not None


def test_log_scale_with_non_positive_data_warns():
    d = sweep()
    with pytest.warns(RenderWarning, match="values <= 0"):
        draw(d, {"kind": "curve", "values": ["S21"], "complex": "real", "series": "none", "axes": {"yscale": "log"}})


def test_zeros_in_db_warn():
    d = lbd.Dataset()
    d.add_axis("t", [0.0, 1.0, 2.0])
    d.add_value("z", np.array([0, 1, 1j]), axes="t")
    with pytest.warns(RenderWarning, match="zeros"):
        draw(d, {"complex": "db"})


def test_fixed_prefix_per_quantity():
    d = sweep()
    style = from_dict({"quantities": {"freq": {"prefix": "M"}, "T": {"prefix": "p"}}})
    fig, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "values": ["T"], "series": "none"}), style)
    assert ax.get_xlabel() == "Frequency (MHz)" and ax.get_ylabel() == "T (ps)"
    assert ax.lines[0].get_xdata()[-1] == pytest.approx(8e9)            # the file's numbers (D1)
    assert ax.xaxis.get_major_formatter()(8e9) == "8000"                  # shown in MHz


def test_prefix_none_and_auto_off():
    d = sweep()
    style = from_dict({"quantities": {"freq": {"prefix": ""}}})
    _, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "values": ["T"], "series": "none"}), style)
    assert ax.get_xlabel() == "Frequency (Hz)"
    off = from_dict({"lbd": {"labels": {"auto_prefix": False}}})
    _, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "values": ["T"], "series": "none"}), off)
    assert ax.get_xlabel() == "Frequency (Hz)" and ax.get_ylabel() == "T (s)"


def test_prefix_for_a_unitless_quantity_warns():
    d = lbd.Dataset()
    d.add_axis("n", [1.0, 2.0])
    d.add_value("v", [3.0, 4.0], axes="n")
    with pytest.warns(UnitWarning, match="without a unit"):
        rnd.build_figure(d, resolve_spec(d, {}), from_dict({"quantities": {"v": {"prefix": "k"}}}))


def test_quantity_limits_and_log_scale():
    d = sweep()
    style = from_dict({"quantities": {"S21.db": {"vmin": -1, "vmax": 0, "cmap": "magma"},
                                      "T": {"scale": "log", "vmin": 1e-9}}})
    fig, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "heatmap", "complex": "db"}), style)
    mesh = ax.collections[0]
    assert mesh.norm.vmin == -1 and mesh.cmap.name == "magma"
    _, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "values": ["T"], "series": "none"}), style)
    assert ax.get_yscale() == "log"


def test_colour_bar_can_be_hidden():
    d = sweep()
    style = from_dict({"lbd": {"colorbar": {"visible": False}}})
    fig, _ = rnd.build_figure(d, resolve_spec(d, {"kind": "heatmap"}), style)
    assert len(fig.axes) == 1


def test_find_quantity_order():
    style = from_dict({"quantities": {"S21.db": {"vmin": -3, "vmax": 0}, "S21": {"vmin": 0, "vmax": 1},
                                      "Temperature": {"vmin": 1, "vmax": 2}}})
    assert rnd.find_quantity(style, "S21", "S21", "db").vmin == -3
    assert rnd.find_quantity(style, "S21", "S21", None).vmin == 0
    assert rnd.find_quantity(style, "T", "Temperature", None).vmin == 1
    assert rnd.find_quantity(style, "X", "X", None).vmin is None


def test_apply_complex_modes():
    z = np.array([3 + 4j])
    assert rnd.apply_complex(z, "S", "V", "abs")[0][0] == 5
    assert rnd.apply_complex(z, "S", "V", "real")[1:] == ("Re S", "V")
    assert rnd.apply_complex(z, "S", "V", "imag")[0][0] == 4
    assert rnd.apply_complex(z, "S", "V", "phase_deg")[2] == "°"
    real = np.array([1, 2])
    out, label, unit = rnd.apply_complex(real, "x", "V", "db")
    assert out.dtype == float and label == "x" and unit == "V"
    with pytest.raises(RenderError):
        rnd.apply_complex(z, "S", "V", "nope")


# ---- output ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["svg", "SVG", "pdf", "png"])
def test_formats(fmt):
    data, _ = rnd.render_dataset(sweep(), {}, Style(), fmt=fmt)
    assert data[:4] in (b"<?xm", b"%PDF", b"\x89PNG")


def test_unknown_format_is_rejected_before_drawing():
    with pytest.raises(RenderError, match="unknown format"):
        rnd.render_dataset(sweep(), {}, Style(), fmt="gif")
    with pytest.raises(RenderError):
        rnd.check_format(5)


def test_bad_math_in_a_title_is_refused_naming_it():
    with pytest.raises(RenderError, match=r"^axes.title: .*isn.t valid math text"):
        rnd.render_dataset(sweep(), {"axes": {"title": r"$\frac{$"}}, Style(), fmt="png")


def test_render_file_reads_only_needed_values(tmp_path):
    d = sweep()
    d.save(tmp_path / "s.lbd")
    data, resolved = rnd.render_file(tmp_path / "s.lbd", {"kind": "curve", "values": ["T"]}, Style(), fmt="svg")
    assert resolved["values"] == ["T"] and data.startswith(b"<?xml")
    assert rnd.needed_values(lbd.info(tmp_path / "s.lbd"), {"values": ["T"], "x": "S21"}) == ["T", "S21"]


def test_metadata_and_safe_filename(tmp_path):
    d = sweep()
    assert rnd.metadata("png", d)["Title"] == "sweep"
    assert rnd.metadata("pdf", lbd.Dataset())["Title"] == ""
    assert rnd.safe_filename("a b/c") == "a_b_c"
    assert rnd.safe_filename("///") == "figure"


def test_single_numbers_are_not_plotted():
    import lbd.plot as lp

    d = lbd.Dataset()
    d.add_value("T1", 21e-6, unit="s", label="T1")
    with pytest.raises(RenderError, match=r"only single numbers \('T1' \(21 µs\)\); there is nothing to plot"):
        lp.plot(d)
    with pytest.raises(RenderError, match="kind='scalar' was removed"):
        lp.plot(sweep(), "scalar")


def test_an_old_saved_single_number_view_falls_back_with_a_warning():
    d = sweep()
    d.plot = {"kind": "scalar", "values": ["Q"]}
    with pytest.warns(RenderWarning, match="saved view") as rec:
        r = resolve_spec(d, {})
    assert r["kind"] == "heatmap" and r["values"] == ["S21"]
    assert any("kind='scalar' was removed" in str(w.message) for w in rec)


def _readout():
    d = lbd.Dataset()
    d.add_axis("state", [0, 1], label="State")
    d.add_axis("shot", np.arange(50.0))
    rng = np.random.default_rng(0)
    d.add_value("IQ", rng.normal(size=(2, 50)) + 1j * rng.normal(size=(2, 50)) + np.array([[0], [3]]),
                axes=["state", "shot"], unit="V")
    d.add_axis("power", np.linspace(-60, 0, 12), unit="dBm", label="Power")
    d.add_value("P", np.ones((12, 50)), axes=["power", "shot"])
    return d


def test_scatter_coloured_by_a_short_axis_gets_a_legend():
    fig, ax = rnd.build_figure(_readout(), resolve_spec(_readout(), {"kind": "scatter", "values": ["IQ"],
                                                                      "complex": "iq", "color": "state"}), Style())
    assert len(fig.axes) == 1                                   # no colour bar
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["State = 0", "State = 1"]


def test_scatter_coloured_by_a_long_axis_or_a_value_gets_a_colour_bar():
    d = _readout()
    fig, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "scatter", "values": ["P"], "x": "shot",
                                                   "color": "power"}), Style())
    assert len(fig.axes) == 2 and ax.get_legend() is None        # 12 powers > 7 colours
    d2 = sweep()
    fig, ax = rnd.build_figure(d2, resolve_spec(d2, {"kind": "scatter", "values": ["T"], "color": "T"}), Style())
    assert len(fig.axes) == 2


def test_render_jpg():
    data, _ = rnd.render_dataset(sweep(), {"kind": "curve", "values": ["S21"]}, Style(), fmt="jpeg")
    assert data[:2] == b"\xff\xd8"


# ---- a value as the horizontal axis of curves ---------------------------------------------------


def varying_span():
    """A VNA-like sweep whose frequency span changes with power: each trace has its own x."""
    p = np.array([-40.0, -20.0, 0.0])
    k = np.arange(11.0)
    f = 7e9 + np.outer(1 + np.arange(3.0), k - 5) * 1e6             # wider span at higher power
    d = lbd.Dataset(title="varying span")
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_axis("point", k, label="Point")
    d.add_value("freq", f, axes=["power", "point"], unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.5 / (1 + ((f - 7e9) / 1e6) ** 2), axes=["power", "point"])
    d.add_value("c", f * 1j, axes=["power", "point"])
    return d


def test_a_value_can_be_the_horizontal_axis_of_curves():
    d = varying_span()
    r = resolve_spec(d, {"kind": "curve", "values": ["S21"], "x": "freq"})
    assert r["x"] == "freq" and r["along"] == "point" and r["series"] == "power"
    m = rnd.prepare_curves(d, r, lp_style())
    assert len(m.xs) == 3 and m.x_label == "Frequency (GHz)" and m.prefix["x"] == 1e-9
    for j in range(3):                                              # each trace on its own x, the file's numbers
        assert np.allclose(m.xs[j], d["freq"].data[j])
    assert not np.allclose(m.xs[0], m.xs[2])


def test_a_figure_with_a_value_as_x_draws_each_trace_at_its_x():
    d = varying_span()
    r = resolve_spec(d, {"kind": "curve", "values": ["S21"], "x": "freq"})
    with rnd.matplotlib.rc_context(lp_style().to_rcparams()):
        fig, ax = rnd.build_figure(d, r, lp_style())
    widths = [np.ptp(line.get_xdata()) for line in ax.get_lines()]
    assert widths == pytest.approx([1e7, 2e7, 3e7])                 # 10, 20, 30 MHz spans, in Hz (D1)


@pytest.mark.parametrize("x, match", [
    ("c", "complex"),                                               # x needs real numbers
    ("nope", "horizontal axis"),
])
def test_a_value_as_x_must_fit(x, match):
    with pytest.raises(RenderError, match=match):
        resolve_spec(varying_span(), {"kind": "curve", "values": ["S21"], "x": x})


def test_a_value_as_x_needs_the_same_axes():
    d = varying_span()
    d.add_axis("other", [1.0, 2.0])
    d.add_value("w", np.ones(2), axes="other")
    with pytest.raises(RenderError, match="needs the same axes"):
        resolve_spec(d, {"kind": "curve", "values": ["S21"], "x": "w"})


def test_a_map_still_needs_axes_for_x():
    with pytest.raises(RenderError, match="horizontal axis"):
        resolve_spec(varying_span(), {"kind": "heatmap", "values": ["S21"], "x": "freq"})


def lp_style():
    import lbd.plot as lp

    return lp.load_style()


def test_unwrapped_phase_has_no_jumps_and_skips_missing_points():
    phase = np.linspace(0, 6 * np.pi, 50)
    z = np.exp(1j * phase)
    z[20] = np.nan
    y, label, unit = rnd.apply_complex(z, "S21", "", "phase_unwrap")
    assert unit == "rad" and label == "arg S21"
    ok = np.isfinite(y)
    assert np.isnan(y[20]) and ok.sum() == 49
    assert np.allclose(y[ok], phase[ok])                           # continuous, also after the gap
    deg, _, unit = rnd.apply_complex(z, "S21", "", "phase_deg_unwrap")
    assert unit == "°" and np.allclose(deg[ok], np.degrees(phase[ok]))


def test_a_map_unwraps_along_its_horizontal_axis():
    d = sweep()                                                      # S21 = exp(i·p·f·1e-10), rows = power
    r = resolve_spec(d, {"kind": "heatmap", "values": ["S21"], "complex": "phase_unwrap"})
    m = rnd.prepare_map(d, r, lp_style())
    assert np.all(np.abs(np.diff(m.z, axis=1)) < np.pi)            # no 2π jumps along frequency


def test_histogram_saved_view_round_trip(tmp_path):
    d = lbd.Dataset(title="Shots")
    d.add_axis("state", [0.0, 1.0], elements=["ground", "excited"])
    d.add_axis("shot", np.arange(50.0))
    d.add_value("I", np.random.default_rng(1).normal(size=(2, 50)), axes=["state", "shot"], unit="V")
    d.plot = {"kind": "histogram", "values": ["I"], "color": "state", "all": ["shot"],
              "lbd": {"histogram": {"bins": 12, "hist_y": "fraction"}}}
    d.save(tmp_path / "h.lbd")
    back = lbd.load(tmp_path / "h.lbd")
    spec = rnd.resolve_spec(back, None)
    assert spec["kind"] == "histogram" and spec["color"] == "state" and spec["all"] == ["shot"]
    assert spec["lbd"]["histogram"] == {"bins": 12, "hist_style": "bars", "hist_y": "fraction"}
    png, _ = rnd.render_dataset(back, None, Style(), fmt="png", figure=False)
    assert png[:4] == b"\x89PNG"


def test_histogram_saved_view_with_a_wrong_choice_falls_back_with_a_warning(tmp_path):
    d = lbd.Dataset()
    d.add_axis("t", np.arange(5.0))
    d.add_value("x", np.arange(5.0), axes="t")
    d.plot = {"kind": "histogram", "lbd": {"histogram": {"bins": 1}}}
    with pytest.raises(RenderError, match="bins must be"):            # (Explore's own type: it checks its choices)
        rnd.resolve_spec(d, None)


@pytest.mark.parametrize("fmt", ["svg", "pdf", "png", "jpg"])
def test_histogram_export_formats(fmt):
    d = lbd.Dataset()
    d.add_axis("t", np.arange(5.0))
    d.add_value("x", np.arange(5.0), axes="t")
    data, _ = rnd.render_dataset(d, {"kind": "histogram"}, Style(), fmt=fmt, figure=False)
    assert len(data) > 500


def test_old_saved_scatter_view_is_the_same_picture():
    """A view saved before `all` existed draws every point: the same as all of them asked for."""
    d = lbd.Dataset()
    d.add_axis("g", [0.0, 1.0], elements=["a", "b"])
    d.add_axis("t", np.arange(40.0))
    rng = np.random.default_rng(2)
    d.add_value("x", rng.normal(size=(2, 40)), axes=["g", "t"])
    d.add_value("y", rng.normal(size=(2, 40)), axes=["g", "t"])
    old = {"kind": "scatter", "values": ["y"], "x": "x", "color": "g"}
    a, _ = rnd.render_dataset(d, old, Style(), fmt="png")
    b, _ = rnd.render_dataset(d, {**old, "all": ["g", "t"]}, Style(), fmt="png")
    assert hashlib.sha256(a).digest() == hashlib.sha256(b).digest()


def test_points_are_the_styles_lines_marker():
    """Show points is matplotlib's lines.marker (a style setting, plan 28a §4), every point."""
    import lbd.plot as lp

    ax = lp.plot(sweep(), "curve", "T", series="power", style={"rcparams": {"lines.marker": "."}}).axes[0]
    assert ax.lines and all(line.get_marker() == "." and line.get_markevery() is None for line in ax.lines)
    assert len(ax.lines[0].get_xdata()) == 21
    ax = lp.plot(sweep(), "curve", "T", series="power").axes[0]
    assert all(line.get_marker() in ("None", "", None) for line in ax.lines)


def test_curves_have_no_own_choices():
    with pytest.raises(RenderError, match="'points' is not a choice of Curves"):
        resolve_spec(sweep(), {"kind": "curve", "values": "T", "lbd": {"curve": {"points": True}}})
    d = sweep()
    d.plot = {"kind": "curve", "values": ["T"], "lbd": {"curve": {"points": 1}}}
    with pytest.warns(RenderWarning, match="saved view: lbd.curve: 'points' is not a choice of Curves"):
        assert "curve" not in resolve_spec(d, {}).get("lbd", {}) or not resolve_spec(d, {})["lbd"]["curve"]


def _explore_plot(data, kind=None, values=None, style=None, **spec):
    """Draw as Explore does: computed plots (statistics, histograms, row sums, side histograms)
    are Explore only (plan 20.18), so these tests draw without the figure filter of lp.plot."""
    import lbd.plot as lp
    from lbd.plot import render as _rnd
    from lbd.plot.style import Style as _Style
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    full = dict(spec)
    if kind:
        full["kind"] = kind
    if values is not None:
        full["values"] = [values] if isinstance(values, str) else list(values)
    s = lp.load_style(style) if style is not None and not isinstance(style, _Style) else (style or _Style())
    d = _rnd.flat(data)
    import matplotlib
    with _rnd.RENDER_LOCK, matplotlib.rc_context(s.to_rcparams()):
        fig, _ = _rnd.build_figure(d, _rnd.resolve_spec(d, full), s)
    FigureCanvasAgg(fig)                                  # drawn on, as lp.plot's figures
    return fig


# ---- computed plots are Explore only (plan 20.18) -------------------------------------------------


def _two_axes():
    d = lbd.Dataset(title="t")
    d.add_axis("state", [0.0, 1.0], elements=["ground", "excited"])
    d.add_axis("shot", np.arange(20.0))
    d.add_value("p", np.random.default_rng(1).random((2, 20)), axes=["state", "shot"])
    return d


@pytest.mark.parametrize("kind, options, what", [
    ("histogram", {}, "histograms aren't drawn in figures"),
    ("bars", {"stat": "mean"}, "a statistic over All"),
    ("bars", {"errors": "sd"}, "error bars of a statistic"),
    ("matrix", {"row_sums": True}, "row sums"),
    ("scatter", {"sides": True}, "histograms beside the plot"),
])
def test_figures_refuse_computed_plots_and_say_what_to_do(kind, options, what):
    own = {"lbd": {kind: options}} if options else {}
    with pytest.raises(rnd.RenderError, match=what) as e:
        lp.plot(_two_axes(), kind, "p", **own)
    assert "lp.quick" in str(e.value) and "Explore" in str(e.value)
    with pytest.raises(rnd.RenderError, match=what):
        rnd.render_dataset(_two_axes(), {"kind": kind, "values": ["p"], **own}, Style(), fmt="svg")


def test_a_saved_view_with_computed_plots_is_drawn_without_them_and_keeps_them(tmp_path):
    d = _two_axes()
    d.plot = {"kind": "bars", "values": ["p"], "x": "state", "all": ["shot"], "lbd": {"bars": {"stat": "median", "errors": "sd"}}}
    with pytest.warns(rnd.RenderWarning, match="drawn without"):
        lp.plot(d)
    d.plot = {"kind": "histogram", "values": ["p"]}
    with pytest.warns(rnd.RenderWarning, match="the saved view is a histogram"):
        fig = lp.plot(d)
    assert fig.axes
    assert d.plot == {"lbd_view": 2, "kind": "histogram", "values": ["p"]}    # the saved view itself is unchanged


def test_older_style_versions_are_not_read():
    from lbd.plot.style import STYLE_VERSION, OlderStyleError, from_dict

    assert STYLE_VERSION == 4
    for version in (2, 3):
        with pytest.raises(OlderStyleError, match="older LBD"):
            from_dict({"lbd_style": version, "figure": {"width_mm": 90}})


# ---- calls in order, by target (plan 20a §12) ---------------------------------------------------


def _curve():
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))                  # no unit: no automatic prefix to warn about
    d.add_value("v", np.arange(10.0) ** 2, axes="t")
    return d


def test_tick_params_are_no_longer_overwritten_by_lbd():
    """Before 20a §12 LBD pinned the ticks after the calls, so this drew in / black silently."""
    fig = lp.plot(_curve(), "curve", "v", calls=[{"method": "tick_params", "kwargs": {"direction": "out", "colors": "red"}}])
    tick = fig.axes[0].xaxis.get_major_ticks()[0]
    assert tick._tickdir == "out" and tick.tick1line.get_color() == "red"


def test_a_call_that_does_a_groups_job_is_refused_naming_it():
    with pytest.raises(RenderError, match="does what axes.title does") as e:
        lp.plot(_curve(), "curve", "v", calls=[{"method": "set_title", "args": ["x"]}])
    assert e.value.problems[0]["path"] == "calls[0]"


def test_a_saved_refused_call_is_left_out_with_a_warning_the_others_drawn():
    d = _curve()
    d.plot = {"kind": "curve", "calls": [{"method": "set_title", "args": ["x"]},
                                          {"method": "axvline", "args": [3.0], "kwargs": {"label": "here"}}]}
    with pytest.warns(RenderWarning, match=r"calls\[0\].*left out"):
        fig = lp.plot(d)
    ax = fig.axes[0]
    assert ax.get_title() == "" and any(line.get_label() == "here" for line in ax.lines)


def test_calls_go_to_their_target_and_a_missing_one_says_so():
    fig = lp.plot(_curve(), "curve", "v", calls=[{"on": "xaxis", "method": "set_label_position", "args": ["top"]}])
    assert fig.axes[0].xaxis.get_label_position() == "top"
    with pytest.raises(RenderError, match="no colour bar"):
        lp.plot(_curve(), "curve", "v", calls=[{"on": "colorbar", "method": "minorticks_on"}])
    with pytest.raises(RenderError, match="no legend"):
        lp.plot(_curve(), "curve", "v", calls=[{"on": "legend", "method": "set_title", "args": ["T"]}])
    with pytest.raises(RenderError, match="XAxis has no method"):
        lp.plot(_curve(), "curve", "v", calls=[{"on": "xaxis", "method": "set_lable_position", "args": ["top"]}])


def test_a_labelled_call_reaches_the_legend_and_legend_calls_run_last():
    d = _curve()
    d.add_value("w", np.arange(10.0), axes="t")
    fig = lp.plot(d, "curve", ["v", "w"], calls=[{"method": "axvline", "args": [3.0], "kwargs": {"label": "marker"}},
                                                 {"on": "legend", "method": "set_title", "args": ["Values"]}])
    legend = fig.axes[0].get_legend()
    assert "marker" in [t.get_text() for t in legend.get_texts()] and legend.get_title().get_text() == "Values"


# ---- limits and ticks: the file's numbers (plan 28a D1) -----------------------------------------


def _volts(scale):
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))
    d.add_value("v", scale * np.arange(10.0), axes="t", unit="V")
    return d


def shown(axis, numbers):
    """The tick labels `axis` writes for these file's numbers (plain text)."""
    return [t.replace("$\\mathdefault{", "").replace("}$", "").replace("\u2212", "-")
            for t in axis.get_major_formatter().format_ticks(numbers)]


def test_limits_are_the_files_numbers_whatever_the_prefix_shown():
    """A saved y limit of 2 mV (0.002) stays 2 mV when the data or the style changes the prefix:
    the axis draws the file's numbers and shows them with the prefix."""
    spec = {"kind": "curve", "axes": {"ylim": [0, 0.002], "xlim": [2, None]}}
    for data, style, unit, labels in ((_volts(1e-3), None, "mV", ["0", "1", "2"]),
                                      (_volts(1.0), None, "V", ["0.000", "0.001", "0.002"]),
                                      (_volts(1e-3), from_dict({"quantities": {"v": {"prefix": "µ"}}}), "µV",
                                       ["0", "1000", "2000"])):
        ax = lp.plot(data, style=style, **spec).axes[0]
        assert ax.get_ylim() == pytest.approx((0, 0.002)) and ax.get_xlim()[0] == 2
        assert ax.get_ylabel() == f"v ({unit})" and shown(ax.yaxis, [0, 0.001, 0.002]) == labels


def test_limits_win_over_a_quantitys_fixed_scale():
    style = from_dict({"quantities": {"v": {"vmin": 0, "vmax": 0.009, "prefix": "m"}}})
    ax = lp.plot(_volts(1e-3), "curve", style=style, axes={"ylim": [0.001, 0.002]}).axes[0]
    assert ax.get_ylim() == pytest.approx((0.001, 0.002))


def test_ticks_at_chosen_values_with_labels():
    ax = lp.plot(_volts(1e-3), "curve", axes={"yticks": [0, 0.004, 0.008], "xticks": [0, 9],
                                              "xticklabels": ["start", "end"]}).axes[0]
    assert list(ax.get_yticks()) == pytest.approx([0, 0.004, 0.008])
    assert shown(ax.yaxis, [0, 0.004, 0.008]) == ["0", "4", "8"]                         # shown in mV
    assert [t.get_text() for t in ax.get_xticklabels()] == ["start", "end"]


def test_typed_ticks_may_widen_the_range_when_no_limits_are_set():
    """D5: matplotlib's own ticks: they widen the automatic range; limits, applied after them, win."""
    d = lbd.Dataset()
    d.add_axis("t", np.linspace(0, 1, 11), unit="s")
    d.add_value("v", np.linspace(0.5, 1, 11), axes="t", unit="V")
    fig = lp.plot(d, "curve", ["v"], axes={"yticks": [0.2, 0.6, 0.8]})
    assert fig.axes[0].get_ylim()[0] <= 0.2
    with pytest.warns(RenderWarning, match=r"axes.yticks: 1 of 3 typed ticks are outside axes.ylim \(the range "
                                           r"shown: 0.5 … 1 V\), so they aren't shown"):
        fig = lp.plot(d, "curve", ["v"], axes={"yticks": [0.2, 0.6, 0.8], "ylim": [0.5, 1.0]})
    assert fig.axes[0].get_ylim() == pytest.approx((0.5, 1.0))


def test_bad_limits_and_ticks_say_what_is_wrong_and_calls_doing_their_job_are_refused():
    with pytest.raises(RenderError, match=r"axes.ylim: \[from, to\]"):
        lp.plot(_volts(1.0), "curve", axes={"ylim": [0]})
    with pytest.raises(RenderError, match="one text for each tick"):
        lp.plot(_volts(1.0), "curve", axes={"xticks": [0, 1], "xticklabels": ["a"]})
    with pytest.raises(RenderError, match="a log axis shows only numbers above 0"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RenderWarning)             # (the data's own 0: a note of its own)
        lp.plot(_volts(1.0), "curve", axes={"yscale": "log", "ylim": [0, 1]})
    with pytest.raises(RenderError, match="does what axes.ylim does"):
        lp.plot(_volts(1.0), "curve", calls=[{"method": "set_ylim", "args": [0, 1]}])


def test_saved_limits_for_another_complex_mode_are_not_used():
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))
    d.add_value("z", np.exp(1j * np.arange(10.0)), axes="t")
    d.plot = {"kind": "curve", "complex": "db", "axes": {"ylim": [-3, 1], "xlim": [1, 5]}}
    with pytest.warns(RenderWarning, match=r"axes.ylim was made for complex=db; not used"):
        ax = lp.plot(d, complex="phase").axes[0]
    assert ax.get_xlim() == pytest.approx((1, 5))              # x still means the same


def test_a_typed_label_is_the_whole_label_and_an_empty_one_is_automatic():
    """D2: typed text is matplotlib's whole label, nothing added."""
    ax = lp.plot(_volts(1e-3), "curve", axes={"ylabel": "Signal"}).axes[0]
    assert ax.get_ylabel() == "Signal"
    ax = lp.plot(_volts(1e-3), "curve").axes[0]
    assert ax.get_ylabel() == "v (mV)"


def test_scales_are_set_once_and_the_prefix_stays():
    """§5: a scale from the view is set when the artists are made, so the prefix formatter put on
    last stays (setting it again would put matplotlib's own back: Hz numbers under GHz)."""
    from lbd.plot import ticks

    d = lbd.Dataset()
    d.add_axis("f", np.geomspace(1e6, 1e10, 50), unit="Hz", label="Frequency")
    d.add_value("v", np.linspace(1, 2, 50), axes="f")
    ax = lp.plot(d, "curve", "v", axes={"xscale": "log", "facecolor": "white"}).axes[0]
    assert ax.get_xscale() == "log" and isinstance(ax.xaxis.get_major_formatter(), ticks.LogLabels)
    assert ax.xaxis.get_major_formatter().factor == 1e-9 and ax.get_xlabel() == "Frequency (GHz)"


def test_equal_axes_are_aspect_and_adjustable():
    d = lbd.Dataset()
    d.add_axis("x", np.linspace(0, 1e-3, 5), unit="m")
    d.add_value("y", np.linspace(0, 2e-6, 5), axes="x", unit="m")
    ax = lp.plot(d, "curve", "y", axes={"aspect": "equal", "adjustable": "datalim"}).axes[0]
    assert ax.get_aspect() == 1.0 and ax.get_adjustable() == "datalim"
    assert ax.get_xlabel() == "x (mm)" and ax.get_ylabel() == "y (µm)"   # two prefixes, one stored unit each way


# ---- each curve's look (lines) ---------------------------------------------------------------


def _series():
    d = lbd.Dataset(title="t")
    d.add_axis("p", [1.0, 2.0, 3.0], label="P")
    d.add_axis("t", np.arange(10.0))
    d.add_value("v", np.arange(30.0).reshape(3, 10), axes=["p", "t"])
    return d


def test_a_curves_look_by_value_and_series_position_reaches_the_legend():
    fig = lp.plot(_series(), "curve", "v", x="t", series="p",
                  lines=[{"value": "v", "index": 1, "c": "#D55E00", "marker": "o", "label": "the middle one"}])
    ax = fig.axes[0]
    middle = ax.lines[1]
    assert middle.get_color() == "#D55E00" and middle.get_marker() == "o"
    assert "the middle one" in [t.get_text() for t in ax.get_legend().get_texts()]
    assert ax.lines[0].get_marker() != "o"                       # the others as the style draws them


def test_lines_are_checked_and_a_record_matching_nothing_is_noted():
    with pytest.raises(RenderError, match="would replace the data"):
        lp.plot(_series(), "curve", "v", x="t", series="p", lines=[{"value": "v", "ydata": [1]}])
    with pytest.raises(RenderError, match="no property 'colr'; did you mean 'color'"):
        lp.plot(_series(), "curve", "v", x="t", series="p", lines=[{"value": "v", "colr": "red"}])
    with pytest.raises(RenderError, match=r"lines\[0\]"):
        lp.plot(_series(), "curve", "v", x="t", series="p", lines=[{"value": "v", "c": "red", "color": "blue"}])
    with pytest.warns(RenderWarning, match="matches no curve"):
        lp.plot(_series(), "curve", "v", x="t", series="p", lines=[{"value": "v", "index": 7, "color": "red"}])
    spec = rnd.resolve_spec(_series(), {"kind": "curve", "x": "t", "series": "p", "lines": [{"value": "v", "lw": 2}]})
    assert spec["lines"] == [{"value": "v", "linewidth": 2}]      # one spelling


# ---- a title wider than the figure (plan 21.5n, F-013) ----------------------------------------

LONG_TITLE = "A very long figure title that goes on and on, much wider than a narrow figure can show"


def test_a_title_wider_than_the_figure_gets_a_note():
    narrow = from_dict({"rcparams": {"figure.figsize": [60 / 25.4, 64 / 25.4]}})
    with pytest.warns(RenderWarning, match="The title is wider than the figure: shorten it or make the figure wider"):
        lp.plot(_volts(1.0), "curve", axes={"title": LONG_TITLE}, style=narrow)
    # the Figure page's render answer carries it as a note (the server records the same warning)
    with pytest.warns(RenderWarning, match="The title is wider than the figure"):
        rnd.render_dataset(_volts(1.0), {"kind": "curve", "axes": {"title": LONG_TITLE}}, narrow)


def test_a_title_that_fits_and_no_title_give_no_note():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        lp.plot(_volts(1.0), "curve", axes={"title": "Fits"})
        lp.plot(_volts(1.0), "curve")
        lp.plot(_volts(1.0), "curve", axes={"title": LONG_TITLE},
                style=from_dict({"rcparams": {"figure.figsize": [400 / 25.4, 64 / 25.4]}}))


def test_a_heat_map_axis_entirely_at_or_below_zero_on_a_log_scale_is_drawn_linear_with_a_note():
    """Plan 23, F-016: a log scale kept from another plot type (or asked for by a script) on an
    axis that has no place above 0: drawn linear, with a note naming the setting."""
    import matplotlib.pyplot as plt

    d = lbd.Dataset()
    d.add_axis("power", np.linspace(-60, 0, 4), unit="dBm", label="Power")
    d.add_axis("f", np.linspace(1, 2, 5))
    d.add_value("s", np.ones((4, 5)), axes=["power", "f"])
    with pytest.warns(RenderWarning, match="axes.yscale: every place of the axis Power is at or below 0, so it is "
                                           "drawn on a linear scale"):
        fig = lp.plot(d, "heatmap", "s", axes={"yscale": "log", "xscale": "log"})
    try:
        assert fig.axes[0].get_yscale() == "linear" and fig.axes[0].get_xscale() == "log"
    finally:
        plt.close(fig)


# ---- older views (plan 28a, D3) -----------------------------------------------------------------


def test_an_older_saved_view_is_not_read_and_said_so(tmp_path):
    import h5py

    p = tmp_path / "old.lbd"
    _volts(1.0).save(p)
    with h5py.File(p, "r+") as f:
        f.require_group("plot").attrs["spec"] = '{"kind": "curve", "title": "Old", "x_scale": "log"}'
    with pytest.warns(lbd.LBDWarning, match="its saved view was made by an older LBD .no view version.*not read"):
        d = lbd.load(p)
    assert d.plot is None and d.plot_older
    import warnings

    # lp.plot reads the file: said once, by the reading, and not again by the drawing
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        ax = lp.plot(p).axes[0]
    older = [str(w.message) for w in said if "older LBD" in str(w.message)]
    assert len(older) == 1 and "old.lbd: its saved view was made by an older LBD" in older[0], older
    assert ax.get_title() == "" and ax.get_xscale() == "linear"
    with warnings.catch_warnings(record=True) as said:           # the dataset already read: not said again
        warnings.simplefilter("always")
        lp.plot(d)
    assert not [str(w.message) for w in said if "older LBD" in str(w.message)]


# ---- plan 43: values along another axis of the same unit, each with its own series ----------------


def models_and_hfss():
    """As a model comparison: 3 named models along 50 widths, 2 cases solved at 6 widths (in m)."""
    d = lbd.Dataset()
    d.add_axis("W", np.linspace(2e-6, 3e-4, 50), unit="m", label="Strip width")
    d.add_axis("W_hfss", np.linspace(2e-6, 3e-4, 6), unit="m", label="Strip width (HFSS points)")
    d.add_axis("model", np.arange(3), elements=["a", "b", "c"], label="Model")
    d.add_axis("case", np.arange(2), elements=["PEC", "Nb"], label="HFSS case")
    d.add_axis("t", [1.0, 2.0], unit="s", label="Time")
    d.add_value("Z0", np.outer([1.0, 2.0, 3.0], np.linspace(20, 1, 50)), axes=["model", "W"], unit="Ohm")
    d.add_value("Z0_hfss", np.outer([1.5, 2.5], np.linspace(20, 1, 6)), axes=["case", "W_hfss"], unit="Ohm",
                label="Z0 (HFSS)")
    d.add_value("Z0_t", np.ones((2, 6)), axes=["t", "W_hfss"], unit="Ohm")
    return d


def styled(d, spec):
    """The figure as LBD draws it: with its style's settings."""
    with matplotlib.rc_context(Style().to_rcparams()):
        return rnd.build_figure(d, spec, Style())


def test_a_value_along_another_axis_of_the_same_unit_is_drawn_along_it():
    d = models_and_hfss()
    spec = resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series": "model"})
    assert spec["curves_of"] == {"Z0": {"along": "W", "series": "model"}, "Z0_hfss": {"along": "W_hfss", "series": "case"}}
    assert spec["slices"] == []                           # nothing left to choose with a slider
    fig, ax = styled(d, spec)
    lines = ax.get_lines()
    assert [len(line.get_xdata()) for line in lines] == [50, 50, 50, 6, 6]
    legend = ax.get_legend() or fig.legends[0]
    assert [t.get_text() for t in legend.get_texts()] == [
        "Z0, Model = a", "Z0, Model = b", "Z0, Model = c", "Z0 (HFSS), HFSS case = PEC", "Z0 (HFSS), HFSS case = Nb"]
    assert len({(line.get_color(), line.get_linestyle()) for line in lines}) == 5


def test_each_value_chooses_its_own_curves_and_series():
    d = models_and_hfss()
    spec = resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series": "model",
                            "select": {"model": [2], "case": [1]}})
    fig, ax = rnd.build_figure(d, spec, Style())
    assert [line.get_label() for line in ax.get_lines()] == ["Z0, Model = c", "Z0 (HFSS), HFSS case = Nb"]
    one = resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series": "model", "series_of": {"Z0_hfss": "none"}})
    assert one["curves_of"]["Z0_hfss"]["series"] is None and one["series_of"] == {"Z0_hfss": "none"}
    assert [s["axis"] for s in one["slices"]] == ["case"]   # its other axis: a slider
    with pytest.raises(rnd.RenderError, match="can't be the series of 'Z0_hfss'"):
        resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series_of": {"Z0_hfss": "model"}})


def test_several_values_stay_one_curve_each_unless_a_series_is_asked_for():
    d = models_and_hfss()
    spec = resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"]})
    assert "series" not in spec and [c["series"] for c in spec["curves_of"].values()] == [None, None]
    assert sorted(s["axis"] for s in spec["slices"]) == ["case", "model"]


def test_a_value_without_an_axis_of_the_unit_or_with_two_is_refused_saying_why():
    d = models_and_hfss()
    d.add_value("Q", np.ones((2, 2)), axes=["case", "t"], unit="")
    with pytest.raises(rnd.RenderError, match="no other axis in m"):
        resolve_spec(d, {"kind": "curve", "values": ["Z0", "Q"]})
    with pytest.raises(rnd.RenderError, match="shared only as the same axis"):
        resolve_spec(d, {"kind": "curve", "values": ["Z0", "Z0_hfss"], "x": "model"})
    d.add_axis("L", np.linspace(0, 1, 6), unit="m", label="Length")
    d.add_value("two", np.ones((6, 6)), axes=["L", "W_hfss"], unit="Ohm")
    with pytest.raises(rnd.RenderError, match="2 axes in m"):
        resolve_spec(d, {"kind": "curve", "values": ["Z0", "two"]})


def test_a_view_of_values_along_two_axes_is_saved_and_read_back(tmp_path):
    d = models_and_hfss()
    d.plot = {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series": "model", "series_of": {"Z0_hfss": "none"},
              "select": {"model": [0, 2]}}
    d.save(tmp_path / "m.lbd")
    back = lbd.load(tmp_path / "m.lbd")
    spec = resolve_spec(back, None)
    assert spec["curves_of"]["Z0_hfss"] == {"along": "W_hfss", "series": None} and spec["select"] == {"model": [0, 2]}
    fig = lp.plot(back)
    assert len(fig.axes[0].get_lines()) == 3


def test_several_values_of_many_numbered_curves_keep_the_colour_map_and_differ_by_line_style():
    d = lbd.Dataset()
    d.add_axis("n", np.arange(12.0))
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_value("a", np.ones((12, 5)), axes=["n", "t"])
    d.add_value("b", np.ones((12, 5)), axes=["n", "t"])
    fig, ax = rnd.build_figure(d, resolve_spec(d, {"kind": "curve", "values": ["a", "b"], "series": "n"}), Style())
    lines = ax.get_lines()
    assert len(fig.axes) == 2                             # the colour bar of n
    assert [tuple(line.get_color()) for line in lines[:12]] == [tuple(line.get_color()) for line in lines[12:]]
    assert {line.get_linestyle() for line in lines[:12]} == {"-"} and {line.get_linestyle() for line in lines[12:]} == {"--"}


# ---- plan 45: a curve looks the same whichever are chosen; an axis' choice may be empty; names that fit --


def test_a_curve_keeps_its_look_whichever_are_chosen():
    d = models_and_hfss()

    def looks(values, select=None):
        spec = resolve_spec(d, {"kind": "curve", "values": values, "series": "model", **({"select": select} if select else {})})
        _, ax = styled(d, spec)
        return {line.get_label(): (mcolors.to_hex(line.get_color()), line.get_linestyle()) for line in ax.get_lines()}

    for values in (["Z0"], ["Z0", "Z0_hfss"]):
        every, one = looks(values), looks(values, {"model": [2]})
        assert set(one) < set(every) and all(every[k] == v for k, v in one.items())


def test_one_axis_may_have_no_curve_chosen_while_another_curve_is_drawn():
    d = models_and_hfss()
    both = {"kind": "curve", "values": ["Z0", "Z0_hfss"], "series": "model"}
    _, ax = rnd.build_figure(d, resolve_spec(d, {**both, "select": {"model": []}}), Style())
    assert [line.get_label() for line in ax.get_lines()] == ["Z0 (HFSS), HFSS case = PEC", "Z0 (HFSS), HFSS case = Nb"]
    _, ax = rnd.build_figure(d, resolve_spec(d, {**both, "series_of": {"Z0_hfss": "none"}, "select": {"model": []}}), Style())
    assert len(ax.get_lines()) == 1
    for select in ({"model": [], "case": []},):
        with pytest.raises(rnd.RenderError, match="choose at least one"):
            resolve_spec(d, {**both, "select": select})
    with pytest.raises(rnd.RenderError, match="choose at least one"):
        resolve_spec(d, {"kind": "curve", "values": ["Z0"], "select": {"model": []}})


def long_names(n, cases=None):
    d = lbd.Dataset()
    d.add_axis("W", np.linspace(0, 1, 5), unit="m", label="Width")
    d.add_axis("model", np.arange(n), elements=[f"Model of the long name {k} (normal)" for k in range(n)], label="Model")
    d.add_value("Z", np.outer(np.arange(n) + 1.0, np.linspace(5, 1, 5)), axes=["model", "W"], unit="Ohm")
    return d


def test_long_names_under_a_horizontal_axis_are_slanted_and_do_not_touch():
    d = long_names(8)
    spec = resolve_spec(d, {"kind": "curve", "x": "model", "series": "none"})
    fig, ax = styled(d, spec)
    fig.canvas.draw()
    labels = [t for t in ax.get_xticklabels() if t.get_text()]
    assert {t.get_rotation() for t in labels} == {float(rnd.NAMES_SLANT)} and all(t.get_text().endswith("…") for t in labels)
    own = {"kind": "curve", "x": "model", "series": "none", "axes": {"xticks": [0, 4]}}   # the view's own ticks stay level
    _, ax = styled(d, resolve_spec(d, own))
    assert {t.get_rotation() for t in ax.get_xticklabels()} == {0.0}
    short = models_and_hfss()                                 # names with room stay level
    _, ax = styled(short, resolve_spec(short, {"kind": "curve", "x": "model", "series": "none"}))
    assert {t.get_rotation() for t in ax.get_xticklabels()} == {0.0}


def test_which_names_fit_under_an_axis():
    assert rnd.names_fit([0, 1, 2], [20, 20, 20], 9, 200) == (False, 1)
    assert rnd.names_fit([0, 1, 2], [120, 20, 20], 9, 200) == (True, 1)
    slanted, step = rnd.names_fit(range(15), [120] * 15, 9, 100)     # not even slanted: every k-th
    assert slanted and step > 1


@pytest.mark.parametrize("n", range(1, 9))
def test_the_plot_keeps_its_room_beside_any_number_of_long_names(n):
    """Two curves of long names left the plot half the figure's width; one, or seven, didn't."""
    d = long_names(8)
    spec = resolve_spec(d, {"kind": "curve", "series": "model", "select": {"model": list(range(n))}})
    fig, ax = styled(d, spec)
    fig.canvas.draw()
    box, legend = ax.get_window_extent(), ax.get_legend()
    assert ax.get_position().width > 0.6 and len(legend.get_texts()) == n
    within = legend.get_window_extent()
    assert within.x0 >= box.x0 - 1 and within.x1 <= box.x1 + 1 and within.y0 >= box.y0 - 1


def test_a_legend_of_many_long_names_fits_the_figure_or_is_left_out_with_a_note():
    d = long_names(8)
    fig, ax = styled(d, resolve_spec(d, {"kind": "curve", "series": "model"}))
    names = [t.get_text() for t in ax.get_legend().get_texts()]
    assert len(names) == 8 and all(t.startswith("Model of the long") and t.endswith("…") for t in names)
    fig.canvas.draw()
    assert ax.get_position().width > 0.6                      # the plot keeps its room
    many = long_names(18)
    with pytest.warns(rnd.RenderWarning, match="18 names of the curves don't fit"):
        _, ax = styled(many, resolve_spec(many, {"kind": "curve", "series": "model"}))
    assert ax.get_legend() is None


def test_each_curve_has_the_colour_the_colour_bar_gives_its_number():
    from matplotlib import colormaps
    from matplotlib.colors import to_rgba

    numbers = np.array([1.0, 2, 3, 4, 5, 6, 7, 8, 100])              # far from evenly spaced
    d = lbd.Dataset(title="t")
    d.add_axis("p", numbers)
    d.add_axis("x", np.arange(3.0))
    d.add_value("y", np.ones((9, 3)), axes=["p", "x"])
    fig = lp.plot(d, kind="curve", x="x", series="p")
    cmap = colormaps[lp.Style().rc("image.cmap")]
    for line, number in zip(fig.axes[0].get_lines(), numbers):
        assert to_rgba(line.get_color()) == pytest.approx(cmap((number - 1) / 99))


@pytest.mark.parametrize("call", [
    {"method": "text", "args": [0, 0, "a"], "kwargs": {"usetex": True}},
    {"method": "annotate", "args": ["a", [0, 0]], "kwargs": {"usetex": True}},
    {"method": "text", "args": [0, 0, "a", {"usetex": True}]},
    {"method": "text", "args": [0, 0, "a"], "kwargs": {"fontdict": {"usetex": True}}},
])
def test_a_view_cant_start_latex(call):
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(3.0))
    d.add_value("y", np.ones(3), axes="x")
    with pytest.raises(rnd.RenderError, match="LaTeX"):
        lp.plot(d, kind="curve", calls=[call])
