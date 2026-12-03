"""The built-in sample figures (plan 21.4): made-up data to check a style with, drawn by
`lp.preview` and by LBD Viewer's Styles page."""

import io
import warnings

import matplotlib
import pytest

matplotlib.use("Agg")

import lbd.plot as lp  # noqa: E402
from lbd.plot import samples  # noqa: E402


def svg(fig) -> bytes:
    buf = io.BytesIO()
    with matplotlib.rc_context({"svg.hashsalt": "lbd"}):          # matplotlib's ids, else random
        fig.savefig(buf, format="svg", metadata={"Date": None})
    matplotlib.pyplot.close(fig)
    return buf.getvalue()


def test_the_samples_and_what_they_show():
    assert samples.names() == ["curves", "map", "scatter", "two_axes", "matrix", "bars", "bars3d"]
    assert [s["title"] for s in samples.describe()] == ["Curves", "Heat map", "Scatter", "Two axes", "Matrix", "Bars", "3D bars"]
    assert all(s["shows"] for s in samples.describe())


def test_every_plot_type_a_figure_draws_has_a_sample():
    """Plan 32 item 4: the Styles page can show a style on every plot type of the Figure page. A
    histogram isn't drawn in figures (it counts the values: Explore only), so it has none; a new
    plot type without a sample fails here."""
    from lbd.plot import kinds, render

    with pytest.raises(render.RenderError, match="histograms aren't drawn in figures"):
        render.figure_spec(samples.sample("curves"), {"kind": "histogram"})
    in_figures = set(kinds.KINDS) - {"histogram"}
    shown = {samples.sample(n).plot["kind"] for n in samples.names()}
    assert in_figures <= shown, f"plot types without a sample: {sorted(in_figures - shown)}"


@pytest.mark.parametrize("name", samples.names())
@pytest.mark.parametrize("preset", sorted(lp.BUILTIN_PRESETS))
def test_each_sample_draws_with_every_built_in_preset_the_same_every_time(name, preset):
    with warnings.catch_warnings():
        warnings.simplefilter("error")                             # nothing to note: they draw as made
        first = svg(lp.preview(preset, sample=name))
        assert svg(lp.preview(preset, sample=name)) == first


def test_built_in_style_and_what_each_sample_shows():
    fig = lp.preview(lp.Style(), sample="curves")
    ax = fig.axes[0]
    assert len(ax.get_lines()) == 4 and ax.get_legend() is not None
    assert ax.get_xlabel() == "Time (s)" and ax.get_title() == "Curves"
    fig = lp.preview(sample="map")
    assert len(fig.axes) == 2                                       # the map and its colour bar
    fig = lp.preview(sample="scatter")
    assert len(fig.axes[0].get_legend().get_texts()) == 3
    fig = lp.preview(sample="two_axes")
    assert lp.right_axis(fig.axes[0]) is not None


def test_the_style_is_used_and_the_size_follows_it():
    fig = lp.preview({"rcparams": {"figure.figsize": [120 / 25.4, 60 / 25.4]}})
    w, h = fig.get_size_inches()
    assert round(w * 25.4) == 120 and round(h * 25.4) == 60


def test_an_unknown_sample_lists_the_samples():
    with pytest.raises(ValueError, match="curves, map, scatter, two_axes"):
        lp.preview(sample="nothing")
