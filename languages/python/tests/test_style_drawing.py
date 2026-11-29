"""A version-4 style reaches the drawing (plan 28a §3): rcParams from matplotlib's own defaults,
the calls' arguments (`kwargs`), LBD's own choices (`lbd`)."""

import matplotlib
import numpy as np
import pytest

import lbd
import lbd.plot as lp


def two_units() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("V", 2 + np.sin(t), axes="t", unit="V", label="Voltage")
    d.add_value("I", (2 + np.cos(t)) * 1e-3, axes="t", unit="A", label="Current")
    return d


def test_a_session_style_and_the_computers_rcparams_dont_reach_a_figure():
    """D8 / the review's S10: lp.plot draws from rcParamsDefault with the style over it."""
    with matplotlib.rc_context({"axes.labelcolor": "red", "xtick.major.pad": 12, "lines.linewidth": 5}):
        fig = lp.plot(two_units(), "curve", ["V"], style="default")
        ax = fig.axes[0]
        assert matplotlib.colors.to_hex(ax.xaxis.label.get_color()) == "#000000"
        assert ax.lines[0].get_linewidth() == 1.0                     # the built-in style's
        assert ax.xaxis.get_major_ticks()[0].get_pad() == 3.5        # matplotlib's own default


def test_rcparams_of_the_style_reach_the_figure():
    fig = lp.plot(two_units(), "curve", ["V"], style={"rcparams": {"lines.linewidth": 2.5, "axes.grid": True,
                                                                     "axes.edgecolor": "#ff0000"}})
    ax = fig.axes[0]
    assert ax.lines[0].get_linewidth() == 2.5 and ax.xaxis.get_gridlines()[0].get_visible()
    assert matplotlib.colors.to_hex(ax.spines["left"].get_edgecolor()) == "#ff0000"


def test_the_right_hand_axis_takes_right_lines_and_match_color():
    fig = lp.plot(two_units(), "curve", ["V", "I"], style={"kwargs": {"right_lines": {"linestyle": ":"}}})
    right = lp.right_axis(fig.axes[0])
    assert right.lines[0].get_linestyle() == ":"
    off = lp.plot(two_units(), "curve", ["V", "I"], style={"lbd": {"right_axis": {"match_color": False}}})
    assert matplotlib.colors.to_hex(lp.right_axis(off.axes[0]).yaxis.label.get_color()) == "#000000"


def test_scatter_points_take_the_scatter_arguments():
    x = np.linspace(0, 1, 30)
    fig = lp.quick(x, np.sin(x), kind="scatter", style={"kwargs": {"scatter": {"s": 16, "alpha": 0.25}},
                                                         "rcparams": {"scatter.marker": "s"}})
    pts = fig.axes[0].collections[0]
    assert pts.get_sizes()[0] == 16 and pts.get_alpha() == 0.25


def test_the_colour_bar_takes_its_arguments_and_lbds_choice():
    z = np.arange(12.0).reshape(3, 4)
    fig = lp.quick(np.arange(4.0), np.arange(3.0), z=z, style={"kwargs": {"colorbar": {"extend": "both"}}})
    bars = [a for a in fig.axes if hasattr(a, "_colorbar")]
    assert len(bars) == 1 and bars[0]._colorbar.extend == "both"
    fig = lp.quick(np.arange(4.0), np.arange(3.0), z=z, style={"lbd": {"colorbar": {"visible": False}}})
    assert not [a for a in fig.axes if hasattr(a, "_colorbar")]


@pytest.mark.parametrize("loc, on", [("outside right upper", "figure"), ("outside upper center", "figure")])
def test_a_legend_beside_the_plot_is_a_figure_legend(loc, on):
    fig = lp.plot(two_units(), "curve", ["V", "I"], style={"kwargs": {"legend": {"loc": loc}}})
    assert len(fig.legends) == 1 and fig.axes[0].get_legend() is None


def test_a_null_legend_loc_is_the_axes_legend_at_legend_loc():
    """28a: kwargs.legend.loc null over a place beside the plot: the Axes legend at legend.loc."""
    from lbd.plot.render import legend_place
    from lbd.plot.style import from_dict

    beside = from_dict({"kwargs": {"legend": {"loc": "outside right upper"}}}).model_dump(mode="json")
    style = from_dict({"kwargs": {"legend": {"loc": None}}, "rcparams": {"legend.loc": "upper left"}}, base=beside)
    assert legend_place(style, 2) == ("axes", {})
    fig = lp.plot(two_units(), "curve", ["V", "I"], style=style)
    assert not fig.legends and fig.axes[0].get_legend() is not None
    assert fig.axes[0].get_legend()._loc == 2                     # matplotlib's code of "upper left"


def test_legend_arguments_reach_the_legend():
    fig = lp.plot(two_units(), "curve", ["V", "I"],
                  style={"kwargs": {"legend": {"title": "Both"}}, "rcparams": {"legend.loc": "lower left"}})
    legend = fig.axes[0].get_legend()
    assert legend.get_title().get_text() == "Both"
