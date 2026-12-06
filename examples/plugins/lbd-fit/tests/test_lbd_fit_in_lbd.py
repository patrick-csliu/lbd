"""lbd-fit wired into LBD (plan 35 §9): its manifest, and each part it adds, called directly and in
a viewer that loads the plugin from this folder: the operation (a fitted background subtracted),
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


def kept_fit(path, r_squared, model="gaussian"):
    """A fit kept in the file as LBD keeps a plugin's results (spec §1.10), written here by hand."""
    with h5py.File(path, "a") as f:
        g = f.require_group("plugins").create_group("lbd-fit")
        g.attrs.update({"plugin": "lbd-fit", "version": "0.1.0", "written": "2026-12-06T10:00:00.000Z",
                        "from": json.dumps({"contribution": "analyses/fit", "parameters": {"model": model}})})
        g["r_squared"] = np.asarray(r_squared, dtype=float)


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
    assert kinds == {"operations", "value_forms", "drawing_additions", "file_actions", "commands", "status_items"}
    assert found.manifest.contribution("file_actions", "propose_metadata").shortcut is True
    (item,) = found.manifest.contributions.status_items
    assert [(c.title, c.search) for c in item.counts] == [("Not fitted yet", "-meta.fit.model:*"),
                                                          ("Fit failed", "meta.fit.failed:>0")]
    assert found.manifest.settings["scripts"]["items"]["x-lbd-kind"] == "file"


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
    kept_fit(path, [0.99, np.nan, 0.95])
    proposal = propose_metadata(path)
    assert proposal.changes == {"fit/model": "Gaussian", "fit/curves": 3, "fit/failed": 1,
                                "fit/lowest_r_squared": 0.95}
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


def test_in_the_viewer_metadata_is_proposed_and_the_status_item_counts_the_files(viewer):
    client, data = viewer
    fitted = a_file(data / "fitted.lbd", "fitted")
    kept_fit(fitted, [0.98, np.nan])
    r = client.post("/api/plugins/lbd-fit/call", json={"kind": "file_actions", "name": "propose_metadata",
                                                        "args": {"path": str(fitted)}})
    assert r.status_code == 200, r.text
    (proposal,) = r.json()["proposals"]
    assert lbd.load(fitted).meta.get("fit") is None                     # nothing written before confirming
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={}).raise_for_status()
    assert lbd.load(fitted).meta["fit"] == {"model": "Gaussian", "curves": 2, "failed": 1, "lowest_r_squared": 0.98}

    client.state.library.scan()
    end = time.monotonic() + 30
    while True:
        items = client.get("/api/plugins/status-counts").json()["plugins"]["lbd-fit"]["items"]["fitting"]
        counts = {c["name"]: c["count"] for c in items}
        library = len(list(data.glob("*.lbd")))
        if counts == {"not_fitted": library - 1, "failed": 1} or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert counts == {"not_fitted": library - 1, "failed": 1}
