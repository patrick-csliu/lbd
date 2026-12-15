"""The packages a plugin's project folder lists, when it is added with Add a plugin…: shown, then
installed beside LBD's plugin folder, never into the project. Found in the installed app, which
has only LBD's own packages: Fit added from its folder was turned on without a word and then
failed at its first fit with "No module named 'scipy'".

`uv` finds the packages in a folder of wheels the test makes (nothing is downloaded)."""

import json
import os
import sys

import pytest

from lbd_viewer import plugin_draw, plugin_install
from lbd_viewer.plugin_host import PluginHost
from lbd_viewer.plugin_install import packages_folder
from plugin_helpers import commands, make_plugin
from plugin_wheels import package_wheel, shown_package

from test_plugin_packages import index  # noqa: F401  (the fixture)
from test_plugin_routes import _plugin, viewer  # noqa: F401  (the fixture)

CODE = """
    def value():
        import lbd_test_dep
        return lbd_test_dep.VALUE
"""


def _project(tmp_path, *requires, plugin_id="lbd-needs"):
    folder = make_plugin(tmp_path / "projects", plugin_id, CODE, commands("value"), name="Needs")
    _list(folder, *requires)
    return folder


def _list(folder, *requires):
    """Write the project's `dependencies`."""
    file = folder / "pyproject.toml"
    lines = [ln for ln in file.read_text(encoding="utf-8").splitlines() if not ln.startswith("dependencies")]
    lines.insert(lines.index("[project]") + 1, f"dependencies = {json.dumps(list(requires))}")
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _preview(client, folder):
    r = client.post("/api/plugins/preview", json={"path": str(folder)})
    assert r.status_code == 200, r.text
    return r.json()


def _add(client, folder):
    """As the page does: read, then Add with the packages shown."""
    shown = _preview(client, folder)
    return client.post("/api/plugins/add", json={
        "path": str(folder), "packages": {p["id"]: [shown_package(x) for x in p["packages"]] for p in shown["plugins"]}})


def _files(folder):
    """The project's files, without Python's own __pycache__ (written where Python may write bytecode)."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if "__pycache__" not in p.parts)


def test_they_are_shown_then_installed_outside_the_project_and_the_plugin_finds_them(viewer, tmp_path, index):
    client, state, *_ = viewer
    package_wheel(index, "lbd-test-dep", "1.2", value="42")
    folder = _project(tmp_path, "lbd-test-dep>=1.0", "numpy")
    before, packages = _files(folder), packages_folder(state.plugins.folder)

    shown = _preview(client, folder)
    [plugin] = shown["plugins"]
    assert shown["kind"] == "project" and plugin["usable"]
    assert [(p["name"], p["version"], p["source"]) for p in plugin["packages"]] == [("lbd-test-dep", "1.2", "download")]
    assert plugin["download"] > 0 and not packages.exists()                 # shown, nothing installed

    r = client.post("/api/plugins/add", json={"path": str(folder)})         # not shown first: refused
    assert r.status_code == 409 and "lbd-test-dep==1.2" in r.json()["detail"] and not packages.exists()
    assert client.get("/api/plugins").json()["plugins"] == []

    assert _add(client, folder).status_code == 200
    assert (packages / "lbd-needs" / "lbd_test_dep").is_dir() and _files(folder) == before
    client.post("/api/plugins/lbd-needs/on").raise_for_status()
    found = state.plugins.get("lbd-needs")
    assert plugin_draw.packages_in(found) == {"lbd-test-dep": "1.2"}        # a figure's clash check sees them
    host = PluginHost(state.plugins, warm=False)
    try:
        assert host.call("lbd-needs", "commands/value").value == 42      # in the plugin's own process
    finally:
        host.close()

    client.delete("/api/plugins/lbd-needs").raise_for_status()
    assert not (packages / "lbd-needs").exists() and _files(folder) == before


def test_a_package_that_cant_be_had_is_said_before_anything_is_added(viewer, tmp_path, index):
    client, state, *_ = viewer
    folder = _project(tmp_path, "lbd-nowhere")
    [plugin] = _preview(client, folder)["plugins"]
    assert not plugin["usable"] and "lbd-nowhere" in plugin["error"]
    r = _add(client, folder)
    assert r.status_code == 409 and "lbd-nowhere" in r.json()["detail"]
    _list(folder, "numpy<1")
    [plugin] = _preview(client, folder)["plugins"]
    assert not plugin["usable"] and "LBD's own packages are never replaced" in plugin["error"]
    assert client.get("/api/plugins").json()["plugins"] == []


@pytest.mark.parametrize("requires", [(), ("pytest>=1",), ('lbd-nowhere; python_version < "3"',)])
def test_nothing_is_installed_when_the_python_lbd_runs_with_has_them(viewer, tmp_path, index, requires):
    """No `uv`, no internet: a script may add such a folder by its path alone, as before."""
    client, state, *_ = viewer
    folder = _project(tmp_path, *requires)
    assert _preview(client, folder)["plugins"][0]["packages"] == []
    client.post("/api/plugins/add", json={"path": str(folder)}).raise_for_status()
    client.post("/api/plugins/lbd-needs/on").raise_for_status()
    assert not packages_folder(state.plugins.folder).exists()


def test_a_missing_package_is_named_with_what_to_do_not_a_python_error(viewer, tmp_path, index):
    """One added by an older LBD (nothing was installed), or a package listed since it was added."""
    from lbd_viewer.plugin_state import PluginRefused

    client, state, *_ = viewer
    folder = _project(tmp_path)
    assert _add(client, folder).status_code == 200
    client.post("/api/plugins/lbd-needs/on").raise_for_status()
    package_wheel(index, "lbd-test-dep", "1.0")
    _list(folder, "lbd-test-dep>=1")
    state.plugins.state.turn_on(state.plugins.get("lbd-needs"), folder)     # on, as the older LBD left it
    with state.plugins._lock:
        state.plugins._found = None
    with pytest.raises(PluginRefused, match="needs lbd-test-dep>=1, which isn't installed for it. Press Remove…"):
        state.plugins.check_before_start(state.plugins.get("lbd-needs"))
    r = client.post("/api/plugins/lbd-needs/on")
    assert r.status_code == 409 and "add its folder again" in r.json()["detail"]

    client.delete("/api/plugins/lbd-needs").raise_for_status()              # what the words say works
    assert _add(client, folder).status_code == 200
    client.post("/api/plugins/lbd-needs/on").raise_for_status()
    state.plugins.check_before_start(state.plugins.get("lbd-needs"))


def test_packages_of_a_project_that_is_no_more_go_at_the_next_start(viewer, tmp_path, index):
    client, state, *_ = viewer
    package_wheel(index, "lbd-test-dep", "1.0")
    assert _add(client, _project(tmp_path, "lbd-test-dep")).status_code == 200
    packages = packages_folder(state.plugins.folder)
    (packages / "lbd-gone").mkdir()
    state.plugins.tidy()
    assert [p.name for p in packages.iterdir()] == ["lbd-needs"]


# ---- the Python `uv` downloads for the installed app, where Windows refuses the link to it


@pytest.mark.skipif(os.name != "nt", reason="the link is refused on Windows only")
def test_the_apps_uv_uses_its_python_by_its_own_folder_never_by_the_link(tmp_path, monkeypatch):
    """LBD Viewer opened at the end of setup: "untrusted mount point" (error 448) for `uv`'s link."""
    import _winapi

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("UV_PYTHON_INSTALL_DIR", raising=False)
    uv = plugin_install.Uv("uv", tmp_path)
    now = f"{sys.version_info.major}.{sys.version_info.minor}"
    assert uv.python_args() == ["--python", now, "--managed-python"]        # none there yet: uv downloads it

    def download(*versions):
        for v in versions:
            (tmp_path / "python" / f"cpython-{v}-windows-x86_64-none").mkdir(parents=True)
            (tmp_path / "python" / f"cpython-{v}-windows-x86_64-none" / "python.exe").write_bytes(b"")

    runs = []

    def run(args, why, work=None):                                          # as uv: downloads, then is refused its link
        runs.append(uv.python_args())
        if len(runs) == 1:
            download(f"{now}.9", f"{now}.10", "2.7.1")
            _winapi.CreateJunction(str(tmp_path / "python" / f"cpython-{now}.9-windows-x86_64-none"),
                                   str(tmp_path / "python" / f"cpython-{now}-windows-x86_64-none"))
            raise plugin_install.UvFailed("untrusted mount point (os error 448)")
        return "done"

    monkeypatch.setattr(uv, "_run", run)
    assert uv.run([], "work out the packages") == "done"
    assert runs[1] == ["--python", str(tmp_path / "python" / f"cpython-{now}.10-windows-x86_64-none" / "python.exe")]

    def fails(args, why, work=None):
        runs.append(None)
        raise plugin_install.UvFailed("no such package")

    monkeypatch.setattr(uv, "_run", fails)
    with pytest.raises(plugin_install.UvFailed, match="no such package"):
        uv.run([], "work out the packages")
    assert len(runs) == 3                                                   # any other failure: said at once


def test_uv_never_looks_at_the_folder_lbd_was_started_in(tmp_path, monkeypatch):
    """A `.venv` there was looked at, and one behind a link ended the reading (error 448)."""
    monkeypatch.chdir(tmp_path)
    uv = plugin_install.Uv(sys.executable, tmp_path / "plugin-tools")
    monkeypatch.setattr(uv, "python_args", lambda: [])
    assert uv.run(["-c", "import os; print(os.getcwd())"], "look").strip() == str((tmp_path / "plugin-tools").resolve())
    (tmp_path / "wheels").mkdir()
    monkeypatch.setenv("UV_FIND_LINKS", "wheels,https://example.org/simple")
    assert plugin_install._find_links([]) == ["--find-links", str(tmp_path / "wheels"), "--find-links", "https://example.org/simple"]
