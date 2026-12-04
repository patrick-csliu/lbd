"""Plan 30e step 13 (lane 3e): a plugin's exporters (POST /api/plugins/{id}/export,
plugin_outputs.py). LBD asks where with the Save dialog, hands the plugin a temporary name beside
the target (writable even in a data folder) and renames it when the call worked; a failed,
refused or cancelled export leaves nothing behind. LBD's test plugin's two formats (fixed
results): "Demo table" (the numbers as shown) and "Demo value list" (the file's values)."""

import hashlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import server
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def viewer(cfg, data_dir, tmp_path):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO, *[p for p in (tmp_path / "plugins").glob("*")]])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


@pytest.fixture()
def save_as(monkeypatch):
    """The Save dialog answers with `chosen["path"]` (None: cancelled); what it was asked, kept."""
    chosen = {"path": None, "asked": []}

    def dialog(folder, name, fmt, title="", fallback=""):
        chosen["asked"].append((str(folder), name, fmt, title))
        return chosen["path"]

    monkeypatch.setattr(server, "native_save_dialog", dialog)
    return chosen


def test_the_figure_s_numbers_as_the_demo_table(viewer, data_dir, tmp_path, save_as):
    client, _ = viewer
    out = tmp_path / "out"
    out.mkdir()
    save_as["path"] = str(out / "numbers")                       # the ending is added
    r = client.post("/api/plugins/lbd-demo/export", json={
        "name": "demo_table", "path": str(data_dir / "curve.lbd"), "spec": {"kind": "curve", "values": ["a"]}})
    assert r.status_code == 200, r.text
    assert r.json()["path"] == str((out / "numbers.csv").resolve())
    assert save_as["asked"] == [(str(data_dir), "curve.csv", "csv", "Export as Demo table")]
    lines = (out / "numbers.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "t,a" and len(lines) == 51               # the column names, then 50 points
    t = np.linspace(0, 1e-6, 50)
    expected = [f"{x:.6g},{y:.6g}" for x, y in zip(t, np.sin(1e7 * t))]
    assert lines[1:] == expected
    assert sorted(p.name for p in out.iterdir()) == ["numbers.csv"]      # no temporary file left


def test_the_whole_file_into_a_data_folder(viewer, data_dir, save_as):
    """The target is in a data folder: the plugin may write its temporary file there (and nothing
    else), LBD renames it; the data file is unchanged."""
    client, _ = viewer
    before = {p.name: digest(p) for p in data_dir.glob("*.lbd")}
    save_as["path"] = str(data_dir / "values.txt")
    r = client.post("/api/plugins/lbd-demo/export", json={"name": "value_list", "path": str(data_dir / "curve.lbd")})
    assert r.status_code == 200, r.text
    assert (data_dir / "values.txt").read_text(encoding="utf-8") == "a (V)\nb (V)\n"
    assert {p.name: digest(p) for p in data_dir.glob("*.lbd")} == before
    assert not [p for p in data_dir.iterdir() if p.name.endswith(".part")]


def test_cancelled_dialog_writes_nothing(viewer, data_dir, save_as):
    client, _ = viewer
    names = sorted(p.name for p in data_dir.iterdir())
    r = client.post("/api/plugins/lbd-demo/export", json={"name": "value_list", "path": str(data_dir / "curve.lbd")})
    assert r.status_code == 200 and r.json()["path"] is None
    assert sorted(p.name for p in data_dir.iterdir()) == names


@pytest.mark.parametrize("name", ["curve.lbd", "other.lbd", "values.csv"])
def test_a_data_file_or_another_ending_is_refused(viewer, data_dir, save_as, name):
    client, _ = viewer
    before = digest(data_dir / "curve.lbd")
    save_as["path"] = str(data_dir / name)
    r = client.post("/api/plugins/lbd-demo/export", json={"name": "value_list", "path": str(data_dir / "curve.lbd")})
    assert r.status_code == 400 and "Nothing was saved" in r.json()["detail"], r.text
    assert digest(data_dir / "curve.lbd") == before
    assert not (data_dir / "other.lbd").exists() and not (data_dir / "values.csv").exists()


def test_an_explore_panel_s_numbers(viewer, data_dir, tmp_path, save_as):
    client, _ = viewer
    o = client.post("/api/explore", json={"path": str(data_dir / "curve.lbd"), "width": 300, "height": 200}).json()
    save_as["path"] = str(tmp_path / "panel.csv")
    r = client.post("/api/plugins/lbd-demo/export", json={"name": "demo_table", "path": str(data_dir / "curve.lbd"),
                                                        "session": o["session"]})
    assert r.status_code == 200, r.text
    lines = (tmp_path / "panel.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("t,") and len(lines) == 51


BAD_EXPORTERS = """
    import os


    def nothing(source, target, ctx=None):
        pass


    def beside(source, target, ctx=None):
        with open(os.path.join(os.path.dirname(target), "also.txt"), "w") as f:     # not its file
            f.write("x")
"""


@pytest.fixture()
def bad(tmp_path):
    make_plugin(tmp_path / "plugins", "lbd-badexport", BAD_EXPORTERS, """
        [[contributions.exporters]]
        name = "nothing"
        title = "Writes nothing"
        suffix = ".txt"
        function = "PACKAGE.calls:nothing"

        [[contributions.exporters]]
        name = "beside"
        title = "Writes beside"
        suffix = ".txt"
        function = "PACKAGE.calls:beside"
        """, name="Bad export")


def test_an_exporter_that_writes_nothing_saves_nothing(bad, viewer, data_dir, save_as):
    client, _ = viewer
    save_as["path"] = str(data_dir / "x.txt")
    r = client.post("/api/plugins/lbd-badexport/export", json={"name": "nothing", "path": str(data_dir / "curve.lbd")})
    assert r.status_code == 400 and "ended without writing its file" in r.json()["detail"], r.text
    assert r.json()["cause"] == "a plugin"
    assert not (data_dir / "x.txt").exists() and not [p for p in data_dir.iterdir() if p.name.endswith(".part")]


def test_an_exporter_may_write_only_its_own_file(bad, viewer, data_dir, save_as):
    client, _ = viewer
    save_as["path"] = str(data_dir / "x.txt")
    r = client.post("/api/plugins/lbd-badexport/export", json={"name": "beside", "path": str(data_dir / "curve.lbd")})
    assert r.status_code == 400 and "tried to write into also.txt" in r.json()["detail"], r.text
    assert not (data_dir / "also.txt").exists() and not (data_dir / "x.txt").exists()
    assert not [p for p in data_dir.iterdir() if p.name.endswith(".part")]


def test_the_file_itself_is_never_written(viewer, data_dir, save_as):
    """The demo reads the file it is given; the file is the same afterwards (checksum)."""
    client, _ = viewer
    before = digest(data_dir / "curve.lbd")
    save_as["path"] = str(data_dir / "list.txt")
    client.post("/api/plugins/lbd-demo/export", json={"name": "value_list", "path": str(data_dir / "curve.lbd")}).raise_for_status()
    assert digest(data_dir / "curve.lbd") == before
    assert lbd.info(data_dir / "curve.lbd").values.keys() == {"a", "b"}
