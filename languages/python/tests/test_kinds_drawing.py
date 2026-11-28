"""The other plot types under plan 28a (lane A): scatter, bars, 3D bars, matrix, group map and
histogram draw the file's numbers with the unit prefix on their tick labels (D1), take the view's
groups by matplotlib's rules, and refuse what their drawing sets itself (§3), in words."""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402

import lbd  # noqa: E402
from lbd.plot import kinds, render, ticks  # noqa: E402
from lbd.plot.render import RenderError, RenderWarning  # noqa: E402
from lbd.plot.style import Style  # noqa: E402


def figure(d, style=None, **spec):
    resolved = render.resolve_spec(d, spec, warn_unused=False)
    fig, ax = render.build_figure(d, resolved, style or Style())
    FigureCanvasAgg(fig).draw()
    return fig, ax


def tick_texts(axis):
    return [t.get_text() for t in axis.get_ticklabels() if t.get_text()]


def iq_points():
    d = lbd.Dataset(title="t")
    d.add_axis("shot", np.arange(50.0))
    rng = np.random.default_rng(1)
    d.add_value("x", rng.normal(5e-3, 1e-3, 50), axes="shot", unit="V", label="X")
    d.add_value("f", rng.normal(7e9, 1e6, 50), axes="shot", unit="Hz", label="Frequency")
    d.add_value("c", np.linspace(1e-3, 2e-3, 50), axes="shot", unit="A", label="Current")
    return d


def matrix_on_hz():
    d = lbd.Dataset(title="t")
    d.add_axis("f", [4.5e9, 4.55e9, 4.6e9], unit="Hz", label="Frequency")
    d.add_axis("p", [-20.0, -10.0], unit="dBm", label="Power")
    d.add_value("s", np.arange(6.0).reshape(2, 3) * 1e-3, axes=["p", "f"], unit="V", label="Signal")
    return d


def two_states():
    d = lbd.Dataset(title="t")
    d.add_axis("state", [0.0, 1.0, 2.0], elements=["g", "e", "f"])
    d.add_axis("run", [0.0, 1.0])
    d.add_value("v", np.array([[1.0, 2.0, 3.0], [2.0, 3.0, 1.0]]) * 1e-3, axes=["run", "state"], unit="V", label="Level")
    d.add_value("one", [0.5e-3, 0.7e-3, 0.2e-3], axes="state", unit="V", label="One")
    d.add_value("amps", [1e-3, 3e-3, 2e-3], axes="state", unit="A", label="Current")
    return d


# ---- D1: the file's numbers, the unit prefix on the tick labels ------------------------------


def test_scatter_draws_the_files_numbers_with_the_prefix_on_the_labels():
    fig, ax = figure(iq_points(), kind="scatter", values="x", x="f", color="none")
    x, y = ax.collections[0].get_offsets().T
    assert 6.9e9 < x.mean() < 7.1e9 and 4e-3 < y.mean() < 6e-3          # Hz and V, as stored
    assert "(GHz)" in ax.get_xlabel() and "(mV)" in ax.get_ylabel()
    assert isinstance(ax.xaxis.get_major_formatter(), ticks.PrefixFormatter)
    assert all(abs(float(t.replace("−", "-"))) < 10 for t in tick_texts(ax.yaxis))     # mV numbers, not 0.005


def test_scatter_limits_and_calls_are_in_the_files_numbers():
    fig, ax = figure(iq_points(), kind="scatter", values="x", x="f", color="none",
                     axes={"xlim": [6.99e9, 7.01e9]}, calls=[{"method": "axhline", "args": [5e-3]}])
    assert ax.get_xlim() == pytest.approx((6.99e9, 7.01e9))
    assert ax.lines[-1].get_ydata()[0] == 5e-3


def test_scatter_colours_by_numbers_show_their_prefix_and_take_the_views_mappable():
    fig, ax = figure(iq_points(), kind="scatter", values="x", x="f", color="c",
                     mappable={"clim": [1e-3, 1.5e-3], "cmap": "magma", "alpha": 0.3})
    points = ax.collections[0]
    assert points.get_clim() == pytest.approx((1e-3, 1.5e-3)) and points.cmap.name == "magma"
    assert points.get_alpha() == 0.3
    bar = next(a for a in fig.axes if getattr(a, "_colorbar", None) is not None)._colorbar
    assert "(mA)" in bar.ax.get_ylabel() and isinstance(bar.formatter, ticks.PrefixFormatter)


def test_scatter_mappable_without_colours_by_numbers_says_so():
    with pytest.warns(RenderWarning, match="mappable .* isn't used"):
        figure(iq_points(), kind="scatter", values="x", x="f", color="none", mappable={"cmap": "magma"})


def test_scatter_own_choices_are_checked():
    with pytest.raises(RenderError, match="sides must be true or false"):
        render.resolve_spec(iq_points(), {"kind": "scatter", "values": "x", "x": "f", "lbd": {"scatter": {"sides": "yes"}}})
    with pytest.raises(RenderError, match="'dots' is not a choice of Scatter"):
        render.resolve_spec(iq_points(), {"kind": "scatter", "values": "x", "x": "f", "lbd": {"scatter": {"dots": 1}}})


def test_scatter_sides_with_equal_axes_keep_them_equal():
    fig, ax = figure(iq_points(), kind="scatter", values="x", x="c", color="none", lbd={"scatter": {"sides": True}},
                     axes={"aspect": "equal", "adjustable": "datalim"})
    box = ax.get_window_extent()
    assert box.width / np.ptp(ax.get_xlim()) == pytest.approx(box.height / np.ptp(ax.get_ylim()), rel=0.01)


def test_the_matrix_numeric_axes_get_the_prefix_formatters():
    """A Hz axis shows GHz, not 4.5e+09 (plan 27's mock data, plan 28a lane A)."""
    fig, ax = figure(matrix_on_hz(), kind="matrix", values="s", x="f", y="p")
    assert tick_texts(ax.xaxis) == ["4.5", "4.55", "4.6"] and ax.get_xlabel() == "Frequency (GHz)"
    assert ax.get_ylabel() == "Power (dBm)"


def test_the_matrix_numeric_axes_follow_a_quantitys_prefix():
    style = Style(quantities={"f": {"prefix": "M"}})
    fig, ax = figure(matrix_on_hz(), style, kind="matrix", values="s", x="f", y="p")
    assert tick_texts(ax.xaxis) == ["4500", "4550", "4600"] and ax.get_xlabel() == "Frequency (MHz)"


def test_the_matrix_colours_are_the_files_numbers_with_their_prefix():
    fig, ax = figure(matrix_on_hz(), kind="matrix", values="s", x="f", y="p")
    mesh = ax.collections[0]
    assert np.nanmax(mesh.get_array()) == pytest.approx(5e-3)
    bar = next(a for a in ax.child_axes if getattr(a, "_colorbar", None) is not None)._colorbar    # (beside: cax=)
    assert "(mV)" in bar.ax.get_ylabel() and isinstance(bar.formatter, ticks.PrefixFormatter)
    texts = [t.get_text() for t in ax.artists[0].texts]                   # the cells' numbers, in mV
    assert "5" in texts and "0.005" not in texts


def test_bars_draw_the_files_numbers_with_the_prefix_on_the_labels():
    fig, ax = figure(two_states(), kind="bars", values="one", x="state")
    heights = [p.get_height() for c in ax.containers for p in c.patches]
    assert heights == pytest.approx([0.5e-3, 0.7e-3, 0.2e-3])
    assert "(µV)" in ax.get_ylabel() and isinstance(ax.yaxis.get_major_formatter(), ticks.PrefixFormatter)


def test_bars_right_axis_shows_its_prefix():
    fig, ax = figure(two_states(), kind="bars", values=["one", "amps"], x="state")
    right = ax.child_axes[0]
    assert "(mA)" in right.get_ylabel() and isinstance(right.yaxis.get_major_formatter(), ticks.PrefixFormatter)


def test_bars_stand_in_the_middle_of_their_slot():
    """A single bar is centred on its group's tick, with its error bar and number (the spike: they
    sat at the left of their slot)."""
    fig, ax = figure(two_states(), kind="bars", values="one", x="state", lbd={"bars": {"numbers": True}})
    bars = [p for c in ax.containers for p in c.patches]
    centres = [p.get_x() + p.get_width() / 2 for p in bars]
    assert centres == pytest.approx(list(ax.get_xticks()))
    numbers = next(a for a in ax.artists if hasattr(a, "texts"))
    assert [t.get_position()[0] for t in numbers.texts] == pytest.approx(centres)


def test_grouped_bars_stand_in_the_middle_of_their_slots():
    fig, ax = figure(two_states(), kind="bars", values="v", x="state", series="run")
    first, second = ([p.get_x() + p.get_width() / 2 for p in c.patches] for c in ax.containers)
    ticks_at = np.asarray(ax.get_xticks())
    assert np.allclose((np.array(first) + np.array(second)) / 2, ticks_at)      # the group around its tick


def test_bars3d_heights_axis_shows_its_prefix():
    d = matrix_on_hz()
    fig = render.build_figure(d, render.resolve_spec(d, {"kind": "bars3d", "values": "s", "x": "f", "y": "p"}), Style())[0]
    FigureCanvasAgg(fig).draw()
    ax = fig.axes[0]
    assert isinstance(ax.zaxis.get_major_formatter(), ticks.PrefixFormatter)
    assert all(abs(float(t.replace("−", "-"))) <= 10 for t in tick_texts(ax.zaxis))      # mV numbers
    assert tick_texts(ax.xaxis) and "GHz" in ax.get_xlabel()


def test_group_map_takes_the_views_mappable():
    sys.path.insert(0, str(Path(__file__).parents[3] / "viewer" / "tests"))
    import mock_values

    d = mock_values.variable_sweep(False)
    fig, ax = figure(d, kind="heatmap", values="S21", mappable={"clim": [0.2, 0.8], "cmap": "magma"})
    mesh = ax.collections[0]
    assert mesh.get_clim() == pytest.approx((0.2, 0.8)) and mesh.cmap.name == "magma"
    assert "(GHz)" in ax.get_xlabel() and ax.get_xlim()[0] > 1e9                       # Hz drawn


# ---- §5 step 6: the bars' legend after the calls -----------------------------------------------


def test_bars_draw_their_legend_after_the_calls():
    """A labelled annotation joins the bars' legend (plan 27's mock look-bars-1)."""
    fig, ax = figure(two_states(), kind="bars", values="v", x="state", series="run",
                     calls=[{"method": "axhline", "args": [2e-3], "kwargs": {"label": "threshold"}}])
    texts = [t.get_text() for t in ax.get_legend().get_texts()]
    assert "threshold" in texts and len(texts) == 3


def test_a_bars_legend_place_from_the_style_is_said_not_used():
    style = Style(kwargs={"legend": {"loc": "outside right upper"}})
    with pytest.warns(RenderWarning, match="kwargs.legend.loc is not used for Bars: bars fill the plot"):
        fig, ax = figure(two_states(), style, kind="bars", values="v", x="state", series="run")
    assert ax.get_legend() is not None and not fig.legends


# ---- §3: what each plot type sets itself ------------------------------------------------------


@pytest.mark.parametrize("kind, data, spec, path", [
    ("matrix", matrix_on_hz, {"x": "f", "y": "p"}, "axes.xlim"),
    ("matrix", matrix_on_hz, {"x": "f", "y": "p"}, "axes.aspect"),
    ("matrix", matrix_on_hz, {"x": "f", "y": "p"}, "kwargs.colorbar.shrink"),
    ("bars3d", matrix_on_hz, {"x": "f", "y": "p"}, "axes.xticks"),
    ("bars3d", matrix_on_hz, {"x": "f", "y": "p"}, "axes.box_aspect"),
    ("bars", two_states, {"x": "state"}, "axes.xlim"),
    ("bars", two_states, {"x": "state"}, "axes.xticklabels"),
])
def test_what_a_plot_type_sets_itself_is_refused_naming_it(kind, data, spec, path):
    group, key = path.split(".", 1)
    value = {"xlim": [0, 1], "aspect": "equal", "xticks": [0, 1], "box_aspect": 1, "xticklabels": ["a", "b"],
             "colorbar.shrink": 0.5}[key]
    view = {group: {key: value}} if group == "axes" else {"kwargs": {"colorbar": {"shrink": value}}}
    if key == "xticklabels":
        view["axes"] = {"xticks": [0, 1], **view["axes"]}
        path = "axes.xticks"                                # (the first of them is named)
    title = kinds.KINDS[kind].title
    values = "s" if kind != "bars" else "one"
    with pytest.raises(RenderError, match=rf"{path} is set by LBD for {title}"):
        render.resolve_spec(data(), {"kind": kind, "values": values, **spec, **view})


def test_a_saved_setting_a_plot_type_sets_itself_is_left_out_with_a_note():
    d = matrix_on_hz()
    d.plot = {"lbd_view": 2, "kind": "matrix", "values": ["s"], "x": "f", "y": "p", "axes": {"xlim": [0, 1], "title": "T"}}
    with pytest.warns(RenderWarning, match="saved view: axes.xlim is set by LBD for Matrix.*left out"):
        out = render.resolve_spec(d, {})
    assert out["axes"] == {"title": "T"}


def test_every_plot_type_declares_what_it_sets_itself():
    """The per-type list (plan 28a §3), for the refusals and the forms."""
    assert "axes.xlim" in kinds.KINDS["matrix"].set_by_lbd and "rcparams.axes.grid" in kinds.KINDS["matrix"].style_set_by_lbd
    assert "axes.xticks" in kinds.KINDS["bars3d"].set_by_lbd and "axes.xticks" in kinds.KINDS["bars"].set_by_lbd
    assert "kwargs.legend.loc" in kinds.KINDS["bars"].style_set_by_lbd
    assert not kinds.KINDS["curve"].set_by_lbd


def test_a_style_colorbar_place_that_a_matrix_cant_use_is_said():
    """With cax= matplotlib ignores shrink, aspect … without a word: LBD says so (F1's finding)."""
    style = Style(kwargs={"colorbar": {"fraction": 0.05, "pad": 0.03, "shrink": 0.5}})
    with pytest.warns(RenderWarning, match="kwargs.colorbar: shrink is not used here"):
        figure(matrix_on_hz(), style, kind="matrix", values="s", x="f", y="p")


def test_calls_on_3d_bars_are_checked_against_axes3d():
    d = matrix_on_hz()
    fig, ax = figure(d, kind="bars3d", values="s", x="f", y="p",
                     calls=[{"method": "text2D", "args": [0.1, 0.9, "note"]}])
    assert any(t.get_text() == "note" for t in ax.texts)
    with pytest.raises(RenderError, match="matplotlib's Axes has no method 'text2D'"):
        render.resolve_spec(d, {"kind": "matrix", "values": "s", "calls": [{"method": "text2D", "args": [0, 0, "x"]}]})


def test_cells_on_a_heat_map_on_a_grid_is_refused():
    d = matrix_on_hz()
    with pytest.raises(RenderError, match="lbd.heatmap.cells chooses how a map of a variable sweep"):
        render.resolve_spec(d, {"kind": "heatmap", "values": "s", "lbd": {"heatmap": {"cells": "rows"}}})
    d.plot = {"lbd_view": 2, "kind": "heatmap", "values": ["s"], "lbd": {"heatmap": {"cells": "rows"}}}
    with pytest.warns(RenderWarning, match="saved view: lbd.heatmap.cells .* left out"):
        out = render.resolve_spec(d, {})
    assert render.own_choices(out, "heatmap") == {}


@pytest.mark.parametrize("kind, data, spec", [
    ("heatmap", matrix_on_hz, {"values": "s"}),
    ("matrix", matrix_on_hz, {"values": "s"}),
    ("bars", two_states, {"values": "v", "x": "state"}),
    ("scatter", iq_points, {"values": "x", "x": "f"}),
])
def test_a_resolved_spec_sent_back_is_taken_slices_and_all(kind, data, spec):
    """A page may send the resolved spec back as it got it: its answers (`slices` among them) are
    left out, not refused as unknown settings."""
    d = data()
    resolved = render.resolve_spec(d, {"kind": kind, **spec}, warn_unused=False)
    assert "slices" in resolved
    again = render.resolve_spec(d, resolved, warn_unused=False)
    assert again["slices"] == resolved["slices"] and again["index"] == resolved["index"]


# ---- one home for the right axis; the axes group on every 3D panel ---------------------------


def test_bars_take_the_views_right_axes_label_and_ticks():
    fig, ax = figure(two_states(), kind="bars", values=["one", "amps"], x="state",
                     right_axes={"ylabel": "Drive", "yticks": [0.0, 1e-3, 2e-3, 3e-3], "yticklabels": ["0", "a", "b", "c"]})
    right = ax.child_axes[0]
    assert right.get_ylabel() == "Drive"
    assert list(right.get_yticks()) == pytest.approx([0.0, 1e-3, 2e-3, 3e-3])     # the file's numbers (A)
    assert tick_texts(right.yaxis) == ["0", "a", "b", "c"]


def test_bars_right_axis_range_and_scale_are_set_by_lbd():
    with pytest.raises(RenderError, match="right_axes.ylim is set by LBD for Bars: the right axis follows the left one"):
        render.resolve_spec(two_states(), {"kind": "bars", "values": ["one", "amps"], "x": "state",
                                           "right_axes": {"ylim": [0, 1]}})


def test_bars_of_one_unit_say_right_axes_is_not_used():
    with pytest.warns(RenderWarning, match="right_axes isn't used: this plot has no right-hand axis"):
        figure(two_states(), kind="bars", values="one", x="state", right_axes={"ylabel": "Drive"})


def test_the_axes_group_goes_on_both_panels_of_3d_bars():
    d = lbd.Dataset(title="t")
    d.add_axis("row", [0.0, 1.0])
    d.add_axis("col", [0.0, 1.0])
    d.add_value("rho", np.array([[1 + 2j, 3j], [-3j, 4 - 2j]]), axes=["row", "col"], label="rho")
    resolved = render.resolve_spec(d, {"kind": "bars3d", "values": "rho", "complex": "re_im",
                                       "axes": {"xlabel": "Column", "facecolor": "#eeeeee"}})
    fig, ax = render.build_figure(d, resolved, Style())
    panels = [a for a in fig.axes if a.name == "3d"]
    assert len(panels) == 2
    assert all(p.get_xlabel() == "Column" for p in panels)
    assert all(matplotlib.colors.to_hex(p.get_facecolor()) == "#eeeeee" for p in panels)
