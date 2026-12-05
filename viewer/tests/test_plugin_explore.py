"""Plan 30e step 3a with LBD's test plugin (tests/plugins/lbd-demo) loaded for development: its
operation, value form and analyses in Explore, run in the plugin's own worker, with the results the
demo fixes."""

import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    """One viewer for the file (the plugin's worker starts once): its data folder is `data_dir`."""
    from lbd_viewer.config import Config

    root = tmp_path_factory.mktemp("plugin_explore")
    (root / "data").mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(root / "data")}).raise_for_status()
    yield client, state, root / "data"
    state.close()


@pytest.fixture()
def viewer(shared):
    client, state, _ = shared
    yield client, state
    client.post("/api/plugins/lbd-demo/on").raise_for_status()     # as it was, for the next test


@pytest.fixture()
def data_dir(shared):
    return shared[2]


@pytest.fixture()
def sweep(data_dir):
    """3 traces over 4–6 GHz: a line of 2 dB/GHz plus 10 dB per trace, each with a peak at 5 GHz."""
    f = np.linspace(4e9, 6e9, 201)
    d = lbd.Dataset(title="sweep")
    d.add_axis("power", np.array([-30.0, -20.0, -10.0]), unit="dBm", label="Power")
    d.add_axis("f", f, unit="Hz", label="Frequency")
    a = 10 * np.arange(3.0)[:, None] + 2e-9 * (f[None, :] - 4e9)
    a[:, 100] += 50
    d.add_value("S21", a, axes=["power", "f"], unit="dB")
    path = data_dir / "sweep_plugin.lbd"
    d.save(path, overwrite=True)
    return path


@pytest.fixture()
def iq(data_dir):
    """2 traces of complex numbers: trace k is (k + 1) + 2j everywhere."""
    d = lbd.Dataset(title="iq")
    d.add_axis("n", np.array([0.0, 1.0]), unit="", label="n")
    d.add_axis("t", np.linspace(0, 1, 11), unit="s", label="Time")
    d.add_value("z", (np.arange(2.0)[:, None] + 1 + 2j) * np.ones((1, 11)), axes=["n", "t"], unit="V")
    path = data_dir / "iq_plugin.lbd"
    d.save(path, overwrite=True)
    return path


SPEC = {"kind": "curve", "x": "f", "series": "power"}
OFFSET = {"op": "lbd-demo:add_offset", "plugin": "lbd-demo", "version": "0.1.0", "params": {"offset": 2}}


def open_view(client, path, spec=SPEC):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": 640, "height": 420, "dpr": 1})
    assert r.status_code == 200, r.text
    return r.json()


def render(client, o, settings):
    r = client.post(f"/api/explore/{o['session']}/render", json={"settings": settings})
    assert r.status_code == 200, r.text
    return json.loads(r.headers["X-LBD-Frame"])


def finished(client, o, run, timeout=30):
    end = time.monotonic() + timeout
    while True:
        r = client.get(f"/api/explore/{o['session']}/analyses/{run['run']}")
        assert r.status_code == 200, r.text
        page = r.json()
        if page["state"] != "running" or time.monotonic() > end:
            return page
        time.sleep(0.05)


# ---- operations --------------------------------------------------------------------------------

def test_a_plugin_operation_is_listed_after_lbds_own(viewer):
    client, _ = viewer
    listed = client.get("/api/operations").json()["operations"]
    names = [o["name"] for o in listed]
    assert names[-1] == "lbd-demo:add_offset" and names.index("lbd-demo:add_offset") > names.index("derivative")
    op = listed[-1]
    assert op["plugin"] == {"id": "lbd-demo", "name": op["plugin"]["name"], "version": "0.1.0"}
    assert op["parameters"]["offset"]["default"] == 1.0


def test_a_plugin_operation_runs_in_its_worker(viewer, sweep):
    client, state = viewer
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [OFFSET]})
    assert meta["ops"]["notes"] == [None]
    sess = state.explore.get(o["session"])
    assert sess.grid_shown(None).a[0, 0] == pytest.approx(2.0) and sess.grid_shown(None).a[2, 0] == pytest.approx(22.0)


def test_a_plugin_that_is_off_leaves_its_row_off_with_the_reason(viewer, sweep):
    client, state = viewer
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [OFFSET, {"op": "subtract_first"}]})
    assert meta["ops"]["plugin_skipped"] == [0] and "not run" in meta["ops"]["notes"][0]
    assert meta["ops"]["notes"][1] is None                    # the rest of the chain still runs
    assert state.explore.get(o["session"]).grid_shown(None).a[2, 0] == pytest.approx(20.0)


NOISE = {"op": "lbd-demo:add_noise", "plugin": "lbd-demo", "version": "0.1.0", "params": {"scale": 1.0}}


def test_a_random_operation_uses_the_seed_of_its_step(viewer, sweep):
    """The same seed gives the same numbers (the view keeps the step's seed); another, others."""
    client, state = viewer
    shown = []
    for seed in (7, 7, 8):
        o = open_view(client, sweep)
        meta = render(client, o, {"ops": [{**NOISE, "seed": seed}]})
        assert meta["ops"]["notes"] == [None], meta["ops"]
        shown.append(state.explore.get(o["session"]).grid_shown(None).a.copy())
    expected = np.random.default_rng(7).standard_normal(shown[0].shape)
    assert np.array_equal(shown[0], shown[1]) and not np.array_equal(shown[0], shown[2])
    o = open_view(client, sweep)
    render(client, o, {})
    plain = state.explore.get(o["session"]).grid_shown(None).a
    np.testing.assert_allclose(shown[0] - plain, expected, atol=1e-9)
    # a step without its seed can't give the same numbers again: said at its row
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [NOISE]})
    assert "has no seed" in meta["ops"]["notes"][0]
    r = client.post(f"/api/explore/{o['session']}/render", json={"settings": {"ops": [{**NOISE, "seed": -1}]}})
    assert r.status_code == 400 and "seed" in r.text


def test_a_random_analysis_records_its_seed(viewer, sweep, data_dir):
    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {"ops": [{**NOISE, "params": {"scale": 0.0}, "seed": 3}]})
    first = finished(client, o, start(client, o, "noisy_mean", seed=11))
    again = finished(client, o, start(client, o, "noisy_mean", seed=11))
    other = finished(client, o, start(client, o, "noisy_mean"))
    assert first["seed"] == 11 and isinstance(other["seed"], int)
    means = [r["numbers"]["mean"][0] for r in first["rows"]]
    assert means == [r["numbers"]["mean"][0] for r in again["rows"]]
    # each row its own random numbers, from the run's seed and the row's trace (review 30e #14)
    from lbd_viewer.plugin_explore import row_seed

    line = float(np.mean(2e-9 * (np.linspace(4e9, 6e9, 201) - 4e9))) + 50 / 201
    for k in range(3):
        noise = np.random.default_rng(row_seed(11, k)).standard_normal()
        assert means[k] == pytest.approx(line + 10 * k + noise)
    assert len({row_seed(11, k) for k in range(3)}) == 3 and all(0 <= row_seed(11, k) < 2 ** 53 for k in range(3))
    target = data_dir / "noisy.lbd"
    target.unlink(missing_ok=True)
    r = client.post(f"/api/explore/{o['session']}/analyses/{first['run']}/save", json={"path": str(target)})
    assert r.status_code == 200, r.text
    df = lbd.load(target).meta["derived_from"]
    steps = json.loads(df["steps"])
    assert df["seed"] == 11 and steps[-1]["seed"] == 11                  # the analysis's
    assert [r["seed"] for r in steps[-1]["rows"]] == [row_seed(11, k) for k in range(3)]       # each row's
    assert [s["seed"] for s in steps if s.get("op") == "lbd-demo:add_noise"] == [3]   # the operation's, in its step
    # a seed is only for an analysis that makes random numbers
    r = client.post(f"/api/explore/{o['session']}/analyses", json={"plugin": "lbd-demo", "name": "peak_fit", "seed": 1})
    assert r.status_code == 400 and "takes no seed" in r.text


def test_wrong_parameters_are_said_at_the_row(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [{**OFFSET, "params": {"offset": "x"}}]})
    assert meta["ops"]["notes"][0] and "offset" in meta["ops"]["notes"][0]


TURN = {"op": "lbd-demo:turn", "plugin": "lbd-demo", "version": "0.1.0", "input": "complex"}
IQ = {"kind": "curve", "x": "t", "series": "n", "complex": "real"}


def test_a_plugin_operation_on_complex_values_is_listed_with_lbds_complex_ones(viewer):
    client, _ = viewer
    listed = {o["name"]: o for o in client.get("/api/operations").json()["operations"]}
    turn = listed["lbd-demo:turn"]
    assert turn["group"] == "complex" and turn["input"] == "complex" and turn["along"] == []
    assert listed["lbd-demo:add_offset"]["group"] == "values"


def test_a_plugin_operation_on_complex_values_changes_them_before_the_form(viewer, iq):
    """z = (k + 1) + 2i; turned: -2 + (k + 1)i. Its real part is shown; the cursors, cuts and an
    analysis of the complex numbers see the turned ones too."""
    client, state = viewer
    o = open_view(client, iq, IQ)
    meta = render(client, o, {"ops": [TURN]})
    assert meta["ops"]["notes"] == [None], meta["ops"]
    s = state.explore.get(o["session"])
    np.testing.assert_allclose(s.grid_shown(None).a, -2.0)
    assert s.complex_data.values["z"].data[1, 0] == pytest.approx(-2 + 2j)
    assert s.data.values["z"].data[1, 0] == pytest.approx(2 + 2j)         # the file's numbers are untouched
    o2 = open_view(client, iq, {**IQ, "complex": "abs"})
    render(client, o2, {"ops": [TURN]})
    page = finished(client, o2, start(client, o2, "mean_point"))
    assert page["rows"][1]["numbers"]["re"][0] == pytest.approx(-2) and page["rows"][1]["numbers"]["im"][0] == pytest.approx(2)
    # with LBD's own complex operations, in the list's order: turned, then rotated by 90° (times i again)
    meta = render(client, o, {"ops": [TURN, {"op": "rotation", "phi": 90}]})
    assert meta["ops"]["notes"] == [None, None]
    np.testing.assert_allclose(s.grid_shown(None).a, [[-1.0] * 11, [-2.0] * 11], atol=1e-12)


def test_a_plugin_operation_on_complex_values_off_or_on_a_real_value_says_why(viewer, iq, sweep):
    client, state = viewer
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [TURN, OFFSET]})
    assert meta["ops"]["notes"][0] == "on complex values only: this value is real" and meta["ops"]["notes"][1] is None
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    o = open_view(client, iq, IQ)
    meta = render(client, o, {"ops": [TURN, {"op": "rotation", "phi": 90}]})
    assert meta["ops"]["plugin_skipped"] == [0] and meta["ops"]["notes"][1] is None
    np.testing.assert_allclose(state.explore.get(o["session"]).grid_shown(None).a, -2.0, atol=1e-12)   # only rotated


def test_a_step_made_for_the_values_shown_isnt_run_on_complex_ones(viewer, iq):
    client, _ = viewer
    o = open_view(client, iq, IQ)
    meta = render(client, o, {"ops": [{**TURN, "input": "shown"}]})
    assert "works on the complex values as stored" in meta["ops"]["notes"][0]


# ---- value forms -------------------------------------------------------------------------------

def test_a_plugin_value_form_is_listed_and_drawn(viewer, iq):
    client, state = viewer
    places = client.get("/api/places").json()
    mine = [e for e in places["value_forms"] if e.get("name") == "lbd-demo:magnitude_squared"]
    assert mine and mine[0]["plugin"] == {"id": "lbd-demo", "version": "0.1.0"}
    o = open_view(client, iq, {"kind": "curve", "x": "t", "series": "n", "complex": "lbd-demo:magnitude_squared"})
    render(client, o, {})
    sess = state.explore.get(o["session"])
    assert sess.ax.get_ylabel().startswith("|z|²")
    assert sess.grid_shown(None).a[1, 0] == pytest.approx(abs(2 + 2j) ** 2)


def test_a_missing_value_form_draws_the_magnitude_and_says_so(viewer, iq):
    client, _ = viewer
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    r = client.post("/api/explore", json={"path": str(iq), "width": 640, "height": 420, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "t", "series": "n",
                                                   "complex": "lbd-demo:magnitude_squared"}})
    assert r.status_code == 200, r.text
    assert "magnitude_squared" in json.dumps(r.json())


# ---- analyses ----------------------------------------------------------------------------------

def start(client, o, name, params=None, **more):
    r = client.post(f"/api/explore/{o['session']}/analyses",
                    json={"plugin": "lbd-demo", "name": name, "params": params or {}, **more})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_demo_peak_fit_gives_its_fixed_results(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {})
    page = finished(client, o, start(client, o, "peak_fit"))
    assert page["state"] == "done", page
    rows = page["rows"]
    assert len(rows) == 3 and all(r["error"] is None for r in rows)
    centre = rows[0]["numbers"]["centre"]
    assert centre[0] == pytest.approx(5e9) and centre[1] == pytest.approx(1e6)
    assert rows[0]["numbers"]["width"][0] == pytest.approx(2e8)
    assert rows[0]["marks"][0]["x"] == pytest.approx(5e9) and len(rows[0]["curves"][0]["x"]) == 201


def test_a_cropped_range_reaches_the_plugin_cut(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {})
    page = finished(client, o, start(client, o, "peak_fit", {"fit_range": [4.2e9, 4.8e9]}))
    row = page["rows"][0]
    assert row["numbers"]["centre"][0] == pytest.approx(4.8e9)        # the largest value in the range
    assert len(row["curves"][0]["x"]) == 61 and row["points"] == 61    # 4.2–4.8 GHz in steps of 10 MHz
    few = finished(client, o, start(client, o, "peak_fit", {"fit_range": [4.0e9, 4.03e9]}))
    assert "at least 6" in few["rows"][0]["error"]


def test_complex_input_gets_the_stored_numbers_and_the_form_shown(viewer, iq):
    client, _ = viewer
    o = open_view(client, iq, {"kind": "curve", "x": "t", "series": "n", "complex": "abs"})
    render(client, o, {})
    page = finished(client, o, start(client, o, "mean_point"))
    assert page["state"] == "done", page
    r1 = page["rows"][1]
    assert r1["numbers"]["re"][0] == pytest.approx(2) and r1["numbers"]["im"][0] == pytest.approx(2)
    assert "shown as abs" in r1["notes"]
    o2 = open_view(client, iq, {"kind": "curve", "x": "t", "series": "n", "complex": "phase"})
    render(client, o2, {})
    r = client.post(f"/api/explore/{o2['session']}/analyses", json={"plugin": "lbd-demo", "name": "mean_point", "params": {}})
    assert r.status_code == 400 and "Phase" in r.text


def test_a_long_map_can_be_stopped(viewer, data_dir):
    client, _ = viewer
    d = lbd.Dataset(title="rows")
    d.add_axis("k", np.arange(1000.0), unit="", label="k")
    d.add_axis("x", np.arange(20.0), unit="s", label="x")
    d.add_value("v", np.ones((1000, 20)), axes=["k", "x"], unit="V")
    path = data_dir / "rows.lbd"
    d.save(path, overwrite=True)
    o = open_view(client, path, {"kind": "heatmap", "x": "x", "y": "k"})
    render(client, o, {})
    run = start(client, o, "slow_count", {"wait": 0.02})
    end = time.monotonic() + 30
    while client.get(f"/api/explore/{o['session']}/analyses/{run['run']}").json()["done"] < 3 and time.monotonic() < end:
        time.sleep(0.05)
    client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/stop").raise_for_status()
    page = finished(client, o, run)
    assert page["state"] == "stopped" and 0 < len([r for r in page["rows"] if r["numbers"]]) < 1000


def test_an_analysis_across_a_maps_traces_gives_a_row_per_column(viewer, data_dir):
    """v = -(k - x/2)²: each even column's largest value is at k = x/2. The rows are the columns
    (their `t` is the column's x, where the page draws their marks), the marks' x up the map."""
    client, _ = viewer
    d = lbd.Dataset(title="ridge")
    d.add_axis("k", np.arange(10.0), unit="V", label="k")
    d.add_axis("x", np.arange(20.0), unit="s", label="x")
    d.add_value("v", -(np.arange(10.0)[:, None] - np.arange(20.0)[None, :] / 2) ** 2, axes=["k", "x"], unit="")
    path = data_dir / "ridge.lbd"
    d.save(path, overwrite=True)
    o = open_view(client, path, {"kind": "heatmap", "x": "x", "y": "k"})
    render(client, o, {})
    page = finished(client, o, start(client, o, "column_max"))
    assert page["state"] == "done" and page["along"] == "traces" and page["kind"] == "heatmap", page
    assert len(page["rows"]) == 20 and page["columns"] == [{"name": "at", "title": "Largest at", "unit": "V"}]
    row = page["rows"][4]
    assert row["t"] == 4.0 and row["numbers"]["at"][0] == 2.0 and row["marks"][0]["x"] == 2.0
    assert row["curves"][0]["x"] == list(np.arange(10.0)) and row["curves"][0]["y"][2] == 0.0


def test_copy_and_save_as_lbd(viewer, sweep, data_dir):
    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {"ops": [OFFSET]})
    run = start(client, o, "peak_fit")
    finished(client, o, run)
    text = client.get(f"/api/explore/{o['session']}/analyses/{run['run']}/copy").json()["text"]
    assert text.splitlines()[0].split("\t")[:2] and len(text.splitlines()) == 4
    target = data_dir / "fit.lbd"
    target.unlink(missing_ok=True)
    r = client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={"path": str(target)})
    assert r.status_code == 200, r.text
    f = lbd.load(target)
    assert f.values["centre"].data[1] == pytest.approx(5e9)
    df = f.meta["derived_from"]
    assert (df["layout"], df["plugin"], df["contribution"], df["files"]) == (1, "lbd-demo", "analyses/peak_fit", [sweep.name])
    assert df["ids"] == [lbd.info(sweep).id] and json.loads(df["parameters"])["background"] == "constant"
    steps = json.loads(df["steps"])
    assert steps[-1]["analysis"] == "lbd-demo:peak_fit" and steps[-1]["plugin"] == "lbd-demo"
    assert any(s.get("op") == "lbd-demo:add_offset" and s.get("version") == "0.1.0" for s in steps)
    again = client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={"path": str(target)})
    assert again.status_code == 400
    # without a Save dialog the page saves at the suggested name: never one that is taken
    suggested = Path(client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={}).json()["path"])
    assert suggested.parent == sweep.parent and not suggested.exists()
    suggested.write_bytes(b"")
    try:
        other = Path(client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={}).json()["path"])
        assert other.name == suggested.stem + " (2).lbd", other
    finally:
        suggested.unlink()


# ---- a newer picture stops the plugin's step of the older one ----------------------------------

SLOW_OP = '''
import time

def slow_offset(grid, *, wait=0.0):
    time.sleep(wait)
    return grid.with_values(grid.a + 1)
'''
SLOW_MANIFEST = '''
[[contributions.operations]]
name = "slow_offset"
title = "Slow offset"
function = "PACKAGE.calls:slow_offset"
along = ["x"]

  [contributions.operations.parameters.wait]
  type = "number"
  title = "Wait"
  default = 0.0

[[contributions.operations]]
name = "curves_only"
title = "Curves only"
function = "PACKAGE.calls:slow_offset"
along = ["x"]
offered_on = ["curve"]
'''


@pytest.fixture()
def slow_viewer(tmp_path, cfg):
    from plugin_helpers import make_plugin

    folder = make_plugin(tmp_path / "plugins", "lbd-slowop", SLOW_OP, SLOW_MANIFEST)
    (tmp_path / "data").mkdir()
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[folder])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(tmp_path / "data")}).raise_for_status()
    yield client, state, tmp_path / "data"
    state.close()


def test_a_newer_request_stops_the_older_plugin_call(slow_viewer):
    import threading

    client, state, data = slow_viewer
    d = lbd.Dataset(title="line")
    d.add_axis("x", np.arange(5.0), unit="s", label="x")
    d.add_value("v", np.zeros(5), axes="x", unit="V")
    d.save(data / "line.lbd")
    o = open_view(client, data / "line.lbd", {"kind": "curve", "x": "x"})
    render(client, o, {})
    step = lambda wait: {"op": "lbd-slowop:slow_offset", "plugin": "lbd-slowop", "version": "0.1.0", "params": {"wait": wait}}
    sess = state.explore.get(o["session"])
    answers = []
    older = threading.Thread(target=lambda: answers.append(
        client.post(f"/api/explore/{o['session']}/render", json={"settings": {"ops": [step(20)]}})))
    started = time.monotonic()
    older.start()
    end = time.monotonic() + 30
    while getattr(sess, "plugin_call", None) is None and time.monotonic() < end:
        time.sleep(0.02)
    assert client.post(f"/api/explore/{o['session']}/stop-plugin").json() == {"stopped": True}
    older.join(30)
    (r,) = answers
    assert r.status_code == 409 and r.json()["failure"] == "stopped" and time.monotonic() - started < 15
    meta = render(client, o, {"ops": [step(0)]})                       # the newer one is drawn
    assert meta["ops"]["notes"] == [None] and sess.grid_shown(None).a[0, 0] == pytest.approx(1.0)


def test_two_saves_at_once_never_replace_each_other(viewer, sweep, data_dir, monkeypatch):
    """Review 30e #9: Save clicked twice: the second save finds the name taken after its check
    (the first wrote meanwhile) and is refused; the first file stays as it was."""
    from lbd_viewer import plugin_explore

    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {})
    run = start(client, o, "peak_fit")
    finished(client, o, run)
    target = data_dir / "twice.lbd"
    target.unlink(missing_ok=True)
    made = plugin_explore.results_dataset

    def the_other_save_first(r):
        d, notes = made(r)
        made(r)[0].save(target)                      # the other click's file, equal numbers
        return d, notes

    monkeypatch.setattr(plugin_explore, "results_dataset", the_other_save_first)
    r = client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={"path": str(target)})
    assert r.status_code == 400 and "exists already; choose another name" in r.json()["detail"]
    assert lbd.info(target).title and not [p for p in data_dir.iterdir() if ".tmp-" in p.name]
    target.unlink()


def test_calculate_works_from_the_data_a_plugins_complex_step_makes(viewer, iq):
    """Review 30e #1: z = (k + 1) + 2i spreads along Re (rotation 0°); turned by the demo's step it
    spreads along Im: Calculate on the rotation below the step gives -90°, the angle of the data shown."""
    client, _ = viewer
    o = open_view(client, iq, IQ)
    rotation = {"op": "rotation", "phi": 0}
    meta = render(client, o, {"ops": [TURN, rotation]})
    assert meta["ops"]["notes"] == [None, None], meta["ops"]
    r = client.post(f"/api/explore/{o['session']}/calculate", json={"what": "rotation", "index": 1, "xlim": [0, 1]})
    assert r.status_code == 200, r.text
    assert r.json()["value"] == pytest.approx(-90.0) and r.json()["unit"] == "°"
    plain = open_view(client, iq, IQ)
    render(client, plain, {"ops": [rotation]})
    r = client.post(f"/api/explore/{plain['session']}/calculate", json={"what": "rotation", "index": 0, "xlim": [0, 1]})
    assert r.json()["value"] == pytest.approx(0.0, abs=1e-9)


def test_a_step_offered_on_curves_only_isnt_run_on_a_map(slow_viewer):
    """Review 30e #16: the manifest's `offered_on` holds for a step already in the list when the
    panel's plot type changes, not only for the menu."""
    client, state, data = slow_viewer
    d = lbd.Dataset(title="map")
    d.add_axis("y", np.arange(3.0), unit="V", label="y")
    d.add_axis("x", np.arange(5.0), unit="s", label="x")
    d.add_value("v", np.zeros((3, 5)), axes=["y", "x"], unit="V")
    d.save(data / "map.lbd")
    step = {"op": "lbd-slowop:curves_only", "plugin": "lbd-slowop", "version": "0.1.0"}
    curves = open_view(client, data / "map.lbd", {"kind": "curve", "x": "x", "series": "y"})
    assert render(client, curves, {"ops": [step]})["ops"]["notes"] == [None]
    heat = open_view(client, data / "map.lbd", {"kind": "heatmap", "x": "x", "y": "y"})
    meta = render(client, heat, {"ops": [step]})
    assert meta["ops"]["notes"][0] == "not run: Curves only (lbd-slowop) is offered on Curves, not on Heat map"
    assert meta["ops"]["plugin_skipped"] == [0]
    np.testing.assert_allclose(state.explore.get(heat["session"]).grid_shown(None).a, 0.0)


def test_turning_a_plugin_off_or_on_redraws_its_steps(viewer, sweep):
    """Review 30e #5: the same settings drawn again after the plugin is turned off say "not run",
    and after it is turned on again apply it."""
    client, state = viewer
    o = open_view(client, sweep)
    assert render(client, o, {"ops": [OFFSET]})["ops"]["notes"] == [None]
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    meta = render(client, o, {"ops": [OFFSET]})
    assert meta["ops"]["plugin_skipped"] == [0] and meta["ops"]["notes"][0].startswith("not run")
    assert state.explore.get(o["session"]).grid_shown(None).a[0, 0] == pytest.approx(0.0)
    client.post("/api/plugins/lbd-demo/on").raise_for_status()
    assert render(client, o, {"ops": [OFFSET]})["ops"]["notes"] == [None]
    assert state.explore.get(o["session"]).grid_shown(None).a[0, 0] == pytest.approx(2.0)


def test_only_the_steps_that_applied_are_recorded(viewer, sweep, data_dir):
    """Review 30e #4: Save as .lbd records the steps that made the numbers: not a plugin's step that
    wasn't run (its plugin off), not an equation with an error."""
    client, state = viewer
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    o = open_view(client, sweep)
    meta = render(client, o, {"ops": [OFFSET, {"op": "subtract_first"}], "equations": {"x": "nonsense(", "y": "2 * y"}})
    assert meta["ops"]["plugin_skipped"] == [0]
    client.post("/api/plugins/lbd-demo/on").raise_for_status()
    s = state.explore.get(o["session"])
    steps = s.steps_shown()
    assert [st.get("op") for st in steps[1:-1]] == ["subtract_first"] and steps[-1] == {"equations": {"y": "2 * y"}}


def test_two_values_in_one_plot_keep_every_rows_results(viewer, data_dir):
    """Review 30e #3: a per-trace analysis of two values in one curve plot (traces without a
    coordinate, labels only): each row's results are saved, along an axis `trace` whose elements
    are the rows' texts; the steps list each row (review 30e #15)."""
    client, _ = viewer
    f = np.linspace(4e9, 6e9, 201)
    d = lbd.Dataset(title="two")
    d.add_axis("f", f, unit="Hz", label="Frequency")
    a, b = np.zeros(201), np.zeros(201)
    a[50], b[150] = 1.0, 1.0
    d.add_value("a", a, axes="f", unit="V")
    d.add_value("b", b, axes="f", unit="V")
    path = data_dir / "two_values.lbd"
    d.save(path, overwrite=True)
    o = open_view(client, path, {"kind": "curve", "x": "f", "values": ["a", "b"]})
    render(client, o, {})
    run = start(client, o, "peak_fit")
    page = finished(client, o, run)
    assert page["state"] == "done" and len(page["rows"]) == 2, page
    target = data_dir / "two_values_fit.lbd"
    target.unlink(missing_ok=True)
    r = client.post(f"/api/explore/{o['session']}/analyses/{run['run']}/save", json={"path": str(target)})
    assert r.status_code == 200, r.text
    assert r.json()["notes"] == []
    saved = lbd.load(target)
    np.testing.assert_allclose(saved.values["centre"].data, [4.5e9, 5.5e9])
    assert saved.values["centre"].axes == ["trace"] and list(saved.axes["trace"].elements) == [x["at"] for x in page["rows"]]
    assert saved.values["data"].data.shape == (2, 201)
    steps = json.loads(saved.meta["derived_from"]["steps"])
    assert steps[-1]["rows"] == [{"trace": 0, "at": page["rows"][0]["at"], "points": 201, "error": None},
                                 {"trace": 1, "at": page["rows"][1]["at"], "points": 201, "error": None}]
    assert "points" not in steps[-1] and "failed" not in steps[-1]


def test_a_page_never_says_done_without_its_last_rows():
    """Review 30e #10: the state is read before the rows: a row added between the two reads comes
    with the next page, and a run that ended with more rows than one answer holds says how many."""
    from lbd_viewer import plugin_explore as pe

    run = pe.Run(id=1, plugin="p", plugin_name="P", version="1", name="n", title="T", params={}, along="x",
                 columns=[], total=3, form=None, source={"colors": [], "kind": "curve"})

    class Racing(list):
        """The worker adds its last row and ends just after the page has read the state."""
        def _ends(self):
            if run.state == "running" and super().__len__() == 2:
                self.append(pe.Row(index=2, at="t3"))
                run.state = "done"

        def __len__(self):
            self._ends()
            return super().__len__()

        def __getitem__(self, i):
            got = super().__getitem__(i)
            self._ends()
            return got

    run.rows = Racing([pe.Row(index=0, at="t1"), pe.Row(index=1, at="t2")])
    page = run.page(0)
    assert page["state"] == "running" or len(page["rows"]) == page["done"]
    assert run.page(len(page["rows"]))["state"] == "done"
    big = pe.Run(id=2, plugin="p", plugin_name="P", version="1", name="n", title="T", params={}, along="x",
                 columns=[], total=5000, form=None, source={"colors": [], "kind": "curve"}, state="done",
                 rows=[pe.Row(index=k, at=str(k)) for k in range(5000)])
    first = big.page(0)
    assert len(first["rows"]) == pe.ROWS_SENT_MAX and first["done"] == 5000      # the page asks on for the rest
    assert len(big.page(4000)["rows"]) == 1000


def test_testing_calls_the_analysis_with_what_explore_hands_it(viewer, sweep):
    """lbd.plugins.testing prepares a call as Explore does (one code, lbd.plugins.calling: review 30g
    #15, the usability test's #1): the same trace and range give the same answer, and the same refusal."""
    from lbd.plugins import Grid, Quantity
    from lbd.plugins.testing import Plugin

    client, _ = viewer
    o = open_view(client, sweep)
    render(client, o, {})
    shown = finished(client, o, start(client, o, "peak_fit", {"fit_range": [4.2e9, 4.8e9]}))["rows"][0]
    d = lbd.load(sweep)
    trace = Grid(a=np.asarray(d["S21"].data)[:1], x=np.asarray(d.axes["f"].data), value=Quantity("S21", "dB"),
                 xq=Quantity("Frequency", "Hz"))
    with Plugin(DEMO) as plugin:
        called = plugin.call("analyses/peak_fit", grid=trace, fit_range=[4.2e9, 4.8e9])
        numbers = {n.name: [n.value, n.error] for n in called.value.numbers}
        assert numbers["centre"] == pytest.approx(shown["numbers"]["centre"])
        assert numbers["width"] == pytest.approx(shown["numbers"]["width"])
        assert len(called.value.curves[0].x) == len(shown["curves"][0]["x"]) == shown["points"] == 61
        few = finished(client, o, start(client, o, "peak_fit", {"fit_range": [4.0e9, 4.03e9]}))["rows"][0]["error"]
        with pytest.raises(ValueError) as refused:
            plugin.call("analyses/peak_fit", grid=trace, fit_range=[4.0e9, 4.03e9])
        assert str(refused.value) == f"Demo peak fit wasn't called: {few}"
