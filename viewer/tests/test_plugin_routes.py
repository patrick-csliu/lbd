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
        self.closed = False

    def new_call_id(self):
        """A call's number (the page's Stop, a long call's job: plugin_jobs.py)."""
        self.issued = getattr(self, "issued", 0) + 1
        return self.issued

    def call(self, plugin_id, contribution, args, arrays, limit, on_progress, call_id=None):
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

    def load(self, plugin_id):
        """LBD's check call: the modules of the plugin's functions imported afresh, none called."""
        self.loaded = getattr(self, "loaded", []) + [plugin_id]
        found = self.plugins.get_on(plugin_id)
        contributions = found.manifest.contributions
        modules = {c.function.partition(":")[0] for kind in type(contributions).model_fields
                   for c in getattr(contributions, kind) if isinstance(getattr(c, "function", None), str)}
        tops = {m.split(".")[0] for m in modules}

        def forget():                                   # this process isn't the plugin's: nothing of it stays
            for name in [m for m in sys.modules if m.split(".")[0] in tops]:
                sys.modules.pop(name)

        forget()
        sys.path.insert(0, str(found.path_entry))
        try:
            for module in sorted(modules):
                try:
                    importlib.import_module(module)
                except Exception as e:                  # as the real host says it: the plugin's own failure
                    from lbd_viewer.plugin_host import PluginFailure

                    raise PluginFailure(f"{found.name} {found.version} failed to load: {e}", kind="load",
                                        plugin=found.id, name=found.name, version=found.version,
                                        title=module) from None
        finally:
            sys.path.remove(str(found.path_entry))
            forget()
        return len(modules)

    def stop(self, call_id):
        pass

    def end(self, plugin_id):
        self.ended.append(plugin_id)

    def close(self):
        self.closed = True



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
    assert client.get("/api/plugins").json() == {"enabled": True, "revision": 0, "plugins": [], "problems": []}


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
    assert events[-1] == ("plugins_changed", {"revision": before + 2})     # every page reads them again (plan 30d)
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
    assert r.json()["problems"] == ["name should have at least 1 character",
                                    "'colour' isn't a setting of Hello (its settings: name)"]
    assert client.get("/api/plugins/lbd-hello/settings").json() == {
        "values": {"name": "world"}, "notes": [],
        "schema": {"name": {"type": "string", "title": "Name to greet", "minLength": 1, "default": "world"}}}


def test_an_analysis_isnt_called_by_a_page_or_a_screen(viewer):
    """Plan 30h, finding 5: an analysis needs the data Explore gives it, which the one call route
    (a page, a screen's lbd.call) can't: refused in LBD's words, with where to run it; nothing runs,
    and nothing is the plugin's fault."""
    client, state, events, hosts, _ = viewer
    client.post("/api/plugins/add", json={"path": str(DEMO)})
    client.post("/api/plugins/lbd-demo/on")
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "analyses", "name": "peak_fit",
                                                         "args": {"background": "linear"}})
    assert r.status_code == 400 and r.json()["cause"] == "your action" and "plugin" not in r.json()
    assert r.json()["detail"] == ("LBD Demo's Demo peak fit (analyses) isn't called this way: LBD runs it from "
                                  "Explore → Processing → Analysis, with the data shown there; use that instead")
    assert hosts == [] or hosts[0].calls == []                    # nothing ran
    assert LIMITS["analyses"] == 30 and LIMITS["commands"] is None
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
    (tmp_path / "x.txt").write_bytes(b"")               # a wheel or bundle is added too (30f: test_plugin_install.py)
    r = client.post("/api/plugins/add", json={"path": str(tmp_path / "x.txt")})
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
    # where to get it, for the words where it is missing (plan 35 §19a): pyproject's [project.urls] Homepage
    assert plugins[0]["metadata"]["homepage"] == "https://example.org/lbd-demo"
    assert plugins[0]["manifest"]["contributions"]["plot_types"][0]["fallback"] == "curve"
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


# ---- the host review's findings (plan 30c, p30-1fix) ----------------------------------------------


def test_a_project_folder_in_a_data_folder_is_never_added_or_loaded(viewer, data_dir, tmp_path):
    client, state, events, hosts, make = viewer
    inside = data_dir / "lbd-hello"
    shutil.copytree(HELLO, inside)
    r = client.post("/api/plugins/add", json={"path": str(inside)})
    assert r.status_code == 400 and "LBD never loads a plugin from a data folder" in r.json()["detail"]
    assert state.plugins.state.added_folders() == []
    # added before its folder became a data folder (or given with --plugin-dev): listed, never read
    outside = tmp_path / "later" / "hello-project"
    shutil.copytree(HELLO, outside)
    client.post("/api/plugins/add", json={"path": str(outside)}).raise_for_status()
    client.post("/api/roots", json={"path": str(tmp_path / "later")}).raise_for_status()
    make(dev_folders=[inside])
    listed = client.get("/api/plugins").json()["plugins"]
    assert [p["usable"] for p in listed] == [False, False] and all("data folder" in p["error"] for p in listed)
    assert all(p["manifest"] is None for p in listed)
    assert client.post(f"/api/plugins/{listed[0]['id']}/on").status_code == 409


def test_an_added_plugin_whose_files_change_is_turned_off(viewer, tmp_path):
    client, state, events, hosts, make = viewer
    project = tmp_path / "lbd-hello"
    shutil.copytree(HELLO, project, ignore=shutil.ignore_patterns("__pycache__"))
    client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert "lbd_hello/commands.py" in "".join(state.plugins.state.entry("lbd-hello")["sha256"])
    code = project / "src" / "lbd_hello" / "commands.py"
    code.write_text(code.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    # before its process starts: refused, and off
    with pytest.raises(Exception, match="was turned off: its files changed since it was turned on"):
        state.plugins.check_before_start(state.plugins.get("lbd-hello"))
    hello = _plugin(client, "lbd-hello")
    assert hello["on"] is False and hello["changed"] == ["src/lbd_hello/commands.py (changed)"]
    # turned on again: on, and found so at the next start
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    make()
    assert _plugin(client, "lbd-hello")["on"] is True


def test_a_kind_that_isnt_one_is_refused_not_a_bug(viewer):
    client, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(HELLO)})
    client.post("/api/plugins/lbd-hello/on")
    for kind in ("model_fields", "items", "__class__"):
        r = client.post("/api/plugins/lbd-hello/call", json={"kind": kind, "name": "hello"})
        assert r.status_code == 400 and "isn't a kind of contribution" in r.json()["detail"], r.text


def test_state_problems_are_listed(viewer):
    client, state, events, hosts, make = viewer
    folder = state.plugins.folder
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "state.json").write_text('{"lbd_plugin_state": 1, "plugins": {"lbd-hello": {"on": "yes"}}}',
                                       encoding="utf-8")
    make()
    problems = client.get("/api/plugins").json()["problems"]
    assert len(problems) == 1 and "the entry of lbd-hello ('on' should be true or false" in problems[0]


def test_removing_never_reaches_outside_the_plugin_folder_and_a_gone_folder_is_fine(viewer, tmp_path):
    from types import SimpleNamespace

    from lbd_viewer.plugin_state import PluginRefused

    client, state, *_ = viewer
    plugins = state.plugins
    keep = plugins.folder.parent / "keep.txt"
    plugins.folder.mkdir(parents=True, exist_ok=True)
    keep.write_text("mine")
    with pytest.raises(PluginRefused, match="isn't a folder in LBD's plugin folder") as e:
        plugins._move_folder_aside(SimpleNamespace(id="..", name="Odd"))
    assert keep.exists() and plugins.folder.is_dir() and e.value.status == 409
    plugins._move_folder_aside(SimpleNamespace(id="lbd-gone", name="Gone"))     # nothing there: nothing to do


def test_a_plugin_that_is_off_is_never_found_by_the_host_and_close_ends_the_host(viewer):
    client, state, events, hosts, make = viewer
    from lbd_viewer.plugin_state import PluginRefused

    client.post("/api/plugins/add", json={"path": str(HELLO)})
    with pytest.raises(PluginRefused, match="is off") as e:
        state.plugins.get_on("lbd-hello")
    assert e.value.status == 409
    client.post("/api/plugins/lbd-hello/on")
    assert state.plugins.get_on("lbd-hello").id == "lbd-hello"
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).raise_for_status()
    state.plugins.close()
    assert hosts[0].closed


def test_the_pages_are_told_by_the_long_poll_and_only_the_newest_change_waits(cfg, data_dir):
    """Plan 30d (2a): on, off and a saved setting each send "plugins_changed" with the list's
    revision; a page that hasn't read them gets only the newest (its store reads the list again)."""
    state = AppState(cfg, token="t")
    state.plugins = Plugins(cfg.dir, environment=False, dev_folders=[DEMO],
                            on_change=lambda r: state.pages.broadcast("plugins_changed", revision=r))
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    try:
        page = client.post("/api/pages").json()["page"]
        client.get(f"/api/pages/{page}/next", params={"wait": 0}).raise_for_status()
        client.post("/api/plugins/lbd-demo/off").raise_for_status()
        client.put("/api/plugins/lbd-demo/settings", json={"values": {"decimals": 6}}).raise_for_status()
        client.post("/api/plugins/lbd-demo/on").raise_for_status()
        after, events = 0, []
        while True:
            command = client.get(f"/api/pages/{page}/next", params={"wait": 0, "after": after}).json()
            if not command:
                break
            after = command["id"]
            if command["kind"] == "event":
                events.append(command["data"])
        revision = client.get("/api/plugins").json()["revision"]
        assert events == [{"event": "plugins_changed", "revision": revision}] and revision >= 3
    finally:
        state.close()


# ---- the second review's findings (plan 30c, p30-1fix2) -------------------------------------------


def test_a_plugin_whose_folder_becomes_a_data_folder_is_found_so_and_its_processes_end(viewer, tmp_path):
    client, state, events, hosts, make = viewer
    project = tmp_path / "later" / "lbd-hello"
    shutil.copytree(HELLO, project, ignore=shutil.ignore_patterns("__pycache__"))
    client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).status_code == 200
    client.post("/api/roots", json={"path": str(tmp_path / "later")}).raise_for_status()    # the same viewer
    listed = client.get("/api/plugins").json()["plugins"]
    assert [(p["usable"], "data folder" in (p["error"] or "")) for p in listed] == [(False, True)]
    assert hosts[-1].ended == ["lbd-hello"]
    r = client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
    assert r.status_code in (404, 409)


def test_a_changed_file_found_before_a_start_ends_the_plugins_processes(viewer, tmp_path):
    client, state, events, hosts, make = viewer
    project = tmp_path / "lbd-hello"
    shutil.copytree(HELLO, project, ignore=shutil.ignore_patterns("__pycache__"))
    client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).raise_for_status()
    code = project / "src" / "lbd_hello" / "commands.py"
    code.write_text(code.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    with pytest.raises(Exception, match="was turned off: its files changed"):
        state.plugins.check_before_start(state.plugins.get("lbd-hello"))
    assert hosts[-1].ended == ["lbd-hello"]
