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


def screen(state, plugin="lbd-demo"):
    """The folder a plugin's screen is served from (as /api/plugins/<id>/screen-opening gives it):
    with the key of a new opening (review 2 #2)."""
    return state.screen_openings.new(plugin)["screen"]


@pytest.fixture()
def viewer(cfg):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")      # no token: none is asked
    yield client, state
    state.close()


def test_the_screen_s_page_with_a_sandboxing_csp(viewer):
    client, state = viewer
    folder = screen(state)
    r = client.get(folder + "ui/index.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "LBD Demo: its own page." in r.text
    csp = r.headers["content-security-policy"]
    assert csp.startswith("sandbox allow-scripts;") and "default-src 'none'" in csp
    assert (f"script-src http://127.0.0.1:8000{folder} "
            "http://127.0.0.1:8000/plugin-ui/lbd-screen.js;") in csp
    assert "connect-src 'none'" in csp and "form-action 'none'" in csp and "frame-ancestors 'self'" in csp
    assert "allow-same-origin" not in csp and "unsafe-eval" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "t" not in r.cookies and "set-cookie" not in r.headers


def test_its_files_and_lbd_s_script(viewer):
    client, state = viewer
    assert client.get(screen(state) + "ui/screen.js").headers["content-type"].startswith("text/javascript")
    assert client.get(screen(state) + "ui/runs.svg").headers["content-type"] == "image/svg+xml"
    r = client.get("/plugin-ui/lbd-screen.js")
    assert r.status_code == 200 and "window.lbd = Object.freeze" in r.text and "token" not in r.text.lower()


@pytest.mark.parametrize("path", ["lbd-plugin.toml", "views.py", "__init__.py", "ui/../views.py", "ui/missing.html",
                                  "ui", "", "..%2F..%2Fpyproject.toml"])
def test_nothing_else_of_its_package(viewer, path):
    client, state = viewer
    assert client.get(screen(state) + path).status_code == 404


def test_only_while_it_is_on(viewer):
    client, state = viewer
    state.plugins.turn_off("lbd-demo")
    assert client.get(screen(state) + "ui/index.html").status_code == 404
    assert client.get(screen(state, "lbd-nothing") + "ui/index.html").status_code == 404


def test_the_api_still_asks_for_the_token(viewer):
    client, _ = viewer
    assert client.get("/api/plugins").status_code == 403


# ---- review 30e (screen-jobs) #1, #16, #17, #20: the path is checked as text first

@pytest.mark.parametrize("path", [
    "//evil.example/s/a.html", "///evil.example/s/a.html", "%2F%2Fevil.example%2Fs%2Fa.html",
    "%5C%5Cevil.example%5Cs%5Ca.html", r"\\evil.example\s\a.html", "ui/%5C%5Cevil.example%5Cs%5Ca.html",
    "C:/Windows/win.ini", "C%3A%5CWindows%5Cwin.ini", "ui/C:/x.html", "/etc/passwd", "ui//index.html",
    "ui/%2E/index.html", "ui/%2E%2E/views.py", "ui/..%5Cviews.py", "ui/index.html%00.png",
])
def test_unc_drive_absolute_and_backslash_forms_never_reach_the_disk(viewer, monkeypatch, path):
    """On Windows `package / "//host/share/a.html"` is a UNC path, and resolving it makes Windows
    contact that host (and may send the user's credentials): such a path is refused as text, before
    any `resolve()`, `stat()` or open."""
    import os
    import pathlib

    client, state = viewer
    touched = []
    for name in ("resolve", "stat", "is_file", "exists", "read_bytes"):
        original = getattr(pathlib.Path, name)

        def spy(self, *a, _original=original, **k):
            touched.append(str(self))
            return _original(self, *a, **k)

        monkeypatch.setattr(pathlib.Path, name, spy)
    real = os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda p, *a, **k: (touched.append(str(p)), real(p, *a, **k))[1])
    state.plugins.get_on("lbd-demo")                        # found before: the route itself is what's watched
    touched.clear()
    assert client.get(screen(state) + path).status_code == 404
    assert not [t for t in touched if "evil" in t.lower() or "windows" in t.lower() or "passwd" in t], touched


def test_a_wrong_or_missing_key_is_404_before_the_plugin_is_looked_up(viewer, monkeypatch):
    """Without this run's key (in /api/plugins, behind the token) another website can't tell which
    plugins are on: the answer is the same 404 for an installed plugin and none."""
    client, state = viewer
    looked = []
    monkeypatch.setattr(state.plugins, "get_on", lambda pid: looked.append(pid))
    a = client.get("/plugin-ui/lbd-demo/wrong-key/ui/index.html")
    b = client.get("/plugin-ui/lbd-nothing/wrong-key/ui/index.html")
    c = client.get("/plugin-ui/lbd-demo/ui/index.html")                  # the old address, without a key
    assert a.status_code == b.status_code == c.status_code == 404 and a.text == b.text == c.text
    assert looked == []


def test_the_plugin_list_gives_each_plugin_its_screen_folder(cfg):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", headers={"X-LBD-Token": "t"})
    try:
        (demo,) = [p for p in client.get("/api/plugins").json()["plugins"] if p["id"] == "lbd-demo"]
        assert demo["screen"] == "/plugin-ui/lbd-demo/"                  # its key: one per opening (review 2 #2)
        first, second = (client.post("/api/plugins/lbd-demo/screen-opening").json() for _ in range(2))
        assert first["screen"].startswith("/plugin-ui/lbd-demo/") and len(first["screen"].split("/")[3]) >= 16
        assert first["screen"] != second["screen"] and first["proof"] != second["proof"]
        assert client.post("/api/plugins/lbd-nothing/screen-opening").status_code == 404
    finally:
        state.close()


def test_a_screen_file_that_grew_past_4_mb_while_read_is_refused(viewer, monkeypatch):
    import pathlib

    from lbd_viewer import server

    client, state = viewer
    monkeypatch.setattr(pathlib.Path, "read_bytes", lambda self: b"x" * (server.PLUGIN_SCREEN_MAX + 1))
    r = client.get(screen(state) + "ui/screen.js")
    assert r.status_code == 400 and "larger than 4 MB" in r.json()["detail"]


@pytest.mark.parametrize("ui", ["../lbd-other/ui/index.html", "/abs/index.html", "C:/x/index.html", "", r"ui\index.html",
                                "ui//index.html", "./ui/index.html", "ui/index.js", r"\\host\s\index.html"])
def test_a_page_s_ui_outside_its_package_is_refused_by_the_manifest_check(ui):
    """Review #16: `ui` (and icons, a preset's file) are plain relative paths in the package; a page's
    `ui` is an .html file. `lbd plugin check` reports it with the key's path."""
    import tomllib

    from lbd.plugins.manifest import ManifestError, parse

    data = tomllib.loads((DEMO / "src" / "lbd_demo" / "lbd-plugin.toml").read_text(encoding="utf-8"))
    parse(data)                                                         # as it is: fine
    data["contributions"]["pages"][0]["ui"] = ui
    with pytest.raises(ManifestError, match=r"pages.*ui"):
        parse(data)


@pytest.mark.parametrize("key", ["icon", "file"])
def test_icons_and_a_preset_s_file_are_paths_in_the_package_too(key):
    import tomllib

    from lbd.plugins.manifest import ManifestError, parse

    data = tomllib.loads((DEMO / "src" / "lbd_demo" / "lbd-plugin.toml").read_text(encoding="utf-8"))
    if key == "icon":
        data["icon"] = "../../evil.svg"
    else:
        data["contributions"]["style_presets"][0]["file"] = "C:/Users/x/a.lbd.json"
    with pytest.raises(ManifestError, match="isn't a file in the plugin's package"):
        parse(data)


def test_a_screen_that_left_is_written_in_the_plugin_s_log(viewer):
    client, state = viewer
    client.headers["X-LBD-Token"] = "t"
    r = client.post("/api/plugins/lbd-demo/screen-left", json={"page": "demo_page"})
    assert r.status_code == 200
    text = r.json()["text"]
    assert text.startswith("LBD Demo ") and "left its screen" in text and "LBD closed the screen" in text
    log = (state.plugins.folder / "lbd-demo" / "plugin.log").read_text(encoding="utf-8")
    assert "WARNING" in log and "left its screen" in log
