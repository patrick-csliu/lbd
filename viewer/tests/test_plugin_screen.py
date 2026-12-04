"""Plan 30e step 18 (lane 3e): a plugin's own screen, served from /plugin-ui/<id>/ (server.py).
Only a plugin that is on, only files under the folder of one of its pages' `ui`, only HTML,
scripts, styles, pictures and fonts; no token asked and none given; the answer's CSP sandboxes it
and lets it connect nowhere. The browser side (the sandboxed frame, postMessage) is tested in
e2e/test_plugin_screen_e2e.py."""

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture()
def viewer(cfg):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")      # no token: none is asked
    yield client, state
    state.close()


def test_the_screen_s_page_with_a_sandboxing_csp(viewer):
    client, _ = viewer
    r = client.get("/plugin-ui/lbd-demo/ui/index.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "LBD Demo: its own page." in r.text
    csp = r.headers["content-security-policy"]
    assert csp.startswith("sandbox allow-scripts;") and "default-src 'none'" in csp
    assert "script-src http://127.0.0.1:8000/plugin-ui/lbd-demo/ http://127.0.0.1:8000/plugin-ui/lbd-screen.js;" in csp
    assert "connect-src 'none'" in csp and "form-action 'none'" in csp and "frame-ancestors 'self'" in csp
    assert "allow-same-origin" not in csp and "unsafe-eval" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "t" not in r.cookies and "set-cookie" not in r.headers


def test_its_files_and_lbd_s_script(viewer):
    client, _ = viewer
    assert client.get("/plugin-ui/lbd-demo/ui/screen.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/plugin-ui/lbd-demo/ui/runs.svg").headers["content-type"] == "image/svg+xml"
    r = client.get("/plugin-ui/lbd-screen.js")
    assert r.status_code == 200 and "window.lbd = Object.freeze" in r.text and "token" not in r.text.lower()


@pytest.mark.parametrize("path", ["lbd-plugin.toml", "views.py", "__init__.py", "ui/../views.py", "ui/missing.html",
                                  "ui", "", "..%2F..%2Fpyproject.toml"])
def test_nothing_else_of_its_package(viewer, path):
    client, _ = viewer
    assert client.get(f"/plugin-ui/lbd-demo/{path}").status_code == 404


def test_only_while_it_is_on(viewer):
    client, state = viewer
    state.plugins.turn_off("lbd-demo")
    assert client.get("/plugin-ui/lbd-demo/ui/index.html").status_code == 404
    assert client.get("/plugin-ui/lbd-nothing/ui/index.html").status_code == 404


def test_the_api_still_asks_for_the_token(viewer):
    client, _ = viewer
    assert client.get("/api/plugins").status_code == 403
