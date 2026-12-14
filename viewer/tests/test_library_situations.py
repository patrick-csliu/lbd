"""Folders and files that go away (plan 29, item 4): each situation run on a scratch Library of
its own (open folders A and B with labelled files, A/sub, a folder outside the Library), checked
for the list, the labels, Missing files and what is written on disk."""

import os
from pathlib import Path

import pytest

import lbd
from lbd_viewer import labels, library_labels as ll
from lbd_viewer.library import LibraryIndex


def make(folder: Path, name: str, title: str = "t", created: str = "2026-10-29T10:00:00+08:00") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title, created=created)
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    d.save(folder / name)
    return folder / name


class Lib:
    """A scratch Library: its open folders can be changed as the Settings' list is."""

    def __init__(self, tmp: Path, roots):
        self.roots = [str(r) for r in roots]
        self.ix = LibraryIndex(tmp / "db", lambda: list(self.roots), lambda: True)
        self.ix.trash = lambda p: Path(p).unlink()
        self.ix.scan()

    def names(self, **kw):
        return sorted(r["name"] for r in self.ix.list(limit=1000, **kw)["rows"])

    def row(self, name):
        return next(r for r in self.ix.list(limit=1000)["rows"] if r["name"] == name)


@pytest.fixture()
def two(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    make(a, "one.lbd", "One")
    make(a / "sub", "deep.lbd", "Deep")
    make(b, "three.lbd", "Three")
    lib = Lib(tmp_path, [a, b])
    ll.set_labels(lib.ix, [str(a / "one.lbd")], {"add_tags": ["in A"]})
    ll.set_labels(lib.ix, [str(b / "three.lbd")], {"add_tags": ["in B"], "star": True})
    return lib, a, b


def sidecar(folder: Path) -> bytes:
    return (folder / labels.SIDECAR).read_bytes()


# ---- rows 1 and 11: a folder removed from the Library ------------------------------------------

def test_a_folder_removed_from_the_library_leaves_nothing_missing_and_its_label_file_unchanged(two):
    lib, a, b = two
    before = sidecar(b)
    lib.roots.remove(str(b))
    lib.ix.scan()
    assert lib.names() == ["deep.lbd", "one.lbd"]
    assert lib.ix.missing == [] and lib.ix.facets()["missing"] == 0
    assert sidecar(b) == before                                       # nothing in it is changed
    # a label renamed or removed meanwhile doesn't reach it (added back, it shows the old name)
    ll.rename_label(lib.ix, "tags", "in B", "renamed")
    ll.remove_label(lib.ix, "tags", "in A")
    assert sidecar(b) == before
    lib.roots.append(str(b))                                          # added again: its labels are back
    lib.ix.scan()
    assert lib.row("three.lbd")["tags"] == ["in B"] and lib.row("three.lbd")["star"]
    assert lib.ix.missing == []


def test_the_same_files_in_two_open_folders_then_one_removed(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    make(a, "one.lbd", "One")
    b.mkdir()
    (b / "one.lbd").write_bytes((a / "one.lbd").read_bytes())         # an identical copy
    lib = Lib(tmp_path, [a, b])
    ll.set_labels(lib.ix, [str(b / "one.lbd")], {"add_tags": ["both"]})
    assert (b / labels.SIDECAR).exists()
    before_b = sidecar(b)
    lib.roots.remove(str(b))
    lib.ix.scan()
    assert lib.names() == ["one.lbd"] and lib.row("one.lbd")["tags"] == ["both"]
    assert lib.ix.missing == []
    assert sidecar(b) == before_b                                     # not moved, not deleted


def test_a_folder_whose_last_data_file_left_still_has_its_labels_followed(two):
    lib, a, b = two
    os.replace(b / "three.lbd", a / "three.lbd")                      # B's last data file moves to A
    lib.ix.scan()
    assert lib.row("three.lbd")["tags"] == ["in B"] and lib.ix.missing == []


def test_an_inner_open_folder_removed_keeps_the_outer_ones_labels(tmp_path):
    a = tmp_path / "A"
    make(a / "sub", "deep.lbd", "Deep")
    lib = Lib(tmp_path, [a, a / "sub"])                               # a folder opened twice
    ll.set_labels(lib.ix, [str(a / "sub" / "deep.lbd")], {"add_tags": ["deep"]})
    lib.roots.remove(str(a / "sub"))                                  # still inside A: nothing changes
    lib.ix.scan()
    assert lib.row("deep.lbd")["tags"] == ["deep"] and lib.ix.missing == []


# ---- row 14: a folder that is there but can't be listed -----------------------------------------

def _unlistable(monkeypatch, folder: Path) -> None:
    """Listing `folder` fails as without permission (a cloud error does the same); it is still there."""
    real = os.scandir

    def scandir(path="."):
        if os.path.normcase(os.fspath(path)) == os.path.normcase(str(folder)):
            raise PermissionError(13, "Access is denied", str(folder))
        return real(path)
    monkeypatch.setattr(os, "scandir", scandir)


@pytest.mark.parametrize("which", ["subfolder", "open folder"])
def test_a_folder_that_cant_be_listed_keeps_its_files_and_labels(two, monkeypatch, which):
    lib, a, b = two
    ll.set_labels(lib.ix, [str(a / "sub" / "deep.lbd")], {"add_tags": ["deep"]})
    folder = a / "sub" if which == "subfolder" else a
    with monkeypatch.context() as m:
        _unlistable(m, folder)
        found = lib.ix.scan()
        assert found.gone == []
        assert lib.names() == ["deep.lbd", "one.lbd", "three.lbd"]          # still listed …
        assert lib.row("deep.lbd")["tags"] == ["deep"] and lib.ix.missing == []   # … with their labels
        assert str(folder) in lib.ix.unreachable
        assert any(e["path"] == str(folder) and "stay listed" in e["error"] for e in lib.ix.status["errors"])
    back = lib.ix.scan()                                                     # listed again
    assert back.new == [] and back.gone == [] and lib.ix.unreachable == [] and lib.ix.missing == []
    assert lib.row("deep.lbd")["tags"] == ["deep"]


def test_a_subfolder_deleted_takes_its_files_and_labels_with_it(two):
    import shutil

    lib, a, b = two
    ll.set_labels(lib.ix, [str(a / "sub" / "deep.lbd")], {"add_tags": ["deep"]})
    shutil.rmtree(a / "sub")                                                 # row 5
    lib.ix.scan()
    assert lib.names() == ["one.lbd", "three.lbd"] and lib.ix.missing == []


# ---- rows 2-4: an open folder deleted, offline, renamed or moved --------------------------------

def test_an_open_folder_that_cant_be_found_is_kept_with_since_when_and_why(two, tmp_path):
    lib, a, b = two
    away = tmp_path / "B elsewhere"
    b.rename(away)                                                    # deleted, offline or moved: LBD can't tell
    lib.ix.scan()
    assert lib.names() == ["deep.lbd", "one.lbd", "three.lbd"] and lib.ix.missing == []
    (notice,) = lib.ix.away_folders()
    assert notice["folder"] == str(b) and notice["open"] and notice["files"] == 1 and notice["since"] > 0
    assert lib.row("three.lbd")["away"] == str(b) and lib.row("one.lbd")["away"] is None
    # "since" is kept over a restart
    again = LibraryIndex(tmp_path / "db", lambda: list(lib.roots), lambda: True)
    again.scan()
    assert again.away_folders()[0]["since"] == notice["since"]
    away.rename(b)                                                    # back: as before, nothing read again
    found = again.scan()
    assert again.away_folders() == [] and found.new == [] and found.changed == []
    assert again.list(q='tag:"in B"')["total"] == 1


def test_choose_its_new_place_keeps_the_rows_and_labels(two, tmp_path):
    lib, a, b = two
    moved = tmp_path / "B moved"
    b.rename(moved)
    lib.ix.scan()

    def change_roots(old, new):
        lib.roots[lib.roots.index(str(b))] = new
    pairs = lib.ix.move_root(str(b), str(moved), change_roots)
    assert pairs == [(str(b / "three.lbd"), str(moved / "three.lbd"))]
    found = lib.ix.scan()
    assert found.new == [] and found.changed == [] and found.gone == []          # nothing read again
    assert lib.row("three.lbd")["path"] == str(moved / "three.lbd")
    assert lib.row("three.lbd")["tags"] == ["in B"] and lib.ix.away_folders() == [] and lib.ix.missing == []


def test_choose_its_new_place_keeps_the_plugin_columns_values(two, tmp_path):
    """Review 30e #12: a plugin column's values move with their files (not made again, no rows left
    at the old paths)."""
    lib, a, b = two
    pending = [r for r in lib.ix.plugin_pending("lbd-x/counts", "1.0", 50) if r[0] == str(b / "three.lbd")]
    lib.ix.put_plugin_values("lbd-x/counts", "1.0", ["lbd-x.n"], [(p, v, {"lbd-x.n": ("3", 3.0, "")}, None)
                                                                  for p, v, _ in pending])
    moved = tmp_path / "B moved"
    b.rename(moved)
    lib.ix.scan()

    def change_roots(old, new):
        lib.roots[lib.roots.index(str(b))] = new
    lib.ix.move_root(str(b), str(moved), change_roots)
    assert str(moved / "three.lbd") not in [r[0] for r in lib.ix.plugin_pending("lbd-x/counts", "1.0", 50)]
    assert lib.ix.list(q="plugins.lbd-x.n:3")["total"] == 1
    db = lib.ix._connect()
    assert db.execute("SELECT COUNT(*) FROM plugin_meta WHERE path = ?", [str(b / "three.lbd")]).fetchone()[0] == 0


def test_choose_its_new_place_refuses_another_folder(two, tmp_path):
    lib, a, b = two
    other = tmp_path / "other"
    make(other, "unrelated.lbd")
    b.rename(tmp_path / "gone")
    lib.ix.scan()
    with pytest.raises(ValueError, match="doesn't look like B moved"):
        lib.ix.move_root(str(b), str(other), lambda o, n: None)
    with pytest.raises(ValueError, match="folder of the Library already"):
        lib.ix.move_root(str(b), str(a / "sub"), lambda o, n: None)
    assert lib.row("three.lbd")["away"] == str(b)                    # nothing changed


# ---- row 12: a folder's label file deleted -------------------------------------------------------

def test_a_label_file_gone_is_said_with_what_came_back_and_what_didnt(two):
    from lbd_viewer.label_writer import LabelWriter

    lib, a, b = two
    writer = LabelWriter(lib.ix, lambda: "in_place")
    writer.check()
    assert writer.run_due(everything=True) >= 1                       # one.lbd holds its labels now
    ll.set_labels(lib.ix, [str(a / "sub" / "deep.lbd")], {"add_tags": ["not written yet"]})
    (a / labels.SIDECAR).unlink()
    lib.ix.notes.clear()
    lib.ix.scan()
    said = " ".join(lib.ix.notes)
    assert f"The label file of {a} is gone: labels taken back from 1 data file" in said
    assert lib.row("one.lbd")["tags"] == ["in A"]                      # back from the data file
    assert "couldn't" not in said                                      # (deep.lbd's is in A/sub's label file)
    (a / "sub" / labels.SIDECAR).unlink()
    lib.ix.notes.clear()
    lib.ix.scan()
    said = " ".join(lib.ix.notes)
    assert "the labels of 1 file couldn't be taken back" in said and "deep.lbd" in said


# ---- row 13: Discard all, and Rebuild the Library ------------------------------------------------

def test_discard_all_takes_every_missing_entry_out_of_the_label_files(two):
    lib, a, b = two
    ll.set_labels(lib.ix, [str(a / "sub" / "deep.lbd")], {"add_tags": ["deep"]})
    (a / "one.lbd").unlink()
    (a / "sub" / "deep.lbd").unlink()
    lib.ix.scan()
    assert len(lib.ix.missing) == 2
    dry = ll.discard_missing(lib.ix, dry=True)
    assert dry["discarded"] == 2 and sorted(f["folder"] for f in dry["folders"]) == [str(a), str(a / "sub")]
    assert len(lib.ix.missing) == 2                                   # (only counted)
    out = ll.discard_missing(lib.ix)
    assert out["discarded"] == 2 and lib.ix.missing == [] and lib.ix.facets()["missing"] == 0
    assert lib.row("three.lbd")["tags"] == ["in B"]                   # the others keep theirs


def test_discard_all_leaves_folders_that_cant_be_read_now(two, tmp_path):
    lib, a, b = two
    (a / "one.lbd").unlink()
    b.rename(tmp_path / "offline")
    lib.ix.scan()
    out = ll.discard_missing(lib.ix, dry=True)
    assert out["left"] == [str(b)]                                    # said in the question


def test_rebuild_reads_everything_again_and_the_labels_come_back(two):
    lib, a, b = two
    before = {r["name"]: (r["tags"], r["star"]) for r in lib.ix.list(limit=100)["rows"]}
    sidecar_a = sidecar(a)
    lib.ix.rebuild()
    lib.ix.scan()
    after = {r["name"]: (r["tags"], r["star"]) for r in lib.ix.list(limit=100)["rows"]}
    assert after == before and sidecar(a) == sidecar_a and lib.ix.missing == []


def test_the_http_calls(client, data_dir, tmp_path):
    lib = client.app.state.lbd.library
    lib.scan()
    assert client.get("/api/library/status").json()["unreachable"] == []
    assert client.post("/api/library/missing/discard-all", json={"dry": True}).json()["discarded"] == 0
    n = lib.facets()["total"]
    assert client.post("/api/library/rebuild").status_code == 200
    lib.scan()
    assert lib.facets()["total"] == n
    lib.stop()                       # (its watch holds the folder open on Windows: scanned by hand here)
    previews = client.app.state.lbd._previews
    if previews is not None:         # (so does a preview being drawn)
        previews.close()
    moved = tmp_path / "moved"
    data_dir.rename(moved)
    lib.scan()
    (away,) = client.get("/api/library/status").json()["unreachable"]
    assert away["folder"] == str(data_dir) and away["open"]
    r = client.post("/api/roots/move", json={"old": str(data_dir), "new": str(moved)})
    assert r.status_code == 200, r.text
    assert r.json()["roots"] == [str(moved.resolve())] and r.json()["moved"] == n
    lib.scan()
    assert lib.facets()["total"] == n and client.get("/api/library/status").json()["unreachable"] == []
    bad = client.post("/api/roots/move", json={"old": str(moved), "new": str(tmp_path)})
    assert bad.status_code == 409
