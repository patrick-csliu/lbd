"""The right-hand axis of figures (plan 20, 20.1): values of a second unit, or chosen by `right`,
on a second matplotlib Axes beside the plot, with one legend for both sides."""

import io
import warnings

import numpy as np
import pytest

pytest.importorskip("matplotlib")

import lbd  # noqa: E402
import lbd.plot as lp  # noqa: E402
from lbd.plot import render as rnd  # noqa: E402
from lbd.plot.render import RenderError, RenderWarning  # noqa: E402


def two_units():
    """A voltage of a few volts and a current of a few milliamperes against time."""
    t = np.linspace(0, 1, 20)
    d = lbd.Dataset("bias")
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("V", 2 + np.sin(t), axes="t", unit="V", label="Voltage")
    d.add_value("I", (2 + np.cos(t)) * 1e-3, axes="t", unit="A", label="Current")
    d.add_value("V2", 1e3 * (1 + t), axes="t", unit="V", label="High voltage")
    d.add_value("T", 0.01 + t, axes="t", unit="K", label="Temperature")
    return d


def drawn(fig):
    left = fig.axes[0]
    right = lp.right_axis(left)
    return left, right


def test_two_units_get_a_right_hand_axis_each_with_its_own_prefix():
    d = two_units()
    with warnings.catch_warnings():
        warnings.simplefilter("error")           # no note that the axis shows no unit any more
        fig = lp.plot(d, "curve", ["V", "I"])
    left, right = drawn(fig)
    assert right is not None
    assert left.get_ylabel() == "Voltage (V)"
    assert right.get_ylabel() == "Current (mA)"
    assert [ln.get_label() for ln in left.get_lines()] == ["Voltage"]
    assert [ln.get_label() for ln in right.get_lines()] == ["Current"]
    np.testing.assert_allclose(right.get_lines()[0].get_ydata(), d.values["I"].data)     # the file's numbers (D1)
    assert right.get_lines()[0].get_linestyle() == "--"        # the style's right_axis.linestyle


def test_one_unit_draws_one_axis():
    fig = lp.plot(two_units(), "curve", ["V", "V2"])
    assert lp.right_axis(fig.axes[0]) is None


def test_a_third_unit_is_an_error():
    with pytest.raises(RenderError, match="three units"):
        lp.plot(two_units(), "curve", ["V", "I", "T"])


def test_right_puts_values_of_one_unit_on_two_axes():
    d = two_units()
    fig = lp.plot(d, "curve", ["V", "V2"], right=["V2"])
    left, right = drawn(fig)
    assert right.get_ylabel() == "High voltage (kV)"
    assert left.get_ylabel() == "Voltage (V)"


def test_right_mixing_units_on_one_side_is_an_error_naming_the_values():
    with pytest.raises(RenderError, match="right-hand axis shows one unit.*I, T"):
        lp.plot(two_units(), "curve", ["V", "I", "T"], right=["I", "T"])
    with pytest.raises(RenderError, match="left-hand axis shows one unit.*V, I"):
        lp.plot(two_units(), "curve", ["V", "I", "T"], right=["T"])


def test_right_names_only_plotted_values_and_leaves_one_on_the_left():
    with pytest.raises(RenderError, match="not plotted"):
        lp.plot(two_units(), "curve", ["V", "I"], right=["T"])
    with pytest.raises(RenderError, match="at least one on the left"):
        lp.plot(two_units(), "curve", ["V", "I"], right=["V", "I"])


def test_a_saved_wrong_right_is_left_out_with_a_warning():
    d = two_units()
    d.plot = {"kind": "curve", "values": ["V", "V2"], "right": ["nothing"]}
    with pytest.warns(RenderWarning, match="saved view: right"):
        fig = lp.plot(d)
    assert lp.right_axis(fig.axes[0]) is None


def test_the_first_value_may_go_right():
    fig = lp.plot(two_units(), "curve", ["I", "V"], right=["I"])
    left, right = drawn(fig)
    assert left.get_ylabel() == "Voltage (V)" and right.get_ylabel() == "Current (mA)"


def test_one_legend_for_both_sides():
    fig = lp.plot(two_units(), "curve", ["V", "I"])
    left, right = drawn(fig)
    legend = left.get_legend()
    assert legend is not None and right.get_legend() is None
    assert [t.get_text() for t in legend.get_texts()] == ["Voltage", "Current"]
    assert left.get_zorder() > right.get_zorder()             # the legend is drawn over every curve


def test_the_two_sides_have_their_own_colours_from_one_cycle():
    fig = lp.plot(two_units(), "curve", ["V", "I"])
    left, right = drawn(fig)
    assert left.get_lines()[0].get_color() != right.get_lines()[0].get_color()


def test_match_color_colours_the_right_axis_like_its_one_curve():
    fig = lp.plot(two_units(), "curve", ["V", "I"])
    _, right = drawn(fig)
    c = right.get_lines()[0].get_color()
    assert right.yaxis.label.get_color() == c
    fig = lp.plot(two_units(), "curve", ["V", "I"], style={"lbd": {"right_axis": {"match_color": False}}})
    _, right = drawn(fig)
    assert right.yaxis.label.get_color() != right.get_lines()[0].get_color()


def test_a_log_scale_on_one_side_only():
    fig = lp.plot(two_units(), "curve", ["V", "I"], right_axes={"yscale": "log"})
    left, right = drawn(fig)
    assert (left.get_yscale(), right.get_yscale()) == ("linear", "log")
    fig = lp.plot(two_units(), "curve", ["V", "I"], axes={"yscale": "log"})
    left, right = drawn(fig)
    assert (left.get_yscale(), right.get_yscale()) == ("log", "linear")


def test_right_label_and_the_grid_from_the_left_axis():
    fig = lp.plot(two_units(), "curve", ["V", "I"], right_axes={"ylabel": "Bias current"}, style={"rcparams": {"axes.grid": True}})
    left, right = drawn(fig)
    assert right.get_ylabel() == "Bias current"                  # typed: the whole label (D2)
    assert any(g.get_visible() for g in left.get_ygridlines())
    assert not any(g.get_visible() for g in right.get_ygridlines())


def test_limits_and_ticks_of_the_right_axis_in_the_files_numbers():
    fig = lp.plot(two_units(), "curve", ["V", "I"], right_axes={"ylim": [0, 4e-3], "yticks": [0, 2e-3, 4e-3]})
    _, right = drawn(fig)
    np.testing.assert_allclose(right.get_ylim(), (0, 4e-3))       # the file's numbers (A) ...
    np.testing.assert_allclose(right.get_yticks(), [0, 2e-3, 4e-3])
    labels = [t.replace("$\\mathdefault{", "").rstrip("}$") for t in right.yaxis.get_major_formatter().format_ticks([0, 2e-3, 4e-3])]
    assert labels == ["0", "2", "4"] and right.get_ylabel() == "Current (mA)"     # ... shown in mA


def test_limits_right_without_a_right_axis_warns():
    with pytest.warns(RenderWarning, match="no right-hand axis"):
        lp.plot(two_units(), "curve", ["V"], right_axes={"ylim": [0, 1]})


def test_an_annotation_on_the_right_axis_and_the_error_without_one():
    fig = lp.plot(two_units(), "curve", ["V", "I"],             # 2.5 mA, in the file's numbers: no note
                  calls=[{"method": "axhline", "args": [2.5e-3], "on": "right_axes"}])
    _, right = drawn(fig)
    assert any(np.allclose(ln.get_ydata(), 2.5e-3) for ln in right.get_lines())
    with pytest.raises(RenderError, match="no right-hand axis"):          # (no right axis: no prefix note)
        lp.plot(two_units(), "curve", ["V"], calls=[{"method": "axhline", "args": [1], "on": "right_axes"}])


def test_right_is_a_setting_of_curves_only():
    with pytest.warns(RenderWarning) as caught:
        lp.plot(two_units(), "scatter", ["V", "I"], right=["I"])
    assert any("['right'] is not used by a scatter plot" in str(w.message) for w in caught)


def test_explore_keeps_its_own_rule():
    """Explore (`two_axes`) puts the second unit right itself: the model has no right axis of
    the figure's, and a saved `right` changes nothing there."""
    d = two_units()
    spec = rnd.resolve_spec(d, {"kind": "curve", "values": ["V", "V2"], "right": ["V2"]})
    m = rnd.prepare_curves(d, spec, lp.load_style(), two_axes=True)
    assert m.right is None


@pytest.mark.parametrize("fmt", ["pdf", "svg", "png"])
def test_export_has_the_right_axis(fmt):
    d = two_units()
    style = lp.load_style()
    out, _ = rnd.render_dataset(d, {"kind": "curve", "values": ["V", "I"]}, style, fmt=fmt)
    assert len(out) > 1000
    if fmt == "svg":
        assert b"Current" in out and b"mA" in out


def test_the_spec_keys_are_saved_and_read_back(tmp_path):
    d = two_units()
    d.plot = {"kind": "curve", "values": ["V", "I"], "right": ["I"], "right_axes": {"ylabel": "Bias", "yscale": "log"}}
    p = tmp_path / "bias.lbd"
    d.save(p)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        back = lbd.load(p)
    assert back.plot["right"] == ["I"] and back.plot["right_axes"]["yscale"] == "log"
    fig = lp.plot(p)
    _, right = drawn(fig)
    assert right.get_ylabel() == "Bias" and right.get_yscale() == "log"
    buf = io.BytesIO()
    fig.savefig(buf, format="svg")


def test_an_empty_right_is_by_unit():
    """`right: []` is the same as none given (plan 21, F-001): no error, sides by unit."""
    fig = lp.plot(two_units(), "curve", ["V", "V2"], right=[])
    assert lp.right_axis(fig.axes[0]) is None
    left, right = drawn(lp.plot(two_units(), "curve", ["V", "I"], right=[]))
    assert right is not None and right.get_ylabel() == "Current (mA)"


@pytest.mark.parametrize("right_axes", [{"ylim": [-1, 5]}, {"yticks": [0, 1, 2]}, {"ylabel": "Current"}])
def test_a_right_axis_setting_leaves_the_horizontal_range_alone(right_axes):
    """28a recheck R-2: a right-axis limit or tick list changes only the right axis;
    the x range stays the data's, without margins."""
    plain = lp.plot(two_units(), "curve", ["V", "I"])
    plain.canvas.draw()
    fig = lp.plot(two_units(), "curve", ["V", "I"], right_axes=right_axes)
    fig.canvas.draw()
    left, right = drawn(fig)
    assert left.get_xlim() == plain.axes[0].get_xlim() == (0.0, 1.0)
    assert right.get_xlim() == (0.0, 1.0)
