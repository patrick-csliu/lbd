"""Plan 30f step 1: adding a plugin from a wheel or a folder of wheels into LBD's plugin folder
(`<local data>/plugins/<id>/<version>/`): read before anything is added, nothing of it run, off
until turned on, its files checked (a changed file turns it off); a wheel that can't be trusted
or used is refused with the reason, and nothing is written outside the plugin's folder."""

import zipfile

import pytest

from lbd_viewer import plugin_install
from plugin_wheels import HELLO, add_shown, plugin_wheel, shown_body, write_wheel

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

    r = client.post("/api/plugins/add", json=shown_body(shown, wheel))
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
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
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
    add_shown(client, folder).raise_for_status()
    assert _plugin(client, "lbd-hello")["source"] == "folder"
    assert list(folder.glob("*.whl"))                                           # the folder stays as it was
    r = client.post("/api/plugins/preview", json={"path": str(HELLO)})
    assert r.json()["kind"] == "project"


def test_the_same_or_an_older_version_is_refused(viewer, tmp_path):
    client, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path, version="0.2.0")).raise_for_status()
    # review p35-install #7: the same version is said plainly; an older one says how to go back
    for version, words in (("0.2.0", "Hello 0.2.0 is already added."), ("0.1.0", "is an older version")):
        wheel = plugin_wheel(HELLO, tmp_path / version, version=version)
        [shown] = client.post("/api/plugins/preview", json={"path": str(wheel)}).json()["plugins"]
        assert not shown["usable"] and words in shown["error"]
        assert ("remove Hello first" in shown["error"]) == (version == "0.1.0")
        assert version != "0.2.0" or shown["error"] == words
        r = add_shown(client, wheel)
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
        assert add_shown(client, wheel).status_code == 400
    assert not escape.exists() and not (state.plugins.folder / "lbd-hello").exists()


def _hello_files():
    return {f"lbd_hello/{p.relative_to(HELLO / 'src' / 'lbd_hello').as_posix()}": p.read_bytes()
            for p in (HELLO / "src" / "lbd_hello").rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _unread_body(path):
    """Add's body for a file whose preview is refused: its checksum, no packages."""
    import hashlib

    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "packages": {}}


def _nothing_written(root, state):
    """No file of the wheel anywhere under `root` (an escape lands there), and no plugin added."""
    names = {"lbd-plugin.toml", "commands.py", "METADATA", "RECORD", "INSTALLER", "entry_points.txt"}
    leaked = [p for p in root.rglob("*") if p.is_file() and p.name in names]
    assert leaked == [] and not (state.plugins.folder / "lbd-hello").exists()


@pytest.mark.parametrize("make_id", [
    lambda root: (root / "escaped-id").as_posix(),           # an absolute path: would replace the whole path
    lambda root: "../../../../escaped-id",                    # climbs out of the staging folder
    lambda root: "lbd-hello/../../escaped-id",
    lambda root: "lbd-hello\\..\\..\\escaped-id",
    lambda root: "lbd-Hello",                                  # not an id (the id rule's own words)
])
def test_a_plugin_id_that_isnt_a_plain_id_is_refused_and_nothing_is_written(viewer, tmp_path, make_id):
    """Review 30e-install #1: the id (the entry point's name) becomes a folder; an absolute path or
    `..` in it would put the wheel's files anywhere, already when the file is only looked at."""
    client, state, *_ = viewer
    wheel = write_wheel(tmp_path / "wheels", "lbd-hello", "0.1.0", _hello_files(),
                        entry_points={make_id(tmp_path): "lbd_hello:lbd-plugin.toml"})
    for route in ("preview", "add"):
        r = client.post(f"/api/plugins/{route}", json=_unread_body(wheel) if route == "add" else {"path": str(wheel)})
        assert r.status_code == 400 and "isn't an LBD plugin id" in r.json()["detail"], r.text
        assert r.json()["cause"] == "a plugin"
    _nothing_written(tmp_path, state)


@pytest.mark.parametrize("version", ["../../../../escaped-ver", "0.1.0/../../x", "C:/x", "0.1.0:x", "0.1.0\\x",
                                     "0.2.0", "..", "0.1.0/x"])
def test_a_version_that_isnt_plain_or_differs_from_the_file_name_is_refused(viewer, tmp_path, version):
    """Review 30e-install #1: METADATA's Version becomes the folder `<id>/<version>`: `..`, a drive,
    `:` or a slash in it, or a version other than the file name's, refuse the file whole."""
    client, state, *_ = viewer
    wheel = write_wheel(tmp_path / "wheels", "lbd-hello", "0.1.0", _hello_files(),
                        entry_points={"lbd-hello": "lbd_hello:lbd-plugin.toml"}, metadata_version=version)
    for route in ("preview", "add"):
        r = client.post(f"/api/plugins/{route}", json=_unread_body(wheel) if route == "add" else {"path": str(wheel)})
        assert r.status_code == 400, r.text
        assert "isn't a plain version number matching the 0.1.0 in its file name" in r.json()["detail"]
    _nothing_written(tmp_path, state)
    assert not (tmp_path.parent / "escaped-ver").exists()


def test_an_id_with_a_line_end_is_refused(tmp_path):
    """`fullmatch`, not `match`: `$` would also match before a last line end."""
    wheel = plugin_install.Wheel(path=tmp_path / "x.whl", name="lbd-hello", version="0.1.0", tags=frozenset(),
                                 plugin_ids=["lbd-hello\n"], metadata_version="0.1.0")
    with pytest.raises(plugin_install.PluginRefused, match="isn't an LBD plugin id"):
        plugin_install._check_plugin_names(wheel)


def test_the_staging_folder_is_checked_once_more_before_anything_is_written(tmp_path):
    plugin_install._inside_or_refused(tmp_path / "a" / "b", tmp_path, "x.whl")
    for outside in (tmp_path / ".." / "b", tmp_path.parent, tmp_path):
        with pytest.raises(plugin_install.PluginRefused, match="outside"):
            plugin_install._inside_or_refused(outside, tmp_path, "x.whl")


def test_a_changed_file_in_a_wheel_is_refused(viewer, tmp_path):
    client, state, *_ = viewer
    wheel = _hello_wheel(tmp_path)
    damaged = tmp_path / "damaged" / wheel.name
    damaged.parent.mkdir()
    with zipfile.ZipFile(wheel) as src, zipfile.ZipFile(damaged, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            dst.writestr(info, data + b"# changed\n" if info.filename.endswith("commands.py") else data)
    r = add_shown(client, damaged)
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
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    client.put("/api/plugins/lbd-hello/settings", json={"values": {"name": "Ann"}}).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).raise_for_status()

    newer = plugin_wheel(HELLO, tmp_path / "new", version="0.2.0")
    [shown] = client.post("/api/plugins/preview", json={"path": str(newer)}).json()["plugins"]
    assert shown["usable"] and shown["update_from"] == "0.1.0"
    assert _plugin(client, "lbd-hello")["version"] == "0.1.0" and _plugin(client, "lbd-hello")["on"]   # nothing yet
    r = add_shown(client, newer)
    assert r.status_code == 200 and r.json()["updated"] == {"lbd-hello": "0.1.0"}
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"], hello["changed"]) == ("0.2.0", False, None)
    assert [o["version"] for o in hello["others"]] == ["0.1.0"]            # kept until the newer one has started
    assert _versions(state) == ["0.1.0", "0.2.0"]
    assert "lbd-hello" in hosts[0].ended                                   # the old version's process ended first
    assert client.get("/api/plugins/lbd-hello/settings").json()["values"] == {"name": "Ann"}
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert hosts[0].loaded == ["lbd-hello"]                                # LBD's check call: it starts
    assert _versions(state) == ["0.2.0"] and _plugin(client, "lbd-hello")["others"] == []
    assert state.plugins.state.entry("lbd-hello").get("previous") is None
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).json()["result"]["value"] \
        == "Hello, Ann!"
    client.post("/api/plugins/lbd-hello/off").raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert hosts[0].loaded == ["lbd-hello"]                                # only after an update


def _versions(state):
    return sorted(p.name for p in (state.plugins.folder / "lbd-hello").iterdir() if p.is_dir())


@pytest.mark.parametrize("was_on", [True, False])
def test_a_newer_version_that_fails_when_it_starts_puts_the_older_one_back(viewer, tmp_path, was_on):
    """Review 30e-install #9: an update that passes the checks but fails on import leaves the
    older version, as it was before the update (on if it was), and says why."""
    client, state, events, hosts, _ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    if was_on:
        client.post("/api/plugins/lbd-hello/on").raise_for_status()
    commands = (HELLO / "src" / "lbd_hello" / "commands.py").read_text(encoding="utf-8")
    broken = plugin_wheel(HELLO, tmp_path / "broken", version="0.2.0",
                          change={"commands.py": "raise ImportError('a module it needs is missing')\n" + commands})
    assert add_shown(client, broken).status_code == 200
    assert _plugin(client, "lbd-hello")["version"] == "0.2.0" and _versions(state) == ["0.1.0", "0.2.0"]
    r = client.post("/api/plugins/lbd-hello/on")
    assert r.status_code == 409 and r.json()["cause"] == "a plugin", r.text
    detail = r.json()["detail"]
    assert "Hello 0.2.0 didn't start" in detail and "a module it needs is missing" in detail
    assert f"Hello 0.1.0 is back{', on as before' if was_on else ''}" in detail
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"], hello["usable"], hello["others"]) == ("0.1.0", was_on, True, [])
    assert _versions(state) == ["0.1.0"] and state.plugins.state.entry("lbd-hello").get("previous") is None
    if was_on:
        r = client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
        assert r.json()["result"]["value"] == "Hello, world!"
    log = (state.plugins.folder / "lbd-hello" / "plugin.log").read_text(encoding="utf-8")
    assert "didn't start after the update" in log


def test_an_update_added_twice_before_it_started_keeps_the_version_that_worked(viewer, tmp_path):
    client, state, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    add_shown(client, plugin_wheel(HELLO, tmp_path / "2", version="0.2.0")).raise_for_status()
    add_shown(client, plugin_wheel(HELLO, tmp_path / "3", version="0.3.0")).raise_for_status()
    assert _versions(state) == ["0.1.0", "0.3.0"]                          # 0.2.0 never started: gone
    previous = state.plugins.state.entry("lbd-hello")["previous"]
    assert (previous["version"], previous["on"]) == ("0.1.0", True)


def test_a_newer_version_that_cant_be_used_leaves_the_old_one_working(viewer, tmp_path):
    client, state, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    manifest = (HELLO / "src" / "lbd_hello" / "lbd-plugin.toml").read_text(encoding="utf-8")
    broken = plugin_wheel(HELLO, tmp_path / "broken", version="0.2.0",
                          change={"lbd-plugin.toml": manifest.replace("lbd_plugin_api = 1", "lbd_plugin_api = 99")})
    r = add_shown(client, broken)
    assert r.status_code == 409 and "0.2.0" in r.json()["detail"] and "plugin API" in r.json()["detail"]
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"], hello["usable"]) == ("0.1.0", True, True)
    assert sorted(p.name for p in (state.plugins.folder / "lbd-hello").iterdir() if p.is_dir()) == ["0.1.0"]
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).status_code == 200


# ---- step 6: removing


@pytest.mark.parametrize("settings", [False, True])
def test_removing_deletes_its_folder_and_log_and_its_settings_only_when_asked(viewer, tmp_path, settings):
    client, state, events, hosts, _ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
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
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    assert client.get("/api/plugins/lbd-hello/settings").json()["values"] == {"name": "world" if settings else "Ann"}


def test_removing_waits_for_a_file_open_for_a_moment(viewer, tmp_path, monkeypatch):
    """Windows: a file of the plugin still open elsewhere for a moment (its process ending, an
    antivirus scan) is waited for, as files.py does."""
    client, state, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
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


def test_a_plugin_being_removed_is_refused_before_its_processes_end(viewer, tmp_path, monkeypatch):
    """Review 30e-install #10: between "its processes ended" and "its folder deleted", no call or
    figure may start it again."""
    client, state, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    seen = []
    real = state.plugins._end

    def end(plugin_id):
        r = client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
        seen.append((r.status_code, r.json()["detail"], state.plugins.is_on(state.plugins.get(plugin_id))))
        real(plugin_id)

    monkeypatch.setattr(state.plugins, "_end", end)
    assert client.delete("/api/plugins/lbd-hello").status_code == 200
    assert seen == [(409, "Hello 0.1.0 is being removed", False)]


def test_a_plugin_whose_file_stays_open_is_left_whole(viewer, tmp_path, monkeypatch):
    """Review 30e-install #10: on Windows a plugin's loaded module can't be deleted; its folder is
    moved out in one step first, so a refusal leaves it whole (not half-deleted)."""
    client, state, *_ = viewer
    add_shown(client, _hello_wheel(tmp_path)).raise_for_status()
    monkeypatch.setattr(plugin_install, "REMOVE_WAIT", 0.3)
    target = state.plugins.folder / "lbd-hello"
    real = plugin_install.os.replace

    def held(src, dst):
        if str(src) == str(target):
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real(src, dst)

    monkeypatch.setattr(plugin_install.os, "replace", held)
    r = client.delete("/api/plugins/lbd-hello")
    assert r.status_code == 500 and "Nothing of it was deleted" in r.json()["detail"], r.text
    assert (target / "0.1.0" / "lbd_hello" / "commands.py").is_file() and _plugin(client, "lbd-hello")["usable"]
    monkeypatch.setattr(plugin_install.os, "replace", real)
    assert client.delete("/api/plugins/lbd-hello").status_code == 200 and not target.exists()
