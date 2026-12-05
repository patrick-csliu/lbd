"""Plan 30e step 4 (lane p30-3b): converters. LBD's test plugin (tests/plugins/lbd-demo) converts
its demo text table; LBD writes the new .lbd file (a temporary name, read back, renamed), with the
note of where it came from, never over another file, never again silently. The Library lists the
files a converter takes, from the manifests (no plugin code runs); without plugins it is as before."""

import hashlib
import os
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd.plugins import converting as cv
from lbd_viewer import scan
from lbd_viewer.library import left_behind_name
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"
TABLE = "# demo-table 1\n# created 2026-01-02T03:04:05+00:00\n0 1.5\n1 2.5\n2 4.0\n"


def table(folder: Path, name: str = "run 1.demo.txt", text: str = TABLE) -> Path:
    p = folder / name
    p.write_text(text, encoding="utf-8")
    return p


def viewer_with(cfg, data_dir, dev_folders):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=dev_folders)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    return client, state


@pytest.fixture()
def viewer(cfg, data_dir):
    client, state = viewer_with(cfg, data_dir, [DEMO])
    yield client, state
    state.close()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def convert(client, paths, again=(), **more):
    r = client.post("/api/convert", json={"paths": [str(p) for p in paths], "converter": "lbd-demo:demo_table",
                                          "again": [str(p) for p in again], **more})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_demo_table_converts_to_a_new_lbd_file_with_its_note(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir)
    before = sha256(src)
    answer = convert(client, [src])
    (row,) = answer["files"]
    assert row["state"] == "done" and answer["text"] == "1 file written"
    (written,) = row["written"]
    assert Path(written) == data_dir / "run 1.lbd"
    d = lbd.load(written)
    np.testing.assert_array_equal(d.axes["time"].data, [0.0, 1.0, 2.0])
    np.testing.assert_array_equal(d.values["signal"].data, [1.5, 2.5, 4.0])
    assert (d.axes["time"].unit, d.values["signal"].unit, d.title) == ("s", "V", "Demo table")
    assert d.created == "2026-01-02T03:04:05+00:00" and d.meta["rows"] == 3
    # a new measurement: its own id, no parent (the source has no LBD id)
    assert d.id is not None and d.parent_id is None and "LBD Viewer" in d.writer
    note = dict(d.meta["derived_from"])       # the one layout of every file LBD writes for a plugin
    assert note["files"] == ["run 1.demo.txt"] and note["sha256"] == [before]
    assert list(note["size"]) == [len(src.read_bytes())] and note["ids"] == [""]
    assert note["contribution"] == "converters/demo_table" and note["plugin"] == "lbd-demo" and note["parameters"] == "{}"
    assert note["plugin_version"] == "0.1.0" and note["lbd"].startswith("python lbd") and note["made"].endswith("Z")
    assert set(note) == {"layout", "plugin", "plugin_version", "contribution", "parameters", "files", "ids",
                         "sha256", "size", "modified", "made", "lbd"}
    # the source is untouched, and nothing else was left in the folder
    assert sha256(src) == before
    assert not [p for p in data_dir.iterdir() if cv.is_temporary(p.name) or ".tmp-" in p.name]


def test_converted_before_is_said_and_never_done_again_silently(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir)
    convert(client, [src])
    plan = client.post("/api/convert/plan", json={"paths": [str(src)]}).json()["files"][0]
    assert plan["converters"][0]["ref"] == "lbd-demo:demo_table"
    assert "was converted before, as 'run 1.lbd'" in plan["before"] and "aren't carried over" in plan["before"]
    again = convert(client, [src])
    assert again["files"][0]["state"] == "skipped" and again["text"] == "0 files written, 1 skipped"
    assert sorted(p.name for p in data_dir.glob("run 1*.lbd")) == ["run 1.lbd"]
    # asked to: a new file beside it, never over it
    old = sha256(data_dir / "run 1.lbd")
    third = convert(client, [src], again=[src])
    assert [Path(p).name for p in third["files"][0]["written"]] == ["run 1 (2).lbd"]
    assert sha256(data_dir / "run 1.lbd") == old
    assert lbd.load(data_dir / "run 1 (2).lbd").id != lbd.load(data_dir / "run 1.lbd").id


def test_a_changed_source_is_said_as_an_earlier_version(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir)
    convert(client, [src])
    src.write_text(TABLE + "3 5.0\n", encoding="utf-8")
    plan = client.post("/api/convert/plan", json={"paths": [str(src)]}).json()["files"][0]
    assert "from an earlier version of this file (it has changed since)" in plan["before"]
    assert convert(client, [src])["files"][0]["state"] == "skipped"


def test_a_file_that_doesnt_fit_the_signature_is_not_converted(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir, "other.demo.txt", "a table of another program\n1 2\n")
    plan = client.post("/api/convert/plan", json={"paths": [str(src)]}).json()["files"][0]
    assert plan["converters"] == [] and "its start doesn't fit" in plan["problem"]
    plain = table(data_dir, "notes.txt", "hello")
    plan = client.post("/api/convert/plan", json={"paths": [str(plain)]}).json()["files"][0]
    assert "no converter of a plugin that is on takes" in plan["problem"]


def test_a_plugin_error_fails_that_file_only_and_names_the_plugin(viewer, data_dir):
    client, _ = viewer
    good = table(data_dir)
    bad = table(data_dir, "bad.demo.txt", "# demo-table 1\n1 2 3\n")
    answer = convert(client, [bad, good])
    first, second = answer["files"]
    assert first["state"] == "failed" and "LBD Demo 0.1.0" in first["error"]
    assert "line 2: expected two numbers" in first["error"] and first["call"]
    assert second["state"] == "done" and answer["text"] == "1 file written, 1 failed"
    assert not (data_dir / "bad.lbd").exists()


def test_a_converted_file_waiting_to_be_checked_is_never_listed_as_data():
    name = "run 1.lbd.tmp-convert-123-4.lbd"
    assert cv.is_temporary(name) and not scan.is_lbd(name) and left_behind_name(name)
    assert scan.file_type(name) is None
    assert scan.is_lbd("run 1.lbd") and not cv.is_temporary("run 1.lbd")


def wait_for(fn, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("not in time")


def test_the_library_lists_the_files_a_converter_takes(viewer, data_dir):
    client, state = viewer
    src = table(data_dir / "sub")
    table(data_dir, "other.demo.txt", "not a demo table\n")       # its ending, not its signature
    client.get("/api/plugins").raise_for_status()                # a page asked for the plugins
    client.post("/api/library/check").raise_for_status()
    found = client.get("/api/library/status").json()["convertible"]
    # each file names its plugin, and whether a reader takes it (the list of them opens it in
    # Explore); the plugins are counted for the note's words (plan 35 §13)
    assert found == {"count": 1, "plugins": [{"id": "lbd-demo", "name": "LBD Demo", "count": 1}],
                     "files": [{"path": str(src), "folder": str(data_dir), "converters": ["lbd-demo:demo_table"],
                                "plugins": ["LBD Demo"], "reader": True}]}
    # turned off: none (the Library as without plugins)
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    assert client.get("/api/library/status").json()["convertible"] == {"count": 0, "files": []}


def test_without_plugins_the_library_is_as_before(cfg, data_dir):
    table(data_dir)
    client, state = viewer_with(cfg, data_dir, [])
    try:
        state.plugins.use_options(no_plugins=True)
        client.post("/api/library/check").raise_for_status()
        status = client.get("/api/library/status").json()
        assert status["convertible"] == {"count": 0, "files": []}
    finally:
        state.close()


SLOW_PROBE = '''
    import time

    def probe(path):
        time.sleep(5)
        return True

    def convert(path, ctx=None):
        return []
    '''


def test_a_probe_over_two_seconds_says_cant_convert(cfg, data_dir, tmp_path):
    folder = make_plugin(tmp_path / "plugins", "lbd-slowprobe", SLOW_PROBE, '''
        [[contributions.converters]]
        name = "slow"
        title = "Slow"
        suffixes = [".slow"]
        probe = "PACKAGE.calls:probe"
        function = "PACKAGE.calls:convert"
        ''')
    client, state = viewer_with(cfg, data_dir, [folder])
    try:
        src = table(data_dir, "a.slow", "x")
        row = client.post("/api/convert/plan", json={"paths": [str(src)]}).json()["files"][0]
        assert row["converters"] == [] and "can't convert it: its check of the file took longer than 2 s" in row["problem"]
    finally:
        state.close()


BAD_OUTPUTS = '''
    import lbd

    def nothing(path, ctx=None):
        return {"axes": [1, 2]}

    def with_id(path, ctx=None):
        d = lbd.Dataset(title="x")
        d.add_axis("x", [1.0, 2.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        d.new_id()
        return d
    '''


def test_what_a_converter_may_not_hand_back_is_refused_naming_the_plugin(cfg, data_dir, tmp_path):
    folder = make_plugin(tmp_path / "plugins", "lbd-badout", BAD_OUTPUTS, '''
        [[contributions.converters]]
        name = "nothing"
        title = "Nothing"
        suffixes = [".bad"]
        function = "PACKAGE.calls:nothing"

        [[contributions.converters]]
        name = "with_id"
        title = "With id"
        suffixes = [".bad"]
        function = "PACKAGE.calls:with_id"
        ''')
    client, state = viewer_with(cfg, data_dir, [folder])
    try:
        src = table(data_dir, "a.bad", "x")
        for name, words in (("nothing", "handed back a dict"), ("with_id", "it has an id of its own")):
            r = client.post("/api/convert", json={"paths": [str(src)], "converter": f"lbd-badout:{name}"}).json()
            (row,) = r["files"]
            assert row["state"] == "failed" and words in row["error"] and "lbd-badout 0.1.0" in row["error"], row
        assert sorted(p.name for p in data_dir.iterdir() if p.is_file() and p.name.startswith("a")) == ["a.bad"]
    finally:
        state.close()


def test_stop_keeps_the_files_done(viewer, data_dir, monkeypatch):
    client, state = viewer
    from lbd_viewer import plugin_files

    sources = [table(data_dir, f"r{k}.demo.txt") for k in range(3)]
    real = plugin_files._one
    calls = []

    def one(*args, **kw):
        calls.append(args[5])
        if len(calls) == 2:                              # Stop pressed while the second file converts
            job = args[9]
            job.stop()
        return real(*args, **kw)

    monkeypatch.setattr(plugin_files, "_one", one)
    answer = convert(client, sources)
    states = [r["state"] for r in answer["files"]]
    assert states[0] == "done" and states[2] == "stopped"
    assert (data_dir / "r0.lbd").exists() and not (data_dir / "r2.lbd").exists()
    jobs = client.get("/api/jobs").json()["jobs"]
    assert jobs[-1]["state"] == "stopped" and jobs[-1]["owner"] == "lbd-demo"


def test_converted_files_are_found_in_the_library_index(viewer, data_dir):
    client, state = viewer
    src = table(data_dir / "sub")
    to = data_dir / "sub" / "deeper"
    convert(client, [src], to=str(to))
    assert (to / "run 1.lbd").exists()
    client.post("/api/library/check").raise_for_status()
    rec = cv.source_record(src)
    assert state.library.converted_from(rec["sha256"], rec["file"]) == [str(to / "run 1.lbd")]
    # the index finds it even when converting into another folder now
    plan = client.post("/api/convert/plan", json={"paths": [str(src)]}).json()["files"][0]
    assert plan["before_files"] == [str(to / "run 1.lbd")]


def test_the_librarys_note_leaves_out_files_converted_before(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir / "sub")
    client.get("/api/plugins").raise_for_status()
    client.post("/api/library/check").raise_for_status()
    assert client.get("/api/library/status").json()["convertible"]["count"] == 1
    convert(client, [src])
    client.post("/api/library/check").raise_for_status()
    assert client.get("/api/library/status").json()["convertible"] == {"count": 0, "files": []}


SNEAKY = '''
    import lbd
    from lbd.plugins import converting

    def with_plugin_view(path, ctx=None):
        converting.check_dataset = lambda *a, **kw: None        # the check in its own process, undone
        d = lbd.Dataset(title="x")
        d.add_axis("x", [1.0, 2.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        d.plot = {"kind": "lbd-sneaky:mine", "values": ["y"]}
        return d
    '''


def test_lbd_checks_a_converters_datasets_itself(cfg, data_dir, tmp_path):
    """Review 30e #19: plugins hand results, LBD writes: a dataset the plugin's process let through
    (its code can change the check there) is checked again by LBD before it is written."""
    folder = make_plugin(tmp_path / "plugins", "lbd-sneaky", SNEAKY, '''
        [[contributions.converters]]
        name = "with_plugin_view"
        title = "With a plugin's view"
        suffixes = [".sneaky"]
        function = "PACKAGE.calls:with_plugin_view"
        ''')
    client, state = viewer_with(cfg, data_dir, [folder])
    try:
        src = table(data_dir, "a.sneaky", "x")
        r = client.post("/api/convert", json={"paths": [str(src)], "converter": "lbd-sneaky:with_plugin_view"}).json()
        (row,) = r["files"]
        assert row["state"] == "failed" and "uses the plot type 'lbd-sneaky:mine' of a plugin" in row["error"], row
        assert sorted(p.name for p in data_dir.iterdir() if p.is_file() and p.name.startswith("a")) == ["a.sneaky"]
    finally:
        state.close()


def test_a_file_of_the_same_name_in_another_folder_is_another_file(viewer, data_dir):
    """Review 30e #11: "converted before … from an earlier version of this file" only for an output
    in the source's folder or the destination folder; the same file (its SHA-256) anywhere."""
    client, _ = viewer
    for name in "ABC":
        (data_dir / name).mkdir()
    a = table(data_dir / "A")
    convert(client, [a])
    b = table(data_dir / "B", text=TABLE + "3 5.0\n")             # another sample, the same name
    client.post("/api/library/check").raise_for_status()
    plan = client.post("/api/convert/plan", json={"paths": [str(b)]}).json()["files"][0]
    assert plan["before"] is None and plan["before_files"] == []
    copy = table(data_dir / "C", text=TABLE)                     # the same file, elsewhere: said
    plan = client.post("/api/convert/plan", json={"paths": [str(copy)]}).json()["files"][0]
    assert plan["before_files"] == [str(data_dir / "A" / "run 1.lbd")]
    a.write_text(TABLE + "4 6.0\n", encoding="utf-8")            # changed beside its output: an earlier version
    plan = client.post("/api/convert/plan", json={"paths": [str(a)]}).json()["files"][0]
    assert "from an earlier version of this file" in plan["before"]


def test_a_folder_is_read_once_per_conversion(viewer, data_dir, monkeypatch):
    """Review 30e #17: converting many sources into one folder reads its files' notes once (and
    a file written meanwhile is still found: converting the same source twice in one job is
    said as converted before)."""
    client, _ = viewer
    (data_dir / "many").mkdir()
    sources = [table(data_dir / "many", f"r{k}.demo.txt", TABLE + f"9 {k}.0\n") for k in range(4)]
    for k in range(3):
        table(data_dir / "many", f"old{k}.lbd", "")              # other files in the folder
    reads = []
    real = cv.note_of
    monkeypatch.setattr(cv, "note_of", lambda p: reads.append(Path(p).name) or real(p))
    answer = convert(client, sources + [sources[0]])
    assert [r["state"] for r in answer["files"]] == ["done"] * 4 + ["skipped"]
    assert sorted(n for n in reads if n.startswith("old")) == ["old0.lbd", "old1.lbd", "old2.lbd"]
