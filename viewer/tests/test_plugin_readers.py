"""Plan 30e step 5 (lane p30-3b): readers. A file that isn't LBD's opens read-only in Explore
through a plugin's reader (LBD's test plugin reads its demo text table): the plugin hands LBD a
dataset, LBD keeps its own copy in its folder, and nothing is written to the file or next to it;
nothing is saved from it (a cut, the numbers). Without a reader it opens as before."""

from pathlib import Path

import pytest

from lbd_viewer.catalog import catalog_dir

from test_plugin_converters import DEMO, TABLE, table, viewer_with


@pytest.fixture()
def viewer(cfg, data_dir):
    client, state = viewer_with(cfg, data_dir, [DEMO])
    yield client, state
    state.close()


def listing(folder: Path):
    return sorted(p.name for p in folder.iterdir())


def open_explore(client, path):
    return client.post("/api/explore", json={"path": str(path), "width": 400, "height": 300})


def test_a_foreign_file_opens_read_only_and_nothing_is_written_next_to_it(viewer, cfg, data_dir):
    client, _ = viewer
    src = table(data_dir)
    files = listing(data_dir)
    before, mtime = src.read_bytes(), src.stat().st_mtime_ns
    head = client.get("/api/file", params={"path": str(src)})
    assert head.status_code == 200, head.text
    h = head.json()
    assert h["name"] == "run 1.demo.txt" and h["path"] == str(src)
    assert h["read_only"]["plugin"] == "lbd-demo" and h["read_only"]["reader"] == "demo_table"
    assert h["warnings"][0].startswith("run 1.demo.txt is shown read-only, as ")
    assert [v["name"] for v in h["values"]] == ["signal"]
    r = open_explore(client, src)
    assert r.status_code == 200, r.text
    opened = r.json()
    assert any("read-only" in w for w in opened["warnings"])
    picture = client.post(f"/api/explore/{opened['session']}/render", json={"settings": None})
    assert picture.status_code == 200, picture.text
    # the file and its folder are as they were; LBD's copy is in its own folder
    assert listing(data_dir) == files
    assert src.read_bytes() == before and src.stat().st_mtime_ns == mtime
    assert len(list((catalog_dir(cfg.dir) / "plugin-reads").glob("*.lbd"))) == 1


def test_nothing_is_saved_from_a_file_opened_read_only(viewer, data_dir):
    client, _ = viewer
    src = table(data_dir)
    files = listing(data_dir)
    session = open_explore(client, src).json()["session"]
    cut = client.post(f"/api/explore/{session}/save-cut", json={"which": "trace", "index": {"time": 0}, "trace": 0})
    assert cut.status_code == 409 and "convert it to .lbd first" in cut.json()["detail"]
    numbers = client.post("/api/explore/export-csv", json={"sessions": [session]})
    assert numbers.status_code == 409 and "opened read-only through" in numbers.json()["detail"]
    assert listing(data_dir) == files


def test_the_copy_follows_the_file(viewer, cfg, data_dir):
    client, _ = viewer
    src = table(data_dir)
    first = client.get("/api/file", params={"path": str(src)}).json()
    src.write_text(TABLE + "3 5.0\n", encoding="utf-8")
    changed = client.get("/api/file", params={"path": str(src)}).json()
    assert first["values"][0]["shape"] == [3] and changed["values"][0]["shape"] == [4]


def test_a_file_no_reader_takes_is_said(viewer, data_dir):
    client, _ = viewer
    other = table(data_dir, "notes.demo.txt", "# something else\n")   # the ending fits, the start doesn't
    r = client.get("/api/file", params={"path": str(other)})
    assert r.status_code == 404 and "no reader of a plugin that is on opens it" in r.json()["detail"]


def test_a_reader_that_fails_names_the_plugin(viewer, data_dir):
    client, _ = viewer
    bad = table(data_dir, "bad.demo.txt", "# demo-table 1\n0 x\n")
    files = listing(data_dir)
    r = client.get("/api/file", params={"path": str(bad)})
    assert r.status_code == 400 and r.json()["plugin"] == "lbd-demo" and r.json()["call"]
    assert "bad.demo.txt, line 2: expected two numbers" in r.json()["detail"]
    assert listing(data_dir) == files


def test_without_plugins_a_foreign_file_is_not_read(cfg, data_dir):
    src = table(data_dir)
    client, state = viewer_with(cfg, data_dir, [])
    try:
        state.plugins.use_options(no_plugins=True)
        r = client.get("/api/file", params={"path": str(src)})
        assert r.status_code >= 400 and "read_only" not in r.text
    finally:
        state.close()
