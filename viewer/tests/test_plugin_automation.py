"""Plan 30e step 16 (lane 3e): background automation (plugin_automation.py). Off until turned on
per folder; only files that appear later, once each, after their size and time stayed the same;
never while a file is being measured (`.lbd.writing`); the file is read, never edited; what it
makes is written by LBD into the output folder chosen when it was turned on. The looks are made
by hand here (`look`, `run_queued`); the thread does the same every 2 s."""

import hashlib
import shutil

import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer.plugin_automation import AutomationRefused, Automations
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def setup(cfg, data_dir, tmp_path):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    watched, out = tmp_path / "watched", tmp_path / "results"
    watched.mkdir()
    out.mkdir()
    shutil.copy(data_dir / "curve.lbd", watched / "before.lbd")
    autos = Automations(state.config, state.plugins, state.jobs, poll=None)
    yield autos, state, watched, out, data_dir
    autos.close()
    state.close()


def arrive(watched, data_dir, name):
    shutil.copy(data_dir / "curve.lbd", watched / name)
    return watched / name


def looks(autos, n=2):
    for _ in range(n):
        autos.look()
    autos.run_queued()


def test_off_until_turned_on(setup):
    autos, _, watched, out, data_dir = setup
    assert autos.rules() == []
    arrive(watched, data_dir, "new.lbd")
    looks(autos)
    assert list(out.iterdir()) == []


def test_a_new_file_is_acted_on_once_into_the_output_folder(setup):
    autos, state, watched, out, data_dir = setup
    rule = autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    assert rule["folder"] == str(watched.resolve()) and rule["output"] == str(out.resolve())
    assert state.config.plugin_automations() == [rule]
    looks(autos)
    assert list(out.iterdir()) == []                         # the file there before is left alone
    new = arrive(watched, data_dir, "new.lbd")
    before = digest(new)
    autos.look()
    autos.run_queued()
    assert list(out.iterdir()) == []                         # once: not yet known to be stable
    looks(autos, 1)
    assert [p.name for p in out.iterdir()] == ["new.lbd (demo note).lbd"]
    d = lbd.load(out / "new.lbd (demo note).lbd")
    assert d.axes["file"].elements == ["new.lbd"] and d.meta["derived_from"]["contribution"] == "automations/note_new_file"
    assert d.meta["derived_from"]["files"] == ["new.lbd"]
    assert digest(new) == before                             # read, never edited
    assert sorted(p.name for p in watched.iterdir()) == ["before.lbd", "new.lbd"]
    (job,) = [j for j in state.jobs.list() if j["title"].startswith("Demo note of each new file")]
    assert state.jobs.wait(job["id"])["state"] == "done"
    assert autos.listing()[0]["last"] == {"file": str(new), "state": "done", "text": ""}
    looks(autos, 3)
    assert len(list(out.iterdir())) == 1                     # once only


def test_a_file_being_measured_waits(setup):
    autos, _, watched, out, data_dir = setup
    autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    writing = arrive(watched, data_dir, "m.lbd.writing")
    looks(autos, 3)
    assert list(out.iterdir()) == []
    writing.rename(watched / "m.lbd")                        # the measurement finished
    looks(autos)
    assert [p.name for p in out.iterdir()] == ["m.lbd (demo note).lbd"]


def test_other_endings_and_subfolders_are_left_alone(setup):
    autos, _, watched, out, data_dir = setup
    autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    (watched / "notes.txt").write_text("x")
    (watched / "sub").mkdir()
    arrive(watched / "sub", data_dir, "deep.lbd")
    looks(autos)
    assert list(out.iterdir()) == []


def test_turned_off(setup):
    autos, state, watched, out, data_dir = setup
    autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    autos.turn_off("lbd-demo", "note_new_file", str(watched))
    assert state.config.plugin_automations() == []
    arrive(watched, data_dir, "new.lbd")
    looks(autos)
    assert list(out.iterdir()) == []


def test_the_output_folder_can_t_be_the_watched_one(setup):
    autos, state, watched, out, _ = setup
    (watched / "inside").mkdir()
    for o in (watched, watched / "inside"):
        with pytest.raises(AutomationRefused, match="acted on again"):
            autos.turn_on("lbd-demo", "note_new_file", str(watched), str(o))
    with pytest.raises(AutomationRefused, match="doesn't exist"):
        autos.turn_on("lbd-demo", "note_new_file", str(watched / "nowhere"), str(out))
    with pytest.raises(AutomationRefused, match="no automation named"):
        autos.turn_on("lbd-demo", "nothing", str(watched), str(out))
    assert state.config.plugin_automations() == []


def test_a_plugin_turned_off_then_on_takes_the_files_there_as_seen(setup):
    """While its plugin is off an automation acts on nothing; turned on again, the files that
    arrived meanwhile are taken as there before (never a pile of files acted on at once)."""
    autos, state, watched, out, data_dir = setup
    autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    state.plugins.turn_off("lbd-demo")
    arrive(watched, data_dir, "meanwhile.lbd")
    looks(autos)
    state.plugins.turn_on("lbd-demo")
    looks(autos, 3)
    assert list(out.iterdir()) == []


def test_a_wrong_setting_is_said_and_runs_nothing(cfg):
    import json

    cfg.settings_path.write_text(json.dumps({"roots": [], "plugins": {"debug": [], "automations": "all"}}))
    assert cfg.plugin_automations() == [] and cfg.plugin_settings() == {"debug": []}
    assert any("no background automation runs" in p for p in cfg.problems())


def test_over_http(cfg, data_dir, tmp_path):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    try:
        watched, out = tmp_path / "w", tmp_path / "o"
        watched.mkdir()
        out.mkdir()
        for folder in (watched, out):        # both inside your folders (review 30e #21)
            client.post("/api/roots", json={"path": str(folder)}).raise_for_status()
        body = {"plugin": "lbd-demo", "name": "note_new_file", "folder": str(watched)}
        assert client.get("/api/plugin-automations").json() == {"automations": []}
        r = client.post("/api/plugin-automations/on", json=body)
        assert r.status_code == 400 and "results go into" in r.json()["detail"]
        r = client.post("/api/plugin-automations/on", json={**body, "output": str(watched)})
        assert r.status_code == 400 and "acted on again" in r.json()["detail"] and r.json()["cause"] == "your action"
        r = client.post("/api/plugin-automations/on", json={**body, "output": str(out)})
        assert r.status_code == 200, r.text
        assert [(a["name"], a["last"]) for a in r.json()["automations"]] == [("note_new_file", None)]
        r = client.post("/api/plugin-automations/off", json=body)
        assert r.json() == {"automations": []}
    finally:
        state.close()


def test_the_thread_looks_by_itself(cfg, data_dir, tmp_path):
    import time

    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    watched, out = tmp_path / "w", tmp_path / "o"
    watched.mkdir()
    out.mkdir()
    autos = Automations(state.config, state.plugins, state.jobs, poll=0.05)
    try:
        autos.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
        arrive(watched, data_dir, "new.lbd")
        end = time.monotonic() + 60          # the plugin's process starts first (slow on a busy computer)
        done = out / "new.lbd (demo note).lbd"   # written under a temporary name, then renamed (lbd's save)
        while not done.exists() and time.monotonic() < end:
            time.sleep(0.05)
        time.sleep(0.2)
        assert [p.name for p in out.iterdir()] == ["new.lbd (demo note).lbd"], autos.listing()
    finally:
        autos.close()
        state.close()
