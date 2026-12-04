"""Plan 30f step 1: adding a plugin from a wheel or a folder of wheels into LBD's plugin folder
(`<local data>/plugins/<id>/<version>/`): read before anything is added, nothing of it run, off
until turned on, its files checked (a changed file turns it off); a wheel that can't be trusted
or used is refused with the reason, and nothing is written outside the plugin's folder."""

import zipfile

import pytest

from lbd_viewer import plugin_install
from plugin_wheels import HELLO, plugin_wheel, write_wheel

from test_plugin_routes import _plugin, viewer  # noqa: F401  (the fixture)


def _hello_wheel(tmp_path, **kw):
    return plugin_wheel(HELLO, tmp_path / "wheels", **kw)


def _with_marker(tmp_path, marker):
    """lbd-hello's wheel whose package, if imported, would write `marker`."""
    init = (HELLO / "src" / "lbd_hello" / "__init__.py").read_text(encoding="utf-8")
    return _hello_wheel(tmp_path, change={"__init__.py": init + f"\nopen({str(marker)!r}, 'w').close()\n"})


def test_a_wheel_is_shown_first_then_added_off_and_nothing_of_it_runs(viewer, tmp_path):
    client, state, events, hosts, _ = viewer
    marker = tmp_path / "imported"
    wheel = _with_marker(tmp_path, marker)
    r = client.post("/api/plugins/preview", json={"path": str(wheel)})
    assert r.status_code == 200, r.text
    shown = r.json()
    assert shown["kind"] == "wheel" and shown["folder"] == str(wheel.resolve())
    [hello] = shown["plugins"]
    assert (hello["id"], hello["name"], hello["version"], hello["usable"], hello["error"]) == \
        ("lbd-hello", "Hello", "0.1.0", True, None)
    assert hello["packages"] == [] and hello["update_from"] is None
    assert hello["manifest"]["contributions"]["commands"][0]["name"] == "hello"
    assert client.get("/api/plugins").json()["plugins"] == []                 # nothing added
    plugins = state.plugins.folder
    assert not (plugins / "lbd-hello").exists() and not list((plugins.parent / "plugin-staging").glob("*"))

    r = client.post("/api/plugins/add", json={"path": str(wheel), "packages": {"lbd-hello": []}})
    assert r.status_code == 200, r.text
    assert r.json()["added"] == ["lbd-hello"] and r.json()["refused"] == []
    listed = _plugin(client, "lbd-hello")
    assert (listed["on"], listed["usable"], listed["source"]) == (False, True, "folder")
    assert (plugins / "lbd-hello" / "0.1.0" / "lbd_hello" / "lbd-plugin.toml").is_file()
    assert (plugins / "lbd-hello" / "0.1.0" / "lbd_hello-0.1.0.dist-info" / "INSTALLER").read_text() == "lbd\n"
    assert not marker.exists() and not hosts                                    # nothing of it ran
    assert ("plugins_changed", {"revision": r.json()["revision"]}) in events
    assert wheel.is_file()                                                      # the file given stays


def test_turned_on_its_files_are_hashed_and_a_changed_file_turns_it_off(viewer, tmp_path):
    client, state, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    entry = state.plugins.state.entry("lbd-hello")
    assert entry["source"] == "folder" and entry["version"] == "0.1.0"
    assert "lbd_hello/commands.py" in entry["sha256"] and "lbd_hello-0.1.0.dist-info/RECORD" in entry["sha256"]
    code = state.plugins.folder / "lbd-hello" / "0.1.0" / "lbd_hello" / "commands.py"
    code.write_text(code.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    state.plugins.check("lbd-hello")
    listed = _plugin(client, "lbd-hello")
    assert listed["on"] is False and listed["changed"] == ["lbd_hello/commands.py (changed)"]


def test_a_folder_of_wheels_is_copied_and_a_project_folder_is_still_added_for_development(viewer, tmp_path):
    client, state, *_ = viewer
    folder = tmp_path / "unpacked"
    plugin_wheel(HELLO, folder)
    r = client.post("/api/plugins/preview", json={"path": str(folder)})
    assert r.status_code == 200 and r.json()["kind"] == "unpacked bundle"
    client.post("/api/plugins/add", json={"path": str(folder)}).raise_for_status()
    assert _plugin(client, "lbd-hello")["source"] == "folder"
    assert list(folder.glob("*.whl"))                                           # the folder stays as it was
    r = client.post("/api/plugins/preview", json={"path": str(HELLO)})
    assert r.json()["kind"] == "project"


def test_the_same_or_an_older_version_is_refused(viewer, tmp_path):
    client, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path, version="0.2.0"))}).raise_for_status()
    for version, words in (("0.2.0", "is the same version"), ("0.1.0", "is an older version")):
        wheel = plugin_wheel(HELLO, tmp_path / version, version=version)
        [shown] = client.post("/api/plugins/preview", json={"path": str(wheel)}).json()["plugins"]
        assert not shown["usable"] and words in shown["error"] and "remove Hello first" in shown["error"]
        r = client.post("/api/plugins/add", json={"path": str(wheel)})
        assert r.status_code == 409 and words in r.json()["detail"] and r.json()["cause"] == "a plugin"
    assert _plugin(client, "lbd-hello")["version"] == "0.2.0"


def test_a_wheel_with_a_name_outside_its_folder_is_refused_whole(viewer, tmp_path):
    client, state, *_ = viewer
    escape = tmp_path / "escaped.py"
    for name in ("../escaped.py", "/abs/escaped.py", "C:/escaped.py", "lbd_hello/..\\..\\escaped.py"):
        wheel = write_wheel(tmp_path / "bad", "lbd-hello", "0.1.0", {"lbd_hello/__init__.py": b""},
                            entry_points={"lbd-hello": "lbd_hello:lbd-plugin.toml"}, extra_entries={name: b"x"})
        r = client.post("/api/plugins/preview", json={"path": str(wheel)})
        assert r.status_code == 400 and "outside its folder" in r.json()["detail"], (name, r.text)
        assert client.post("/api/plugins/add", json={"path": str(wheel)}).status_code == 400
    assert not escape.exists() and not (state.plugins.folder / "lbd-hello").exists()


def test_a_changed_file_in_a_wheel_is_refused(viewer, tmp_path):
    client, state, *_ = viewer
    wheel = _hello_wheel(tmp_path)
    damaged = tmp_path / "damaged" / wheel.name
    damaged.parent.mkdir()
    with zipfile.ZipFile(wheel) as src, zipfile.ZipFile(damaged, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            dst.writestr(info, data + b"# changed\n" if info.filename.endswith("commands.py") else data)
    r = client.post("/api/plugins/add", json={"path": str(damaged)})
    assert r.status_code == 400 and "doesn't match its checksum" in r.json()["detail"]
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_wheel_for_another_python_or_no_plugin_is_refused_with_the_reason(viewer, tmp_path):
    client, *_ = viewer
    other = _hello_wheel(tmp_path, tag="cp27-cp27m-win32")
    [shown] = client.post("/api/plugins/preview", json={"path": str(other)}).json()["plugins"]
    assert not shown["usable"] and "cp27-cp27m-win32" in shown["error"] and "can't use" in shown["error"]
    plain = write_wheel(tmp_path / "plain", "helper", "1.0", {"helper/__init__.py": b""})
    r = client.post("/api/plugins/preview", json={"path": str(plain)})
    assert r.status_code == 400 and "holds no LBD plugin" in r.json()["detail"]
    (tmp_path / "x.whl").write_bytes(b"")
    r = client.post("/api/plugins/preview", json={"path": str(tmp_path / "x.whl")})
    assert r.status_code == 400 and "isn't a wheel's name" in r.json()["detail"]
    (tmp_path / "notes.txt").write_text("x")
    r = client.post("/api/plugins/preview", json={"path": str(tmp_path / "notes.txt")})
    assert r.status_code == 400 and "isn't a plugin" in r.json()["detail"]


@pytest.mark.parametrize("name, safe", [
    ("pkg/mod.py", True), ("pkg/./mod.py", True), ("../x", False), ("pkg/../../x", False), ("/x", False),
    ("C:/x", False), ("pkg\\x", False), ("", False),
])
def test_zip_entries_are_checked(name, safe):
    assert (plugin_install.safe_member(name) is not None) is safe


# ---- step 5: updates only when a newer version is added (B12)


def test_a_newer_version_replaces_the_old_one_and_keeps_its_settings(viewer, tmp_path):
    client, state, events, hosts, _ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    client.put("/api/plugins/lbd-hello/settings", json={"values": {"name": "Ann"}}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).raise_for_status()

    newer = plugin_wheel(HELLO, tmp_path / "new", version="0.2.0")
    [shown] = client.post("/api/plugins/preview", json={"path": str(newer)}).json()["plugins"]
    assert shown["usable"] and shown["update_from"] == "0.1.0"
    assert _plugin(client, "lbd-hello")["version"] == "0.1.0" and _plugin(client, "lbd-hello")["on"]   # nothing yet
    r = client.post("/api/plugins/add", json={"path": str(newer)})
    assert r.status_code == 200 and r.json()["updated"] == {"lbd-hello": "0.1.0"}
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"], hello["changed"], hello["others"]) == ("0.2.0", False, None, [])
    assert sorted(p.name for p in (state.plugins.folder / "lbd-hello").iterdir() if p.is_dir()) == ["0.2.0"]
    assert "lbd-hello" in hosts[0].ended                                   # the old version's process ended first
    assert client.get("/api/plugins/lbd-hello/settings").json()["values"] == {"name": "Ann"}
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).json()["result"]["value"] \
        == "Hello, Ann!"


def test_a_newer_version_that_cant_be_used_leaves_the_old_one_working(viewer, tmp_path):
    client, state, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    manifest = (HELLO / "src" / "lbd_hello" / "lbd-plugin.toml").read_text(encoding="utf-8")
    broken = plugin_wheel(HELLO, tmp_path / "broken", version="0.2.0",
                          change={"lbd-plugin.toml": manifest.replace("lbd_plugin_api = 1", "lbd_plugin_api = 99")})
    r = client.post("/api/plugins/add", json={"path": str(broken)})
    assert r.status_code == 409 and "0.2.0" in r.json()["detail"] and "plugin API" in r.json()["detail"]
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"], hello["usable"]) == ("0.1.0", True, True)
    assert sorted(p.name for p in (state.plugins.folder / "lbd-hello").iterdir() if p.is_dir()) == ["0.1.0"]
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).status_code == 200


# ---- step 6: removing


@pytest.mark.parametrize("settings", [False, True])
def test_removing_deletes_its_folder_and_log_and_its_settings_only_when_asked(viewer, tmp_path, settings):
    client, state, events, hosts, _ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    client.put("/api/plugins/lbd-hello/settings", json={"values": {"name": "Ann"}}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).raise_for_status()
    state.plugins.logs.lbd_line("lbd-hello", "0.1.0", None, "Info", "a line")
    assert (state.plugins.folder / "lbd-hello" / "plugin.log").is_file()
    r = client.delete("/api/plugins/lbd-hello", params={"settings": str(settings).lower()})
    assert r.status_code == 200 and r.json()["settings_removed"] is settings
    assert hosts[0].ended == ["lbd-hello"]                                   # its process ended first
    assert not (state.plugins.folder / "lbd-hello").exists()                 # every version, its log too
    assert client.get("/api/plugins").json()["plugins"] == []
    assert state.plugins.settings.path("lbd-hello").exists() is not settings
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    assert client.get("/api/plugins/lbd-hello/settings").json()["values"] == {"name": "world" if settings else "Ann"}


def test_removing_waits_for_a_file_open_for_a_moment(viewer, tmp_path, monkeypatch):
    """Windows: a file of the plugin still open elsewhere for a moment (its process ending, an
    antivirus scan) is waited for, as files.py does."""
    client, state, *_ = viewer
    client.post("/api/plugins/add", json={"path": str(_hello_wheel(tmp_path))}).raise_for_status()
    import shutil

    real, tries = shutil.rmtree, []

    def busy_once(path, *a, **kw):
        tries.append(path)
        if len(tries) == 1:
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real(path, *a, **kw)

    monkeypatch.setattr(shutil, "rmtree", busy_once)
    assert client.delete("/api/plugins/lbd-hello").status_code == 200
    assert len(tries) == 2 and not (state.plugins.folder / "lbd-hello").exists()
