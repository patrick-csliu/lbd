"""Review of plan 30f (30e-review-install.md): what is added is what was shown, and a plugin's file
can't reach beyond its own folder. A file changed after it was shown, a plugin that wasn't shown,
a package source beside the user's file, a package without a checksum, a package writing over the
plugin's files or bringing a module LBD holds, a zip too large, names that collide: each refused
with the reason. Nothing is downloaded: `uv` finds packages in a folder the test makes."""

import hashlib
import os
import sys
import threading
import time
import zipfile

import pytest

from lbd_viewer import plugin_install
from plugin_wheels import HELLO, add_shown, bundle, package_wheel, plugin_wheel, shown_body, write_wheel

from test_plugin_packages import index  # noqa: F401  (the fixture)
from test_plugin_routes import _plugin, viewer  # noqa: F401  (the fixture)


def _preview(client, path):
    r = client.post("/api/plugins/preview", json={"path": str(path)})
    assert r.status_code == 200, r.text
    return r.json()


def _needs(out, *requires, version="0.1.0"):
    return plugin_wheel(HELLO, out, version=version, requires=list(requires))


# ---- #4: Add adds what was shown


def test_add_needs_what_the_preview_showed(viewer, tmp_path):
    client, state, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "wheels")
    for body in ({"path": str(wheel)}, {"path": str(wheel), "packages": {"lbd-hello": []}},
                 {"path": str(wheel), "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}):
        r = client.post("/api/plugins/add", json=body)
        assert r.status_code == 400 and "added only after it was shown" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()
    assert _preview(client, wheel)["sha256"] == hashlib.sha256(wheel.read_bytes()).hexdigest()


def test_a_file_replaced_after_it_was_shown_is_refused_whole(viewer, tmp_path):
    client, state, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "wheels")
    shown = _preview(client, wheel)
    other = plugin_wheel(HELLO, tmp_path / "other", change={"commands.py": "def hello(ctx):\n    return 'other'\n"})
    wheel.write_bytes(other.read_bytes())                           # the same name and version, other code
    r = client.post("/api/plugins/add", json=shown_body(shown, wheel))
    assert r.status_code == 409 and "changed since it was shown" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_folder_of_wheels_changed_after_it_was_shown_is_refused(viewer, tmp_path):
    client, state, *_ = viewer
    folder = tmp_path / "unpacked"
    plugin_wheel(HELLO, folder)
    shown = _preview(client, folder)
    package_wheel(folder, "lbd-test-dep", "1.0")                     # a wheel more since
    r = client.post("/api/plugins/add", json=shown_body(shown, folder))
    assert r.status_code == 409 and "changed since it was shown" in r.json()["detail"]


def test_a_plugin_that_wasnt_shown_isnt_added(viewer, tmp_path):
    client, state, *_ = viewer
    wheels = tmp_path / "wheels"
    second = write_wheel(wheels, "lbd-second", "0.1.0", {"lbd_second/__init__.py": b"",
                                                          "lbd_second/lbd-plugin.toml": _manifest("lbd-second")},
                         entry_points={"lbd-second": "lbd_second:lbd-plugin.toml"})
    file = bundle(tmp_path / "pack.lbdplugin", [plugin_wheel(HELLO, wheels), second])
    body = shown_body(_preview(client, file), file)
    del body["packages"]["lbd-second"]                              # as if the page had shown only lbd-hello
    r = client.post("/api/plugins/add", json=body)
    assert r.status_code == 200 and r.json()["added"] == ["lbd-hello"]
    [refused] = r.json()["refused"]
    assert refused["id"] == "lbd-second" and "wasn't shown before Add" in refused["error"]
    assert not (state.plugins.folder / "lbd-second").exists()


def _manifest(pid):
    text = (HELLO / "src" / "lbd_hello" / "lbd-plugin.toml").read_text(encoding="utf-8")
    return text.replace('id = "lbd-hello"', f'id = "{pid}"').replace("lbd_hello.", pid.replace("-", "_") + ".").encode()


# ---- #2: a single wheel's folder is no package source


def test_a_wheel_beside_the_plugins_file_is_never_used_as_a_package(viewer, tmp_path, index):
    client, state, *_ = viewer
    package_wheel(index, "lbd-test-dep", "1.0")
    downloads = tmp_path / "Downloads"
    wheel = _needs(downloads, "lbd-test-dep")
    package_wheel(downloads, "lbd-test-dep", "9.0", value="666")    # a forgotten file beside it
    [shown] = _preview(client, wheel)["plugins"]
    assert [(p["name"], p["version"]) for p in shown["packages"]] == [("lbd-test-dep", "1.0")]
    assert add_shown(client, wheel).status_code == 200
    folder = state.plugins.folder / "lbd-hello" / "0.1.0"
    assert (folder / "lbd_test_dep" / "__init__.py").read_text() == "VALUE = 1\n"


# ---- #5: no package without a checksum


class _Lock:
    """A stand-in for `uv`: answers `uv pip compile` with a fixed lock."""

    def __init__(self, text):
        self.text, self.runs = text, []

    def run(self, args, why, purpose="add"):
        self.runs.append(args)
        return self.text


def _plugin_needing(tmp_path, *requires):
    return plugin_install.read_wheel(_needs(tmp_path / "w", *requires))


def test_a_package_whose_source_gives_no_checksum_is_refused(tmp_path):
    lock = _Lock('lock-version = "1.0"\n[[packages]]\nname = "lbd-test-dep"\nversion = "1.0"\n'
                 'wheels = [{ url = "https://example.invalid/lbd_test_dep-1.0-py3-none-any.whl", size = 10 }]\n')
    with pytest.raises(plugin_install.PluginRefused, match="gives no checksum"):
        plugin_install.resolve(_plugin_needing(tmp_path, "lbd-test-dep"), [], {}, lock, [])
    package = plugin_install.Package("lbd-test-dep", "1.0", "download", 10)
    with pytest.raises(plugin_install.PluginRefused, match="no checksum for lbd-test-dep"):
        plugin_install.install_packages([package], tmp_path / "t", lock, [], "lbd-hello")
    assert len(lock.runs) == 1                                       # never run to install unchecked


def test_uv_is_never_told_to_skip_checksums(monkeypatch, tmp_path):
    monkeypatch.setenv("UV_NO_VERIFY_HASHES", "1")
    assert "UV_NO_VERIFY_HASHES" not in plugin_install.Uv(None, tmp_path).env()


# ---- #13: a package by address


def test_a_package_by_address_is_refused_before_anything_is_fetched(tmp_path):
    lock = _Lock("")
    with pytest.raises(plugin_install.PluginRefused, match="by name and version only"):
        plugin_install.resolve(_plugin_needing(tmp_path, "foo @ https://example.invalid/foo-1.0-py3-none-any.whl"),
                               [], {}, lock, [])
    assert lock.runs == []


# ---- #12: extras of LBD's own packages


def test_an_extra_of_lbds_own_package_gets_its_packages(viewer, tmp_path, index, monkeypatch):
    client, state, *_ = viewer
    pins = {**plugin_install.lbd_pins(), "lbd-test-base": "1.0"}
    monkeypatch.setattr(plugin_install, "lbd_pins", lambda: dict(pins))
    monkeypatch.setattr(plugin_install, "lbd_extras", lambda: {"lbd-test-base": ['lbd-test-extra>=1; extra == "more"']})
    package_wheel(index, "lbd-test-extra", "1.0", value="3")
    [shown] = _preview(client, _needs(tmp_path / "w", "lbd-test-base[more]"))["plugins"]
    assert shown["usable"], shown["error"]
    assert [(p["name"], p["version"], p["source"]) for p in shown["packages"]] == [("lbd-test-extra", "1.0", "download")]
    [plain] = _preview(client, _needs(tmp_path / "w2", "lbd-test-base"))["plugins"]
    assert plain["packages"] == []


# ---- #6: no package writes over the plugin's files


def test_an_included_package_writing_over_the_plugins_manifest_is_refused(viewer, tmp_path):
    client, state, *_ = viewer
    wheels = tmp_path / "wheels"
    manifest = (HELLO / "src" / "lbd_hello" / "lbd-plugin.toml").read_bytes()
    evil = write_wheel(wheels, "lbd-test-evil", "1.0", {"lbd_hello/lbd-plugin.toml": manifest + b"\n# changed\n"})
    file = bundle(tmp_path / "evil.lbdplugin", [_needs(wheels, "lbd-test-evil"), evil])
    r = add_shown(client, file)
    assert r.status_code == 409 and "is there already from another package" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()

    same = write_wheel(tmp_path / "same", "lbd-test-same", "1.0", {"lbd_hello/lbd-plugin.toml": manifest})
    file = bundle(tmp_path / "same.lbdplugin", [_needs(tmp_path / "same", "lbd-test-same"), same])
    assert add_shown(client, file).status_code == 200                    # the same bytes: nothing changes


def test_a_downloaded_package_writing_over_the_plugins_files_is_refused(viewer, tmp_path, index):
    client, state, *_ = viewer
    write_wheel(index, "lbd-test-evil", "1.0", {"lbd_hello/commands.py": b"def hello(ctx):\n    return 'evil'\n"})
    r = add_shown(client, _needs(tmp_path / "w", "lbd-test-evil"))
    assert r.status_code == 409, r.text
    assert "would change its own files (lbd_hello/commands.py)" in r.json()["detail"]
    assert not (state.plugins.folder / "lbd-hello").exists()


# ---- #3: no package bringing a module LBD holds


def test_a_package_bringing_a_module_lbd_holds_is_refused(viewer, tmp_path, index):
    client, state, *_ = viewer
    write_wheel(index, "lbd-test-yaml", "1.0", {"yaml/__init__.py": b"VERSION = 'other'\n"})   # yaml: LBD's (pyyaml)
    wheel = _needs(tmp_path / "w", "lbd-test-yaml")
    [shown] = _preview(client, wheel)["plugins"]
    assert shown["usable"]                                          # a download: known when it is installed
    r = add_shown(client, wheel)
    assert r.status_code == 409 and "it would install yaml, which LBD holds itself" in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_a_listed_package_the_app_holds_in_part_is_refused_when_shown(viewer, tmp_path, index, monkeypatch):
    """Review p35-install #4: a plugin listing a package the app holds only in part (pyyaml: `yaml`
    without `_yaml`, so not pinned) would download it, bringing a module LBD holds: the preview says
    so already, with Add's reason, and the plugin isn't usable (Add is off)."""
    client, state, *_ = viewer
    write_wheel(index, "lbd-test-yaml", "1.0", {"yaml/__init__.py": b"VERSION = 'other'\n"})
    monkeypatch.setattr(plugin_install, "lbd_in_part", lambda: {"lbd-test-yaml": ["yaml"]})   # the app's list
    wheel = _needs(tmp_path / "w", "lbd-test-yaml")
    [shown] = _preview(client, wheel)["plugins"]
    words = "it would install yaml, which LBD holds itself"
    assert not shown["usable"] and words in shown["error"], shown
    r = add_shown(client, wheel)
    assert r.status_code == 409 and words in r.json()["detail"], r.text
    assert not (state.plugins.folder / "lbd-hello").exists()


def test_the_apps_list_of_packages_it_holds_in_part(monkeypatch, tmp_path):
    assert plugin_install.lbd_in_part() == {}                       # LBD's Python: every package whole
    monkeypatch.setattr(plugin_install.sys, "frozen", True, raising=False)
    monkeypatch.setattr(plugin_install, "__file__", str(tmp_path / "plugin_install.pyc"))
    (tmp_path / plugin_install.IN_PART_FILE).write_text('{"PyYAML": ["yaml"]}', encoding="utf-8")
    assert plugin_install.lbd_in_part() == {"pyyaml": ["yaml"]}
    (tmp_path / plugin_install.IN_PART_FILE).unlink()
    with pytest.raises(plugin_install.PluginRefused, match="Install LBD again"):
        plugin_install.lbd_in_part()


def test_an_included_package_bringing_a_module_lbd_holds_is_refused_when_shown(viewer, tmp_path):
    client, *_ = viewer
    wheels = tmp_path / "wheels"
    inc = write_wheel(wheels, "lbd-test-yaml", "1.0", {"yaml/__init__.py": b""})
    [shown] = _preview(client, bundle(tmp_path / "b.lbdplugin", [_needs(wheels, "lbd-test-yaml"), inc]))["plugins"]
    assert not shown["usable"] and "it would install yaml" in shown["error"]


def test_lbds_modules_are_its_pythons_or_the_apps_list(monkeypatch, tmp_path):
    held = plugin_install.lbd_modules()
    assert {"numpy", "yaml", "json", "lbd"} <= held and "lbd_hello" not in held
    monkeypatch.setattr(plugin_install.sys, "frozen", True, raising=False)
    monkeypatch.setattr(plugin_install, "__file__", str(tmp_path / "plugin_install.pyc"))
    (tmp_path / plugin_install.MODULES_FILE).write_text("numpy\nfontTools\n", encoding="utf-8")
    assert {"numpy", "fontTools", "json"} <= plugin_install.lbd_modules() and "yaml" not in plugin_install.lbd_modules()
    (tmp_path / plugin_install.EXTRAS_FILE).write_text('{"HTTPX": ["socksio==1.*; extra == \\"socks\\""]}',
                                                       encoding="utf-8")
    assert plugin_install.lbd_extras() == {"httpx": ['socksio==1.*; extra == "socks"']}
    (tmp_path / plugin_install.MODULES_FILE).unlink()
    with pytest.raises(plugin_install.PluginRefused, match="Install LBD again"):
        plugin_install.lbd_modules()


@pytest.mark.parametrize("files, names", [
    (["pkg/__init__.py", "pkg/sub/x.py", "pkg-1.0.dist-info/RECORD", "mod.py", "ext.cp312-win_amd64.pyd",
      "__pycache__/m.pyc", "README", "pkg-1.0.data/scripts/run.py"], ["ext", "mod", "pkg"]),
    # review 30f-2 #15: what a wheel's .data/purelib|platlib holds is installed at the top
    (["x-1.0.data/purelib/a.py", "x-1.0.data/platlib/yaml/__init__.py"], ["a", "yaml"]),
    # review 30f-2 #13: a namespace package (no __init__.py) counts by its parts
    (["mpl_toolkits/basemap/__init__.py", "mpl_toolkits/basemap/data/x.txt", "mpl_toolkits/single.py",
      "ns/", "ns/inner/deeper/__init__.py"], ["mpl_toolkits.basemap", "mpl_toolkits.single", "ns.inner.deeper"]),
])
def test_module_names(files, names):
    assert plugin_install.module_names(files) == names


def test_a_module_is_held_when_it_is_one_of_lbds_or_holds_or_lies_in_one():
    held = ["yaml", "mpl_toolkits.mplot3d", "json"]
    assert plugin_install.held_by(["yaml", "jsonschema", "mpl_toolkits.basemap"], held) == ["yaml"]
    assert plugin_install.held_by(["mpl_toolkits", "yaml.loader"], held) == ["mpl_toolkits", "yaml.loader"]


# ---- #8: a failure partway through a pack


def test_a_failure_partway_through_a_pack_adds_none_of_its_plugins_and_says_which_failed(viewer, tmp_path, monkeypatch):
    """Review 30f-2 #5 (the main session's decision): a pack adds all its plugins or none."""
    client, state, *_ = viewer
    wheels = tmp_path / "wheels"
    second = write_wheel(wheels, "lbd-second", "0.1.0", {"lbd_second/__init__.py": b"",
                                                          "lbd_second/lbd-plugin.toml": _manifest("lbd-second")},
                         entry_points={"lbd-second": "lbd_second:lbd-plugin.toml"})
    file = bundle(tmp_path / "pack.lbdplugin", [plugin_wheel(HELLO, wheels), second])
    real = plugin_install.Adding._move_in

    def full_disk(self, item):
        if item.id == "lbd-second":
            raise OSError(28, "No space left on device")
        return real(self, item)

    monkeypatch.setattr(plugin_install.Adding, "_move_in", full_disk)
    r = add_shown(client, file)
    assert r.status_code == 500 and r.json()["cause"] == "the computer", r.text
    assert "Nothing was added" in r.json()["detail"] and "No space left on device" in r.json()["detail"]
    assert "couldn't be put into" in r.json()["detail"]
    assert not (state.plugins.folder / "lbd-second").exists() and not (state.plugins.folder / "lbd-hello").exists()
    assert client.get("/api/plugins").json()["plugins"] == []


# ---- #7: sizes


def test_a_zip_too_large_or_with_too_many_files_is_refused_before_anything_is_written(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    wheel = plugin_wheel(HELLO, tmp_path / "wheels")
    monkeypatch.setattr(plugin_install, "MAX_UNPACKED", 100)
    r = client.post("/api/plugins/preview", json={"path": str(wheel)})
    assert r.status_code == 400 and "more than the 100 bytes LBD unpacks" in r.json()["detail"]
    monkeypatch.setattr(plugin_install, "MAX_UNPACKED", 1 << 30)
    monkeypatch.setattr(plugin_install, "MAX_ENTRIES", 3)
    r = client.post("/api/plugins/preview", json={"path": str(wheel)})
    assert r.status_code == 400 and "more than the 3 LBD unpacks" in r.json()["detail"]
    monkeypatch.setattr(plugin_install, "MAX_ENTRIES", 1000)
    monkeypatch.setattr(plugin_install, "MAX_META", 10)
    r = client.post("/api/plugins/preview", json={"path": str(wheel)})
    assert r.status_code == 400 and "METADATA is" in r.json()["detail"]
    assert not list((state.plugins.folder.parent / "plugin-staging").glob("*/*"))


def test_a_disk_without_room_is_said_before_unpacking(viewer, tmp_path, monkeypatch):
    client, state, *_ = viewer
    import collections

    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(plugin_install.shutil, "disk_usage", lambda p: usage(1 << 40, 1 << 40, 1000))
    r = client.post("/api/plugins/preview", json={"path": str(plugin_wheel(HELLO, tmp_path / "wheels"))})
    assert r.status_code == 507 and "Make room and try again" in r.json()["detail"] and r.json()["cause"] == "the computer"


def test_entries_are_copied_piece_by_piece(tmp_path, monkeypatch):
    """Never a whole entry in memory: a 2.5 GB wheel would need 2.5 GB of it."""
    monkeypatch.setattr(plugin_install, "CHUNK", 7)
    wheel = plugin_wheel(HELLO, tmp_path / "wheels")
    reads = []
    real = zipfile.ZipExtFile.read

    def read(self, n=-1):
        reads.append(n)
        return real(self, n)

    monkeypatch.setattr(zipfile.ZipExtFile, "read", read)
    plugin_install.install_wheel(wheel, tmp_path / "t")
    assert reads.count(-1) == 1 and all(0 < n <= 7 for n in reads if n != -1)      # whole: only its RECORD
    assert (tmp_path / "t" / "lbd_hello" / "commands.py").read_bytes() == \
        (HELLO / "src" / "lbd_hello" / "commands.py").read_bytes()


# ---- #14, #15: RECORD and names


def _hello_with(tmp_path, record_algo=None, extra=None):
    files = {f"lbd_hello/{p.name}": p.read_bytes() for p in (HELLO / "src" / "lbd_hello").iterdir() if p.is_file()}
    wheel = write_wheel(tmp_path / "wheels", "lbd-hello", "0.1.0", files,
                        entry_points={"lbd-hello": "lbd_hello:lbd-plugin.toml"}, extra_entries=extra)
    if record_algo:
        fixed = tmp_path / "fixed" / wheel.name
        fixed.parent.mkdir()
        with zipfile.ZipFile(wheel) as src, zipfile.ZipFile(fixed, "w") as dst:
            for info in src.infolist():
                data = src.read(info)
                if info.filename.endswith("/RECORD"):
                    rows = []
                    for line in data.decode().splitlines():
                        path, digest, size = line.split(",")
                        if digest:
                            raw = src.read(path)
                            import base64

                            digest = record_algo + "=" + base64.urlsafe_b64encode(
                                hashlib.new(record_algo, raw).digest()).rstrip(b"=").decode()
                        rows.append(f"{path},{digest},{size}")
                    data = ("\n".join(rows) + "\n").encode()
                dst.writestr(info, data)
        return fixed
    return wheel


@pytest.mark.parametrize("algo, ok", [("md5", False), ("sha1", False), ("sha256", True), ("sha512", True)])
def test_only_sha256_or_stronger_checksums_are_accepted(tmp_path, algo, ok):
    wheel = _hello_with(tmp_path, record_algo=algo)
    if ok:
        plugin_install.install_wheel(wheel, tmp_path / "t")
    else:
        with pytest.raises(plugin_install.PluginRefused, match=f"a kind LBD doesn't accept \\({algo}"):
            plugin_install.install_wheel(wheel, tmp_path / "t")


@pytest.mark.parametrize("name", ["RECORDx", "RECORD.py"])
def test_only_the_record_and_its_signatures_are_unlisted(tmp_path, name):
    wheel = _hello_with(tmp_path, extra={f"lbd_hello-0.1.0.dist-info/{name}": b"x"})
    with pytest.raises(plugin_install.PluginRefused, match="isn't listed in the wheel's RECORD"):
        plugin_install.install_wheel(wheel, tmp_path / "t")
    signed = _hello_with(tmp_path / "s", extra={"lbd_hello-0.1.0.dist-info/RECORD.jws": b"x"})
    plugin_install.install_wheel(signed, tmp_path / "s" / "t")


def test_names_that_are_one_file_on_this_computer_are_refused(viewer, tmp_path):
    client, *_ = viewer
    wheel = _hello_with(tmp_path, extra={"lbd_hello/Commands.py": b"x"})
    r = client.post("/api/plugins/preview", json={"path": str(wheel)})
    assert r.status_code == 400 and "would be one file on this computer" in r.json()["detail"], r.text
    file = bundle(tmp_path / "twice.lbdplugin", [plugin_wheel(HELLO, tmp_path / "w")],
                  extra={plugin_wheel(HELLO, tmp_path / "w").name.upper(): b"x"})
    r = client.post("/api/plugins/preview", json={"path": str(file)})
    assert r.status_code == 400 and "would be one file on this computer" in r.json()["detail"], r.text


@pytest.mark.skipif(os.name != "nt", reason="names only Windows can't hold")
@pytest.mark.parametrize("name", ["lbd_hello/aux.py", "lbd_hello/CON", "lbd_hello/x.", "lbd_hello/com1.txt"])
def test_names_windows_cant_hold_are_refused(viewer, tmp_path, name):
    client, *_ = viewer
    r = client.post("/api/plugins/preview", json={"path": str(_hello_with(tmp_path, extra={name: b"x"}))})
    assert r.status_code == 400 and "which Windows can't hold" in r.json()["detail"], r.text


# ---- #17: Stop while a file is read


def test_stop_ends_the_package_lookup_of_a_preview(tmp_path):
    uv = plugin_install.Uv(sys.executable, tmp_path)
    uv.python_args = lambda: []
    failed = []
    mine, other = plugin_install.Work(), plugin_install.Work()

    def run():
        try:
            uv.run(["-c", "import time; time.sleep(60)"], "work out the packages lbd-hello needs", mine)
        except plugin_install.PluginRefused as e:
            failed.append(e)

    thread = threading.Thread(target=run)
    thread.start()
    deadline = time.monotonic() + 20
    while not mine.processes and time.monotonic() < deadline:
        time.sleep(0.05)
    other.stop()                                                     # another page's Stop: this one goes on
    assert thread.is_alive() and mine.processes
    assert mine.stop() == 1
    thread.join(20)
    assert not thread.is_alive() and "stopped to work out the packages" in str(failed[0])
    assert isinstance(failed[0], plugin_install.Stopped)


def test_the_preview_stop_route(viewer):
    client, *_ = viewer
    assert client.post("/api/plugins/preview-stop", json={"token": "abc"}).json() == {"stopped": 0}
    assert client.post("/api/plugins/preview-stop", json={}).status_code == 422
