"""Plan 30f step 4: adding a plugin from its file in Settings → Plugins → Add a plugin…: what it
adds, the packages it installs (with sizes, those to download marked) and what it declares are
shown before anything is installed or run; Cancel installs nothing; Add leaves it off. `uv` finds
the packages in a folder of wheels the test makes (never the internet)."""

import sys
from pathlib import Path

import pytest
from pageui import app_menu, open_settings, toast
from playwright.sync_api import expect

from lbd_viewer import plugin_install, server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plugin_helpers import commands, make_plugin  # noqa: E402
from plugin_wheels import HELLO, bundle, package_wheel, plugin_wheel, shown_body  # noqa: E402


@pytest.fixture(scope="module")
def lbd_lists():
    """LBD's own packages, their extras and its modules, read once for this file's tests. A new
    viewer reads them the first time a page reads a plugin file (scanning every installed package:
    seconds here, longer when other suites run beside), which would otherwise count against the
    page's step that waits for what the file holds."""
    return plugin_install.lbd_pins(), plugin_install.lbd_extras(), plugin_install.lbd_modules()


@pytest.fixture(autouse=True)
def lists_read_once(lbd_lists, monkeypatch):
    pins, extras, modules = lbd_lists
    monkeypatch.setattr(plugin_install, "lbd_pins", lambda: dict(pins))
    monkeypatch.setattr(plugin_install, "lbd_extras", lambda: {k: list(v) for k, v in extras.items()})
    monkeypatch.setattr(plugin_install, "lbd_modules", lambda: modules)


def test_a_file_shows_its_packages_first_cancel_installs_nothing_and_add_leaves_it_off(viewer, new_page, tmp_path,
                                                                                      monkeypatch):
    index = tmp_path / "index"
    package_wheel(index, "lbd-test-dep", "1.0")
    for name, value in (("UV_NO_INDEX", "1"), ("UV_OFFLINE", "1"), ("UV_FIND_LINKS", str(index)),
                        ("UV_CACHE_DIR", str(tmp_path / "uv-cache"))):   # its own: see test_plugin_packages.py's index
        monkeypatch.setenv(name, value)
    wheel = plugin_wheel(HELLO, tmp_path / "wheels", requires=["lbd-test-dep"])
    folder = viewer.state.plugins.folder / "lbd-hello"

    page = new_page("Explore")
    settings = open_settings(page, "Plugins")
    settings.get_by_role("button", name="Add a plugin…").click()
    add = page.get_by_role("dialog", name="Add a plugin")
    monkeypatch.setattr(server, "native_plugin_file_dialog", lambda: str(wheel))
    add.get_by_role("button", name="Choose file…").click()
    hello = add.get_by_role("group", name="Hello")
    packages = hello.get_by_role("group", name="Packages it installs")
    expect(packages).to_contain_text("lbd-test-dep 1.0")
    expect(packages).to_contain_text("downloaded when you add it")
    expect(hello).to_contain_text("☰ → Tools → Hello")             # what it adds, from its manifest
    expect(hello).to_contain_text("Internet: uses it")                   # what it declares
    expect(add).to_contain_text("it runs with your rights on this computer")
    assert not folder.exists()                                           # shown: nothing installed
    add.get_by_role("button", name="Cancel").click()
    expect(add).to_have_count(0)
    assert not folder.exists() and viewer.state.plugins.listing()["plugins"] == []

    settings.get_by_role("button", name="Add a plugin…").click()
    add.get_by_label("Plugin file or folder").fill(str(wheel))
    add.get_by_role("button", name="Read it").click()
    expect(add.get_by_role("group", name="Packages it installs")).to_contain_text("lbd-test-dep 1.0")
    add.get_by_role("button", name="Add", exact=True).click()
    expect(add).to_have_count(0)
    expect(toast(page, "Added Hello: off until you turn it on")).to_be_visible()
    card = settings.get_by_role("group", name="Hello")
    expect(card.get_by_role("switch", name="On")).not_to_be_checked()
    expect(card).to_contain_text("LBD's plugin folder")
    assert (folder / "0.1.0" / "lbd_test_dep" / "__init__.py").is_file()


def test_a_pack_lists_each_plugin_and_one_that_cant_be_added_says_why(viewer, new_page, tmp_path):
    wheels = tmp_path / "wheels"
    clash = make_plugin(tmp_path / "projects", "lbd-clash", "def x(ctx):\n    return 1\n", commands("x"), name="Clash")
    pack = bundle(tmp_path / "pack.lbdplugin", [plugin_wheel(HELLO, wheels), plugin_wheel(clash, wheels, requires=["numpy<1"])])
    page = new_page("Explore")
    settings = open_settings(page, "Plugins")
    settings.get_by_role("button", name="Add a plugin…").click()
    add = page.get_by_role("dialog", name="Add a plugin")
    add.get_by_label("Plugin file or folder").fill(str(pack))
    add.get_by_role("button", name="Read it").click()
    expect(add).to_contain_text("It holds 2 plugins")
    expect(add.get_by_role("group", name="Clash").get_by_role("alert")).to_contain_text("needs numpy<1, and LBD has numpy")
    expect(add.get_by_role("group", name="Hello").get_by_role("alert")).to_have_count(0)
    add.get_by_role("button", name="Add", exact=True).click()
    expect(toast(page, "Clash wasn't added")).to_be_visible()
    expect(settings.get_by_role("group", name="Hello")).to_be_visible()
    expect(settings.get_by_role("group", name="Clash")).to_have_count(0)


def test_a_removed_plugin_leaves_every_tab_and_its_settings_go_when_asked(viewer, new_page, tmp_path):
    """Plan 30f step 6."""
    plugins = viewer.state.plugins
    wheel = str(plugin_wheel(HELLO, tmp_path / "wheels"))
    shown = shown_body(plugins.preview(wheel), wheel)
    plugins.add(wheel, shown["packages"], shown["sha256"])
    plugins.put_settings("lbd-hello", {"name": "Ann"})
    plugins.turn_on("lbd-hello")
    page, other = new_page("Explore"), new_page("Explore")
    menu = app_menu(other, "Tools")
    expect(menu.get_by_role("menuitem", name="Hello")).to_be_visible()          # ☰ → Tools → Hello
    other.keyboard.press("Escape")
    other.keyboard.press("Escape")

    card = open_settings(page, "Plugins").get_by_role("group", name="Hello")
    card.get_by_role("button", name="Remove…").click()
    ask = page.locator("dialog.confirm-dialog")
    expect(ask).to_contain_text("with the packages it installed there")
    ask.get_by_label("Its settings").select_option("remove")
    ask.get_by_role("button", name="Remove").click()
    expect(toast(page, "Hello and its settings were removed.")).to_be_visible()
    expect(app_menu(other, "Tools").get_by_role("menuitem", name="Hello")).to_have_count(0)   # gone in the other tab too
    assert not (plugins.folder / "lbd-hello").exists() and not plugins.settings.path("lbd-hello").exists()


def test_the_hosts_a_plugin_names_are_shown_before_it_is_added_and_on_its_card(viewer, new_page, tmp_path):
    folder = make_plugin(tmp_path / "projects", "lbd-online", "def x(ctx):\n    return 1\n", commands("x"),
                         name="Online", network=True)
    manifest = folder / "src" / "lbd_online" / "lbd-plugin.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'why = "tests" }', 'why = "tests", hosts = ["example.org", "data.example.org"] }'), encoding="utf-8")
    page = new_page("Explore")
    settings = open_settings(page, "Plugins")
    settings.get_by_role("button", name="Add a plugin…").click()
    add = page.get_by_role("dialog", name="Add a plugin")
    add.get_by_label("Plugin file or folder").fill(str(folder))
    add.get_by_role("button", name="Read it").click()
    said = "Hosts it says it connects to: example.org, data.example.org (LBD doesn't check these)"
    expect(add.get_by_role("group", name="Online")).to_contain_text(said)
    add.get_by_role("button", name="Add", exact=True).click()
    expect(add).to_have_count(0)
    expect(settings.get_by_role("group", name="Online")).to_contain_text(said)


def test_save_as_file_on_its_card_gives_the_package_as_installed(viewer, new_page, tmp_path, monkeypatch):
    """Plan 35 §19a.3: Save as file… on the card of a plugin added from a file: a .lbdplugin with
    the plugin's wheel, which Add a plugin… reads (here: what it would add, as for any bundle)."""
    plugins = viewer.state.plugins
    wheel = str(plugin_wheel(HELLO, tmp_path / "wheels"))
    shown = shown_body(plugins.preview(wheel), wheel)
    plugins.add(wheel, shown["packages"], shown["sha256"])
    out = tmp_path / "out"
    out.mkdir()
    asked = []
    monkeypatch.setattr(server, "native_save_dialog", lambda folder, name, fmt, title, fallback: asked.append(name) or str(out / name))
    page = new_page("Explore")
    card = open_settings(page, "Plugins").get_by_role("group", name="Hello")
    card.get_by_role("button", name="Save as file…").click()
    saved = out / "lbd-hello-0.1.0.lbdplugin"
    expect(toast(page, f"Hello 0.1.0 was saved as {saved}")).to_be_visible()
    assert asked == ["lbd-hello-0.1.0.lbdplugin"]
    assert plugins.preview(str(saved))["plugins"][0]["id"] == "lbd-hello"       # a plugin file Add a plugin… reads


def test_a_project_folder_shows_and_gets_its_packages_too(viewer, new_page, tmp_path, monkeypatch):
    """Fit added from its folder in the installed app had no scipy, and nothing said so."""
    index = tmp_path / "index"
    package_wheel(index, "lbd-test-dep", "1.0")
    for name, value in (("UV_NO_INDEX", "1"), ("UV_OFFLINE", "1"), ("UV_FIND_LINKS", str(index)),
                        ("UV_CACHE_DIR", str(tmp_path / "uv-cache"))):   # its own: see test_plugin_packages.py's index
        monkeypatch.setenv(name, value)
    folder = make_plugin(tmp_path / "projects", "lbd-needs", "def value():\n    return 1\n", commands("value"), name="Needs")
    project = folder / "pyproject.toml"
    project.write_text(project.read_text(encoding="utf-8").replace(
        "[project]\n", '[project]\ndependencies = ["lbd-test-dep"]\n'), encoding="utf-8")

    page = new_page("Explore")
    settings = open_settings(page, "Plugins")
    settings.get_by_role("button", name="Add a plugin…").click()
    add = page.get_by_role("dialog", name="Add a plugin")
    add.get_by_label("Plugin file or folder").fill(str(folder))
    add.get_by_role("button", name="Read it").click()
    packages = add.get_by_role("group", name="Packages it installs")
    expect(packages).to_contain_text("lbd-test-dep 1.0")
    expect(packages).to_contain_text("nothing is written into the project's folder")
    add.get_by_role("button", name="Add", exact=True).click()
    expect(toast(page, "Added Needs: off until you turn it on")).to_be_visible()
    assert (viewer.state.plugins.folder.parent / "plugin-packages" / "lbd-needs" / "lbd_test_dep").is_dir()
