"""Where a folder is kept (folders.py, plan 39 step 7): said when it is added, per folder; LBD opens no file by itself in one whose
files are online only; what the system says is only a help for the answer."""

import json

import lbd
import numpy as np
import pytest

from lbd_viewer import folders, previews
from lbd_viewer.config import Config, ConfigError


def a_file(folder, name="a.lbd", title="inside"):
    folder.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title)
    d.add_axis("x", np.arange(5.0))
    d.add_value("y", np.arange(5.0), axes="x")
    return d.save(folder / name)


def test_the_kind_is_the_folders_and_goes_with_it(tmp_path):
    cfg = Config(tmp_path / "cfg")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    cfg.add_root(str(a), "online"), cfg.add_root(str(b))
    assert cfg.folder_kinds() == {str(a.resolve()): "online"} and cfg.online_folders() == [str(a.resolve())]
    cfg.set_folder_kind(str(b), "synced")
    cfg.set_folder_kind(str(a), "local")
    assert Config(tmp_path / "cfg").folder_kinds() == {str(a.resolve()): "local", str(b.resolve()): "synced"}
    cfg.remove_root(str(a))
    cfg.add_root(str(a))
    assert cfg.folder_kinds() == {str(b.resolve()): "synced"}           # added again: asked again
    with pytest.raises(ConfigError, match="local, synced or online"):
        cfg.set_folder_kind(str(b), "cloud")
    with pytest.raises(KeyError):
        cfg.set_folder_kind(str(tmp_path / "c"), "local")


def test_settings_of_an_older_lbd_and_a_kind_of_a_newer_one_are_read(tmp_path):
    cfg = Config(tmp_path / "cfg")
    (tmp_path / "a").mkdir()
    cfg.add_root(str(tmp_path / "a"), "synced")
    s = json.loads(cfg.settings_path.read_text(encoding="utf-8"))
    s["folder_kinds"].append({"folder": "Z:\\x", "kind": "in a satellite"})
    cfg.settings_path.write_text(json.dumps(s), encoding="utf-8")
    assert list(Config(tmp_path / "cfg").folder_kinds().values()) == ["synced"]
    del s["folder_kinds"]
    cfg.settings_path.write_text(json.dumps(s), encoding="utf-8")
    assert Config(tmp_path / "cfg").folder_kinds() == {}


def test_only_the_folder_kept_online_isnt_read(client, data_dir, tmp_path):
    state = client.app.state.lbd
    cloud = tmp_path / "cloud"
    a_file(data_dir, "here.lbd"), a_file(cloud, "there.lbd")
    r = client.post("/api/roots", json={"path": str(cloud), "kind": "online"})
    assert r.status_code == 200, r.text
    state.library.scan()
    rows = {x["name"]: x for x in state.library.list(limit=1000)["rows"]}
    assert rows["here.lbd"]["title"] == "inside" and not rows["there.lbd"]["title"]       # its name, size and dates only
    assert state.library.list(q="inside")["rows"] and all(x["name"] != "there.lbd" for x in state.library.list(q="inside")["rows"])
    assert client.get("/api/state").json()["folder_kinds"] == {str(cloud.resolve()): "online"}
    r = client.put("/api/roots/kind", json={"path": str(cloud), "kind": "synced"})               # changed: read now
    assert r.status_code == 200
    state.library.scan()
    assert {x["name"]: x for x in state.library.list(limit=1000)["rows"]}["there.lbd"]["title"] == "inside"


def test_previews_of_files_kept_online_are_drawn_only_when_asked(tmp_path):
    drawn = []
    p = previews.Previewer(previews.PreviewCache(tmp_path / "db"), lambda: {"on/a.lbd": "1", "here/b.lbd": "1"}, lambda: 1, mode=lambda: "all",
                           style=dict, processes=False, asked_only=lambda path: path.startswith("on/"))
    p.start = lambda: drawn.append("started")
    p._refill()
    assert list(p._queue) == ["here/b.lbd"] and p.status["total"] == 2


def test_what_the_system_says_of_a_folder(client, data_dir, monkeypatch):
    monkeypatch.setattr(folders, "sync_program", lambda path: "Synology Drive")
    r = client.post("/api/check-folder", json={"path": f'"{data_dir}"'}).json()
    assert r == {"path": str(data_dir.resolve()), "network": False, "sync": "Synology Drive"}


def test_asking_the_system_never_fails(tmp_path):
    assert folders.look(tmp_path / "isn't there") == {"network": False, "sync": None}
    assert folders.look(tmp_path)["sync"] is None


def test_what_a_change_of_many_files_sends_again(client, data_dir, tmp_path):
    a, b = a_file(data_dir, "a1.lbd"), a_file(tmp_path / "synced", "b1.lbd")
    client.post("/api/roots", json={"path": str(tmp_path / "synced")})
    ask = {"paths": [str(a), str(b)]}
    assert client.post("/api/library/resent", json=ask).json() == {"files": 0, "bytes": 0}             # not said: nothing to say
    client.put("/api/roots/kind", json={"path": str(tmp_path / "synced"), "kind": "synced"})
    assert client.post("/api/library/resent", json=ask).json() == {"files": 1, "bytes": b.stat().st_size}


def test_a_folder_that_was_moved_keeps_its_answer(client, tmp_path):
    a_file(tmp_path / "old")
    client.post("/api/roots", json={"path": str(tmp_path / "old"), "kind": "online"})
    (tmp_path / "old").rename(tmp_path / "new")
    r = client.post("/api/roots/move", json={"old": str(tmp_path / "old"), "new": str(tmp_path / "new")})
    assert r.status_code == 200, r.text
    assert client.get("/api/state").json()["folder_kinds"] == {str((tmp_path / "new").resolve()): "online"}
