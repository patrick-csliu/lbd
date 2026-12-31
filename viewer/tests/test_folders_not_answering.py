"""An open folder on a share that doesn't answer (Windows waits 10 to 30 s for it) never holds up a
page's request (plan 41, A5). Here such a folder's `isdir` hangs until the test lets it go."""

import os
import threading
import time

import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import library
from lbd_viewer.library import LibraryIndex, Reachability
from lbd_viewer.server import AppState, create_app

AT_ONCE = 2.0         # s; a hanging check lasts until the test ends (a busy test computer needs some room)


class Share:
    """Folders whose disk stops answering (`hang`) and answers again (`back`)."""

    def __init__(self, monkeypatch):
        self.hung, self.go, self.asked = set(), threading.Event(), 0
        isdir, exists, realpath = os.path.isdir, os.path.exists, os.path.realpath

        def waits(real):
            def asked(path, *args, **kw):
                if any(library.is_inside(str(path), f) for f in self.hung):
                    self.asked += 1
                    self.go.wait(30)
                    return False if real is not realpath else real(path, *args, **kw)
                return real(path, *args, **kw)
            return asked
        for name, real in (("isdir", isdir), ("exists", exists), ("realpath", realpath)):
            monkeypatch.setattr(os.path, name, waits(real))

    def hang(self, folder):
        self.hung.add(str(folder))

    def back(self):
        self.hung.clear()
        self.go.set()


@pytest.fixture()
def share(monkeypatch):
    s = Share(monkeypatch)
    yield s
    s.back()


def until(condition, seconds=10.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it didn't happen"
        time.sleep(0.02)


def quick(call):
    start = time.monotonic()
    answer = call()
    assert time.monotonic() - start < AT_ONCE
    return answer


def test_a_folder_that_hangs_holds_up_neither_the_caller_nor_the_others(share, tmp_path):
    near, far = tmp_path / "near", tmp_path / "far"
    near.mkdir()
    share.hang(far)
    r = Reachability(every=0.0, patience=0.2, timeout=0.6)
    looks = quick(lambda: r.look([str(far), str(near), str(tmp_path / "none")]))
    assert looks[str(near)].exists and looks[str(near)].answering
    assert not looks[str(tmp_path / "none")].exists
    assert looks[str(far)].exists and not looks[str(far)].answering      # not known yet: not called gone
    start = time.monotonic()
    r.look([str(far)])                                                   # nobody waits for it again
    assert time.monotonic() - start < 0.15
    until(lambda: not r.look([str(far)])[str(far)].exists)               # silent too long: not there
    assert share.asked == 1                                              # one check at a time, not one per look
    far.mkdir()
    share.back()
    until(lambda: r.look([str(far)])[str(far)].exists and r.look([str(far)])[str(far)].answering)


def test_a_folder_that_goes_and_comes_back_is_seen_at_the_next_look(tmp_path):
    r, f = Reachability(every=0.0, patience=5.0), tmp_path / "f"
    for there in (False, True, False):
        f.mkdir() if there else f.exists() and f.rmdir()
        assert r.look([str(f)])[str(f)].exists is there


@pytest.fixture()
def two(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(library, "REACHABLE", Reachability(every=0.0, patience=0.2, timeout=0.6))
    for name in ("near", "far"):
        (tmp_path / name).mkdir()
        d = lbd.Dataset(title=name)
        d.add_axis("x", [1.0, 2.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        d.save(tmp_path / name / f"{name}.lbd")
        cfg.add_root(str(tmp_path / name), "local")
    return tmp_path / "near", tmp_path / "far"


def test_the_pages_requests_answer_at_once_while_a_folder_hangs(cfg, two, share):
    near, far = two
    state = AppState(cfg, token="t")
    state.preview_processes = False
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", headers={"X-LBD-Token": "t"})
    try:
        client.get("/api/library/status").raise_for_status()
        until(lambda: client.get("/api/library/status").json()["scans"])
        share.hang(far)
        state.library.wake()                                 # the indexing thread meets it too, and waits
        until(lambda: share.asked)
        for _ in range(3):
            assert quick(lambda: client.get("/api/library/status")).status_code == 200
            assert quick(lambda: client.get("/api/state")).status_code == 200
        assert {t["path"] for t in quick(lambda: client.get("/api/library/facets")).json()["folders"]} == {str(near), str(far)}
        until(lambda: any(f"The folder {far} no longer exists (or isn't reachable)" in w
                          for w in client.get("/api/state").json()["warnings"]))
        assert not any(str(near) in w for w in client.get("/api/state").json()["warnings"])
    finally:
        share.back()
        state.close()


def test_files_in_the_other_folders_are_answered_at_once_while_one_hangs(cfg, two, share):
    """Also when the folder that hangs is the first in the list; and a page that watches a file in it
    hears that it is gone, without waiting for its disk each time. What is allowed stays the same."""
    near, far = two
    cfg.remove_root(str(near))
    cfg.add_root(str(near), "local")                         # now after the one that will hang
    state = AppState(cfg, token="t")
    state.preview_processes = False
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", headers={"X-LBD-Token": "t"})
    ask = lambda: client.post("/api/changes", json={"files": [str(near / "near.lbd"), str(far / "far.lbd")], "dirs": [str(far)]})
    try:
        before = ask().json()
        assert before["files"][str(far / "far.lbd")] and before["dirs"][str(far)] and not before["errors"]
        share.hang(far)
        assert quick(lambda: client.get("/api/file", params={"path": str(near / "near.lbd")})).status_code == 200
        library.REACHABLE.look([str(far)])
        until(lambda: state.gone_folder(str(far)))
        now = quick(ask).json()
        assert now["files"] == {str(near / "near.lbd"): before["files"][str(near / "near.lbd")], str(far / "far.lbd"): None}
        assert now["dirs"] == {str(far): None}
        share.back()
        until(lambda: ask().json()["files"][str(far / "far.lbd")])           # back: seen again
        outside = near.parent / "outside.lbd"
        assert client.get("/api/file", params={"path": str(outside)}).status_code == 403
        assert client.get("/api/file", params={"path": str(near / ".." / "outside.lbd")}).status_code == 403
    finally:
        share.back()
        state.close()


def test_files_to_convert_in_a_folder_that_hangs_are_left_out_without_being_asked_for(two, share, tmp_path):
    near, far = two

    class Converter:
        ref = "lbd-x:csv"
        plugin = type("P", (), {"id": "lbd-x", "name": "X"})
        part = type("C", (), {"suffixes": [".csv"], "signature": None})

    for f in (near, far):
        (f / "a.csv").write_text("1,2\n", encoding="utf-8")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(near), str(far)], lambda: True)
    ix.converters = lambda: [Converter]
    ix.scan()
    assert ix.convertible()["count"] == 2
    share.hang(far)
    assert quick(ix.convertible)["count"] == 2               # silent for a moment: as the scan saw them
    until(lambda: ix.convertible()["count"] == 1)            # silent longer: only what can be reached
    assert [f["folder"] for f in quick(ix.convertible)["files"]] == [str(near)]
    ix.away = {str(near): {"since": 1.0, "reason": "can't be listed"}}
    assert quick(ix.convertible)["count"] == 0
    assert [a["exists"] for a in quick(ix.away_folders)] == [True]
    ix.away = {str(far): {"since": 1.0, "reason": "can't be found"}}
    assert [a["exists"] for a in quick(ix.away_folders)] == [False]
    ix.close()


def test_a_clock_that_stands_still_during_the_wait_doesnt_make_a_folder_answer(share, tmp_path, monkeypatch):
    """Windows' clock moves in steps of 16 ms, and a wait may end before the clock says it is over."""
    far = tmp_path / "far"
    share.hang(far)
    r = Reachability(every=0.0, patience=0.1, timeout=0.6)

    class Clock:
        def __getattr__(self, name):
            return (lambda: 1000.0) if name == "monotonic" else getattr(time, name)
    monkeypatch.setattr(library, "time", Clock())
    assert not r.look([str(far)])[str(far)].answering
