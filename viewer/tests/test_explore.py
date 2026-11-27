"""The Explore view's server side (explore.py, /api/explore): pictures of a view, their mapping to
the data, and points read back from the full data."""

import json
import sys
import time

import numpy as np
import pytest

import lbd
from lbd_viewer.explore import ExploreSession, Sessions


def open_view(client, path, spec=None, width=640, height=420):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": width, "height": height, "dpr": 1})
    r.raise_for_status()
    return r.json()


def render(client, sid, **view):
    r = client.post(f"/api/explore/{sid}/render", json={"format": "raw", **view})
    r.raise_for_status()
    meta = json.loads(r.headers["X-LBD-Frame"])
    pixels = np.frombuffer(r.content, dtype=np.uint8).reshape(meta["height"], meta["width"], 4)
    return meta, pixels


def to_px(meta, x, y):
    """Data (plot units, linear axes) to picture pixels, as the browser does."""
    left, top, w, h = meta["plot"]
    (x0, x1), (y0, y1) = meta["xlim"], meta["ylim"]
    return left + (x - x0) / (x1 - x0) * w, top + h - (y - y0) / (y1 - y0) * h


@pytest.fixture()
def big_map(data_dir):
    """A 1001 x 1001 map with one hot cell, far more cells than the picture has pixels."""
    n = 1001
    z = np.random.default_rng(0).uniform(-0.5, 0.5, (n, n))
    z[700, 300] = 10
    d = lbd.Dataset(title="big map")
    d.add_axis("y", np.linspace(-1, 1, n))
    d.add_axis("x", np.linspace(0, 1, n))
    d.add_value("z", z, axes=["y", "x"])
    path = data_dir / "big_map.lbd"
    d.save(path)
    return path


def test_a_picture_comes_with_its_mapping(client, data_dir):
    o = open_view(client, data_dir / "curve.lbd")
    assert o["kind"] == "curve" and o["spec"]["values"] == ["a"]       # the same default as the figure
    meta, pixels = render(client, o["session"])
    assert pixels.shape == (meta["height"], meta["width"], 4)
    assert meta["xlim"] == o["full"][0] and meta["note"] == "every point shown"
    left, top, w, h = meta["plot"]
    assert 0 < left and 0 <= top and left + w <= meta["width"] and top + h <= meta["height"]
    assert set(meta["ms"]) == {"wait", "reduce", "draw", "encode", "total"}


def test_a_known_point_is_drawn_where_the_mapping_says(client, data_dir):
    """The mapping is what the browser uses to place markers: it must match the picture."""
    d = lbd.Dataset(title="one dot")
    d.add_axis("x", np.arange(5.0))
    d.add_value("y", np.array([0.0, 0, 1, 0, 0]), axes="x")
    d.save(data_dir / "dot.lbd")
    o = open_view(client, data_dir / "dot.lbd")
    meta, pixels = render(client, o["session"])
    px, py = to_px(meta, 2.0, 1.0)                  # the peak of the line
    patch = pixels[int(py) - 2:int(py) + 3, int(px) - 2:int(px) + 3, :3].astype(int)
    assert patch.sum(axis=2).min() < 300            # a dark line pixel right there
    far = pixels[int(to_px(meta, 2.0, 0.5)[1]), int(to_px(meta, 0.5, 0)[0]), :3].astype(int)
    assert far.sum() > 600                          # and background away from it


def test_picking_returns_the_stored_value_not_the_picture(client, data_dir):
    o = open_view(client, data_dir / "curve.lbd")
    meta, _ = render(client, o["session"])
    d = lbd.load(data_dir / "curve.lbd")
    t, a = d.axes["t"].data, d.values["a"].data
    # the 'a' curve at point 17, in plot units (t is shown in µs, so through the session's factor)
    sess = client.app.state.lbd.explore.get(o["session"])
    px, py = sess._to_px(np.array([t[17] * sess.model.xf]), np.array([a[17] * sess.model.yf]))
    p = client.post(f"/api/explore/{o['session']}/pick", json={"x": float(px[0]), "y": float(py[0])}).json()["pick"]
    assert p["kind"] == "point" and p["value_name"] == "a" and p["index"] == {"t": 17}
    assert p["x"]["value"] == t[17] and p["x"]["unit"] == "s"
    assert p["y"] == pytest.approx(a[17], rel=1e-12, abs=1e-15)
    nothing = client.post(f"/api/explore/{o['session']}/pick", json={"x": 1, "y": 1}).json()["pick"]
    assert nothing is None                          # far from every point


def test_a_hot_cell_shows_at_the_full_view_with_max(client, big_map):
    o = open_view(client, big_map)
    meta, pixels = render(client, o["session"], stat="max")
    assert meta["reduced"] and meta["note"].startswith("highest of")
    yellow = (pixels[..., 0] > 200) & (pixels[..., 1] > 200) & (pixels[..., 2] < 100)   # viridis' top
    ys, xs = np.nonzero(yellow)
    left, top, w, h = meta["plot"]
    inside = (xs >= left) & (xs < left + w) & (ys >= top) & (ys < top + h)
    assert inside.any()                             # the cell is in the picture ...
    px, py = to_px(meta, 300 / 1000, -1 + 2 * 700 / 1000)
    assert np.min(np.hypot(xs[inside] - px, ys[inside] - py)) < 3      # ... where it is
    mean_meta, mean_pixels = render(client, o["session"], stat="mean")
    assert mean_meta["note"].startswith("average of")


def test_picking_a_cell_reads_the_full_map(client, big_map):
    o = open_view(client, big_map)
    render(client, o["session"], xlim=[0.29, 0.31], ylim=[0.39, 0.41])
    sess = client.app.state.lbd.explore.get(o["session"])
    px, py = sess._to_px(np.array([0.3]), np.array([0.4]))
    p = client.post(f"/api/explore/{o['session']}/pick", json={"x": float(px[0]), "y": float(py[0])}).json()["pick"]
    assert p["kind"] == "cell" and p["index"] == {"x": 300, "y": 700} and p["value"] == 10


def test_zoomed_in_nothing_is_reduced(client, big_map):
    o = open_view(client, big_map)
    meta, _ = render(client, o["session"], xlim=[0.29, 0.31], ylim=[0.39, 0.41])
    assert not meta["reduced"] and meta["note"] == "every cell shown"
    assert meta["xlim"] == [0.29, 0.31]


def test_clear_errors(client, data_dir):
    r = client.post("/api/explore/nope/render", json={})
    assert r.status_code == 404 and "reopens by itself" in r.json()["detail"]
    r = client.post("/api/explore", json={"path": str(data_dir / "missing.lbd"), "width": 400, "height": 300})
    assert r.status_code == 404
    o = open_view(client, data_dir / "curve.lbd")
    r = client.post(f"/api/explore/{o['session']}/render", json={"xlim": [2, 1]})
    assert r.status_code == 400 and "lowest first" in r.json()["detail"]
    r = client.post(f"/api/explore/{o['session']}/render", json={"stat": "median"})
    assert r.status_code == 400 and "max, min, mean" in r.json()["detail"]
    r = client.post("/api/explore", json={"path": str(data_dir / "curve.lbd"), "width": 10, "height": 10})
    assert r.status_code == 400 and "too small" in r.json()["detail"]


def test_closed_sessions_are_gone(client, data_dir):
    o = open_view(client, data_dir / "curve.lbd")
    client.delete(f"/api/explore/{o['session']}").raise_for_status()
    assert client.post(f"/api/explore/{o['session']}/render", json={}).status_code == 404


def test_sessions_are_limited_and_expire(data_dir):
    import lbd.plot as lp

    style = lp.load_style()
    sessions = Sessions(limit=2, idle=60)
    made = [ExploreSession(data_dir / "curve.lbd", "v", {}, style, 300, 200, 1) for _ in range(3)]
    for s in made:
        sessions.add(s)
    assert len(sessions) == 2
    with pytest.raises(KeyError):
        sessions.get(made[0].id)                    # the least recently used one was closed
    made[1].last_used = time.monotonic() - 120
    with pytest.raises(KeyError):
        sessions.get(made[1].id)                    # unused for longer than `idle`


def test_a_full_view_of_a_large_map_is_quick(client, big_map):
    """A loose limit (machines differ); the real targets are checked by hand at the gate."""
    o = open_view(client, big_map, width=900, height=600)
    t = time.perf_counter()
    meta, _ = render(client, o["session"])
    took = time.perf_counter() - t
    print(f"full view of a 1001x1001 map: {took * 1000:.0f} ms, {meta['ms']}")
    assert took < 2.0


def test_a_resized_panel_is_drawn_at_its_new_size_without_reopening(client, big_map):
    o = open_view(client, big_map, width=640, height=420)
    meta, _ = render(client, o["session"])
    assert (meta["width"], meta["height"]) == (640, 420)
    meta, pixels = render(client, o["session"], width=500, height=380, dpr=1)
    assert (meta["width"], meta["height"]) == (500, 380) and pixels.shape[:2] == (380, 500)
    assert meta["plot"][2] < 500 and meta["note"].startswith("highest of")


def test_a_value_as_x_gives_each_trace_its_own_x(client, data_dir):
    """P6: a sweep whose frequency span changes per power, explored with the frequency as x."""
    p = np.array([-40.0, 0.0])
    f = 7e9 + np.outer([1.0, 3.0], np.arange(11.0) - 5) * 1e6
    d = lbd.Dataset(title="varying span")
    d.add_axis("power", p, unit="dBm")
    d.add_axis("point", np.arange(11.0))
    d.add_value("freq", f, axes=["power", "point"], unit="Hz")
    d.add_value("S21", np.arange(22.0).reshape(2, 11), axes=["power", "point"])
    d.save(data_dir / "span.lbd")
    o = open_view(client, data_dir / "span.lbd", spec={"kind": "curve", "values": ["S21"], "x": "freq"})
    meta, _ = render(client, o["session"])
    assert meta["note"] == "every point shown"
    sess = client.app.state.lbd.explore.get(o["session"])
    # point 8 of the second trace: at its own frequency, 7 GHz + 3 * 3 MHz
    px, py = sess._to_px(np.array([f[1, 8] * sess.model.xf]), np.array([19.0 * sess.model.yf]))
    p = client.post(f"/api/explore/{o['session']}/pick", json={"x": float(px[0]), "y": float(py[0])}).json()["pick"]
    assert p["trace"] == 1 and p["index"] == {"point": 8, "power": 1} and p["y"] == 19
    assert p["x"]["axis"] == "freq" and p["x"]["value"] == pytest.approx(f[1, 8]) and p["x"]["unit"] == "Hz"


def test_other_plot_settings_reuse_the_session(client, data_dir):
    o = open_view(client, data_dir / "sub" / "sweep.lbd")
    assert o["kind"] == "heatmap" and o["spec"]["complex"] == "db"
    r = client.post(f"/api/explore/{o['session']}/spec",
                    json={"spec": {"kind": "curve", "x": "freq", "series": "power", "complex": "phase_unwrap"}})
    r.raise_for_status()
    assert r.json()["kind"] == "curve" and r.json()["session"] == o["session"]
    meta, _ = render(client, o["session"])
    assert meta["note"] == "every point shown"


def test_chosen_traces_are_the_only_ones_drawn_and_picked(client, data_dir):
    d = lbd.Dataset(title="three traces")
    d.add_axis("power", [-40.0, -20.0, 0.0])
    d.add_axis("t", np.arange(20.0))
    d.add_value("v", np.array([np.zeros(20), np.ones(20) * 5, np.ones(20) * 10]), axes=["power", "t"])
    d.save(data_dir / "three.lbd")
    o = open_view(client, data_dir / "three.lbd", spec={"kind": "curve", "x": "t", "series": "power"})
    meta, _ = render(client, o["session"], settings={"select": {"power": [0, 2, 7]}})
    assert meta["notes"] == ["1 chosen positions of 'power' no longer exist; left out"]
    sess = client.app.state.lbd.explore.get(o["session"])
    assert [line.get_visible() for line in sess.lines] == [True, False, True]
    px, py = sess._to_px(np.array([10.0]), np.array([5.0]))         # on the left-out trace
    p = client.post(f"/api/explore/{o['session']}/pick", json={"x": float(px[0]), "y": float(py[0])}).json()["pick"]
    assert p is None
    r = client.post(f"/api/explore/{o['session']}/render", json={"settings": {"select": {"t": [1]}}})
    assert r.status_code == 400 and "series axis ('power')" in r.json()["detail"]


def test_a_map_from_chosen_rows_keeps_the_others_empty(client, big_map):
    o = open_view(client, big_map)
    meta, pixels = render(client, o["session"], settings={"select": {"y": list(range(0, 500))}})
    sess = client.app.state.lbd.explore.get(o["session"])
    img = np.asarray(sess.image.get_array(), dtype=float)
    h = img.shape[0]
    assert np.isnan(img[int(h * 0.75):]).all()                     # the upper half: rows left out
    assert np.isfinite(img[: int(h * 0.45)]).all()
    assert meta["note"].startswith("highest of")


def test_colour_map_scales_and_limits(client, big_map):
    o = open_view(client, big_map)
    render(client, o["session"], settings={"cmap": "magma", "invert": True, "clim": [-1, 2]})
    sess = client.app.state.lbd.explore.get(o["session"])
    assert sess.image.get_cmap().name == "magma_r"
    assert (sess.image.norm.vmin, sess.image.norm.vmax) == (-1, 2)
    meta, _ = render(client, o["session"], settings={"xscale": "log"})
    assert meta["xscale"] == "log" and sess.full[0][0] > 0           # the positive part of x
    for bad, match in (({"cmap": "nope"}, "unknown colour map"), ({"clim": [3, 1]}, "lower than"),
                       ({"cscale": "log", "clim": [-1, 2]}, "above 0"), ({"xscale": "ln"}, "'linear' or 'log'")):
        r = client.post(f"/api/explore/{o['session']}/render", json={"settings": bad})
        assert r.status_code == 400 and match in r.json()["detail"], (bad, r.json())


def test_log_x_over_less_than_a_decade_has_plain_ticks(client, data_dir):
    """Plan 28 item 16, in Explore: Log x over 6.99–7.01 GHz gives plain numbers, no "× 10⁰"."""
    d = lbd.Dataset(title="narrow")
    d.add_axis("p", np.linspace(-30, 0, 5), unit="dBm")
    d.add_axis("freq", np.linspace(6.99e9, 7.01e9, 41), unit="Hz", label="Frequency")
    d.add_value("S", np.random.default_rng(1).random((5, 41)), axes=["p", "freq"])
    d.save(data_dir / "narrow.lbd")
    o = open_view(client, data_dir / "narrow.lbd", spec={"kind": "heatmap", "values": ["S"], "x": "freq", "y": "p"})
    render(client, o["session"], settings={"xscale": "log"})
    sess = client.app.state.lbd.explore.get(o["session"])
    lo, hi = sorted(sess.ax.get_xlim())
    labels = [t.label1.get_text() for t in sess.ax.xaxis.get_major_ticks() if lo <= t.get_loc() <= hi]
    minor = [t.label1.get_text() for t in sess.ax.xaxis.get_minor_ticks() if t.label1.get_text()]
    assert len(labels) >= 2 and not any("^" in s or "times" in s for s in labels) and minor == []


def test_many_curves_are_one_picture_with_one_axis(client, data_dir):
    """Above 30 curves on screen they are drawn as one picture (fast); there is no colour bar for
    the traces in Explore, so the plot has a single vertical axis."""
    d = lbd.Dataset(title="many")
    d.add_axis("k", np.arange(60.0))
    d.add_axis("t", np.arange(200.0))
    d.add_value("v", np.add.outer(np.arange(60.0), np.sin(np.arange(200.0) / 10)), axes=["k", "t"])
    d.save(data_dir / "many.lbd")
    o = open_view(client, data_dir / "many.lbd", spec={"kind": "curve", "x": "t", "series": "k"})
    render(client, o["session"])
    sess = client.app.state.lbd.explore.get(o["session"])
    assert len(sess.fig.axes) == 1                                  # no colour bar
    assert sess.line_image.get_visible() and not any(line.get_visible() for line in sess.lines)
    render(client, o["session"], settings={"select": {"k": [3, 7]}})   # few: drawn line by line
    assert not sess.line_image.get_visible() and sum(line.get_visible() for line in sess.lines) == 2


def test_zooming_needs_no_new_layout(client, big_map):
    """The layout leaves room for long tick labels, so a zoom step draws once (no relayout)."""
    o = open_view(client, big_map)
    sess = client.app.state.lbd.explore.get(o["session"])
    area = sess._plot_area()
    for lim in ([0.3, 0.30001], [0.123456, 0.123457], [0, 1]):
        render(client, o["session"], xlim=lim, ylim=[-0.000011, -0.00001])
        assert sess._plot_area() == area


def test_painted_lines_keep_order_and_gaps():
    """Many curves are painted with Pillow: later curves on top, a NaN breaks a curve."""
    from lbd_viewer.explore import paint_lines

    flat = (np.array([0.0, 99.0]), np.array([10.0, 10.0]))
    gap = (np.array([0.0, 40.0, np.nan, 60.0, 99.0]), np.array([10.0, 10.0, np.nan, 10.0, 10.0]))
    red, blue = [255, 0, 0, 255], [0, 0, 255, 255]
    img = paint_lines([flat, gap], np.array([red, blue]), 100, 20, 1)
    assert list(img[10, 20]) == blue                                  # the later curve on top
    assert list(img[10, 50]) == red                                   # in its gap the earlier shows
    assert img[0, 0, 3] == 0                                          # elsewhere: transparent


# ---- why it is fast ------------------------------------------------------------------------------
# Machine-independent checks of what keeps the Explore view fast; the times themselves are measured
# by scripts/benchmark_explore.py (see docs/developers/testing.md, "Performance").


def count_calls(monkeypatch, obj, name):
    """Count the calls of obj.name (still calling it)."""
    calls = []
    real = getattr(obj, name)

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(obj, name, counted)
    return calls


@pytest.fixture()
def many_curves(data_dir):
    """60 curves of 20 000 points on one x: drawn as one picture, from their pyramid."""
    x = np.linspace(0, 1, 20_000)
    d = lbd.Dataset(title="many")
    d.add_axis("k", np.arange(60.0))
    d.add_axis("t", x)
    d.add_value("v", np.add.outer(np.arange(60.0), np.sin(40 * x)), axes=["k", "t"])
    path = data_dir / "many_long.lbd"
    d.save(path)
    return path


def test_each_view_is_drawn_once(client, data_dir, big_map, many_curves, monkeypatch):
    """Zooming, panning and drafts never lay the plot out again or draw twice, also deep in, with an
    offset ("1e-8") on an axis: a relayout costs a second full draw per picture."""
    d = lbd.Dataset(title="tiny")
    d.add_axis("t", np.linspace(0, 1e-6, 5000))
    d.add_value("v", 1e-8 * np.sin(np.linspace(0, 30, 5000)) + 3e-6, axes="t")
    d.save(data_dir / "tiny.lbd")
    for path, spec in ((big_map, None), (many_curves, {"kind": "curve", "x": "t", "series": "k"}),
                       (data_dir / "tiny.lbd", None)):
        o = open_view(client, path, spec=spec)
        sess = client.app.state.lbd.explore.get(o["session"])
        render(client, o["session"])
        draws = count_calls(monkeypatch, sess.fig.canvas, "draw")
        layouts = count_calls(monkeypatch, sess, "_lay_out")
        (x0, x1), (y0, y1) = o["full"]
        views = []
        for k in (1, 5, 20, 60, 120):                 # down to a millionth of the full view
            f = 0.9 ** k
            views.append(([x0 + 0.3 * (x1 - x0) * (1 - f), x0 + (x1 - x0) * (0.3 + 0.7 * f)],
                          [y0 + 0.6 * (y1 - y0) * (1 - f), y0 + (y1 - y0) * (0.6 + 0.4 * f)]))
        for xlim, ylim in views:
            for draft in (True, False):
                render(client, o["session"], xlim=xlim, ylim=ylim, draft=draft)
        assert len(draws) == 2 * len(views), (path.name, len(draws))
        assert not layouts, path.name


def test_drafts_reduce_half_the_pixels_with_the_same_axes(client, big_map, many_curves):
    """A draft (while moving) reduces the data to half the pixels each way; its axes are those of
    the sharp picture, so the two match."""
    o = open_view(client, big_map, width=640, height=420)
    sess = client.app.state.lbd.explore.get(o["session"])
    sharp, _ = render(client, o["session"])
    w, h = sharp["plot"][2:]
    assert sess.image.get_array().shape == (h, w)
    draft, _ = render(client, o["session"], draft=True)
    assert draft["draft"] and sess.image.get_array().shape == (h // 2, w // 2)
    assert (draft["plot"], draft["xlim"], draft["ylim"]) == (sharp["plot"], sharp["xlim"], sharp["ylim"])

    o = open_view(client, many_curves, spec={"kind": "curve", "x": "t", "series": "k"}, width=640, height=420)
    sess = client.app.state.lbd.explore.get(o["session"])
    draft, _ = render(client, o["session"], draft=True)
    w, h = draft["plot"][2:]
    assert sess.line_image.get_array().shape[:2] == (h // 2, w // 2)


def test_large_data_is_read_from_the_pyramids(client, big_map, many_curves, monkeypatch):
    """At a wide view, maps and many curves are reduced from their pyramids (blocks made once),
    not from every stored number; zoomed in to the stored points, nothing is reduced."""
    o = open_view(client, big_map, width=640, height=420)
    sess = client.app.state.lbd.explore.get(o["session"])
    levels = []
    real = sess.pyramid.raster
    monkeypatch.setattr(sess.pyramid, "raster", lambda *a, **k: levels.append(real(*a, **k).level) or real(*a, **k))
    render(client, o["session"])                      # 1001 cells on ~550 pixels
    render(client, o["session"], draft=True)          # on ~275 pixels: a coarser level
    render(client, o["session"], xlim=[0.5, 0.52], ylim=[0, 0.02])
    assert levels[1] >= 1 and levels[1] > levels[0] and levels[2] == 0, levels

    o = open_view(client, many_curves, spec={"kind": "curve", "x": "t", "series": "k"}, width=640, height=420)
    sess = client.app.state.lbd.explore.get(o["session"])
    every_point = count_calls(monkeypatch, sys.modules["lbd_viewer.explore"], "curve_minmax")
    meta, _ = render(client, o["session"])            # 20 000 points on ~550 columns
    assert sess.spans is not None and meta["reduced"] and not every_point
    meta, _ = render(client, o["session"], xlim=[0.5, 0.501])
    assert sess.spans is None and meta["note"] == "every point shown"


def test_a_picture_never_sees_a_half_changed_plot(data_dir, monkeypatch):
    """16.22: changing the plot type while a picture is drawn. The change is held in the middle (its
    new plot not built yet) while another thread asks for a picture: the picture waits for the
    change, and is drawn with the new plot, never the new type with the old plot."""
    import threading

    import lbd.plot as lp
    from lbd_viewer import kinds

    s = ExploreSession(data_dir / "sub" / "sweep.lbd", "v", {"kind": "heatmap"}, lp.load_style(), 400, 300, 1)
    scatter = kinds.interactions()["scatter"]
    entered, release = threading.Event(), threading.Event()
    real = scatter.prepare

    def slow_prepare(session):
        entered.set()
        assert release.wait(10)
        return real(session)
    monkeypatch.setattr(scatter, "prepare", slow_prepare)
    errors, pictures = [], []
    change = threading.Thread(target=lambda: s.set_spec({"kind": "scatter"}))
    change.start()
    assert entered.wait(10)                       # the new type is set, its plot not built yet

    def draw():
        try:
            pictures.append(s.ops_info())         # the step that crashed: it reads the kind and the plot
            pictures.append(s.render(None, None))
        except Exception as e:                    # noqa: BLE001 - the failure this test is about
            errors.append(e)
    picture = threading.Thread(target=draw)
    picture.start()
    picture.join(0.5)
    assert picture.is_alive()                     # waiting for the change, not drawing the half-made plot
    release.set()
    change.join(10)
    picture.join(10)
    assert not errors and len(pictures) == 2 and s.kind == "scatter"
    s.close()


def test_explore_never_uses_a_preset_or_the_files_style(client, cfg, data_dir):
    """Plan 20.2: Explore draws with LBD's built-in look. A default preset and a file's own style
    (here both turn the grid on) change nothing in Explore."""
    cfg.save_preset("loud", {"figure": {"axes": {"grid": {"visible": True}}, "font": {"size_pt": 20}}})
    cfg.set_default_style("loud")
    p = data_dir / "sub" / "sweep.lbd"
    lbd.set_plot(p, style={"figure": {"axes": {"grid": {"visible": True}}}}, style_name="loud")
    o = open_view(client, p, {"kind": "curve"})
    assert o["spec"]["style_grid"] is False                 # the built-in style's grid (off)
    state = client.get("/api/state").json()
    assert state["explore_first_view"] == ["values", "kind", "complex", "x", "y", "series", "index", "all",
                                           "color", "x_scale", "y_scale"]


def test_explore_takes_only_the_data_choices_of_the_saved_view(client, data_dir):
    """F-615 (a user's file): Explore drew the saved view's annotations and axis labels, and warned
    about the unit prefix the annotations depend on. It takes only the data choices
    (FIRST_VIEW_KEYS): never the title, labels, annotations or looks."""
    d = lbd.Dataset("Gain of each design")
    x = np.linspace(-3e8, 3e8, 201)
    d.add_axis("detuning", x, unit="Hz", label="Detuning")
    d.add_value("gain_1", 16 - (x / 1e8) ** 2, axes="detuning", unit="dB", label="max 3dB")
    d.add_value("gain_2", 16 - (x / 1e8) ** 2, axes="detuning", unit="dB", label="flat")
    d.plot = {"kind": "curve", "values": ["gain_1", "gain_2"], "title": "Gain of each design", "y_label": "Gain",
              "annotations": [{"method": "axhline", "args": [13.2], "kwargs": {"label": "G(0) - 3 dB", "ls": "--"}}]}
    d.style = {"quantities": {"detuning": {"prefix": "M"}}}
    p = data_dir / "designs.lbd"
    d.save(p)
    o = open_view(client, p, {})
    assert o["spec"]["values"] == ["gain_1", "gain_2"]                 # the data choices are taken
    for key in ("annotations", "title", "y_label"):
        assert key not in o["spec"], key
    assert not any("annotations use the units" in w for w in o["warnings"])
