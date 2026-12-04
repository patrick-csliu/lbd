"""The one list of operations (plan 30, 0b): lbd.plot.operations' descriptors, served by
/api/operations, are the page's only source; every built-in operation round-trips through the
checks, and a wrong parameter is refused with its name."""

import pytest

from lbd.plot import operations as plot_ops
from lbd_viewer import operations as ops


def step_as_the_page_adds_it(d):
    """Operations.tsx `newStep`: the name, the default way, every parameter's default."""
    step = {"op": d["name"], **{p["name"]: p["default"] for p in d["params"]}}
    if d["group"] != "complex":
        step["along"] = d["along"][0] if "x" not in d["along"] else "x"
    return step


def test_the_list_is_served_to_the_page(client):
    r = client.get("/api/operations")
    assert r.status_code == 200
    served = r.json()["operations"]
    assert [d["name"] for d in served] == list(plot_ops.OPERATIONS)
    assert served == ops.descriptors()
    smooth = next(d for d in served if d["name"] == "smooth")
    assert smooth["title"] == "Smooth" and smooth["along"] == ["x", "traces"] and smooth["group"] == "values"
    assert {p["name"]: p["type"] for p in smooth["params"]} == {"n": "integer", "method": "choice", "sigma": "number"}
    assert next(p for p in smooth["params"] if p["name"] == "method")["choices"] == ["mean", "gaussian", "median"]
    delay = next(d for d in served if d["name"] == "delay")
    assert delay["group"] == "complex" and delay["params"][0] == {"name": "tau", "type": "number", "default": 0.0,
                                                                 "title": "τ", "unit": "s"}
    # which Explore plot types offer each (operations.OFFERED, the page's `info.offered` too)
    assert set(smooth["kinds"]) == {"curve", "heatmap", "histogram"}
    assert next(d for d in served if d["name"] == "rotation")["kinds"] == ["curve", "heatmap", "histogram", "scatter"]


def test_the_complex_ones_come_first_in_the_list():
    groups = [d["group"] for d in ops.descriptors()]
    assert groups == sorted(groups, key=lambda g: g != "complex")


@pytest.mark.parametrize("d", plot_ops.descriptors(), ids=lambda d: d["name"])
def test_every_built_in_operation_round_trips(d):
    step = step_as_the_page_adds_it(d)
    clean = ops.check([step])
    assert clean == ops.check(clean)                       # checked twice: the same
    assert clean[0]["op"] == d["name"] and clean[0]["on"] is True
    for p in d["params"]:
        assert clean[0][p["name"]] == p["default"]
    assert ops.check([{"op": d["name"]}]) == clean         # a missing parameter: its default


@pytest.mark.parametrize("name, param, wrong", [
    ("smooth", "n", "five"), ("smooth", "n", 2.5), ("smooth", "n", True), ("smooth", "method", "boxcar"),
    ("smooth", "sigma", "wide"), ("smooth", "sigma", float("inf")), ("histogram", "bins", None),
    ("delay", "tau", "1 ns"), ("rotation", "phi", [1]), ("iq_histogram", "bins", 1), ("iq_histogram", "bins", 2001),
])
def test_a_wrong_parameter_is_refused_with_its_name(name, param, wrong):
    with pytest.raises(ops.BadOps, match=rf"operation 1 \({name}\): {param} must be"):
        ops.check([{"op": name, param: wrong}])


def test_a_whole_number_may_come_as_a_float():
    """JSON has one kind of number: 5.0 is the whole number 5."""
    assert ops.check([{"op": "smooth", "n": 5.0}])[0]["n"] == 5 and isinstance(ops.check([{"op": "smooth", "n": 5.0}])[0]["n"], int)


def test_an_operation_added_to_the_list_is_served_checked_and_run(client, monkeypatch):
    """A plugin's operation (registered): listed for the page, checked by its parameters, run."""
    def scale(g, along="x", factor=1.0):
        from dataclasses import replace
        return replace(g, a=g.a * factor)

    monkeypatch.setattr(plot_ops, "OPERATIONS", dict(plot_ops.OPERATIONS))
    plot_ops.register(plot_ops.Operation("scale", "Scale", "Times a factor", scale, ("x",),
                                         params=(plot_ops.Param("factor", "number", 2.0, title="factor"),)))
    served = client.get("/api/operations").json()["operations"]
    assert served[-1]["name"] == "scale" and served[-1]["kinds"] == []      # offered nowhere in Explore yet
    with pytest.raises(ops.BadOps, match=r"operation 1 \(scale\): factor must be a number"):
        ops.check([{"op": "scale", "factor": "big"}])
    import numpy as np
    g = ops.Grid(a=np.ones((1, 3)), x=np.arange(3.0), t=None, value=ops.Quantity("v"), xq=ops.Quantity("x"), tq=None)
    assert ops.run(g, ops.check([{"op": "scale"}])).grid.a.tolist() == [[2.0, 2.0, 2.0]]


def test_registering_is_checked(monkeypatch):
    monkeypatch.setattr(plot_ops, "OPERATIONS", dict(plot_ops.OPERATIONS))
    with pytest.raises(ValueError, match="registered twice"):
        plot_ops.register(plot_ops.Operation("smooth", "Smooth", "", plot_ops.smooth, ("x",)))
    with pytest.raises(ValueError, match="complex values are LBD's own"):
        plot_ops.register(plot_ops.Operation("twist", "Twist", "", None, on_complex=True))
    with pytest.raises(ValueError, match="needs a function"):
        plot_ops.register(plot_ops.Operation("none", "None", "", None, ("x",)))
    with pytest.raises(ValueError, match="has type 'text'"):
        plot_ops.register(plot_ops.Operation("t", "T", "", plot_ops.smooth, ("x",), params=(plot_ops.Param("s", "text", ""),)))


def test_a_figure_draws_the_operations_a_plugin_put_in_its_view(client, data_dir):
    """Plan 30 (0b2): the Figure page draws a view's `operations` with lbd.plot, as lp.plot does;
    LBD's own pages never put any there."""
    import numpy as np

    import lbd
    import lbd.plot as lp

    d = lbd.Dataset(title="sweep")
    d.add_axis("power", np.array([-30.0, -20.0]), unit="dBm")
    d.add_axis("t", np.arange(20.0), unit="s", label="Time")
    d.add_value("v", 10 * np.arange(2.0)[:, None] + np.arange(20.0)[None, :], axes=["power", "t"], unit="V")
    d.plot = {"kind": "curve", "x": "t", "series": "power", "operations": [{"op": "subtract_mean"}]}
    path = d.save(data_dir / "ops_view.lbd")
    r = client.post("/api/render", json={"path": str(path), "spec": {}})
    assert r.status_code == 200, r.text
    answer = r.json()
    assert answer["spec"]["operations"] == [{"op": "subtract_mean", "along": "x", "on": True}]
    assert not answer["warnings"]
    fig = lp.plot(path)
    label = fig.axes[0].get_ylabel()
    assert label.startswith("v − mean") and f"<!-- {label} -->" in answer["svg"]     # the same label drawn
    assert [ln.get_ydata() for ln in fig.axes[0].get_lines()][1] == pytest.approx(np.arange(20.0) - 9.5)
