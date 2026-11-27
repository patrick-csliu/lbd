"""The plot type Scatter: the model, the drawing, many points."""

import sys
from pathlib import Path

import matplotlib.colors as mcolors
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pytest

import lbd
from lbd.plot import render as rnd
from lbd.plot import scatter as sc
from lbd.plot.style import Style

sys.path.insert(0, str(Path(__file__).parents[3] / "viewer" / "tests"))
import mock_values  # noqa: E402


def shots():
    return mock_values.single_shot_iq(True)


def model_of(d, **spec):
    resolved = rnd.resolve_spec(d, {"kind": "scatter", **spec}, warn_unused=False)
    return sc.prepare_scatter(d, resolved, Style()), resolved


def test_figures_of_saved_scatter_views_are_unchanged():
    """A view without `all`: every point, but for axes fixed in `index`."""
    d = shots()
    m, spec = model_of(d, values="Q", x="I", color="state")
    assert spec["index"] == {} and "all" not in spec
    assert m.series[0][0].size == d.values["I"].data.size
    assert len(m.groups) == 2 and m.groups[1][1] == "Prepared state = excited"
    fixed, _ = model_of(d, values="Q", x="I", index={"state": 1})
    assert fixed.series[0][0].size == d.values["I"].data[:, 1].size


def test_every_source():
    d = shots()
    q = d.values["Q"].data
    m, _ = model_of(d, values="Q", x="shot", index={"state": 0, "readout_power": 0})
    assert np.allclose(m.series[0][0], np.arange(200.0))
    assert np.allclose(m.series[0][1] / m.yf, q[0, 0])
    assert "Shot" in m.x_label and "Q" in m.y_label
    m, _ = model_of(d, values="Q", x="I", color="none")             # every point, one colour
    assert np.allclose(m.series[0][0] / m.xf, d.values["I"].data.ravel())
    assert "I" in m.x_label and m.equal is False
    m, _ = model_of(d, values="IQ", complex="iq", color="none")
    z = d.values["IQ"].data.ravel()
    assert np.allclose(m.series[0][0] / m.xf, z.real) and np.allclose(m.series[0][1] / m.yf, z.imag)
    assert m.xf == m.yf and "Re I/Q" in m.x_label and "Im I/Q" in m.y_label and m.equal is False   # equal axes only when asked (16.32)


def test_all_and_a_slider():
    d = shots()
    m, spec = model_of(d, values="IQ", complex="iq", all=["shot", "state"], index={"readout_power": 1})
    assert m.series[0][0].size == 2 * 200 and spec["index"] == {"readout_power": 1}
    assert [s["axis"] for s in spec["slices"]] == ["readout_power"]
    assert np.array_equal(np.unique(m.index[0]["readout_power"]), [1])


def test_with_all_every_other_axis_is_a_slider():
    _, spec = model_of(shots(), values="IQ", complex="iq", color="state", all=["shot"])
    assert list(spec["index"]) == ["readout_power"] and spec["all"] == ["shot"]
    _, spec = model_of(shots(), values="Q", x="shot", all=[])
    assert sorted(spec["index"]) == ["readout_power", "state"]


def test_stored_indices_point_back():
    d = shots()
    m, _ = model_of(d, values="Q", x="I", all=["shot", "state"], index={"readout_power": 1})
    ix = m.index[0]
    assert np.allclose(d.values["Q"].data[ix["readout_power"], ix["state"], ix["shot"]], m.series[0][1] / m.yf)


def test_colour_none_axis_value():
    d = shots()
    m, _ = model_of(d, values="IQ", complex="iq", color="none")
    assert m.groups is None and m.cvals is None
    m, _ = model_of(d, values="IQ", complex="iq", color="state")
    assert [g[1] for g in m.groups] == ["Prepared state = ground", "Prepared state = excited"]
    assert m.groups[0][0].sum() == d.values["IQ"].data[:, 0].size
    m, _ = model_of(d, values="Q", x="I", color="shot")           # a long axis: a colour bar
    assert m.groups is None and m.cvals.size == m.series[0][0].size and "Shot" in m.c_label
    m, _ = model_of(d, values="Q", x="shot", color="I")           # a value: a colour bar
    assert m.groups is None and "I" in m.c_label


def test_equal_axes_is_a_choice():
    d = shots()
    assert model_of(d, values="IQ", complex="iq")[0].equal is False
    assert model_of(d, values="Q", x="I", axes={"aspect": "equal", "adjustable": "datalim"})[0].equal is True


def test_a_group_has_its_real_coordinates(tmp_path):
    d = mock_values.variable_sweep(True)
    m, spec = model_of(d, values="S21", complex="abs", x="freq", all=[])
    flat = rnd.flat(d)
    assert spec["index"] == {} and m.series[0][0].size == flat.values["S21"].shape[0]
    assert "point number" not in m.x_label and "Hz" in m.x_label
    assert m.series[0][0].max() != flat.values["S21"].shape[0] - 1


# -- many points -----------------------------------------------------------------------------------

COLOURS = Style().colors


def cloud(n=300_000, lone=True):
    rng = np.random.default_rng(1)
    d = lbd.Dataset()
    d.add_axis("t", np.arange(float(n)))
    x, y = rng.normal(size=n), rng.normal(size=n)
    if lone:
        x[0], y[0] = 40.0, 40.0
    d.add_value("x", x, axes="t")
    d.add_value("y", y, axes="t")
    return d


def counted(model, w=200, h=100, xlim=(-50, 50), ylim=(-50, 50), scales=("linear", "linear")):
    return sc.density(model, xlim, ylim, w, h, scales, COLOURS)


def test_above_the_limit_every_point_is_counted():
    d = cloud()
    m, _ = model_of(d, values="y", x="x")
    found = counted(m)
    assert found.total.sum() == 300_000 and found.total.shape == (100, 200)
    assert found.note == "300,000 points: each pixel shows how many are there"
    assert counted(m, xlim=(0, 50)).total.sum() == ((m.series[0][0] >= 0) & (m.series[0][0] <= 50)).sum()


def test_one_lonely_point_shows():
    m, _ = model_of(cloud(), values="y", x="x")
    found = counted(m)
    picture = sc.density_image(m, found)
    alone = picture[int((40 + 50) / 100 * 100), int((40 + 50) / 100 * 200)]
    assert found.total[90, 180] == 1 and alone[3] >= 0.3
    assert picture[..., 3].max() == 1.0
    assert picture[0, 0, 3] == 0                       # nothing there: nothing drawn


def test_groups_keep_their_colour():
    d = lbd.Dataset()
    d.add_axis("g", [0.0, 1.0], elements=["a", "b"])
    d.add_axis("t", np.arange(1000.0))
    x = np.r_[np.full(1000, -1.0), np.full(1000, 1.0)].reshape(2, 1000)
    d.add_value("x", x, axes=["g", "t"])
    d.add_value("y", np.zeros((2, 1000)), axes=["g", "t"])
    m, _ = model_of(d, values="y", x="x", color="g")
    found = counted(m, 4, 1, (-2, 2), (-1, 1))
    picture = sc.density_image(m, found)
    assert len(found.counts) == 2 and found.total.sum() == 2000
    assert np.allclose(picture[0, 1, :3], mcolors.to_rgb(COLOURS[0]))
    assert np.allclose(picture[0, 3, :3], mcolors.to_rgb(COLOURS[1]))


def test_a_colour_value_is_the_mean_in_the_pixel():
    d = lbd.Dataset()
    d.add_axis("t", np.arange(4.0))
    d.add_value("x", np.array([0.1, 0.2, 0.3, 3.0]), axes="t")
    d.add_value("y", np.zeros(4), axes="t")
    d.add_value("c", np.array([1.0, 2.0, 3.0, 10.0]), axes="t")
    m, _ = model_of(d, values="y", x="x", color="c")
    found = counted(m, 2, 1, (0, 4), (-1, 1))
    assert found.sums[0].tolist() == [6.0, 10.0] and found.total[0].tolist() == [3, 1]


def test_log_axes_bins():
    d = lbd.Dataset()
    d.add_axis("t", np.arange(3.0))
    d.add_value("x", np.array([1.0, 10.0, 100.0]), axes="t")
    d.add_value("y", np.array([1.0, 1.0, 1.0]), axes="t")
    m, _ = model_of(d, values="y", x="x")
    found = counted(m, 3, 1, (1, 1000), (0, 2), ("log", "linear"))
    assert found.total[0].tolist() == [1, 1, 1]


def test_below_the_limit_are_markers():
    d = cloud(1000, lone=False)
    m, spec = model_of(d, values="y", x="x")
    fig = rnd.new_figure(Style())
    ax = fig.add_subplot()
    assert len(sc.draw_scatter(fig, ax, m, d, spec, Style())) == 1 and not ax.images


def test_the_density_picture_draws_with_its_colour_bar():
    d = cloud(1000, lone=False)
    m, spec = model_of(d, values="y", x="x")
    found = counted(m)
    fig = rnd.new_figure(Style())
    ax = fig.add_subplot()
    image, bar = sc.draw_scatter(fig, ax, m, d, spec, Style(), image=sc.density_image(m, found), top=int(found.total.max()))
    assert image in ax.images and bar is not None
    assert fig.axes[1].get_ylabel() == "Points per pixel"


# -- the bins of the histograms beside the plot (plan 26 item 6) ---------------------------------------

def two_clouds(apart="side"):
    """Two clouds of I/Q points as `readout_iq.lbd`'s: beside each other (`side`) or above each other."""
    rng = np.random.default_rng(7)
    centres = np.array([0.6 + 0.2j, -0.1 + 0.2j]) if apart == "side" else np.array([0.2 + 0.6j, 0.2 - 0.1j])
    iq = centres[:, None] + 0.12 * (rng.normal(size=(2, 1500)) + 1j * rng.normal(size=(2, 1500)))
    d = lbd.Dataset()
    d.add_axis("prep", [0.0, 1.0], label="Prepared state")
    d.add_axis("shot", np.arange(1500.0))
    d.add_value("IQ", iq * 1e-3, axes=["prep", "shot"], unit="V", label="Readout")
    return d


def view_of(m):
    """The data's ends, both ways: the view of a whole plot."""
    x = np.concatenate([s[0] for s in m.series])
    y = np.concatenate([s[1] for s in m.series])
    return (float(x.min()), float(x.max())), (float(y.min()), float(y.max()))


def widths(found):
    return [float(np.diff(found[a]["edges"]).mean()) for a in ("x", "y")]


@pytest.mark.parametrize("apart", ["side", "stacked"])
def test_two_separate_clouds_get_bins_alike_on_both_sides(apart):
    """Item 6: each group's own Freedman-Diaconis width, the finest used, so the gap between two
    clouds doesn't widen one side's bins."""
    m, _ = model_of(two_clouds(apart), values="IQ", complex="iq", color="prep")
    xlim, ylim = view_of(m)
    wx, wy = widths(sc.sides(m, xlim, ylim, ("linear", "linear"), COLOURS))
    assert max(wx, wy) / min(wx, wy) < 1.5


def test_one_cloud_gets_the_bins_it_got_before():
    d = lbd.Dataset()
    d.add_axis("t", np.arange(2000.0))
    rng = np.random.default_rng(1)
    d.add_value("x", rng.normal(size=2000), axes="t", unit="V")
    d.add_value("y", rng.normal(size=2000) * 3, axes="t", unit="A")
    m, _ = model_of(d, values="y", x="x")
    xlim, ylim = view_of(m)
    found = sc.sides(m, xlim, ylim, ("linear", "linear"), COLOURS)
    for a, lim in (("x", xlim), ("y", ylim)):
        numbers = m.series[0][0 if a == "x" else 1]
        assert len(found[a]["counts"][0]) == sc.auto_bins(numbers, sc.SIDE_BINS, span=lim)


def test_the_same_unit_gives_the_same_bin_width():
    """Both axes in V: the finer width on both sides, so the two histograms can be compared; in
    other units each side has its own."""
    rng = np.random.default_rng(2)
    for yunit, same in (("V", True), ("A", False)):
        d = lbd.Dataset()
        d.add_axis("t", np.arange(5000.0))
        d.add_value("x", rng.normal(size=5000), axes="t", unit="V")
        d.add_value("y", rng.normal(size=5000) * 0.3, axes="t", unit=yunit)
        m, _ = model_of(d, values="y", x="x")
        xlim, ylim = view_of(m)
        wx, wy = (w / f for w, f in zip(widths(sc.sides(m, xlim, ylim, ("linear", "linear"), COLOURS)), (m.xf, m.yf)))
        assert (wx == pytest.approx(wy, rel=0.05)) == same


@pytest.mark.parametrize("bins", [2, 40, 100])
def test_a_number_of_bins_is_used_on_both_sides(bins):
    m, _ = model_of(two_clouds(), values="IQ", complex="iq", color="prep")
    xlim, ylim = view_of(m)
    found = sc.sides(m, xlim, ylim, ("linear", "linear"), COLOURS, bins=bins)
    assert [len(found[a]["counts"][0]) for a in ("x", "y")] == [bins, bins]


def test_auto_stays_within_2_to_100_bins():
    d = lbd.Dataset()
    d.add_axis("t", np.arange(20000.0))
    rng = np.random.default_rng(4)
    d.add_value("x", np.r_[rng.normal(size=19998) * 1e-3, -50.0, 50.0], axes="t", unit="V")     # one narrow lump, far ends
    d.add_value("y", np.r_[np.zeros(19999), 1.0], axes="t", unit="A")                           # IQR 0: Sturges
    m, _ = model_of(d, values="y", x="x")
    xlim, ylim = view_of(m)
    found = sc.sides(m, xlim, ylim, ("linear", "linear"), COLOURS)
    assert len(found["x"]["counts"][0]) == sc.SIDE_BINS
    assert len(found["y"]["counts"][0]) == int(np.ceil(np.log2(20000) + 1))


def test_bins_counted_from_a_file_are_known_before_the_numbers():
    """Large data: 64 bins each side, or the number chosen; with the same unit the same width."""
    m, _ = model_of(two_clouds(), values="IQ", complex="iq", color="prep")
    assert sc.file_side_bins(m, (0, 2), (0, 1), ("linear", "linear"), "auto") == (64, 32)
    assert sc.file_side_bins(m, (0, 2), (0, 1), ("linear", "linear"), 40) == (40, 40)
    d = lbd.Dataset()
    d.add_axis("t", np.arange(3.0))
    d.add_value("x", np.arange(3.0), axes="t", unit="V")
    d.add_value("y", np.arange(3.0), axes="t", unit="A")
    other, _ = model_of(d, values="y", x="x")
    assert sc.file_side_bins(other, (0, 2), (0, 1), ("linear", "linear"), "auto") == (64, 64)


# -- histograms beside the plot, in a figure -----------------------------------------------------------

def figure(d, **spec):
    resolved = rnd.resolve_spec(d, {"kind": "scatter", **spec}, warn_unused=False)
    fig, ax = rnd.build_figure(d, resolved, Style())
    fig.canvas.draw()
    return fig, ax


def test_sides_share_the_axes():
    fig, ax = figure(shots(), values="Q", x="I", color="state", lbd={"scatter": {"sides": True}})
    top, right = ax.child_axes
    assert top.get_shared_x_axes().joined(top, ax) and right.get_shared_y_axes().joined(right, ax)
    assert top.get_xlim() == ax.get_xlim() and right.get_ylim() == ax.get_ylim()
    assert len(top.patches) == 2 and not top.patches[0].get_fill()


def test_sides_with_one_group_are_bars_of_the_points_in_the_limits():
    d = shots()
    fig, ax = figure(d, values="Q", x="I", color="none", lbd={"scatter": {"sides": True}})
    top = ax.child_axes[0]
    assert len(top.patches) == 1 and top.patches[0].get_fill()
    assert top.patches[0].get_data().values.sum() == d.values["I"].data.size


def test_sides_with_a_colour_bar():
    fig, ax = figure(shots(), values="Q", x="I", color="shot", lbd={"scatter": {"sides": True}})
    assert len(fig.axes) == 2 and fig.axes[1].get_ylabel().startswith("Shot")
    assert len(ax.child_axes) == 2


def test_sides_keep_equal_axes():
    fig, ax = figure(shots(), values="IQ", complex="iq", color="state", lbd={"scatter": {"sides": True}}, axes={"aspect": "equal", "adjustable": "datalim"})
    FigureCanvasAgg(fig).draw()                         # (with the figure's layout)
    box = ax.get_window_extent()
    per_x = box.width / np.ptp(ax.get_xlim())
    assert per_x == pytest.approx(box.height / np.ptp(ax.get_ylim()), rel=0.01)


@pytest.mark.parametrize("fmt", ["svg", "pdf", "png", "jpg"])
def test_sides_in_every_format(fmt):
    data, _ = rnd.render_dataset(shots(), {"kind": "scatter", "values": "Q", "x": "I", "lbd": {"scatter": {"sides": True}}}, Style(), fmt=fmt, figure=False)
    assert len(data) > 1000


def test_the_sides_have_explores_look():
    """The histograms beside a scatter plot are Explore only (plan 20.18): their look is Explore's."""
    d = shots()
    spec = rnd.resolve_spec(d, {"kind": "scatter", "values": "Q", "x": "I", "color": "none", "lbd": {"scatter": {"sides": True}}}, warn_unused=False)
    fig, ax = rnd.build_figure(d, spec, Style())
    assert ax.child_axes[0].patches[0].get_alpha() == sc.SIDES_ALPHA


def test_a_legend_goes_under_the_sides():
    fig, ax = figure(shots(), values="Q", x="I", color="state", lbd={"scatter": {"sides": True}})
    assert ax.get_legend() is None and len(fig.legends) == 1


def test_legend_dots_are_readable_whatever_the_points_size():
    """16.11: tiny points (2.5 pt) still get legend dots of at least 6 pt, so their colour shows;
    the same with the strips beside the plot."""
    from lbd.plot.render import LEGEND_DOT_PT

    import lbd.plot as lp

    style = {"kwargs": {"scatter": {"s": 2.5 ** 2}}}
    for options in ({}, {"sides": True}):
        fig = _explore_plot(shots(), "scatter", "IQ", complex="iq", color="state", style=style, lbd={"scatter": options})
        legend = fig.axes[0].get_legend() or fig.legends[0]
        sizes = [float(np.sqrt(h.get_sizes()[0])) for h in legend.legend_handles]
        assert len(sizes) == 2 and min(sizes) >= LEGEND_DOT_PT


def test_a_new_scatter_starts_as_the_viewer_does():
    """Plan 20.5c: with neither colours nor All chosen, a short axis with names for its points gives
    the colours, the longest other axis goes in whole, the rest are sliders: the same for lp.plot
    and the viewer's pages. An explicit choice wins."""
    d = shots()                                          # IQ(readout_power 5?, state 2 named, shot 200)
    _, spec = model_of(d, values="IQ", complex="iq")
    assert spec["color"] == "state" and spec["all"] == ["shot"]
    assert [s["axis"] for s in spec["slices"]] == ["readout_power"]
    _, spec = model_of(d, values="IQ", complex="iq", color="none", all=[])
    assert spec.get("color") is None and spec["all"] == []
    _, spec = model_of(d, values="Q", x="shot")          # the horizontal axis isn't a candidate
    assert spec["color"] == "state" and spec["all"] == ["readout_power"]
    _, spec = model_of(d, values="IQ", complex="iq", index={})   # an empty index is no choice
    assert spec["color"] == "state"
    saved = shots()
    saved.plot = {"kind": "scatter", "values": ["Q"], "x": "I"}    # a saved scatter view: as it drew
    _, spec = model_of(saved)
    assert spec.get("color") is None and "all" not in spec


def test_a_slider_step_keeps_the_starting_choice():
    """Plan 28 item 2: a slider position of the starting choice's slider (the viewer's slider step)
    keeps its colours and All; an index fixing an axis it colours or draws whole is the older choice."""
    d = shots()
    _, spec = model_of(d, values="IQ", complex="iq", index={"readout_power": 1})
    assert spec["color"] == "state" and spec["all"] == ["shot"] and spec["index"] == {"readout_power": 1}
    _, spec = model_of(d, values="IQ", complex="iq", index={"readout_power": 1, "state": 0})
    assert spec.get("color") is None and "all" not in spec
    assert spec["index"] == {"readout_power": 1, "state": 0}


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
