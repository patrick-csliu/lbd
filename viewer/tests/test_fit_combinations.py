"""Plan 37: a fit with everything around it, where plan 36's tests only went the straight way (the first
curve, one direction). Files of 1 to 4 axes whose values are a sum of a slope along each axis: a line fitted
along any axis has that axis's slope and, as its intercept, what the other axes add at that place. So
every direction, curve and place has an answer known beforehand."""

import itertools
import json

import h5py
import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_analysis_tab import PLUGIN, Panel, saved

import lbd
from lbd_viewer import analysis_tab, plugin_values
from lbd_viewer.config import Config
from lbd_viewer.server import AppState, create_app

AXES = {"A": (np.array([0.0, 1.0, 2.0]), "V"), "B": (np.array([1.0, 2.0, 3.0, 4.0]), "T"), "C": (np.linspace(-1, 1, 5), "K"),
        "t": (np.linspace(0, 10, 12), "s")}
SLOPE = {"A": 3.0, "B": -2.0, "C": 0.5, "t": 1.25}
FILES = {1: ["t"], 2: ["B", "t"], 3: ["A", "B", "t"], 4: ["A", "B", "C", "t"]}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("combinations")
    (root / "data").mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[PLUGIN])
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    c.headers["X-LBD-Token"] = "t"
    c.state, c.data = state, root / "data"
    c.post("/api/roots", json={"path": str(root / "data")}).raise_for_status()
    yield c
    state.close()


def made(client, n, name):
    d = lbd.Dataset(title=name)
    for a in FILES[n]:
        d.add_axis(a, AXES[a][0], unit=AXES[a][1])
    parts = np.meshgrid(*(AXES[a][0] * SLOPE[a] for a in FILES[n]), indexing="ij")
    d.add_value("v", 7 + sum(parts), axes=FILES[n], unit="V")
    return d.save(client.data / f"{name}.lbd")


def directions():
    return [(n, along, kind) for n, axes in FILES.items() for along in axes for kind in (["curve"] if n == 1 else ["curve", "heatmap"])]


def intercept(n, along, at):
    return 7 + sum(AXES[a][0][i] * SLOPE[a] for a, i in at.items() if a != along)


def panel(client, path, n, along, kind, at=None):
    others = [a for a in FILES[n] if a != along]
    spec = {"kind": kind, "x": along, "values": ["v"]}
    if others:
        spec["series" if kind == "curve" else "y"] = others[-1]
        spec["index"] = {a: (at or {}).get(a, 1) for a in others[:-1]}   # the sliders, not at their start
    return Panel(client, path, spec, value="v"), others


@pytest.mark.parametrize("n, along, kind", directions())
def test_every_direction_every_curve_shown_or_not_saved_and_opened_again(client, n, along, kind):
    path = made(client, n, f"{n}-{along}-{kind}")
    p, others = panel(client, path, n, along, kind)
    trace = others[-1] if others else None
    chosen = [1, 2] if trace else None
    if trace:
        client.post(f"/api/explore/{p.id}/render", json={"settings": {"select": {trace: chosen}}}).raise_for_status()

    def right(got, at):
        assert got["apart"] is None and got["problem"] is None and got["row"]["state"] == 0
        assert got["along"]["name"] == along and [w["name"] for w in got["where"]] == others
        assert got["row"]["numbers"]["slope"][0] == pytest.approx(SLOPE[along])
        assert got["row"]["numbers"]["intercept"][0] == pytest.approx(intercept(n, along, at))

    # one curve, asked without saying which: the first one shown, at the sliders' places
    here = {a: 1 for a in others}
    p.run("one", model="line")
    got = p.ask("shown")
    assert got["at"] == here
    right(got, here)
    assert got["total"] == int(np.prod([len(AXES[a][0]) for a in others])) if others else 1

    # every curve: an array over the other axes, right at every place, also where nothing is shown
    p.run("all", model="line")
    over = p.ask("shown")["all"]
    assert [a["name"] for a in over["axes"]] == others
    flat = next(c for c in over["columns"] if c["name"] == "intercept")["values"]
    for value, i in zip(flat, itertools.product(*(range(len(AXES[a][0])) for a in others))):
        assert value == pytest.approx(intercept(n, along, dict(zip(others, i))))
    drawn = p.ask("shown")["curves"]
    assert [c["index"] for c in drawn] == ([1] if kind == "heatmap" else chosen or [0]) and [c["here"] for c in drawn].count(True) == 1

    # saved, opened another day, at another place; read without LBD Viewer too
    saved(client, p)
    analysis_tab.store().forget_all(), plugin_values.made().forget_all()
    last = {a: len(AXES[a][0]) - 1 for a in others}
    again, _ = panel(client, path, n, along, kind, last)
    right(again.ask("shown", last), last)
    part = lbd.plugin_data(path, "lbd-fit")[f"v_along_{along}"]
    assert np.shape(part["slope"]) == tuple(len(AXES[a][0]) for a in others)
    np.testing.assert_allclose(part["slope"], SLOPE[along])
    with h5py.File(path) as f:
        assert json.loads(f[f"plugins/lbd-fit/v_along_{along}"].attrs["from"])["along"] == along


@pytest.mark.parametrize("n", [2, 3, 4])
def test_the_fits_of_all_directions_live_together_whatever_the_order(client, n):
    path = made(client, n, f"{n}-together")
    for k, along in enumerate(FILES[n]):
        p, _ = panel(client, path, n, along, "curve")
        p.run("all", model="line")
        if k % 2 == 0:
            saved(client, p)                                             # some saved, some only shown
        for before in FILES[n][:k + 1]:
            at = {a: 0 for a in FILES[n] if a != before}
            q, _ = panel(client, path, n, before, "curve", at)
            got = q.ask("shown", at)
            assert got["row"]["numbers"]["slope"][0] == pytest.approx(SLOPE[before])
            assert got["row"]["numbers"]["intercept"][0] == pytest.approx(intercept(n, before, at))
            assert {e["along"] for e in got["elsewhere"]} == set(FILES[n][:k + 1]) - {before}


@pytest.mark.parametrize("kind", ["curve", "heatmap", "matrix", "bars", "bars3d", "histogram", "scatter"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_a_parameter_is_drawn_or_refused_beforehand_in_every_plot_type(client, n, kind):
    """What the list of values offers can be drawn; what can't be drawn is refused there, with its reason."""
    path = made(client, n, f"{n}-{kind}")
    p, _ = panel(client, path, n, "t", "curve")
    p.run("all", model="line")
    name = "lbd-fit/v_along_t/intercept"
    row = next(k for k in client.post("/api/kinds", json={"path": str(path)}).json()["kinds"] if k["name"] == kind)
    r = client.post("/api/explore", json={"path": str(path), "width": 500, "height": 400, "dpr": 1, "spec": {"kind": kind, "values": [name]}})
    assert (r.status_code == 200) is (name in row["values"]), (row["refused"].get(name), r.text[:300])
    if r.status_code == 200:
        drawn = client.post(f"/api/explore/{r.json()['session']}/render", json={"settings": {}})
        assert drawn.status_code == 200, drawn.text[:300]
    else:
        assert "axis" in row["refused"][name] or "axes" in row["refused"][name]
