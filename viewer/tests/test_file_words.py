"""The viewer's file messages say the real reason (plan 24 decision 13): read-only as read-only,
a full disk as a full disk, an LBD file error with its own words. The words are the table "File
safety: the same words in every language" in tests/crosslang/README.md."""

import errno
import os
import pathlib
import stat

import lbd
import numpy as np
import pytest

from lbd_viewer import files, labels
from lbd_viewer.files import DataEditError, edit_data_file


def a_file(folder, name="a.lbd"):
    d = lbd.Dataset("words")
    d.add_axis("x", np.arange(10.0))
    d.add_value("y", np.arange(10.0), axes="x")
    return d.save(folder / name)


@pytest.fixture()
def read_only(tmp_path):
    p = a_file(tmp_path)
    os.chmod(p, stat.S_IREAD)                    # Windows: the read-only attribute
    yield p
    os.chmod(p, stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize("method", files.EDIT_METHODS)
def test_a_read_only_file_is_said_to_be_read_only(read_only, method):
    with pytest.raises(DataEditError) as e:
        edit_data_file(read_only, lambda f: f.attrs.__setitem__("title", "x"), method)
    assert f"couldn't write {read_only.name}: it is read-only. Nothing was replaced." in str(e.value)
    assert "another program" not in str(e.value)
    assert lbd.info(read_only).title == "words"
    assert [q.name for q in read_only.parent.iterdir()] == ["a.lbd"]


def test_a_read_only_folder_is_said_to_be_read_only(tmp_path, monkeypatch):
    p = a_file(tmp_path)
    monkeypatch.setattr(files, "_folder_read_only", lambda folder: folder == p.parent)

    def refused(*a, **k):
        raise PermissionError(errno.EACCES, "Permission denied")
    monkeypatch.setattr(pathlib.Path, "rename", refused)
    monkeypatch.setattr(files, "IN_USE_WAIT", 0.0)
    with pytest.raises(files.FileActionError) as e:
        files.rename(p, "b.lbd")
    assert f"the folder {p.parent} is read-only" in str(e.value) and "another program" not in str(e.value)
    monkeypatch.setattr(files.send2trash, "send2trash", refused)
    with pytest.raises(OSError) as e:
        files.trash(p)
    assert f"the folder {p.parent} is read-only" in str(e.value) and "another program" not in str(e.value)


def test_a_file_held_by_another_program_is_still_said_so(tmp_path, monkeypatch):
    p = a_file(tmp_path)

    def held(*a, **k):
        raise PermissionError(errno.EACCES, "The process cannot access the file", None, 32)
    monkeypatch.setattr(pathlib.Path, "rename", held)
    monkeypatch.setattr(files, "IN_USE_WAIT", 0.0)
    with pytest.raises(files.FileActionError, match="open in another program"):
        files.rename(p, "b.lbd")


def test_a_full_disk_when_writing_the_label_file_is_a_labels_error_with_the_reason(tmp_path, monkeypatch):
    def add(star):
        def change(doc):
            e = labels.find(doc, None, "a.lbd")
            if e is None:
                e = labels.new_entry(None, "a.lbd", "2026-10-29T10:00:00+08:00")
                doc["files"].append(e)
            labels.apply(e, {"star": star})
        return labels.update(tmp_path, change)
    add(True)
    before = (tmp_path / labels.SIDECAR).read_bytes()
    real = pathlib.Path.write_text

    def full(self, *a, **k):
        if self.name.endswith(".tmp"):
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "write_text", full)
    with pytest.raises(labels.LabelsError) as e:
        add(False)
    assert f"couldn't write {labels.SIDECAR}: the disk is full (" in str(e.value)
    assert "needed). Nothing was replaced." in str(e.value)
    assert (tmp_path / labels.SIDECAR).read_bytes() == before
    assert sorted(q.name for q in tmp_path.iterdir()) == [labels.SIDECAR]


class LBDFirst(lbd.LBDError, OSError):
    """An LBD file error (lbd.LBDFileError is both an OSError and an LBDError), either base first."""


class OSFirst(OSError, lbd.LBDError):
    pass


@pytest.mark.parametrize("kind", [LBDFirst, OSFirst])
def test_an_lbd_file_error_is_shown_with_its_own_words(client, data_dir, monkeypatch, kind):
    from lbd_viewer import server

    words = "couldn't write curve.lbd: the disk is full (1 MB free; 3 MB needed). Nothing was replaced."
    monkeypatch.setattr(server.lbd, "info", lambda *a, **k: (_ for _ in ()).throw(kind(words)))
    r = client.get("/api/file", params={"path": str(data_dir / "curve.lbd")})
    assert r.status_code >= 400 and r.json()["detail"] == words
