"""lbd-fit wired into LBD (plan 35 §9, plan 36 E): its manifest, and each part it adds, called directly
and in a viewer that loads the plugin from this folder: the two fits of Explore's Fit tab (a curve, with
its parameters named by the model, held, limited or started from what the table says, errors from
refits with LBD's seed; a map fitted as one image; your fit script's model), where they start, their
curves made again from the numbers, what makes a fit doubtful, the operation (a fitted background
subtracted), the value form (|value|²), the drawing addition (a model curve from given parameters),
the metadata proposal (from the fit saved in the file), your fit scripts (the setting, the command
that checks them, the status item's rows) and the status item's count. The tab itself, running, saving
and reading back: viewer/tests/test_analysis_tab.py.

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


def kept_fit(path, state, model="Gaussian", value="signal", written="2026-12-13T10:00:00.000Z"):
    """A fit saved in the file as LBD saves it (spec §1.10), written here by hand: what the metadata
    proposal reads of it."""
    with h5py.File(path, "a") as f:
        g = f.require_group("plugins").require_group("lbd-fit")
        g.attrs.update({"plugin": "lbd-fit", "version": "0.1.0", "written": written, "from": "{}"})
        one = g.create_group(value)
        one.attrs.update({"label": f"Fit of {value}: {model}", "model": model, "written": written,
                          "from": json.dumps({"contribution": "fit_curve", "value": value, "parameters": {}})})
        one["state"] = np.asarray(state, dtype=np.uint8)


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
    assert fit.results == "from_function" and fit.random is True and fit.tab == "Fit" and not fit.values
    assert fit.start and fit.curve and fit.metadata == "fit"
    assert found.manifest.contribution("file_actions", "propose_metadata").shortcut is True
    (item,) = found.manifest.contributions.status_items
    assert [(c.title, c.search) for c in item.counts] == [("Fit failed", "meta.fit.failed:>0")]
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


def test_a_curve_is_fitted_with_its_parameters_named_by_the_model():
    from lbd_fit.explore import fit_curve

    result = fit_curve(grid(peak()), model="gaussian", ctx=context("lbd-fit", "0.1.0", seed=1))
    got = numbers(result)
    assert list(got) == ["amplitude", "centre", "sigma", "offset"]
    assert abs(got["centre"].value - CENTRE) < 5 * got["centre"].error and got["centre"].unit == "s"
    assert got["amplitude"].unit == "V" and not any(n.fixed for n in result.numbers)
    assert [n.name for n in result.numbers if n.on == "x"] == ["centre"]                 # LBD draws it over a map
    assert [(n.name, n.unit) for n in result.summary] == [("r_squared", ""), ("reduced_chi_squared", "V²"), ("points", "")]
    assert result.summary[0].value > 0.99 and result.summary[2].value == len(X)
    assert result.about == {"model": "Gaussian", "formula": "amplitude·exp(−(x − centre)²/(2·sigma²)) + offset"}
    assert not result.values and not result.curves and not result.notes and not result.doubts


def test_the_curves_are_made_again_from_the_numbers():
    from lbd_fit.explore import curve, fit_curve

    for model, y in [("gaussian", peak()), ("exponential_decay", 2 * np.exp(-X / 3) + 1), ("polynomial", 1 + X + X ** 2)]:
        got = numbers(fit_curve(grid(y, x=X + 5), model=model))
        twice = {n: np.array([v.value, v.value]) for n, v in got.items()}
        lines = curve((X + 5)[50:], twice, model=model)                  # a part of x: a decay is still counted from x_start
        assert lines.shape == (2, len(X) - 50)
        np.testing.assert_allclose(lines[0], y[50:], atol=0.1)
        np.testing.assert_array_equal(lines[0], lines[1])


def test_the_table_holds_limits_and_starts_parameters():
    from lbd_fit.explore import fit_curve, start_curve

    rows = {"offset": {"fixed": 0.3}, "sigma": {"low": 0.1, "high": 1}, "centre": {"start": 4.2},
            "tau": {"fixed": 1}}                                         # a row of another model: left out
    got = numbers(fit_curve(grid(peak()), model="gaussian", constraints=rows))
    assert got["offset"].fixed and got["offset"].value == 0.3 and got["offset"].error is None
    assert 0.1 <= got["sigma"].value <= 1
    first = numbers(start_curve(grid(peak()), model="gaussian", constraints=rows))
    assert first["centre"].value == 4.2 and first["offset"].fixed and first["sigma"].value == pytest.approx(SIGMA, rel=0.3)
    with pytest.raises(PluginError, match="lowest must be below the highest"):
        fit_curve(grid(peak()), model="gaussian", constraints={"sigma": {"low": 2, "high": 1}})
    with pytest.raises(PluginError, match="Too few points"):
        fit_curve(grid(peak()[:3], x=X[:3]), model="gaussian")


def test_a_decay_says_where_it_is_counted_from_and_the_table_can_hold_it():
    from lbd_fit.explore import fit_curve

    y = 2 * np.exp(-X / 3) + 1
    got = numbers(fit_curve(grid(y, x=X + 5), model="exponential_decay"))
    assert got["x_start"].value == 5 and got["x_start"].fixed and got["x_start"].unit == "s"
    held = numbers(fit_curve(grid(y, x=X + 5), model="exponential_decay", constraints={"x_start": {"fixed": 2}}))
    assert held["x_start"].value == 2 and held["tau"].value == pytest.approx(3, rel=1e-3)
    assert held["amplitude"].value == pytest.approx(2 * np.exp(3 / 3), rel=1e-2)          # the height at x = 2


@pytest.mark.parametrize("y, params, why", [
    (np.random.default_rng(0).normal(0, 1, X.shape), {}, "explains little of the data"),
    (peak(), {"constraints": {"sigma": {"high": 0.5}}}, r"sigma is at its limit \(500 ms\)"),
    (peak(centre=14, noise=0.001), {"constraints": {"centre": {"start": 14}}}, "centre is outside the data"),
])
def test_a_fit_that_means_little_says_why_it_should_be_looked_at(y, params, why):
    from lbd_fit.explore import fit_curve

    assert any(re.search(why, t) for t in fit_curve(grid(y), model="gaussian", **params).doubts)


@pytest.mark.parametrize("model", ["damped_sine", "gaussian_sum"])
def test_a_model_that_is_not_of_the_data_is_doubted_whatever_its_r_squared(model):
    """A damped sine fits a decay with R² 0.99 and an amplitude of 0 ± 250000: it was called good (F-3304)."""
    from lbd_fit.explore import fit_curve

    x = np.linspace(10e-6, 100e-6, 301)
    y = 0.9 * np.exp(-(x - x[0]) / 23e-6) + 0.1 + 0.01 * np.random.default_rng(2).standard_normal(x.size)
    try:
        result = fit_curve(grid(y, x=x), model=model)
    except PluginError:
        return                                                           # no result at all: said as that
    assert result.doubts, numbers(result)
    assert not fit_curve(grid(y, x=x), model="exponential_decay").doubts


def test_a_real_oscillation_is_not_doubted():
    from lbd_fit.explore import fit_curve

    y = 0.8 * np.exp(-X / 4) * np.sin(2 * np.pi * 0.9 * X + 0.3) + 0.5 + 0.02 * np.random.default_rng(3).standard_normal(X.size)
    assert not fit_curve(grid(y), model="damped_sine").doubts


def test_a_map_model_names_the_files_axes():
    from lbd_fit.explore import fit_map, start_map

    xs, ys = np.linspace(-3, 3, 31), np.linspace(-2, 2, 21)
    z = np.exp(-0.5 * ((xs[None, :] - 0.5) / 0.8) ** 2 - 0.5 * ((ys[:, None] + 0.3) / 0.4) ** 2)
    g = Grid(a=z, x=xs, value=Quantity("I", "V"), xq=Quantity("Across", "mm"), t=ys, tq=Quantity("Up", "mm"))
    for result in (start_map(g), fit_map(g)):
        titles = {n.name: n.title for n in result.numbers}
        assert titles["x0"] == "centre along Across" and titles["y0"] == "centre along Up"
    assert {n.title for n in fit_map(g, model="plane").numbers} >= {"slope along Across", "slope along Up"}


def test_refits_give_the_errors_and_the_same_seed_gives_the_same_numbers():
    from lbd_fit.explore import fit_curve

    def errors(seed):
        result = fit_curve(grid(peak()), model="gaussian", refits=20, ctx=context("lbd-fit", "0.1.0", seed=seed))
        assert result.notes[-1] == "errors from 20 refits of points drawn again at random"
        return [n.error for n in result.numbers]

    first = errors(7)
    assert first == errors(7) and first != errors(8) and all(0 < e < 0.1 for e in first)


def test_refits_need_lbds_seed_and_the_points_fitted_leave_missing_ones_out():
    """Review A8: refits without a context (LBD's seed) are refused, saying so; points counts the
    points fitted, not the missing ones the trace holds."""
    from lbd_fit.explore import fit_curve

    with pytest.raises(PluginError, match="refits draw points at random with LBD's seed"):
        fit_curve(grid(peak()), model="gaussian", refits=5)
    y = peak()
    y[:10] = np.nan
    result = fit_curve(grid(y), model="gaussian")
    assert {n.name: n.value for n in result.summary}["points"] == len(X) - 10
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
    from lbd_fit.explore import fit_map, map_of, start_map

    result = fit_map(map_grid(), model="gaussian_2d")
    got = numbers(result)
    assert got["x0"].value == pytest.approx(5.0, abs=1e-3) and got["y0"].unit == "mm"
    again = map_of(X, {n: np.array([v.value]) for n, v in got.items()}, t=Y, model="gaussian_2d")
    np.testing.assert_allclose(again, map_grid().a, atol=1e-3)                            # the map, from its numbers
    assert numbers(start_map(map_grid(), model="gaussian_2d"))["x0"].value == pytest.approx(5.0, abs=0.2)
    assert "x and y have different units: sigma_x and sigma_y are given in each axis's unit" in result.notes[-1]
    assert not fit_map(map_grid("s"), model="gaussian_2d").notes
    plane = numbers(fit_map(map_grid(), model="plane"))
    assert list(plane) == ["slope_x", "slope_y", "offset"] and plane["slope_x"].unit == "V/s"


def test_the_analysis_as_lbd_calls_it_gives_the_same_numbers_from_the_same_seed():
    with Plugin(PLUGIN) as plugin:
        first = plugin.call("analyses/fit_curve", grid=grid(peak()), refits=10, seed=42)
        again = plugin.call("analyses/fit_curve", grid=grid(peak()), refits=10, seed=42)
        line = plugin.call("analyses/fit_curve", run="curve", x=X, t=None, numbers={n.name: np.array([n.value]) for n in first.value.numbers})
    assert [(n.name, n.value, n.error) for n in first.value.numbers] == [(n.name, n.value, n.error) for n in again.value.numbers]
    assert line.value.shape == (1, len(X)) and np.abs(line.value[0] - peak()).max() < 0.1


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

def test_metadata_is_proposed_from_the_last_fit_saved_in_the_file(tmp_path):
    from lbd_fit.files import propose_metadata

    path = a_file(tmp_path / "f.lbd")
    assert propose_metadata(path).startswith("No fit is saved in f.lbd")
    kept_fit(path, [0, 2, 1], value="other", model="Lorentzian")
    kept_fit(path, [0, 2, 1, 0], written="2026-12-13T11:00:00.000Z")
    proposal = propose_metadata(path)
    said = dict(proposal.changes)                                         # what Save in file offers: its numbers too
    assert {k: said[k] for k in ("fit/value", "fit/model", "fit/curves", "fit/to_check", "fit/failed")} == {
        "fit/value": "signal", "fit/model": "Gaussian", "fit/curves": 4, "fit/to_check": 1, "fit/failed": 1}
    assert proposal.why == "Fit of signal: Gaussian, saved 2026-12-13T11:00:00.000Z"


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


def test_in_the_viewer_the_metadata_proposal_is_written_and_a_failed_fit_counted(viewer):
    client, data = viewer
    failed = a_file(data / "failed.lbd", "failed")
    kept_fit(failed, [0, 2, 0])
    r = client.post("/api/plugins/lbd-fit/call", json={"kind": "file_actions", "name": "propose_metadata",
                                                        "args": {"path": str(failed)}})
    assert r.status_code == 200, r.text
    (proposal,) = r.json()["proposals"]
    assert lbd.load(failed).meta.get("fit") is None                     # nothing written before confirming
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={}).raise_for_status()
    assert lbd.load(failed).meta["fit"]["failed"] == 1
    client.state.library.scan()
    end = time.monotonic() + 30
    while True:
        items = client.get("/api/plugins/status-counts").json()["plugins"]["lbd-fit"]["items"]["fitting"]
        counts = {c["name"]: c["count"] for c in items}
        if counts == {"failed": 1} or time.monotonic() > end:
            break
        time.sleep(0.1)
    assert counts == {"failed": 1}


def run_page(client, session, params, timeout=120):
    """Fit the session's curve in its Fit tab; the run's page once it ends."""
    r = client.post(f"/api/explore/{session}/analysis-tab/run",
                    json={"plugin": "lbd-fit", "name": "fit_curve", "value": "signal", "params": params, "scope": "one"})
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
        assert choices[0] == ("gaussian", "Gaussian") and choices[-2:] == [(str(rise), "rise.py"), (str(flat), "flat.py")]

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
        r = client.post(f"/api/explore/{o['session']}/analysis-tab/run",
                        json={"plugin": "lbd-fit", "name": "fit_curve", "value": "signal", "params": {"model": str(rise)}})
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
        r = client.post(f"/api/explore/{session}/analysis-tab/run",
                        json={"plugin": "lbd-fit", "name": "fit_curve", "value": "signal", "params": {"model": str(slow)}})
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


def test_in_the_viewer_a_range_crops_the_points_fitted_and_the_curve_drawn(viewer):
    """Review B3: the range cuts the points the plugin is given; the fitted curve is drawn inside it."""
    client, data = viewer
    path = a_file(data / "ranged.lbd", "ranged")
    o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1,
                                          "spec": {"kind": "curve", "x": "time"}}).json()
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    page = run_page(client, o["session"], {"model": "gaussian", "fit_range": [2.0, 8.0]})
    assert page["state"] == "done", page
    assert page["rows"][0]["summary"][2]["value"] == ((X >= 2.0) & (X <= 8.0)).sum()
    shown = client.post(f"/api/explore/{o['session']}/analysis-tab/shown",
                        json={"plugin": "lbd-fit", "name": "fit_curve", "value": "signal"}).json()
    (line,) = shown["curves"]
    assert min(line["x"]) == 2.0 and max(line["x"]) == 8.0


def save_fit(client, path, spec, name, params, value="signal"):
    """Fit every curve of the file in its Fit tab and save the fit in the file."""
    o = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1, "spec": spec}).json()
    tab = f"/api/explore/{o['session']}/analysis-tab"
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {}}).raise_for_status()
    what = {"plugin": "lbd-fit", "name": name, "value": value}
    r = client.post(f"{tab}/run", json={**what, "params": params, "scope": "all"})
    assert r.status_code == 200, r.text
    end = time.monotonic() + 120
    while client.get(f"/api/explore/{o['session']}/analyses/{r.json()['run']}").json()["state"] == "running":
        assert time.monotonic() < end
        time.sleep(0.1)
    (proposal,) = client.post(f"{tab}/save", json=what).json()["proposals"]
    client.post(f"/api/plugins/proposals/{proposal['id']}", json={}).raise_for_status()
    client.delete(f"/api/explore/{o['session']}")


def picture(client, path, **spec):
    r = client.post("/api/render", json={"path": str(path), "spec": {
        "plugins": {"lbd-fit": "0.1.0"}, "drawings": [{"type": "lbd-fit:saved_fit", "options": {}}], **spec}})
    assert r.status_code == 200, r.text
    return r.json()["svg"].count('<g id="lbd-fit-saved-fit'), said_of(r.json())


def said_of(answer) -> str:
    """What a figure says: its warnings, and the saved fit drawing's notes (shown in its own box on
    the Figure page: plan 41)."""
    return " ".join(answer["warnings"] + [n["text"] for n in answer["drawing_notes"] if n["index"] == 0])


def test_a_figure_draws_the_fit_saved_in_the_file(viewer):
    """The curves come from the saved parameters, at the figure's slider positions and chosen curves; what
    doesn't belong on the figure is said and the data stays."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lbd.plot import plugin_parts
    from lbd_fit.drawing import saved_fit

    client, data = viewer
    centres = np.array([[2.0, 3.0, 4.0], [5.0, 6.0, 7.0]])
    d = lbd.Dataset(title="Two swept axes")
    d.add_axis("gate", [0.0, 1.0], unit="V")
    d.add_axis("power", [0.0, 1.0, 2.0], unit="dBm")
    d.add_axis("time", X, unit="s")
    y = 0.3 + 2 * np.exp(-0.5 * ((X - centres[..., None]) / 0.7) ** 2) + 0.01 * np.random.default_rng(4).standard_normal((2, 3, len(X)))
    d.add_value("signal", y, axes=["gate", "power", "time"], unit="V")
    path = d.save(data / "saved fit.lbd")
    curves = {"kind": "curve", "values": ["signal"], "x": "time", "series": "power", "index": {"gate": 1}}

    drawn, said = picture(client, path, **curves)
    assert drawn == 0 and "has no saved fit" in said
    answer = client.post("/api/render", json={"path": str(path), "spec": {
        "plugins": {"lbd-fit": "0.1.0"}, "drawings": [{"type": "lbd-fit:saved_fit", "options": {}}], **curves}}).json()
    assert not any("saved fit" in w for w in answer["warnings"])          # a note in the drawing's box, not a warning
    assert answer["drawing_notes"][0]["text"].startswith("This file has no saved fit of signal")
    lines = [e for e in client.get("/api/output", params={"view": "all"}).json()["lines"] if "has no saved fit" in json.dumps(e)]
    assert lines and {e["level"] for e in lines} == {"Info"}              # nor in Output: it doesn't count in its ⚠
    save_fit(client, path, {"kind": "curve", "x": "time"}, "fit_curve", {"model": "gaussian"})
    drawn, said = picture(client, path, **curves)
    assert drawn == 3 and "saved fit" not in said, said
    drawn, said = picture(client, path, kind="heatmap", values=["signal"], x="time", y="power")
    assert drawn == 0 and "it is a fit of curves, and the figure shows a map" in said

    spec = {**curves, "select": {"power": [0, 2]}}                       # two chosen curves, at the slider's second place
    fig, ax = plt.subplots()
    saved_fit(ax, plugin_parts.data_for("lbd-fit", lbd.load(path), spec, None))
    tops = [line.get_xdata()[np.argmax(line.get_ydata())] for line in ax.lines]
    assert tops == pytest.approx([5.0, 7.0], abs=0.03)
    assert [line.get_label() for line in ax.lines][0] == "Fit" and not ax.lines[1].get_label().startswith("Fit")
    assert {line.get_color() for line in ax.lines} == {matplotlib.rcParams["axes.edgecolor"]}      # seen on every curve
    (a,), (b,) = ax.plot(X, X, color="red"), ax.plot(X, X, color="blue")
    for line in list(ax.lines)[:2]:
        line.remove()
    saved_fit(ax, plugin_parts.data_for("lbd-fit", lbd.load(path), spec, None), colour="curve")
    assert [line.get_color() for line in ax.lines[2:]] == [a.get_color(), b.get_color()]
    plt.close(fig)


def test_a_figure_shows_the_fits_without_the_data(viewer):
    """Plan 38: `show_data` off hides the data of each value whose fit is drawn, on the same axes."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lbd.plot import plugin_parts
    from lbd.plugins import PluginWarning
    from lbd_fit.drawing import saved_fit

    client, data = viewer
    d = lbd.Dataset(title="Two values")
    d.add_axis("power", [0.0, 1.0, 2.0], unit="dBm")
    d.add_axis("time", X, unit="s")
    y = 0.3 + 2 * np.exp(-0.5 * ((X - np.array([3.0, 4.0, 5.0])[:, None]) / 0.7) ** 2) + 0.01 * np.random.default_rng(4).standard_normal((3, len(X)))
    y[1, 4:] = np.nan                                                    # a curve without a result
    d.add_value("signal", y, axes=["power", "time"], unit="V")
    d.add_value("other", 2 * y, axes=["power", "time"], unit="V")
    path = d.save(data / "alone.lbd")
    save_fit(client, path, {"kind": "curve", "x": "time", "series": "power"}, "fit_curve", {"model": "gaussian"})
    view = {"kind": "curve", "x": "time", "series": "power", "values": ["signal", "other"]}

    def drawn(**options):
        fig, ax = plt.subplots()
        for k in range(6):
            ax.plot(X, np.r_[y, 2 * y][k], color=f"C{k}", label=f"curve {k}")
        ax.autoscale_view()
        was = ax.get_xlim(), ax.get_ylim()
        saved_fit(ax, plugin_parts.data_for("lbd-fit", lbd.load(path), view, None), **options)
        fig.canvas.draw()
        assert (ax.get_xlim(), ax.get_ylim()) == was
        plt.close(fig)
        return list(ax.lines[:6]), list(ax.lines[6:]), ax.get_legend_handles_labels()[1]

    lines, fits, _ = drawn()
    assert all(line.get_visible() for line in lines) and len(fits) == 2
    with pytest.warns(PluginWarning, match="1 of the curves of signal shown have no result"):
        lines, fits, names = drawn(show_data=False)                     # (each in its curve's colour, as in Explore)
    assert [line.get_visible() for line in lines] == [False] * 3 + [True] * 3             # `other` has no fit: it stays
    assert [f.get_color() for f in fits] == ["C0", "C2"] and names == ["curve 3", "curve 4", "curve 5", "curve 0", "curve 2"]
    with pytest.warns(PluginWarning):
        assert drawn(show_data=False, colour="axes")[2] == ["curve 3", "curve 4", "curve 5", "Fit"]

    # the whole figure: fewer lines, the same ticks and labels
    def svg(**options):
        r = client.post("/api/render", json={"path": str(path), "spec": {**view, "values": ["signal"], "plugins": {"lbd-fit": "0.1.0"},
                                                                         "drawings": [{"type": "lbd-fit:saved_fit", "options": options}]}})
        assert r.status_code == 200, r.text
        return r.json()["svg"], said_of(r.json())

    (with_data, _), (alone, said) = svg(), svg(show_data=False)
    assert alone.count('<g id="lbd-fit-saved-fit') == with_data.count('<g id="lbd-fit-saved-fit') == 2
    assert alone.count('<g id="line2d_') < with_data.count('<g id="line2d_') and "have no result" in said
    ticks = [re.findall(r'<g id="[xy]tick_\d+">', text) for text in (alone, with_data)]
    assert ticks[0] == ticks[1]
    # a map shows no fit of curves: its data stays, and it is said
    r = client.post("/api/render", json={"path": str(path), "spec": {"kind": "heatmap", "values": ["signal"], "x": "time", "y": "power",
                    "plugins": {"lbd-fit": "0.1.0"}, "drawings": [{"type": "lbd-fit:saved_fit", "options": {"show_data": False}}]}}).json()
    assert "isn't drawn" in said_of(r) and ("<image" in r["svg"] or "QuadMesh" in r["svg"])


def test_a_figure_draws_the_fit_of_its_own_direction(viewer):
    """A file may have a fit along each axis (plan 37): the figure draws the one it can show."""
    client, data = viewer
    a, b = np.linspace(-3, 3, 41), np.linspace(-2, 2, 31)
    d = lbd.Dataset(title="Both ways")
    d.add_axis("up", b, unit="mm")
    d.add_axis("across", a, unit="mm")
    z = 2 * np.exp(-0.5 * (a[None, :] / 0.8) ** 2 - 0.5 * (b[:, None] / 0.6) ** 2)
    d.add_value("signal", z + 0.01 * np.random.default_rng(2).standard_normal(z.shape), axes=["up", "across"], unit="V")
    path = d.save(data / "both ways.lbd")
    one = {"kind": "curve", "values": ["signal"]}
    save_fit(client, path, {"kind": "curve", "x": "across"}, "fit_curve", {"model": "gaussian"})
    drawn, said = picture(client, path, **one, x="up", series="across")
    assert drawn == 0 and "it was made along across, and the figure shows up" in said
    save_fit(client, path, {"kind": "curve", "x": "up"}, "fit_curve", {"model": "gaussian"})
    for x, series, n in (("across", "up", 31), ("up", "across", 41)):
        drawn, said = picture(client, path, **one, x=x, series=series)
        assert drawn > n * 0.6 and "isn't drawn" not in said, said


def test_a_figure_draws_a_map_fitted_as_an_image_as_contour_lines(viewer):
    client, data = viewer
    xs, ys = np.linspace(-3, 3, 41), np.linspace(-2, 2, 31)
    z = 0.1 + 2 * np.exp(-0.5 * ((xs[None, :] - 0.5) / 0.8) ** 2 - 0.5 * ((ys[:, None] + 0.3) / 0.4) ** 2)
    d = lbd.Dataset(title="Spot")
    d.add_axis("up", ys, unit="mm")
    d.add_axis("across", xs, unit="mm")
    d.add_value("signal", z + 0.01 * np.random.default_rng(2).standard_normal(z.shape), axes=["up", "across"], unit="V")
    path = d.save(data / "spot.lbd")
    view = {"kind": "heatmap", "values": ["signal"], "x": "across", "y": "up"}
    plain = client.post("/api/render", json={"path": str(path), "spec": view}).json()["svg"]
    save_fit(client, path, {"kind": "heatmap", "x": "across", "y": "up"}, "fit_map", {"model": "gaussian_2d"})
    r = client.post("/api/render", json={"path": str(path), "spec": {
        **view, "plugins": {"lbd-fit": "0.1.0"}, "drawings": [{"type": "lbd-fit:saved_fit", "options": {}}]}})
    assert r.status_code == 200 and not [w for w in r.json()["warnings"] if "fit" in w], r.text[:500]
    assert r.json()["svg"].count("stroke-dasharray") > plain.count("stroke-dasharray")
    alone = client.post("/api/render", json={"path": str(path), "spec": {
        **view, "plugins": {"lbd-fit": "0.1.0"}, "drawings": [{"type": "lbd-fit:saved_fit", "options": {"show_data": False}}]}}).json()["svg"]
    assert alone.count("stroke-dasharray") >= r.json()["svg"].count("stroke-dasharray")
    images = [text.count("<image") + text.count('id="QuadMesh') for text in (plain, alone)]
    assert images[1] < images[0]                                         # the map's colours are gone, its colour bar stays


def test_a_figure_draws_a_map_model_only_over_its_own_axes(viewer):
    """The contours of a model over two axes were drawn over a map of two others, without a word."""
    client, data = viewer
    a, b, t = np.linspace(-2, 2, 21), np.linspace(-1, 1, 17), np.linspace(0, 5, 31)
    z = np.exp(-0.5 * ((t[None, None] - 2.5) / 0.8) ** 2) * (np.exp(-0.5 * (b[None, :, None] / 0.4) ** 2) + 0.2 * a[:, None, None])
    d = lbd.Dataset(title="Three axes")
    for name, x in (("A", a), ("B", b), ("t", t)):
        d.add_axis(name, x, unit="mm")
    d.add_value("signal", z, axes=["A", "B", "t"], unit="V")
    path = d.save(data / "three.lbd")
    save_fit(client, path, {"kind": "heatmap", "x": "t", "y": "B", "index": {"A": 10}}, "fit_map", {"model": "gaussian_2d"})

    def drawn(y, index):
        r = client.post("/api/render", json={"path": str(path), "spec": {
            "kind": "heatmap", "values": ["signal"], "x": "t", "y": y, "index": index, "plugins": {"lbd-fit": "0.1.0"},
            "drawings": [{"type": "lbd-fit:saved_fit", "options": {}}]}})
        return r.json()["svg"].count("stroke-dasharray"), said_of(r.json())

    lines, said = drawn("B", {"A": 10})
    assert lines and "isn't drawn" not in said, said
    none, said = drawn("A", {"B": 8})
    assert none < lines and "it was made over t and B, and the figure shows t and A" in said


def test_a_figure_never_draws_a_saved_fit_where_it_doesnt_belong_in_silence(viewer, tmp_path):
    """The review of plan 36: data changed since, another value as x, the right-hand axis, a script that
    changed, points added: each is said, and the data is always drawn."""
    client, data = viewer
    centres = np.array([3.0, 4.0, 5.0])
    d = lbd.Dataset(title="Peaks")
    d.add_axis("power", [0.0, 1.0, 2.0], unit="dBm")
    d.add_axis("time", X, unit="s")
    y = 0.3 + 2 * np.exp(-0.5 * ((X - centres[:, None]) / 0.7) ** 2) + 0.01 * np.random.default_rng(6).standard_normal((3, len(X)))
    for name, v in (("signal", y), ("other", 100 * y), ("field", np.tile(X * 10 + 5, (3, 1)))):
        d.add_value(name, v, axes=["power", "time"], unit="V")
    path = d.save(data / "belongs.lbd")
    save_fit(client, path, {"kind": "curve", "x": "time", "values": ["signal"]}, "fit_curve", {"model": "gaussian"})
    curves = {"kind": "curve", "values": ["signal"], "x": "time", "series": "power"}
    assert picture(client, path, **curves)[0] == 3
    drawn, said = picture(client, path, **{**curves, "x": "field"})
    assert drawn == 0 and "draws it against field" in said
    drawn, said = picture(client, path, kind="curve", values=["other", "signal"], x="time", index={"power": 0}, right=["signal"])
    assert drawn == 0 and "right-hand axis" in said
    drawn, said = picture(client, path, kind="curve", values=["other"], x="time", series="power")
    assert drawn == 0 and "no saved fit of other" in said
    with h5py.File(path, "a") as f:
        f["values/signal"][...] = f["values/signal"][...] + 1
    drawn, said = picture(client, path, **curves)
    assert drawn == 3 and "changed since its fit was saved" in said
    with h5py.File(path, "a") as f:                                       # a power added
        for at in ("axes/power", "values/signal", "values/other", "values/field"):
            old, kept = f[at][...], dict(f[at].attrs)
            del f[at]
            f.create_dataset(at, data=np.concatenate([old, old[:1]])).attrs.update(kept)
    drawn, said = picture(client, path, **curves)
    assert drawn == 3 and "no result for 1 of the curves shown" in said



def test_a_figure_draws_a_complex_fit_in_any_form_and_on_a_scatter_plot(viewer, tmp_path):
    """Plan 42: one saved fit of complex values: on curves in the form the figure shows, on the I/Q plane through its
    points; a fit of real numbers there is said to belong elsewhere."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lbd.plot import plugin_parts
    from lbd_fit.drawing import saved_fit

    client, data = viewer
    script = tmp_path / "turning.py"
    script.write_text("import numpy as np\nvalues = 'complex'\nsettings = {'twice': {'default': False}}\n"
                      "def model(x, size, rate, *, twice, at):\n    return size * np.exp(1j * rate * x * (2 if twice else 1)) + at['power']\n"
                      "def guess(x, values, *, at):\n    return [abs(values[0] - at['power']), 0.35]\n"
                      "def derived(rate):\n    return {'period': 2 * np.pi / rate}\n", encoding="utf-8")
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(script)]}}).raise_for_status()
    try:
        power, gate = np.array([0.0, 4.0, 8.0]), np.array([0.0, 1.0])
        size = np.array([[1.0, 1.5], [1.2, 1.7], [1.4, 1.9]])
        z = size[..., None] * np.exp(1j * 0.8 * X) + power[:, None, None]
        d = lbd.Dataset(title="Circles")
        d.add_axis("power", power, unit="mW")
        d.add_axis("gate", gate, unit="V")
        d.add_axis("time", X, unit="s")
        rng = np.random.default_rng(1)
        d.add_value("signal", z + 0.01 * (rng.standard_normal(z.shape) + 1j * rng.standard_normal(z.shape)), axes=["power", "gate", "time"], unit="V")
        path = d.save(data / "circles.lbd")
        save_fit(client, path, {"kind": "curve", "x": "time", "series": "power"}, "fit_curve", {"model": str(script), "script_settings": {"twice": True}})
        for form in ("abs", "phase_unwrap", "imag"):
            drawn, said = picture(client, path, kind="curve", values=["signal"], x="time", series="power", index={"gate": 1}, complex=form)
            assert drawn == 3 and "isn't drawn" not in said, said
        scatter = {"kind": "scatter", "values": ["signal"], "complex": "iq", "color": "power", "all": ["time"], "index": {"gate": 1}}
        drawn, said = picture(client, path, **scatter)
        assert drawn == 3 and "isn't drawn" not in said, said
        drawn, said = picture(client, path, **{**scatter, "all": ["power"], "color": "gate", "index": {"time": 3}})
        assert drawn == 0 and "doesn't show every point of it" in said

        fig, ax = plt.subplots()
        saved_fit(ax, plugin_parts.data_for("lbd-fit", lbd.load(path), scatter, None))
        for line, p, s in zip(ax.lines, power, size[:, 1]):
            assert np.abs(np.hypot(line.get_xdata() - p, line.get_ydata()) - s).max() < 0.01        # a circle of that size, there
        assert len(ax.lines) == 3
        fig, ax = plt.subplots()
        view = {"kind": "curve", "values": ["signal"], "x": "time", "series": "power", "index": {"gate": 0}, "complex": "phase_unwrap"}
        shown = plugin_parts.data_for("lbd-fit", lbd.load(path), view, None)
        saved_fit(ax, shown)
        for line, row in zip(ax.lines, shown.first.a):
            assert np.abs(np.interp(X, line.get_xdata(), line.get_ydata()) - row).max() < 0.1        # with its whole turns
        plt.close("all")

        save_fit(client, path, {"kind": "curve", "x": "time", "series": "power", "complex": "real"}, "fit_curve", {"model": "gaussian"})
        drawn, said = picture(client, path, **scatter)
        assert drawn == 0 and "a scatter plot shows a fit of complex values" in said
    finally:
        client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": []}}).raise_for_status()
