"""A view's `steps` (plan 30, 0b2): operations a plugin puts in a figure's view, drawn by
lp.plot (and the Figure page, which draws with the same code) with lbd.plot.operations, the
maths Explore uses. LBD's own pages never put any there."""

import dataclasses

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import RenderError, RenderWarning
from lbd.plot import operations as plot_ops


def sweep():
    """3 traces of 20 points: trace k is 10·k + x."""
    d = lbd.Dataset(title="sweep")
    d.add_axis("power", np.array([-30.0, -20.0, -10.0]), unit="dBm", label="Power")
    d.add_axis("t", np.arange(20.0), unit="s", label="Time")
    d.add_value("v", 10 * np.arange(3.0)[:, None] + np.arange(20.0)[None, :], axes=["power", "t"], unit="V")
    return d


def lines_of(fig):
    return [ln.get_ydata() for ln in fig.axes[0].get_lines()]


def test_lp_plot_draws_the_operations_of_the_view():
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", steps=[{"op": "subtract_mean"}])
    for y in lines_of(fig):
        assert y == pytest.approx(np.arange(20.0) - 9.5)            # each trace minus its mean
    assert fig.axes[0].get_ylabel().startswith("v − mean")


def test_a_saved_view_with_operations_draws_the_same_as_one_given(tmp_path):
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "steps": [{"op": "average", "along": "traces"}]}
    path = d.save(tmp_path / "ops.lbd")
    assert lbd.load(path).plot["steps"] == [{"op": "average", "along": "traces"}]   # written and read back
    from_file = lines_of(lp.plot(path))
    given = lines_of(lp.plot(sweep(), kind="curve", x="t", series="power", steps=[{"op": "average", "along": "traces"}]))
    assert len(from_file) == len(given) == 1
    assert from_file[0] == pytest.approx(given[0]) and given[0] == pytest.approx(10 + np.arange(20.0))


def test_operations_turn_curves_into_a_map_and_a_map_into_one_curve():
    z = (np.array([1.0, -1.0])[:, None] + 0.1j * np.arange(50.0)[None, :])
    d = lbd.Dataset(title="iq")
    d.add_axis("rep", np.arange(2.0))
    d.add_axis("shot", np.arange(50.0))
    d.add_value("s", z, axes=["rep", "shot"])
    fig = lp.plot(d, kind="curve", x="shot", series="rep", steps=[{"op": "iq_histogram", "bins": 10}])
    from lbd.plot.render import CurveModel, MapModel

    assert isinstance(fig._lbd_model, MapModel) and fig._lbd_model.z.shape == (10, 10)   # a map of counts
    assert np.nansum(fig._lbd_model.z) == 100 and fig.axes[0].get_xlabel() == "Re s (I)"
    fig = lp.plot(sweep(), kind="heatmap", x="t", y="power", steps=[{"op": "average", "along": "traces"}])
    assert isinstance(fig._lbd_model, CurveModel) and len(fig.axes[0].get_lines()) == 1      # one curve


def test_complex_corrections_come_first_and_change_the_values():
    f = np.linspace(4e9, 4.1e9, 101)
    d = lbd.Dataset(title="vna")
    d.add_axis("f", f, unit="Hz")
    d.add_value("S21", np.exp(-2j * np.pi * f * 60e-9), axes="f")
    fig = lp.plot(d, kind="curve", x="f", complex="phase_deg", steps=[{"op": "delay", "tau": 60e-9}])
    assert np.ptp(lines_of(fig)[0]) < 1e-6                                     # the cable's slope removed


def test_an_operation_that_cant_apply_is_said_and_the_ones_before_are_drawn():
    with pytest.warns(RenderWarning, match=r"operation 2 \(Average of the traces\): across traces needs several traces"):
        fig = lp.plot(sweep(), kind="curve", x="t", index={"power": 1}, series="none",
                      steps=[{"op": "subtract_mean"}, {"op": "average", "along": "traces"}])
    assert lines_of(fig)[0] == pytest.approx(np.arange(20.0) - 9.5)


def test_the_views_lines_still_style_the_operated_curves():
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", steps=[{"op": "subtract_mean"}],
                  lines=[{"value": "v", "index": 1, "linestyle": "--"}])
    assert [ln.get_linestyle() for ln in fig.axes[0].get_lines()] == ["-", "--", "-"]


def test_operations_that_are_off_draw_the_stored_numbers():
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", steps=[{"op": "subtract_mean", "on": False}])
    assert lines_of(fig)[1] == pytest.approx(10 + np.arange(20.0))


def test_a_wrong_list_is_refused_naming_what_is_wrong():
    with pytest.raises(RenderError, match="steps: operation 1: unknown"):
        lp.plot(sweep(), kind="curve", steps=[{"op": "integrate"}])
    with pytest.raises(RenderError, match=r"steps: operation 1 \(smooth\): n must be a whole number"):
        lp.plot(sweep(), kind="curve", steps=[{"op": "smooth", "n": "five"}])
    with pytest.raises(RenderError, match="on curves and heat maps, not on a matrix plot"):
        lp.plot(sweep(), kind="matrix", steps=[{"op": "subtract_mean"}])


def test_a_saved_list_that_is_wrong_is_left_out_with_a_warning(tmp_path):
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "steps": [{"op": "integrate"}]}
    path = d.save(tmp_path / "bad.lbd")
    with pytest.warns(RenderWarning, match="saved view: steps: operation 1: unknown"):
        fig = lp.plot(path)
    assert lines_of(fig)[1] == pytest.approx(10 + np.arange(20.0))


def test_another_plot_type_leaves_the_saved_operations_out(tmp_path):
    """They were made for the plot drawn (view_paths.json: plot_own), like the calls."""
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "steps": [{"op": "subtract_mean"}]}
    path = d.save(tmp_path / "ops.lbd")
    fig = lp.plot(path, kind="heatmap")
    assert fig._lbd_model.z[1] == pytest.approx(10 + np.arange(20.0))


def test_a_registered_operation_is_drawn(monkeypatch):
    """A plugin's operation, registered: lp.plot draws a view that names it."""
    from dataclasses import replace

    monkeypatch.setattr(plot_ops, "OPERATIONS", dict(plot_ops.OPERATIONS))
    plot_ops.register(plot_ops.Operation("double", "Double", "Twice the values", lambda g, along="x": replace(g, a=2 * g.a),
                                         ("x",)))
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", steps=[{"op": "double"}])
    assert lines_of(fig)[2] == pytest.approx(2 * (20 + np.arange(20.0)))


def test_a_view_with_operations_is_written_in_every_name_list():
    """Allowed on write (plan 29 refuses unknown names): Python's list and the copies the other
    languages read (view-names.json, scripts/write_view_names.py)."""
    assert "steps" in lbd.PLOT_SPEC_KEYS
    d = sweep()
    d.plot = {"kind": "curve", "steps": [{"op": "fft"}]}
    assert d.plot["steps"] == [{"op": "fft"}]


# ---- a plugin's step (plan 30e, 3a): recorded with its plugin and version, run where a plugin runs

PLUGIN_STEP = {"op": "lbd-demo:add_offset", "plugin": "lbd-demo", "version": "0.1.0", "params": {"offset": 2}}


def test_a_plugin_step_is_taken_only_where_asked_for():
    with pytest.raises(plot_ops.BadOps):
        plot_ops.check([PLUGIN_STEP])
    (step,) = plot_ops.check([PLUGIN_STEP], plugins=True)
    assert step == {**PLUGIN_STEP, "on": True, "along": "x"}
    with pytest.raises(plot_ops.BadOps, match="unknown key colour"):
        plot_ops.check([{**PLUGIN_STEP, "colour": "red"}], plugins=True)


TURN = {"op": "lbd-demo:turn", "plugin": "lbd-demo", "version": "0.1.0", "input": "complex"}


def test_a_plugin_step_on_complex_values_comes_first_and_keeps_its_seed():
    steps = plot_ops.check([TURN, {"op": "delay", "tau": 1e-9}, {**PLUGIN_STEP, "seed": 5}], plugins=True)
    assert steps[0]["input"] == "complex" and steps[2]["seed"] == 5 and "input" not in steps[2]
    with pytest.raises(plot_ops.BadOps, match="must come before"):
        plot_ops.check([PLUGIN_STEP, TURN], plugins=True)
    with pytest.raises(plot_ops.BadOps, match="input is"):
        plot_ops.check([{**TURN, "input": "both"}], plugins=True)
    with pytest.raises(plot_ops.BadOps, match="a seed is a whole number"):
        plot_ops.check([{**PLUGIN_STEP, "seed": 2 ** 53}], plugins=True)
    # applied before the grid was made: `run` only asks for its outcome (None: applied), never counts it
    seen = []
    done = plot_ops.run(grid3(), plot_ops.check([TURN], plugins=True), plugin=lambda g, s: seen.append(s) or None)
    assert done.notes == [None] and done.applied == 0 and seen[0]["op"] == "lbd-demo:turn"


def grid3():
    return plot_ops.Grid(a=np.zeros((2, 3)), x=np.arange(3.0), t=np.arange(2.0), value=plot_ops.Quantity("v", "V"),
                         xq=plot_ops.Quantity("x", "s"), tq=plot_ops.Quantity("n", ""))


def test_a_plugin_step_runs_through_what_runs_it():
    steps = plot_ops.check([PLUGIN_STEP, {"op": "subtract_mean"}], plugins=True)
    done = plot_ops.run(grid3(), steps, plugin=lambda g, s: dataclasses.replace(g, a=g.a + s["params"]["offset"]))
    assert done.notes == [None, None] and done.grid.a == pytest.approx(np.zeros((2, 3)))


def test_a_step_not_run_here_is_said_and_the_chain_goes_on():
    steps = plot_ops.check([PLUGIN_STEP, {"op": "subtract_mean"}], plugins=True)
    done = plot_ops.run(grid3(), steps)
    assert "isn't run here" in done.notes[0] and done.notes[1] is None


def test_a_plugin_step_that_fails_stops_the_chain():
    def fails(g, s):
        raise plot_ops.OpError("the plugin said no")
    done = plot_ops.run(grid3(), plot_ops.check([PLUGIN_STEP, {"op": "subtract_mean"}], plugins=True), plugin=fails)
    assert done.notes[0] == "the plugin said no" and done.notes[1].startswith("not applied")


def test_a_figure_with_a_plugin_step_says_so_and_draws_without_it():
    with pytest.warns(RenderWarning, match="isn't run here"):
        fig = lp.plot(sweep(), kind="curve", x="t", series="power", steps=[PLUGIN_STEP, {"op": "subtract_mean"}])
    for y in lines_of(fig):
        assert y == pytest.approx(np.arange(20.0) - 9.5)


def two_units(second_unit="rad"):
    d = lbd.Dataset(title="two units")
    d.add_axis("t", np.arange(20.0), unit="s", label="Time")
    d.add_value("a", np.arange(20.0), axes="t", unit="V", label="Level")
    d.add_value("b", 2 * np.arange(20.0), axes="t", unit=second_unit, label="Phase")
    return d


def test_an_operation_on_several_values_names_the_axis_for_every_curve():
    """Check 3, F-3102: the result was named after the first value only, for curves of two units."""
    with pytest.warns(RenderWarning, match=r"different units \(V, rad\) share one axis"):
        fig = lp.plot(two_units(), kind="curve", values=["a", "b"], steps=[{"op": "derivative"}])
    assert fig.axes[0].get_ylabel() == "dValue/dTime"
    # one unit: it is every curve's, so it stays, and there is nothing to say
    fig = lp.plot(two_units("V"), kind="curve", values=["a", "b"], steps=[{"op": "subtract_mean"}])
    assert fig.axes[0].get_ylabel() == "Value − mean (V)"
    # one value: its own name, as before; normalized numbers have no unit left to differ
    assert lp.plot(two_units(), kind="curve", values=["a"],
                   steps=[{"op": "derivative"}]).axes[0].get_ylabel() == "dLevel/dTime"
    assert lp.plot(two_units(), kind="curve", values=["a", "b"],
                   steps=[{"op": "normalize"}]).axes[0].get_ylabel() == "(Value − mean)/σ"


def test_normalize_leaves_out_a_constant_trace_whose_spread_is_rounding_error():
    d = lbd.Dataset(title="t")
    d.add_axis("p", [0.0, 1.0])
    d.add_axis("x", np.arange(7.0))
    constant = np.full(7, 0.1)
    assert np.std(constant) > 0                                      # rounding error, not a spread
    d.add_value("y", np.stack([constant, np.arange(7.0)]), axes=["p", "x"])
    drawn = lines_of(lp.plot(d, kind="curve", x="x", series="p", steps=[{"op": "normalize"}]))
    assert np.isnan(drawn[0]).all() and np.isfinite(drawn[1]).all()


def test_an_iq_histogram_that_cant_be_made_names_the_steps_not_applied():
    with pytest.warns(RenderWarning) as said:
        lp.plot(sweep(), kind="curve", x="t", series="power",
                steps=[{"op": "iq_histogram", "bins": 10}, {"op": "subtract_mean"}])
    assert any("operation 2" in str(w.message) and "not applied" in str(w.message) for w in said)
