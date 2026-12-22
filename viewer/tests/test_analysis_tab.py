"""An analysis in a tab of its own (plan 36 E, analysis_tab.py), with the fitting plugin
(examples/plugins/lbd-fit) on files whose answers are known: one curve or every curve, its numbers and
the curves drawn from them, saved in the file as numbers only, and read again from it."""

import json
import time
from pathlib import Path

import h5py
import numpy as np
import pytest

import lbd

PLUGIN = Path(__file__).parents[2] / "examples" / "plugins" / "lbd-fit"
F = np.linspace(5.99e9, 6.01e9, 201)
POWER = np.linspace(-30.0, 0.0, 31)
CENTRE = 6e9 + 1e6 * np.sin(POWER / 5)
NOISE = 5                                           # this curve of the sweep is only noise


def dip(x, centre, width=2e6, amplitude=-0.8, offset=1.0):
    return amplitude * (width / 2) ** 2 / ((x - centre) ** 2 + (width / 2) ** 2) + offset


@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    from fastapi.testclient import TestClient

    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    root = tmp_path_factory.mktemp("tab")
    (root / "data").mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[PLUGIN])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.state = state
    client.post("/api/roots", json={"path": str(root / "data")}).raise_for_status()
    yield client, root / "data"
    state.close()


@pytest.fixture
def sweep(viewer, request):
    rng = np.random.default_rng(1)
    z = np.array([dip(F, c) for c in CENTRE]) + rng.normal(0, 0.02, (31, 201))
    z[NOISE] = rng.normal(0, 0.02, 201)
    d = lbd.Dataset(title="sweep")
    d.add_axis("power", POWER, unit="dBm", label="Power")
    d.add_axis("freq", F, unit="Hz", label="Frequency")
    d.add_value("S21", z, axes=["power", "freq"], unit="V", label="S21")
    d.add_value("other", z * 2, axes=["power", "freq"], unit="V", label="Other")
    return d.save(viewer[1] / f"{request.node.name[:60]}.lbd")


class Panel:
    """An Explore panel of a file, with the Fit tab's requests."""

    def __init__(self, client, path, spec, name="fit_curve", value="S21"):
        self.client, self.of = client, {"plugin": "lbd-fit", "name": name, "value": value}
        r = client.post("/api/explore", json={"path": str(path), "width": 640, "height": 420, "dpr": 1, "spec": spec})
        assert r.status_code == 200, r.text
        self.id = r.json()["session"]
        client.post(f"/api/explore/{self.id}/render", json={"settings": {}}).raise_for_status()

    def ask(self, what, at=None, params=None, scope="one", ok=True):
        r = self.client.post(f"/api/explore/{self.id}/analysis-tab/{what}",
                             json={**self.of, "at": at or {}, "params": params or {}, "scope": scope})
        assert (r.status_code == 200) is ok, r.text
        return r.json()

    def run(self, scope, at=None, **params):
        page = self.ask("run", at, params, scope)
        end = time.monotonic() + 120
        while page["state"] == "running" and time.monotonic() < end:
            time.sleep(0.05)
            page = self.client.get(f"/api/explore/{self.id}/analyses/{page['run']}").json()
        assert page["state"] == "done", page
        return page


CURVES = {"kind": "curve", "x": "freq", "series": "power", "values": ["S21"]}
TURNED = {"kind": "curve", "x": "power", "series": "freq", "values": ["S21"]}


def test_the_start_is_shown_before_any_fit(viewer, sweep):
    p = Panel(viewer[0], sweep, CURVES)
    nothing = p.ask("shown", {"power": 3})
    assert nothing["row"] is None and nothing["all"] is None and nothing["curves"] == [] and nothing["total"] == 31
    first = p.ask("start", {"power": 3}, {"model": "lorentzian", "constraints": {"offset": {"fixed": 1.0}}})
    assert list(first["numbers"]) == ["amplitude", "centre", "fwhm", "offset"] and first["numbers"]["offset"] == 1.0
    assert first["numbers"]["centre"] == pytest.approx(CENTRE[3], abs=3e5)
    assert first["about"]["model"] == "Lorentzian" and "fwhm" in first["about"]["formula"]
    (line,) = first["curves"]
    assert line["index"] == 3 and len(line["x"]) == len(line["y"]) >= 400


def test_one_curve_has_its_numbers_stays_with_its_place_and_isnt_saved(viewer, sweep):
    p = Panel(viewer[0], sweep, CURVES)
    p.run("one", {"power": 3}, model="lorentzian")
    got = p.ask("shown", {"power": 3})
    assert got["from"]["scope"] == "one" and got["all"] is None and got["row"]["state"] == 0
    v, e = got["row"]["numbers"]["centre"]
    assert abs(v - CENTRE[3]) < 4 * e < 1e5
    assert [c["index"] for c in got["curves"]] == [3]
    assert p.ask("shown", {"power": 4})["row"] is None                    # another curve: no numbers, no line
    assert p.ask("shown", {"power": 4})["curves"] == []
    assert Panel(viewer[0], sweep, CURVES).ask("shown", {"power": 3})["row"] is not None     # any panel of the file
    assert "centre\t" in p.ask("copy", {"power": 3})["text"]
    assert "run it on all curves first" in p.ask("save", ok=False)["detail"]


def test_every_curve_is_fitted_the_doubtful_ones_said_and_the_numbers_are_right(viewer, sweep):
    p = Panel(viewer[0], sweep, CURVES)
    p.run("all", model="lorentzian")
    got = p.ask("shown", {"power": 7})
    over = got["all"]
    assert over["axes"][0]["name"] == "power" and over["kept"] is False
    assert over["good"] + over["look"] + over["none"] == 31 and over["state"][NOISE] != 0    # noise isn't called good
    assert over["good"] >= 29
    centre = next(c for c in over["columns"] if c["name"] == "centre")
    assert centre["on"] == "x" and centre["unit"] == "Hz"
    off = [(v - c) / e for k, (v, e, c) in enumerate(zip(centre["values"], centre["errors"], CENTRE)) if k != NOISE]
    assert max(map(abs, off)) < 5 and np.std(off) < 2
    assert len(got["curves"]) >= 30                                       # a line per curve shown
    doubt = p.ask("shown", {"power": NOISE})["row"]
    assert doubt["state"] == 1 and any("explains little" in t for t in doubt["doubts"])
    # over a map: the places on x, and the line of the row shown
    m = Panel(viewer[0], sweep, {"kind": "heatmap", "x": "freq", "y": "power", "values": ["S21"]}).ask("shown", {"power": 7})
    assert len(m["points"]) >= 30 and [c["index"] for c in m["curves"]] == [7]
    assert m["points"][7]["x"] == pytest.approx(CENTRE[7], abs=1e5) and m["points"][7]["y"] == POWER[7]


def test_saving_writes_numbers_only_and_the_metadata_in_one_go(viewer, sweep):
    client, _ = viewer
    before = lbd.load(sweep).values["S21"].data.copy()
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    (asked,) = p.ask("save")["proposals"]
    assert asked["kind"] == "results" and not asked["replaces"]
    offered = {c["key"]: c["new_text"] for c in asked["changes"]}
    assert offered["fit/model"] == "Lorentzian" and offered["fit/curves"] == "31" and "fit/centre_min" in offered
    with h5py.File(sweep) as f:
        assert "plugins" not in f                                         # nothing before the answer
    keys = [k for k in offered if k != "fit/value"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": keys}).raise_for_status()
    with h5py.File(sweep) as f:
        g = f["plugins/lbd-fit/S21_along_freq"]
        assert g.attrs["label"] == "Fit of S21 along Frequency: Lorentzian" and "fwhm" in g.attrs["formula"]
        assert g["centre"].attrs["unit"] == "Hz" and g["centre_error"].attrs["error_of"] == "centre"
        assert g["r_squared"].attrs["role"] == "summary" and g["state"].attrs["role"] == "state"
        assert all(ds.shape == (31,) for ds in g.values())                # no array along the fitted axis
        origin = json.loads(g.attrs["from"])
        assert origin["parameters"]["model"] == "lorentzian" and origin["along"] == "freq"
    d = lbd.load(sweep)
    assert d.meta["fit"]["model"] == "Lorentzian" and d.meta["fit"]["curves"] == 31 and "value" not in d.meta["fit"]
    assert np.array_equal(d.values["S21"].data, before) and set(d.values) == {"S21", "other"}
    # what was made here still shows, now as kept once read again
    assert p.ask("shown", {"power": 7})["all"] is not None


def test_a_saved_fit_is_read_again_from_the_file_and_drawn(viewer, sweep):
    from lbd_viewer import analysis_tab

    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    before = p.ask("shown", {"power": 7})
    (asked,) = p.ask("save")["proposals"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    assert "fit" not in lbd.load(sweep).meta                              # no metadata ticked: none
    analysis_tab.store().forget_all()                                     # as another viewer, another day
    q = Panel(client, sweep, CURVES)
    got = q.ask("shown", {"power": 7})
    assert got["all"]["kept"] is True and got["all"]["stale"] is False and got["all"]["written"]
    assert got["row"]["numbers"] == before["row"]["numbers"] and got["from"]["params"] == before["from"]["params"]
    assert got["curves"][7]["y"] == pytest.approx(before["curves"][7]["y"])
    # another value's fit beside it; saving it leaves this one
    o = Panel(client, sweep, {**CURVES, "values": ["other"]}, value="other")
    o.run("all", model="gaussian")
    (asked,) = o.ask("save")["proposals"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    part = lbd.plugin_data(sweep, "lbd-fit")
    assert part["S21_along_freq"]["model"] == "Lorentzian" and part["other_along_freq"]["model"] == "Gaussian"


def test_a_panel_that_shows_something_else_says_why_no_curve_is_drawn(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    turned = Panel(client, sweep, {"kind": "curve", "x": "power", "series": "freq", "values": ["S21"]}).ask("shown")
    assert turned["curves"] == [] and turned["all"] is None and turned["row"] is None        # its own direction has none …
    assert [(e["label"], e["kept"]) for e in turned["elsewhere"]] == [("Frequency", False)]   # … and where one is, is said
    smooth = Panel(client, sweep, CURVES)
    client.post(f"/api/explore/{smooth.id}/render", json={"settings": {"ops": [{"op": "smooth", "along": "x"}]}}).raise_for_status()
    got = smooth.ask("shown", {"power": 7})
    assert "operations" in got["apart"] and got["curves"] == []


def test_data_changed_since_is_said(viewer, sweep):
    from lbd_viewer import analysis_tab

    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    (asked,) = p.ask("save")["proposals"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    analysis_tab.store().forget_all()
    with h5py.File(sweep, "a") as f:
        f["values/S21"][0, 0] = 99.0
    assert Panel(client, sweep, CURVES).ask("shown", {"power": 7})["all"]["stale"] is True


def test_a_file_with_one_curve_can_save_its_fit(viewer):
    client, data = viewer
    rng = np.random.default_rng(2)
    t = np.linspace(10e-6, 100e-6, 301)
    d = lbd.Dataset(title="decay")
    d.add_axis("t", t, unit="s", label="Delay")
    d.add_value("S21", 0.9 * np.exp(-(t - t[0]) / 23e-6) + 0.1 + rng.normal(0, 0.01, t.size), axes="t", unit="V")
    path = d.save(data / "decay.lbd")
    p = Panel(client, path, {"kind": "curve", "x": "t", "values": ["S21"]})
    p.run("one", model="exponential_decay")
    got = p.ask("shown")
    assert got["total"] == 1 and got["from"]["scope"] == "all" and got["all"]["axes"] == []
    tau, e = got["row"]["numbers"]["tau"]
    assert abs(tau - 23e-6) < 4 * e
    assert got["row"]["numbers"]["x_start"][0] == pytest.approx(10e-6) and "x_start" in got["row"]["fixed"]
    (asked,) = p.ask("save")["proposals"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={}).raise_for_status()
    assert lbd.load(path).meta["fit"]["tau"] == tau
    assert float(lbd.plugin_data(path, "lbd-fit")["S21_along_t"]["tau"]) == tau


def test_a_map_fitted_as_an_image_is_drawn_as_contours(viewer):
    client, data = viewer
    x, y = np.linspace(-3, 3, 61), np.linspace(-2, 2, 41)
    xx, yy = np.meshgrid(x, y)
    z = 2 * np.exp(-0.5 * (((xx - 0.5) / 0.8) ** 2 + ((yy + 0.3) / 0.4) ** 2)) + 0.1
    d = lbd.Dataset(title="spot")
    d.add_axis("y", y, unit="m")
    d.add_axis("x", x, unit="m")
    d.add_value("S21", z + np.random.default_rng(3).normal(0, 0.02, z.shape), axes=["y", "x"], unit="V")
    path = d.save(data / "spot.lbd")
    p = Panel(client, path, {"kind": "heatmap", "x": "x", "y": "y", "values": ["S21"]}, name="fit_map")
    p.run("all")
    got = p.ask("shown")
    assert got["total"] == 1 and got["row"]["state"] == 0
    assert [got["row"]["numbers"][n][0] for n in ("x0", "y0", "sigma_x", "sigma_y")] == pytest.approx([0.5, -0.3, 0.8, 0.4], abs=0.02)
    assert len(got["lines"]) >= 5 and len(got["lines"][0]["x"]) > 10


def test_two_swept_axes_give_the_numbers_over_both(viewer):
    client, data = viewer
    flux = np.linspace(-1, 1, 7)
    rng = np.random.default_rng(4)
    c = 6e9 + 1e6 * flux[:, None] + 2e5 * np.arange(5)[None, :]
    z = np.array([[dip(F, c[i, j]) for j in range(5)] for i in range(7)]) + rng.normal(0, 0.02, (7, 5, 201))
    d = lbd.Dataset(title="cube")
    d.add_axis("flux", flux, unit="T")
    d.add_axis("gate", np.arange(5.0), unit="V")
    d.add_axis("freq", F, unit="Hz")
    d.add_value("S21", z, axes=["flux", "gate", "freq"], unit="V")
    path = d.save(data / "cube.lbd")
    p = Panel(client, path, {"kind": "curve", "x": "freq", "series": "flux", "values": ["S21"], "index": {"gate": 2}})
    p.run("all", model="lorentzian")
    got = p.ask("shown", {"flux": 3, "gate": 2})
    centre = next(col for col in got["all"]["columns"] if col["name"] == "centre")
    assert np.reshape(centre["values"], (7, 5)) == pytest.approx(c, abs=2e5) and got["total"] == 35
    assert got["row"]["numbers"]["centre"][0] == pytest.approx(c[3, 2], abs=1e5)


# ---- the review of plan 36: a fit is never saved or shown as something it isn't ------------------------


def saved(client, p, keys=()):
    (asked,) = p.ask("save")["proposals"]
    keys = [c["key"] for c in asked.get("changes", [])] if keys is None else list(keys)
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": keys}).raise_for_status()
    return asked


def script(tmp_path, text, name="mine.py"):
    f = tmp_path / name
    f.write_text("import numpy as np\n" + text, encoding="utf-8")
    return f


def use_script(client, f):
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(f)] if f else []}}).raise_for_status()


def test_a_fit_of_data_written_meanwhile_isnt_kept(viewer, sweep, monkeypatch):
    """It was filed under the new data, and its checksum vouched for it."""
    from lbd_viewer import analysis_tab

    client, _ = viewer
    real = analysis_tab.results_of

    def meanwhile(run, at):
        with h5py.File(sweep, "a") as f:
            f["values/S21"][...] = f["values/S21"][...] + 5
        return real(run, at)

    monkeypatch.setattr(analysis_tab, "results_of", meanwhile)
    p = Panel(client, sweep, CURVES)
    page = p.run("all", model="lorentzian")
    assert "written while this ran" in page["made_note"]
    monkeypatch.undo()
    assert Panel(client, sweep, CURVES).ask("shown", {"power": 7})["all"] is None


def test_an_axis_changed_since_is_said_too(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    saved(client, p)
    with h5py.File(sweep, "a") as f:
        f["axes/freq"][...] = f["axes/freq"][...] * 2
    assert Panel(client, sweep, CURVES).ask("shown", {"power": 7})["all"]["stale"] is True


@pytest.mark.parametrize("name", ["state", "r_squared", "a_error", "label", "model"])
def test_a_parameter_with_a_name_lbd_uses_in_the_file_is_refused(viewer, sweep, tmp_path, name):
    """The parameter's numbers were replaced by LBD's own, and a saved fit showed those."""
    client, _ = viewer
    f = script(tmp_path, f"def model(x, a, {name}):\n    return a + 0 * x + {name}\n")
    use_script(client, f)
    try:
        p = Panel(client, sweep, CURVES)
        page = p.run("one", {"power": 7}, model=str(f))
        assert "give it another name" in page["rows"][0]["error"] and repr(name) in page["rows"][0]["error"]
    finally:
        use_script(client, None)


def test_a_fit_made_with_a_script_that_changed_keeps_its_numbers_and_loses_its_curve(viewer, sweep, tmp_path):
    client, _ = viewer
    f = script(tmp_path, "def model(x, level):\n    return level + 0 * x\n")
    use_script(client, f)
    try:
        p = Panel(client, sweep, CURVES)
        p.run("all", model=str(f))
        saved(client, p)
        before = Panel(client, sweep, CURVES).ask("shown", {"power": 7})
        assert before["curves"] and before["apart"] is None
        f.write_text("def model(x, level):\n    return level + 5 + 0 * x\n", encoding="utf-8")
        after = Panel(client, sweep, CURVES).ask("shown", {"power": 7})
        assert after["curves"] == [] and "mine.py changed since" in after["apart"]
        assert after["row"]["numbers"] == before["row"]["numbers"]
    finally:
        use_script(client, None)


def test_the_metadata_is_of_one_fit(viewer, sweep):
    """A second value's fit left the first one's numbers beside its own words."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    saved(client, p, None)
    d = lbd.load(sweep)
    assert "fwhm_max" in d.meta["fit"]
    with h5py.File(sweep, "a") as f:                                      # your own entry there isn't LBD's to remove
        f["meta/fit"].attrs["mine"] = "kept"
    o = Panel(client, sweep, {**CURVES, "values": ["other"]}, value="other")
    o.run("all", model="line")
    asked = saved(client, o, None)
    assert "fit/fwhm_max" in asked["gone"]
    fit = lbd.load(sweep).meta["fit"]
    assert fit["model"] == "Line" and fit["value"] == "other" and "slope_max" in fit and fit["mine"] == "kept"
    assert not [k for k in fit if k.startswith(("fwhm", "centre", "amplitude"))]


def test_what_a_fit_takes_the_place_of_is_named(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    assert saved(client, p)["replaced"] == ""
    p.run("all", model="gaussian")
    (asked,) = p.ask("save")["proposals"]
    assert asked["replaced"].startswith("Fit of S21 along Frequency: Lorentzian (31 curves, ") and asked["groups"] is True


def test_results_of_another_kind_under_the_name_are_never_replaced(viewer, sweep):
    """An earlier version's flat dataset of that name was deleted without a word."""
    client, _ = viewer
    with h5py.File(sweep, "a") as f:
        g = f.create_group("plugins/lbd-fit")
        g.attrs.update({"plugin": "lbd-fit", "version": "0.0.1", "written": "2026-12-01T00:00:00.000Z", "from": "{}"})
        for name in ("S21_along_freq", "elsewhere"):
            ds = g.create_dataset(name, data=np.arange(31.0))
            ds.attrs.update({"axes": "power", "unit": "", "label": name})
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    saved(client, p)                                                      # (under a name of its own: never in its place)
    o = Panel(client, sweep, {**CURVES, "values": ["other"]}, value="other")
    o.run("all", model="lorentzian")
    saved(client, o)
    with h5py.File(sweep) as f:
        g = f["plugins/lbd-fit"]
        assert np.array_equal(g["S21_along_freq"][...], np.arange(31.0)) and "elsewhere" in g
        assert g["S21_along_freq_2"].attrs["label"].startswith("Fit of S21")
        assert g.attrs["version"] == "0.0.1" and g["other_along_freq"].attrs["label"].startswith("Fit of other")


def test_a_refusal_for_the_metadata_writes_nothing_at_all(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    (asked,) = p.ask("save")["proposals"]
    keys = [c["key"] for c in asked["changes"]]
    from lbd_viewer import plugin_results

    def became(*a, **k):
        raise plugin_results.Refused("nothing was written")

    proposals = plugin_results.for_state(client.state)
    held = proposals.hold(asked["id"])
    proposals.release(held, False)
    real = plugin_results._meta_change
    try:
        plugin_results._meta_change = lambda *a, **k: became
        assert client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": keys}).status_code != 200
    finally:
        plugin_results._meta_change = real
    with h5py.File(sweep) as f:
        assert "plugins" not in f


def test_points_added_to_a_swept_axis_are_said_and_curves_never_measured_arent_failed(viewer, sweep):
    client, _ = viewer
    with h5py.File(sweep, "a") as f:
        f["values/S21"][20:] = np.nan                                     # not measured yet
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    asked = saved(client, p, None)
    assert "11 of 31 curves weren't worked out" in asked["text"]
    fit = lbd.load(sweep).meta["fit"]
    assert fit["failed"] == 0 and fit["not_done"] == 11
    got = Panel(client, sweep, CURVES).ask("shown", {"power": 7})["all"]
    assert got["not_done"] == 11 and got["none"] == 0
    d = lbd.load(sweep)                                                   # a longer sweep in its place
    with h5py.File(sweep, "a") as f:
        for path, data in (("axes/power", np.append(d.axes["power"].data, 1.0)),
                           ("values/S21", np.vstack([d.values["S21"].data, d.values["S21"].data[:1]])),
                           ("values/other", np.vstack([d.values["other"].data, d.values["other"].data[:1]]))):
            kept = dict(f[path].attrs)
            del f[path]
            f.create_dataset(path, data=data).attrs.update(kept)
    again = Panel(client, sweep, CURVES).ask("shown", {"power": 7})
    assert again["all"] is None and "points were added" in again["problem"]


def test_only_the_curves_the_panel_shows_have_their_fit_drawn(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"select": {"power": [1, 2]}}}).raise_for_status()
    assert [c["index"] for c in p.ask("shown", {"power": 1})["curves"]] == [1, 2]


def test_several_values_and_swapped_axes_name_the_right_place(viewer, sweep):
    client, _ = viewer
    both = Panel(client, sweep, {**CURVES, "values": ["S21", "other"]}, value="other")
    both.run("all", model="lorentzian")
    got = both.ask("shown", {"power": 7})
    assert got["apart"] is None and got["curves"]                         # (it said "made with other operations")
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    swapped = Panel(client, sweep, TURNED).ask("shown", {"freq": 5})
    # the plot as it is now: 201 curves, one per frequency, whatever the fit along the other axis has
    assert [w["name"] for w in swapped["where"]] == ["freq"] and swapped["total"] == 201 and swapped["at"] == {"freq": 5}


# ---- plan 37: always the curve shown, and a direction (F-3301, F-3302, F-3310, F-3311) ------------------


def select(client, p, **chosen):
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"select": chosen}}).raise_for_status()


def test_this_curve_is_one_the_panel_shows(viewer, sweep):
    """Without a cursor it was curve 0, shown or not: its start was drawn over another curve."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    select(client, p, power=[12, 20])
    for asked in ({}, {"power": 0}):                                      # no cursor; a cursor of before
        assert p.ask("shown", asked)["at"] == {"power": 12}
        first = p.ask("start", asked, {"model": "lorentzian"})
        assert [c["index"] for c in first["curves"]] == [12]
        assert first["numbers"]["centre"] == pytest.approx(CENTRE[12], abs=3e5)
    assert p.ask("shown", {"power": 20})["at"] == {"power": 20}
    p.run("one", model="lorentzian")
    got = p.ask("shown")
    assert got["row"]["numbers"]["centre"][0] == pytest.approx(CENTRE[12], abs=1e5)
    assert [(c["index"], c["here"]) for c in got["curves"]] == [(12, True)]
    p.run("all", model="lorentzian")
    assert [(c["index"], c["here"]) for c in p.ask("shown", {"power": 20})["curves"]] == [(12, False), (20, True)]


def test_no_curve_shown_is_said_and_nothing_is_fitted(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    select(client, p, power=[])
    got = p.ask("shown")
    assert "tick one" in got["no_curve"] and got["row"] is None and got["curves"] == []
    for what in ("start", "run"):
        assert "No curve is shown" in p.ask(what, ok=False)["detail"]
    p.run("all", model="lorentzian")                                      # every curve needs none shown
    assert p.ask("shown")["all"]["good"] >= 29


def test_the_question_is_answered_for_the_curves_chosen_now(viewer, sweep):
    """The page's next picture, with the new choice, may still be on its way."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    r = client.post(f"/api/explore/{p.id}/analysis-tab/shown", json={**p.of, "settings": {"select": {"power": [9]}}})
    assert r.json()["at"] == {"power": 9}


def test_a_fit_along_each_axis_is_kept_side_by_side(viewer, sweep):
    """The second took the place of the first, also in the file."""
    from lbd_viewer import analysis_tab

    client, _ = viewer
    p, t = Panel(client, sweep, CURVES), Panel(client, sweep, TURNED)
    p.run("all", model="lorentzian")
    mine = p.ask("shown", {"power": 7})
    t.run("all", model="line")
    assert p.ask("shown", {"power": 7})["row"] == mine["row"] and t.ask("shown", {"freq": 5})["from"]["params"]["model"] == "line"
    names = {v["name"]: v for v in client.get("/api/file", params={"path": str(sweep), "explore": True}).json()["values"]}
    assert names["lbd-fit/S21_along_freq/centre"]["shape"] == [31] and names["lbd-fit/S21_along_power/slope"]["shape"] == [201]
    assert names["lbd-fit/S21_along_freq/centre"]["group"]["title"] == "Fit of S21 along Frequency: Lorentzian"
    first, second = saved(client, p), saved(client, t)
    assert "along Frequency" in first["text"] and "along Power" in second["text"] and second["replaced"] == ""
    part = lbd.plugin_data(sweep, "lbd-fit")
    assert part["S21_along_freq"]["centre"].shape == (31,) and part["S21_along_power"]["slope"].shape == (201,)
    analysis_tab.store().forget_all()                                     # another day: both are there
    again = Panel(client, sweep, CURVES).ask("shown", {"power": 7})
    assert again["row"]["numbers"] == mine["row"]["numbers"] and [
        {k: e[k] for k in ("along", "across", "label", "kept")} for e in again["elsewhere"]] == [
        {"along": "power", "across": None, "label": "Power", "kept": True}]
    # an unsaved one along power doesn't hide the saved one along frequency
    t.run("all", model="polynomial")
    assert Panel(client, sweep, CURVES).ask("shown", {"power": 7})["all"]["kept"] is True


def test_a_fit_kept_under_an_earlier_name_is_found_and_keeps_its_place(viewer, sweep):
    """What a group is of is read from its `from`: plan 36's test build named it by the value only."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    saved(client, p)
    with h5py.File(sweep, "a") as f:
        f["plugins/lbd-fit"].move("S21_along_freq", "S21")
    p = Panel(client, sweep, CURVES)
    assert p.ask("shown", {"power": 7})["all"]["kept"] is True
    p.run("all", model="gaussian")
    assert "Lorentzian" in saved(client, p)["replaced"]
    assert [k for k, v in lbd.plugin_data(sweep, "lbd-fit").items() if isinstance(v, dict) and "state" in v] == ["S21"]


def test_one_saved_fit_is_removed_and_the_other_stays(viewer, sweep):
    client, _ = viewer
    p, t = Panel(client, sweep, CURVES), Panel(client, sweep, TURNED)
    p.run("all", model="lorentzian")
    t.run("all", model="line")
    saved(client, p), saved(client, t)
    got = client.get("/api/file/plugin-parts", params={"path": str(sweep)}).json()
    (part,) = got["parts"]
    assert [(x["group"], x["label"], x["curves"]) for x in part["sets"]] == [
        ("S21_along_freq", "Fit of S21 along Frequency: Lorentzian", 31), ("S21_along_power", "Fit of S21 along Power: Line", 201)]
    body = {"path": str(sweep), "plugin": "lbd-fit", "version": got["version"]}
    assert client.post("/api/file/plugin-parts/remove", json={**body, "group": "nothing"}).status_code != 200
    body["version"] = client.get("/api/file/plugin-parts", params={"path": str(sweep)}).json()["version"]
    left = client.post("/api/file/plugin-parts/remove", json={**body, "group": "S21_along_freq"}).json()
    assert [x["group"] for x in left["parts"][0]["sets"]] == ["S21_along_power"]
    client.post("/api/file/plugin-parts/remove", json={**body, "version": left["version"], "group": "S21_along_power"}).raise_for_status()
    with h5py.File(sweep) as f:
        assert "plugins" not in f                                         # nothing empty stays behind


def test_the_reasons_to_look_are_saved_with_the_fit(viewer, sweep):
    """Opened again, a doubtful fit said only that "it was marked as doubtful" (F-3316)."""
    from lbd_viewer import analysis_tab

    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    why = p.ask("shown", {"power": NOISE})["row"]["doubts"]
    saved(client, p)
    analysis_tab.store().forget_all()
    again = Panel(client, sweep, CURVES).ask("shown", {"power": NOISE})
    assert why and again["all"]["kept"] and again["row"]["doubts"] == why


def test_very_many_reasons_are_kept_as_far_as_they_fit(viewer, sweep):
    from lbd_viewer import analysis_tab

    r = analysis_tab.Results(plugin="p", version="1", name="n", tab="Fit", value="v", form=None, along="x", across=None, axes=["a", "b"],
                             params={}, steps=[], columns=[], numbers={}, errors={}, state=np.ones((100, 100), dtype=np.uint8),
                             doubts={(i, j): ["a reason of some length"] for i in range(100) for j in range(100)})
    kept = analysis_tab.why_to_keep(r)
    assert 100 < len(kept["doubts"]) < 10_000 and len(json.dumps(kept)) < 64_000          # an attribute's size in HDF5
    assert analysis_tab._why_kept(kept, "doubts", (100, 100))[(0, 5)] == ["a reason of some length"]


# ---- plan 37: nothing refused afterwards, no reason left out (F-3305, F-3306, F-3313, F-3315 to F-3317) ----


def test_a_range_without_points_is_said_before_any_run(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    got = p.ask("start", {"power": 3}, {"model": "lorentzian", "fit_range": [1.0, 2.0]})
    assert got["numbers"] is None and got["problem"] == "The range leaves no points to work on; Curve needs at least 3."


def test_every_curve_over_an_axis_the_file_hasnt_is_refused_at_once(viewer, sweep):
    """All 31 curves were fitted, then it was said that the results have no place."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    assert p.ask("shown")["cant_every"] is None
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"equations": {"x": "x * 1e-9"}}}).raise_for_status()
    assert "turn that off" in p.ask("shown")["cant_every"]
    assert "turn that off" in p.ask("run", scope="all", ok=False)["detail"]
    p.run("one", {"power": 3}, model="line")                              # one curve's numbers need no place


def test_a_fit_that_fails_says_why_in_plain_words(viewer):
    """"Its curve can't be drawn:" with nothing after it, scipy's words, and the plugin's name and version first."""
    client, data = viewer
    d = lbd.Dataset(title="few")
    d.add_axis("t", np.arange(4.0), unit="s")
    d.add_value("S21", [1.0, 2.0, 1.0, np.nan], axes="t", unit="V")
    p = Panel(client, d.save(data / "few.lbd"), {"kind": "curve", "x": "t", "values": ["S21"]})
    p.run("one", model="gaussian")
    got = p.ask("shown")
    assert got["problem"] is None and got["curves"] == [] and got["row"]["failure"].startswith("Too few points: 3 usable")


def test_the_results_are_known_to_the_plot_types_and_to_a_remembered_view(viewer, sweep):
    """A fitted number was offered in a heat map, which can't draw it, and a panel of one was thrown away when the
    file was opened again: "is gone", though it was in the list, even saved in the file."""
    from lbd_viewer import analysis_tab, plugin_values

    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    name = "lbd-fit/S21_along_freq/centre"
    kinds = {k["name"]: k for k in client.post("/api/kinds", json={"path": str(sweep)}).json()["kinds"]}
    assert kinds["heatmap"]["refused"][name] == f"'{name}' has one axis (Power); a heat map needs two" and name in kinds["curve"]["values"]
    view = {"version": 2, "active": 1, "panels": [{"spec": {"kind": "curve", "values": ["S21"], "x": "freq"}}, {"spec": {"kind": "curve", "values": [name], "x": "power"}}]}
    client.put("/api/explore/remembered", json={"path": str(sweep), "state": view}).raise_for_status()

    def again():
        return client.get("/api/explore/remembered", params={"path": str(sweep)}).json()

    assert again()["note"] is None and len(again()["state"]["panels"]) == 2
    saved(client, p)
    analysis_tab.store().forget_all(), plugin_values.made().forget_all()  # LBD Viewer was stopped
    assert again()["note"] is None and len(again()["state"]["panels"]) == 2
    with h5py.File(sweep, "a") as f:
        del f["plugins"]
    assert len(again()["state"]["panels"]) == 1 and "a result that isn't saved goes" in again()["note"]


def test_a_fit_of_complex_data_says_of_which_form(viewer):
    """A fit of the magnitude and one in dB had the same name: one took the other's place in the file unnamed."""
    client, data = viewer
    f = np.linspace(4.95e9, 5.05e9, 101)
    d = lbd.Dataset(title="s21")
    d.add_axis("p", [0.0, 1.0], unit="dBm")
    d.add_axis("f", f, unit="Hz")
    d.add_value("S21", np.stack([1 - 0.8 / (1 + 2j * (f - 5e9 - c) / 6e6) for c in (0, 2e6)]), axes=["p", "f"])
    path = d.save(data / "forms.lbd")
    spec = {"kind": "curve", "x": "f", "series": "p", "values": ["S21"]}
    p = Panel(client, path, {**spec, "complex": "abs"})
    p.run("all", model="lorentzian")
    assert saved(client, p)["text"].startswith("Fit of S21 as Magnitude along f: Lorentzian")
    q = Panel(client, path, {**spec, "complex": "db"})
    assert "this panel shows Magnitude (dB)" in q.ask("shown")["apart"]
    q.run("all", model="lorentzian")
    asked = saved(client, q)
    assert asked["text"].startswith("Fit of S21 as Magnitude (dB) along f") and asked["replaced"].startswith("Fit of S21 as Magnitude along f")


def test_a_fit_of_another_direction_is_saved_without_turning_the_plot(viewer, sweep, caplog):
    """Plan 38: x was saved three times, y never, and the page let one think that both were."""
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="gaussian")
    turned = Panel(client, sweep, TURNED)
    turned.run("all", model="line")
    with caplog.at_level("INFO"):
        for again in range(2):
            (asked,) = p.ask("save")["proposals"]
            assert asked["title"] == "Fit of S21 along Frequency: Gaussian"
            assert asked["waiting"] == ["Fit of S21 along Power: Line"]            # the question says what isn't in the file
            client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
            p.run("all", model="gaussian")
    assert "LBD wrote “Fit of S21 along Frequency: Gaussian” into" in caplog.text
    (other,) = p.ask("shown")["elsewhere"]
    assert (other["along"], other["kept"], other["some"]) == ("power", False, True)
    listed = {v["name"]: v["kept"] for v in client.get("/api/file", params={"path": str(sweep), "explore": True}).json()["values"] if "/" in v["name"]}
    assert listed["lbd-fit/S21_along_power/slope"] is False

    def save(run):
        return client.post(f"/api/explore/{p.id}/analysis-tab/save", json={**p.of, "along": "power", "across": None, "run": run})

    newer = turned.run("all", model="line")["run"]                                 # run again in another tab meanwhile
    assert newer != other["run"]
    assert save(other["run"]).status_code == 400 and "another run" in save(other["run"]).json()["detail"]
    (other,) = p.ask("shown")["elsewhere"]
    (asked,) = save(other["run"]).json()["proposals"]
    assert asked["title"] == "Fit of S21 along Power: Line"
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    assert [e["kept"] for e in p.ask("shown")["elsewhere"]] == [True]
    part = lbd.plugin_data(sweep, "lbd-fit")
    assert part["S21_along_freq"]["model"] == "Gaussian" and part["S21_along_power"]["model"] == "Line"


# ---- plan 38: the fits without the data under them --------------------------------------------------------


def picture(client, p, **body):
    r = client.post(f"/api/explore/{p.id}/render", json=body)
    r.raise_for_status()
    meta = json.loads(r.headers["X-LBD-Frame"])
    return np.frombuffer(r.content, np.uint8).reshape(meta["height"], meta["width"], 4), meta


@pytest.mark.parametrize("spec, settings", [
    (CURVES, {}), ({**CURVES, "series": "none"}, {}), (CURVES, {"rcparams": {"lines.marker": "."}}),
    ({"kind": "heatmap", "x": "freq", "y": "power", "values": ["S21"]}, {}), ({**CURVES, "values": ["S21", "other"]}, {})])
def test_a_picture_without_the_data_is_the_same_but_for_the_data(viewer, sweep, spec, settings):
    client, _ = viewer
    p = Panel(client, sweep, spec)
    before, meta = picture(client, p, settings=settings)
    alone, less = picture(client, p, settings=settings, data=False)
    left, top, w, h = meta["plot"]
    inside = np.zeros(before.shape[:2], bool)
    inside[top:top + h, left:left + w] = True
    assert (before[~inside] == alone[~inside]).all()                               # axes, ticks, labels, colour bar, legend
    middle = alone[top + 12:top + h - 12, left + 12:left + w - 12].reshape(-1, 4)
    if len(spec["values"]) == 1:                                                    # (two values: a legend inside)
        assert len(np.unique(middle, axis=0)) == 1                                 # nothing of the data left
    assert (middle == middle[-1]).all(axis=1).mean() > 0.9 and not (before == alone).all()
    assert (meta["data"], less["data"]) == (True, False)
    for k in ("xlim", "ylim", "full", "plot", "note", "labels"):
        assert meta[k] == less[k]
    again, _ = picture(client, p, settings=settings)                               # and all of it is there again
    assert (again == before).all()


def test_a_fit_is_the_same_with_the_data_hidden_and_has_its_colour(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    seen = p.ask("shown", {"power": 3})
    picture(client, p, data=False)
    assert p.ask("shown", {"power": 3}) == seen
    assert len({c["color"] for c in seen["curves"]}) > 10 and all(c["color"].startswith("#") for c in seen["curves"])
    assert seen["without"] == 31 - len(seen["curves"])
    two = Panel(client, sweep, {**CURVES, "values": ["other", "S21"]})              # the second value: its own curves' colours
    two.run("all", model="lorentzian")
    both = two.ask("shown", {"power": 3})
    # one curve per power for each value (plan 43): a power's colour is the same for both values (their
    # line styles differ), so S21's fits, the second value's, have the colours of S21 shown alone
    assert both["curves"] and [c["color"] for c in both["curves"]] == [c["color"] for c in seen["curves"]]


# ---- plan 39: results that aren't saved are kept on this computer ------------------------------------------


def started_again():
    """As LBD Viewer stopped and started: only what is on the disk is left."""
    from lbd_viewer import analysis_tab, plugin_values

    analysis_tab.store().forget_all(), plugin_values.made().forget_all()


def unsaved(client, path):
    """The names of the results listed for the file that aren't in it."""
    return {v["group"]["title"] for v in client.get("/api/file", params={"path": str(path), "explore": True}).json()["values"]
            if v.get("group") and v["kept"] is False}


def test_a_fit_that_isnt_saved_is_there_again_after_a_restart(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    p.run("all", model="lorentzian")
    before = p.ask("shown", {"power": NOISE})
    started_again()
    assert unsaved(client, sweep) == {"Fit of S21 along Frequency: Lorentzian"}
    q = Panel(client, sweep, CURVES)
    got = q.ask("shown", {"power": NOISE})
    assert got["all"]["kept"] is False and got["row"] == before["row"] and got["from"]["params"] == before["from"]["params"]
    assert got["curves"][3]["y"] == pytest.approx(before["curves"][3]["y"])
    (asked,) = q.ask("save")["proposals"]                                          # and it can be saved then
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    started_again()
    assert unsaved(client, sweep) == set() and Panel(client, sweep, CURVES).ask("shown")["all"]["kept"] is True


def test_a_fit_that_isnt_saved_stays_with_its_data(viewer, sweep):
    """A script's label or view isn't another data, nor is a new name; other numbers are."""
    client, _ = viewer
    Panel(client, sweep, CURVES).run("all", model="lorentzian")
    name = {"Fit of S21 along Frequency: Lorentzian"}
    lbd.set_labels(sweep, tags=["by a script"])
    assert unsaved(client, sweep) == name
    lbd.set_plot(sweep, spec={"kind": "heatmap"})
    started_again()
    assert unsaved(client, sweep) == name
    moved = client.post("/api/file/rename", json={"path": str(sweep), "name": f"moved {sweep.name}"})
    moved.raise_for_status()
    new = Path(moved.json()["path"])
    assert unsaved(client, new) == name
    started_again()
    assert unsaved(client, new) == name
    d = lbd.load(new)
    d["S21"].data[0, 0] += 1
    d.save(new, overwrite=True)
    assert unsaved(client, new) == set()
    started_again()
    assert unsaved(client, new) == set()


def test_a_fit_that_isnt_saved_is_removed_when_asked(viewer, sweep):
    client, _ = viewer
    p = Panel(client, sweep, CURVES)
    run = p.run("all", model="lorentzian")["run"]
    assert run
    shown = p.ask("shown")["all"]["run"]
    bad = client.post(f"/api/explore/{p.id}/analysis-tab/remove", json={**p.of, "run": shown + 1000})
    assert bad.status_code == 409 and unsaved(client, sweep)
    client.post(f"/api/explore/{p.id}/analysis-tab/remove", json={**p.of, "run": shown}).raise_for_status()
    assert unsaved(client, sweep) == set() and p.ask("shown")["all"] is None
    started_again()
    assert unsaved(client, sweep) == set()


def test_without_its_database_fitting_works_as_before_and_it_is_said_once(viewer, sweep, monkeypatch):
    from lbd_viewer import analysis_tab, kept

    client, _ = viewer
    broken = kept.Kept(Path(sweep).parent / "no" / "such")
    monkeypatch.setattr(broken, "_open", lambda: (_ for _ in ()).throw(OSError("no room")))
    analysis_tab.store().keep_in(broken)
    try:
        p = Panel(client, sweep, CURVES)
        p.run("all", model="lorentzian")
        assert p.ask("shown")["all"] and "can't be used now (no room)" in broken.problem
    finally:
        analysis_tab.store().keep_in(client.app.state.lbd.kept)
