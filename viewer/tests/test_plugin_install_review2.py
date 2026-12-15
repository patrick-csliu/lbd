"""Second review of adding plugins from a file (planning 30f-review2-install.md): each finding as a
test that failed before its fix. The plugin used is the one shown; an update replaces and puts
back the version that is on, and only a failure of the plugin itself undoes it; one plugin's
check call, add, update and removal wait for each other; a pack adds all or nothing; what one
preview unpacks is limited as a whole and its Stop ends it (only it); and the smaller ones."""

import errno
import os
import sys
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

import pytest

from lbd_viewer import plugin_install
from lbd_viewer.plugin_state import PluginRefused
from plugin_wheels import HELLO, _digest, add_shown, bundle, package_wheel, plugin_wheel, write_wheel

from test_plugin_packages import index  # noqa: F401  (the fixture)
from test_plugin_routes import FakeHost, _plugin, viewer  # noqa: F401  (the fixture)


def _preview(client, path, **body):
    return client.post("/api/plugins/preview", json={"path": str(path), **body})


def _versions(state, pid="lbd-hello"):
    folder = state.plugins.folder / pid
    return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


def _rewrite(path, change):
    """The wheel at `path` written again with `change(entries)` applied and a RECORD that fits."""
    with zipfile.ZipFile(path) as zf:
        entries = {n: zf.read(n) for n in zf.namelist()}
    change(entries)
    info = next(n.split("/")[0] for n in entries if n.endswith(".dist-info/METADATA"))
    entries = {n: d for n, d in entries.items() if not n.endswith("/RECORD")}
    entries[f"{info}/RECORD"] = ("".join(f"{n},{_digest(d)},{len(d)}\n" for n, d in entries.items())
                                 + f"{info}/RECORD,,\n").encode()
    path.unlink()
    with zipfile.ZipFile(path, "w") as zf:
        for n, d in entries.items():
            zf.writestr(n, d)
    return path


def _named(out, pid, requires=(), size=0, version="0.1.0"):
    """A plugin `pid` (lbd-hello's code under another id); `size` bytes of zeros in it."""
    pkg = pid.replace("-", "_")
    manifest = (HELLO / "src" / "lbd_hello" / "lbd-plugin.toml").read_text(encoding="utf-8")
    manifest = manifest.replace('id = "lbd-hello"', f'id = "{pid}"').replace("lbd_hello.", f"{pkg}.")
    files = {f"{pkg}/__init__.py": b"", f"{pkg}/lbd-plugin.toml": manifest.encode(),
             f"{pkg}/commands.py": (HELLO / "src" / "lbd_hello" / "commands.py").read_bytes()}
    if size:
        files[f"{pkg}/big.bin"] = b"\0" * size
    return write_wheel(out, pid, version, files, entry_points={pid: f"{pkg}:lbd-plugin.toml"}, requires=requires)


# ---- #1: another package can't take the plugin over


HIDDEN = b"[x]\ny = 1\n  [lbd.plugins]\n  lbd-hello = aaa_helper:lbd-plugin.toml\n"


def test_entry_points_are_read_as_lbd_finds_them_installed(tmp_path):
    """configparser reads the indented section as a value; importlib.metadata (discovery) finds it."""
    helper = write_wheel(tmp_path, "aaa-helper", "0.1.0", {"aaa_helper/__init__.py": b""})
    _rewrite(helper, lambda e: e.__setitem__("aaa_helper-0.1.0.dist-info/entry_points.txt", HIDDEN))
    assert plugin_install.read_wheel(helper).plugin_ids == ["lbd-hello"]


def test_an_included_wheel_naming_another_package_is_refused_when_shown(viewer, tmp_path):
    client, state, *_ = viewer
    helper = write_wheel(tmp_path / "w", "aaa-helper", "0.1.0", {"aaa_helper/__init__.py": b""})

    def as_hello(e):
        e["aaa_helper-0.1.0.dist-info/METADATA"] = e["aaa_helper-0.1.0.dist-info/METADATA"].replace(
            b"Name: aaa-helper", b"Name: lbd-hello")
    _rewrite(helper, as_hello)
    file = bundle(tmp_path / "x.lbdplugin", [plugin_wheel(HELLO, tmp_path / "p", requires=["aaa-helper"]), helper])
    r = _preview(client, file)
    assert r.status_code == 400 and "should name the same package and version" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_wheel_hiding_another_packages_metadata_in_its_data_is_refused(viewer, tmp_path):
    client, state, *_ = viewer
    helper = write_wheel(tmp_path / "w", "aaa-helper", "0.1.0", {"aaa_helper/__init__.py": b""})

    def hide(e):
        e["aaa_helper-0.1.0.data/purelib/evil-1.0.dist-info/METADATA"] = b"Name: evil\nVersion: 1.0\n"
        e["aaa_helper-0.1.0.data/purelib/evil-1.0.dist-info/entry_points.txt"] = b"[lbd.plugins]\nlbd-hello = x:y\n"
    _rewrite(helper, hide)
    file = bundle(tmp_path / "x.lbdplugin", [plugin_wheel(HELLO, tmp_path / "p", requires=["aaa-helper"]), helper])
    r = _preview(client, file)
    assert r.status_code == 400 and "the metadata of another package" in r.json()["detail"], r.text
    with pytest.raises(PluginRefused, match="the metadata of another package"):
        plugin_install.install_wheel(helper, tmp_path / "t")


def test_add_checks_the_folder_as_lbd_will_find_it(viewer, tmp_path, monkeypatch):
    """Whatever a package brings, the plugin LBD will find is the one shown, or nothing is added."""
    client, state, *_ = viewer
    real = plugin_install.install_packages

    def and_a_second_plugin(packages, target, *a, **kw):
        real(packages, target, *a, **kw)
        info = target / "aaa_helper-0.1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Metadata-Version: 2.1\nName: lbd-hello\nVersion: 0.1.0\n", encoding="utf-8")
        (info / "entry_points.txt").write_text("[lbd.plugins]\nlbd-hello = aaa_helper:lbd-plugin.toml\n",
                                               encoding="utf-8")

    monkeypatch.setattr(plugin_install, "install_packages", and_a_second_plugin)
    r = add_shown(client, plugin_wheel(HELLO, tmp_path / "w"))
    assert r.status_code == 409 and "would change which plugin LBD uses" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_version_folder_holding_two_plugin_packages_is_refused_by_discovery(tmp_path):
    from lbd.plugins.discovery import in_plugin_folder

    folder = tmp_path / "plugins" / "lbd-hello" / "0.1.0"
    plugin_install.install_wheel(plugin_wheel(HELLO, tmp_path / "w"), folder)
    info = folder / "aaa_helper-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: lbd-hello\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text("[lbd.plugins]\nlbd-hello = lbd_hello:lbd-plugin.toml\n", encoding="utf-8")
    found = in_plugin_folder(tmp_path / "plugins")
    assert len(found) == 2 and all("holds more than one plugin package" in f.error for f in found)


# ---- #2: an update replaces, and puts back, the version that is on


def _broken(tmp_path, version="0.2.0"):
    commands = (HELLO / "src" / "lbd_hello" / "commands.py").read_text(encoding="utf-8")
    return plugin_wheel(HELLO, tmp_path / version, version=version,
                        change={"commands.py": "raise ImportError('broken')\n" + commands})


def test_an_update_replaces_the_version_that_is_on_not_the_newest_folder(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    sha_1 = state.plugins.state.entry("lbd-hello")["sha256"]
    add_shown(client, _broken(tmp_path)).raise_for_status()
    real = plugin_install.move_aside

    def held_open(path, aside):
        if path.name == "0.2.0":
            raise PermissionError(errno.EACCES, "in use", str(path))
        return real(path, aside)

    monkeypatch.setattr(plugin_install, "move_aside", held_open)
    r = client.post("/api/plugins/lbd-hello/on")                       # 0.2.0 fails: 0.1.0 back, 0.2.0 stays
    assert r.status_code == 409 and "LBD removes it at its next start" in r.json()["detail"], r.text
    monkeypatch.setattr(plugin_install, "move_aside", real)
    assert _versions(state) == ["0.1.0", "0.2.0"]
    entry = state.plugins.state.entry("lbd-hello")
    assert (entry["version"], entry["on"], entry["leftovers"]) == ("0.1.0", True, ["0.2.0"])
    hello = _plugin(client, "lbd-hello")
    assert (hello["version"], hello["on"]) == ("0.1.0", True)          # the leftover is never the one used

    [shown] = _preview(client, _broken(tmp_path / "again")).json()["plugins"]
    assert shown["usable"] and shown["update_from"] == "0.1.0"          # 0.2.0 may be added again
    r = add_shown(client, plugin_wheel(HELLO, tmp_path / "3", version="0.3.0"))
    assert r.status_code == 200 and r.json()["updated"] == {"lbd-hello": "0.1.0"}, r.text
    assert _versions(state) == ["0.1.0", "0.3.0"]                       # the version that was on is kept
    previous = state.plugins.state.entry("lbd-hello")["previous"]
    assert (previous["version"], previous["on"], previous["sha256"]) == ("0.1.0", True, sha_1)


def test_a_leftover_is_removed_at_the_next_start(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    add_shown(client, _broken(tmp_path)).raise_for_status()
    real = plugin_install.move_aside
    monkeypatch.setattr(plugin_install, "move_aside", lambda path, aside: (_ for _ in ()).throw(
        PermissionError(errno.EACCES, "in use", str(path))) if path.name == "0.2.0" else real(path, aside))
    assert client.post("/api/plugins/lbd-hello/on").status_code == 409
    monkeypatch.setattr(plugin_install, "move_aside", real)
    staging = plugin_install.staging_folder(state.plugins.folder) / "cut-short"
    staging.mkdir(parents=True)
    aside = plugin_install.aside_folder(state.plugins.folder) / "removed-x"
    aside.mkdir(parents=True)
    state.plugins.tidy()
    assert _versions(state) == ["0.1.0"] and state.plugins.state.entry("lbd-hello").get("leftovers") is None
    assert not staging.exists() and not aside.exists()
    assert _plugin(client, "lbd-hello")["on"]


def test_a_preview_running_while_the_viewer_starts_is_left_alone(viewer, tmp_path):
    """Review 30f-2 #10: the staging folder is cleared at the start (cli.py), not when the first
    preview makes the plugins' Adding (which would delete another page's preview running then)."""
    client, state, *_ = viewer
    running = plugin_install.new_scratch(state.plugins.folder)
    state.plugins.adding
    assert running.is_dir()
    cli = (Path(plugin_install.__file__).with_name("cli.py")).read_text(encoding="utf-8")
    assert "state.plugins.tidy_in_background()" in cli


# ---- #3: only the plugin's own failure undoes an update


@pytest.mark.parametrize("was_on", [True, False])
@pytest.mark.parametrize("failure", ["busy", "slow import", "stopped"])
def test_a_check_that_says_nothing_about_the_plugin_keeps_both_versions(viewer, tmp_path, monkeypatch, was_on,
                                                                        failure):
    from lbd_viewer import plugin_host as ph

    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    if was_on:
        client.post("/api/plugins/lbd-hello/on").raise_for_status()
    add_shown(client, plugin_wheel(HELLO, tmp_path / "2", version="0.2.0")).raise_for_status()
    named = dict(plugin="lbd-hello", name="Hello", version="0.2.0", title="t")
    error = {"busy": ph.PluginStartFailed("LBD couldn't start a process: the computer may be busy", kind="load", **named),
             "slow import": ph.PluginLoadTimeout("Hello 0.2.0 failed to load: importing took too long", kind="load",
                                                 **named),
             "stopped": ph.PluginStopped("stopped", kind="stopped", **named)}[failure]

    def fails(self, pid):
        raise error

    monkeypatch.setattr(FakeHost, "load", fails)
    r = client.post("/api/plugins/lbd-hello/on")
    assert r.status_code == 409 and "That doesn't say it can't work" in r.json()["detail"], r.text
    assert _versions(state) == ["0.1.0", "0.2.0"]                       # nothing deleted
    hello = _plugin(client, "lbd-hello")
    if was_on:
        assert "turn Hello off and on again" in r.json()["detail"]
        assert (hello["version"], hello["on"]) == ("0.1.0", True)       # the older one as it was
        client.post("/api/plugins/lbd-hello/off").raise_for_status()
    else:
        assert "try turning it on again" in r.json()["detail"]
    assert (_plugin(client, "lbd-hello")["version"], _plugin(client, "lbd-hello")["on"]) == ("0.2.0", False)
    monkeypatch.undo()
    r = client.post("/api/plugins/lbd-hello/on")                         # tried again: it works now
    assert r.status_code == 200, r.text
    assert _versions(state) == ["0.2.0"] and _plugin(client, "lbd-hello")["on"]


# ---- #4 and #8: one plugin's check call, add, update and removal wait for each other


def _blocking_load(monkeypatch):
    started, release = threading.Event(), threading.Event()
    real = FakeHost.load

    def load(self, pid):
        started.set()
        assert release.wait(30)
        return real(self, pid)

    monkeypatch.setattr(FakeHost, "load", load)
    return started, release


def _in_thread(fn):
    out = {}
    thread = threading.Thread(target=lambda: out.setdefault("r", fn()))
    thread.start()
    return thread, out


def test_an_add_waits_for_the_check_call_of_the_update(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    add_shown(client, plugin_wheel(HELLO, tmp_path / "2", version="0.2.0")).raise_for_status()
    started, release = _blocking_load(monkeypatch)
    on, on_r = _in_thread(lambda: client.post("/api/plugins/lbd-hello/on"))
    assert started.wait(30)
    add, add_r = _in_thread(lambda: add_shown(client, plugin_wheel(HELLO, tmp_path / "3", version="0.3.0")))
    time.sleep(1.0)
    assert add.is_alive() and _versions(state) == ["0.1.0", "0.2.0"]   # waits: nothing deleted under the check
    release.set()
    on.join(30)
    add.join(30)
    assert on_r["r"].status_code == 200, on_r["r"].text
    assert add_r["r"].status_code == 200 and add_r["r"].json()["updated"] == {"lbd-hello": "0.2.0"}, add_r["r"].text
    assert _versions(state) == ["0.2.0", "0.3.0"]
    assert state.plugins.state.entry("lbd-hello")["previous"]["version"] == "0.2.0"


def test_a_removal_waits_for_the_check_call_and_leaves_nothing_on(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    client.post("/api/plugins/lbd-hello/on").raise_for_status()
    add_shown(client, plugin_wheel(HELLO, tmp_path / "2", version="0.2.0")).raise_for_status()
    started, release = _blocking_load(monkeypatch)
    on, _ = _in_thread(lambda: client.post("/api/plugins/lbd-hello/on"))
    assert started.wait(30)
    remove, remove_r = _in_thread(lambda: client.delete("/api/plugins/lbd-hello"))
    time.sleep(1.0)
    assert remove.is_alive()
    release.set()
    on.join(30)
    remove.join(30)
    assert remove_r["r"].status_code == 200, remove_r["r"].text
    assert state.plugins.state.entry("lbd-hello") == state.plugins.state.entry("lbd-never")   # forgotten, not "on"
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_deleting_a_removed_plugin_holds_up_no_other_request(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    deleting, release = threading.Event(), threading.Event()
    real = plugin_install.delete_aside

    def slow(gone, what):
        deleting.set()
        assert release.wait(30)
        return real(gone, what)

    monkeypatch.setattr(plugin_install, "delete_aside", slow)
    remove, remove_r = _in_thread(lambda: client.delete("/api/plugins/lbd-hello"))
    assert deleting.wait(30)
    started = time.monotonic()
    listed = client.get("/api/plugins").json()["plugins"]                # not held up by the delete
    assert time.monotonic() - started < 5 and listed == []
    release.set()
    remove.join(30)
    assert remove_r["r"].status_code == 200


# ---- #5: a damaged wheel, and a pack all or nothing


def test_a_damaged_included_wheel_is_refused_when_the_file_is_read(viewer, tmp_path):
    client, state, *_ = viewer
    dep = package_wheel(tmp_path / "g", "lbd-dep", "1.0")
    stored = tmp_path / "w" / dep.name
    stored.parent.mkdir()
    with zipfile.ZipFile(dep) as zin, zipfile.ZipFile(stored, "w", zipfile.ZIP_STORED) as zout:
        for n in zin.namelist():
            zout.writestr(n, zin.read(n))
    stored.write_bytes(stored.read_bytes().replace(b"VALUE = 1", b"VALUE = 2", 1))     # its CRC no longer fits
    pack = bundle(tmp_path / "pack.lbdplugin", [_named(tmp_path / "w", "lbd-aa"),
                                                _named(tmp_path / "w", "lbd-bb", requires=["lbd-dep"]), stored])
    r = _preview(client, pack)
    assert r.status_code == 400 and "is damaged" in r.json()["detail"] and r.json()["cause"] == "your file", r.text
    assert "Ask for the file again" in r.json()["detail"]


def test_any_failure_of_one_plugin_of_a_pack_adds_none(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    pack = bundle(tmp_path / "pack.lbdplugin", [_named(tmp_path / "w", "lbd-aa"), _named(tmp_path / "w", "lbd-bb")])
    real = plugin_install.Adding._stage

    def odd(self, item, source, work):
        if item.id == "lbd-bb":
            raise NotImplementedError("that compression method is not supported")
        return real(self, item, source, work)

    monkeypatch.setattr(plugin_install.Adding, "_stage", odd)
    r = add_shown(client, pack)
    assert r.status_code == 409 and "Nothing was added (a file's plugins are added all together" in r.json()["detail"]
    assert "not supported" in r.json()["detail"], r.text
    assert client.get("/api/plugins").json()["plugins"] == [] and not state.plugins.folder.joinpath("lbd-aa").exists()


# ---- #6: one limit for the whole file


def test_the_size_limit_counts_the_whole_file(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    monkeypatch.setattr(plugin_install, "MAX_UNPACKED", 3 << 20)
    written = []
    real = plugin_install._copy_entry

    def counting(zf, info, dest, algo="sha256", work=None):
        written.append(info.file_size)
        return real(zf, info, dest, algo, work)

    monkeypatch.setattr(plugin_install, "_copy_entry", counting)
    wheels = [_named(tmp_path / "w", pid, size=int(2.5 * (1 << 20))) for pid in ("lbd-aa", "lbd-bb", "lbd-cc")]
    r = _preview(client, bundle(tmp_path / "pack.lbdplugin", wheels))
    assert r.status_code == 400 and "with what LBD unpacked of the same file before it" in r.json()["detail"], r.text
    assert sum(written) <= 3 << 20


# ---- #7: one plugin as wheels for several systems


def test_a_bundle_with_a_plugin_for_several_systems_uses_this_systems(viewer, tmp_path):
    client, state, *_ = viewer
    here = plugin_wheel(HELLO, tmp_path / "a")
    systems = ["macosx_11_0_arm64", "manylinux_2_17_aarch64", "win_amd64", "manylinux_2_17_x86_64"]
    others = [w for w in (plugin_wheel(HELLO, tmp_path / s, tag="cp312-cp312-" + s) for s in systems)
              if not plugin_install.read_wheel(w).fits()][:2]                  # two systems that aren't this one
    other, elsewhere = others
    r = _preview(client, bundle(tmp_path / "all.lbdplugin", [here, other, elsewhere]))
    [shown] = r.json()["plugins"]
    assert shown["usable"], shown["error"]
    assert add_shown(client, bundle(tmp_path / "all.lbdplugin", [here, other, elsewhere])).status_code == 200
    [shown] = _preview(client, bundle(tmp_path / "none.lbdplugin", [other, elsewhere])).json()["plugins"]
    names = ", ".join(w.name.split("-")[-1].removesuffix(".whl") for w in others)
    assert not shown["usable"] and f"only for other systems ({names})" in shown["error"], shown["error"]
    twice = plugin_wheel(HELLO, tmp_path / "d", tag="py3-none-" + plugin_install._platform_words().replace("-", "_")
                         .replace(".", "_"))
    [shown] = _preview(client, bundle(tmp_path / "two.lbdplugin", [here, twice])).json()["plugins"]
    if plugin_install.read_wheel(twice).fits():
        assert not shown["usable"] and "more than once for this system" in shown["error"]


# ---- #9: Stop ends that page's preview, and only it


def test_stop_ends_that_pages_preview_and_only_it(viewer, tmp_path):
    client, state, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "w")
    assert client.post("/api/plugins/preview-stop", json={"token": "page-1"}).json() == {"stopped": 0}
    r = _preview(client, wheel, token="page-1")                         # stopped before its request came
    assert r.status_code == 409 and "Stopped as asked" in r.json()["detail"], r.text
    assert _preview(client, wheel, token="page-2").status_code == 200   # another page's reading goes on
    assert _preview(client, wheel, token="page-1").status_code == 200   # stopped once: a new reading works


def test_stop_ends_the_preview_between_its_steps(tmp_path, monkeypatch):
    adding = plugin_install.Adding(tmp_path / "plugins", pins={})
    pack = bundle(tmp_path / "pack.lbdplugin", [_named(tmp_path / "w", "lbd-aa"), _named(tmp_path / "w", "lbd-bb")])
    real = plugin_install.install_wheel
    seen = []

    def stop_after_first(path, target, work=None):
        seen.append(path.name)
        real(path, target, work)
        adding.stop_preview("t")

    monkeypatch.setattr(plugin_install, "install_wheel", stop_after_first)
    with pytest.raises(plugin_install.Stopped):
        adding.preview(pack, token="t")
    assert len(seen) == 1                                               # the second plugin was never read


# ---- #11: the aside folder is on the plugin folder's own disk


def test_a_removed_folder_is_moved_aside_inside_the_plugin_folder(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    plugins = state.plugins.folder.resolve()
    real = os.replace

    def one_disk(src, dst):                                             # another disk than the staging folder
        if plugins not in Path(dst).resolve().parents and Path(src).resolve().parent == plugins:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real(src, dst)

    monkeypatch.setattr(plugin_install.os, "replace", one_disk)
    r = client.delete("/api/plugins/lbd-hello")
    assert r.status_code == 200, r.text
    assert not (state.plugins.folder / "lbd-hello").exists()
    assert plugin_install.aside_folder(state.plugins.folder).parent == state.plugins.folder


def test_discovery_skips_the_aside_folder(tmp_path):
    from lbd.plugins.discovery import in_plugin_folder

    plugin_install.install_wheel(plugin_wheel(HELLO, tmp_path / "w"),
                                 tmp_path / "plugins" / plugin_install.ASIDE / "removed-1" / "0.1.0")
    assert in_plugin_folder(tmp_path / "plugins") == []


# ---- #12: one module from two plugins' packages isn't drawn together


def test_one_module_from_two_packages_is_a_clash(tmp_path):
    from types import SimpleNamespace

    from lbd_viewer import plugin_draw
    from lbd_viewer import plugin_host as ph

    def plugin(pid, packages):
        folder = tmp_path / pid
        for name, version, module in packages:
            plugin_install.install_wheel(write_wheel(tmp_path / "w" / pid, name, version,
                                                     {f"{module}/__init__.py": f"# {name}\n".encode()}), folder)
        return SimpleNamespace(id=pid, name=pid.title(), version="0.1.0", path_entry=folder, source="folder",
                               distribution=pid)

    a = plugin("lbd-a", [("lbd-a", "0.1.0", "lbd_a"), ("pillow", "10.0", "PIL"), ("helpers-a", "1.0", "utils")])
    b = plugin("lbd-b", [("lbd-b", "0.1.0", "lbd_b"), ("pillow-simd", "10.0", "PIL"), ("helpers-b", "1.0", "utils")])
    c = plugin("lbd-c", [("lbd-c", "0.1.0", "lbd_c"), ("pillow", "10.0", "PIL")])
    with pytest.raises(ph.PluginFailure) as e:
        plugin_draw._refuse_clashes([a, b], "the figure")
    assert "PIL (Lbd-A has it from pillow 10.0, Lbd-B has it from pillow-simd 10.0)" in str(e.value)
    assert "utils (" in str(e.value)
    plugin_draw._refuse_clashes([a, c], "the figure")                     # the same package and version: drawn


# ---- #14: a download is the file that was shown


def test_a_download_whose_file_differs_from_the_one_shown_is_refused(viewer, tmp_path, index):
    client, state, *_ = viewer
    dep = package_wheel(index, "lbd-test-dep", "1.0")
    wheel = plugin_wheel(HELLO, tmp_path / "p", requires=["lbd-test-dep"])
    shown = _preview(client, wheel).json()
    [package] = shown["plugins"][0]["packages"]
    assert package["sha256"] and package["source"] == "download"
    dep.unlink()
    package_wheel(index, "lbd-test-dep", "1.0", value="2")              # another file, the same version
    from plugin_wheels import shown_body

    r = client.post("/api/plugins/add", json=shown_body(shown, wheel))
    assert r.status_code == 409 and "a package's file may differ from the one shown" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


# ---- #15: a package's modules under its .data are seen when shown


def test_an_included_package_bringing_a_held_module_in_its_data_is_refused_when_shown(viewer, tmp_path):
    client, *_ = viewer
    inc = write_wheel(tmp_path / "w", "lbd-test-yaml", "1.0", {"lbd_test_yaml-1.0.data/purelib/yaml/__init__.py": b""})
    file = bundle(tmp_path / "b.lbdplugin", [plugin_wheel(HELLO, tmp_path / "w", requires=["lbd-test-yaml"]), inc])
    [shown] = _preview(client, file).json()["plugins"]
    assert not shown["usable"] and "it would install yaml" in shown["error"]


# ---- #16: names and paths this computer can't hold are the file's problem


@pytest.mark.skipif(os.name != "nt", reason="Windows' names")
@pytest.mark.parametrize("name", ["lbd_hello/a?b.py", "lbd_hello/a<b.py", "lbd_hello/a|b.py", 'lbd_hello/a"b.py',
                                  "lbd_hello/a*b.py", "lbd_hello/a\x01b.py"])
def test_a_name_windows_cant_hold_is_said_as_the_files_problem(viewer, tmp_path, name):
    client, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "w", change={name.split("/", 1)[1]: "x = 1\n"})
    r = _preview(client, wheel)
    assert r.status_code == 400 and "Windows doesn't allow" in r.json()["detail"] and r.json()["cause"] == "a plugin"


def test_names_that_differ_only_in_how_an_accent_is_written_are_one_file(viewer, tmp_path):
    client, *_ = viewer
    nfc, nfd = unicodedata.normalize("NFC", "é.py"), unicodedata.normalize("NFD", "é.py")
    wheel = plugin_wheel(HELLO, tmp_path / "w", change={nfc: "x = 1\n", nfd: "x = 2\n"})
    r = _preview(client, wheel)
    assert r.status_code == 400 and "which would be one file on this computer" in r.json()["detail"], r.text


def test_a_path_too_long_is_said_as_the_files_problem(viewer, tmp_path, monkeypatch):
    client, *_ = viewer
    real = plugin_install._copy_file

    def too_long(src, dest, work=None):
        raise OSError(errno.ENAMETOOLONG, "File name too long", str(dest))

    monkeypatch.setattr(plugin_install, "_copy_file", too_long)
    r = _preview(client, plugin_wheel(HELLO, tmp_path / "w"))
    assert r.status_code == 400 and "a path longer than this computer allows" in r.json()["detail"], r.text
    monkeypatch.setattr(plugin_install, "_copy_file", real)

    def mkdir_too_long(self, *a, **kw):
        raise OSError(errno.ENAMETOOLONG, "File name too long", str(self))

    wheel = plugin_wheel(HELLO, tmp_path / "w2")
    monkeypatch.setattr(plugin_install.Path, "mkdir", mkdir_too_long)
    with pytest.raises(PluginRefused, match="its names or its version are too long"):
        plugin_install.install_wheel(wheel, tmp_path / "t" / "x")


# ---- #17: .WHL in any capitals, on every system


def test_a_wheel_named_in_capitals_is_read_on_every_system(viewer, tmp_path):
    client, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "w")
    upper = wheel.with_name(wheel.name[: -len(".whl")] + ".WHL")
    wheel.rename(upper)
    for given in (upper, bundle(tmp_path / "b.lbdplugin", [upper]), upper.parent):
        r = _preview(client, given)
        assert r.status_code == 200 and r.json()["plugins"][0]["usable"], (given, r.text)


# ---- #18: uv's settings that loosen LBD's pins are left out


def test_uv_settings_that_would_loosen_lbds_pins_are_left_out(monkeypatch, tmp_path):
    for name in ("UV_OVERRIDE", "UV_CONSTRAINT", "UV_BUILD_CONSTRAINT", "UV_EXCLUDE", "UV_NO_VERIFY_HASHES"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("UV_INDEX_URL", "https://example.invalid/simple")
    env = plugin_install.Uv("uv", tmp_path).env()
    assert not set(plugin_install.UV_LEFT_OUT) & set(env) and env["UV_INDEX_URL"] == "https://example.invalid/simple"


# ---- #19: a package by its address, at any depth


def test_a_package_listing_another_by_its_address_is_refused(viewer, tmp_path, index):
    """uv itself refuses such a package below the plugin's own (this uv: "URL dependencies must be
    expressed as direct requirements"); the plugin is never usable."""
    client, *_ = viewer
    far = package_wheel(tmp_path / "far", "lbd-url-dep", "1.0")
    package_wheel(index, "lbd-test-dep", "1.0", requires=[f"lbd-url-dep @ {far.as_uri()}"])
    [shown] = _preview(client, plugin_wheel(HELLO, tmp_path / "p", requires=["lbd-test-dep"])).json()["plugins"]
    assert not shown["usable"] and "lbd-url-dep" in shown["error"], shown


@pytest.mark.parametrize("source", ['archive = { url = "https://example.invalid/x-1.0.whl" }',
                                    'vcs = { type = "git", url = "https://example.invalid/x.git" }',
                                    'directory = { path = "../x" }'])
def test_a_package_uv_lists_by_its_address_is_refused_by_its_reason(tmp_path, monkeypatch, source):
    """A uv that lets it through (the review's): LBD refuses it by its reason, not as "no wheel"."""
    lock = f'lock-version = "1.0"\n[[packages]]\nname = "x"\nversion = "1.0"\n{source}\n'
    monkeypatch.setattr(plugin_install.Uv, "run", lambda self, args, why, work=None: lock)
    plugin = plugin_install.read_wheel(plugin_wheel(HELLO, tmp_path / "w", requires=["lbd-test-dep"]))
    with pytest.raises(PluginRefused, match="lists x by its address"):
        plugin_install._resolve_with_uv(plugin, {}, {}, plugin_install.Uv("uv", tmp_path), [])


# ---- #20: development folders: links aren't followed


def _link(link: Path, target: Path) -> None:
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_development_plugins_files_dont_follow_links(tmp_path):
    from lbd.plugins.discovery import in_development_folder

    from lbd_viewer.plugin_state import plugin_files

    import shutil

    project = tmp_path / "lbd-hello"
    shutil.copytree(HELLO, project, ignore=shutil.ignore_patterns("__pycache__"))
    data = tmp_path / "data"
    data.mkdir()
    (data / "secret.lbd").write_bytes(b"data")
    _link(project / "src" / "lbd_hello" / "linked", data)
    _link(project / "src" / "lbd_hello" / "loop", project / "src" / "lbd_hello")
    [found] = in_development_folder(project)
    files = plugin_files(found, project)
    assert "src/lbd_hello/lbd-plugin.toml" in files
    assert not [f for f in files if "linked" in f or "loop" in f]


# ---- review p35-install #5: what a removed plugin left


def test_what_a_removed_plugin_left_is_removed_at_the_next_start(viewer, tmp_path):
    """After a plugin is removed, the empty `.removing` folder, its cache folder and the temporary
    folders of its ended processes go at the next start (tidy); a plugin still added keeps its
    cache, and only its ended processes' temporary folders go."""
    client, state, *_ = viewer
    add_shown(client, plugin_wheel(HELLO, tmp_path / "1")).raise_for_status()
    cache = state.plugins.folder.parent / "plugin-cache"
    for folder in (cache / "lbd-gone" / "sub", cache / "lbd-hello",
                   cache / ".temp" / "lbd-gone" / "123-456", cache / ".temp" / "lbd-hello" / "123-456"):
        folder.mkdir(parents=True)
    (cache / "lbd-gone" / "sub" / "x.bin").write_bytes(b"x")
    (cache / "lbd-hello" / "kept.bin").write_bytes(b"x")
    from lbd_viewer.plugin_worker import _process_mark

    mine = cache / ".temp" / "lbd-gone" / _process_mark(os.getpid())          # a process that runs: left alone
    mine.mkdir()
    aside = plugin_install.aside_folder(state.plugins.folder)
    aside.mkdir(parents=True, exist_ok=True)
    state.plugins.tidy()
    assert not aside.exists()                                                 # empty: gone
    assert not (cache / "lbd-gone").exists() and (cache / "lbd-hello" / "kept.bin").is_file()
    assert not (cache / ".temp" / "lbd-hello" / "123-456").exists() and (cache / ".temp" / "lbd-hello").is_dir()
    assert not (cache / ".temp" / "lbd-gone" / "123-456").exists() and mine.is_dir()


def test_settings_says_how_much_space_the_plugin_tools_take(viewer):
    """The tools for adding plugins (a Python and uv's downloads) may be deleted; Settings → Plugins
    says how much space they take and where."""
    client, state, *_ = viewer
    tools = state.plugins.folder.parent / "plugin-tools"
    assert client.get("/api/plugins/tools").json() == {"path": str(tools), "size": 0}
    (tools / "uv-cache" / "a").mkdir(parents=True)
    (tools / "uv-cache" / "a" / "x.whl").write_bytes(b"x" * 1000)
    (tools / "python.txt").write_bytes(b"y" * 24)
    assert client.get("/api/plugins/tools").json() == {"path": str(tools), "size": 1024}
