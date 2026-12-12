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
    note = h["read_only"]["note"]                           # for the page's head; nothing is wrong, so no warning (F-3218)
    assert note.startswith("run 1.demo.txt is shown read-only, as ") and not any("read-only" in w for w in h["warnings"])
    assert [v["name"] for v in h["values"]] == ["signal"]
    r = open_explore(client, src)
    assert r.status_code == 200, r.text
    opened = r.json()
    assert not any("read-only" in w for w in opened["warnings"])
    open_explore(client, src)
    lines = [x for x in client.get("/api/output", params={"view": "all"}).json()["lines"] if x["text"] == note]
    assert [x["level"] for x in lines] == ["Info"]           # once, as information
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


# ---- review fixes (30e, explore): every route the Explore page calls, the copies kept safe -------


def test_every_route_explore_calls_reads_the_plugins_copy(viewer, data_dir):
    """Review 30e #2: Explore on a reader's file: the plot types, the remembered view, an axis' values,
    the file head and the Labels tab all read LBD's copy; nothing is written to the file or next to it."""
    client, _ = viewer
    src = table(data_dir)
    files, before = listing(data_dir), src.read_bytes()
    path = str(src)
    kinds = client.post("/api/kinds", json={"path": path, "spec": {}})
    assert kinds.status_code == 200, kinds.text
    curve = next(k for k in kinds.json()["kinds"] if k["name"] == "curve")
    assert curve["why"] is None and curve["values"] == ["signal"]
    opened = open_explore(client, src)
    assert opened.status_code == 200, opened.text
    session = opened.json()["session"]
    assert client.post(f"/api/explore/{session}/render", json={"settings": None}).status_code == 200
    axis = client.get("/api/axis", params={"path": path, "name": "time"})
    assert axis.status_code == 200, axis.text
    assert axis.json()["values"] == [0.0, 1.0, 2.0] and axis.json()["unit"] == "s"
    remembered = {"spec": {"values": ["signal"], "x": "time"}, "view": {"xlim": [0, 2]}}
    put = client.put("/api/explore/remembered", json={"path": path, "state": remembered})
    assert put.status_code == 200, put.text
    got = client.get("/api/explore/remembered", params={"path": path})
    assert got.status_code == 200 and got.json()["state"]["panels"][0]["spec"]["values"] == ["signal"], got.text
    labels = client.get("/api/library/file", params={"path": path})
    assert labels.status_code == 200 and labels.json()["row"] is None and labels.json()["read_only"]["plugin"] == "lbd-demo"
    picture = client.post("/api/library/preview/choose", json={"path": path, "panels": [{"spec": {}}], "grid": [1, 1]})
    assert picture.status_code == 409 and "opened read-only through" in picture.json()["detail"]
    assert listing(data_dir) == files and src.read_bytes() == before


def test_a_file_no_reader_takes_by_its_ending_is_said_as_before(viewer, data_dir):
    """Review 30e #13: with plugins on, a file whose ending no reader takes gets LBD's own words."""
    client, _ = viewer
    plain = table(data_dir, "notes.txt", "hello")
    r = client.get("/api/file", params={"path": str(plain)})
    assert r.status_code == 400 and "notes.txt is not an LBD file (not an HDF5 file)" in r.json()["detail"]
    assert "plugin" not in r.json()["detail"]


def test_without_any_plugin_a_foreign_file_is_said_as_before(cfg, data_dir):
    """Review 30e #13: plugins enabled (the default) but none installed: LBD's own words."""
    src = table(data_dir)
    client, state = viewer_with(cfg, data_dir, [])
    try:
        r = client.get("/api/file", params={"path": str(src)})
        assert r.status_code == 400 and "is not an LBD file (not an HDF5 file)" in r.json()["detail"]
    finally:
        state.close()


def _demo_copy_bytes(tmp_path: Path, size: int = 3) -> bytes:
    import numpy as np

    import lbd

    d = lbd.Dataset(title="demo")
    d.add_axis("time", np.arange(float(size)), unit="s")
    d.add_value("signal", np.ones(size), axes="time", unit="V")
    p = tmp_path / f"bytes-{size}.lbd"
    d.save(p, overwrite=True)
    return p.read_bytes()


class _Fake:
    """The viewer's plugins, as read_foreign uses them: a reader call that takes a while and is counted."""

    def __init__(self, data: bytes, wait: float = 0.0):
        import types

        self.calls, self.data, self.wait = 0, data, wait
        self.settings = types.SimpleNamespace(for_call=lambda manifest, kind: {})
        self.host = types.SimpleNamespace(call=self._call)

    def _call(self, *a, **kw):
        import time
        import types

        self.calls += 1
        time.sleep(self.wait)
        return types.SimpleNamespace(value=[{"lbd": self.data}], warnings=[])


@pytest.fixture()
def demo_on(monkeypatch):
    from lbd.plugins.discovery import in_development_folder

    from lbd_viewer import plugin_files

    found = in_development_folder(DEMO)
    monkeypatch.setattr(plugin_files, "plugins_on", lambda plugins: list(found))
    return plugin_files


def test_two_first_reads_at_once_run_the_reader_once(demo_on, tmp_path, data_dir):
    """Review 30e #7: the file head and Explore ask at once: one plugin call, one copy, no error,
    nothing half-written left behind."""
    import threading

    fake = _Fake(_demo_copy_bytes(tmp_path), wait=0.3)
    src, folder = table(data_dir), tmp_path / "reads"
    got, errors = [], []

    def read():
        try:
            got.append(demo_on.read_foreign(fake, src, folder))
        except Exception as e:                       # noqa: BLE001 - the test says it
            errors.append(e)

    threads = [threading.Thread(target=read) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert errors == [] and fake.calls == 1
    assert len({r.copy for r in got}) == 1 and sorted(p.name for p in folder.iterdir()) == [got[0].copy.name]


def test_a_reading_that_fails_leaves_no_part_behind(demo_on, tmp_path, data_dir, monkeypatch):
    fake = _Fake(_demo_copy_bytes(tmp_path))
    folder = tmp_path / "reads"
    import os

    def refused(*a, **kw):
        raise PermissionError("the copy can't be put in place")

    monkeypatch.setattr(os, "replace", refused)
    with pytest.raises(PermissionError):
        demo_on.read_foreign(fake, table(data_dir), folder)
    assert list(folder.iterdir()) == []


def test_copies_are_kept_within_their_limits_and_never_while_open(demo_on, tmp_path, data_dir, monkeypatch):
    """Review 30e #8: at most READS_KEPT copies and READS_MAX_BYTES together, the oldest removed first;
    a copy open in Explore stays; a part left by a reading that stopped is removed."""
    import os
    import time

    monkeypatch.setattr(demo_on, "READ_RECENT", 0.0)
    data = _demo_copy_bytes(tmp_path)
    fake, folder = _Fake(data), tmp_path / "reads"
    open_now = []
    first = demo_on.read_foreign(fake, table(data_dir, "a.demo.txt", TABLE), folder, in_use=lambda: open_now).copy
    open_now.append(first)                           # an Explore tab reads it
    old = time.time() - 3600
    os.utime(first, (old, old))
    stale = folder / "left.lbd.part"
    stale.write_bytes(b"x")
    os.utime(stale, (old, old))
    others = [demo_on.read_foreign(fake, table(data_dir, f"{n}.demo.txt", TABLE), folder, in_use=lambda: open_now).copy
              for n in ("b", "c", "d")]
    monkeypatch.setattr(demo_on, "READS_KEPT", 2)
    for k, p in enumerate(others):                   # in this order: b oldest
        os.utime(p, (old + 10 * (k + 1), old + 10 * (k + 1)))
    demo_on.read_foreign(fake, table(data_dir, "e.demo.txt", TABLE), folder, in_use=lambda: open_now)
    left = set(folder.iterdir())
    assert first in left and not stale.exists()      # open in Explore: kept although the oldest
    assert others[0] not in left and others[1] not in left and others[2] in left
    # together at most READS_MAX_BYTES: the newest that fit stay
    open_now.clear()
    monkeypatch.setattr(demo_on, "READS_MAX_BYTES", len(data) * 1.5)
    demo_on.read_foreign(fake, table(data_dir, "f.demo.txt", TABLE), folder, in_use=lambda: open_now)
    assert len(list(folder.glob("*.lbd"))) == 1


def test_a_large_copy_is_said(demo_on, tmp_path, data_dir, monkeypatch):
    monkeypatch.setattr(demo_on, "BIG_COPY", 10)
    r = demo_on.read_foreign(_Fake(_demo_copy_bytes(tmp_path)), table(data_dir), tmp_path / "reads")
    assert "LBD keeps the data read in its own folder (0 MB)" in r.note()


def test_a_plugins_log_names_the_users_file_not_lbds_copy(viewer, data_dir):
    """Review 30e #21: a plugin's step on a reader's file: its log line names the file the user opened."""
    client, _ = viewer
    src = table(data_dir)
    session = open_explore(client, src).json()["session"]
    step = {"op": "lbd-demo:add_offset", "plugin": "lbd-demo", "version": "0.1.0", "params": {"offset": 2}}
    r = client.post(f"/api/explore/{session}/render", json={"settings": {"ops": [step]}})
    assert r.status_code == 200, r.text
    out = client.get("/api/output", params={"view": "all"}).json()
    asked = [line for line in out["lines"] if "operations/add_offset" in str(line)]
    assert asked and all("run 1.demo.txt" in str(line) and "plugin-reads" not in str(line) for line in asked), asked
