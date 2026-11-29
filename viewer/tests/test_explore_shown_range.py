"""Plan 26 lane E, the server side: all of the data as shown (F-1500), numbers too large to draw
(F-1506), a slider position counted from the end (F-1002), a cursor asked for at a display
scaling of 125 % (F-1204)."""

import json

import lbd
import numpy as np


def open_view(client, path, spec=None):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": 640, "height": 420, "dpr": 1})
    r.raise_for_status()
    return r.json()


def render(client, sid, **body):
    r = client.post(f"/api/explore/{sid}/render", json={"format": "raw", **body})
    return r, (json.loads(r.headers["X-LBD-Frame"]) if r.status_code == 200 else None)


def test_all_of_the_data_after_a_plot_change_is_the_data_as_shown(client, data_dir):
    """F-1500: the /spec answer's `full` is the stored data's range (the session draws operations
    with each picture); a picture asked with no limits shows the data after the operations."""
    d = lbd.Dataset()
    d.add_axis("power", [0.0, 1.0, 2.0])
    d.add_axis("t", np.linspace(0, 1, 50))
    d.add_value("v", 2 + 5e-3 * np.sin(np.outer([1.0, 2.0, 3.0], np.linspace(0, 6, 50))), axes=["power", "t"], unit="V")
    d.save(data_dir / "wiggle.lbd")
    o = open_view(client, data_dir / "wiggle.lbd", {"kind": "curve", "x": "t", "series": "power"})
    settings = {"ops": [{"op": "subtract_mean", "along": "x"}]}
    r = client.post(f"/api/explore/{o['session']}/spec", json={"spec": {"kind": "heatmap"}})
    r.raise_for_status()
    r = client.post(f"/api/explore/{o['session']}/spec", json={"spec": {"kind": "curve", "x": "t", "series": "power"}})
    r.raise_for_status()
    stored = r.json()["full"]
    assert stored[1][0] > 1.9                                       # the stored 2 V
    _, meta = render(client, o["session"], xlim=None, ylim=None, settings=settings)
    lo, hi = meta["ylim"]
    assert lo < 0 < hi and hi - lo < 0.1 * (stored[1][1] - stored[1][0]) + 20   # about ±5 mV, in mV
    assert meta["ylim"] == meta["full"][1]


def test_numbers_too_large_to_draw_are_said_in_the_datas_words(client, data_dir):
    """F-1506: the automatic range was checked as typed limits ("type limits between …")."""
    d = lbd.Dataset()
    d.add_axis("x", np.arange(10.0), unit="mm")
    d.add_value("h", np.linspace(1.0e300, 1.5e300, 10), axes="x", unit="mm")
    d.save(data_dir / "huge.lbd")
    o = open_view(client, data_dir / "huge.lbd")
    r, _ = render(client, o["session"], xlim=None, ylim=None)
    assert r.status_code == 400
    text = r.json()["detail"]
    assert "too large to draw" in text and "reach about 1.5e+300" in text and "type limits" not in text


def test_a_margin_past_the_largest_drawable_number_is_cut(client, data_dir):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(10.0), unit="mm")
    d.add_value("h", np.linspace(0.2e300, 0.99e300, 10), axes="x", unit="mm")
    d.save(data_dir / "near.lbd")
    o = open_view(client, data_dir / "near.lbd")
    r, meta = render(client, o["session"], xlim=None, ylim=None)
    assert r.status_code == 200
    assert max(abs(v) for v in meta["ylim"]) <= 1e300 and meta["ylim"][1] >= 0.99e300


def test_a_slider_at_minus_one_is_the_last_point(client, data_dir):
    """F-1002: a saved view with `index: {power: -1}` (the docs: −1 is the last point)."""
    d = lbd.Dataset()
    d.add_axis("power", [-20.0, -10.0, 0.0], unit="dBm")
    d.add_axis("f", np.linspace(0, 1, 20), unit="GHz")
    d.add_value("s", np.outer([1.0, 2.0, 3.0], np.ones(20)), axes=["power", "f"])
    d.save(data_dir / "sweep.lbd")
    o = open_view(client, data_dir / "sweep.lbd", {"kind": "curve", "x": "f", "series": "none", "index": {"power": -1}})
    assert o["spec"]["index"]["power"] == 2
    last = open_view(client, data_dir / "sweep.lbd", {"kind": "curve", "x": "f", "series": "none", "index": {"power": 2}})
    _, a = render(client, o["session"], xlim=None, ylim=None)
    _, b = render(client, last["session"], xlim=None, ylim=None)
    assert a["ylim"] == b["ylim"]
    r = client.post("/api/explore", json={"path": str(data_dir / "sweep.lbd"), "spec": {"index": {"power": -4}},
                                          "width": 640, "height": 420, "dpr": 1})
    assert r.status_code == 400 and "outside the axis" in r.json()["detail"]


def test_a_cursor_in_fractional_css_pixels(client, data_dir):
    """F-1204: at 125 % the plot area is 203.2 CSS pixels high; the cursor answered 422."""
    o = open_view(client, data_dir / "curve.lbd")
    _, meta = render(client, o["session"], xlim=None, ylim=None)
    (x0, x1), (y0, y1) = meta["xlim"], meta["ylim"]
    r = client.post(f"/api/explore/{o['session']}/cursors",
                    json={"cursors": [{"x": (x0 + x1) / 2, "y": (y0 + y1) / 2}], "type": "cross",
                          "xlim": [x0, x1], "ylim": [y0, y1], "width": 401.6, "height": 203.2})
    assert r.status_code == 200 and r.json()["cursors"][0] is not None


def test_the_data_is_named_as_the_plot_names_it(client, data_dir):
    """F-1223: Open in Figure's dialog said "S21 (db)" where the plot says "|S21| (dB)"."""
    o = open_view(client, data_dir / "sub" / "sweep.lbd")
    assert o["data_labels"] == ["|S21| (dB)"]
    r = client.post(f"/api/explore/{o['session']}/spec", json={"spec": {"complex": "phase_deg"}})
    assert r.json()["data_labels"] == ["arg S21 (°)"]
    # a plot type's own complex mode (a matrix's Re and Im): the label as stored, never a refusal
    r = client.post(f"/api/explore/{o['session']}/spec", json={"spec": {"kind": "matrix", "complex": "re_im"}})
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["complex"] == "re_im" and r.json()["data_labels"] == ["S21"]
