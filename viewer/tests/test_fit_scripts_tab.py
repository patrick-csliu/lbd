"""A user's fit script in the Fit tab (plan 42): its own settings as fields of the form, its own fit, numbers worked out
from the parameters, the curve's place in the sweep, and complex values fitted once and drawn in every form."""

import json
import textwrap

import numpy as np
import pytest

import lbd
from test_analysis_tab import Panel, viewer  # noqa: F401 - the viewer with the fitting plugin

FREQ = np.linspace(4.9e9, 5.1e9, 401)
POWER = np.array([-30.0, -20.0, -10.0])
BIAS = np.array([0.0, 1.0])
CENTRE = 5e9 + np.array([[0.0, 1e7], [2e6, 1.2e7], [4e6, 1.4e7]])          # over power and bias

RESONATOR = '''
"""Resonance"""
import numpy as np

values = "complex"
titles = {"q_k": "Q", "width": "Width"}
places = ["centre"]
units = {"centre": "x", "size": "value", "width": "x", "per_power": "x"}
settings = {"turns": {"title": "Turns", "default": 1, "min": 0, "max": 3}}

def model(x, size, q_k, centre, *, turns):
    """size (1 - 1 / (1 + 2i Q (x / centre - 1)))"""
    z = 1 - 0.8 / (1 + 2j * 1e3 * q_k * (x / centre - 1))
    return size * z * np.exp(-2j * np.pi * turns * (x - 4.9e9) / 2e8)

def guess(x, values):
    return {"size": abs(values[0]), "q_k": 0.5, "centre": x[np.argmin(abs(values))]}

def derived(q_k, centre, *, at):
    return {"width": centre / q_k / 1e3, "per_power": centre / at["power"]}
'''


def resonance(x, centre, q=600.0, turns=1):
    return 1.5 * (1 - 0.8 / (1 + 2j * q * (x / centre - 1))) * np.exp(-2j * np.pi * turns * (x - 4.9e9) / 2e8)


@pytest.fixture
def made(viewer, request, tmp_path):  # noqa: F811
    client, folder = viewer
    rng = np.random.default_rng(4)
    z = np.array([[resonance(FREQ, c) for c in row] for row in CENTRE])
    z = z + 0.01 * (rng.standard_normal(z.shape) + 1j * rng.standard_normal(z.shape))
    d = lbd.Dataset(title="resonator")
    d.add_axis("power", POWER, unit="dBm", label="Power")
    d.add_axis("bias", BIAS, unit="V", label="Bias")
    d.add_axis("freq", FREQ, unit="Hz", label="Frequency")
    d.add_value("S", z, axes=["power", "bias", "freq"], unit="V", label="S")
    d.add_value("real", np.abs(z), axes=["power", "bias", "freq"], unit="V", label="Real")
    path = d.save(folder / f"{request.node.name[:50].replace('[', '_').replace(']', '')}.lbd")

    def script(text, name="resonator.py"):
        file = tmp_path / name
        file.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")
        r = client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [str(file)]}})
        assert r.status_code == 200, r.text
        return str(file)
    yield client, path, script
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": []}})


def panel(client, path, form="abs", value="S", **more):
    return Panel(client, path, {"kind": "curve", "x": "freq", "series": "power", "values": [value], "index": {"bias": 1}, "complex": form, **more},
                 value=value)


def test_a_scripts_settings_are_fields_of_the_form_and_reach_it(made):
    client, path, script = made
    file = script(RESONATOR)
    p = panel(client, path)
    asked = p.ask("describe", params={"model": file})
    assert asked["fields"] == {"turns": {"title": "Turns", "type": "integer", "default": 1, "minimum": 0, "maximum": 3}}
    assert p.ask("describe", params={"model": "gaussian"}) == {"fields": {}, "problem": None}
    p.run("one", {"power": 1}, model=file)
    good = p.ask("shown", {"power": 1})["row"]
    p.run("one", {"power": 1}, model=file, script_settings={"turns": 0, "of_another_script": "x"})
    bad = p.ask("shown", {"power": 1})["row"]
    assert good["state"] == 0 and good["summary"][0]["value"] > 0.99 > 0.9 > bad["summary"][0]["value"]
    wrong = client.post(f"/api/explore/{p.id}/analysis-tab/run", json={**p.of, "params": {"model": file, "script_settings": {"turns": 9}}})
    assert wrong.status_code == 400 and "Turns" in wrong.json()["detail"]
    client.put("/api/plugins/lbd-fit/settings", json={"values": {"scripts": [script("def model(x):\n    return x\n", "broken.py")]}})
    assert "at least one parameter" in p.ask("describe", params={"model": file.replace("resonator.py", "broken.py")})["problem"]


def test_numbers_worked_out_and_the_place_in_the_sweep(made):
    client, path, script = made
    file = script(RESONATOR)
    p = panel(client, path)
    first = p.ask("start", {"power": 2}, {"model": file})
    assert first["problem"] is None and first["numbers"]["per_power"] == pytest.approx(first["numbers"]["centre"] / -10)
    p.run("all", model=file)
    got = p.ask("shown", {"power": 0})
    columns = {c["name"]: c for c in got["all"]["columns"]}
    assert columns["q_k"]["title"] == "Q" and columns["centre"]["on"] == "x" and columns["width"]["derived"] is True
    assert "derived" not in columns["centre"] and got["all"]["good"] == 6
    centre, width = (np.array(columns[n]["values"]).reshape(3, 2) for n in ("centre", "width"))
    assert centre == pytest.approx(CENTRE, rel=1e-5) and width == pytest.approx(CENTRE / 600, rel=0.05)
    assert np.array(columns["per_power"]["values"]).reshape(3, 2) == pytest.approx(centre / POWER[:, None])
    assert all(e > 0 for e in columns["width"]["errors"])


FORMS = {"abs": np.abs, "db": lambda z: 20 * np.log10(np.abs(z)), "phase_unwrap": lambda z: np.unwrap(np.angle(z)), "real": np.real}


def test_a_complex_fit_is_drawn_in_every_form_and_read_again_from_the_file(made):
    from lbd_viewer import analysis_tab

    client, path, script = made
    file = script(RESONATOR)
    p = panel(client, path)
    p.run("all", model=file)
    (asked,) = p.ask("save")["proposals"]
    (made_now,) = analysis_tab.store().every(path, "lbd-fit", "fit_curve", "S")
    again = analysis_tab.from_bytes(analysis_tab.to_bytes(made_now))    # (as LBD's database keeps one not saved yet)
    assert again.complex and again.columns == made_now.columns
    for kept in (False, True):
        if kept:
            client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
            analysis_tab.store().forget_all()                          # as another viewer, another day
        for form, numbers in FORMS.items():
            got = panel(client, path, form).ask("shown", {"power": 1})
            assert got["all"]["kept"] is kept and got["apart"] is None and got["problem"] is None
            assert [c["index"] for c in got["curves"]] == [0, 1, 2]
            for c, centre in zip(got["curves"], CENTRE[:, 1]):
                want = numbers(resonance(np.array(c["x"]), centre))
                assert np.max(np.abs(np.array(c["y"]) - want)) < 0.15, form
        m = Panel(client, path, {"kind": "heatmap", "x": "freq", "y": "power", "values": ["S"], "index": {"bias": 1}, "complex": "abs"},
                  value="S").ask("shown", {"power": 1})
        assert [c["index"] for c in m["curves"]] == [1] and len(m["points"]) == 3
    group = lbd.plugin_data(path, "lbd-fit")["S_along_freq"]
    origin = json.loads(group["from"]) if isinstance(group["from"], str) else group["from"]
    assert origin["input"] == "complex" and origin["form"] is None and {"name": "width", "title": "Width", "on": None, "derived": True} in origin["columns"]


def test_a_phase_gets_its_datas_whole_turns(made):
    """The data's unwrapped phase starts anywhere: the curve goes with it, not beside it."""
    client, path, script = made
    file = script(RESONATOR)
    p = panel(client, path, "phase_deg_unwrap")
    p.run("one", {"power": 1}, model=file, fit_range=[5.0e9, 5.04e9])
    (c,) = p.ask("shown", {"power": 1})["curves"]
    z = lbd.load(path).values["S"].data[1, 1]
    data = np.interp(c["x"], FREQ, np.degrees(np.unwrap(np.angle(z))))
    assert np.max(np.abs(np.array(c["y"], dtype=float) - data)) < 10


def test_what_a_complex_script_cant_do_is_said(made):
    client, path, script = made
    file = script(RESONATOR)
    real = panel(client, path, value="real")
    assert "works on complex values" in real.ask("start", {"power": 1}, {"model": file})["problem"]
    r = client.post(f"/api/explore/{real.id}/analysis-tab/run", json={**real.of, "at": {"power": 1}, "params": {"model": file}})
    assert r.status_code == 400 and "works on complex values; this value is real" in r.json()["detail"]
    # operations on the numbers shown come after the complex values: said, not drawn beside the data
    p = panel(client, path)
    p.run("one", {"power": 1}, model=file)
    step = {"op": "subtract_mean", "on": True, "along": "x"}
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"ops": [step]}}).raise_for_status()
    got = p.ask("shown", {"power": 1})
    assert got["row"] is not None and got["curves"] == [] and "before the operations this panel has" in got["apart"]
    # an operation on the complex values is part of what was fitted
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"ops": [{"op": "rotation", "on": True, "phi": 90.0}]}}).raise_for_status()
    assert "other operations on the complex values" in p.ask("shown", {"power": 1})["apart"]


def test_a_scripts_own_fit_in_the_tab(made):
    client, path, script = made
    file = script('''
        """Highest point"""
        def model(x, height, more, *, at):
            return height + more + 0 * x + 0 * at["bias"]

        def fit(x, values, start, *, fixed, rng):
            return {"height": (fixed.get("height", values.max()), 0.25), "more": 0}

        def check(x, values, parameters, errors):
            return {"warnings": "low" if parameters["height"] < 1 else [], "notes": ["by hand"]}
    ''', "own.py")
    p = panel(client, path)
    top = np.abs(lbd.load(path).values["S"].data[1, 1]).max()
    p.run("one", {"power": 1}, model=file)
    got = p.ask("shown", {"power": 1})
    assert got["row"]["numbers"]["height"] == [pytest.approx(top), 0.25] and "by hand" in got["from"]["notes"]
    assert got["problem"] is None and got["curves"][0]["y"] == pytest.approx([top] * len(got["curves"][0]["x"]))
    p.run("one", {"power": 1}, model=file, constraints={"height": {"fixed": 0.5}})
    got = p.ask("shown", {"power": 1})
    assert got["row"]["numbers"]["height"][0] == 0.5 and "low" in got["row"]["doubts"] and got["row"]["fixed"] == ["height"]


# ---- on a scatter plot: the I/Q plane --------------------------------------------------------------

def plane(client, path, **spec):
    """A scatter plot of the complex value, Re against Im, with every point of the frequency and the power."""
    return Panel(client, path, {"kind": "scatter", "values": ["S"], "complex": "iq", "color": "power", "all": ["freq"],
                                "index": {"bias": 1}, **spec}, value="S")


def off_by(curve, centre):
    """The farthest a drawn curve is from the resonance it is of, in the plane (the circle, whatever its points)."""
    want = resonance(np.linspace(FREQ[0], FREQ[-1], 20001), centre)
    z = np.array(curve["x"]) + 1j * np.array(curve["y"])
    return max(np.min(np.abs(want - p)) for p in z)


def test_a_complex_fit_is_made_and_drawn_on_the_scatter_plot(made):
    client, path, script = made
    file = script(RESONATOR)
    p = plane(client, path)
    got = p.ask("shown")
    assert got["along"] == {"name": "freq", "label": "Frequency", "unit": "Hz", "ends": [4.9e9, 5.1e9]} and got["total"] == 6 and got["apart"] is None
    assert [(d["name"], d["length"]) for d in got["directions"]] == [("power", 3), ("freq", 401)]
    start = p.ask("start", {"power": 1}, {"model": file})
    assert start["problem"] is None and len(start["curves"]) == 1
    p.run("one", {"power": 1}, model=file)
    (c,) = p.ask("shown", {"power": 1})["curves"]
    assert c["index"] == 1 and off_by(c, CENTRE[1, 1]) < 0.01
    p.run("all", model=file)
    got = p.ask("shown", {"power": 1})
    assert got["all"]["good"] == 6 and [c["index"] for c in got["curves"]] == [0, 1, 2]
    assert all(off_by(c, centre) < 0.01 for c, centre in zip(got["curves"], CENTRE[:, 1]))
    # the same fit on the curves, and the other way round: one set of results
    on_curves = panel(client, path, "db").ask("shown", {"power": 1})
    assert on_curves["all"]["run"] == got["all"]["run"] and on_curves["row"] == got["row"] and len(on_curves["curves"]) == 3
    # its slider: the other curves
    other = plane(client, path, index={"bias": 0}).ask("shown", {"power": 1})
    assert all(off_by(c, centre) < 0.01 for c, centre in zip(other["curves"], CENTRE[:, 0]))
    (asked,) = p.ask("save")["proposals"]
    client.post(f"/api/plugins/proposals/{asked['id']}", json={"keys": []}).raise_for_status()
    assert "S_along_freq" in lbd.plugin_data(path, "lbd-fit")


def test_the_circle_turns_with_its_points_and_other_changes_are_said(made):
    client, path, script = made
    file = script(RESONATOR.replace("centre, *, turns", "centre, phase, *, turns").replace("return size * z", "return size * np.exp(1j * phase) * z")
                  .replace('"q_k": 0.5', '"q_k": 0.5, "phase": np.angle(values[0])'))
    p = plane(client, path)
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"ops": [{"op": "rotation", "on": True, "phi": 90.0}]}}).raise_for_status()
    p.run("one", {"power": 1}, model=file)
    got = p.ask("shown", {"power": 1})
    assert got["apart"] is None and got["row"]["numbers"]["phase"][0] == pytest.approx(np.pi / 2, abs=0.01)
    (c,) = got["curves"]
    assert off_by({"x": c["y"], "y": -np.array(c["x"])}, CENTRE[1, 1]) < 0.01          # (turned back)
    client.post(f"/api/explore/{p.id}/render", json={"settings": {"ops": [{"op": "subtract_mean", "on": True, "along": "x"}]}}).raise_for_status()
    p.run("one", {"power": 1}, model=file)
    got = p.ask("shown", {"power": 1})
    assert got["curves"] == [] and "of the points as stored" in got["apart"]


def test_what_a_scatter_plot_cant_show_is_said(made):
    client, path, script = made
    p = plane(client, path)
    assert "I/Q plane shows complex" in p.ask("start", {"power": 1}, {"model": "lorentzian"})["problem"]
    r = client.post(f"/api/explore/{p.id}/analysis-tab/run", json={**p.of, "params": {"model": "lorentzian"}})
    assert r.status_code == 400 and "real numbers" in r.json()["detail"]
    c = panel(client, path)
    c.run("one", {"power": 1}, model="lorentzian")
    got = p.ask("shown", {"power": 1})
    assert got["curves"] == [] and "only one of complex values can be drawn" in got["apart"]
    real = Panel(client, path, {"kind": "scatter", "values": ["real"], "x": "freq"}, value="real")
    assert "has no curves to work on" in real.ask("shown")["no_curve"]
    assert "has no curves to work on" in real.ask("start", ok=False)["detail"]
