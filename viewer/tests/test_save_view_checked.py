"""Save view writes only a view that can be drawn (plan 21.5c, F-004, F-018): the server checks the
plot settings and the style like a figure before it touches the file; answers of the figure sent
back with the settings (`along` among them) are not saved."""

import numpy as np

import lbd


def two_values(data_dir):
    d = lbd.Dataset("pair")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s")
    d.add_value("a", np.sin(t), axes="t", unit="V")
    d.add_value("b", np.cos(t), axes="t", unit="V")
    d.plot = {"kind": "curve", "values": ["a"]}
    p = data_dir / "pair.lbd"
    d.save(p)
    return p


def test_a_style_the_figure_refuses_is_not_saved(client, data_dir):
    p = two_values(data_dir)
    before = p.read_bytes()
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a"]},
                                           "style": {"figure": {"dpi": 20}}})
    assert r.status_code == 400 and "dpi" in r.json()["detail"]
    assert p.read_bytes() == before


def test_settings_the_figure_refuses_are_not_saved(client, data_dir):
    p = two_values(data_dir)
    before = p.read_bytes()
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a", "b"], "right": ["c"]}})
    assert r.status_code == 400 and "right" in r.json()["detail"]
    assert p.read_bytes() == before


def test_a_value_as_the_horizontal_axis_is_saved(client, data_dir):
    p = two_values(data_dir)
    answer = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "values": ["b"], "x": "a"}, "whole": True})
    answer.raise_for_status()
    spec = answer.json()["spec"]
    assert "along" in spec                                       # an answer of the figure
    spec.pop("slices", None)                                     # as the page sends it
    r = client.put("/api/file/plot", json={"path": str(p), "spec": spec})
    assert r.status_code == 200, r.json()
    saved = lbd.load(p).plot
    assert saved["x"] == "a" and "along" not in saved
