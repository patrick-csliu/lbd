"""lbd-peaks' tests, with fixed results: a known peak is found within a stated tolerance, the same
seed gives the same numbers, and every part works in a viewer that loads the plugin from this
folder (the analysis with its seed, Save as .lbd, results kept in the file, a metadata proposal,
the operation, the value form, the error bars on a figure).

Run: uv run pytest examples/plugins/lbd-peaks/tests (scripts/test_all.py's plugins suite runs them)."""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd.plugins import Grid, Quantity
from lbd.plugins.testing import Plugin, context

PLUGIN = Path(__file__).resolve().parents[1]

# The known peak: a bell (Gaussian) at 3.2 s, 0.5 s wide at half its height, 2 V above a level of
# 0.5 V, sampled every 0.01 s, with noise of 0.01 V from a fixed seed.
CENTRE, FWHM, TOP, LEVEL = 3.2, 0.5, 2.0, 0.5
X = np.linspace(0.0, 6.0, 601)
# Tolerances: the position within half a sample step, the width within 2 %, the height within
# three times the noise.
POSITION_TOL, WIDTH_TOL, HEIGHT_TOL = 0.005, 0.02 * FWHM, 0.03


def bell(x=X, centre=CENTRE, noise=0.01, seed=5):
    sigma = FWHM / (2 * np.sqrt(2 * np.log(2)))
    y = LEVEL + TOP * np.exp(-0.5 * ((x - centre) / sigma) ** 2)
    return y + noise * np.random.default_rng(seed).standard_normal(x.shape)


@pytest.fixture(autouse=True)
def plugin_code(monkeypatch):
    """The plugin's code imported from its folder for the tests that call it directly; forgotten after."""
    monkeypatch.setattr(sys, "path", [str(PLUGIN / "src"), *sys.path])
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("lbd_peaks"):
            del sys.modules[name]


def ctx(seed=None):
    return context("lbd-peaks", "0.1.0", seed=seed)          # the Context LBD hands a call


def grid(y, x=X):
    return Grid(a=np.atleast_2d(y), x=x, value=Quantity("signal", "V"), xq=Quantity("time", "s"))


# ---- the functions, called directly -------------------------------------------------------------

def test_the_manifest_is_usable():
    import lbd.plugins

    (found,) = lbd.plugins.discover(dev_folders=[PLUGIN], environment=False)
    assert found.id == "lbd-peaks" and found.error is None
    kinds = {kind for kind, _ in found.manifest.contributions.items()}
    assert kinds == {"operations", "analyses", "value_forms", "drawing_additions", "file_actions"}
    assert found.manifest.contribution("value_forms", "magnitude_squared").title == "|value|² (magnitude squared)"


def test_a_known_peak_is_found_within_the_tolerance():
    from lbd_peaks import finding

    (p,) = finding.find(X, bell(), count=1)
    assert abs(p.position - CENTRE) < POSITION_TOL
    assert abs(p.width - FWHM) < WIDTH_TOL
    assert abs(p.height - (LEVEL + TOP)) < HEIGHT_TOL


def test_the_analysis_gives_the_peak_and_the_same_seed_gives_the_same_numbers():
    from lbd_peaks.explore import find_peaks

    first = find_peaks(grid(bell()), peaks=2, ctx=ctx(seed=42))
    again = find_peaks(grid(bell()), peaks=2, ctx=ctx(seed=42))
    other = find_peaks(grid(bell()), peaks=2, ctx=ctx(seed=43))
    numbers = {n.name: n for n in first.numbers}
    assert abs(numbers["position_1"].value - CENTRE) < POSITION_TOL
    assert abs(numbers["width_1"].value - FWHM) < WIDTH_TOL
    assert 0 < numbers["position_1"].error < 0.01                       # an error from the noise
    assert np.isnan(numbers["position_2"].value) and first.notes == [
        "1 of 2 peaks found with a prominence of at least 0.1 of the trace's span"]
    same = lambda result: [(n.value, n.error) for n in result.numbers[:3]]      # noqa: E731 (peak 1's)
    assert same(first) == same(again) and same(first) != same(other)
    assert [m.label for m in first.marks] == ["peak 1"] and [c.label for c in first.curves] == ["width 1"]


def test_the_analysis_as_lbd_calls_it_gives_the_same_numbers():
    """In the plugin's own process, as LBD's worker calls it (lbd.plugins.testing.Plugin): the
    grid and the answer cross between the processes, and the seed gives the same numbers."""
    from lbd_peaks.explore import find_peaks

    with Plugin(PLUGIN) as plugin:
        called = plugin.call("analyses/find_peaks", grid=grid(bell()), peaks=1, seed=42)
    here = find_peaks(grid(bell()), peaks=1, ctx=ctx(seed=42))
    assert [(n.name, n.value, n.error) for n in called.value.numbers] == [(n.name, n.value, n.error) for n in here.numbers]


def test_dips_and_two_peaks_the_most_prominent_first():
    from lbd_peaks import finding

    y = bell() + 0.5 * (bell(centre=1.0, noise=0) - LEVEL)
    found = finding.find(X, y, count=2)
    assert [round(p.position, 2) for p in found] == [CENTRE, 1.0]
    (dip,) = finding.find(X, -bell(), look_for="dips", count=1)
    assert abs(dip.position - CENTRE) < POSITION_TOL and abs(dip.height + LEVEL + TOP) < HEIGHT_TOL


def test_smoothing_keeps_missing_values_and_refuses_an_even_window():
    from lbd.plugins import PluginError
    from lbd_peaks.explore import smooth

    y = bell()
    y[10] = np.nan
    out = smooth(grid(y), window=11, order=2).a[0]
    assert np.isnan(out[10]) and np.isfinite(out[11]) and np.std(np.diff(out[100:200])) < np.std(np.diff(y[100:200]))
    with pytest.raises(PluginError, match="odd number"):
        smooth(grid(y), window=10)


def test_a_file_whose_first_value_is_a_single_number(tmp_path):
    """Review 30e #18: a single number first (a value without axes) is passed over; a file with
    only single numbers is said in words, not as a problem in the plugin."""
    from lbd.plugins import PluginError
    from lbd_peaks.files import peaks_of_file

    d = lbd.Dataset(title="with a number first")
    d.add_value("temperature", 0.02, unit="K")
    d.add_axis("time", X, unit="s")
    d.add_value("signal", bell(), axes="time", unit="V")
    d.save(tmp_path / "f.lbd")
    name, along, x_unit, unit, rows = peaks_of_file(tmp_path / "f.lbd")
    assert (name, along, x_unit, unit) == ("signal", "time", "s", "V") and abs(rows[0][1].position - CENTRE) < POSITION_TOL
    only = lbd.Dataset(title="numbers")
    only.add_value("temperature", 0.02, unit="K")
    only.save(tmp_path / "n.lbd")
    with pytest.raises(PluginError, match="single numbers have none"):
        peaks_of_file(tmp_path / "n.lbd")


def test_the_value_form_and_the_error_bars():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lbd.plugins import PlotData, PluginError
    from lbd_peaks.drawing import error_bars
    from lbd_peaks.explore import magnitude_squared

    np.testing.assert_array_equal(magnitude_squared(np.array([[3 + 4j, 1j]]), axis=1), [[25.0, 1.0]])
    fig, ax = plt.subplots()
    traces = np.array([[1.0, 2.0, 3.0], [3.0, 4.0, 5.0]])
    error_bars(ax, PlotData(values={"v": grid(traces, x=np.array([0.0, 1.0, 2.0]))}))
    (bars,) = [c for c in ax.containers if c.get_label() == "Mean ± spread"]
    np.testing.assert_allclose(bars.lines[0].get_ydata(), [2.0, 3.0, 4.0])
    segments = bars.lines[2][0].get_segments()
    np.testing.assert_allclose([s[1][1] - s[0][1] for s in segments], [2 * np.sqrt(2)] * 3)   # ± one deviation
    with pytest.raises(PluginError, match="two or more traces"):
        error_bars(ax, PlotData(values={"v": grid(traces[:1], x=np.array([0.0, 1.0, 2.0]))}))
    plt.close(fig)


# ---- in a viewer that loads the plugin from its folder -----------------------------------------

@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    from fastapi.testclient import TestClient

    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    root = tmp_path_factory.mktemp("lbd_peaks")
    data = root / "data"
    data.mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[PLUGIN])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.state = state                                   # for the tests that look at Explore's numbers
    client.post("/api/roots", json={"path": str(data)}).raise_for_status()
    yield client, data
    state.close()


@pytest.fixture(scope="module")
def series(viewer):
    """Three traces of the known peak, each with other noise (a file in the viewer's data folder)."""
    _, data = viewer
    d = lbd.Dataset(title="Peak series")
    d.add_axis("repeat", np.array([1.0, 2.0, 3.0]), label="Repeat")
    d.add_axis("time", X, unit="s", label="Time")
    d.add_value("signal", np.array([bell(seed=s) for s in (1, 2, 3)]), axes=["repeat", "time"], unit="V", label="Signal")
    path = data / "peak series.lbd"
    d.save(path)
    return path


def explore(client, path):
    r = client.post("/api/explore", json={"path": str(path), "spec": {"kind": "curve", "x": "time", "series": "repeat"},
                                          "width": 640, "height": 420, "dpr": 1})
    assert r.status_code == 200, r.text
    return r.json()["session"]


def run(client, session, seed, **params):
    r = client.post(f"/api/explore/{session}/analyses", json={"plugin": "lbd-peaks", "name": "find_peaks",
                                                              "params": {"peaks": 1, **params}, "seed": seed})
    assert r.status_code == 200, r.text
    end = time.monotonic() + 60
    while True:
        page = client.get(f"/api/explore/{session}/analyses/{r.json()['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            return page
        time.sleep(0.05)


def test_in_the_viewer_the_analysis_finds_the_peak_per_trace_and_saves_with_its_seed(viewer, series):
    client, data = viewer
    client.post("/api/plugins/lbd-peaks/on").raise_for_status()
    session = explore(client, series)
    first, again = run(client, session, seed=7), run(client, session, seed=7)
    assert first["state"] == "done" and first["seed"] == 7 and len(first["rows"]) == 3
    positions = [row["numbers"]["position_1"][0] for row in first["rows"]]
    assert all(abs(p - CENTRE) < POSITION_TOL for p in positions), positions
    assert [row["numbers"] for row in first["rows"]] == [row["numbers"] for row in again["rows"]]
    target = data / "peaks found.lbd"
    r = client.post(f"/api/explore/{session}/analyses/{first['run']}/save", json={"path": str(target)})
    assert r.status_code == 200, r.text
    saved = lbd.load(target)
    np.testing.assert_allclose(saved["position_1"].data, positions)
    note = saved.meta["derived_from"]
    assert note["plugin"] == "lbd-peaks" and note["contribution"] == "analyses/find_peaks" and note["seed"] == 7


def test_in_the_viewer_the_operation_and_the_value_form_work(viewer):
    client, data = viewer
    client.post("/api/plugins/lbd-peaks/on").raise_for_status()
    ops = {o["name"]: o for o in client.get("/api/operations").json()["operations"]}
    assert ops["lbd-peaks:smooth"]["parameters"]["window"]["default"] == 11
    forms = [e for e in client.get("/api/places").json()["value_forms"] if e.get("name") == "lbd-peaks:magnitude_squared"]
    assert forms and forms[0]["plugin"] == {"id": "lbd-peaks", "version": "0.1.0"}
    d = lbd.Dataset(title="Complex")
    d.add_axis("t", np.linspace(0.0, 1.0, 11), unit="s")
    d.add_value("z", np.full(11, 3 + 4j), axes="t", unit="V")
    path = d.save(data / "complex.lbd")
    r = client.post("/api/explore", json={"path": str(path), "width": 400, "height": 300, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "t", "complex": "lbd-peaks:magnitude_squared"}})
    assert r.status_code == 200, r.text
    session = r.json()["session"]
    client.post(f"/api/explore/{session}/render", json={"settings": {}}).raise_for_status()
    shown = client.state.explore.get(session)
    assert shown.ax.get_ylabel().startswith("|z|²") and shown.grid_shown(None).a[0, 0] == pytest.approx(25.0)
    smoothed = client.post("/api/explore", json={"path": str(path), "width": 400, "height": 300, "dpr": 1,
                                                 "spec": {"kind": "curve", "x": "t", "complex": "abs"}}).json()
    frame = client.post(f"/api/explore/{smoothed['session']}/render", json={"settings": {"ops": [
        {"op": "lbd-peaks:smooth", "plugin": "lbd-peaks", "version": "0.1.0", "params": {"window": 5, "order": 2}}]}})
    assert frame.status_code == 200 and json.loads(frame.headers["X-LBD-Frame"])["ops"]["notes"] == [None]


def test_in_the_viewer_a_figure_draws_the_error_bars(viewer, series):
    import re

    client, data = viewer
    client.post("/api/plugins/lbd-peaks/on").raise_for_status()
    d = lbd.load(series)
    d.plot = {"kind": "curve", "values": ["signal"], "x": "time", "series": "repeat",
              "drawings": [{"type": "lbd-peaks:error_bars", "options": {"every": 50}}], "plugins": {"lbd-peaks": "0.1.0"}}
    path = d.save(data / "with error bars.lbd")
    r = client.post("/api/render", json={"path": str(path)})
    assert r.status_code == 200, r.text
    picture = r.json()
    assert not [w for w in picture["warnings"] if "lbd-peaks" in w], picture["warnings"]
    assert re.search(r'<g id="lbd-peaks-error-bars', picture["svg"])


def call(client, name, path, **args):
    r = client.post("/api/plugins/lbd-peaks/call", json={"kind": "file_actions", "name": name,
                                                         "args": {"path": str(path), **args}})
    assert r.status_code == 200, r.text
    return r.json()


def test_in_the_viewer_results_are_kept_in_the_file_and_metadata_proposed_after_confirming(viewer, series):
    client, _ = viewer
    client.post("/api/plugins/lbd-peaks/on").raise_for_status()
    answer = call(client, "keep_peaks", series)
    (asked,) = answer["proposals"]
    assert lbd.load(series).meta.get("peaks") is None                  # nothing written before confirming
    client.post(f"/api/plugins/proposals/{asked['id']}", json={}).raise_for_status()
    part = lbd.plugin_data(series, "lbd-peaks")
    assert part["value"] == "signal" and list(part["trace"]) == [0, 1, 2]
    assert all(abs(p - CENTRE) < POSITION_TOL for p in part["position"])

    (proposal,) = call(client, "propose_metadata", series)["proposals"]
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={"keys": ["peaks/count"]}).raise_for_status()
    meta = lbd.load(series).meta
    assert meta["peaks"]["count"] == 3 and "highest_at" not in meta["peaks"]       # only the ticked key
