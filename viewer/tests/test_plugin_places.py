"""Plan 30d step 2c over HTTP, with LBD's test plugin (tests/plugins/lbd-demo) loaded for
development, as `lbd-view --plugin-dev`: the icons of its views (the side bars draw them)."""

import os

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture()
def viewer(cfg, data_dir):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


def test_a_views_icon_comes_from_its_package(viewer):
    client, _ = viewer
    r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "runs"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/svg+xml"
    assert r.content == (DEMO / "src" / "lbd_demo" / "ui" / "runs.svg").read_bytes()
    # a picture, never a page: no scripts in it, no other type guessed
    assert r.headers["content-security-policy"].startswith("sandbox") and r.headers["x-content-type-options"] == "nosniff"


def test_a_large_icon_is_refused_before_it_is_read(viewer, tmp_path, monkeypatch):
    client, state = viewer
    found = state.plugins.get_on("lbd-demo")
    big = found.where.parent / "ui" / "big-test-icon.svg"
    big.write_bytes(b"<svg/>" + b" " * (64 * 1024))
    try:
        object.__setattr__(found.manifest.contribution("views", "runs"), "icon", "ui/big-test-icon.svg")
        read = []
        monkeypatch.setattr(type(big), "read_bytes", lambda self: read.append(self) or b"")
        r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "runs"})
        assert r.status_code == 400 and "larger than 64 KB" in r.json()["detail"] and read == []
    finally:
        object.__setattr__(found.manifest.contribution("views", "runs"), "icon", "ui/runs.svg")
        big.unlink()


def test_no_icon_says_so_and_a_plugin_that_is_off_gives_none(viewer):
    client, _ = viewer
    r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "results"})
    assert r.status_code == 404 and "names no icon" in r.json()["detail"]
    r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "nothing"})
    assert r.status_code == 404 and "no views named 'nothing'" in r.json()["detail"]
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "runs"})
    assert r.status_code == 409 and "is off" in r.json()["detail"]


def test_a_plugins_own_icon_is_given_while_it_is_off_too(viewer):
    """Plan 35 §4: Settings' list shows the manifest's icon of a plugin that is off (a file of its
    package, read as it is: no code of the plugin runs); its views' icons only while it is on."""
    client, state = viewer
    found = state.plugins.get("lbd-demo")
    object.__setattr__(found.manifest, "icon", "ui/runs.svg")
    try:
        assert client.get("/api/plugins/lbd-demo/icon").status_code == 200
        client.post("/api/plugins/lbd-demo/off").raise_for_status()
        r = client.get("/api/plugins/lbd-demo/icon")
        assert r.status_code == 200 and r.headers["content-type"] == "image/svg+xml"
        assert r.headers["content-security-policy"].startswith("sandbox")
        assert client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "runs"}).status_code == 409
    finally:
        object.__setattr__(found.manifest, "icon", None)
    r = client.get("/api/plugins/lbd-demo/icon")
    assert r.status_code == 404 and "names no icon" in r.json()["detail"]


def test_an_icon_outside_its_package_is_refused(viewer, tmp_path):
    client, state = viewer
    found = state.plugins.get_on("lbd-demo")
    view = found.manifest.contribution("views", "runs")
    secret = tmp_path / "secret.svg"
    secret.write_text("<svg/>", encoding="utf-8")
    ways = [str(secret)]                                                 # a manifest pointing out of its package
    if os.path.splitdrive(str(secret))[0].lower() == os.path.splitdrive(str(found.where))[0].lower():
        ways.append(os.path.relpath(secret, found.where.parent))        # (up and out: on the same drive only)
    for outside in ways:
        object.__setattr__(view, "icon", outside)
        r = client.get("/api/plugins/lbd-demo/icon", params={"kind": "views", "name": "runs"})
        assert r.status_code == 404 and "isn't an SVG or PNG file in its package" in r.json()["detail"], outside


# ---- a plugin page's own kinds of file in its Files view (GET /api/list?also=)

def test_a_listing_can_add_other_endings_without_changing_its_signature(viewer, data_dir):
    client, _ = viewer
    (data_dir / "run.demo").write_text("demo", encoding="utf-8")
    plain = client.get("/api/list", params={"path": str(data_dir)}).json()
    assert "run.demo" not in [f["name"] for f in plain["files"]]
    more = client.get("/api/list", params={"path": str(data_dir), "also": ".demo"}).json()
    assert {"name": "run.demo", "type": "other"} in [{k: f[k] for k in ("name", "type")} for f in more["files"]]
    assert more["signature"] == plain["signature"]          # the folder's one signature (POST /api/changes)
    r = client.get("/api/list", params={"path": str(data_dir), "also": "demo"})
    assert r.status_code == 400 and "isn't a file ending" in r.json()["detail"]
    r = client.get("/api/list", params={"path": str(data_dir), "also": ",".join(f".e{i}" for i in range(40))})
    assert r.status_code == 400 and "too many or too long file endings" in r.json()["detail"]
    r = client.get("/api/list", params={"path": str(data_dir), "also": "." + "x" * 60})
    assert r.status_code == 400 and "at most 40 characters" in r.json()["detail"]
