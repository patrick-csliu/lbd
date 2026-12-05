"""lbd.plugins.use: a script asks for an installed plugin's drawing; without it nothing of the
plugin is loaded."""

import sys

import pytest

from plugins_helpers import DEMO, install_copy, mini_manifest, plugin_project

import lbd.plugins
from lbd.plugins import using

POLAR = mini_manifest() + """
[[contributions.plot_types]]
name = "polar"
title = "Polar"
function = "lbd_mini.plots:draw_polar"
fallback = "curve"
projection = "polar"

  [contributions.plot_types.options.unit_circle]
  type = "boolean"
  title = "Show the unit circle"
  default = true
"""
PLOTS = "IMPORTED = True\n\ndef draw_polar(ax, data, *, unit_circle=True, ctx=None):\n    return 'drawn'\n"


@pytest.fixture
def clean(monkeypatch):
    """Each test starts with no plugin used, and forgets what it loaded."""
    monkeypatch.setattr(using, "_USED", {})
    monkeypatch.setattr(using, "_HOOKS", {})
    monkeypatch.delenv("LBD_NO_PLUGINS", raising=False)
    before = set(sys.modules)
    yield
    from lbd.plot import plugin_parts

    for pid in list(plugin_parts.PLUGINS):           # its drawing parts out of lbd.plot's places
        plugin_parts.remove(pid)
    for name in set(sys.modules) - before:
        if name.startswith(("lbd_mini", "lbd_demo")):
            del sys.modules[name]


@pytest.fixture
def mini(tmp_path, monkeypatch, clean):
    project = plugin_project(tmp_path / "project", POLAR, modules={"plots.py": PLOTS})
    site = install_copy(project, tmp_path / "site")
    monkeypatch.syspath_prepend(str(site))
    return site


def test_without_use_nothing_of_the_plugin_is_loaded(mini):
    assert using.hook("plot_types", "lbd-mini:polar") is None
    assert "lbd_mini.plots" not in sys.modules and lbd.plugins.used() == {}


def test_use_registers_its_drawing_hooks(mini):
    found = lbd.plugins.use("lbd-mini")
    assert (found.id, found.version, found.source) == ("lbd-mini", "1.0.0", "environment")
    draw = using.hook("plot_types", "lbd-mini:polar")
    assert draw is not None and draw(None, None) == "drawn"
    assert "lbd-mini" in lbd.plugins.used()
    assert lbd.plugins.use("lbd-mini") is found                 # again: nothing more


def test_use_of_a_plugin_that_isnt_installed_says_so(clean):
    with pytest.raises(lbd.plugins.PluginUnavailable, match=r"lbd-nothing isn't installed in this Python .*pip install lbd-nothing"):
        lbd.plugins.use("lbd-nothing")


def test_use_refuses_an_unusable_plugin(tmp_path, monkeypatch, clean):
    project = plugin_project(tmp_path / "project", mini_manifest(requires=">=99"))
    monkeypatch.syspath_prepend(str(install_copy(project, tmp_path / "site")))
    with pytest.raises(lbd.plugins.PluginUnavailable, match="needs LBD >=99"):
        lbd.plugins.use("lbd-mini")


def test_a_failing_import_names_the_plugin(tmp_path, monkeypatch, clean):
    project = plugin_project(tmp_path / "project", POLAR, modules={"plots.py": "raise ImportError('no scipy')\n"})
    monkeypatch.syspath_prepend(str(install_copy(project, tmp_path / "site")))
    with pytest.raises(lbd.plugins.PluginUnavailable, match=r"lbd-mini 1.0.0: importing lbd_mini.plots:draw_polar failed \(ImportError: no scipy\)"):
        lbd.plugins.use("lbd-mini")
    assert lbd.plugins.used() == {}


def test_plugins_turned_off(mini, monkeypatch):
    monkeypatch.setenv("LBD_NO_PLUGINS", "1")
    with pytest.raises(lbd.plugins.PluginUnavailable, match="LBD_NO_PLUGINS=1"):
        lbd.plugins.use("lbd-mini")


def test_use_loads_only_the_demos_drawing_code(tmp_path, monkeypatch, clean):
    """The demo's drawing parts are in one module (plan 30, 3c): `use` imports that one, none of
    the modules of its other parts."""
    monkeypatch.syspath_prepend(str(install_copy(DEMO, tmp_path / "site")))
    found = lbd.plugins.use("lbd-demo")
    assert found.usable and sorted(m for m in sys.modules if m.startswith("lbd_demo")) == ["lbd_demo", "lbd_demo.drawing"]
