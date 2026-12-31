"""Reading values in the Explore view (reading.py, /api/explore/{id}/cursors, find, histogram,
save-cut): every number comes from the stored data, never from the picture."""

import json

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd_viewer import reading
from lbd_viewer.explore import ExploreSession


def open_view(client, path, spec=None, width=640, height=420):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": width, "height": height, "dpr": 1})
    r.raise_for_status()
    return r.json()


def cursors(client, o, items, kind="cross", view=None, size=(500, 300), cuts=True):
    (x0, x1), (y0, y1) = view or o["full"]
    r = client.post(f"/api/explore/{o['session']}/cursors",
                    json={"cursors": items, "type": kind, "xlim": [x0, x1], "ylim": [y0, y1],
                          "width": size[0], "height": size[1], "cuts": cuts})
    r.raise_for_status()
    return r.json()


def item(c, role):
    return next(i for i in c["items"] if i["role"] == role)


@pytest.fixture()
def traces(data_dir):
    """Three traces of 101 points, at heights 0, 10, 20, with a spike and a dip on trace 1."""
    x = np.linspace(0, 1, 101)
    y = np.array([np.full(101, 0.0), np.full(101, 10.0), np.full(101, 20.0)])
    y[1, 30], y[1, 70] = 15.0, 4.0
    y[2, 50] = np.nan
    d = lbd.Dataset(title="traces")
    d.add_axis("power", np.array([-30.0, -20.0, -10.0]), unit="dBm")
    d.add_axis("t", x, unit="s", label="Time")
    d.add_value("v", y, axes=["power", "t"], unit="V")
    path = data_dir / "traces.lbd"
    d.save(path)
    return path


@pytest.fixture()
def small_map(data_dir):
    """A 5 x 4 map: value = column + 10 * row; x 1..5 Hz, y 100..400 A."""
    d = lbd.Dataset(title="map")
    d.add_axis("y", np.array([100.0, 200, 300, 400]), unit="A")
    d.add_axis("x", np.array([1.0, 2, 3, 4, 5]), unit="Hz")
    d.add_value("z", np.arange(5.0)[None, :] + 10 * np.arange(4.0)[:, None], axes=["y", "x"], unit="V")
    d.meta["T_mK"] = 12
    path = data_dir / "small_map.lbd"
    d.save(path)
    return path


SPEC = {"kind": "curve", "x": "t", "series": "power"}


def test_a_click_lands_on_the_nearest_stored_point(client, traces):
    o = open_view(client, traces, spec=SPEC)
    c = cursors(client, o, [{"x": 0.304, "y": 14.0}])["cursors"][0]
    # the nearest point on screen is the spike (trace 1, point 30); its stored values are read out
    assert c["trace"] == 1 and c["index"] == {"t": 30, "power": 1}
    assert c["x"] == pytest.approx(0.3) and item(c, "x")["value"] == pytest.approx(0.3) and item(c, "x")["unit"] == "s"
    assert item(c, "y")["value"] == 15.0 and item(c, "y")["unit"] == "V"
    assert item(c, "series")["value"] == -20.0 and not c["free"]


def test_a_cursor_stays_on_its_trace_and_steps_along_it(client, traces):
    o = open_view(client, traces, spec=SPEC)
    c = cursors(client, o, [{"x": 0.6, "y": 19.0, "trace": 0}])["cursors"][0]   # dragged near trace 2
    assert c["trace"] == 0 and item(c, "y")["value"] == 0.0
    c = cursors(client, o, [{"x": c["x"], "y": c["y"], "trace": 0, "step": [3, 0]}])["cursors"][0]
    assert c["index"]["t"] == 63
    c = cursors(client, o, [{"x": c["x"], "y": c["y"], "trace": 0, "step": [0, -1]}])["cursors"][0]
    assert c["trace"] == 1 and c["index"]["t"] == 63                  # the next trace, same x
    # a missing point is stepped over
    c = cursors(client, o, [{"x": 0.49, "y": 0, "trace": 2, "step": [1, 0]}])["cursors"][0]
    assert c["index"]["t"] == 51


def test_table_rows_say_which_step_they_are(client, traces):
    o = open_view(client, traces, spec=SPEC)
    rows = cursors(client, o, [{"x": 0.7, "y": 3.0}], kind="vertical")["cursors"][0]["table"]["rows"]
    assert [(r["series"]["value"], r["series"]["unit"]) for r in rows] == [(-30.0, "dBm"), (-20.0, "dBm"), (-10.0, "dBm")]
    rows = cursors(client, o, [{"x": 0.7, "y": 5.0}], kind="horizontal")["cursors"][0]
    assert "crossings" in rows and all(r["series"] for r in rows["crossings"]["rows"])


def test_the_cursors_own_trace_stays_in_a_cut_off_table(client, traces, monkeypatch):
    monkeypatch.setattr(reading, "TABLE_LIMIT", 2)
    o = open_view(client, traces, spec=SPEC)
    t = cursors(client, o, [{"x": 0.7, "y": 19.0}], kind="vertical")["cursors"][0]["table"]
    assert [r["trace"] for r in t["rows"]] == [0, 2] and t["more"] == 1


def test_two_cursors_have_a_cut_each(client, small_map):
    o = open_view(client, small_map)
    a = cursors(client, o, [{"x": 2.0, "y": 100.0}, {"x": 4.0, "y": 300.0}])
    assert a["cuts"]["row"]["z"] != a["cuts2"]["row"]["z"] and a["cuts"]["column"]["z"] != a["cuts2"]["column"]["z"]
    assert "cuts2" not in cursors(client, o, [{"x": 2.0, "y": 100.0}])


def test_two_cursors_step_together_and_stop_at_the_edge(client, small_map):
    o = open_view(client, small_map)
    at = [{"x": 2.0, "y": 100.0, "step": [1, 0]}, {"x": 4.0, "y": 100.0, "step": [1, 0]}]

    def move(items):
        (lo, hi), (bottom, top) = o["full"]
        r = client.post(f"/api/explore/{o['session']}/cursors", json={"cursors": items, "type": "cross", "xlim": [lo, hi], "ylim": [bottom, top],
                                                                      "width": 500, "height": 300, "cuts": False, "together": True})
        r.raise_for_status()
        return [c["x"] for c in r.json()["cursors"]]
    assert move(at) == [3.0, 5.0]
    assert move([{**c, "x": c["x"] + 1.0} for c in at]) == [3.0, 5.0]   # cursor 2 is at the edge: neither moves
    assert move([{**c, "step": [5, 0]} for c in at]) == [3.0, 5.0]      # as far as both can go


def test_a_free_cursor_keeps_its_position_and_reads_the_nearest_point(client, traces):
    o = open_view(client, traces, spec=SPEC)
    c = cursors(client, o, [{"x": 0.304, "y": 14.0, "free": True}])["cursors"][0]
    assert (c["x"], c["y"], c["free"]) == (0.304, 14.0, True) and item(c, "y")["value"] == 15.0


def test_a_vertical_cursor_lists_every_trace_at_its_x(client, traces):
    o = open_view(client, traces, spec=SPEC)
    c = cursors(client, o, [{"x": 0.7, "y": 3.0}], kind="vertical")["cursors"][0]
    rows = c["table"]["rows"]
    assert c["trace"] == 1 and [r["trace"] for r in rows] == [0, 1, 2]   # in the file's order
    assert [r["value"] for r in rows] == [0.0, 4.0, 20.0] and c["table"]["unit"] == "V"


def test_unchosen_traces_are_not_snapped_to(client, traces):
    o = open_view(client, traces, spec=SPEC)
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {"select": {"power": [0, 2]}}}).raise_for_status()
    c = cursors(client, o, [{"x": 0.5, "y": 10.0}])["cursors"][0]
    assert c["trace"] in (0, 2)


def test_a_map_cursor_reads_its_cell_and_the_cuts_through_it(client, small_map):
    o = open_view(client, small_map, spec={"kind": "heatmap", "x": "x", "y": "y"})
    a = cursors(client, o, [{"x": 3.2, "y": 290.0}, {"x": 5.4, "y": 90.0}])
    c, c2 = a["cursors"]
    assert c["index"] == {"x": 2, "y": 2} and (c["x"], c["y"]) == (3.0, 300.0)
    assert item(c, "z")["value"] == 22.0 and item(c, "z")["unit"] == "V" and item(c, "x")["unit"] == "Hz"
    assert c2["index"] == {"x": 4, "y": 0}                          # off the map: its nearest cell
    row, col = a["cuts"]["row"], a["cuts"]["column"]
    assert row["pos"] == [1, 2, 3, 4, 5] and row["z"] == [20, 21, 22, 23, 24] and row["range"] == [20, 24]
    assert col["pos"] == [100, 200, 300, 400] and col["z"] == [2, 12, 22, 32]
    v = cursors(client, o, [{"x": 3.2, "y": 290.0}], kind="vertical")
    assert "row" not in v["cuts"] and "column" in v["cuts"] and v["cursors"][0]["y"] == 290.0


def test_cuts_of_a_large_map_keep_the_extremes(client, data_dir):
    n = 4000
    z = np.zeros((3, n))
    z[1, 1234] = 9.0
    d = lbd.Dataset(title="wide")
    d.add_axis("y", np.arange(3.0))
    d.add_axis("x", np.arange(float(n)))
    d.add_value("z", z, axes=["y", "x"])
    d.save(data_dir / "wide.lbd")
    o = open_view(client, data_dir / "wide.lbd", spec={"kind": "heatmap", "x": "x", "y": "y"})
    row = cursors(client, o, [{"x": 10, "y": 1}], size=(400, 300))["cuts"]["row"]
    assert len(row["pos"]) <= 2 * 400 + 2 and max(row["z"]) == 9.0     # reduced per pixel, spike kept


def test_a_row_left_out_of_the_map_reads_empty(client, small_map):
    o = open_view(client, small_map, spec={"kind": "heatmap", "x": "x", "y": "y"})
    client.post(f"/api/explore/{o['session']}/render", json={"settings": {"select": {"y": [0, 1]}}}).raise_for_status()
    a = cursors(client, o, [{"x": 2, "y": 300}])
    assert item(a["cursors"][0], "z")["value"] is None and a["cuts"]["column"]["z"] == [1, 11, None, None]


def find(client, o, what, xlim=None, ylim=None, trace=None):
    (x0, x1), (y0, y1) = o["full"]
    r = client.post(f"/api/explore/{o['session']}/find",
                    json={"what": what, "xlim": xlim or [x0, x1], "ylim": ylim or [y0, y1], "trace": trace})
    return r


def test_max_min_and_peak_find_stored_points_in_a_range(client, traces):
    o = open_view(client, traces, spec=SPEC)
    assert find(client, o, "max").json() == {"x": 0.0, "y": 20.0, "trace": 2}
    assert find(client, o, "max", trace=1).json() == {"x": pytest.approx(0.3), "y": 15.0, "trace": 1}
    assert find(client, o, "min", trace=1).json() == {"x": pytest.approx(0.7), "y": 4.0, "trace": 1}
    # peak: farthest from the trace's median (10): the dip at 4 beats the spike at 15
    assert find(client, o, "peak", trace=1).json()["x"] == pytest.approx(0.7)
    assert find(client, o, "peak", trace=1, xlim=[0.1, 0.5]).json()["x"] == pytest.approx(0.3)   # between cursors
    r = find(client, o, "max", xlim=[2, 3])
    assert r.status_code == 400 and "no stored values" in r.json()["detail"]
    assert find(client, o, "highest").status_code == 400


def test_max_on_a_map_searches_the_rectangle(client, small_map):
    o = open_view(client, small_map, spec={"kind": "heatmap", "x": "x", "y": "y"})
    assert find(client, o, "max").json() == {"x": 5.0, "y": 400.0}
    assert find(client, o, "max", xlim=[1.5, 3.5], ylim=[150, 250]).json() == {"x": 3.0, "y": 200.0}


# Plan 28 item 10: where Max, Min and Peak search, by the cursors' shape. The page chooses the
# range (cursors.ts `findRange`): the view, between two cursors (a band or a rectangle), or on a map
# the cuts through cursor 1 (`at` [column, row], `cuts`), inside the view.

def find_along(client, o, what, at, cuts, xlim=None, ylim=None):
    (x0, x1), (y0, y1) = o["full"]
    return client.post(f"/api/explore/{o['session']}/find",
                       json={"what": what, "xlim": xlim or [x0, x1], "ylim": ylim or [y0, y1], "at": at, "cuts": cuts})


MAP = {"kind": "heatmap", "x": "x", "y": "y"}       # small_map: z = column + 10 * row


def test_find_on_a_map_without_cursors_searches_the_view(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    assert find(client, o, "min").json() == {"x": 1.0, "y": 100.0}
    assert find(client, o, "max", xlim=[1, 3], ylim=[100, 300]).json() == {"x": 3.0, "y": 300.0}   # zoomed in


def test_find_along_a_vertical_line_searches_its_column(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    assert find_along(client, o, "max", [1, 1], ["column"]).json() == {"x": 2.0, "y": 400.0}
    assert find_along(client, o, "min", [1, 1], ["column"]).json() == {"x": 2.0, "y": 100.0}
    assert find_along(client, o, "max", [1, 1], ["column"], ylim=[150, 350]).json() == {"x": 2.0, "y": 300.0}  # in view


def test_find_along_a_horizontal_line_searches_its_row(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    assert find_along(client, o, "max", [1, 1], ["row"]).json() == {"x": 5.0, "y": 200.0}
    assert find_along(client, o, "max", [1, 1], ["row"], xlim=[1, 3]).json() == {"x": 3.0, "y": 200.0}


def test_find_at_a_crosshair_searches_its_two_cuts_the_best_of_both(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    # row 1 goes up to 14, column 1 up to 31: the column's
    assert find_along(client, o, "max", [1, 1], ["row", "column"]).json() == {"x": 2.0, "y": 400.0}
    # at column 4, row 0: row 0 up to 4, column 4 up to 34
    assert find_along(client, o, "min", [4, 3], ["row", "column"]).json() == {"x": 5.0, "y": 100.0}


def test_peak_along_a_cut_is_from_that_cuts_median(client, data_dir):
    """The whole map's median is 0: its peak is a 10 of column 1. That column's own median is 10:
    its peak is the 3."""
    z = np.zeros((5, 4))
    z[:, 1] = [10, 10, 10, 10, 3]
    d = lbd.Dataset(title="peak")
    d.add_axis("y", np.arange(5.0))
    d.add_axis("x", np.arange(4.0))
    d.add_value("z", z, axes=["y", "x"])
    d.save(data_dir / "peak.lbd")
    o = open_view(client, data_dir / "peak.lbd", spec=MAP)
    assert find(client, o, "peak").json()["x"] == 1.0 and find(client, o, "peak").json()["y"] != 4.0
    assert find_along(client, o, "peak", [1, 0], ["column"]).json() == {"x": 1.0, "y": 4.0}


def test_find_between_two_cursors_on_a_map(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    full_y = o["full"][1]
    # two vertical lines at x 2 and 3: the band between them, every row in view
    assert find(client, o, "max", xlim=[2, 3], ylim=full_y).json() == {"x": 3.0, "y": 400.0}
    # two horizontal lines at y 200 and 300: every column in view
    assert find(client, o, "min", xlim=o["full"][0], ylim=[200, 300]).json() == {"x": 1.0, "y": 200.0}
    # two crosshairs: their rectangle
    assert find(client, o, "max", xlim=[2, 3], ylim=[100, 200]).json() == {"x": 3.0, "y": 200.0}


def test_find_on_curves_by_the_cursors(client, traces):
    o = open_view(client, traces, spec=SPEC)
    assert find(client, o, "max").json()["trace"] == 2                               # none: every trace
    assert find(client, o, "max", trace=1).json()["x"] == pytest.approx(0.3)         # one: its trace in view
    assert find(client, o, "max", trace=1, xlim=[0.5, 1]).json()["y"] == 10.0         # two: between, on its trace


def test_find_along_cuts_refuses_what_it_cant_search(client, small_map):
    o = open_view(client, small_map, spec=MAP)
    r = find_along(client, o, "max", None, ["row"])
    assert r.status_code == 400 and "needs the cell" in r.json()["detail"]
    r = find_along(client, o, "max", [1, 1], ["diagonal"])
    assert r.status_code == 400 and "unknown cut" in r.json()["detail"]
    r = find_along(client, o, "max", [9, 1], ["row"])
    assert r.status_code == 400 and "outside the map" in r.json()["detail"]
    r = find_along(client, o, "max", [1, 1], ["row"], xlim=[10, 20])                 # none of its row in view
    assert r.status_code == 400 and "in view along the cursor's cuts" in r.json()["detail"]


def test_the_histogram_counts_every_shown_cell(client, data_dir):
    z = np.random.default_rng(1).normal(0, 1, (200, 300))
    z[0, 0], z[5, 5] = 1000.0, np.nan                      # an outlier and an empty cell
    d = lbd.Dataset(title="noise")
    d.add_axis("y", np.arange(200.0))
    d.add_axis("x", np.arange(300.0))
    d.add_value("z", z, axes=["y", "x"])
    d.save(data_dir / "noise.lbd")
    o = open_view(client, data_dir / "noise.lbd", spec={"kind": "heatmap", "x": "x", "y": "y"})
    h = client.post(f"/api/explore/{o['session']}/histogram", json={}).json()
    assert sum(h["counts"]) == h["cells"] == 200 * 300 - 1 and len(h["edges"]) == len(h["counts"]) + 1
    assert h["highest"] == 1000.0 and -4 < h["auto"][0] < -2 and 2 < h["auto"][1] < 4   # outlier left out
    o2 = open_view(client, data_dir / "noise.lbd", spec={"kind": "curve", "x": "x", "series": "y"})
    assert client.post(f"/api/explore/{o2['session']}/histogram", json={}).status_code == 400
    # with view settings: only the chosen rows are counted
    h = client.post(f"/api/explore/{o['session']}/histogram", json={"settings": {"select": {"y": [0, 1]}}}).json()
    assert h["cells"] == 2 * 300 and h["highest"] == 1000.0


def test_a_row_is_saved_as_its_own_file(client, small_map):
    o = open_view(client, small_map, spec={"kind": "heatmap", "x": "x", "y": "y"})
    url = f"/api/explore/{o['session']}/save-cut"
    suggested = client.post(url, json={"which": "row", "index": {"x": 2, "y": 1}}).json()["path"]
    assert suggested.endswith("small_map – y = 200 A.lbd")
    r = client.post(url, json={"which": "row", "index": {"x": 2, "y": 1}, "path": suggested})
    assert r.status_code == 200, r.text
    d = lbd.load(suggested)
    assert list(d.axes) == ["x"] and d.values["z"].data.tolist() == [10, 11, 12, 13, 14] and d.values["z"].unit == "V"
    assert d.meta["cut_from"] == "small_map.lbd" and d.meta["cut_index"]["y"] == 1 and d.meta["cut_at"]["y"] == 200
    assert d.meta["source_meta"]["T_mK"] == 12
    assert d.parent_id == lbd.info(small_map).id and d.id not in (None, d.parent_id)   # a new measurement made from it
    r = client.post(url, json={"which": "row", "index": {"x": 2, "y": 1}, "path": suggested})
    assert r.status_code == 400 and "exists already" in r.json()["detail"]          # never overwritten
    assert client.post(url, json={"which": "row", "index": {"x": 2, "y": 1}}).json()["path"].endswith("(2).lbd")
    r = client.post(url, json={"which": "column", "index": {"x": 2, "y": 1}, "path": str(small_map.parent / "c.lbd")})
    assert lbd.load(r.json()["path"]).values["z"].data.tolist() == [2, 12, 22, 32]


@pytest.mark.parametrize("unit, at, name", [("mm", 0.125, "y = 0.125 mm"), ("m", 0.000125, "y = 125 µm"),
                                            ("dB", 0.5, "y = 0.5 dB"), ("GHz", 7.25, "y = 7.25 GHz"),
                                            ("V/cm", 2.5, "y = 2.5 V per cm")])
def test_a_cut_is_named_with_its_unit_prefixed_once(client, data_dir, unit, at, name):
    """F-312 (seen by the docs audit: a cut at 0.125 mm was named "… y = 125 mmm.lbd"): a unit
    that already has a prefix, or one that never gets one, is written as stored; units that take
    an automatic prefix get one, as the plots and read-outs write them."""
    d = lbd.Dataset(title="pos")
    d.add_axis("y", np.array([0.0, at]), unit=unit)
    d.add_axis("x", np.arange(3.0))
    d.add_value("z", np.arange(6.0).reshape(2, 3), axes=["y", "x"])
    d.save(data_dir / "pos.lbd")
    o = open_view(client, data_dir / "pos.lbd", spec={"kind": "heatmap", "x": "x", "y": "y"})
    r = client.post(f"/api/explore/{o['session']}/save-cut", json={"which": "row", "index": {"x": 0, "y": 1}})
    assert r.json()["path"].endswith(f"pos – {name}.lbd"), r.json()


def test_a_trace_of_complex_data_is_saved_as_stored(client, data_dir):
    s = np.exp(1j * np.linspace(0, 3, 50))[None, :] * np.array([[1.0], [2.0]])
    d = lbd.Dataset(title="vna")
    d.add_axis("power", np.array([-20.0, -10.0]), unit="dBm")
    d.add_axis("f", np.linspace(4e9, 5e9, 50), unit="Hz")
    d.add_value("S21", s, axes=["power", "f"])
    d.save(data_dir / "vna.lbd")
    o = open_view(client, data_dir / "vna.lbd", spec={"kind": "curve", "x": "f", "series": "power", "complex": "db"})
    c = cursors(client, o, [{"x": 4.5, "y": 6.0}])["cursors"][0]
    assert c["trace"] == 1 and item(c, "y")["unit"] == "dB" and item(c, "y")["value"] == pytest.approx(20 * np.log10(2))
    r = client.post(f"/api/explore/{o['session']}/save-cut",
                    json={"which": "trace", "index": c["index"], "trace": c["trace"], "path": str(data_dir / "t.lbd")})
    out = lbd.load(r.json()["path"])
    assert np.allclose(out.values["S21"].data, s[1]) and out.plot["complex"] == "db"


def test_clear_errors(client, traces):
    o = open_view(client, traces, spec=SPEC)
    url = f"/api/explore/{o['session']}/cursors"
    base = {"xlim": [0, 1], "ylim": [0, 20], "width": 100, "height": 100}
    for body, match in (({"cursors": [{"x": 0, "y": 0}], "type": "diagonal"}, "cursor type"),
                        ({"cursors": []}, "one or two"),
                        ({"cursors": [{"x": "a", "y": 0}]}, "position")):
        r = client.post(url, json={**base, **body})
        assert r.status_code == 400 and match in r.json()["detail"], r.json()
    r = client.post(f"/api/explore/{o['session']}/save-cut", json={"which": "row", "index": {}})
    assert r.status_code == 400 and "trace" in r.json()["detail"]


def test_a_closed_session_answers_closed_not_a_crash(client, traces):
    """A request still on its way when its session closes (e.g. the page moved on) gets 404, which
    the page answers by reopening; never a server error."""
    o = open_view(client, traces, spec=SPEC)
    client.app.state.lbd.explore.get(o["session"]).close()
    r = client.post(f"/api/explore/{o['session']}/render", json={})
    assert r.status_code == 404 and "reopens by itself" in r.json()["detail"]
    r = client.post(f"/api/explore/{o['session']}/cursors",
                    json={"cursors": [{"x": 0, "y": 0}], "xlim": [0, 1], "ylim": [0, 1], "width": 9, "height": 9})
    assert r.status_code == 404


def test_only_one_of_several_traces_is_highlighted(client, traces, data_dir):
    o = open_view(client, traces, spec=SPEC)
    client.post(f"/api/explore/{o['session']}/render", json={}).raise_for_status()
    c = cursors(client, o, [{"x": 0.5, "y": 10}])["cursors"][0]
    assert "line" in c
    # F-1216: the page marks it in its own colour (it was drawn near-black)
    dot = next(p for p in c.get("points") or [] if p["trace"] == c["trace"]) if c.get("points") else None
    assert c["line_color"].startswith("#") and (dot is None or dot["color"] == c["line_color"])
    d = lbd.Dataset(title="one")
    d.add_axis("t", np.linspace(0, 1, 50))
    d.add_value("v", np.sin(np.linspace(0, 3, 50)), axes="t")
    d.save(data_dir / "one.lbd")
    o = open_view(client, data_dir / "one.lbd")
    client.post(f"/api/explore/{o['session']}/render", json={}).raise_for_status()
    assert "line" not in cursors(client, o, [{"x": 0.5, "y": 0.5}])["cursors"][0]   # nothing to tell apart


# ---- every trace at a cursor line (plan 13) --------------------------------------------------------


@pytest.fixture()
def three(tmp_path):
    """Three traces of a sine, a Lorentzian dip and a straight line, on 0 … 10."""
    x = np.linspace(0.0, 10.0, 101)
    d = lbd.Dataset(title="Traces")
    d.add_axis("t", x, unit="s")
    d.add_axis("n", [0.0, 1.0, 2.0])
    z = np.stack([np.sin(x), 1 - 1 / (1 + (x - 5) ** 2), 0.1 * x])
    d.add_value("v", z, axes=["n", "t"], unit="V")
    p = tmp_path / "traces.lbd"
    d.save(p)
    return p, x, z


def curve_session(path):
    return ExploreSession(path, "v", {"kind": "curve", "values": ["v"], "x": "t", "series": "n"}, lp.load_style(), 600, 400, 1)


def read_at(s, kind, x, y, **kw):
    a = reading.cursors(s, [{"x": x, "y": y, "free": kw.pop("free", True)}], kind, {"xlim": list(s.full[0]), "ylim": list(s.full[1])}, (600, 400), **kw)
    return a["cursors"][0]


def test_a_vertical_cursor_reads_every_trace_between_its_points(three):
    path, x, z = three
    s = curve_session(path)
    c = read_at(s, "vertical", 2.55, 0.0)                               # between stored points
    rows = {r["trace"]: r for r in c["table"]["rows"]}
    assert rows[2]["value"] == pytest.approx(0.255)                     # the straight line: exact
    assert rows[0]["value"] == pytest.approx((np.sin(2.5) + np.sin(2.6)) / 2)
    assert len(c["points"]) == 3 and c["points"][0]["x"] == pytest.approx(2.55) and c["points"][0]["color"].startswith("#")
    stored = read_at(s, "vertical", 2.55, 0.0, at_line="stored")
    assert {r["trace"]: r for r in stored["table"]["rows"]}[2]["value"] == pytest.approx(0.25, abs=0.011)


def test_a_horizontal_cursor_gives_every_crossing(three):
    path, x, z = three
    s = curve_session(path)
    c = read_at(s, "horizontal", 5.0, 0.5, )
    rows = {r["trace"]: r for r in c["crossings"]["rows"]}
    # the straight line once, at x = 5; the dip twice, at 5 ± 1 (where 1/(1 + u²) = 1/2)
    assert rows[2]["x"] == pytest.approx([5.0])
    assert rows[1]["x"] == pytest.approx([4.0, 6.0], abs=1e-6)
    assert len(rows[0]["x"]) == 4                                       # the sine: up and down
    assert all(y == pytest.approx(0.5) for r in rows.values() for y in r["py"])
    assert len(c["points"]) == 7
    near = read_at(s, "horizontal", 5.0, 0.53, at_line="stored")
    r = {r["trace"]: r for r in near["crossings"]["rows"]}[2]
    assert r["x"] == pytest.approx([5.3]) and r["py"] == pytest.approx([0.53])


def test_no_crossing_and_gaps(tmp_path):
    d = lbd.Dataset()
    d.add_axis("t", np.arange(6.0))
    d.add_value("v", [0.0, 1.0, np.nan, 3.0, 4.0, 5.0], axes="t")
    d.save(tmp_path / "g.lbd")
    s = ExploreSession(tmp_path / "g.lbd", "v", {"kind": "curve", "values": ["v"], "x": "t"}, lp.load_style(), 600, 400, 1)
    assert read_at(s, "horizontal", 1.0, 2.0)["crossings"]["rows"][0]["x"] == []     # over the gap: no crossing
    assert read_at(s, "horizontal", 1.0, 100.0)["crossings"]["rows"][0]["x"] == []
    assert read_at(s, "horizontal", 1.0, 0.5)["crossings"]["rows"][0]["x"] == pytest.approx([0.5])
    assert read_at(s, "vertical", 1.5, 0.0)["table"]["rows"][0]["value"] is None     # next to the gap


def test_traces_with_their_own_x_are_read_at_the_cursors_x(tmp_path):
    """Both ways on a sweep where each trace has its own x (the case the choice is for)."""
    d = lbd.Dataset()
    d.add_axis("n", [0.0, 1.0])
    d.add_axis("i", np.arange(3.0))
    d.add_value("xs", [[0.0, 1.0, 2.0], [0.5, 1.5, 2.5]], axes=["n", "i"])
    d.add_value("ys", [[0.0, 10.0, 20.0], [5.0, 15.0, 25.0]], axes=["n", "i"])
    d.save(tmp_path / "own.lbd")
    s = ExploreSession(tmp_path / "own.lbd", "v", {"kind": "curve", "values": ["ys"], "x": "xs", "series": "n"}, lp.load_style(), 600, 400, 1)
    at = {r["trace"]: r for r in read_at(s, "vertical", 1.0, 10.0, free=False)["table"]["rows"]}
    assert at[1]["value"] == pytest.approx(10.0) and at[1]["x"] == pytest.approx(1.0)  # between 0.5 and 1.5
    near = {r["trace"]: r for r in read_at(s, "vertical", 1.0, 10.0, free=False, at_line="stored")["table"]["rows"]}
    assert near[1]["value"] in (5.0, 15.0) and near[1]["x"] in (0.5, 1.5)


def test_many_traces_stop_the_markers(three):
    path, x, z = three
    s = curve_session(path)
    c = read_at(s, "horizontal", 5.0, 0.5, limit=2)
    assert "crossings" not in c and "points" not in c and "Settings → Explore" in c["line_note"]
    c = read_at(s, "vertical", 5.0, 0.5, limit=2)
    assert "points" not in c and len(c["table"]["rows"]) == 3 and c["table"]["mode"] == "stored"
    c = read_at(s, "vertical", 5.0, 0.5, every=False)
    assert "table" not in c and "points" not in c


def test_the_limit_is_a_setting(client):
    assert client.get("/api/state").json()["explore"]["line_traces"] == 20
    assert client.put("/api/settings", json={"explore": {"line_traces": 5}}).json()["explore"]["line_traces"] == 5
    r = client.put("/api/settings", json={"explore": {"line_traces": -1}})
    assert r.status_code == 400 and "whole number" in r.text


def test_a_trace_without_a_slider_is_named_after_its_value(client, data_dir):
    """F-1306: Save trace on a curve with nothing fixed proposed "curve – .lbd" (title "curve – ")."""
    o = open_view(client, data_dir / "curve.lbd", spec={"kind": "curve", "values": ["a"]})
    url = f"/api/explore/{o['session']}/save-cut"
    suggested = client.post(url, json={"which": "trace", "index": {}, "trace": 0}).json()["path"]
    assert suggested.endswith("curve – a.lbd"), suggested
    r = client.post(url, json={"which": "trace", "index": {}, "trace": 0, "path": suggested})
    assert r.status_code == 200, r.text
    assert lbd.load(suggested).title == "curve – a"


def test_contrast_auto_leaves_out_exactly_half_a_percent(client, data_dir):
    """F-1504: with exactly 0.5 % outliers, Auto started at the last outlier's fine bin (−23.5 for
    a cloud from −3.7): leaving out 0.5 % by count starts at the 51st of 10 000 cells."""
    rng = np.random.default_rng(3)
    z = rng.normal(size=10_000)
    z = np.clip(z, -3.5, 3.5)
    z[:50] = np.linspace(-30, -6, 50)                            # exactly 50 cells far below
    d = lbd.Dataset()
    d.add_axis("y", np.arange(100.0))
    d.add_axis("x", np.arange(100.0))
    d.add_value("z", z.reshape(100, 100), axes=["y", "x"])
    d.save(data_dir / "outliers.lbd")
    o = open_view(client, data_dir / "outliers.lbd", spec={"kind": "heatmap", "x": "x", "y": "y"})
    h = client.post(f"/api/explore/{o['session']}/histogram", json={"settings": {}}).json()
    ordered = np.sort(z)
    assert h["auto"][0] == pytest.approx(ordered[50], abs=0.01)   # the 51st cell: the outliers left out
    assert h["auto"][1] == pytest.approx(ordered[-51], abs=0.01)
    assert h["lowest"] == pytest.approx(-30)


def test_save_cut_on_a_scatter_is_refused_plainly(client, data_dir):
    """F-1307: a 500 ("'ScatterModel' object has no attribute 'lines'") on a scatter."""
    o = open_view(client, data_dir / "curve.lbd", spec={"kind": "scatter", "values": ["a", "b"]})
    r = client.post(f"/api/explore/{o['session']}/save-cut", json={"which": "trace", "index": {}, "trace": 0})
    assert r.status_code == 400, r.text
    assert "curves and maps" in r.json()["detail"]


# ---- plan 43: values along another axis of the same unit, with series axes of their own ----------


@pytest.fixture()
def models(data_dir):
    """3 named models along 21 widths (heights 0, 10, 20), 2 cases solved at 5 widths (heights 30, 40)."""
    d = lbd.Dataset(title="models")
    d.add_axis("W", np.linspace(0, 1e-4, 21), unit="m", label="Strip width")
    d.add_axis("W_hfss", np.linspace(0, 1e-4, 5), unit="m", label="Strip width (HFSS points)")
    d.add_axis("model", np.arange(3), elements=["a", "b", "c"], label="Model")
    d.add_axis("case", np.arange(2), elements=["PEC", "Nb"], label="HFSS case")
    d.add_value("Z0", np.outer([0.0, 10.0, 20.0], np.ones(21)), axes=["model", "W"], unit="Ohm")
    d.add_value("Z0_hfss", np.outer([30.0, 40.0], np.ones(5)), axes=["case", "W_hfss"], unit="Ohm", label="Z0 (HFSS)")
    path = data_dir / "models.lbd"
    d.save(path)
    return path


BOTH = {"kind": "curve", "values": ["Z0", "Z0_hfss"], "x": "W", "series": "model"}


def test_a_cursor_on_a_value_along_its_own_axis_reads_that_axis_and_its_own_series(client, models):
    o = open_view(client, models, spec=BOTH)
    c = cursors(client, o, [{"x": 0.5e-4, "y": 40.0}])["cursors"][0]
    assert c["index"] == {"W_hfss": 2, "case": 1}          # the HFSS case Nb, its third width
    assert item(c, "x")["name"] == "W_hfss" and item(c, "x")["value"] == pytest.approx(0.5e-4)
    assert item(c, "series")["text"] == "Nb" and item(c, "y")["value"] == 40.0
    c = cursors(client, o, [{"x": 0.5e-4, "y": 10.0}])["cursors"][0]
    assert c["index"] == {"W": 10, "model": 1} and item(c, "series")["text"] == "b"


def test_curves_are_chosen_along_each_values_series_axis(client, models):
    o = open_view(client, models, spec=BOTH)
    client.post(f"/api/explore/{o['session']}/render",
                json={"settings": {"select": {"model": [0], "case": [0]}}}).raise_for_status()
    c = cursors(client, o, [{"x": 0.5e-4, "y": 38.0}])["cursors"][0]
    assert c["index"].get("case") == 0                     # Nb left out: the nearest shown curve is PEC's
    bad = client.post(f"/api/explore/{o['session']}/render", json={"settings": {"select": {"W": [0]}}})
    assert bad.status_code == 400 and "'model' or 'case'" in bad.json()["detail"]


def test_operations_say_why_they_cant_be_used_on_curves_of_other_lengths(client, models):
    o = open_view(client, models, spec=BOTH)
    r = client.post(f"/api/explore/{o['session']}/render", json={"settings": {}})
    r.raise_for_status()
    assert "different lengths" in json.loads(r.headers["X-LBD-Frame"])["ops"]["names_note"]


# ---- plan 45: what is ticked is what is drawn and named ----------------------------------------------


def shown_names(s):
    legend = s.ax.get_legend()
    return [t.get_text() for t in legend.get_texts()] if legend else []


def test_the_legend_names_only_the_curves_ticked(models):
    s = ExploreSession(models, "s", BOTH, lp.Style(), 700, 500, 1.0)
    assert len(shown_names(s)) == 5
    s.apply({"select": {"model": [1], "case": [0]}})
    assert shown_names(s) == ["Z0, Model = b", "Z0 (HFSS), HFSS case = PEC"]
    s.apply({})
    assert len(shown_names(s)) == 5


def test_a_legend_of_many_names_never_covers_the_plot(data_dir):
    d = lbd.Dataset(title="many")
    d.add_axis("model", np.arange(20), elements=[f"model {k}" for k in range(20)], label="Model")
    d.add_axis("t", np.arange(5.0), unit="s")
    d.add_value("v", np.ones((20, 5)), axes=["model", "t"])
    d.save(data_dir / "many.lbd")
    s = ExploreSession(data_dir / "many.lbd", "s", {"kind": "curve", "x": "t", "series": "model"}, lp.Style(), 700, 500, 1.0)
    assert shown_names(s) == []
    s.apply({"select": {"model": [0, 1, 2]}})                   # few ticked: named again
    assert shown_names(s) == ["Model = model 0", "Model = model 1", "Model = model 2"]


def test_no_curve_ticked_says_so(models):
    s = ExploreSession(models, "s", BOTH, lp.Style(), 700, 500, 1.0)
    s.apply({"select": {"model": [], "case": []}})
    assert s.hidden()[1] == "No curve is ticked."
    s.apply({"select": {"model": []}})                         # the other value's curves are still there
    assert s.hidden()[1] is None


def test_two_units_have_two_axes_with_several_curves_each(data_dir):
    """With One curve per, the second unit lost its right-hand axis: 1e-10 F/m lay flat on 0 beside 30 Ohm."""
    d = lbd.Dataset(title="units")
    d.add_axis("W", np.linspace(0, 1, 11), unit="m", label="Width")
    d.add_axis("model", np.arange(3), elements=["a", "b", "c"], label="Model")
    d.add_value("Z0", np.outer([10.0, 20.0, 30.0], np.linspace(1, 2, 11)), axes=["model", "W"], unit="Ohm")
    d.add_value("C", 1e-10 * np.outer([1.0, 2.0, 3.0], np.linspace(1, 2, 11)), axes=["model", "W"], unit="F/m", label="Capacitance")
    d.save(data_dir / "units.lbd")
    s = ExploreSession(data_dir / "units.lbd", "s", {"kind": "curve", "values": ["Z0", "C"], "x": "W", "series": "model"}, lp.Style(), 700, 500, 1.0)
    apart = s.model.units_apart
    assert apart["right"] == [3, 4, 5] and apart["label"].startswith("Capacitance (")
    drawn = np.concatenate([s.model.lines[k][0] for k in apart["right"]])
    assert np.ptp(drawn) > 0.9 * np.ptp(np.concatenate([s.model.lines[k][0] for k in range(3)]))   # as tall as the left's
    s.apply({"select": {"model": [2]}})
    assert shown_names(s) == ["Z0, Model = c", "Capacitance, Model = c"]


def test_long_names_on_an_explore_axis_have_room(data_dir):
    d = lbd.Dataset(title="names")
    names = [f"A model with a long name {k}" for k in range(8)]
    d.add_axis("model", np.arange(8), elements=names, label="Model")
    d.add_axis("t", np.arange(5.0), unit="s")
    d.add_value("v", np.ones((5, 8)) * np.arange(8), axes=["t", "model"])
    d.save(data_dir / "names.lbd")
    for x, y in (("model", "t"), ("t", "model")):
        s = ExploreSession(data_dir / "names.lbd", "s", {"kind": "heatmap", "x": x, "y": y}, lp.Style(), 700, 500, 1.0)
        axis = s.ax.xaxis if x == "model" else s.ax.yaxis
        s.fig.canvas.draw()
        boxes = [t.get_window_extent() for t in axis.get_majorticklabels() if t.get_text()]
        assert boxes and all(b.x0 >= -1 and b.y0 >= -1 for b in boxes)      # none cut off at the picture's edge
        limits = s.ax.get_xlim(), s.ax.get_ylim()
        s.resize(500, 400, 1.0)
        assert (s.ax.get_xlim(), s.ax.get_ylim()) == limits


# ---- code review 2026-12: what a cut keeps, gaps, and settings that can't be shown -------------------


@pytest.fixture()
def states(data_dir):
    d = lbd.Dataset(title="states")
    d.add_axis("model", [0, 1], elements=['one?', 'two "b"'], label="Model")
    d.add_axis("t", np.arange(200.0), unit="s", label="Time")
    v = np.tile(np.arange(200.0), (2, 1))
    v[:, 50:150] = np.nan
    d.add_value("v", v, axes=["model", "t"])
    d.add_value("state", (np.arange(400) % 2).reshape(2, 200), axes=["model", "t"], categories=["ground", "excited"])
    path = data_dir / "states.lbd"
    d.save(path)
    return path


def test_a_cut_keeps_names_and_categories(states, tmp_path):
    s = ExploreSession(states, "s", {"kind": "heatmap", "values": ["state"], "x": "t", "y": "model"}, lp.Style(), 700, 500, 1.0)
    index = {"model": 1, "t": 3}
    suggested = reading.suggest_cut_path(s, "row", index)
    assert "two" in suggested.name and not set('?*|<>"') & set(suggested.name)
    row = lbd.load(reading.save_cut(s, "row", index, states.with_name("row.lbd")))
    assert row.values["state"].categories == ["ground", "excited"] and 'two "b"' in row.title
    column = lbd.load(reading.save_cut(s, "column", index, states.with_name("column.lbd")))
    assert list(column.axes["model"].elements) == ['one?', 'two "b"']


def test_a_click_in_a_gap_takes_the_nearest_point(states):
    s = ExploreSession(states, "s", {"kind": "curve", "values": ["v"], "x": "t", "series": "model"}, lp.Style(), 700, 500, 1.0)
    s.apply({})
    geo = ((0.0, 199.0), (0.0, 199.0), 600, 400, ("linear", "linear"))
    k, i = reading._nearest_point(s, 60.0, 49.0, [0, 1], geo)
    assert k is not None and i == 49


def test_settings_that_cant_be_shown_leave_the_plot_as_it_was(states, monkeypatch):
    from lbd_viewer import explore

    s = ExploreSession(states, "s", {"kind": "curve", "values": ["v"], "x": "t", "series": "model"}, lp.Style(), 700, 500, 1.0)
    spec, model = s.spec, s.model

    def fails(*args, **kw):
        raise explore.ExploreError("too large")
    monkeypatch.setattr(explore.rnd, "prepare_map", fails)
    with pytest.raises(explore.ExploreError):
        s.set_spec({"kind": "heatmap", "values": ["state"], "x": "t", "y": "model"})
    assert s.spec is spec and s.model is model and s.base_kind == "curve" and s.asked["kind"] == "curve"


def test_rows_already_complete_end_the_look_for_gaps(states):
    from types import SimpleNamespace

    s = ExploreSession(states, "s", {"kind": "curve", "values": ["v"], "x": "t", "series": "model"}, lp.Style(), 700, 500, 1.0)
    s._filled_to = 2
    gap = np.array([[1.0], [1.0], [np.nan], [1.0]])
    values = {n: SimpleNamespace(data=gap) for n in ("a", "b", "c")}
    assert s._first_unfilled(values, 4) == 2


def test_a_summary_of_curves_keeps_every_digit(tmp_path):
    import h5py

    from lbd_viewer import summaries

    n = 40_000
    y = 6e9 + np.sin(np.arange(n) / 500.0)[None, :]                       # 1 Hz on 6 GHz: nothing in float32
    curves = summaries.BigCurves.__new__(summaries.BigCurves)
    curves.traces, curves.points = 1, n
    curves.read = lambda rows, points, building=False: y[rows, points]
    with h5py.File(tmp_path / "s.h5", "w") as f:
        curves.build(f, 10_000_000, lambda done: None)
        assert f["C0/hi"][0, :5] == pytest.approx(np.maximum(y[0, 0:10:2], y[0, 1:10:2]), abs=1e-6)
