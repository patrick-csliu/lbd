"""The legend: when it shows (`legend.show`), where it goes (`location`, `anchor`), plan 21.2."""

import json

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot.presets import PresetStore
from lbd.plot.render import RenderError, RenderWarning
from lbd.plot.style import Style, StyleError, StyleWarning, from_dict


def curves(n: int) -> lbd.Dataset:
    """A file with `n` values on one axis: `n` curves in one plot."""
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))
    for i in range(n):
        d.add_value(f"v{i}", np.arange(10.0) * (i + 1), axes="t")
    return d


def legend_of(n: int, **legend):
    fig = lp.plot(curves(n), "curve", [f"v{i}" for i in range(n)], style={"figure": {"axes": {"legend": legend}}})
    return fig.axes[0].get_legend()


# ---- Show: automatic / on / off (21.2d) ----------------------------------------------------------

def test_automatic_is_the_default_and_keeps_the_old_rule():
    assert Style().figure.axes.legend.show == "automatic"
    assert legend_of(1) is None                      # one entry: no legend
    assert legend_of(2) is not None
    assert legend_of(7) is None                      # above max_entries (6)
    assert legend_of(7, max_entries=7) is not None


def test_on_shows_one_entry_and_more_than_max_entries():
    assert [t.get_text() for t in legend_of(1, show="on").get_texts()] == ["v0"]
    assert len(legend_of(8, show="on").get_texts()) == 8


def test_off_never_shows_a_legend():
    assert legend_of(2, show="off") is None


def test_on_without_any_entry_draws_no_empty_legend():
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(5.0))
    d.add_axis("y", np.arange(4.0))
    d.add_value("z", np.arange(20.0).reshape(5, 4), axes=["x", "y"])
    fig = lp.plot(d, "heatmap", "z", style={"figure": {"axes": {"legend": {"show": "on"}}}})
    assert fig.axes[0].get_legend() is None


def test_bars_follow_the_same_rule():
    d = lbd.Dataset(title="t")
    d.add_axis("group", np.arange(3.0))
    d.add_value("a", np.array([1.0, 2.0, 3.0]), axes="group")
    d.add_value("b", np.array([2.0, 1.0, 2.0]), axes="group")
    off = lp.plot(d, "bars", ["a", "b"], style={"figure": {"axes": {"legend": {"show": "off"}}}})
    on = lp.plot(d, "bars", ["a", "b"])
    assert off.axes[0].get_legend() is None and on.axes[0].get_legend() is not None


def test_show_takes_only_its_three_words():
    with pytest.raises(StyleError, match="figure.axes.legend.show"):
        from_dict({"figure": {"axes": {"legend": {"show": "yes"}}}})


def test_old_visible_true_reads_as_automatic_quietly():
    s = from_dict({"figure": {"axes": {"legend": {"visible": True}}}}, unknown="warn")
    assert s.figure.axes.legend.show == "automatic"


def test_old_visible_false_reads_as_off_and_says_so():
    with pytest.warns(StyleWarning, match=r"legend.visible: false is now figure.axes.legend.show: 'off'"):
        s = from_dict({"figure": {"axes": {"legend": {"visible": False}}}}, unknown="warn", where="old.lbd.json")
    assert s.figure.axes.legend.show == "off"


def test_old_visible_with_show_given_too_show_wins():
    with pytest.warns(StyleWarning, match="visible \\(false\\) ignored"):
        s = from_dict({"figure": {"axes": {"legend": {"visible": False, "show": "on"}}}})
    assert s.figure.axes.legend.show == "on"


def test_a_file_saved_by_lbd_2_draws_the_same(tmp_path):
    """Its style_base has the old complete legend {"visible": true, …}: read without a warning."""
    old = Style().model_dump(mode="json")
    legend = old["figure"]["axes"]["legend"]
    legend.pop("show")
    legend["visible"] = True
    d = curves(2)
    d.style_base, d.style_name = old, "old"
    p = tmp_path / "old.lbd"
    d.save(p)
    assert lp.plot(lbd.load(p), "curve", ["v0", "v1"]).axes[0].get_legend() is not None


def test_an_old_preset_is_read_and_saved_the_new_way(tmp_path):
    store = PresetStore(tmp_path)
    (tmp_path / "old.lbd.json").write_text(json.dumps(
        {"lbd_style": 3, "name": "old", "figure": {"axes": {"legend": {"visible": False}}}}), encoding="utf-8")
    with pytest.warns(StyleWarning, match="show: 'off'"):
        assert store.style("old").figure.axes.legend.show == "off"
    stored = store.save("old", {"figure": {"axes": {"legend": {"show": "off"}}}})
    assert stored["figure"]["axes"]["legend"] == {"show": "off"}       # the old key isn't kept beside it


# ---- Position across / up (21.2a) ----------------------------------------------------------------

def anchor_point(legend):
    """The legend's anchor as parts of its axes (0..1 across and up)."""
    ax = legend.axes
    box = legend.get_bbox_to_anchor()
    return tuple(float(v) for v in np.round(ax.transAxes.inverted().transform((box.x0, box.y0)), 6))


def loc_code(name: str) -> int:
    from matplotlib.legend import Legend

    return Legend.codes[name]


def test_the_position_reaches_the_legend_with_its_location_corner():
    legend = legend_of(2, location="lower left", anchor=[0.3, 0.4])
    assert anchor_point(legend) == (0.3, 0.4)
    assert legend._loc == loc_code("lower left")


def test_best_with_a_position_puts_the_upper_right_corner_there():
    legend = legend_of(2, anchor=[0.5, 0.5])
    assert legend._loc == loc_code("upper right") and anchor_point(legend) == (0.5, 0.5)


def test_without_a_position_the_location_places_it():
    legend = legend_of(2, location="lower right")
    assert legend._loc == loc_code("lower right") and anchor_point(legend) == (0.0, 0.0)   # the whole axes


@pytest.mark.parametrize("anchor", [[0.5], [0.5, 0.5, 0.5], ["a", 0.5], [3.0, 0.5], [0.5, float("nan")]])
def test_a_position_is_two_numbers_near_the_plot(anchor):
    with pytest.raises(StyleError, match="figure.axes.legend.anchor"):
        from_dict({"figure": {"axes": {"legend": {"anchor": anchor}}}})


def test_the_position_goes_through_json_and_the_schema():
    s = from_dict({"figure": {"axes": {"legend": {"anchor": [0.25, 1.1]}}}})
    again = from_dict(json.loads(json.dumps(s.model_dump(mode="json"))))
    assert again.figure.axes.legend.anchor == (0.25, 1.1)
    assert Style().figure.axes.legend.anchor is None
    field = Style.model_json_schema()["$defs"]["LegendStyle"]["properties"]["anchor"]
    assert field["x-item-names"] == ["across", "up"]


@pytest.mark.parametrize("method", ["set_bbox_to_anchor", "set_loc"])
def test_legend_calls_doing_the_positions_job_are_refused(method):
    with pytest.raises(RenderError, match="legend position"):
        lp.plot(curves(2), "curve", ["v0", "v1"], annotations=[{"on": "legend", "method": method, "args": ["center"]}])


def test_a_saved_legend_position_call_is_left_out_with_a_warning():
    d = curves(2)
    d.plot = {"kind": "curve", "values": ["v0", "v1"],
              "annotations": [{"on": "legend", "method": "set_bbox_to_anchor", "args": [[0.5, 0.5]]}]}
    with pytest.warns(RenderWarning, match=r"annotations\[0\].*left out"):
        fig = lp.plot(d)
    assert anchor_point(fig.axes[0].get_legend()) == (0.0, 0.0)


@pytest.mark.parametrize("suffix", [".pdf", ".png", ".svg"])
def test_an_export_at_the_real_size_keeps_the_position(tmp_path, suffix):
    style = {"figure": {"axes": {"legend": {"anchor": [0.5, 0.5]}}}}
    fig = lp.plot(curves(2), "curve", ["v0", "v1"], style=style)
    size = tuple(fig.get_size_inches())
    path = tmp_path / f"f{suffix}"
    lp.save(fig, path, style=style)
    assert path.stat().st_size > 0 and tuple(fig.get_size_inches()) == size
    assert anchor_point(fig.axes[0].get_legend()) == (0.5, 0.5)


# ---- Outside the plot (21.2b) ----------------------------------------------------------------------

def two_units() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("V", 2 + np.sin(t), axes="t", unit="V", label="Voltage")
    d.add_value("I", (2 + np.cos(t)) * 1e-3, axes="t", unit="A", label="Current")
    return d


def a_map() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(5.0))
    d.add_axis("y", np.arange(4.0))
    d.add_value("z", np.arange(20.0).reshape(5, 4), axes=["x", "y"])
    return d


MARKS = [{"method": "axvline", "args": [1.0], "kwargs": {"label": "first"}},
         {"method": "axvline", "args": [2.0], "kwargs": {"label": "second"}}]


def outside(fig):
    """The figure's legend (beside the plot), the boxes of everything else drawn and the page, in pixels."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    assert all(ax.get_legend() is None for ax in fig.axes) and len(fig.legends) == 1
    legend = fig.legends[0].get_window_extent(renderer)
    others = [ax.get_tightbbox(renderer) for ax in fig.axes]
    return legend, others, fig.bbox


@pytest.mark.parametrize("case", ["curves", "right axis", "colour bar", "title"])
@pytest.mark.parametrize("where", ["outside right", "outside top"])
def test_a_legend_beside_the_plot_covers_nothing_and_stays_in_the_figure(where, case):
    style = {"figure": {"axes": {"legend": {"location": where}}}}
    if case == "right axis":
        fig = lp.plot(two_units(), "curve", ["V", "I"], style=style)
    elif case == "colour bar":
        fig = lp.plot(a_map(), "heatmap", "z", annotations=MARKS, style=style)
    else:
        fig = lp.plot(curves(3), "curve", ["v0", "v1", "v2"], style=style, **({"title": "A title"} if case == "title" else {}))
    size = tuple(fig.get_size_inches())
    legend, others, page = outside(fig)
    assert page.x0 <= legend.x0 and legend.x1 <= page.x1 + 0.5 and page.y0 <= legend.y0 and legend.y1 <= page.y1 + 0.5
    for box in others:                                   # the plot, a right axis, a colour bar, the title
        if where == "outside right":
            assert legend.x0 >= box.x1 - 0.5
        else:
            assert legend.y0 >= box.y1 - 0.5
    assert tuple(fig.get_size_inches()) == size          # the plot gets smaller, the figure keeps its size


def test_a_legend_above_the_plot_puts_entries_side_by_side():
    fig = lp.plot(curves(6), "curve", [f"v{i}" for i in range(6)],
                  style={"figure": {"axes": {"legend": {"location": "outside top"}}}})
    assert fig.legends[0]._ncols == 4


@pytest.mark.parametrize("where, corner", [("outside right", "upper left"), ("outside top", "lower left")])
def test_a_position_wins_over_the_place_beside_the_plot(where, corner):
    legend = legend_of(2, location=where, anchor=[1.1, 0.5])
    assert legend is not None and legend._loc == loc_code(corner) and anchor_point(legend) == (1.1, 0.5)


def test_the_legend_beside_the_plot_is_made_once_with_a_labelled_annotation():
    fig = lp.plot(curves(2), "curve", ["v0", "v1"], annotations=MARKS[:1],
                  style={"figure": {"axes": {"legend": {"location": "outside right"}}}})
    assert len(fig.legends) == 1 and [t.get_text() for t in fig.legends[0].get_texts()] == ["v0", "v1", "first"]


def test_legend_calls_reach_a_legend_beside_the_plot():
    fig = lp.plot(curves(2), "curve", ["v0", "v1"], annotations=[{"on": "legend", "method": "set_title", "args": ["Values"]}],
                  style={"figure": {"axes": {"legend": {"location": "outside right"}}}})
    assert fig.legends[0].get_title().get_text() == "Values"


@pytest.mark.parametrize("suffix", [".pdf", ".png", ".svg"])
def test_an_export_at_the_real_size_keeps_the_legend_beside_the_plot(tmp_path, suffix):
    style = {"figure": {"axes": {"legend": {"location": "outside right"}}}}
    fig = lp.plot(two_units(), "curve", ["V", "I"], style=style)
    size = tuple(fig.get_size_inches())
    lp.save(fig, tmp_path / f"f{suffix}", style=style)
    assert tuple(fig.get_size_inches()) == size
    legend, others, page = outside(fig)
    assert legend.x1 <= page.x1 + 0.5 and all(legend.x0 >= box.x1 - 0.5 for box in others)


def test_matplotlibs_own_setting_gets_best_for_a_place_beside_the_plot():
    import matplotlib

    rc = from_dict({"figure": {"axes": {"legend": {"location": "outside top"}}}}).to_rcparams()
    assert rc["legend.loc"] == "best"
    with matplotlib.rc_context(rc):                      # matplotlib accepts it
        assert matplotlib.rcParams["legend.loc"] == "best"


# ---- The legend follows each curve's look (plan 26, F-1202 / F-1418) ------------------------------

def power_series() -> lbd.Dataset:
    """Five curves, one per power, like a power sweep: looks saved for curves 0, 2 and 4."""
    d = lbd.Dataset(title="t")
    d.add_axis("power", [-50.0, -40.0, -30.0, -20.0, -10.0], unit="dBm", label="Power")
    d.add_axis("t", np.arange(10.0))
    d.add_value("v", np.arange(50.0).reshape(5, 10), axes=["power", "t"])
    return d


LOOKS = [{"value": "v", "index": 0, "color": "#0072B2", "label": "−50 dBm"},
         {"value": "v", "index": 2, "color": "#D55E00", "linestyle": "--", "label": "−30 dBm"},
         {"value": "v", "index": 4, "color": "#009E73", "linestyle": ":", "marker": "o", "label": "−10 dBm"}]
WIDE = {"max_entries": 6}


def the_legend(fig):
    found = [g for g in [fig.axes[0].get_legend(), *fig.legends] if g is not None]
    assert len(found) == 1
    return found[0]


@pytest.mark.parametrize("where", ["best", "lower right", "outside right", "outside top"])
def test_each_legend_entry_looks_like_its_curve(where):
    from matplotlib.colors import to_hex

    fig = lp.plot(power_series(), "curve", "v", x="t", series="power", curves=LOOKS,
                  style={"figure": {"axes": {"legend": {"location": where, **WIDE}}}})
    legend = the_legend(fig)
    lines = fig.axes[0].lines
    assert [t.get_text() for t in legend.get_texts()] == [ln.get_label() for ln in lines]
    assert [t.get_text() for t in legend.get_texts()][::2] == ["−50 dBm", "−30 dBm", "−10 dBm"]
    for handle, line in zip(legend.legend_handles, lines):
        assert to_hex(handle.get_color()) == to_hex(line.get_color())
        assert handle.get_linestyle() == line.get_linestyle()
        assert handle.get_marker() == line.get_marker()


def test_automatic_colours_are_not_those_the_looks_use():
    from matplotlib.colors import to_hex

    fig = lp.plot(power_series(), "curve", "v", x="t", series="power", curves=LOOKS)
    colours = [to_hex(ln.get_color()) for ln in fig.axes[0].lines]
    assert colours[0] == "#0072b2" and colours[2] == "#d55e00" and colours[4] == "#009e73"
    assert len(set(colours)) == 5                       # no two curves share a colour


@pytest.mark.parametrize("where", ["best", "outside right"])
def test_the_legend_follows_the_looks_on_screen_in_the_export_and_in_lp_plot(where, tmp_path):
    """Rule 2: the Figure page's render, its export and lp.plot + lp.save give the same legend."""
    from lbd.plot.render import render_file

    d = power_series()
    d.plot = {"kind": "curve", "values": ["v"], "x": "t", "series": "power", "curves": LOOKS}
    style = {"figure": {"axes": {"legend": {"location": where, **WIDE}}}}
    path = tmp_path / "s.lbd"
    d.save(path)
    s = from_dict(style)
    screen, _ = render_file(path, None, s, "svg", display=True)
    export, _ = render_file(path, None, s, "svg", display=False)
    own = tmp_path / "own.svg"
    lp.save(lp.plot(path, style=style), own, style=style)
    for svg in (screen.decode(), export.decode(), own.read_text(encoding="utf-8")):
        for text in ("−50 dBm", "−30 dBm", "−10 dBm"):
            assert text in svg
        assert "Power = −30 dBm" not in svg


# ---- A legend at best over the data gets a background (plan 26, F-1420) ----------------------------

def crowded() -> lbd.Dataset:
    """Four curves that fill the whole plot: best finds no free place."""
    d = lbd.Dataset(title="t")
    t = np.linspace(0, 1, 400)
    d.add_axis("t", t)
    rng = np.random.default_rng(4)
    for k in range(4):
        d.add_value(f"v{k}", rng.uniform(0, 1, 400), axes="t", label=f"−3 dB below the passband maximum {k}")
    return d


@pytest.mark.parametrize("suffix", [".svg", ".png", ".pdf"])
def test_a_legend_at_best_over_the_data_gets_a_background(tmp_path, suffix):
    fig = lp.plot(crowded(), "curve", [f"v{k}" for k in range(4)])
    lp.save(fig, tmp_path / f"f{suffix}")
    legend = fig.axes[0].get_legend()
    assert legend.get_frame_on()
    frame = legend.get_frame()
    assert frame.get_facecolor()[:3] == pytest.approx(fig.axes[0].get_facecolor()[:3])


def test_a_legend_at_best_in_a_free_place_stays_without_a_frame(tmp_path):
    fig = lp.plot(curves(2), "curve", ["v0", "v1"])
    lp.save(fig, tmp_path / "f.svg")
    assert not fig.axes[0].get_legend().get_frame_on()


# ---- A legend above the plot fits the figure's width (plan 26, F-1419) -----------------------------

NARROW = {"width_mm": 85, "height_mm": 64, "font": {"family": "Arial", "size_pt": 10}}


@pytest.mark.parametrize("suffix", [".svg", ".png", ".pdf"])
def test_a_legend_above_the_plot_wraps_into_rows_that_fit(tmp_path, suffix):
    style = {"figure": {**NARROW, "axes": {"legend": {"location": "outside top", "max_entries": 6}}}}
    fig = lp.plot(power_series(), "curve", "v", x="t", series="power", style=style)
    lp.save(fig, tmp_path / f"f{suffix}", style=style)
    legend = fig.legends[0]
    box = legend.get_window_extent(fig.canvas.get_renderer())
    assert fig.bbox.x0 - 0.5 <= box.x0 and box.x1 <= fig.bbox.x1 + 0.5   # every entry inside the picture
    assert len(legend.get_texts()) == 5 and legend._ncols < 4


def test_a_legend_entry_wider_than_the_figure_says_so():
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))
    d.add_value("a", np.arange(10.0), axes="t", label="a very long name " * 6)
    d.add_value("b", np.arange(10.0) * 2, axes="t", label="b")
    style = {"figure": {**NARROW, "axes": {"legend": {"location": "outside top"}}}}
    with pytest.warns(RenderWarning, match="The legend is wider than the figure"):
        lp.plot(d, "curve", ["a", "b"], style=style)
