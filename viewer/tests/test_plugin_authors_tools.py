"""Plan 30g step 3: `lbd plugin bundle` and `lbd plugin dev`. A bundle made from a plugin's project
is added through LBD Viewer's own add path (preview, then Add with what was shown), offline, and the
plugin works; with --include-deps the packages it lists are in the bundle, LBD's own left out. `dev`
starts lbd-view --plugin-dev, or says plainly that LBD Viewer isn't installed."""

import json
import sys
import textwrap
import zipfile

import pytest
from fastapi.testclient import TestClient

from lbd import cli
from lbd.plugins import bundling
from lbd.plugins import cli as plugin_cli
from lbd_viewer.pages import Pages
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app
from plugin_wheels import HELLO, add_shown, package_wheel


@pytest.fixture()
def viewer(cfg, monkeypatch):
    """A viewer with the real plugin host, offline: what a bundle needs must be in it."""
    monkeypatch.setenv("UV_NO_INDEX", "1")
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.delenv("UV_FIND_LINKS", raising=False)
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, environment=False, on_change=lambda r: None)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    yield client, state
    state.close()


def test_a_bundle_of_lbd_hello_adds_in_the_viewer_and_works(viewer, tmp_path, capsys):
    client, state = viewer
    out = tmp_path / "hello.lbdplugin"
    assert cli.main(["plugin", "bundle", str(HELLO), "--out", str(out)]) == 0
    said = capsys.readouterr().out
    assert f"Made {out}" in said and "lbd_hello-0.1.0-py3-none-any.whl" in said
    assert "Settings → Plugins → Add a plugin…" in said
    with zipfile.ZipFile(out) as zf:
        assert zf.namelist() == ["lbd_hello-0.1.0-py3-none-any.whl"]
    shown = client.post("/api/plugins/preview", json={"path": str(out)}).json()
    assert shown["kind"] == "bundle" and [(p["id"], p["usable"]) for p in shown["plugins"]] == [("lbd-hello", True)]
    r = add_shown(client, out)
    assert r.status_code == 200 and r.json()["added"] == ["lbd-hello"], r.text
    assert (state.plugins.folder / "lbd-hello" / "0.1.0" / "lbd_hello" / "lbd-plugin.toml").is_file()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    answer = client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
    assert answer.json()["result"]["value"] == "Hello, world!"


FAKE_PIP = textwrap.dedent("""
    # pip download, as a test stands it in: every wheel of FAKE_PIP_WHEELS copied to --dest (the
    # packages asked for and those they need), the arguments kept in FAKE_PIP_ARGS
    import json, os, shutil, sys
    args = sys.argv[1:]
    json.dump(args, open(os.environ["FAKE_PIP_ARGS"], "w"))
    dest = args[args.index("--dest") + 1]
    for name in os.listdir(os.environ["FAKE_PIP_WHEELS"]):
        shutil.copy(os.path.join(os.environ["FAKE_PIP_WHEELS"], name), dest)
    """)


def test_include_deps_puts_the_packages_it_lists_in_the_bundle_and_leaves_lbds_own_out(viewer, tmp_path, monkeypatch,
                                                                                       capsys):
    client, state = viewer
    assert cli.main(["plugin", "new", "lbd-with-dep", "--in", str(tmp_path)]) == 0
    project = tmp_path / "lbd-with-dep"
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("dependencies = []", 'dependencies = ["lbd-test-dep>=1"]'),
                                            encoding="utf-8")
    wheels = tmp_path / "index"
    dep = package_wheel(wheels, "lbd-test-dep", "1.0", value="7", requires=["numpy"])
    package_wheel(wheels, "numpy", "1.0")                                 # LBD's own: never bundled
    (tmp_path / "fake_pip.py").write_text(FAKE_PIP, encoding="utf-8")
    monkeypatch.setenv("FAKE_PIP_WHEELS", str(wheels))
    monkeypatch.setenv("FAKE_PIP_ARGS", str(tmp_path / "args.json"))
    monkeypatch.setattr(bundling, "pip_command", lambda: [sys.executable, str(tmp_path / "fake_pip.py")])
    capsys.readouterr()
    assert cli.main(["plugin", "bundle", str(project), "--include-deps"]) == 0
    out = project / "dist" / "lbd-with-dep-0.1.0.lbdplugin"
    with zipfile.ZipFile(out) as zf:
        assert sorted(zf.namelist()) == [dep.name, "lbd_with_dep-0.1.0-py3-none-any.whl"]
    args = json.loads((tmp_path / "args.json").read_text())
    assert args[0] == "download" and "--only-binary=:all:" in args and args[-1] == "lbd-test-dep>=1"
    assert args[args.index("--python-version") + 1] == f"{sys.version_info[0]}.{sys.version_info[1]}"
    shown = client.post("/api/plugins/preview", json={"path": str(out)}).json()
    [p] = shown["plugins"]
    assert p["usable"] and [(x["name"], x["source"]) for x in p["packages"]] == [("lbd-test-dep", "included")]
    assert add_shown(client, out).status_code == 200
    assert (state.plugins.folder / "lbd-with-dep" / "0.1.0" / "lbd_test_dep" / "__init__.py").is_file()


def test_without_include_deps_the_listed_packages_are_said(tmp_path, capsys):
    assert cli.main(["plugin", "new", "lbd-lists", "--in", str(tmp_path)]) == 0
    project = tmp_path / "lbd-lists"
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("dependencies = []", 'dependencies = ["lbd-test-dep>=1"]'),
                                            encoding="utf-8")
    assert cli.main(["plugin", "bundle", str(project)]) == 0
    assert "It lists packages (lbd-test-dep>=1): LBD Viewer downloads those it doesn't have" in capsys.readouterr().out


def test_a_project_lbd_cant_use_or_a_wheel_without_its_manifest_is_refused(tmp_path, capsys):
    assert cli.main(["plugin", "new", "lbd-broken", "--in", str(tmp_path)]) == 0
    project = tmp_path / "lbd-broken"
    manifest = project / "src" / "lbd_broken" / "lbd-plugin.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('name = "Broken"', 'name = "Broken"\ncolour = 1'),
                        encoding="utf-8")
    assert cli.main(["plugin", "bundle", str(project)]) == 1
    err = capsys.readouterr().err
    assert "unknown key 'colour'" in err and "Fix it first (lbd plugin check" in err
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("\ncolour = 1", ""), encoding="utf-8")
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace('packages = ["src/lbd_broken"]', 'packages = ["src/lbd_broken/x"]'),
                                            encoding="utf-8")
    (project / "src" / "lbd_broken" / "x").mkdir()
    (project / "src" / "lbd_broken" / "x" / "__init__.py").write_text("", encoding="utf-8")
    assert cli.main(["plugin", "bundle", str(project)]) == 1
    assert "doesn't hold its manifest lbd_broken/lbd-plugin.toml" in capsys.readouterr().err
    assert not (project / "dist").exists()


def test_dev_starts_lbd_view_with_the_plugin_folder(tmp_path, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(plugin_cli.subprocess, "call", lambda command, env: started.append(command) or 0)
    assert cli.main(["plugin", "dev", str(HELLO), "--port", "8799"]) == 0
    assert started == [[sys.executable, "-m", "lbd_viewer", "--plugin-dev", str(HELLO.resolve()), "--port", "8799"]]
    monkeypatch.chdir(HELLO)                                              # the folder you are in
    assert cli.main(["plugin", "dev"]) == 0 and started[-1][-1] == str(HELLO.resolve())
    assert cli.main(["plugin", "dev", str(tmp_path)]) == 2
    assert "isn't a plugin's project folder (no pyproject.toml there)" in capsys.readouterr().err


def test_dev_without_lbd_viewer_says_how_to_get_it(monkeypatch, capsys):
    import importlib.util

    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "lbd_viewer" else real(name, *a))
    monkeypatch.setattr(plugin_cli.shutil, "which", lambda name: None)
    assert plugin_cli.viewer_command() is None
    assert cli.main(["plugin", "dev", str(HELLO)]) == 1
    err = capsys.readouterr().err
    assert "LBD Viewer isn't installed here" in err and f"lbd-view --plugin-dev {HELLO}" in err
    monkeypatch.setattr(plugin_cli.shutil, "which", lambda name: "C:/LBD/lbd-view.exe" if name == "lbd-view" else None)
    assert plugin_cli.viewer_command() == ["C:/LBD/lbd-view.exe"]
