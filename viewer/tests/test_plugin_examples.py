"""Plan 30e/30f: the example plugins (examples/plugins/lbd-fit, lbd-textdata) as `.lbdplugin`
bundles, added as a user adds them: lbd-fit with scipy, which it lists, installed from the bundle
into its own folder (offline: the wheel is made from this Python's scipy); both in one pack; and an
update of lbd-textdata to a second version whose fixed result differs.

The examples' own behaviour is tested in their folders (examples/plugins/*/tests)."""

import json

import h5py
import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import plugin_install
from lbd_viewer.pages import Pages
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app
from plugin_wheels import REPO, bundle, installed_wheel, plugin_wheel, shown_body

FIT = REPO / "examples" / "plugins" / "lbd-fit"
TEXTDATA = REPO / "examples" / "plugins" / "lbd-textdata"
SCIPY = __import__("importlib.metadata").metadata.version("scipy")


@pytest.fixture(scope="module")
def scipy_wheel(tmp_path_factory):
    """scipy's wheel, made from this Python's scipy (never downloaded)."""
    return installed_wheel("scipy", tmp_path_factory.mktemp("scipy"))


@pytest.fixture()
def viewer(cfg, monkeypatch):
    """A viewer whose plugins run in their own processes, offline. LBD's own packages are this
    Python's but scipy, as in the installed app, so lbd-fit's scipy is installed beside it."""
    monkeypatch.setenv("UV_NO_INDEX", "1")
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.delenv("UV_FIND_LINKS", raising=False)
    pins = {k: v for k, v in plugin_install.lbd_pins().items() if k != "scipy"}
    monkeypatch.setattr(plugin_install, "lbd_pins", lambda: dict(pins))
    modules = plugin_install.lbd_modules() - {"scipy"}
    monkeypatch.setattr(plugin_install, "lbd_modules", lambda: modules)
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, environment=False, on_change=lambda r: None)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    yield client, state
    state.close()


def add(client, file):
    """Preview (what the page shows first), then add with the packages as shown."""
    shown = client.post("/api/plugins/preview", json={"path": str(file)})
    assert shown.status_code == 200, shown.text
    plugins = shown.json()["plugins"]
    assert all(p["usable"] for p in plugins), [p["error"] for p in plugins]
    r = client.post("/api/plugins/add", json=shown_body(shown.json(), file))
    assert r.status_code == 200, r.text
    return plugins, r.json()


def call(client, pid, kind, name, **args):
    r = client.post(f"/api/plugins/{pid}/call", json={"kind": kind, "name": name, "args": args})
    assert r.status_code == 200, r.text
    return r.json()


def fitted_file(folder):
    """A file with a fit kept in its part for lbd-fit (as LBD keeps a plugin's results, spec §1.10)."""
    x = np.linspace(0.0, 6.0, 601)
    d = lbd.Dataset(title="One peak")
    d.add_axis("time", x, unit="s")
    d.add_value("signal", 0.5 + 2.0 * np.exp(-0.5 * ((x - 3.2) / 0.2) ** 2), axes="time", unit="V")
    path = d.save(folder / "one peak.lbd")
    with h5py.File(path, "a") as f:
        g = f.require_group("plugins").create_group("lbd-fit")
        g.attrs.update({"plugin": "lbd-fit", "version": "0.1.0", "written": "2026-12-06T10:00:00.000Z",
                        "from": json.dumps({"contribution": "fit_curve", "parameters": {"model": "gaussian"}})})
        g["centre"] = 3.2                     # one curve fitted: Keep in file keeps each parameter as one number
    return path


def test_lbd_fit_bundle_installs_scipy_from_the_bundle_into_its_own_folder(viewer, scipy_wheel, tmp_path):
    client, state = viewer
    file = bundle(tmp_path / "lbd-fit-0.1.0.lbdplugin", [plugin_wheel(FIT, tmp_path / "wheels"), scipy_wheel])
    plugins, answer = add(client, file)
    [fit] = plugins
    assert fit["id"] == "lbd-fit" and fit["download"] == 0
    assert [(p["name"], p["version"], p["source"]) for p in fit["packages"]] == [("scipy", SCIPY, "included")]
    assert answer["added"] == ["lbd-fit"]
    folder = state.plugins.folder / "lbd-fit" / "0.1.0"
    assert (folder / "scipy" / "optimize").is_dir() and (folder / "lbd_fit" / "lbd-plugin.toml").is_file()
    assert not (state.plugins.folder.parent / "plugin-staging").exists() or         not list((state.plugins.folder.parent / "plugin-staging").iterdir())

    client.post("/api/plugins/lbd-fit/on").raise_for_status()
    data = tmp_path / "data"
    data.mkdir()
    client.post("/api/roots", json={"path": str(data)}).raise_for_status()
    # the file action imports the plugin's fitting core, and with it scipy from the plugin's folder
    (proposal,) = call(client, "lbd-fit", "file_actions", "propose_metadata", path=str(fitted_file(data)))["proposals"]
    assert {c["key"]: c["new_text"] for c in proposal["changes"]}["fit/model"] == "Gaussian"


def test_a_pack_adds_both_examples_each_with_its_own_packages(viewer, scipy_wheel, tmp_path):
    client, state = viewer
    wheels = tmp_path / "wheels"
    file = bundle(tmp_path / "lbd-examples.lbdplugin",
                  [plugin_wheel(FIT, wheels), plugin_wheel(TEXTDATA, wheels), scipy_wheel])
    plugins, answer = add(client, file)
    assert [(p["id"], [x["name"] for x in p["packages"]]) for p in plugins] == [
        ("lbd-fit", ["scipy"]), ("lbd-textdata", [])]
    assert sorted(answer["added"]) == ["lbd-fit", "lbd-textdata"]
    listed = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert [listed[pid]["on"] for pid in ("lbd-fit", "lbd-textdata")] == [False, False]
    assert (state.plugins.folder / "lbd-fit" / "0.1.0" / "scipy").is_dir()
    assert not (state.plugins.folder / "lbd-textdata" / "0.1.0" / "scipy").exists()


UNTITLED = "# text-table 1\n# columns: x y\n1 2\n3 4\n"


def test_lbd_textdata_updates_to_its_second_version(viewer, tmp_path):
    """Version 0.2.0 changes a fixed result (the title of a table without one); the update is
    off until turned on again, the first version's folder is removed once the second has started,
    the settings kept."""
    client, state = viewer
    wheels = tmp_path / "wheels"
    add(client, bundle(tmp_path / "lbd-textdata-0.1.0.lbdplugin", [plugin_wheel(TEXTDATA, wheels)]))
    data = tmp_path / "data"
    data.mkdir()
    client.post("/api/roots", json={"path": str(data)}).raise_for_status()
    table = data / "untitled.table.txt"
    table.write_text(UNTITLED, encoding="utf-8", newline="\n")
    client.post("/api/plugins/lbd-textdata/on").raise_for_status()
    first = call(client, "lbd-textdata", "file_actions", "describe", path=str(table))["result"]["value"]
    assert first == "Text table: 2 rows; columns x, y"

    code = (TEXTDATA / "src" / "lbd_textdata" / "table.py").read_text(encoding="utf-8")
    second = code.replace('DEFAULT_TITLE = "Text table"', 'DEFAULT_TITLE = "Untitled text table"')
    assert second != code
    newer = bundle(tmp_path / "lbd-textdata-0.2.0.lbdplugin",
                   [plugin_wheel(TEXTDATA, wheels, version="0.2.0", change={"table.py": second})])
    plugins, _ = add(client, newer)
    assert plugins[0]["update_from"] == "0.1.0"
    versions = lambda: sorted(p.name for p in (state.plugins.folder / "lbd-textdata").iterdir() if p.is_dir())  # noqa: E731
    assert versions() == ["0.1.0", "0.2.0"]
    listed = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert listed["lbd-textdata"]["version"] == "0.2.0" and listed["lbd-textdata"]["on"] is False
    client.post("/api/plugins/lbd-textdata/on").raise_for_status()
    assert versions() == ["0.2.0"]
    again = call(client, "lbd-textdata", "file_actions", "describe", path=str(table))["result"]["value"]
    assert again == "Untitled text table: 2 rows; columns x, y"
