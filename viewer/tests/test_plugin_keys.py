"""Plan 35 §1, "Keys for plugins": the keys the user gives to plugins' functions (plugin_keys.py),
kept in LBD's settings (`plugins.keys`, config.py) by plugin id and function, with LBD's test
plugin (tests/plugins/lbd-demo: its file action `fit_file` has `shortcut = true`, its other
functions don't). Only a function that allows a key gets one; a key with Ctrl, Alt or ⌘; each key
once; a key taken away; a plugin that is off or not found keeps its keys; a function that no
longer allows one loses its key, said once (Output and the answer); a wrong setting is set aside
with a note and never refuses settings.json; the ☰ → Open a file… dialog's kinds."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from lbd_viewer import log
from lbd_viewer.config import Config, ConfigError, plugin_key_ok
from lbd_viewer.server import AppState, create_app, open_file_kinds

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"
FIT = "file_actions/fit_file"


def _viewer(cfg, folders, plugins=True):
    state = AppState(cfg, token="t")
    state.preview_processes = False
    state.plugins.use_options(dev_folders=folders) if plugins else state.plugins.use_options(no_plugins=True)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    return client, state


@pytest.fixture()
def viewer(cfg):
    client, state = _viewer(cfg, [DEMO])
    yield client, state
    state.close()


def put(client, key, function=FIT, plugin="lbd-demo"):
    return client.put("/api/plugin-keys", json={"plugin": plugin, "function": function, "key": key})


def test_a_key_is_given_kept_in_the_settings_and_taken_away(viewer, cfg):
    client, state = viewer
    assert client.get("/api/plugin-keys").json() == {"keys": [], "dropped": []}
    r = put(client, "Ctrl+Shift+F")
    assert r.status_code == 200, r.text
    assert r.json()["keys"] == [{"plugin": "lbd-demo", "function": FIT, "key": "Ctrl+Shift+F"}]
    stored = json.loads(cfg.settings_path.read_text(encoding="utf-8"))
    assert stored["plugins"]["keys"] == [{"plugin": "lbd-demo", "function": FIT, "key": "Ctrl+Shift+F"}]
    assert put(client, "Alt+9").json()["keys"][0]["key"] == "Alt+9"          # another key: replaces it
    assert put(client, None).json()["keys"] == []                             # taken away


def test_only_a_function_that_allows_a_key_and_only_a_key_with_ctrl_alt_or_cmd(viewer):
    client, _ = viewer
    r = put(client, "Ctrl+K", function="file_actions/keep_results")             # no shortcut = true
    assert r.status_code == 409 and "doesn't allow a key" in r.json()["detail"]
    r = put(client, "Ctrl+K", function="commands/say_hello")                    # commands: no keys yet
    assert r.status_code == 400
    for bad in ("K", "Shift+K", "Ctrl+", "ctrl+k", "Shift+Ctrl+K", "Ctrl+Hyper"):
        r = put(client, bad)
        assert r.status_code == 400 and "Ctrl, Alt or ⌘" in r.json()["detail"], bad
    assert put(client, "Ctrl+K", plugin="lbd-nothere").status_code == 404     # a plugin that isn't there


def test_each_key_once_saying_which_function_has_it(viewer, cfg, tmp_path):
    client, state = viewer
    cfg.set_plugin_keys([{"plugin": "lbd-other", "function": "actions/go", "key": "Ctrl+Shift+F"}])
    r = put(client, "Ctrl+Shift+F")
    assert r.status_code == 409
    assert "Ctrl+Shift+F is already the key of go of lbd-other" in r.json()["detail"]


def test_keys_of_a_plugin_off_or_removed_are_kept(viewer, cfg):
    client, state = viewer
    put(client, "Ctrl+Shift+F").raise_for_status()
    cfg.set_plugin_keys(cfg.plugin_keys() + [{"plugin": "lbd-gone", "function": "actions/run", "key": "Alt+R"}])
    state.plugins.turn_off("lbd-demo")
    a = client.get("/api/plugin-keys").json()
    assert {k["key"] for k in a["keys"]} == {"Ctrl+Shift+F", "Alt+R"} and a["dropped"] == []


def test_a_function_that_no_longer_allows_a_key_loses_it_said_once(cfg, tmp_path, caplog):
    copy = tmp_path / "lbd-demo"
    shutil.copytree(DEMO, copy, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    client, state = _viewer(cfg, [copy])
    try:
        put(client, "Ctrl+Shift+F").raise_for_status()
        state.close()
        toml = next(copy.rglob("lbd-plugin.toml"))                              # an update takes it away
        toml.write_text(toml.read_text(encoding="utf-8").replace("shortcut = true", "shortcut = false"), encoding="utf-8")
        client, state = _viewer(cfg, [copy])
        with caplog.at_level("WARNING", logger=log.LOGGER):
            a = client.get("/api/plugin-keys").json()
        assert a["keys"] == []
        assert len(a["dropped"]) == 1 and "“Fit this file…” no longer allows a key" in a["dropped"][0]["text"]
        assert "its key Ctrl+Shift+F was removed" in caplog.text                # in Output too
        assert client.get("/api/plugin-keys").json() == {"keys": [], "dropped": []}   # said once
    finally:
        state.close()


def test_a_plugin_read_again_between_changes_loses_no_key(cfg, tmp_path, data_dir):
    """Safety review 6: asking for the keys changes no setting between the plugins' changes. Read
    again while its folder is half updated (here: its manifest without the key's `shortcut`, read
    when the open folders changed), a plugin keeps its keys; they are judged again only after a
    plugin was added, updated, removed, turned on or off (a new revision of the plugins)."""
    copy = tmp_path / "lbd-demo"
    shutil.copytree(DEMO, copy, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    client, state = _viewer(cfg, [copy])
    try:
        put(client, "Ctrl+Shift+F").raise_for_status()
        assert client.get("/api/plugin-keys").json()["dropped"] == []
        toml = next(copy.rglob("lbd-plugin.toml"))                              # half updated
        toml.write_text(toml.read_text(encoding="utf-8").replace("shortcut = true", "shortcut = false"), encoding="utf-8")
        client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()   # read again
        assert client.get("/api/plugins").json()["plugins"][0]["manifest"]["contributions"]["file_actions"]
        a = client.get("/api/plugin-keys").json()
        assert a["dropped"] == [] and [k["key"] for k in a["keys"]] == ["Ctrl+Shift+F"]
        assert [k["key"] for k in cfg.plugin_keys()] == ["Ctrl+Shift+F"]
    finally:
        state.close()


def test_without_plugins_nothing_is_dropped(cfg):
    cfg.set_plugin_keys([{"plugin": "lbd-demo", "function": FIT, "key": "Ctrl+Shift+F"}])
    client, state = _viewer(cfg, [], plugins=False)
    try:
        assert client.get("/api/plugin-keys").json()["keys"][0]["key"] == "Ctrl+Shift+F"
    finally:
        state.close()


def test_a_wrong_setting_is_set_aside_with_a_note(cfg):
    data = json.loads(cfg.settings_path.read_text(encoding="utf-8")) if cfg.settings_path.exists() else {}
    data["plugins"] = {"debug": [], "keys": [{"plugin": "lbd-demo", "function": FIT, "key": "K"}]}
    cfg.settings_path.write_text(json.dumps(data), encoding="utf-8")
    assert cfg.plugin_keys() == []
    assert any("no plugin function has a key" in p for p in cfg.problems())
    cfg.settings()                                                              # settings.json is still read
    with pytest.raises(ConfigError):
        cfg.set_plugin_keys([{"plugin": "lbd-demo", "function": FIT, "key": "Ctrl+K"},
                             {"plugin": "lbd-demo", "function": "actions/count_files", "key": "Ctrl+K"}])


@pytest.mark.parametrize("key,ok", [("Ctrl+K", True), ("Alt+F5", True), ("Ctrl+Alt+Shift+Meta+ArrowUp", True),
                                    ("Meta+,", True), ("Ctrl+Num 5", True), ("Shift+K", False), ("Ctrl", False),
                                    ("Alt+Ctrl+K", False), (None, False)])
def test_the_keys_form(key, ok):
    assert plugin_key_ok(key) is ok


def test_open_a_file_offers_data_files_first_then_what_readers_open(viewer):
    _, state = viewer
    kinds = open_file_kinds(state)
    assert kinds[0] == ("LBD data files", ["*.lbd", "*.lbd.writing"])
    assert ("Demo text table (LBD Demo)", ["*.demo.txt", "*.demo"]) in kinds
    state.plugins.turn_off("lbd-demo")                                         # only plugins that are on
    assert open_file_kinds(state) == [("LBD data files", ["*.lbd", "*.lbd.writing"])]
