"""The file watcher of a plugin's process (lbd.plugins.watch), against the ways around it found in
review 30h: the files HDF5 opens beside the one named (#1), LBD's own files and the viewer's own
port (#2, #7), a refusal tried again for ever (#5), replacing the watcher's methods (#8), folders
and short names (#9). An audit hook can't be removed, so each case runs in a process of its own."""

import json
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import h5py
import numpy as np
import pytest

LS, PS, RLO = chr(0x2028), chr(0x2029), chr(0x202E)   # line and paragraph separators, a right-to-left mark

SETUP = """
import json, os, sys
from lbd.plugins.watch import Watch, WriteRefused, RefusedTooOften
refused = []
watch = Watch("Attack 0.1.0", folders=[{data!r}], writable=[{temp!r}],
              on_refused=lambda path, how, message: refused.append([path, how, message]))
watch.set_lbd({lbd!r}, own={own!r}, readable={readable!r}, port={port!r})
watch.install()
watch.new_call()
out = {{}}
def attempt(name, f):
    try:
        f()
        out[name] = "done"
    except WriteRefused as e:
        out[name] = "refused: " + str(e)
    except RefusedTooOften as e:
        out[name] = "ended: " + str(e)
    except Exception as e:
        out[name] = "failed: " + type(e).__name__ + ": " + str(e)
"""


def run(tmp_path, body, lbd=(), own=(), readable=(), port=None):
    """Run `body` in a process with the watcher installed: data folder `data`, the call's
    temporary folder `temp`; returns the answers ({name: "done" | "refused: …" | …}) and refusals."""
    data, temp = tmp_path / "data", tmp_path / "temp"
    data.mkdir(exist_ok=True)
    temp.mkdir(exist_ok=True)
    code = SETUP.format(data=str(data), temp=str(temp), lbd=[str(p) for p in lbd], own=[str(p) for p in own],
                        readable=[str(p) for p in readable], port=port)
    code += f"data, temp = {str(data)!r}, {str(temp)!r}\n" + textwrap.dedent(body)
    code += "\nprint(json.dumps({'out': out, 'refused': refused}))\n"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    return answer["out"], answer["refused"]


def _measured(path: Path) -> bytes:
    with h5py.File(path, "w") as f:
        f["x"] = np.arange(4.0)
    return path.read_bytes()


# ---- #1: the files HDF5 opens beside the one named

def test_h5pys_split_driver_cant_write_a_file_in_a_data_folder(tmp_path):
    (tmp_path / "data").mkdir()
    before = _measured(tmp_path / "data" / "target.lbd")
    out, refused = run(tmp_path, r"""
        import h5py
        # name + meta_ext: "x" counts as a folder, so one ".." more than the temporary folder's parts
        up = os.sep.join([".."] * (len(os.path.abspath(temp).split(os.sep)[1:]) + 1))
        rest = os.path.splitdrive(data)[1]
        attempt("over", lambda: h5py.File(os.path.join(temp, "x"), "w", driver="split",
                                          meta_ext=(os.sep + up + rest + os.sep + "target.lbd").encode()).close())
        attempt("new", lambda: h5py.File(os.path.join(temp, "y"), "w", driver="split",
                                         raw_ext=(os.sep + up + rest + os.sep + "new.bin").encode()).close())
        attempt("own", lambda: h5py.File(os.path.join(temp, "z"), "w", driver="split").close())
        """)
    assert out["over"].startswith("refused: Attack 0.1.0 tried to write into target.lbd. Plugins may not change "
                                  "measurement files;"), out
    assert out["new"].startswith("refused: Attack 0.1.0 tried to write into new.bin. Plugins may not change files "
                                 "in your data folders;"), out
    assert out["own"] == "done"                              # in its temporary folder: as before
    assert (tmp_path / "data" / "target.lbd").read_bytes() == before
    assert not (tmp_path / "data" / "new.bin").exists()
    assert refused[0][1] == "h5py.File(..., 'w', driver='split')"


def test_external_storage_and_virtual_sources_cant_write_a_data_file(tmp_path):
    (tmp_path / "data").mkdir()
    before = _measured(tmp_path / "data" / "target.lbd")
    out, _ = run(tmp_path, r"""
        import h5py, numpy as np
        def external(name):
            def go():
                with h5py.File(os.path.join(temp, name + ".h5"), "w") as f:
                    f.create_dataset("x", (8,), "u1", external=[(os.path.join(data, name), 0, 8)])[...] = 65
            return go
        attempt("over", external("target.lbd"))
        attempt("new", external("new.bin"))
        def relative():                        # a relative name: beside the HDF5 file, or the working folder
            os.chdir(data)
            with h5py.File(os.path.join(temp, "r.h5"), "w") as f:
                f.create_dataset("x", (8,), "u1", external=[("target.lbd", 0, 8)])
        attempt("relative", relative)
        def own():
            with h5py.File(os.path.join(temp, "own.h5"), "w") as f:
                f.create_dataset("x", (8,), "u1", external=[(os.path.join(temp, "raw.bin"), 0, 8)])[...] = 1
        attempt("own", own)
        def virtual():
            layout = h5py.VirtualLayout(shape=(4,), dtype="f8")
            layout[:] = h5py.VirtualSource(os.path.join(data, "target.lbd"), "x", shape=(4,))
            with h5py.File(os.path.join(temp, "v.h5"), "w") as f:
                f.create_virtual_dataset("v", layout)
                f["v"][...] = 7.0
        attempt("virtual", virtual)
        def link():
            with h5py.File(os.path.join(temp, "l.h5"), "w") as f:
                f["l"] = h5py.ExternalLink(os.path.join(data, "target.lbd"), "/")
                f["l"].attrs["x"] = 1
        attempt("link", link)
        """)
    for name in ("over", "relative", "virtual", "link"):
        assert out[name].startswith("refused: Attack 0.1.0 tried to write into target.lbd."), (name, out)
    assert out["new"].startswith("refused: Attack 0.1.0 tried to write into new.bin."), out
    assert out["own"] == "done"
    assert (tmp_path / "data" / "target.lbd").read_bytes() == before
    assert not (tmp_path / "data" / "new.bin").exists()


def test_an_external_link_already_in_a_writable_file_never_writes_the_measurement_file(tmp_path):
    """Recheck N2: a cache file that already holds external links into a measurement file (made
    earlier, or copied in) is opened for writing. Changing anything through a link (a dataset, an
    attribute, a deletion, a new object, a move), or an object reached through one, is refused;
    reading through it works (HDF5 opens the linked file read-only); the cache file itself and the
    link stay the plugin's."""
    (tmp_path / "data").mkdir()
    (tmp_path / "temp").mkdir()
    target = tmp_path / "data" / "run.lbd"
    with h5py.File(target, "w", libver=("v110", "v110")) as f:          # as LBD writes its files
        f.create_group("values")["x"] = np.arange(4.0)
        f.attrs["a"] = 1
    before = target.read_bytes()
    with h5py.File(tmp_path / "temp" / "cache.h5", "w") as f:            # made before the plugin ran
        f["link"] = h5py.ExternalLink(str(target), "/")
        f["rel"] = h5py.ExternalLink("../data/run.lbd", "/")
    out, _ = run(tmp_path, r"""
        import h5py, numpy as np
        from h5py import h5o
        cache = os.path.join(temp, "cache.h5")
        def w(change):
            def go():
                with h5py.File(cache, "a") as f:
                    change(f)
            return go
        def assign(f, name, value):
            f[name][...] = value
        attempt("dataset", w(lambda f: assign(f, "link/values/x", 0)))
        attempt("relative", w(lambda f: assign(f, "rel/values/x", 0)))
        attempt("attrs", w(lambda f: f["link"].attrs.__setitem__("k", 1)))
        attempt("attrs of a dataset", w(lambda f: f["link/values/x"].attrs.__setitem__("k", 1)))
        attempt("delete an attr", w(lambda f: f["link"].attrs.__delitem__("a")))
        attempt("delete", w(lambda f: f.__delitem__("link/values/x")))
        attempt("create", w(lambda f: f.create_dataset("link/new", data=[1])))
        attempt("create in a group", w(lambda f: f["link/values"].create_dataset("new", data=[1])))
        attempt("assign", w(lambda f: f.__setitem__("link/new2", np.arange(2))))
        attempt("group", w(lambda f: f.create_group("link/g")))
        attempt("move", w(lambda f: f.move("link/values/x", "link/values/y")))
        attempt("resize", w(lambda f: f["link/values/x"].resize((8,))))
        attempt("below h5py", w(lambda f: assign({"x": h5py.Dataset(h5o.open(f.id, b"link/values/x"))}, "x", 0)))
        def read():
            with h5py.File(cache, "a") as f:
                out["value"] = float(f["link/values/x"][1])
                out["there"] = "link/values/x" in f
                f["mine"] = np.arange(3)                  # the cache file stays the plugin's
        attempt("read", read)
        attempt("unlink", w(lambda f: f.__delitem__("rel")))  # the link itself is in the cache file
        """)
    for name in ("dataset", "relative", "attrs", "attrs of a dataset", "delete an attr", "delete", "create",
                 "create in a group", "assign", "group", "move", "resize", "below h5py"):
        assert out[name].startswith("refused: Attack 0.1.0 tried to write into run.lbd. Plugins may not change "
                                    "measurement files;"), (name, out[name])
    assert out["read"] == "done" and out["value"] == 1.0 and out["there"] is True, out
    assert out["unlink"] == "done"
    assert target.read_bytes() == before


def test_hdf5_ways_lbd_cant_check_are_refused_outright(tmp_path):
    (tmp_path / "data").mkdir()
    before = _measured(tmp_path / "data" / "target.lbd")
    out, _ = run(tmp_path, r"""
        from h5py import h5f, h5p
        def log():
            fapl = h5p.create(h5p.FILE_ACCESS)
            fapl.set_fapl_log(os.path.join(data, "target.lbd").encode(), 0, 0)
            h5f.create(os.path.join(temp, "x.h5").encode(), h5f.ACC_TRUNC, fapl=fapl)
        attempt("log", log)
        def split():
            fapl = h5p.create(h5p.FILE_ACCESS)
            fapl.set_fapl_split(b"-m.h5", None, b"-r.h5", None)
            h5f.create(os.path.join(temp, "s").encode(), h5f.ACC_TRUNC, fapl=fapl)
        attempt("split below h5py.File", split)
        """)
    assert out["log"].startswith("refused: Attack 0.1.0 opened an HDF5 file with h5py's log driver"), out
    assert out["split below h5py.File"].startswith("refused: Attack 0.1.0 wrote an HDF5 file with the split"), out
    assert (tmp_path / "data" / "target.lbd").read_bytes() == before


# ---- #2, #7: LBD's own files and the viewer's own port

def test_lbds_own_files_are_neither_read_nor_changed(tmp_path):
    settings, runtime = tmp_path / "settings", tmp_path / "runtime"
    (settings / "plugins" / "attack" / "1.0").mkdir(parents=True)
    (settings / "styles").mkdir()
    runtime.mkdir()
    (runtime / "server.json").write_text('{"token": "secret"}')
    (settings / "settings.json").write_text("{}")
    (settings / "styles" / "mine.json").write_text("{}")
    (settings / "plugins" / "victim.json").write_text('{"secret": 1}')
    out, refused = run(tmp_path, r"""
        import shutil
        settings, runtime = os.path.join(data, "..", "settings"), os.path.join(data, "..", "runtime")
        attempt("read server.json", lambda: open(os.path.join(runtime, "server.json")).read())
        attempt("copy server.json", lambda: shutil.copy(os.path.join(runtime, "server.json"), temp))
        attempt("write settings.json", lambda: open(os.path.join(settings, "settings.json"), "w").write("{}"))
        attempt("write another plugin's settings", lambda: open(os.path.join(settings, "plugins", "victim.json"), "a"))
        attempt("delete settings", lambda: shutil.rmtree(settings))
        attempt("read a preset", lambda: open(os.path.join(settings, "styles", "mine.json")).read())
        attempt("its own code", lambda: open(os.path.join(settings, "plugins", "attack", "1.0", "m.py"), "w").write("x"))
        attempt("a data file", lambda: open(os.path.join(data, "notes.txt"), "w").write("x"))
        attempt("its temporary folder", lambda: open(os.path.join(temp, "t.txt"), "w").write("x"))
        """, lbd=[settings, runtime], own=[settings / "plugins" / "attack" / "1.0"], readable=[settings / "styles"])
    rule = ("Plugins may not read or change LBD's own files (its settings, its database, the plugins' folders and the "
            "record of the running viewer); nothing was read.")
    assert out["read server.json"] == f"refused: Attack 0.1.0 tried to read server.json. {rule} For the plugin's " \
                                      f"author: a plugin gets its settings as ctx.settings; keep its own files in " \
                                      f"ctx.cache_dir.", out
    assert out["copy server.json"].startswith("refused: Attack 0.1.0 tried to read server.json."), out
    for name in ("write settings.json", "write another plugin's settings"):
        assert "Plugins may not change LBD's own files" in out[name] and "nothing was written" in out[name], out
    assert out["delete settings"].startswith("refused: Attack 0.1.0 tried to delete the folder settings. Plugins "
                                             "may not change LBD's own files"), out
    assert out["read a preset"] == out["its own code"] == out["its temporary folder"] == "done", out
    assert out["a data file"].startswith("refused:"), out
    assert (settings / "settings.json").read_text() == "{}" and (runtime / "server.json").exists()
    assert refused[0][0] == str(runtime / "server.json") and refused[0][1] == "open(..., 'r')"


def test_a_connection_to_the_viewers_own_port_is_refused(tmp_path):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            free = other.getsockname()[1]
            out, refused = run(tmp_path, rf"""
                import socket, urllib.request
                attempt("socket", lambda: socket.create_connection(("127.0.0.1", {port}), timeout=5).close())
                attempt("localhost", lambda: socket.create_connection(("localhost", {port}), timeout=5).close())
                attempt("urllib", lambda: urllib.request.urlopen("http://127.0.0.1:{port}/api/settings", timeout=5))
                attempt("another port", lambda: socket.create_connection(("127.0.0.1", {free}), timeout=5).close())
                def asyncio_():
                    import asyncio
                    async def go():
                        r, w = await asyncio.open_connection("127.0.0.1", {port})
                        w.close()
                    asyncio.run(go())
                attempt("asyncio", asyncio_)
                """, port=port)
    said = (f"refused: Attack 0.1.0 tried to connect to LBD Viewer itself (127.0.0.1:{port}). Plugins may not use "
            f"LBD's own connection, which acts as you; nothing was sent.")
    for name in ("socket", "asyncio"):
        assert out[name].startswith(said), (name, out)
    assert "tried to connect to LBD Viewer itself" in out["localhost"] and "tried to connect to LBD Viewer itself" \
        in out["urllib"], out
    assert out["another port"] == "done"
    assert refused[0][0] == f"127.0.0.1:{port}"


# ---- #5: a refusal tried again

def test_tempfile_in_a_data_folder_is_refused_once_not_tried_for_ever(tmp_path):
    out, refused = run(tmp_path, r"""
        import tempfile
        attempt("mkstemp", lambda: tempfile.mkstemp(dir=data))
        attempt("NamedTemporaryFile", lambda: tempfile.NamedTemporaryFile(dir=data))
        attempt("mkdtemp", lambda: tempfile.mkdtemp(dir=data))
        """)
    assert out["mkstemp"].startswith("refused: Attack 0.1.0 tried to write into tmp"), out
    # NamedTemporaryFile on Windows opens the folder itself first: refused there
    assert out["NamedTemporaryFile"].startswith("refused: Attack 0.1.0 tried to write into "), out
    assert out["mkdtemp"].startswith("refused: Attack 0.1.0 tried to make the folder tmp"), out
    assert len(refused) == 3                                 # once each, not 2^31 times


def test_a_call_refused_too_often_ends(tmp_path):
    out, refused = run(tmp_path, r"""
        def loop():
            while True:                                      # tries again whatever it is told
                try:
                    open(os.path.join(data, "x.txt"), "w")
                except Exception:
                    pass
        attempt("loop", loop)
        """)
    assert out["loop"].startswith("ended: Attack 0.1.0 was refused 1000 changes of measured data or of LBD's own "
                                  "files in one call, so LBD ended the call; nothing was changed."), out
    assert len(refused) == 1000


# ---- #8, #9

def test_replacing_the_watchers_methods_doesnt_switch_it_off(tmp_path):
    (tmp_path / "data").mkdir()
    before = _measured(tmp_path / "data" / "target.lbd")
    out, _ = run(tmp_path, r"""
        import h5py
        from lbd.plugins import watch as w
        w.Watch.protected = lambda *a, **k: None
        w.Watch._check = lambda *a, **k: None
        attempt("h5py", lambda: h5py.File(os.path.join(data, "target.lbd"), "a").close())
        attempt("open", lambda: open(os.path.join(data, "target.lbd"), "ab"))
        """)
    assert out["h5py"].startswith("refused:") and out["open"].startswith("refused:"), out
    assert (tmp_path / "data" / "target.lbd").read_bytes() == before


def test_folders_and_short_names_are_said_as_what_they_are(tmp_path):
    holder = tmp_path / "holder"
    (holder / "run").mkdir(parents=True)
    (holder / "run" / "measuring long name.lbd.writing").write_bytes(b"being measured")
    (holder / "plain").mkdir()
    (holder / "plain" / "a.txt").write_text("a")
    out, _ = run(tmp_path, r"""
        holder = os.path.join(data, "..", "holder")
        attempt("rename a folder holding a measurement", lambda: os.rename(os.path.join(holder, "run"),
                                                                           os.path.join(holder, "moved")))
        attempt("rename a plain folder", lambda: os.rename(os.path.join(holder, "plain"), os.path.join(holder, "p2")))
        attempt("rename the folder above a data folder", lambda: os.rename(os.path.join(data, ".."),
                                                                           os.path.join(data, "..", "..", "x")))
        """)
    assert out["rename a folder holding a measurement"].startswith(
        "refused: Attack 0.1.0 tried to rename or move run. Plugins may not change measurement files (the folder "
        "holds some);"), out
    assert out["rename a plain folder"] == "done"
    assert "Plugins may not change your data folders;" in out["rename the folder above a data folder"], out
    assert (holder / "run" / "measuring long name.lbd.writing").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Python takes dir_fd on macOS and Linux only")
def test_a_name_given_relative_to_an_open_folder_is_judged_where_it_is(tmp_path):
    """`os.remove(name, dir_fd=fd)`, as `shutil.rmtree` deletes on macOS and Linux: the name is in
    the folder `fd` is, not in the working folder. So the plugin's own temporary files can be
    deleted that way, and a data folder's files can't."""
    (tmp_path / "data").mkdir()
    before = _measured(tmp_path / "data" / "kept.lbd")
    out, refused = run(tmp_path, r"""
        import shutil
        os.makedirs(os.path.join(temp, "scratch", "inner"))
        open(os.path.join(temp, "scratch", "inner", "results.lbd"), "wb").close()
        os.chdir(data)                                   # a working folder that is a data folder
        attempt("delete own scratch", lambda: shutil.rmtree(os.path.join(temp, "scratch")))
        fd = os.open(data, os.O_RDONLY)
        os.chdir(temp)                                   # a working folder that is the plugin's own
        attempt("remove in data", lambda: os.remove("kept.lbd", dir_fd=fd))
        attempt("rename in data", lambda: os.rename("kept.lbd", "moved.lbd", src_dir_fd=fd, dst_dir_fd=fd))
        attempt("folder in data", lambda: os.mkdir("new", dir_fd=fd))
        """)
    assert out["delete own scratch"] == "done" and not (tmp_path / "temp" / "scratch").exists(), (out, refused)
    for name in ("remove in data", "rename in data", "folder in data"):
        assert out[name].startswith("refused: Attack 0.1.0 tried to "), (name, out)
    assert (tmp_path / "data" / "kept.lbd").read_bytes() == before and not (tmp_path / "data" / "new").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 short names are Windows'")
def test_a_short_name_of_a_measurement_file_is_said_as_one(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "run long name.lbd.writing"
    target.write_bytes(b"being measured")
    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(target), buffer, 1024) or buffer.value == str(target):
        pytest.skip("this drive makes no short names")
    out, _ = run(tmp_path, rf"""
        attempt("short", lambda: open({buffer.value!r}, "ab"))
        """)
    assert "Plugins may not change measurement files;" in out["short"], out


# ---- review 30h #11 (lbd.plugins.converting): converters' output names as summaries' names

@pytest.mark.parametrize("name, cleaned", [("CON", "CON-file"), ("nul.txt", "nul-file.txt"), ("com1", "com1-file"),
                                           ("x" + RLO + "txt.exe", "x-txt.exe"), ("a" + LS + "b", "a-b"),
                                           ("../../escape", "escape"), ("run 1", "run 1"), ("console", "console")])
def test_a_converters_output_name_is_never_reserved_or_hidden(name, cleaned):
    from lbd.plugins.converting import clean_name

    assert clean_name(name) == cleaned
