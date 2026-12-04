"""Plan 30 step 1c: the plugin routes over HTTP: the list and its revision, on and off, settings,
the page's generic call (through a fake plugin host until the real one, plan 30 1b, is merged),
adding a development folder, removing, --no-plugins, never from data folders."""

import importlib
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lbd.plugins import Context
from lbd_viewer.plugin_host import DEFAULT, LIMITS
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app

REPO = Path(__file__).resolve().parents[2]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"
DEMO = REPO / "tests" / "plugins" / "lbd-demo"
sys.path.insert(0, str(REPO / "languages" / "python" / "tests"))
from plugins_helpers import install_copy  # noqa: E402


class FakeHost:
    """The plugin host's interface (plan 30 1b: call, stop, end). It runs the function in this
    process, which the real host never does: only for these tests of the routes."""

    def __init__(self, plugins):
        self.plugins = plugins
        self.calls = []
        self.ended = []

    def call(self, plugin_id, contribution, args, arrays, limit, on_progress):
        self.calls.append((plugin_id, contribution, args, arrays, limit))
        found = self.plugins.get(plugin_id)
        kind, name = contribution.split("/")
        ref = found.manifest.contribution(kind, name).function
        if kind != "commands":
            return {"recorded": True}
        module, _, attr = ref.partition(":")
        sys.path.insert(0, str(found.path_entry))
        try:
            fn = getattr(importlib.import_module(module), attr)
        finally:
            sys.path.remove(str(found.path_entry))
        ctx = Context(plugin_id=plugin_id, plugin_version=found.version, lbd_version="test",
                      settings=args["settings"])
        return {"value": fn(ctx=ctx, **args["parameters"])}

    def stop(self, call_id):
        pass

    def end(self, plugin_id):
        self.ended.append(plugin_id)


@pytest.fixture()
def viewer(cfg, data_dir):
    state = AppState(cfg, token="t")
    events = []
    state.pages.broadcast = lambda event, **data: events.append((event, data))
    hosts = []

    def make(**kw):
        kw.setdefault("environment", False)
        state.plugins = Plugins(cfg.dir, host_factory=lambda p: hosts.append(FakeHost(p)) or hosts[-1],
                                data_folders=lambda: cfg.settings()["roots"],
                                on_change=lambda r: state.pages.broadcast("plugins_changed", revision=r), **kw)
        return state.plugins

    make()
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state, events, hosts, make
    state.close()
    for name in ("lbd_hello", "lbd_hello.commands"):
        sys.modules.pop(name, None)


def _plugin(client, pid):
    return next(p for p in client.get("/api/plugins").json()["plugins"] if p["id"] == pid)


def test_nothing_is_listed_without_plugins(viewer):
    client, *_ = viewer
    assert client.get("/api/plugins").json() == {"enabled": True, "revision": 0, "plugins": []}


def test_the_routes_need_the_token(viewer):
    client, *_ = viewer
    assert client.get("/api/plugins", headers={"X-LBD-Token": "wrong"}).status_code == 403


def test_hello_added_turned_on_called_with_its_setting_and_off(viewer):
    client, state, events, hosts, _ = viewer
    r = client.post("/api/plugins/add", json={"path": str(HELLO)})
    assert r.status_code == 200 and r.json()["added"] == ["lbd-hello"]
    hello = _plugin(client, "lbd-hello")
    assert hello["on"] is False and hello["usable"] and hello["source"] == "development" and not hello["plugin_dev"]
    assert hello["manifest"]["declares"]["network"]["uses"] is True
    assert hello["manifest"]["contributions"]["commands"][0]["name"] == "hello"
    call = {"kind": "commands", "name": "hello"}
    r = client.post("/api/plugins/lbd-hello/call", json=call)
    assert r.status_code == 409 and "turn it on first" in r.json()["detail"] and not hosts   # off: nothing runs

    before = client.get("/api/plugins").json()["revision"]
    assert client.post("/api/plugins/lbd-hello/on").json()["on"] is True
    assert client.get("/api/plugins").json()["revision"] == before + 1
    assert events[-1] == ("plugins_changed", {"revision": before + 1})
    assert client.post("/api/plugins/lbd-hello/call", json=call).json() == {"result": {"value": "Hello, world!"}}

    assert client.put("/api/plugins/lbd-hello/settings", json={"values": {"name": "Ada"}}).json()["values"] == {"name": "Ada"}
    assert client.get("/api/plugins/lbd-hello/settings").json()["values"] == {"name": "Ada"}
    assert client.post("/api/plugins/lbd-hello/call", json=call).json()["result"]["value"] == "Hello, Ada!"
    [(_, contribution, args, arrays, limit)] = hosts[0].calls[-1:]
    assert contribution == "commands/hello" and args == {"parameters": {}, "settings": {"name": "Ada"}}
    assert arrays == {} and limit is DEFAULT                    # the kind's limit, chosen by the host (a command: none)

    assert client.post("/api/plugins/lbd-hello/off").json()["on"] is False
    assert hosts[0].ended == ["lbd-hello"]                      # off ends its process
    assert client.post("/api/plugins/lbd-hello/call", json=call).status_code == 409


def test_on_is_remembered_by_the_next_viewer(viewer):
    client, state, events, hosts, make = viewer
    client.post("/api/plugins/add", json={"path": str(HELLO)})
    client.post("/api/plugins/lbd-hello/on")
    make()                                                       # a new start
    assert _plugin(client, "lbd-hello")["on"] is True


def test_a_wrong_setting_is_refused_with_its_name(viewer):
    client, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(HELLO)})
    r = client.put("/api/plugins/lbd-hello/settings", json={"values": {"name": "", "colour": 1}})
    assert r.status_code == 400 and r.json()["cause"] == "your action"
    assert r.json()["problems"] == ["name should have at least 1 characters",
                                    "'colour' isn't a setting of Hello (its settings: name)"]
    assert client.get("/api/plugins/lbd-hello/settings").json() == {
        "values": {"name": "world"}, "notes": [],
        "schema": {"name": {"type": "string", "title": "Name to greet", "minLength": 1, "default": "world"}}}


def test_an_analysis_gets_its_parameters_and_no_settings(viewer):
    client, state, events, hosts, _ = viewer
    client.post("/api/plugins/add", json={"path": str(DEMO)})
    client.post("/api/plugins/lbd-demo/on")
    client.put("/api/plugins/lbd-demo/settings", json={"values": {"decimals": 7}})
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "analyses", "name": "peak_fit",
                                                         "args": {"background": "linear"}})
    assert r.status_code == 200
    [(pid, contribution, args, _, limit)] = hosts[0].calls
    assert (pid, contribution, limit) == ("lbd-demo", "analyses/peak_fit", DEFAULT)
    assert LIMITS["analyses"] == 30 and LIMITS["commands"] is None
    assert args == {"parameters": {"background": "linear", "fit_range": None}, "settings": {}}
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "analyses", "name": "peak_fit",
                                                         "args": {"background": "cubic", "order": 2}})
    assert r.status_code == 400 and len(r.json()["problems"]) == 2 and "'order' isn't a parameter" in r.json()["detail"]
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "analyses", "name": "nothing"})
    assert r.status_code == 404


def test_unknown_plugins_are_not_found(viewer):
    client, *_ = viewer
    for r in (client.post("/api/plugins/lbd-nope/on"), client.get("/api/plugins/lbd-nope/settings"),
              client.post("/api/plugins/lbd-nope/call", json={"kind": "commands", "name": "x"}),
              client.delete("/api/plugins/lbd-nope")):
        assert r.status_code == 404 and "no plugin 'lbd-nope'" in r.json()["detail"]


def test_adding_refuses_what_isnt_a_plugin_project(viewer, tmp_path):
    client, *_ = viewer
    assert client.post("/api/plugins/add", json={"path": str(tmp_path / "none")}).status_code == 404
    (tmp_path / "x.whl").write_bytes(b"")
    r = client.post("/api/plugins/add", json={"path": str(tmp_path / "x.whl")})
    assert r.status_code == 400 and "project folder" in r.json()["detail"]
    r = client.post("/api/plugins/add", json={"path": str(tmp_path)})
    assert r.status_code == 400 and "not a plugin project" in r.json()["detail"]
    client.post("/api/plugins/add", json={"path": str(HELLO)}).raise_for_status()
    assert client.post("/api/plugins/add", json={"path": str(HELLO)}).status_code == 409


def test_removing_an_added_folder_forgets_it(viewer):
    client, state, events, hosts, _ = viewer
    client.post("/api/plugins/add", json={"path": str(HELLO)})
    client.post("/api/plugins/lbd-hello/on")
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
    assert client.delete("/api/plugins/lbd-hello").json()["removed"] == "lbd-hello"
    assert hosts[0].ended == ["lbd-hello"]
    assert client.get("/api/plugins").json()["plugins"] == []
    assert HELLO.is_dir()                                         # the project folder itself stays


def test_removing_a_plugin_in_the_plugin_folder_deletes_it(viewer):
    client, state, *_ = viewer
    install_copy(HELLO, state.plugins.folder / "lbd-hello" / "0.1.0")
    assert _plugin(client, "lbd-hello")["source"] == "folder"
    client.delete("/api/plugins/lbd-hello").raise_for_status()
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_changed_file_turns_it_off_at_the_next_start(viewer):
    client, state, events, hosts, make = viewer
    install_copy(HELLO, state.plugins.folder / "lbd-hello" / "0.1.0")
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    (state.plugins.folder / "lbd-hello" / "0.1.0" / "lbd_hello" / "commands.py").write_text("x = 1\n", encoding="utf-8")
    make()
    hello = _plugin(client, "lbd-hello")
    assert hello["on"] is False and hello["changed"] == ["lbd_hello/commands.py (changed)"]
    assert events[-1][0] == "plugins_changed"


def test_plugin_dev_plugins_are_on_and_marked(viewer):
    client, state, events, hosts, make = viewer
    make(dev_folders=[HELLO, DEMO])                               # --plugin-dev twice
    plugins = client.get("/api/plugins").json()["plugins"]
    assert [(p["id"], p["on"], p["plugin_dev"]) for p in plugins] == [("lbd-demo", True, True), ("lbd-hello", True, True)]
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).json()["result"]["value"] == "Hello, world!"
    client.post("/api/plugins/lbd-hello/off")                     # off for this run only
    assert _plugin(client, "lbd-hello")["on"] is False and not state.plugins.state.is_on("lbd-hello")
    assert client.delete("/api/plugins/lbd-hello").status_code == 409


def test_no_plugins_lists_none_and_refuses_the_rest(viewer):
    client, state, events, hosts, make = viewer
    make(enabled=False, dev_folders=[HELLO])
    assert client.get("/api/plugins").json() == {"enabled": False, "revision": 0, "plugins": []}
    for r in (client.post("/api/plugins/lbd-hello/on"), client.post("/api/plugins/add", json={"path": str(HELLO)}),
              client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})):
        assert r.status_code == 409 and "--no-plugins" in r.json()["detail"]
    assert not hosts and not (state.plugins.folder / "state.json").exists()


def test_the_env_variable_turns_plugins_off(viewer, monkeypatch):
    client, state, events, hosts, make = viewer
    monkeypatch.setenv("LBD_NO_PLUGINS", "1")
    make(dev_folders=[HELLO])
    assert client.get("/api/plugins").json()["enabled"] is False


def test_a_plugin_in_a_data_folder_is_never_found(viewer, data_dir, monkeypatch):
    """A data folder can't bring a plugin: not as an installed package on sys.path, not as a
    project folder, not as LBD's plugin folder layout."""
    client, state, events, hosts, make = viewer
    install_copy(HELLO, data_dir / "site")                         # an installed copy (with its .dist-info)
    shutil.copytree(HELLO, data_dir / "lbd-hello")                 # a project folder
    install_copy(HELLO, data_dir / "plugins" / "lbd-hello" / "0.1.0")
    monkeypatch.syspath_prepend(str(data_dir / "site"))
    monkeypatch.chdir(data_dir)
    make(environment=True)
    assert "lbd-hello" not in [p["id"] for p in client.get("/api/plugins").json()["plugins"]]
    # the same copy outside a data folder is found: the test would see it
    monkeypatch.setattr(state.plugins, "data_folders", lambda: [])
    monkeypatch.chdir(REPO)
    state.plugins._found = None
    assert "lbd-hello" in [p["id"] for p in client.get("/api/plugins").json()["plugins"]]
