"""Plan 30f step 2: the packages a plugin lists. The missing ones are shown first (with sizes),
then installed into the plugin's own folder only, constrained by LBD's own versions; LBD's own
packages are never installed again nor replaced (a clash is refused with the names and the
versions); a package that only exists for another Python or system is refused with the reason.

Nothing is downloaded: `uv` finds the packages in a folder of wheels the test makes (its own
settings `UV_NO_INDEX`, `UV_FIND_LINKS`, `UV_OFFLINE`), as an index would offer them."""

import hashlib
import importlib.metadata as md
import importlib.util

import pytest

from lbd_viewer import plugin_install
from plugin_wheels import HELLO, add_shown, package_wheel, plugin_wheel, shown_body

from test_plugin_routes import _plugin, viewer  # noqa: F401  (the fixture)

NUMPY = md.version("numpy")


@pytest.fixture()
def index(tmp_path, monkeypatch):
    """A folder of wheels `uv` looks in instead of the internet."""
    folder = tmp_path / "index"
    folder.mkdir()
    monkeypatch.setenv("UV_NO_INDEX", "1")
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.setenv("UV_FIND_LINKS", str(folder))
    # a uv cache of the test's own: one holding an index's list of a package of LBD's (GitHub's, its
    # files pruned) makes offline uv look for that package there, not at LBD's stand-in
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    return folder


def _needs(tmp_path, *requires, version="0.1.0"):
    """lbd-hello's wheel, listing `requires`."""
    return plugin_wheel(HELLO, tmp_path / f"plugin-{version}", version=version, requires=list(requires))


def test_the_missing_packages_are_shown_first_then_installed_into_the_plugins_folder_only(viewer, tmp_path, index):
    client, state, *_ = viewer
    dep = package_wheel(index, "lbd-test-dep", "1.2", requires=[f"numpy>={NUMPY}"])   # numpy: LBD's own
    package_wheel(index, "lbd-test-dep", "0.9")
    wheel = _needs(tmp_path, "lbd-test-dep>=1.0", "numpy")
    [shown] = client.post("/api/plugins/preview", json={"path": str(wheel)}).json()["plugins"]
    assert shown["usable"], shown["error"]
    assert shown["packages"] == [{"name": "lbd-test-dep", "version": "1.2", "source": "download",
                                  "size": dep.stat().st_size, "sha256": hashlib.sha256(dep.read_bytes()).hexdigest()}]
    assert shown["download"] == dep.stat().st_size
    folder = state.plugins.folder / "lbd-hello" / "0.1.0"
    assert not folder.exists()                                            # shown, nothing installed

    r = client.post("/api/plugins/add", json=shown_body(client.post("/api/plugins/preview", json={"path": str(wheel)}).json(), wheel))
    assert r.status_code == 200, r.text
    assert (folder / "lbd_test_dep" / "__init__.py").read_text() == "VALUE = 1\n"
    assert (folder / "lbd_test_dep-1.2.dist-info").is_dir()
    assert not (folder / "numpy").exists()                                # LBD's own: never installed again
    assert importlib.util.find_spec("lbd_test_dep") is None               # nowhere but in the plugin's folder
    assert _plugin(client, "lbd-hello")["usable"] and not _plugin(client, "lbd-hello")["on"]
    assert md.version("numpy") == NUMPY


def test_a_clash_with_lbds_own_packages_is_refused_with_the_names_and_versions(viewer, tmp_path, index):
    client, state, *_ = viewer
    wheel = _needs(tmp_path, "numpy<1")
    [shown] = client.post("/api/plugins/preview", json={"path": str(wheel)}).json()["plugins"]
    assert not shown["usable"]
    assert f"lbd-hello needs numpy<1, and LBD has numpy {NUMPY}" in shown["error"]
    assert "LBD's own packages are never replaced" in shown["error"]
    r = add_shown(client, wheel)
    assert r.status_code == 409 and f"numpy {NUMPY}" in r.json()["detail"] and r.json()["cause"] == "a plugin"
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_clash_deeper_down_is_refused_too(viewer, tmp_path, index):
    """A package the plugin needs, which needs another numpy: uv says why."""
    client, state, *_ = viewer
    package_wheel(index, "lbd-test-dep", "1.0", requires=["numpy<1"])
    [shown] = client.post("/api/plugins/preview", json={"path": str(_needs(tmp_path, "lbd-test-dep"))}).json()["plugins"]
    assert not shown["usable"] and "can't be installed next to LBD's own" in shown["error"]
    assert "numpy" in shown["error"] and "lbd-test-dep" in shown["error"]


def test_a_package_that_cant_be_found_or_has_no_wheel_for_here_is_refused(viewer, tmp_path, index):
    client, *_ = viewer
    [shown] = client.post("/api/plugins/preview", json={"path": str(_needs(tmp_path, "lbd-nowhere"))}).json()["plugins"]
    assert not shown["usable"] and "lbd-nowhere" in shown["error"] and "uv said" in shown["error"]
    package_wheel(index, "lbd-other-system", "1.0", tag="cp27-cp27m-win32")
    [shown] = client.post("/api/plugins/preview", json={"path": str(_needs(tmp_path, "lbd-other-system"))}).json()["plugins"]
    assert not shown["usable"] and "lbd-other-system" in shown["error"]


def test_packages_that_changed_since_they_were_shown_are_refused(viewer, tmp_path, index):
    client, state, *_ = viewer
    package_wheel(index, "lbd-test-dep", "1.0")
    wheel = _needs(tmp_path, "lbd-test-dep")
    answer = client.post("/api/plugins/preview", json={"path": str(wheel)}).json()
    [shown] = answer["plugins"]
    assert [p["version"] for p in shown["packages"]] == ["1.0"]
    package_wheel(index, "lbd-test-dep", "1.1")                      # a new release meanwhile
    r = client.post("/api/plugins/add", json=shown_body(answer, wheel))
    assert r.status_code == 409 and "changed since they were shown" in r.json()["detail"]
    assert "lbd-test-dep==1.1" in r.json()["detail"] and not (state.plugins.folder / "lbd-hello").exists()


def test_a_plugin_without_uv_can_still_be_added_when_it_needs_nothing(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    state.plugins.adding.uv.program = None
    r = add_shown(client, _needs(tmp_path))
    assert r.status_code == 200, r.text
    [shown] = client.post("/api/plugins/preview", json={"path": str(_needs(tmp_path, "lbd-test-dep", version="0.2.0"))}).json()["plugins"]
    assert not shown["usable"] and "(uv) wasn't found" in shown["error"]


def test_lbds_own_packages_are_its_pythons_or_the_apps_list(monkeypatch, tmp_path):
    pins = plugin_install.lbd_pins()
    assert pins["numpy"] == NUMPY and "lbd-viewer" in pins
    monkeypatch.setattr(plugin_install.sys, "frozen", True, raising=False)
    monkeypatch.setattr(plugin_install, "__file__", str(tmp_path / "plugin_install.pyc"))
    (tmp_path / plugin_install.PINS_FILE).write_text("numpy==1.2.3\nMatplotlib==3.0\n", encoding="utf-8")
    assert plugin_install.lbd_pins() == {"numpy": "1.2.3", "matplotlib": "3.0"}
    (tmp_path / plugin_install.PINS_FILE).unlink()
    with pytest.raises(plugin_install.PluginRefused, match="Install LBD again"):
        plugin_install.lbd_pins()
