"""lbd-fit wired into LBD (plan 35 §9): its manifest, and each part it adds, called directly and in
a viewer that loads the plugin from this folder: the analyses (a curve fitted trace by trace, with
its parameters named by the model, held fixed or bounded, errors from refits with LBD's seed; a map
fitted as one image; your fit script's model), their values and Keep in file, the operation (a
fitted background subtracted),
the value form (|value|²), the drawing addition (a model curve from given parameters, nothing
fitted), the metadata proposal (from the fit kept in the file), your fit scripts (the setting, the
command that checks them, the status item's rows) and the status item's counts (LBD counts them).

Run: uv run pytest examples/plugins/lbd-fit/tests (scripts/test_all.py's plugins suite runs them)."""

import json
import re
import sys
import textwrap
import time
from pathlib import Path

import h5py
import numpy as np
import pytest

import lbd
from lbd.plugins import Grid, PlotData, PluginError, Quantity
from lbd.plugins.testing import Plugin, context

PLUGIN = Path(__file__).resolve().parents[1]
X = np.linspace(0.0, 10.0, 201)


@pytest.fixture(autouse=True)
def plugin_code(monkeypatch):
    """The plugin's code imported from its folder for the tests that call it directly; forgotten after."""
    monkeypatch.setattr(sys, "path", [str(PLUGIN / "src"), *sys.path])
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("lbd_fit"):
            del sys.modules[name]


def grid(y, x=X, labels=()):
    return Grid(a=np.atleast_2d(y), x=x, value=Quantity("signal", "V"), xq=Quantity("time", "s"), labels=list(labels))


def kept_fit(path, centre, model="gaussian"):
    """A fit kept in the file as Keep in file keeps it (spec §1.10), written here by hand: a
    parameter, its error and the fit, NaN where a curve failed."""
    with h5py.File(path, "a") as f:
        g = f.require_group("plugins").create_group("lbd-fit")
        g.attrs.update({"plugin": "lbd-fit", "version": "0.1.0", "written": "2026-12-06T10:00:00.000Z",
                        "from": json.dumps({"contribution": "fit_curve", "parameters": {"model": model}})})
        g["centre"] = np.asarray(centre, dtype=float)
        g["centre_error"] = np.zeros(len(centre))
        g["fit"] = np.zeros(3)


def a_file(path, title="Peak"):
    d = lbd.Dataset(title=title)
    d.add_axis("time", X, unit="s")
    d.add_value("signal", np.exp(-0.5 * ((X - 4) / 0.7) ** 2), axes="time", unit="V")
    return d.save(path)


# ---- the manifest -------------------------------------------------------------------------------

def test_the_manifest_is_usable():
    import lbd.plugins

    (found,) = lbd.plugins.discover(dev_folders=[PLUGIN], environment=False)
    assert found.id == "lbd-fit" and found.error is None
    kinds = {kind for kind, _ in found.manifest.contributions.items()}
    assert kinds == {"analyses", "operations", "value_forms", "drawing_additions", "file_actions", "commands",
                     "status_items"}
    fit = found.manifest.contribution("analyses", "fit_curve")
    assert fit.results == "from_function" and fit.random is True and [v.name for v in fit.values] == ["fit", "residuals"]
    assert found.manifest.contribution("file_actions", "propose_metadata").shortcut is True
    (item,) = found.manifest.contributions.status_items
    assert [(c.title, c.search) for c in item.counts] == [("Not fitted yet", "-meta.fit.model:*"),
                                                          ("Fit failed", "meta.fit.failed:>0")]
    assert found.manifest.settings["scripts"]["items"]["x-lbd-kind"] == "file"
    # your fit scripts are offered beside the built-in models, one choice each (review A1)
    for name in ("fit_curve", "fit_map"):
        parameters = found.manifest.contribution("analyses", name).parameters
        assert parameters["model"]["x-lbd-choices-from"] == "scripts" and "script" not in parameters


# ---- the analyses -------------------------------------------------------------------------------

AMPLITUDE, CENTRE, SIGMA, OFFSET = 2.0, 4.0, 0.7, 0.3


def peak(centre=CENTRE, seed=1, noise=0.02):
    clean = OFFSET + AMPLITUDE * np.exp(-0.5 * ((X - centre) / SIGMA) ** 2)
    return clean + noise * np.random.default_rng(seed).standard_normal(X.shape)


def numbers(result):
    return {n.name: n for n in result.numbers}


def test_a_curve_is_fitted_with_its_parameters_named_by_the_model_and_its_values():
    from lbd_fit.explore import fit_curve

    result = fit_curve(grid(peak()), model="gaussian", ctx=context("lbd-fit", "0.1.0", seed=1))
    got = numbers(result)
    assert list(got) == ["amplitude", "centre", "sigma", "offset"]
    assert abs(got["centre"].value - CENTRE) < 5 * got["centre"].error and got["centre"].unit == "s"
    assert got["amplitude"].unit == "V" and not any(n.fixed for n in result.numbers)
    assert [(n.name, n.unit) for n in result.summary] == [("r_squared", ""), ("reduced_chi_squared", "V²"),
                                                          ("n_points", "")]
    assert result.summary[0].value > 0.99 and result.summary[2].value == len(X)
    assert result.notes == ["errors from the fit's covariance (no refits: the run's seed is unused)"]
    assert set(result.values) == {"fit", "residuals"} and result.values["fit"].shape == X.shape
    np.testing.assert_allclose(result.values["fit"] + result.values["residuals"], peak())


def test_held_fixed_and_bounds_and_what_cant_be_read_is_said():
    from lbd_fit.explore import fit_curve

    held = fit_curve(grid(peak()), model="gaussian", fixed="offset = 0.3", bounds="sigma = 0.1..1")
    got = numbers(held)
    assert got["offset"].fixed and got["offset"].value == 0.3 and got["offset"].error is None
    assert 0.1 <= got["sigma"].value <= 1
    for fixed, bounds, why in [("width = 1", "", "Held fixed: this model has no parameter 'width'"),
                               ("offset 0", "", "Held fixed: write name = value"),
                               ("", "sigma = 1", "Bounds: write sigma = low..high"),
                               ("", "sigma = a..", "Bounds: sigma = 'a' isn't a number")]:
        with pytest.raises(PluginError, match=why):
            fit_curve(grid(peak()), model="gaussian", fixed=fixed, bounds=bounds)
    with pytest.raises(PluginError, match="Too few points"):
        fit_curve(grid(peak()[:3], x=X[:3]), model="gaussian")


def test_refits_give_the_errors_and_the_same_seed_gives_the_same_numbers():
    from lbd_fit.explore import fit_curve

    def errors(seed):
        result = fit_curve(grid(peak()), model="gaussian", refits=20, ctx=context("lbd-fit", "0.1.0", seed=seed))
        assert result.notes[-1] == "errors from 20 refits of points drawn again at random"
        return [n.error for n in result.numbers]

    first = errors(7)
    assert first == errors(7) and first != errors(8) and all(0 < e < 0.1 for e in first)


def test_refits_need_lbds_seed_and_the_points_fitted_leave_missing_ones_out():
    """Review A8: refits without a context (LBD's seed) are refused, saying so; n_points counts the
    points fitted, not the missing ones the trace holds; without refits the seed is said unused."""
    from lbd_fit.explore import fit_curve

    with pytest.raises(PluginError, match="refits draw points at random with LBD's seed"):
        fit_curve(grid(peak()), model="gaussian", refits=5)
    y = peak()
    y[:10] = np.nan
    result = fit_curve(grid(y), model="gaussian")
    assert {n.name: n.value for n in result.summary}["n_points"] == len(X) - 10
    assert result.notes == ["10 points with a missing or infinite value or coordinate left out."]


def test_the_models_options_and_a_sum_of_peaks():
    from lbd_fit.explore import fit_curve

    poly = fit_curve(grid(1 + 2 * X + 0.5 * X ** 2), model="polynomial", degree=3)
    assert [n.name for n in poly.numbers] == ["c0", "c1", "c2", "c3"]
    two = peak() + AMPLITUDE * np.exp(-0.5 * ((X - 7.5) / SIGMA) ** 2)
    found = numbers(fit_curve(grid(two), model="gaussian_sum", peaks=2))
    assert sorted(round(found[f"centre_{k}"].value, 1) for k in (1, 2)) == [CENTRE, 7.5]


def test_your_fit_script_is_a_model_and_its_problems_are_said(tmp_path):
    from lbd_fit.explore import fit_curve, fit_map

    script = tmp_path / "rise.py"
    script.write_text("import numpy as np\ndef model(x, amplitude, rate):\n    return amplitude * (1 - np.exp(-rate * x))\n",
                      encoding="utf-8")
    rise = 3 * (1 - np.exp(-0.8 * X))
    got = numbers(fit_curve(grid(rise), model=str(script)))          # the form gives a script by its path
    assert got["rate"].value == pytest.approx(0.8, rel=1e-3)
    with pytest.raises(PluginError, match="isn't there"):
        fit_curve(grid(rise), model=str(tmp_path / "gone.py"))
    with pytest.raises(PluginError, match="rise.py fits curves; this analysis fits maps"):
        fit_map(map_grid(), model=str(script))
    script.write_text("def model(x, Rate):\n    return Rate * x\n", encoding="utf-8")      # read again: it changed
    with pytest.raises(PluginError, match="the parameter 'Rate' of model\\(\\) can't be a fit result's name"):
        fit_curve(grid(rise), model=str(script))


Y = np.linspace(-2.0, 2.0, 31)


def map_grid(y_unit="mm"):
    xx, yy = np.meshgrid(X, Y)
    a = 0.1 + 1.5 * np.exp(-0.5 * (((xx - 5) / 1.2) ** 2 + ((yy - 0.5) / 0.6) ** 2))
    return Grid(a=a, x=X, t=Y, value=Quantity("signal", "V"), xq=Quantity("time", "s"), tq=Quantity("position", y_unit))


def test_a_map_is_fitted_as_one_image_and_different_units_are_noted():
    from lbd_fit.explore import fit_map

    result = fit_map(map_grid(), model="gaussian_2d")
    got = numbers(result)
    assert got["x0"].value == pytest.approx(5.0, abs=1e-3) and got["y0"].unit == "mm"
    assert result.values["fit"].shape == (len(Y), len(X))
    assert "x and y have different units: sigma_x and sigma_y are given in each axis's unit" in result.notes[-1]
    assert not fit_map(map_grid("s"), model="gaussian_2d").notes
    plane = numbers(fit_map(map_grid(), model="plane"))
    assert list(plane) == ["slope_x", "slope_y", "offset"] and plane["slope_x"].unit == "V/s"


def test_the_analysis_as_lbd_calls_it_gives_the_same_numbers_from_the_same_seed():
    with Plugin(PLUGIN) as plugin:
        first = plugin.call("analyses/fit_curve", grid=grid(peak()), refits=10, seed=42)
        again = plugin.call("analyses/fit_curve", grid=grid(peak()), refits=10, seed=42)
    assert [(n.name, n.value, n.error) for n in first.value.numbers] == [(n.name, n.value, n.error) for n in again.value.numbers]


# ---- the operation and the value form -----------------------------------------------------------

def test_subtracting_a_fitted_background_leaves_the_peak_and_keeps_missing_values():
    from lbd_fit.explore import subtract_background

    peak = np.exp(-0.5 * ((X - 5) / 0.2) ** 2)
    y = 0.3 * X + 2.0 + peak
    y[7] = np.nan
    out = subtract_background(grid(y), degree=1)
    assert np.isnan(out.a[0, 7]) and out.value.label == "signal − background"
    assert np.nanmax(out.a[0, :50]) - np.nanmin(out.a[0, :50]) < 0.001     # the slope is gone
    assert np.nanmax(out.a[0]) == pytest.approx(1.0, abs=0.1)              # the peak stays
    flat = subtract_background(grid([1.0, 2.0, 3.0], x=np.array([0.0, 1.0, 2.0])), degree=0)
    np.testing.assert_allclose(flat.a[0], [-1.0, 0.0, 1.0])
    curved = subtract_background(grid(1 + X ** 2), degree=2)
    assert np.nanmax(np.abs(curved.a)) < 1e-6


def test_a_trace_too_short_for_the_background_says_which():
    from lbd_fit.explore import subtract_background

    short = grid([[1.0, np.nan, np.nan], [1.0, 2.0, 4.0]], x=np.array([0.0, 1.0, 2.0]), labels=["a", "b"])
    with pytest.raises(PluginError, match="trace a: Too few points"):
        subtract_background(short, degree=1)


def test_the_value_form():
    from lbd_fit.explore import magnitude_squared

    np.testing.assert_array_equal(magnitude_squared(np.array([[3 + 4j, 1j]]), axis=1), [[25.0, 1.0]])


# ---- the drawing addition -----------------------------------------------------------------------

def test_the_model_curve_is_drawn_from_the_given_parameters_and_bad_ones_are_said():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lbd_fit.drawing import model_curve

    fig, ax = plt.subplots()
    data = PlotData(values={"signal": grid(np.zeros_like(X))})
    model_curve(ax, data, model="gaussian", parameters="amplitude = 2, centre = 4, sigma = 0.5, offset = 1",
                points=101, label="Theory")
    (line,) = [ln for ln in ax.lines if ln.get_label() == "Theory"]
    assert len(line.get_xdata()) == 101 and line.get_linestyle() == "--"
    assert max(line.get_ydata()) == pytest.approx(3.0) and line.get_xdata()[0] == 0.0
    for text, why in [("amplitude = 2", "give centre, sigma, offset too"),
                      ("width = 1", "no parameter 'width'"),
                      ("amplitude 2", "name = value"),
                      ("amplitude = two, centre = 1, sigma = 1, offset = 0", "isn't a number")]:
        with pytest.raises(PluginError, match=why):
            model_curve(ax, data, model="gaussian", parameters=text)
    plt.close(fig)


# ---- the metadata proposal ----------------------------------------------------------------------

def test_metadata_is_proposed_from_the_fit_kept_in_the_file(tmp_path):
    from lbd_fit.files import propose_metadata

    path = a_file(tmp_path / "f.lbd")
    assert propose_metadata(path).startswith("No fit is kept in f.lbd")
    kept_fit(path, [4.0, np.nan, 4.1])
    proposal = propose_metadata(path)
    assert proposal.changes == {"fit/model": "Gaussian", "fit/curves": 3, "fit/failed": 1}
    assert "lbd-fit 0.1.0" in proposal.why


# ---- your fit scripts ---------------------------------------------------------------------------

def scripts(tmp_path):
    good = tmp_path / "rise.py"
    good.write_text(textwrap.dedent('''
        import numpy as np
        title = "Exponential rise"
        def model(x, amplitude, rate):
            return amplitude * (1 - np.exp(-rate * x))
        '''), encoding="utf-8")
    broken = tmp_path / "broken.py"
    broken.write_text("def model(x, a):\n    return a *\n", encoding="utf-8")
    return [str(good), str(broken)]


def test_your_scripts_are_checked_and_one_that_cant_be_used_is_said_with_its_file(tmp_path):
    from lbd_fit.yours import check_scripts, status

    ctx = context("lbd-fit", "0.1.0", settings={"scripts": scripts(tmp_path)})
    text = check_scripts(ctx)
    assert text.splitlines()[0] == "Fit: 1 of 2 fit scripts can be used."
    assert "- Exponential rise (rise.py): curves; parameters amplitude, rate" in text
    assert re.search(r"can't be used: The fit script .*broken\.py, line 2: its Python can't be read", text)
    rows = dict(status(ctx))
    assert rows["Built-in models"] == 10 and rows["Your fit scripts"].startswith("1 (1 can't be used")
    assert check_scripts(context("lbd-fit", "0.1.0", settings={"scripts": []})).startswith("Fit: you have no fit scripts")


# ---- in the plugin's own process, as LBD calls it -----------------------------------------------

def test_the_parts_as_lbd_calls_them(tmp_path):
    with Plugin(PLUGIN) as plugin:
        called = plugin.call("operations/subtract_background", grid=grid(3.0 + 0 * X), degree=0)
        text = plugin.call("commands/check_scripts", settings={"scripts": scripts(tmp_path)})
    assert np.nanmax(np.abs(called.value.a)) < 1e-12
    assert text.value.startswith("Fit: 1 of 2")


# ---- in a viewer that loads the plugin from its folder -----------------------------------------

@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    from fastapi.testclient import TestClient

    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    root = tmp_path_factory.mktemp("lbd_fit")
    data = root / "data"
    data.mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[PLUGIN])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.state = state
    client.post("/api/roots", json={"path": str(data)}).raise_for_status()
    client.post("/api/plugins/lbd-fit/on").raise_for_status()
    yield client, data
    state.close()


def test_in_the_viewer_the_operation_and_the_value_form_work(viewer):
    client, data = viewer
    ops = {o["name"]: o for o in client.get("/api/operations").json()["operations"]}
    assert ops["lbd-fit:subtract_background"]["parameters"]["degree"]["default"] == 1
    d = lbd.Dataset(title="Complex")
    d.add_axis("t", np.linspace(0.0, 1.0, 11), unit="s")
    d.add_value("z", np.full(11, 3 + 4j), axes="t", unit="V")
    path = d.save(data / "complex.lbd")
    r = client.post("/api/explore", json={"path": str(path), "width": 400, "height": 300, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "t", "complex": "lbd-fit:magnitude_squared"}})
    assert r.status_code == 200, r.text
    session = r.json()["session"]
    client.post(f"/api/explore/{session}/render", json={"settings": {}}).raise_for_status()
    shown = client.state.explore.get(session)
    assert shown.ax.get_ylabel().startswith("|z|²") and shown.grid_shown(None).a[0, 0] == pytest.approx(25.0)
    frame = client.post(f"/api/explore/{session}/render", json={"settings": {"ops": [
        {"op": "lbd-fit:subtract_background", "plugin": "lbd-fit", "version": "0.1.0", "params": {"degree": 0}}]}})
    assert frame.status_code == 200 and json.loads(frame.headers["X-LBD-Frame"])["ops"]["notes"] == [None]
    assert np.nanmax(np.abs(client.state.explore.get(session).grid_shown(None).a)) < 1e-9


def test_in_the_viewer_a_figure_draws_the_model_curve(viewer):
    client, data = viewer
    d = lbd.load(a_file(data / "for a figure.lbd"))
    d.plot = {"kind": "curve", "values": ["signal"], "x": "time", "plugins": {"lbd-fit": "0.1.0"},
              "drawings": [{"type": "lbd-fit:model_curve",
                            "options": {"model": "gaussian", "parameters": "amplitude = 1, centre = 4, sigma = 0.7, offset = 0"}}]}
    path = d.save(data / "with a model curve.lbd")
    r = client.post("/api/render", json={"path": str(path)})
    assert r.status_code == 200, r.text
    picture = r.json()
    assert not [w for w in picture["warnings"] if "lbd-fit" in w], picture["warnings"]
    assert re.search(r'<g id="lbd-fit-model-curve', picture["svg"])


def test_in_the_viewer_a_sweep_is_fitted_kept_in_the_file_proposed_as_metadata_and_counted(viewer):
    client, data = viewer
    centres = [3.0, 4.0, 5.0]
    d = lbd.Dataset(title="Peaks")
    d.add_axis("power", np.array([-30.0, -20.0, -10.0]), unit="dBm")
    d.add_axis("time", X, unit="s")
    d.add_value("signal", np.array([peak(c, seed=k) for k, c in enumerate(centres)]), axes=["power", "time"], unit="V")
    path = d.save(data / "peaks.lbd")
    o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "time", "series": "power"}}).json()
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/analyses",
                    json={"plugin": "lbd-fit", "name": "fit_curve", "params": {"model": "gaussian"}, "seed": 3})
    assert r.status_code == 200, r.text
    end = time.monotonic() + 120
    while True:
        page = client.get(f"/api/explore/{o['session']}/analyses/{r.json()['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert page["state"] == "done" and page["named"] is True, page
    assert [c["name"] for c in page["columns"]] == ["amplitude", "centre", "sigma", "offset"]
    assert [row["numbers"]["centre"][0] for row in page["rows"]] == pytest.approx(centres, abs=0.01)
    assert [s["name"] for s in page["rows"][0]["summary"]] == ["r_squared", "reduced_chi_squared", "n_points"]
    assert [c["label"] for c in page["rows"][0]["curves"]] == ["the fitted curve"]                  # dashed over the data
    assert {"lbd-fit/fit", "lbd-fit/residuals", "lbd-fit/centre", "lbd-fit/centre_error"} <= {m["name"] for m in page["made"]}

    asked = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/keep")
    assert asked.status_code == 200, asked.text
    client.post(f"/api/plugins/proposals/{asked.json()['proposals'][0]['id']}", json={}).raise_for_status()
    kept = lbd.plugin_data(path, "lbd-fit")
    assert kept["fit"].shape == (3, len(X)) and kept["centre"] == pytest.approx(centres, abs=0.01)

    r = client.post("/api/plugins/lbd-fit/call", json={"kind": "file_actions", "name": "propose_metadata",
                                                        "args": {"path": str(path)}})
    assert r.status_code == 200, r.text
    (proposal,) = r.json()["proposals"]
    assert lbd.load(path).meta.get("fit") is None                       # nothing written before confirming
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={}).raise_for_status()
    assert lbd.load(path).meta["fit"] == {"model": "Gaussian", "curves": 3, "failed": 0}

    failed = a_file(data / "failed.lbd", "failed")                      # a fit kept with a failed curve
    kept_fit(failed, [4.0, np.nan, 4.1])
    (proposal,) = client.post("/api/plugins/lbd-fit/call", json={"kind": "file_actions", "name": "propose_metadata",
                                                                  "args": {"path": str(failed)}}).json()["proposals"]
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={}).raise_for_status()

    client.state.library.scan()
    end = time.monotonic() + 30
    while True:
        items = client.get("/api/plugins/status-counts").json()["plugins"]["lbd-fit"]["items"]["fitting"]
        counts = {c["name"]: c["count"] for c in items}
        library = len(list(data.glob("*.lbd")))
        if counts == {"not_fitted": library - 2, "failed": 1} or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert counts == {"not_fitted": library - 2, "failed": 1}


def run_page(client, session, params, timeout=120):
    """Run Fit a curve on the session's panel; its page once it ends."""
    r = client.post(f"/api/explore/{session}/analyses", json={"plugin": "lbd-fit", "name": "fit_curve", "params": params})
    assert r.status_code == 200, r.text
    end = time.monotonic() + timeout
    while True:
        page = client.get(f"/api/explore/{session}/analyses/{r.json()['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            return page
        time.sleep(0.1)


def test_in_the_viewer_your_fit_scripts_are_offered_beside_the_built_in_models(viewer, tmp_path):
    """Review A1: each script of the setting Your fit scripts is a choice of Model (by its file name),
    the call gives its path; one taken out of the setting is refused, saying so."""
    client, data = viewer
    rise = tmp_path / "rise.py"
    rise.write_text("import numpy as np\ndef model(x, amplitude, rate):\n    return amplitude * (1 - np.exp(-rate * x))\n",
                    encoding="utf-8")
    flat = tmp_path / "flat.py"
    flat.write_text("def model(x, level):\n    return level + 0 * x\n", encoding="utf-8")
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(rise), str(flat)]}}).raise_for_status()
    try:
        fit = next(p for p in client.get("/api/plugins").json()["plugins"] if p["id"] == "lbd-fit")
        (curve,) = [a for a in fit["manifest"]["contributions"]["analyses"] if a["name"] == "fit_curve"]
        choices = [(c["const"], c["title"]) for c in curve["parameters"]["model"]["oneOf"]]
        assert choices[0] == ("line", "Line") and choices[-2:] == [(str(rise), "rise.py"), (str(flat), "flat.py")]

        d = lbd.Dataset(title="Rise")
        d.add_axis("time", X, unit="s")
        d.add_value("signal", 3 * (1 - np.exp(-0.8 * X)), axes="time", unit="V")
        path = d.save(data / "rise.lbd")
        o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1,
                                              "spec": {"kind": "curve", "x": "time"}}).json()
        client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
        page = run_page(client, o["session"], {"model": str(rise)})
        assert page["state"] == "done" and [c["name"] for c in page["columns"]] == ["amplitude", "rate"], page
        assert page["rows"][0]["numbers"]["rate"][0] == pytest.approx(0.8, rel=1e-3)

        client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(flat)]}}).raise_for_status()
        r = client.post(f"/api/explore/{o['session']}/analyses",
                        json={"plugin": "lbd-fit", "name": "fit_curve", "params": {"model": str(rise)}})
        assert r.status_code == 400 and "isn't one of its choices now" in r.json()["detail"], r.text
    finally:
        client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": []}}).raise_for_status()


def test_in_the_viewer_a_fit_script_that_hangs_is_stopped(viewer, tmp_path):
    """Review A6: a script whose model never returns; Stop ends the call (its process, after LBD's
    few seconds of grace) and the run says it was stopped."""
    from lbd_viewer import plugin_explore

    client, data = viewer
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ndef model(x, level):\n    time.sleep(600)\n    return level + 0 * x\n", encoding="utf-8")
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(slow)]}}).raise_for_status()
    try:
        path = a_file(data / "to stop.lbd")
        o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1,
                                              "spec": {"kind": "curve", "x": "time"}}).json()
        session = o["session"]
        client.post(f"/api/explore/{session}/render", json={"settings": {}}).raise_for_status()
        r = client.post(f"/api/explore/{session}/analyses",
                        json={"plugin": "lbd-fit", "name": "fit_curve", "params": {"model": str(slow)}})
        assert r.status_code == 200, r.text
        run = plugin_explore.run_of(client.state.explore.get(session), r.json()["run"])
        end = time.monotonic() + 60
        while run.call is None and time.monotonic() < end:                 # its call is running (in the script)
            time.sleep(0.05)
        call = run.call
        assert call is not None and run.state == "running"
        time.sleep(0.5)
        client.post(f"/api/explore/{session}/analyses/{run.id}/stop").raise_for_status()
        end = time.monotonic() + 30
        while True:
            page = client.get(f"/api/explore/{session}/analyses/{run.id}").json()
            if page["state"] != "running" or time.monotonic() > end:
                break
            time.sleep(0.1)
        assert page["state"] == "stopped" and page["rows"] == [], page
        assert client.state.plugins.host.running(call) is None
    finally:
        client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": []}}).raise_for_status()


@pytest.mark.parametrize("name, spec, model", [
    ("fit_curve", {"kind": "curve", "x": "time"}, "Gaussian"),
    ("fit_map", {"kind": "heatmap", "x": "time", "y": "position"}, "2-D Gaussian (with rotation)"),
])
def test_in_the_viewer_one_curve_or_a_map_kept_in_the_file_is_proposed_as_metadata(viewer, name, spec, model):
    """A fit of one curve, or of a map as one image, keeps each parameter as one number (a dataset
    of shape ()); Propose fit metadata reads them (installer check: it said "holds no fit's parameters")."""
    client, data = viewer
    d = lbd.Dataset(title=name)
    if name == "fit_curve":
        d.add_axis("time", X, unit="s")
        d.add_value("signal", peak(), axes="time", unit="V")
    else:
        d.add_axis("position", Y, unit="mm")
        d.add_axis("time", X, unit="s")
        d.add_value("signal", map_grid().a, axes=["position", "time"], unit="V")
    path = d.save(data / f"kept {name}.lbd")
    o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1, "spec": spec}).json()
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/analyses", json={"plugin": "lbd-fit", "name": name, "params": {}})
    assert r.status_code == 200, r.text
    end = time.monotonic() + 120
    while True:
        page = client.get(f"/api/explore/{o['session']}/analyses/{r.json()['run']}").json()
        if page["state"] != "running" or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert page["state"] == "done", page
    asked = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/keep")
    assert asked.status_code == 200, asked.text
    client.post(f"/api/plugins/proposals/{asked.json()['proposals'][0]['id']}", json={}).raise_for_status()
    with h5py.File(path, "r") as f:
        assert f["plugins/lbd-fit/amplitude"].shape == ()                   # what Keep writes for one fit
    r = client.post("/api/plugins/lbd-fit/call", json={"kind": "file_actions", "name": "propose_metadata",
                                                        "args": {"path": str(path)}})
    assert r.status_code == 200, r.text
    (proposal,) = r.json()["proposals"]
    assert {c["key"]: c["new_text"] for c in proposal["changes"]} == {"fit/model": model, "fit/curves": "1", "fit/failed": "0"}


def test_in_the_viewer_a_fit_over_a_range_puts_its_values_back_on_every_point_nan_outside(viewer):
    """Review B3: Fit range crops the points the plugin is given; the fitted curve and the residuals
    it returns are put back on the file's points, NaN outside the range, on the page and in the file."""
    client, data = viewer
    d = lbd.Dataset(title="ranged")
    d.add_axis("time", X, unit="s")
    d.add_value("signal", peak(), axes="time", unit="V")
    path = d.save(data / "ranged.lbd")
    o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "time"}}).json()
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    page = run_page(client, o["session"], {"model": "gaussian", "fit_range": [2.0, 8.0]})
    assert page["state"] == "done", page
    inside = (X >= 2.0) & (X <= 8.0)
    assert page["rows"][0]["summary"][2]["value"] == inside.sum()           # n_points: those in the range
    (curve,) = page["rows"][0]["curves"]
    y = np.asarray(curve["y"], dtype=float)
    assert len(y) == len(X) and np.isnan(y[~inside]).all() and np.isfinite(y[inside]).all()

    asked = client.post(f"/api/explore/{o['session']}/analyses/{page['run']}/keep")
    assert asked.status_code == 200, asked.text
    client.post(f"/api/plugins/proposals/{asked.json()['proposals'][0]['id']}", json={}).raise_for_status()
    kept = lbd.plugin_data(path, "lbd-fit")
    for name in ("fit", "residuals"):
        a = np.asarray(kept[name], dtype=float)
        assert a.shape == X.shape and np.isnan(a[~inside]).all() and np.isfinite(a[inside]).all(), name
    assert np.nanmax(np.abs(kept["fit"] - peak())) < 0.1                   # the fit, on the points it was fitted
