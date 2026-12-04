"""A view's `operations` (plan 30, 0b2): steps a plugin puts in a figure's view, drawn by
lp.plot (and the Figure page, which draws with the same code) with lbd.plot.operations, the
maths Explore uses. LBD's own pages never put any there."""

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
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", operations=[{"op": "subtract_mean"}])
    for y in lines_of(fig):
        assert y == pytest.approx(np.arange(20.0) - 9.5)            # each trace minus its mean
    assert fig.axes[0].get_ylabel().startswith("v − mean")


def test_a_saved_view_with_operations_draws_the_same_as_one_given(tmp_path):
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "operations": [{"op": "average", "along": "traces"}]}
    path = d.save(tmp_path / "ops.lbd")
    assert lbd.load(path).plot["operations"] == [{"op": "average", "along": "traces"}]   # written and read back
    from_file = lines_of(lp.plot(path))
    given = lines_of(lp.plot(sweep(), kind="curve", x="t", series="power", operations=[{"op": "average", "along": "traces"}]))
    assert len(from_file) == len(given) == 1
    assert from_file[0] == pytest.approx(given[0]) and given[0] == pytest.approx(10 + np.arange(20.0))


def test_operations_turn_curves_into_a_map_and_a_map_into_one_curve():
    z = (np.array([1.0, -1.0])[:, None] + 0.1j * np.arange(50.0)[None, :])
    d = lbd.Dataset(title="iq")
    d.add_axis("rep", np.arange(2.0))
    d.add_axis("shot", np.arange(50.0))
    d.add_value("s", z, axes=["rep", "shot"])
    fig = lp.plot(d, kind="curve", x="shot", series="rep", operations=[{"op": "iq_histogram", "bins": 10}])
    from lbd.plot.render import CurveModel, MapModel

    assert isinstance(fig._lbd_model, MapModel) and fig._lbd_model.z.shape == (10, 10)   # a map of counts
    assert np.nansum(fig._lbd_model.z) == 100 and fig.axes[0].get_xlabel() == "Re s (I)"
    fig = lp.plot(sweep(), kind="heatmap", x="t", y="power", operations=[{"op": "average", "along": "traces"}])
    assert isinstance(fig._lbd_model, CurveModel) and len(fig.axes[0].get_lines()) == 1      # one curve


def test_complex_corrections_come_first_and_change_the_values():
    f = np.linspace(4e9, 4.1e9, 101)
    d = lbd.Dataset(title="vna")
    d.add_axis("f", f, unit="Hz")
    d.add_value("S21", np.exp(-2j * np.pi * f * 60e-9), axes="f")
    fig = lp.plot(d, kind="curve", x="f", complex="phase_deg", operations=[{"op": "delay", "tau": 60e-9}])
    assert np.ptp(lines_of(fig)[0]) < 1e-6                                     # the cable's slope removed


def test_an_operation_that_cant_apply_is_said_and_the_ones_before_are_drawn():
    with pytest.warns(RenderWarning, match=r"operation 2 \(Average of the traces\): across traces needs several traces"):
        fig = lp.plot(sweep(), kind="curve", x="t", index={"power": 1}, series="none",
                      operations=[{"op": "subtract_mean"}, {"op": "average", "along": "traces"}])
    assert lines_of(fig)[0] == pytest.approx(np.arange(20.0) - 9.5)


def test_the_views_lines_still_style_the_operated_curves():
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", operations=[{"op": "subtract_mean"}],
                  lines=[{"value": "v", "index": 1, "linestyle": "--"}])
    assert [ln.get_linestyle() for ln in fig.axes[0].get_lines()] == ["-", "--", "-"]


def test_operations_that_are_off_draw_the_stored_numbers():
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", operations=[{"op": "subtract_mean", "on": False}])
    assert lines_of(fig)[1] == pytest.approx(10 + np.arange(20.0))


def test_a_wrong_list_is_refused_naming_what_is_wrong():
    with pytest.raises(RenderError, match="operations: operation 1: unknown"):
        lp.plot(sweep(), kind="curve", operations=[{"op": "integrate"}])
    with pytest.raises(RenderError, match=r"operations: operation 1 \(smooth\): n must be a whole number"):
        lp.plot(sweep(), kind="curve", operations=[{"op": "smooth", "n": "five"}])
    with pytest.raises(RenderError, match="on curves and heat maps, not on a matrix plot"):
        lp.plot(sweep(), kind="matrix", operations=[{"op": "subtract_mean"}])


def test_a_saved_list_that_is_wrong_is_left_out_with_a_warning(tmp_path):
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "operations": [{"op": "integrate"}]}
    path = d.save(tmp_path / "bad.lbd")
    with pytest.warns(RenderWarning, match="saved view: operations: operation 1: unknown"):
        fig = lp.plot(path)
    assert lines_of(fig)[1] == pytest.approx(10 + np.arange(20.0))


def test_another_plot_type_leaves_the_saved_operations_out(tmp_path):
    """They were made for the plot drawn (view_paths.json: plot_own), like the calls."""
    d = sweep()
    d.plot = {"kind": "curve", "x": "t", "series": "power", "operations": [{"op": "subtract_mean"}]}
    path = d.save(tmp_path / "ops.lbd")
    fig = lp.plot(path, kind="heatmap")
    assert fig._lbd_model.z[1] == pytest.approx(10 + np.arange(20.0))


def test_a_registered_operation_is_drawn(monkeypatch):
    """A plugin's operation, registered: lp.plot draws a view that names it."""
    from dataclasses import replace

    monkeypatch.setattr(plot_ops, "OPERATIONS", dict(plot_ops.OPERATIONS))
    plot_ops.register(plot_ops.Operation("double", "Double", "Twice the values", lambda g, along="x": replace(g, a=2 * g.a),
                                         ("x",)))
    fig = lp.plot(sweep(), kind="curve", x="t", series="power", operations=[{"op": "double"}])
    assert lines_of(fig)[2] == pytest.approx(2 * (20 + np.arange(20.0)))


def test_a_view_with_operations_is_written_in_every_name_list():
    """Allowed on write (plan 29 refuses unknown names): Python's list and the copies the other
    languages read (view-names.json, scripts/write_view_names.py)."""
    assert "operations" in lbd.PLOT_SPEC_KEYS
    d = sweep()
    d.plot = {"kind": "curve", "operations": [{"op": "fft"}]}
    assert d.plot["operations"] == [{"op": "fft"}]
