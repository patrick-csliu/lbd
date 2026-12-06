"""Plan 30g step 3: `lbd plugin bundle` and `lbd plugin dev`. A bundle made from a plugin's project
is added through LBD Viewer's own add path (preview, then Add with what was shown), offline, and the
plugin works; with --include-deps the packages it lists are in the bundle, LBD's own left out. `dev`
starts lbd-view --plugin-dev, or says plainly that LBD Viewer isn't installed."""

import json
import os
import sys
import textwrap
import zipfile
from pathlib import Path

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
    assert cli.main(["plugin", "bundle", str(HELLO), "--out", str(tmp_path / "Hello.LBDPLUGIN")]) == 0  # any case
    assert cli.main(["plugin", "bundle", str(HELLO), "--out", str(tmp_path / "hello.zip")]) == 1
    capsys.readouterr()
    shown = client.post("/api/plugins/preview", json={"path": str(out)}).json()
    assert shown["kind"] == "bundle" and [(p["id"], p["usable"]) for p in shown["plugins"]] == [("lbd-hello", True)]
    r = add_shown(client, out)
    assert r.status_code == 200 and r.json()["added"] == ["lbd-hello"], r.text
    assert (state.plugins.folder / "lbd-hello" / "0.1.0" / "lbd_hello" / "lbd-plugin.toml").is_file()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    answer = client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"})
    assert answer.json()["result"]["value"] == "Hello, world!"


FAKE_PIP = textwrap.dedent("""
    # pip, as a test stands it in: `install --dry-run --report` chooses every wheel of FAKE_PIP_WHEELS
    # (the packages asked for and those they need), `download --no-deps NAME==VERSION...` copies those
    # wheels to --dest; each call's arguments are kept in FAKE_PIP_ARGS
    import json, os, shutil, sys
    args = sys.argv[1:]
    calls = json.load(open(os.environ["FAKE_PIP_ARGS"])) if os.path.exists(os.environ["FAKE_PIP_ARGS"]) else []
    json.dump(calls + [args], open(os.environ["FAKE_PIP_ARGS"], "w"))
    wheels = os.listdir(os.environ["FAKE_PIP_WHEELS"])
    if args[0] == "install":
        install = [{"metadata": {"name": w.split("-")[0], "version": w.split("-")[1]}} for w in wheels]
        json.dump({"install": install}, open(args[args.index("--report") + 1], "w"))
    else:
        dest = args[args.index("--dest") + 1]
        asked = {a.split("==")[0].replace("-", "_"): a.split("==")[1] for a in args if "==" in a}
        for w in wheels:
            if asked.get(w.split("-")[0]) == w.split("-")[1]:
                shutil.copy(os.path.join(os.environ["FAKE_PIP_WHEELS"], w), dest)
    """)


def test_include_deps_puts_the_packages_it_lists_in_the_bundle_and_leaves_lbds_own_out(viewer, tmp_path, monkeypatch,
                                                                                       capsys):
    client, state = viewer
    fake_app(tmp_path, monkeypatch, "lbd==3.2.0\nnumpy==1.0\n")               # what LBD has: the app's pins
    assert cli.main(["plugin", "new", "lbd-with-dep", "--in", str(tmp_path)]) == 0
    project = tmp_path / "lbd-with-dep"
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("dependencies = []",
                                                         'dependencies = ["lbd-test-dep>=1", "numpy>=1", "lbd>=3"]'),
                                            encoding="utf-8")
    wheels = tmp_path / "index"
    dep = package_wheel(wheels, "lbd-test-dep", "1.0", value="7", requires=["numpy"])
    package_wheel(wheels, "numpy", "1.0")                                 # LBD's own: never fetched
    (tmp_path / "fake_pip.py").write_text(FAKE_PIP, encoding="utf-8")
    monkeypatch.setenv("FAKE_PIP_WHEELS", str(wheels))
    monkeypatch.setenv("FAKE_PIP_ARGS", str(tmp_path / "args.json"))
    monkeypatch.setattr(bundling, "pip_command", lambda: [sys.executable, str(tmp_path / "fake_pip.py")])
    capsys.readouterr()
    assert cli.main(["plugin", "bundle", str(project), "--include-deps", "--platform", "macosx_11_0_arm64"]) == 0
    said = capsys.readouterr().out
    assert "Left out, LBD has them: lbd>=3, numpy>=1" in said and "for Python 3.12 (LBD Viewer's)" in said
    out = project / "dist" / "lbd-with-dep-0.1.0.lbdplugin"
    with zipfile.ZipFile(out) as zf:
        assert sorted(zf.namelist()) == [dep.name, "lbd_with_dep-0.1.0-py3-none-any.whl"]
    calls = json.loads((tmp_path / "args.json").read_text())
    resolved, other_system = calls[0], calls[1]
    assert resolved[:2] == ["install", "--dry-run"] and resolved[-1] == "lbd-test-dep>=1"      # LBD's own taken out
    constraints = (Path(resolved[resolved.index("-c") + 1])).name
    assert constraints == "lbd-constraints.txt" and "--platform" not in resolved
    assert other_system[other_system.index("--platform") + 1] == "macosx_11_0_arm64"
    downloads = [c for c in calls if c[0] == "download"]
    assert all("--no-deps" in c and "numpy==1.0" not in c and c[c.index("--python-version") + 1] == "3.12"
               for c in downloads) and [any(a.replace("_", "-") == "lbd-test-dep==1.0" for a in c) for c in downloads] == [True, True]
    shown = client.post("/api/plugins/preview", json={"path": str(out)}).json()
    [p] = shown["plugins"]
    assert p["usable"] and [(x["name"], x["source"]) for x in p["packages"]] == [("lbd-test-dep", "included")]
    assert add_shown(client, out).status_code == 200
    assert (state.plugins.folder / "lbd-with-dep" / "0.1.0" / "lbd_test_dep" / "__init__.py").is_file()


def test_include_deps_refuses_a_package_lbd_has_in_a_version_it_doesnt_accept(tmp_path, monkeypatch, capsys):
    fake_app(tmp_path, monkeypatch, "numpy==2.0\n")
    monkeypatch.setattr(bundling, "pip_command", lambda: pytest.fail("pip isn't run"))
    assert cli.main(["plugin", "new", "lbd-old-numpy", "--in", str(tmp_path)]) == 0
    project = tmp_path / "lbd-old-numpy"
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("dependencies = []", 'dependencies = ["numpy<1.0"]'),
                                            encoding="utf-8")
    assert cli.main(["plugin", "bundle", str(project), "--include-deps"]) == 1
    err = capsys.readouterr().err
    assert "lbd-old-numpy 0.1.0 needs numpy<1.0, and LBD has numpy " in err and "never replaced" in err
    assert cli.main(["plugin", "bundle", str(project), "--platform", "win_amd64"]) == 2


def _with_dep_project(tmp_path, monkeypatch, plugin_id, listed):
    """A plugin project listing `listed`, and pip stood in by FAKE_PIP with lbd-test-dep and numpy."""
    assert cli.main(["plugin", "new", plugin_id, "--in", str(tmp_path)]) == 0
    project = tmp_path / plugin_id
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("dependencies = []", f"dependencies = {json.dumps(listed)}"),
                                            encoding="utf-8")
    wheels = tmp_path / "index"
    dep = package_wheel(wheels, "lbd-test-dep", "1.0", value="7", requires=["numpy"])
    numpy = package_wheel(wheels, "numpy", "1.0")
    (tmp_path / "fake_pip.py").write_text(FAKE_PIP, encoding="utf-8")
    monkeypatch.setenv("FAKE_PIP_WHEELS", str(wheels))
    monkeypatch.setenv("FAKE_PIP_ARGS", str(tmp_path / "args.json"))
    monkeypatch.setattr(bundling, "pip_command", lambda: [sys.executable, str(tmp_path / "fake_pip.py")])
    return project, dep, numpy


def fake_app(tmp_path, monkeypatch, pins_text):
    """An installed LBD Viewer app here, holding the packages of `pins_text` (its `_pins.txt`)."""
    from lbd.plugins import packages

    app = tmp_path / "app"
    pins = app / "_internal" / "lbd_viewer" / packages.PINS_FILE
    pins.parent.mkdir(parents=True, exist_ok=True)
    pins.write_text(pins_text, encoding="utf-8")
    monkeypatch.setattr(packages, "app_folders", lambda: [app])


def test_include_deps_judges_what_lbd_holds_by_the_apps_pins_never_by_this_python(tmp_path, monkeypatch, capsys):
    """Review p35-install #2: the Python running `lbd plugin bundle` (a developer's, with scipy) isn't
    the app: a package it has is still bundled when the app's pins don't hold it, and without the
    app's pins every listed package but lbd itself is bundled, and the report says why."""
    from lbd.plugins import packages

    project, dep, numpy = _with_dep_project(tmp_path, monkeypatch, "lbd-judged", ["lbd-test-dep>=1", "numpy>=1"])
    monkeypatch.setattr(packages, "lbd_names", lambda: {"lbd", "lbd-viewer", "numpy", "lbd-test-dep"})  # this Python's
    fake_app(tmp_path, monkeypatch, "lbd==3.2.0\nnumpy==1.0\n")
    out = tmp_path / "with-app.lbdplugin"
    capsys.readouterr()
    assert cli.main(["plugin", "bundle", str(project), "--include-deps", "--out", str(out)]) == 0
    said = capsys.readouterr().out
    assert "Left out, LBD has them: numpy>=1 (" in said
    with zipfile.ZipFile(out) as zf:
        assert sorted(zf.namelist()) == sorted([dep.name, "lbd_judged-0.1.0-py3-none-any.whl"])

    monkeypatch.setattr(packages, "app_folders", lambda: [tmp_path / "no-app"])     # the app's pins aren't known
    out = tmp_path / "no-app.lbdplugin"
    assert cli.main(["plugin", "bundle", str(project), "--include-deps", "--out", str(out)]) == 0
    said = capsys.readouterr().out
    assert "Left out" not in said
    assert "Which packages LBD Viewer's app holds isn't known here" in said and "every package it lists" in said
    with zipfile.ZipFile(out) as zf:
        assert sorted(zf.namelist()) == sorted([dep.name, numpy.name, "lbd_judged-0.1.0-py3-none-any.whl"])


def test_the_wheels_entry_point_and_version_are_read_as_python_reads_them(tmp_path):
    assert bundling._entry_point_names("[lbd.plugins]\nlbd-fit2 = lbd_fit2:lbd-plugin.toml\n") == ["lbd-fit2"]
    assert "lbd-fit" not in bundling._entry_point_names("[lbd.plugins]\nlbd-fit2 = x:y\n")
    assert bundling._same_version("1.0-beta", "1.0b0") and not bundling._same_version("1.0", "1.1")
    with pytest.raises(bundling.BundleFailed, match="a package by its address"):
        bundling.leave_out_lbds_own(["pkg @ https://example.org/pkg.whl"], {}, "x 1.0")
    keep, left = bundling.leave_out_lbds_own(["lbd-test-dep>=1", "NumPy>=1", "lbd"], {"numpy": "2.0"}, "x 1.0")
    assert keep == ["lbd-test-dep>=1"] and left == ["NumPy>=1", "lbd"]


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


class Started:
    """subprocess.Popen as a test stands it in: the command kept, ended at once with exit status 0."""
    commands = []

    envs = []

    def __init__(self, command, env):
        Started.commands.append(command)
        Started.envs.append(env)

    def poll(self):
        return 0

    def wait(self):
        return 0


def test_dev_starts_lbd_view_with_the_plugin_folder(tmp_path, monkeypatch, capsys):
    Started.commands = started = []
    Started.envs = []
    monkeypatch.setattr(plugin_cli.subprocess, "Popen", Started)
    assert cli.main(["plugin", "dev", str(HELLO), "--port", "8799"]) == 0
    assert started == [[sys.executable, "-m", "lbd_viewer", "--plugin-dev", str(HELLO.resolve()), "--port", "8799"]]
    assert cli.main(["plugin", "dev", str(HELLO), "--dev", str(tmp_path)]) == 0          # lbd-view's own options
    assert started[-1][-2:] == ["--dev", str(tmp_path)]
    monkeypatch.chdir(HELLO)                                              # the folder you are in
    assert cli.main(["plugin", "dev"]) == 0 and started[-1][-1] == str(HELLO.resolve())
    assert cli.main(["plugin", "dev", "--dev"]) == 0 and started[-1][-2:] == [str(HELLO.resolve()), "--dev"]
    assert cli.main(["plugin", "dev", str(tmp_path)]) == 2
    assert "isn't a plugin's project folder (no pyproject.toml there)" in capsys.readouterr().err
    # the viewer is asked to write its address to a file of dev's own, removed when it ends
    address_files = [Path(env["LBD_ADDRESS_FILE"]) for env in Started.envs]
    assert len(set(address_files)) == len(address_files) and not any(f.parent.exists() for f in address_files)


def test_dev_prints_the_viewers_address_with_its_session_code(tmp_path):
    """Read from the file the viewer writes once it answers (LBD_ADDRESS_FILE): with --dev too, and
    when another viewer keeps the "running viewer" record."""
    class Running:
        def poll(self):
            return None

    address = tmp_path / "address.json"
    assert plugin_cli.address_of(Running(), address, wait=0.5) is None                  # not written (yet)
    address.write_text(json.dumps({"port": 8765, "token": "dev"}), encoding="utf-8")
    assert plugin_cli.address_of(Running(), address) == "http://127.0.0.1:8765/?token=dev"


def test_dev_refuses_when_a_viewer_runs_on_the_same_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "cfg"))
    running = {"port": 1, "token": "t", "pid": 4242, "settings": str(tmp_path / "cfg")}
    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: running)
    assert plugin_cli.viewer_on_same_settings()
    err = capsys.readouterr().err
    assert "already running on the same settings and Library" in err and "process 4242" in err
    assert "isn't started" in err and "`lbd-view --stop`" in err and "LBD_CONFIG_DIR" in err
    running["settings"] = str(tmp_path / "other")                         # scratch settings: no word
    assert not plugin_cli.viewer_on_same_settings() and capsys.readouterr().err == ""
    del running["settings"]                                               # a record that doesn't say: maybe
    assert plugin_cli.viewer_on_same_settings()
    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: None)
    assert not plugin_cli.viewer_on_same_settings()


def test_a_viewers_mark_in_the_settings_folder_while_it_runs(tmp_path, monkeypatch, capsys):
    """The mark a viewer holds in its settings folder (`running/<pid>.lock`): found while held, by
    `lbd plugin dev` too (a viewer whose record is in another runtime folder); one whose viewer
    ended (its lock gone with its process) is removed by the next look."""
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: None)
    folder = plugin_cli.settings_folder()
    assert plugin_cli.viewers_on(folder) == []
    mark = plugin_cli.SettingsMark(folder)
    mark.hold(8765)
    try:
        assert plugin_cli.viewers_on(folder) == [{"pid": os.getpid(), "port": 8765}]
        assert plugin_cli.viewer_on_same_settings()
        err = capsys.readouterr().err
        assert err.startswith("lbd plugin dev: LBD Viewer is already running on the same settings") and f"process {os.getpid()}" in err
        assert not plugin_cli.SettingsMark(tmp_path / "other").path.exists()
    finally:
        mark.release()
    assert plugin_cli.viewers_on(folder) == [] and not plugin_cli.viewer_on_same_settings()
    ended = plugin_cli.marks_folder(folder) / "4242.lock"                # a viewer that crashed: nothing holds it
    ended.write_text(json.dumps({"pid": 4242, "port": 1}), encoding="utf-8")
    assert plugin_cli.viewers_on(folder) == [] and not ended.exists()


def test_running_viewer_is_one_that_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_RUNTIME_DIR", str(tmp_path))
    assert plugin_cli.running_viewer() is None                            # no record
    (tmp_path / "server.json").write_text(json.dumps({"port": 9, "token": "t", "pid": 1}), encoding="utf-8")
    assert plugin_cli.running_viewer() is None                            # nothing answers there


def test_dev_without_lbd_viewer_says_how_to_get_it(monkeypatch, capsys, tmp_path):
    import importlib.util

    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "lbd_viewer" else real(name, *a))
    monkeypatch.setattr(plugin_cli.shutil, "which", lambda name: None)
    from lbd.plugins import packages

    app = tmp_path / "Programs" / "LBDViewer"
    monkeypatch.setattr(packages, "app_folders", lambda: [app])
    assert plugin_cli.viewer_command() is None
    assert cli.main(["plugin", "dev", str(HELLO)]) == 1
    err = capsys.readouterr().err
    assert "LBD Viewer isn't installed here" in err and f"lbd-view --plugin-dev {HELLO}" in err
    assert "LBD's installer" in err and "uv tool install --python 3.12" in err and "pip install lbd-viewer" not in err
    exe = app / ("lbd-view.exe" if os.name == "nt" else "lbd-view")         # the app LBD's installer put here
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert plugin_cli.viewer_command() == [str(exe)]
    monkeypatch.setattr(plugin_cli.shutil, "which", lambda name: "C:/LBD/lbd-view.exe" if name == "lbd-view" else None)
    assert plugin_cli.viewer_command() == ["C:/LBD/lbd-view.exe"]
