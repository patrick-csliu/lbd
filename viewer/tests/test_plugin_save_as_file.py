"""Plan 35 §19a.3: Save as file… on a plugin's card gives the exact package installed, as a
`.lbdplugin` bundle (the plugin's wheel and the wheels of the packages installed with it), so a
colleague adds it with Add a plugin… (offline, as any bundle). Only a plugin in LBD's plugin
folder; a changed file, a wrong name, a plugin from a project folder are refused with the reason.
Also the Choose… button of a plugin form's file field (plan 30 leftover #17): the system's dialog,
starting in your first folder."""

import zipfile

import pytest
from fastapi.testclient import TestClient

from lbd_viewer import server
from lbd_viewer.config import Config
from lbd_viewer.pages import Pages
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app
from plugin_wheels import HELLO, add_shown, bundle, package_wheel, plugin_wheel

from test_plugin_bundles import _call, _second


@pytest.fixture()
def offline(monkeypatch, tmp_path):
    """No index and no network: what a bundle needs must be in it."""
    monkeypatch.setenv("UV_NO_INDEX", "1")
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.delenv("UV_FIND_LINKS", raising=False)
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))   # its own: see test_plugin_packages.py's index


def _viewer(folder):
    cfg = Config(folder)
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, environment=False, on_change=lambda r: None)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    return client, state


@pytest.fixture()
def two(tmp_path, offline):
    """Two viewers with their own settings and plugin folders: yours and a colleague's."""
    one, other = _viewer(tmp_path / "mine"), _viewer(tmp_path / "theirs")
    yield one, other
    one[1].close()
    other[1].close()


def _added(client, tmp_path):
    """lbd-second (which needs lbd-test-dep) added from a bundle into the viewer's plugin folder."""
    wheels = tmp_path / "wheels"
    file = bundle(tmp_path / "second.lbdplugin", [plugin_wheel(_second(tmp_path), wheels),
                                                  package_wheel(wheels, "lbd-test-dep", "1.0", value="7")])
    r = add_shown(client, file)
    assert r.status_code == 200, r.text


def test_saved_as_a_file_it_adds_elsewhere_offline_and_works(two, tmp_path, monkeypatch):
    (mine, my_state), (theirs, their_state) = two
    _added(mine, tmp_path)
    asked = {}

    def dialog(folder, name, fmt, title, fallback):
        asked.update(name=name, fmt=fmt, title=title)
        return str(tmp_path / "out" / name)

    (tmp_path / "out").mkdir()
    monkeypatch.setattr(server, "native_save_dialog", dialog)
    r = mine.post("/api/plugins/lbd-second/save-as-file")
    assert r.status_code == 200, r.text
    saved = r.json()
    assert asked == {"name": "lbd-second-0.1.0.lbdplugin", "fmt": "lbdplugin", "title": "Save Second as a file"}
    assert saved["wheels"] == ["lbd_second-0.1.0-py3-none-any.whl", "lbd_test_dep-1.0-py3-none-any.whl"]
    path = tmp_path / "out" / "lbd-second-0.1.0.lbdplugin"
    assert saved["path"] == str(path) and saved["size"] == path.stat().st_size
    with zipfile.ZipFile(path) as zf:
        assert sorted(zf.namelist()) == saved["wheels"]                  # only wheels, side by side
    assert [p.name for p in path.parent.iterdir()] == [path.name]         # nothing else left beside it

    r = add_shown(theirs, path)                                          # the colleague adds it, offline
    assert r.status_code == 200, r.text
    assert r.json()["added"] == ["lbd-second"]
    mine_folder = my_state.plugins.folder / "lbd-second" / "0.1.0"
    their_folder = their_state.plugins.folder / "lbd-second" / "0.1.0"
    for f in ("lbd_test_dep/__init__.py", "lbd_second/__init__.py"):
        assert (their_folder / f).read_bytes() == (mine_folder / f).read_bytes()
    theirs.post("/api/plugins/lbd-second/on").raise_for_status()
    r = _call(theirs, "lbd-second", "value")
    assert r.status_code == 200, r.text
    assert r.json()["result"]["value"] == 7


def test_a_file_changed_since_it_was_added_is_refused_and_nothing_written(two, tmp_path, monkeypatch):
    (mine, state), _ = two
    _added(mine, tmp_path)
    init = state.plugins.folder / "lbd-second" / "0.1.0" / "lbd_second" / "__init__.py"
    init.write_text(init.read_text() + "# changed\n")
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: str(tmp_path / "x.lbdplugin"))
    r = mine.post("/api/plugins/lbd-second/save-as-file")
    assert r.status_code == 409
    assert "lbd_second/__init__.py" in r.json()["detail"] and "isn't the file that was added" in r.json()["detail"]
    assert list(tmp_path.glob("x.lbdplugin*")) == []


def test_a_name_without_lbdplugin_and_a_cancelled_dialog(two, tmp_path, monkeypatch):
    (mine, _), _ = two
    _added(mine, tmp_path)
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: str(tmp_path / "second.zip"))
    r = mine.post("/api/plugins/lbd-second/save-as-file")
    assert r.status_code == 400 and "must end in .lbdplugin" in r.json()["detail"]
    assert not (tmp_path / "second.zip").exists()
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: None)
    assert mine.post("/api/plugins/lbd-second/save-as-file").json() == {"path": None}


def test_a_plugin_from_its_project_folder_is_refused_before_the_dialog(two, monkeypatch):
    (mine, _), _ = two
    mine.post("/api/plugins/add", json={"path": str(HELLO)}).raise_for_status()
    monkeypatch.setattr(server, "native_save_dialog", lambda *a: pytest.fail("no dialog for a plugin that can't be saved"))
    r = mine.post("/api/plugins/lbd-hello/save-as-file")
    assert r.status_code == 409
    assert "project folder (development)" in r.json()["detail"] and "uv build" in r.json()["detail"]


def test_a_file_field_s_choose_starts_in_your_first_folder(two, tmp_path, monkeypatch):
    (mine, _), _ = two
    data = tmp_path / "data"
    data.mkdir()
    mine.post("/api/roots", json={"path": str(data)}).raise_for_status()
    seen = []
    monkeypatch.setattr(server, "native_pick_file_dialog", lambda folder: seen.append(folder) or str(data / "a.txt"))
    assert mine.post("/api/plugins/pick-setting-file").json() == {"path": str(data / "a.txt")}
    assert seen == [data]
