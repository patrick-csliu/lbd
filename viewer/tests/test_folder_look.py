"""Plan 35 §11: a plugin page's Folders with `empty_folders = "hide"` shows a folder only once a file
of the page's kinds is found in it or below it (scan.FolderLook, GET /api/holds). The answers are
kept and asked again cheaply; a file added or removed later changes them; a folder that can't be
read answers None (the page shows it, marked)."""

import os

import pytest
from fastapi.testclient import TestClient

from lbd_viewer import scan
from lbd_viewer.server import AppState, create_app


def test_the_kinds_follow_the_folder_listings_rule():
    accept = scan.kinds_test(["lbd", ".table.txt"])
    assert accept("a.lbd") and accept("b.LBD.writing") and accept("run 1.table.txt")
    assert not accept("style.lbd.json") and not accept("pic.png") and not accept("notes.txt")
    own = scan.kinds_test([".table.txt"])                 # without "lbd": its own kinds only
    assert own("x.table.txt") and not own("a.lbd")
    assert scan.kinds_test(["image"])("pic.PNG")


def test_a_folder_holds_a_kind_below_it_and_not_in_skipped_folders(tmp_path):
    look = scan.FolderLook()
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (tmp_path / "empty").mkdir()
    (tmp_path / "skipped" / ".git").mkdir(parents=True)
    (tmp_path / "skipped" / ".git" / "x.table.txt").write_text("", encoding="utf-8")
    (deep / "run.table.txt").write_text("", encoding="utf-8")
    assert look.holds(tmp_path / "a", [".table.txt"]) == {"holds": True, "error": None}
    assert look.holds(tmp_path / "empty", [".table.txt"]) == {"holds": False, "error": None}
    assert look.holds(tmp_path / "skipped", [".table.txt"])["holds"] is False      # as the tree: .git isn't looked into
    assert look.holds(tmp_path / "a", ["lbd"])["holds"] is False                    # another page's kinds: its own answer


def test_a_file_added_or_removed_later_changes_the_answer(tmp_path):
    look = scan.FolderLook()
    sub = tmp_path / "sub" / "deeper"
    sub.mkdir(parents=True)
    assert look.holds(tmp_path / "sub", ["lbd"])["holds"] is False
    added = sub / "new.lbd"
    added.write_bytes(b"")
    # a folder's time changes with what it holds; on a coarse clock, make sure it differs
    st = os.stat(sub)
    os.utime(sub, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert look.holds(tmp_path / "sub", ["lbd"])["holds"] is True
    added.unlink()
    assert look.holds(tmp_path / "sub", ["lbd"])["holds"] is False                  # its file gone: looked again


def test_answers_are_kept_and_only_the_folders_times_are_read_again(tmp_path, monkeypatch):
    look = scan.FolderLook()
    (tmp_path / "x" / "y").mkdir(parents=True)
    assert look.holds(tmp_path / "x", ["lbd"])["holds"] is False
    scans = []
    real = os.scandir
    monkeypatch.setattr(scan.os, "scandir", lambda p: scans.append(p) or real(p))
    assert look.holds(tmp_path / "x", ["lbd"])["holds"] is False
    assert scans == []                                                              # nothing changed: not listed again


def test_a_folder_that_cant_be_read_answers_none_with_the_reason(tmp_path, monkeypatch):
    look = scan.FolderLook()
    locked = tmp_path / "top" / "locked"
    locked.mkdir(parents=True)
    real = os.scandir

    def scandir(p):
        if os.path.normcase(str(p)) == os.path.normcase(str(locked)):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p)

    monkeypatch.setattr(scan.os, "scandir", scandir)
    answer = look.holds(tmp_path / "top", ["lbd"])
    assert answer["holds"] is None and "Permission denied" in answer["error"] and "locked" in answer["error"]
    (tmp_path / "top" / "found.lbd").write_bytes(b"")                              # a file found: yes after all
    st = os.stat(tmp_path / "top")
    os.utime(tmp_path / "top", ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert look.holds(tmp_path / "top", ["lbd"])["holds"] is True


def _link_folder(link, target):
    """A Windows junction (no rights needed) or, elsewhere, a symbolic link from `link` to `target`."""
    if os.name == "nt":
        import subprocess

        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_link_or_junction_isnt_looked_through(tmp_path):
    """A link (a Windows junction too) below a folder leads elsewhere, maybe outside the open
    folders or back up to itself: not looked through. A folder holding only links answers None
    (shown, marked, with why), never what lies behind a link."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "far.lbd").write_bytes(b"")
    top = tmp_path / "open" / "top"
    top.mkdir(parents=True)
    _link_folder(top / "to outside", outside)
    _link_folder(top / "loop", tmp_path / "open")
    look = scan.FolderLook()
    answer = look.holds(top, ["lbd"])
    assert answer["holds"] is None and "a link to another folder" in answer["error"]
    (top / "here.lbd").write_bytes(b"")                                            # a file of its own: yes
    st = os.stat(top)
    os.utime(top, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert look.holds(top, ["lbd"]) == {"holds": True, "error": None}


def test_a_folder_too_large_to_look_through_answers_none(tmp_path, monkeypatch):
    for i in range(5):
        (tmp_path / "big" / f"sub{i}").mkdir(parents=True)
    monkeypatch.setattr(scan.FolderLook, "MAX_FOLDERS", 3)
    answer = scan.FolderLook().holds(tmp_path / "big", ["lbd"])
    assert answer["holds"] is None and "too large to look through" in answer["error"]
    monkeypatch.setattr(scan.FolderLook, "MAX_FOLDERS", 100)
    monkeypatch.setattr(scan.FolderLook, "MAX_SECONDS", 0.0)
    answer = scan.FolderLook().holds(tmp_path / "big", ["lbd"])
    assert answer["holds"] is None and "too large to look through" in answer["error"]


@pytest.fixture()
def client(cfg, data_dir):
    state = AppState(cfg, token="t")
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    c.headers["X-LBD-Token"] = "t"
    c.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield c
    state.close()


def test_over_http_and_what_is_refused(client, data_dir, tmp_path):
    (data_dir / "tables" / "old").mkdir(parents=True)
    (data_dir / "tables" / "old" / "run.table.txt").write_text("", encoding="utf-8")
    (data_dir / "nothing").mkdir()
    ask = lambda path, kinds: client.get("/api/holds", params={"path": str(path), "kinds": kinds})
    assert ask(data_dir / "tables", "lbd,.table.txt").json() == {"holds": True, "error": None}
    assert ask(data_dir / "nothing", "lbd,.table.txt").json() == {"holds": False, "error": None}
    r = ask(data_dir / "nothing", "table")
    assert r.status_code == 400 and "isn't a kind of file" in r.json()["detail"]
    r = ask(data_dir / "nothing", "")
    assert r.status_code == 400 and "give 1 to 32 kinds" in r.json()["detail"]
    r = ask(data_dir / "gone", "lbd")
    assert r.status_code == 404 and "not a folder" in r.json()["detail"]
    outside = tmp_path / "outside"
    outside.mkdir()
    assert ask(outside, "lbd").status_code == 403                                # only the open folders
