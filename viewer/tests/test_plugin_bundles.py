"""Plan 30f step 3: bundles (`.lbdplugin`: the plugin's wheel and the wheels of the packages it
includes, side by side in a zip) and packs (a bundle of several plugins). A bundle adds offline;
a pack adds each plugin on its own, each off, each working alone (in its own process, with the
packages in its own folder). A bundle is unpacked safely: only wheels, nothing outside."""

import importlib.util
import json

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.pages import Pages
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app
from plugin_helpers import commands, make_plugin
from plugin_wheels import HELLO, add_shown, bundle, package_wheel, plugin_wheel, shown_body

from test_plugin_routes import _plugin


@pytest.fixture()
def offline(monkeypatch, tmp_path):
    """No index and no network: what a bundle needs must be in it."""
    monkeypatch.setenv("UV_NO_INDEX", "1")
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.delenv("UV_FIND_LINKS", raising=False)
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))   # its own: see test_plugin_packages.py's index


@pytest.fixture()
def viewer(cfg, offline):
    """A viewer whose plugins run in their own processes (the real plugin host)."""
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, environment=False, on_change=lambda r: None)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    yield client, state
    state.close()


def _second(tmp_path):
    """A second plugin, whose command answers with the value of a package it needs."""
    project = make_plugin(tmp_path / "projects", "lbd-second", "import lbd_test_dep\ndef value(ctx):\n"
                          "    return lbd_test_dep.VALUE\n", commands("value"), name="Second")
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace('requires-python = ">=3.11"',
                                                         'requires-python = ">=3.11"\ndependencies = ["lbd-test-dep>=1"]'),
                                            encoding="utf-8")
    return project


def _call(client, pid, name):
    return client.post(f"/api/plugins/{pid}/call", json={"kind": "commands", "name": name})


def test_a_bundle_adds_offline_with_the_packages_it_includes(viewer, tmp_path):
    client, state = viewer
    wheels = tmp_path / "wheels"
    dep = package_wheel(wheels, "lbd-test-dep", "1.0", value="7")
    file = bundle(tmp_path / "second.lbdplugin", [plugin_wheel(_second(tmp_path), wheels), dep])
    shown = client.post("/api/plugins/preview", json={"path": str(file)}).json()
    assert shown["kind"] == "bundle"
    [second] = shown["plugins"]
    assert second["usable"], second["error"]
    assert second["packages"] == [{"name": "lbd-test-dep", "version": "1.0", "source": "included",
                                   "size": dep.stat().st_size, "sha256": None}] and second["download"] == 0
    r = client.post("/api/plugins/add", json=shown_body(shown, file))
    assert r.status_code == 200, r.text
    folder = state.plugins.folder / "lbd-second" / "0.1.0"
    assert (folder / "lbd_test_dep" / "__init__.py").read_text() == "VALUE = 7\n"
    assert importlib.util.find_spec("lbd_test_dep") is None
    assert not list((state.plugins.folder.parent / "plugin-staging").glob("*"))      # the unpacked bundle is gone


def test_a_pack_adds_each_plugin_off_and_each_works_alone(viewer, tmp_path):
    client, state = viewer
    wheels = tmp_path / "wheels"
    file = bundle(tmp_path / "pack.lbdplugin", [plugin_wheel(HELLO, wheels), plugin_wheel(_second(tmp_path), wheels),
                                                package_wheel(wheels, "lbd-test-dep", "1.0", value="7")])
    shown = client.post("/api/plugins/preview", json={"path": str(file)}).json()
    assert [(p["id"], p["usable"], [x["name"] for x in p["packages"]]) for p in shown["plugins"]] == \
        [("lbd-hello", True, []), ("lbd-second", True, ["lbd-test-dep"])]
    r = add_shown(client, file)
    assert r.status_code == 200 and sorted(r.json()["added"]) == ["lbd-hello", "lbd-second"]
    assert [_plugin(client, pid)["on"] for pid in ("lbd-hello", "lbd-second")] == [False, False]
    assert not (state.plugins.folder / "lbd-hello" / "0.1.0" / "lbd_test_dep").exists()   # each plugin's own packages

    client.post("/api/plugins/lbd-second/on").raise_for_status()
    assert _call(client, "lbd-second", "value").json()["result"]["value"] == 7
    assert _call(client, "lbd-hello", "hello").status_code == 409                       # the other stays off
    client.post("/api/plugins/lbd-second/off").raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert _call(client, "lbd-hello", "hello").json()["result"]["value"] == "Hello, world!"


def test_a_bundle_missing_a_package_needs_the_internet_and_says_so(viewer, tmp_path):
    client, _ = viewer
    file = bundle(tmp_path / "second.lbdplugin", [plugin_wheel(_second(tmp_path), tmp_path / "wheels")])
    [second] = client.post("/api/plugins/preview", json={"path": str(file)}).json()["plugins"]
    assert not second["usable"] and "lbd-test-dep" in second["error"] and "network" in second["error"]


def test_an_included_package_that_clashes_with_lbds_own_is_refused(viewer, tmp_path):
    client, _ = viewer
    wheels = tmp_path / "wheels"
    file = bundle(tmp_path / "second.lbdplugin", [plugin_wheel(_second(tmp_path), wheels),
                                                  package_wheel(wheels, "lbd-test-dep", "1.0", requires=["numpy<1"])])
    [second] = client.post("/api/plugins/preview", json={"path": str(file)}).json()["plugins"]
    assert not second["usable"] and "lbd-test-dep 1.0 needs numpy<1, and LBD has numpy" in second["error"]


@pytest.mark.parametrize("entry", ["../evil.whl", "sub/x.whl", "README.txt", "/abs.whl"])
def test_a_bundle_holds_only_wheels_side_by_side(viewer, tmp_path, entry):
    client, state = viewer
    file = bundle(tmp_path / "odd.lbdplugin", [plugin_wheel(HELLO, tmp_path / "wheels")], extra={entry: b"x"})
    r = client.post("/api/plugins/preview", json={"path": str(file)})
    assert r.status_code == 400, r.text
    assert "outside its folder" in r.json()["detail"] or "holds only wheels" in r.json()["detail"]
    assert not (tmp_path / "evil.whl").exists() and not (state.plugins.folder / "lbd-hello").exists()


def test_a_damaged_bundle_is_refused(viewer, tmp_path):
    client, _ = viewer
    (tmp_path / "broken.lbdplugin").write_text(json.dumps({"not": "a zip"}))
    r = client.post("/api/plugins/preview", json={"path": str(tmp_path / "broken.lbdplugin")})
    assert r.status_code == 400 and "can't be read as a plugin bundle" in r.json()["detail"]


def test_an_update_starts_in_its_own_process_before_the_older_version_goes(viewer, tmp_path):
    """Review 30e-install #9, with the real plugin host: turning an updated plugin on is LBD's check
    call (its process imports its modules; nothing is called). A newer version whose module fails
    to import puts the older one back, on as before; one that imports removes the older folder."""
    client, state = viewer
    assert add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).status_code == 200
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    commands = (HELLO / "src" / "lbd_hello" / "commands.py").read_text(encoding="utf-8")
    broken = plugin_wheel(HELLO, tmp_path / "2", version="0.2.0",
                          change={"commands.py": "import lbd_not_there  # a package it forgot to list\n" + commands})
    assert add_shown(client, broken).status_code == 200
    r = client.post("/api/plugins/lbd-hello/on")
    assert r.status_code == 409 and "lbd_not_there" in r.json()["detail"], r.text
    assert "Hello 0.1.0 is back, on as before" in r.json()["detail"]
    assert _call(client, "lbd-hello", "hello").json()["result"]["value"] == "Hello, world!"
    folder = state.plugins.folder / "lbd-hello"
    assert sorted(p.name for p in folder.iterdir() if p.is_dir()) == ["0.1.0"]

    fixed = plugin_wheel(HELLO, tmp_path / "3", version="0.3.0",
                         change={"commands.py": commands.replace("Hello, ", "Hi, ")})
    assert add_shown(client, fixed).status_code == 200
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    assert sorted(p.name for p in folder.iterdir() if p.is_dir()) == ["0.3.0"]
    assert _call(client, "lbd-hello", "hello").json()["result"]["value"] == "Hi, world!"
