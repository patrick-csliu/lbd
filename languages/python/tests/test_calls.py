"""A view's `calls` (matplotlib calls drawn on the plot), their numbers (the file's: plan 28a D1),
one home for each setting, and the matplotlib version recorded with a saved view."""

import warnings

import h5py
import numpy as np
import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, Rectangle  # noqa: E402

import lbd  # noqa: E402
import lbd.plot as lp  # noqa: E402
from lbd.plot import view  # noqa: E402
from lbd.plot.render import RenderError, RenderWarning, check_calls  # noqa: E402


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def sweep():
    d = lbd.Dataset("sweep")
    f = np.linspace(6.99e9, 7.01e9, 101)
    p = np.array([-60.0, -40.0, -20.0])
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.8 * np.exp(-((f[None, :] - 7e9) / 1e6) ** 2) + 0 * p[:, None],
                axes=["power", "freq"], label="|S21|")
    d.add_value("trace", np.cos(np.linspace(0, 6, 101)), axes=["freq"], label="Trace")
    d.add_value("Q", 1.2e5, label="Q")
    return d


# ---- checks -------------------------------------------------------------------------------------


@pytest.mark.parametrize("bad, match", [
    ({"method": "axvlin"}, "no method 'axvlin'; did you mean 'axvline'"),
    ({"method": "get_xlim"}, "can't be called"),
    ({"method": "clear"}, "can't be called"),
    ({"method": "cla"}, "can't be called"),
    ({"method": "_request_autoscale_view"}, "no method"),
    ({"method": "figure.savefig"}, "no method"),
    ({"method": 3}, "method must be text"),
    ({"patch": "Rectangl"}, "no shape 'Rectangl'; did you mean 'Rectangle'"),
    ({"patch": "Patch3D"}, "no shape"),
    ({"patch": 1}, "patch must be text"),
    ({"method": "axvline", "patch": "Rectangle"}, "exactly one"),
    ({"args": [1]}, "exactly one"),
    ({"method": "axvline", "args": 1}, "args must be a list"),
    ({"method": "axvline", "kwargs": [1]}, "kwargs must be an object"),
    ({"method": "axvline", "colour": "red"}, "unknown key"),
    ({"method": "axvline", "kwargs": {"url": "http://x"}}, "reaches outside the figure"),
    ({"mark": "vline", "x": 7e9}, "marks are gone"),
    ("axvline", "must be an object"),
])
def test_bad_calls_are_errors(bad, match):
    with pytest.raises(RenderError, match=match):
        check_calls([bad])


def test_must_be_a_list():
    with pytest.raises(RenderError, match="must be a list"):
        check_calls({"method": "axvline"})


def test_good_calls_pass():
    items = [{"method": "axvline", "args": [7e9]}, {"method": "tick_params", "kwargs": {"direction": "out"}},
             {"patch": "Rectangle", "args": [[0, 0], 1, 1], "kwargs": {"fill": False}},
             {"method": "set_major_formatter", "args": ["{x:.0f}"], "on": "xaxis"}]
    assert check_calls(items) == items


@pytest.mark.parametrize("call, home", [
    ({"method": "set_xlim"}, "axes.xlim"), ({"method": "set_title"}, "axes.title"),
    ({"method": "set_xscale"}, "axes.xscale"), ({"method": "semilogx"}, "axes.xscale"),
    ({"method": "loglog"}, "axes.xscale"), ({"method": "set_aspect"}, "axes.aspect"),
    ({"method": "axis"}, "axes.xlim"), ({"method": "margins"}, "axes.xmargin"),
    ({"method": "invert_xaxis"}, "axes.xlim"), ({"method": "set_xbound"}, "axes.xlim"),
    ({"method": "legend"}, "the style's legend"), ({"method": "twinx"}, "right"),
    ({"method": "view_init"}, "kwargs.view_init"), ({"method": "set_prop_cycle"}, "axes.prop_cycle"),
    ({"method": "set", "kwargs": {"xlim": [0, 1]}}, "axes group"),
    ({"method": "set_ticks", "on": "xaxis"}, "axes.xticks"), ({"method": "set_label_text", "on": "yaxis"}, "axes.ylabel"),
    ({"method": "set_ylim", "on": "right_axes"}, "right_axes.ylim"),
    ({"method": "set_xlim", "on": "right_axes"}, "axes.xlim"),           # (the right axis shares x: closes a gap)
    ({"method": "set_label", "on": "colorbar"}, "kwargs.colorbar.label"),
    ({"method": "set_ticks", "on": "colorbar"}, "kwargs.colorbar.ticks"),
    ({"method": "set_loc", "on": "legend"}, "legend.loc"),
])
def test_a_call_doing_a_groups_job_is_refused_naming_it(call, home):
    with pytest.raises(RenderError, match="one home") as e:
        check_calls([call])
    assert home in str(e.value)


def test_call_words_offer_no_refused_method():
    words = lp.render.call_words()
    assert "axvline" in words["methods"]["axes"] and "set_xlim" not in words["methods"]["axes"]
    assert "set_ticks" not in words["methods"]["xaxis"] and "set_major_formatter" in words["methods"]["xaxis"]
    assert "Rectangle" in words["patches"] and "marks" not in words


# ---- drawing: in the file's numbers ----------------------------------------------------------


def test_calls_are_in_the_files_numbers_whatever_the_prefix_shown():
    """D1: an axvline at 7e9 is at 7 GHz on an axis showing GHz, and stays there with a fixed MHz."""
    for style in (None, {"quantities": {"freq": {"prefix": "M"}}}):
        fig = lp.plot(sweep(), "curve", "trace", style=style, calls=[
            {"method": "axvline", "args": [7e9], "kwargs": {"ls": ":"}},
            {"method": "axhspan", "args": [-0.5, 0.5], "kwargs": {"alpha": 0.1}},
            {"method": "text", "args": [6.995e9, 0.8, "$T_2^*$ = 12 µs"]},
            {"method": "annotate", "args": ["dip"], "kwargs": {"xy": [7e9, 0], "xytext": [0.1, 0.9],
                                                               "textcoords": "axes fraction",
                                                               "arrowprops": {"arrowstyle": "->"}}},
        ])
        ax = fig.axes[0]
        texts = [t.get_text() for t in ax.texts]
        assert "$T_2^*$ = 12 µs" in texts and "dip" in texts
        assert any(list(line.get_xdata()) == [7e9, 7e9] for line in ax.lines)
        assert ax.get_legend() is None                    # one curve, no labelled call


def test_no_note_about_prefixes_any_more():
    """The calls don't move with the prefix (D1), so nothing is said about it."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        lp.plot(sweep(), "curve", "trace", calls=[{"method": "axvline", "args": [7e9]}])


def test_calls_widen_the_automatic_range_as_matplotlibs_do():
    """Plan 26's open question, answered by rule 1: a mark outside the drawn values widens it."""
    fig = lp.plot(sweep(), "curve", "trace", calls=[{"method": "axhline", "args": [3.0]}])
    fig.canvas.draw()
    assert fig.axes[0].get_ylim()[1] >= 3.0


def test_a_labelled_call_joins_the_legend():
    fig = lp.plot(sweep(), "curve", "trace", calls=[
        {"method": "plot", "args": [[7e9], [1]], "kwargs": {"marker": "o", "ls": "", "label": "peak"}}])
    labels = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert labels == ["Trace", "peak"]


@pytest.mark.parametrize("kind, values", [("curve", "trace"), ("heatmap", "S21")])
def test_patches_on_curves_and_maps(kind, values):
    fig = lp.plot(sweep(), kind, values, calls=[
        {"patch": "Rectangle", "args": [[6.995e9, -50], 1e7, 20], "kwargs": {"fill": False}},
        {"patch": "Ellipse", "args": [[7e9, -40], 4e6, 10]}])
    kinds = [type(p) for p in fig.axes[0].patches]
    assert Rectangle in kinds and Ellipse in kinds


def test_matplotlib_errors_name_the_call():
    with pytest.raises(RenderError, match=r"calls\[1\] \(axvline\): AttributeError"):
        lp.plot(sweep(), "curve", "trace", calls=[
            {"method": "axvline", "args": [7e9]},
            {"method": "axvline", "args": [7e9], "kwargs": {"colour_typo": "red"}}])
    with pytest.raises(RenderError, match=r"calls\[0\] \(Rectangle\)"):
        lp.plot(sweep(), "curve", "trace", calls=[{"patch": "Rectangle", "args": [1]}])


def test_error_mentions_a_different_matplotlib_version():
    d = sweep()
    d.matplotlib = "1.0.0"
    with pytest.raises(RenderError, match="saved with matplotlib 1.0.0"):
        lp.plot(d, "curve", "trace", calls=[{"method": "axvline", "kwargs": {"nope": 1}}])


def test_an_axis_whose_formatter_a_call_replaced_shows_the_stored_unit():
    """§5 step 5: a set_major_formatter call writes the file's numbers, so the automatic label
    shows the stored unit (Hz), not GHz; a typed label stays as typed."""
    fig = lp.plot(sweep(), "curve", "trace", calls=[{"method": "set_major_formatter", "args": ["{x:.3g}"],
                                                       "on": "xaxis"}])
    assert fig.axes[0].get_xlabel() == "Frequency (Hz)"
    fig = lp.plot(sweep(), "curve", "trace", axes={"xlabel": "f"},
                  calls=[{"method": "set_major_formatter", "args": ["{x:.3g}"], "on": "xaxis"}])
    assert fig.axes[0].get_xlabel() == "f"
    fig = lp.plot(sweep(), "curve", "trace", calls=[{"method": "ticklabel_format", "kwargs": {"useOffset": True}}])
    assert fig.axes[0].get_xlabel() == "Frequency (GHz)"        # matplotlib's own formatter class: works as on any axis


# ---- saved view ---------------------------------------------------------------------------------


def test_saved_calls_are_drawn(tmp_path):
    p = tmp_path / "s.lbd"
    sweep().save(p)
    calls = [{"method": "axvline", "args": [7e9]}]
    lbd.set_plot(p, spec={"kind": "curve", "values": ["trace"], "calls": calls})
    assert lbd.load(p).plot["calls"] == calls
    fig = lp.plot(p)
    assert any(list(line.get_xdata()) == [7e9, 7e9] for line in fig.axes[0].lines)


def test_broken_saved_calls_warn_and_are_left_out(tmp_path):
    p = tmp_path / "s.lbd"
    d = sweep()
    d.plot = {"kind": "curve", "values": ["trace"], "calls": [{"method": "axvline", "args": [7e9]},
                                                               {"method": "no_such_method"}]}
    d.save(p)
    with pytest.warns(RenderWarning, match=r"saved view: calls\[1\]: .*no_such_method.*left out"):
        fig = lp.plot(p)
    assert any(list(line.get_xdata()) == [7e9, 7e9] for line in fig.axes[0].lines)


def test_explicit_empty_list_overrides_the_saved_one(tmp_path):
    p = tmp_path / "s.lbd"
    d = sweep()
    d.plot = {"kind": "curve", "values": ["trace"], "calls": [{"method": "axvline", "args": [7e9]}]}
    d.save(p)
    fig = lp.plot(p, calls=[])
    assert len(fig.axes[0].lines) == 1


@pytest.mark.parametrize("bad", ["axvline", [1], {"method": "axvline"}])
def test_files_only_take_a_list_of_objects(tmp_path, bad):
    with pytest.raises(lbd.LBDError, match="calls must be a list"):
        lbd.set_plot(tmp_path / "x.lbd", spec={"calls": bad})


# ---- matplotlib version -----------------------------------------------------------------------


def test_version_written_with_the_saved_view(tmp_path):
    p = tmp_path / "s.lbd"
    d = sweep()
    d.save(p)
    assert lbd.load(p).matplotlib is None                 # no saved view: no version
    lbd.set_plot(p, spec={"kind": "curve"})
    assert lbd.load(p).matplotlib == matplotlib.__version__
    lbd.set_plot(p, spec=None)                            # the view removed: the group goes too
    with h5py.File(p) as f:
        assert "plot" not in f
    d.style_name = "thesis"
    with pytest.warns(lbd.LBDWarning, match="changed since it was loaded"):   # set_plot changed it (plan 24)
        p = d.save(p)
    assert lbd.load(p).matplotlib == matplotlib.__version__


def test_version_kept_when_matplotlib_is_missing(tmp_path, monkeypatch):
    import lbd.io

    p = tmp_path / "s.lbd"
    d = sweep()
    d.plot = {"kind": "curve"}
    d.matplotlib = "3.0.0"
    monkeypatch.setattr(lbd.io, "_matplotlib_version", lambda: None)
    d.save(p)
    assert lbd.load(p).matplotlib == "3.0.0"


# ---- the docs (lane H rewrites the page; these say what it must hold) ---------------------------


def _docs_page():
    from pathlib import Path

    return (Path(__file__).parents[3] / "docs" / "styles" / "plot-settings.md").read_text(encoding="utf-8")


def test_the_docs_name_every_call_that_a_group_does():
    """The 'One home for each setting' rule names every hand-listed refused method (view.CALL_HOMES)."""
    page = _docs_page()
    rule = page[page.index("*One home for each setting*"):]
    rule = rule[:rule.index("\n- *", 5)]
    for _target, method in view.CALL_HOMES:
        assert f"`{method}`" in rule, method


# ---- texts of calls -----------------------------------------------------------------------------


def a_map():
    d = lbd.Dataset("map")
    d.add_axis("flux", np.linspace(-1, 1, 21), label="Flux")
    d.add_axis("freq", np.linspace(4e9, 6e9, 31), unit="Hz", label="Frequency")
    d.add_value("amp", np.random.default_rng(5).uniform(size=(21, 31)) * 1e-3, axes=["flux", "freq"], unit="V")
    return d


def plot_width(fig, tmp_path):
    lp.save(fig, tmp_path / "f.svg", style=lp.Style())
    return fig.axes[0].get_position().width


def test_a_long_call_text_doesnt_squeeze_the_plot_and_is_noted(tmp_path):
    """Plan 26, F-1226: constrained layout made room for text running off the right, so the map
    became a thin strip; now the text takes no room, and a note says it is cut off."""
    spec = dict(x="freq", y="flux", style=lp.Style())
    plain = plot_width(lp.plot(a_map(), "heatmap", "amp", **spec), tmp_path)
    arrow = [{"method": "annotate", "args": ["peak 500 mV (5 GHz, flux -0.5) and a long remark"],
              "kwargs": {"xy": [5e9, 0.0], "xytext": [5.9e9, 0.5], "arrowprops": {"arrowstyle": "->"}}}]
    fig = lp.plot(a_map(), "heatmap", "amp", calls=arrow, **spec)
    with pytest.warns(RenderWarning, match=r"calls\[0\] \(annotate\): its text runs off the figure"):
        width = plot_width(fig, tmp_path)
    assert width == pytest.approx(plain, rel=1e-6)


def test_the_corner_tick_labels_dont_run_into_each_other(tmp_path):
    d = lbd.Dataset("corner")
    f = np.linspace(4.99e9, 5.01e9, 101)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("p", np.linspace(-60, 0, 101), axes="freq", unit="dBm", label="Power")
    fig = lp.plot(d, "curve", "p", axes={"ylim": [-60, 0]}, style={"rcparams": {"font.size": 14}})
    lp.save(fig, tmp_path / "f.svg", style={"rcparams": {"font.size": 14}})
    renderer = fig.canvas.get_renderer()
    ax = fig.axes[0]
    labels = [t for t in ax.get_xticklabels() + ax.get_yticklabels() if t.get_visible() and t.get_text()]
    boxes = [t.get_window_extent(renderer) for t in labels]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert not a.overlaps(b)
