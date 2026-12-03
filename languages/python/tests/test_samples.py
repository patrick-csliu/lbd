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
    assert len(ax.get_lines()) == 4 + 2 and ax.get_legend() is not None   # 4 curves, 2 annotation lines (plan 32 item 5)
    assert len(ax.get_legend().get_texts()) == 4                     # the annotations aren't in the legend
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


def test_the_curves_sample_has_annotations_that_take_the_styles_colours():
    """Plan 32 item 5: a level, a band, a moment, words and an arrow, none with a colour of its own,
    so a style's `lines.color`, `patch.facecolor` and `text.color` show on them, not on the curves."""
    from matplotlib import colors as mcolors

    calls = samples.sample("curves").plot["calls"]
    assert [c["method"] for c in calls] == ["axhline", "axhspan", "axvline", "text", "annotate"]
    assert not any("color" in str(c.get("kwargs", {})) for c in calls)
    style = lp.Style(rcparams={"lines.color": "#ff0000", "patch.facecolor": "#00ff00", "text.color": "#0000ff"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ax = lp.preview(style, sample="curves").axes[0]
    red = mcolors.to_rgba("#ff0000")
    level = [ln for ln in ax.lines if list(ln.get_ydata()) == [0, 0]]
    assert level and mcolors.to_rgba(level[0].get_color()) == red
    curves = [ln for ln in ax.lines if len(ln.get_xdata()) > 2]
    assert curves and all(mcolors.to_rgba(ln.get_color()) != red for ln in curves)
    assert any(mcolors.to_rgba(p.get_facecolor())[:3] == (0.0, 1.0, 0.0) for p in ax.patches)
    assert any(t.get_text() == "mark" and mcolors.to_rgba(t.get_color()) == mcolors.to_rgba("#0000ff") for t in ax.texts)
