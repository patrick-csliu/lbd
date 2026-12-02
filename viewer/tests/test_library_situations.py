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
