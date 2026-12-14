"""Files left behind after a program stopped (plan 24 decision 14): the Library lists, per open
folder, temporary files older than an hour (a save's or copy and swap's `~name.lbd.….tmp`, a
finish's `name.lbd.finishing`, the label file's `.lbd-library.json.tmp-…`, a heartbeat
`name.lbd.live` without its `name.lbd.writing`). They are only shown, and moved to the Recycle
Bin when the user says so; never removed by themselves."""

import os
import time

import pytest

from lbd_viewer import files, library

HOUR = 3600


def old(p, size=10, age=2 * HOUR):
    p.write_bytes(b"x" * size)
    t = time.time() - age
    os.utime(p, (t, t))
    return p


@pytest.fixture()
def left(data_dir):
    sub = data_dir / "sub"
    return {
        "tmp": old(data_dir / "~curve.lbd.123.tmp", 100),
        "finishing": old(sub / "run.lbd.finishing", 1000),
        "labels_tmp": old(data_dir / ".lbd-library.json.tmp-77", 5),
        "live": old(sub / "gone.lbd.live", 20),
        # not left behind:
        "fresh": old(data_dir / "new.lbd.tmp-9", age=60),                  # a save going on now
        "live_with_writing": old(sub / "run2.lbd.live"),
        "writing": old(sub / "run2.lbd.writing"),
        "other": old(sub / "notes.lbd.bak"),
    }


def test_the_names_that_count(tmp_path):
    for name in ("a.lbd.tmp-1", "~a.lbd.4711.tmp", "~A.lbd.4711-ab12.TMP", "~.lbd-library.json.77.tmp", "A.LBD.TMP-1-ab12", "a.lbd.finishing", ".lbd-library.json.tmp-3", "a.lbd.live"):
        assert library.left_behind_name(name), name
    for name in ("a.lbd", "a.lbd.writing", "a.lbd.json", "a.lbd.bak", "tmp-1.lbd", ".lbd-library.json"):
        assert not library.left_behind_name(name), name


def test_listed_per_open_folder_with_their_size(client, data_dir, left):
    client.post("/api/library/check").raise_for_status()
    found = client.get("/api/library/status").json()["left_behind"]
    want = {str(left[k]) for k in ("tmp", "finishing", "labels_tmp", "live")}
    assert {f["path"] for f in found["files"]} == want
    assert found["count"] == 4 and found["bytes"] == 100 + 1000 + 5 + 20
    assert [f["folder"] for f in found["folders"]] == [str(data_dir)]
    assert all(p.exists() for p in left.values())                         # only shown


def test_a_file_is_listed_once_it_is_an_hour_old(client, data_dir, left):
    client.post("/api/library/check").raise_for_status()
    t = time.time() - 2 * HOUR
    os.utime(left["fresh"], (t, t))                                       # (as if an hour went by)
    client.post("/api/library/check").raise_for_status()
    paths = {f["path"] for f in client.get("/api/library/status").json()["left_behind"]["files"]}
    assert str(left["fresh"]) in paths


def test_moved_to_the_recycle_bin_when_asked_and_only_those(client, data_dir, left, monkeypatch):
    moved = []
    monkeypatch.setattr(files.send2trash, "send2trash", lambda p: (moved.append(p), os.remove(p)))
    client.post("/api/library/check").raise_for_status()
    asked = [str(left["tmp"]), str(left["live"]), str(left["fresh"]), str(data_dir / "curve.lbd")]
    r = client.post("/api/library/left-behind/trash", json={"paths": asked})
    r.raise_for_status()
    out = r.json()
    assert out["trashed"] == [str(left["tmp"]), str(left["live"])]
    assert {s["path"] for s in out["skipped"]} == {str(left["fresh"]), str(data_dir / "curve.lbd")}
    assert all("not a file left behind" in s["reason"] for s in out["skipped"])
    assert moved == [str(left["tmp"]), str(left["live"])]
    assert (data_dir / "curve.lbd").exists() and left["fresh"].exists()
    paths = {f["path"] for f in client.get("/api/library/status").json()["left_behind"]["files"]}
    assert paths == {str(left["finishing"]), str(left["labels_tmp"])}


def test_a_file_that_cant_be_moved_says_why_and_stays(client, data_dir, left, monkeypatch):
    def no_trash(p):
        raise OSError("no Recycle Bin on this drive")
    monkeypatch.setattr(files.send2trash, "send2trash", no_trash)
    client.post("/api/library/check").raise_for_status()
    out = client.post("/api/library/left-behind/trash", json={"paths": [str(left["tmp"])]}).json()
    assert out["trashed"] == [] and "no Recycle Bin" in out["skipped"][0]["reason"]
    assert left["tmp"].exists()


def test_outside_the_open_folders_is_refused(client, tmp_path):
    outside = old(tmp_path / "x.lbd.tmp-1")
    r = client.post("/api/library/left-behind/trash", json={"paths": [str(outside)]})
    assert r.status_code == 200 and r.json()["trashed"] == [] and outside.exists()
