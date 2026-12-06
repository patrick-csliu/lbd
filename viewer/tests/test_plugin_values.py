"""Plan 35 §9 (what LBD gives a fitting plugin), with LBD's test plugin's straight line
(tests/plugins/lbd-demo, `line_fit`): an analysis's values on the data's points, drawn over the
data and shown as panels of their own; its results over the swept axes; a run over every slider
position; Keep in file; and the values kept in a file's /plugins/<id>/ part read by Explore, the
Figure page and lbd.plot."""

import os
import time

import h5py
import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import plugin_values
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    from lbd_viewer.config import Config

    root = tmp_path_factory.mktemp("plugin_values")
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
    plugin_values.made().forget_all()


@pytest.fixture()
def data_dir(shared):
    return shared[2]


F = np.linspace(4e9, 6e9, 41)


@pytest.fixture()
def sweep(data_dir):
    """3 traces over 4–6 GHz: lines of slope 2 dB/GHz (k + 1 for trace k) and offset 10 k dB, a
    peak of 5 dB at 5 GHz."""
    d = lbd.Dataset(title="sweep")
    d.add_axis("p", np.array([-30.0, -20.0, -10.0]), unit="V", label="P")
    d.add_axis("f", F, unit="Hz", label="Frequency")
    a = 10 * np.arange(3.0)[:, None] + 1e-9 * np.arange(1.0, 4.0)[:, None] * (F[None, :] - 4e9)
    d.add_value("v", a, axes=["p", "f"], unit="dB")
    path = data_dir / "line_sweep.lbd"
    d.save(path, overwrite=True)
    return path


@pytest.fixture()
def cube(data_dir):
    """Over B (2) × p (3) × f: the line of trace (b, k) has the slope (b + 1)(k + 1) dB/GHz."""
    d = lbd.Dataset(title="cube")
    d.add_axis("B", np.array([0.0, 1.0]), unit="T", label="Field")
    d.add_axis("p", np.array([-30.0, -20.0, -10.0]), unit="V", label="P")
    d.add_axis("f", F, unit="Hz", label="Frequency")
    slope = (np.arange(1.0, 3.0)[:, None] * np.arange(1.0, 4.0)[None, :])[:, :, None]
    d.add_value("v", slope * 1e-9 * (F[None, None, :] - 4e9), axes=["B", "p", "f"], unit="dB")
    path = data_dir / "line_cube.lbd"
    d.save(path, overwrite=True)
    return path


SPEC = {"kind": "curve", "x": "f", "series": "p"}


def open_view(client, path, spec=SPEC):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": 640, "height": 420, "dpr": 1})
    assert r.status_code == 200, r.text
    return r.json()


def run_line(client, o, **more):
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/analyses",
                    json={"plugin": "lbd-demo", "name": "line_fit", "params": {}, **more})
    assert r.status_code == 200, r.text
    run = r.json()
    end = time.monotonic() + 60
    while True:
        page = client.get(f"/api/explore/{o['session']}/analyses/{run['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            assert page["state"] == "done", page
            return page
        time.sleep(0.05)


def made_names(page):
    return {m["name"] for m in page["made"]}


def test_values_are_drawn_over_the_data_and_placed_on_the_files_axes(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep)
    page = run_line(client, o)
    rows = page["rows"]
    assert [r["numbers"]["slope"][0] for r in rows] == pytest.approx([1e-9, 2e-9, 3e-9])
    # the value with over_data: drawn over the data (as a curve, dashed); the residuals aren't
    assert [c["label"] for c in rows[1]["curves"]] == ["Straight line"]
    assert rows[1]["curves"][0]["y"] == pytest.approx(list(10 + 2e-9 * (F - 4e9)))
    assert page["values"] == [{"name": "line", "title": "Straight line", "unit": "dB", "over_data": True},
                              {"name": "residuals", "title": "Residuals", "unit": "dB", "over_data": False}]
    assert made_names(page) == {"lbd-demo/line", "lbd-demo/residuals", "lbd-demo/slope", "lbd-demo/slope_error",
                                "lbd-demo/offset", "lbd-demo/offset_error"}
    slope = next(m for m in page["made"] if m["name"] == "lbd-demo/slope")
    assert slope["axes"] == ["p"] and slope["unit"] == "dB/Hz"
    # Explore lists them beside the file's values; the Figure page doesn't (they aren't in the file)
    listed = {v["name"]: v for v in client.get("/api/file", params={"path": str(sweep), "explore": True}).json()["values"]}
    assert listed["lbd-demo/slope"]["kept"] is False and listed["lbd-demo/line"]["axes"] == ["p", "f"]
    assert not any("/" in v["name"] for v in client.get("/api/file", params={"path": str(sweep)}).json()["values"])


def test_a_made_value_opens_as_a_panel_of_its_own(viewer, sweep):
    client, state = viewer
    run_line(client, open_view(client, sweep))
    # the fitted line alone, the residuals, and a result over the traces' axis: each a panel
    o = open_view(client, sweep, {"kind": "curve", "values": ["lbd-demo/residuals"], "x": "f", "series": "p"})
    s = state.explore.get(o["session"])
    assert np.nanmax(np.abs(s.data.values["lbd-demo/residuals"].data)) < 1e-9
    o = open_view(client, sweep, {"values": ["lbd-demo/slope"]})
    s = state.explore.get(o["session"])
    assert o["kind"] == "curve" and s.data.values["lbd-demo/slope"].data == pytest.approx([1e-9, 2e-9, 3e-9])
    r = client.post(f"/api/explore/{o['session']}/render", json={"settings": {}})
    assert r.status_code == 200, r.text


def test_a_newer_run_replaces_the_values_a_panel_shows(viewer, sweep):
    client, state = viewer
    run_line(client, open_view(client, sweep))
    o = open_view(client, sweep, {"values": ["lbd-demo/slope"]})
    s = state.explore.get(o["session"])
    first = s.data.values["lbd-demo/slope"].data
    run_line(client, open_view(client, sweep), trace=0)        # a run on every trace again: new arrays
    r = client.post(f"/api/explore/{o['session']}/spec", json={"spec": {"values": ["lbd-demo/slope"]}})
    assert r.status_code == 200, r.text
    assert s.data.values["lbd-demo/slope"].data is not first


def test_values_made_for_a_file_go_when_the_file_is_written_again(viewer, sweep):
    """Safety review 5: values an analysis made are kept with the file's version they were made
    for; once the file is rewritten (measured again, another program), they are never shown on it."""
    client, state = viewer
    o = open_view(client, sweep)
    run_line(client, o)
    assert "lbd-demo/slope" in plugin_values.made().of(sweep)
    d = lbd.load(sweep)
    st = os.stat(sweep)
    d.save(sweep, overwrite=True)                              # the same name, written again
    os.utime(sweep, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert plugin_values.made().of(sweep) == {}
    names = {v["name"] for v in client.get("/api/file", params={"path": str(sweep), "explore": True}).json()["values"]}
    assert not any(n.startswith("lbd-demo/") for n in names)


def test_a_run_over_every_slider_position_gives_results_over_every_swept_axis(viewer, cube):
    client, state = viewer
    o = open_view(client, cube, {"kind": "curve", "x": "f", "series": "p", "index": {"B": 0}})
    shown = run_line(client, o)
    assert shown["over"] == "shown" and shown["total"] == 3
    slope = plugin_values.made().of(cube)["lbd-demo/slope"]
    assert slope.axes == ["B", "p"] and np.isnan(slope.data[1]).all()
    page = run_line(client, o, over="all")
    assert page["over"] == "all" and page["positions"] == 2 and page["total"] == 6 and len(page["rows"]) == 6
    # drawn and listed: the rows at the panel's slider position; Copy has them all, saying where
    assert [r["here"] for r in page["rows"]] == [True] * 3 + [False] * 3
    assert page["rows"][3]["curves"] == [] and page["rows"][3]["at"].startswith("B = 1")
    slope = plugin_values.made().of(cube)["lbd-demo/slope"]
    assert slope.data == pytest.approx(np.array([[1, 2, 3], [2, 4, 6]]) * 1e-9)
    # "Plot this parameter": over two swept axes, a map
    o2 = open_view(client, cube, {"values": ["lbd-demo/slope"], "kind": "heatmap"})
    assert o2["kind"] == "heatmap"
    text = client.get(f"/api/explore/{o['session']}/analyses/{page['run']}/copy").json()["text"]
    assert len(text.splitlines()) == 7 and "B = 1" in text.splitlines()[-1]
    target = cube.with_name("cube fit.lbd")
    target.unlink(missing_ok=True)
    r = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/save", json={"path": str(target)})
    assert r.status_code == 200, r.text
    saved = lbd.load(target)
    assert saved.values["slope"].axes == ["B", "p"] and saved.values["slope"].data[1, 2] == pytest.approx(6e-9)
    assert saved.meta["derived_from"]["errors"] == {"slope": "slope_error", "offset": "offset_error"}


def test_too_many_positions_are_refused_with_what_to_do(viewer, cube, monkeypatch):
    from lbd_viewer import plugin_explore

    client, _ = viewer
    monkeypatch.setattr(plugin_explore, "POSITIONS_MAX", 1)
    o = open_view(client, cube, {"kind": "curve", "x": "f", "series": "p", "index": {"B": 0}})
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/analyses",
                    json={"plugin": "lbd-demo", "name": "line_fit", "params": {}, "over": "all"})
    assert r.status_code == 400 and "at most 1" in r.json()["detail"] and "positions shown" in r.json()["detail"]


def test_results_off_the_files_axes_stay_in_the_table_and_say_why(viewer, data_dir):
    client, _ = viewer
    d = lbd.Dataset(title="two")
    d.add_axis("f", F, unit="Hz")
    d.add_value("a", 1e-9 * F, axes="f", unit="V")
    d.add_value("b", 2e-9 * F, axes="f", unit="V")
    path = data_dir / "two_values.lbd"
    d.save(path, overwrite=True)
    o = open_view(client, path, {"kind": "curve", "values": ["a", "b"], "x": "f"})
    page = run_line(client, o)
    assert page["made"] == [] and "several values" in page["made_note"]
    r = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/keep")
    assert r.status_code == 400 and "several values" in r.json()["detail"]


def test_keep_in_file_writes_values_the_figure_page_and_lbd_plot_draw(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep)
    page = run_line(client, o)
    assert page["keep"] is None
    r = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/keep")
    assert r.status_code == 200, r.text
    asked = r.json()["proposals"][0]
    assert asked["kind"] == "results" and asked["contents"].startswith("6 values over the file's axes")
    assert lbd.plugin_data(sweep, "lbd-demo") is None                  # nothing written before Keep
    client.post(f"/api/plugins/proposals/{asked['id']}", json={}).raise_for_status()
    with h5py.File(sweep, "r") as f:
        ds = f["plugins/lbd-demo/slope"]
        assert ds.attrs["axes"] == "p" and ds.attrs["unit"] == "dB/Hz" and ds.attrs["label"] == "Slope"
    kept = lbd.plugin_data(sweep, "lbd-demo")
    assert kept["from"]["contribution"] == "line_fit" and kept["line"].shape == (3, 41)
    # the Figure page lists and draws them like the file's own values
    listed = {v["name"]: v for v in client.get("/api/file", params={"path": str(sweep)}).json()["values"]}
    assert listed["lbd-demo/slope"]["kept"] is True
    # the kept fitted line is drawn over the data (review B2): for each trace, the Figure page's
    # drawing and lbd.plot's hold the data and its fitted line
    import lbd.plot as lp

    data_v = lbd.load(sweep).values["v"].data
    for k in range(3):
        spec = {"kind": "curve", "values": ["v", "lbd-demo/line"], "x": "f", "index": {"p": k}}
        r = client.post("/api/render", json={"path": str(sweep), "spec": spec})
        assert r.status_code == 200, r.text
        assert r.json()["spec"]["values"] == spec["values"] and not r.json()["warnings"]
        ys = [line.get_ydata() for line in lp.plot(str(sweep), **spec).axes[0].lines]
        assert len(ys) == 2 and ys[0] == pytest.approx(data_v[k])
        assert ys[1] == pytest.approx(data_v[k], abs=1e-6)          # the fit of a straight line is it

    fig = lp.plot(str(sweep), values="lbd-demo/slope")
    assert fig.axes[0].lines[0].get_ydata() == pytest.approx([1e-9, 2e-9, 3e-9])
    # a plain reader leaves them out
    assert list(lbd.load(sweep).values) == ["v"]


def test_a_plugins_file_results_may_hold_values_over_the_files_axes(viewer, sweep):
    from lbd.plugins import DataValue
    from lbd_viewer import plugin_results

    _, state = viewer
    store = plugin_results.for_state(state)
    good = {"slope": DataValue(np.arange(3.0), ["p"], unit="dB/Hz", label="Slope")}
    page = store.propose(state, "lbd-demo", sweep, good, {"contribution": "test"}, "a test")
    assert page["contents"] == "1 value over the file's axes"
    for bad, words in (({"x": DataValue(np.arange(4.0), ["p"])}, r"one number per point, \(3,\)"),
                       ({"x": DataValue(np.arange(3.0), ["voltage"])}, "no fixed axis 'voltage'")):
        with pytest.raises(plugin_results.Refused, match=words):
            store.propose(state, "lbd-demo", sweep, bad, {"contribution": "test"}, "a test")
    with pytest.raises(ValueError, match="dimension"):
        DataValue(np.zeros((2, 2)), ["p"])


# ---- results an analysis names itself (results = "from_function"): the demo's polynomial


def run_poly(client, o, params, **more):
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/analyses",
                    json={"plugin": "lbd-demo", "name": "poly_fit", "params": params, **more})
    assert r.status_code == 200, r.text
    end = time.monotonic() + 60
    while True:
        page = client.get(f"/api/explore/{o['session']}/analyses/{r.json()['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            assert page["state"] == "done", page
            return page
        time.sleep(0.05)


def test_an_analysis_naming_its_results_makes_the_table_from_its_first_answer(viewer, sweep):
    client, _ = viewer
    page = run_poly(client, open_view(client, sweep), {"degree": 2, "hold_c0": True})
    assert page["named"] is True
    assert page["columns"] == [{"name": "c0", "title": "c0", "unit": "dB"}, {"name": "c1", "title": "c1", "unit": "dB/Hz"},
                               {"name": "c2", "title": "c2", "unit": "dB/Hz^2"}]
    row = page["rows"][1]
    assert row["fixed"] == ["c0"] and row["numbers"]["c0"] == [0.0, None]
    assert [s["name"] for s in row["summary"]] == ["r_squared"] and row["points"] == 41
    assert [c["label"] for c in row["curves"]] == ["Polynomial"]
    # each named result over the swept axes, so "Plot this parameter" works per result
    assert {"lbd-demo/c1", "lbd-demo/c1_error", "lbd-demo/c2", "lbd-demo/polynomial"} <= made_names(page)
    c1 = plugin_values.made().of(sweep)["lbd-demo/c1"]
    assert c1.axes == ["p"] and c1.unit == "dB/Hz"
    # another parameter: other names, from that run's first answer
    page = run_poly(client, open_view(client, sweep), {"degree": 1})
    assert [c["name"] for c in page["columns"]] == ["c0", "c1"] and page["rows"][0]["fixed"] == []


def test_a_run_over_every_slider_position_holds_each_named_result(viewer, cube):
    client, _ = viewer
    o = open_view(client, cube, {"kind": "curve", "x": "f", "series": "p", "index": {"B": 0}})
    page = run_poly(client, o, {"degree": 1}, over="all")
    assert len(page["rows"]) == 6 and not any(r["error"] for r in page["rows"])
    c1 = plugin_values.made().of(cube)["lbd-demo/c1"]
    assert c1.axes == ["B", "p"] and c1.data == pytest.approx(np.array([[1, 2, 3], [2, 4, 6]]) * 1e-9)


def _named_run(values=()):
    from lbd_viewer import plugin_explore as pe

    run = pe.Run(id=0, plugin="lbd-x", plugin_name="X", version="1", name="fit", title="Fit", params={}, along="x",
                 columns=[], total=3, form=None, source={"input": "shown", "colors": []}, named=True,
                 values=[{"name": v, "title": v, "unit": "", "over_data": False} for v in values])
    return run, pe


@pytest.mark.parametrize("answers, expected", [
    ([["a", "b"], ["b", "a"]], None),
    ([["a", "b"], ["a", "c"]], "named its results a, c; its first answer named a, b (every answer of a run names the same results)"),
    ([["a", "a"]], "named two of its results 'a': each name once"),
    ([["Amp"]], "named one of its results 'Amp'"),
    ([["model"]], "named results as its values: model"),
    ([[f"p{k}" for k in range(101)]], "named 101 results; at most 100"),
])
def test_named_results_are_refused_with_the_reason(answers, expected):
    from lbd.plugins import api

    run, pe = _named_run(values=["model"])
    problem = None
    for k, names in enumerate(answers):
        problem = pe._take(pe.Row(index=k, at=str(k)), api.Analysis(numbers=[api.Number(n, 1.0) for n in names]), run, None, api)
        if problem:
            break
    assert (problem is None) if expected is None else problem.startswith(expected), problem
    if expected is None:
        assert [c["name"] for c in run.columns] == ["a", "b"]


def test_a_named_result_in_another_unit_than_its_first_answer_is_refused():
    from lbd.plugins import api

    run, pe = _named_run()
    assert pe._take(pe.Row(index=0, at="0"), api.Analysis(numbers=[api.Number("a", 1.0, unit="V")]), run, None, api) is None
    problem = pe._take(pe.Row(index=1, at="1"), api.Analysis(numbers=[api.Number("a", 1.0, unit="mV")]), run, None, api)
    assert problem == "gave a in 'mV'; its first answer gave it in 'V' (every answer of a run gives a result in the same unit)"


def test_a_results_error_is_drawn_as_error_bars(viewer, sweep):
    """Review A4: a result over the swept axes opened as curves (Plot this parameter) with its error
    beside it, `<plugin>/<name>_error` as LBD places them, is drawn with error bars in its colour,
    and the limits show them; the error opened alone has none."""
    from lbd_viewer import versions

    client, state = viewer

    def value(name, data):
        return lbd.Value(name, np.asarray(data), ["p"], unit="dB", label=name, shape=(3,), dtype="float64")

    made = {"lbd-x/a": value("lbd-x/a", [1.0, 2.0, 3.0]), "lbd-x/a_error": value("lbd-x/a_error", [0.1, 0.2, 0.5])}
    plugin_values.made().put(sweep, "lbd-x", "fit", made, versions.content(sweep))
    o = open_view(client, sweep, {"values": ["lbd-x/a"]})
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    s = state.explore.get(o["session"])
    (bars,) = s.error_artists
    lows_highs = [(seg[0][1], seg[1][1]) for seg in bars.lines[2][0].get_segments()]
    assert lows_highs == pytest.approx([(0.9, 1.1), (1.8, 2.2), (2.5, 3.5)])
    assert bars.lines[2][0].get_color()[0] == pytest.approx(matplotlib_rgba(s.lines[0].get_color()))
    assert s.full[1][0] < 0.9 and s.full[1][1] > 3.5
    o = open_view(client, sweep, {"values": ["lbd-x/a_error"]})
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    assert state.explore.get(o["session"]).error_artists == []


def matplotlib_rgba(colour):
    from matplotlib.colors import to_rgba

    return to_rgba(colour)
