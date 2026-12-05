"""lbd.plugins.discover: plugins found by entry point, in LBD's plugin folder and in development
folders; never by importing them, never in a data folder."""

import subprocess
import sys

import pytest

from plugins_helpers import CRASH, DEMO, install_copy, mini_manifest, plugin_project

from lbd.plugins import discover
from lbd.plugins.discovery import default_plugin_folder, in_development_folder, normalize

FAILS_ON_IMPORT = 'raise RuntimeError("the plugin was imported")\n'


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A scratch folder on sys.path, as a site-packages with plugins installed into it."""
    folder = tmp_path / "site"
    folder.mkdir()
    monkeypatch.syspath_prepend(str(folder))
    return folder


def ids(found):
    return [(f.id, f.version, f.source) for f in found]


def test_the_test_plugins_found_as_development_folders():
    found = discover(environment=False, dev_folders=[DEMO, CRASH])
    assert ids(found) == [("lbd-crash", "0.1.0", "development"), ("lbd-demo", "0.1.0", "development")]
    demo = found[1]
    assert demo.usable and demo.found_by == "pyproject.toml"
    assert demo.path_entry == DEMO / "src" and demo.where == DEMO / "src" / "lbd_demo" / "lbd-plugin.toml"
    assert demo.name == "LBD Demo"
    assert demo.metadata["homepage"] == "https://example.org/lbd-demo"      # [project.urls] Homepage (plan 35 §19a)


def test_found_by_entry_point_through_record(site):
    install_copy(DEMO, site)
    found = [f for f in discover() if f.id == "lbd-demo"]
    assert len(found) == 1
    f = found[0]
    assert (f.source, f.found_by, f.path_entry) == ("environment", "RECORD", None)
    assert f.usable and f.where == site / "lbd_demo" / "lbd-plugin.toml"
    assert f.metadata["summary"].startswith("LBD's test plugin")
    assert f.metadata["homepage"] == "https://example.org/lbd-demo"         # the package's Project-URL


def test_an_editable_install_found_through_its_package_folder(site):
    install_copy(DEMO, site, manifest_in_record=False)
    (f,) = [f for f in discover() if f.id == "lbd-demo"]
    assert f.usable and f.found_by == "package folder"


def test_found_in_lbds_plugin_folder(tmp_path):
    plugins = tmp_path / "plugins"
    install_copy(DEMO, plugins / "lbd-demo" / "0.1.0")
    install_copy(DEMO, plugins / "lbd-demo" / "0.2.0", version="0.2.0")      # an update keeps the old one
    found = discover(environment=False, plugin_folder=plugins)
    assert ids(found) == [("lbd-demo", "0.1.0", "folder"), ("lbd-demo", "0.2.0", "folder")]
    assert all(f.usable for f in found)
    assert found[1].path_entry == plugins / "lbd-demo" / "0.2.0"


def test_a_plugin_in_the_wrong_folder_of_the_plugin_folder(tmp_path):
    plugins = tmp_path / "plugins"
    install_copy(DEMO, plugins / "lbd-demo" / "9.9.9")
    (plugins / "lbd-empty" / "1.0.0").mkdir(parents=True)
    found = discover(environment=False, plugin_folder=plugins)
    assert "a plugin's folder is <id>/<version>" in next(f for f in found if f.id == "lbd-demo").error
    assert "no plugin package" in next(f for f in found if f.id == "lbd-empty").error


def test_discovery_never_imports_a_plugin(site, tmp_path):
    install_copy(DEMO, site, init_text=FAILS_ON_IMPORT)
    install_copy(CRASH, tmp_path / "plugins" / "lbd-crash" / "0.1.0", init_text=FAILS_ON_IMPORT)
    found = discover(plugin_folder=tmp_path / "plugins", dev_folders=[DEMO])
    assert all(f.manifest is not None for f in found)
    assert not [m for m in sys.modules if m.startswith(("lbd_demo", "lbd_crash"))]


def test_importing_lbd_and_lbd_plot_loads_no_plugin():
    code = ("import sys, lbd, lbd.plot\n"
            "loaded = [m for m in sys.modules if m.startswith(('lbd.plugins', 'lbd_demo', 'lbd_crash'))]\n"
            "assert not loaded, loaded\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_nothing_is_found_in_a_data_folder(tmp_path, monkeypatch):
    """A data folder can't bring a plugin: not as the current folder, not on sys.path."""
    data = tmp_path / "data"
    install_copy(DEMO, data)
    (data / "sweep.lbd").write_bytes(b"")
    monkeypatch.chdir(data)
    monkeypatch.syspath_prepend("")
    monkeypatch.syspath_prepend(str(data))
    assert [f for f in discover() if f.id == "lbd-demo"] == []          # the current folder
    other = tmp_path / "elsewhere"
    other.mkdir()
    monkeypatch.chdir(other)
    assert [f for f in discover(data_folders=[tmp_path])] == [] or \
        all(f.id != "lbd-demo" for f in discover(data_folders=[tmp_path]))
    assert [f.id for f in discover() if f.id == "lbd-demo"] == ["lbd-demo"]   # on sys.path, not a data folder


def test_a_plugin_for_another_lbd_is_listed_not_usable(tmp_path):
    project = plugin_project(tmp_path / "mini", mini_manifest(requires=">=99"))
    (f,) = in_development_folder(project)
    assert f.manifest is not None and not f.usable
    assert "lbd-mini 1.0.0 needs LBD >=99; this is LBD" in f.error


def test_a_broken_manifest_is_listed_with_its_reason(tmp_path):
    project = plugin_project(tmp_path / "mini", mini_manifest().replace('name = "Mini"', 'name = "Mini"\ncolour = 1'))
    (f,) = in_development_folder(project)
    assert f.manifest is None and "the top level: unknown key 'colour'" in f.error


def test_id_must_be_the_package_and_entry_point_name(tmp_path):
    project = plugin_project(tmp_path / "mini", mini_manifest(id="lbd-other"))
    (f,) = in_development_folder(project)
    assert "its entry point is named 'lbd-mini' but its manifest's id is 'lbd-other'" in f.error


def test_a_development_folder_needs_a_version_and_a_project(tmp_path):
    project = plugin_project(tmp_path / "mini", mini_manifest())
    text = (project / "pyproject.toml").read_text(encoding="utf-8").replace('version = "1.0.0"\n', "")
    (project / "pyproject.toml").write_text(text, encoding="utf-8")
    (f,) = in_development_folder(project)
    assert "write the version" in f.error
    (f,) = in_development_folder(tmp_path / "nothing")
    assert "not a plugin project" in f.error


def test_the_same_id_in_two_places_uses_the_development_folder(site, tmp_path):
    install_copy(DEMO, site)
    install_copy(DEMO, tmp_path / "plugins" / "lbd-demo" / "0.1.0")
    found = [f for f in discover(plugin_folder=tmp_path / "plugins", dev_folders=[DEMO]) if f.id == "lbd-demo"]
    assert [f.source for f in found] == ["development", "folder", "environment"]
    assert found[0].usable
    assert all("is not used: lbd-demo is also added as a development folder" in f.error for f in found[1:])


def test_two_packages_with_one_id_in_one_place_are_both_refused(site, tmp_path):
    install_copy(DEMO, site)
    second = tmp_path / "site2"
    install_copy(DEMO, second, version="0.2.0")
    sys.path.insert(0, str(second))
    try:
        found = [f for f in discover() if f.id == "lbd-demo"]
    finally:
        sys.path.remove(str(second))
    assert len(found) == 2 and all("is installed twice" in f.error for f in found)


def test_names_and_the_plugin_folder():
    assert normalize("LBD_Demo.x") == "lbd-demo-x"
    assert default_plugin_folder().name == "plugins"
