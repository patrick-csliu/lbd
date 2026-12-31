"""Plan 35 §19a.6 with LBD's test plugin (tests/plugins/lbd-demo) loaded for development: its plot
types in Explore's Plot type menu after LBD's own, each picture drawn by the plugin drawing worker
(none of the plugin's code in the viewer's process). "Steps (demo)" says its axes are plain data axes
(`explore_cursors = true`): cursors snap to the stored points and Max finds the highest one.
"Polar (demo)" doesn't: its picture is the plugin's whole figure, without cursors, and says so.
Explore's state never goes into the file."""

import json
import sys

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import plugin_draw
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    from lbd_viewer.config import Config

    root = tmp_path_factory.mktemp("plugin_explore_types")
    (root / "data").mkdir()
    state = AppState(Config(root / "config"), token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(root / "data")}).raise_for_status()
    yield client, state, root / "data"
    state.close()


@pytest.fixture()
def viewer(shared):
    client, state, _ = shared
    yield client, state
    client.post("/api/plugins/lbd-demo/on").raise_for_status()     # as it was, for the next test


@pytest.fixture()
def sweep(shared):
    """3 traces of 21 points, complex; trace k's magnitude peaks at point 10 with height 10 + k."""
    d = lbd.Dataset(title="sweep")
    d.add_axis("p", np.array([-30.0, -20.0, -10.0]), unit="V", label="P")
    d.add_axis("f", np.linspace(4e9, 6e9, 21), unit="Hz", label="Frequency")
    a = np.ones((3, 21)) + np.arange(3.0)[:, None]
    a[:, 10] += 9
    d.add_value("z", a * np.exp(1j * np.linspace(0, 3, 21))[None, :], axes=["p", "f"], unit="V")
    path = shared[2] / "sweep_types.lbd"
    d.save(path, overwrite=True)
    return path


def open_view(client, path, spec):
    r = client.post("/api/explore", json={"path": str(path), "spec": spec, "width": 640, "height": 420, "dpr": 1})
    assert r.status_code == 200, r.text
    return r.json()


def render(client, o, **body):
    r = client.post(f"/api/explore/{o['session']}/render", json={"format": "png", **body})
    assert r.status_code == 200, r.text
    return r.content, json.loads(r.headers["X-LBD-Frame"])


def no_demo_code() -> bool:
    return not any(m == "lbd_demo" or m.startswith("lbd_demo.") for m in sys.modules)


def picture(png: bytes) -> np.ndarray:
    import io

    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))


def test_explores_menu_lists_the_plugins_plot_types_after_lbds_own(viewer, sweep):
    client, _ = viewer
    kinds = client.post("/api/kinds", json={"path": str(sweep)}).json()["kinds"]
    names = [k["name"] for k in kinds if k["explore"]]
    assert names[-2:] == ["lbd-demo:polar", "lbd-demo:steps"] and names[0] == "curve"
    rows = {k["name"]: k["row"] for k in kinds}
    assert rows["lbd-demo:steps"]["cursor_types"] == ["cross", "vertical", "horizontal"] and rows["lbd-demo:steps"]["find"]
    assert rows["lbd-demo:polar"]["cursor_types"] == [] and not rows["lbd-demo:polar"]["find"]
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    kinds = client.post("/api/kinds", json={"path": str(sweep)}).json()["kinds"]
    assert not [k for k in kinds if k["name"].startswith("lbd-demo:")]          # off: not offered


def test_a_type_without_plain_axes_is_the_plugins_whole_figure_without_cursors(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep, {"kind": "lbd-demo:polar", "values": ["z"], "x": "f", "series": "p"})
    assert o["spec"]["kind"] == "lbd-demo:polar"
    png, meta = render(client, o)
    assert meta["note"] == "drawn by LBD Demo 0.1.0" and meta["width"] == 640
    assert any("has no cursors, zoom or Max/Min in Explore" in note for note in meta["hidden"])
    rgba = picture(png)
    assert (rgba[..., :3] < 200).any()                          # something drawn: the plugin's figure
    assert [p[0] for p in plugin_draw.shared().processes()] == ["lbd-demo"] and no_demo_code()
    r = client.post(f"/api/explore/{o['session']}/find", json={"what": "max", "xlim": [0, 1], "ylim": [0, 1]})
    assert r.status_code == 400 and "searching isn't available" in r.json()["detail"]
    assert "plot" not in (lbd.info(sweep).plot or {}) and lbd.info(sweep).plot is None      # nothing in the file


def test_a_type_with_plain_axes_has_cursors_and_max(viewer, sweep):
    client, _ = viewer
    o = open_view(client, sweep, {"kind": "lbd-demo:steps", "values": ["z"], "x": "f", "series": "p"})
    assert o["kind"] == "curve"                                   # read as curves
    png, meta = render(client, o)
    assert meta["note"] == "drawn by LBD Demo 0.1.0" and meta["xlim"][0] < 4.1e9 < 5.9e9 < meta["xlim"][1]
    rgba = picture(png)
    left, top, w, h = meta["plot"]
    assert (rgba[top:top + h, left:left + w, :3] < 200).any()       # the plugin's steps in the plot box
    found = client.post(f"/api/explore/{o['session']}/find",
                        json={"what": "max", "xlim": meta["xlim"], "ylim": meta["ylim"]}).json()
    assert found["x"] == pytest.approx(5e9) and found["y"] == pytest.approx(12.0)    # trace 3's peak, stored numbers
    r = client.post(f"/api/explore/{o['session']}/cursors",
                    json={"cursors": [{"x": 5.01e9, "y": 11.0}], "type": "cross", "xlim": meta["xlim"], "ylim": meta["ylim"],
                          "width": 640, "height": 420})
    assert r.status_code == 200, r.text
    assert json.dumps(r.json()).count("5000000000") >= 1          # snapped to the stored point at 5 GHz
    assert no_demo_code() and lbd.info(sweep).plot is None


def test_nothing_to_shrink_reads_the_data_as_the_types_base_does(viewer, sweep, monkeypatch):
    """Too big for memory with nothing to shrink, the data read whole is seen as curves see it,
    not as a kind without data axes of its own (a matrix per point: one curve per entry)."""
    from lbd_viewer import explore

    client, _ = viewer
    seen, for_kind = [], explore.rnd.for_kind

    def noting(d, kind):
        seen.append(kind)
        return for_kind(d, kind)
    monkeypatch.setattr(explore.rnd, "for_kind", noting)
    shrunk = []

    def nothing(*a, **k):
        shrunk.append(1)
        raise explore.summaries.NothingToShrink()
    monkeypatch.setattr(explore.ExploreSession, "_big_curves", nothing)
    open_view(client, sweep, {"kind": "lbd-demo:steps", "values": ["z"], "x": "f", "series": "p"})
    assert shrunk and set(seen) == {"curve"}, seen
