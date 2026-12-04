"""Plan 30d step 2b: the routes behind Settings → Plugins and ☰ → Plugins: a project folder read
before it is added (nothing added, nothing run), Check, the crash question asked again after
Don't ask again, Start without plugins (as --no-plugins, for the rest of the run), and the folder
dialog for a plugin's project folder."""

import shutil

from lbd_viewer import server

from test_plugin_routes import HELLO, _plugin, viewer  # noqa: F401  (the fixture)


def _copy(tmp_path, marker=None):
    """A copy of lbd-hello; with `marker`, importing its package would write that file."""
    project = tmp_path / "lbd-hello"
    shutil.copytree(HELLO, project, ignore=shutil.ignore_patterns("__pycache__"))
    if marker is not None:
        init = project / "src" / "lbd_hello" / "__init__.py"
        init.write_text(init.read_text(encoding="utf-8") + f"\nopen({str(marker)!r}, 'w').close()\n", encoding="utf-8")
    return project


def test_a_folder_is_read_before_it_is_added_and_nothing_of_it_runs(viewer, tmp_path):
    client, state, events, hosts, _ = viewer
    marker = tmp_path / "imported"
    project = _copy(tmp_path, marker)
    r = client.post("/api/plugins/preview", json={"path": str(project)})
    assert r.status_code == 200, r.text
    [hello] = r.json()["plugins"]
    assert r.json()["folder"] == str(project.resolve())
    assert (hello["id"], hello["name"], hello["usable"], hello["error"]) == ("lbd-hello", "Hello", True, None)
    assert hello["manifest"]["contributions"]["commands"][0]["name"] == "hello"
    assert client.get("/api/plugins").json()["plugins"] == []          # nothing added
    assert not [e for e in events if e[0] == "plugins_changed"] and not hosts and not marker.exists()  # nothing told, nothing run

    client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
    assert _plugin(client, "lbd-hello")["on"] is False and not marker.exists()   # added: off, still not run
    r = client.post("/api/plugins/preview", json={"path": str(project)})
    assert r.status_code == 409 and "added already" in r.json()["detail"]


def test_the_preview_refuses_what_add_refuses(viewer, tmp_path):
    client, *_ = viewer
    assert client.post("/api/plugins/preview", json={"path": str(tmp_path / "none")}).status_code == 404
    (tmp_path / "x.txt").write_bytes(b"")               # a wheel or bundle is added too (30f: test_plugin_install.py)
    r = client.post("/api/plugins/preview", json={"path": str(tmp_path / "x.txt")})
    assert r.status_code == 400 and "project folder" in r.json()["detail"]
    r = client.post("/api/plugins/preview", json={"path": str(tmp_path)})
    assert r.status_code == 400 and "not a plugin project" in r.json()["detail"]


def test_check_reads_the_plugin_again(viewer, tmp_path):
    client, state, events, *_ = viewer
    project = _copy(tmp_path)
    client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
    r = client.post("/api/plugins/lbd-hello/check").json()
    assert (r["usable"], r["problems"], r["on"]) == (True, [], False)
    before = client.get("/api/plugins").json()["revision"]
    manifest = project / "src" / "lbd_hello" / "lbd-plugin.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("lbd_plugin_api = 1", "lbd_plugin_api = 99"), encoding="utf-8")
    r = client.post("/api/plugins/lbd-hello/check").json()
    assert r["usable"] is False and len(r["problems"]) == 1 and "lbd-hello" in r["problems"][0]
    assert r["revision"] == before + 1 and events[-1] == ("plugins_changed", {"revision": before + 1})
    assert _plugin(client, "lbd-hello")["error"] == r["problems"][0]      # every page sees it as it is now
    assert client.post("/api/plugins/nothing/check").status_code == 404


def test_dont_ask_again_is_undone(viewer):
    client, state, events, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(HELLO)}).raise_for_status()
    state.plugins.state.set_muted("lbd-hello", True)                   # as the crash question's answer does
    assert _plugin(client, "lbd-hello")["muted"] is True
    r = client.post("/api/plugins/lbd-hello/mute", json={"muted": False})
    assert r.status_code == 200 and r.json()["muted"] is False
    assert _plugin(client, "lbd-hello")["muted"] is False and events[-1][0] == "plugins_changed"
    assert client.post("/api/plugins/lbd-hello/mute", json={}).status_code == 422


def test_start_without_plugins_is_no_plugins_for_the_rest_of_the_run(viewer):
    client, state, events, hosts, make = viewer
    make(dev_folders=[HELLO])
    call = {"kind": "commands", "name": "hello"}
    assert client.post("/api/plugins/lbd-hello/call", json=call).status_code == 200
    r = client.post("/api/plugins/start-without")
    assert r.status_code == 200 and r.json()["enabled"] is False
    assert hosts[0].closed                                              # every plugin's process ends
    assert events[-1] == ("plugins_changed", {"revision": r.json()["revision"]})
    listing = client.get("/api/plugins").json()
    assert listing["enabled"] is False and listing["plugins"] == []
    r = client.post("/api/plugins/lbd-hello/call", json=call)
    assert r.status_code == 409 and "Start without plugins" in r.json()["detail"]
    assert len(hosts) == 1                                              # no new host was made
    assert client.post("/api/plugins/start-without").json()["enabled"] is False   # again: nothing more to do
    assert not state.plugins.state.is_on("lbd-hello")                   # (a --plugin-dev one: never kept on)


def test_the_folder_dialog_for_a_plugin(viewer, monkeypatch):
    client, *_ = viewer
    asked = []
    monkeypatch.setattr(server, "native_folder_dialog", lambda title="": asked.append(title) or str(HELLO))
    assert client.post("/api/plugins/pick-folder").json() == {"path": str(HELLO)}
    assert asked == ["Choose a plugin's project folder"]
