"""Decision 13 (plan 24, A6): `save`, the Writer and `recover` say why a file couldn't be written,
with the words of tests/crosslang/README.md ("File safety"): the disk is full (free; needed), the
file or its folder is read-only, it is open in a program. Each is an `LBDFileError`, so both
`except OSError` and `except LBDError` catch it. A full disk and a read-only folder are made with
monkeypatches; a read-only file is real."""

import errno
import shutil
import sys
from collections import namedtuple

import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDFileError, _durable
from lbd import io as io_module

Usage = namedtuple("Usage", "total used free")


def sweep(n=1000):
    d = lbd.Dataset("sweep")
    d.add_axis("x", np.arange(float(n)))
    d.add_value("y", np.arange(float(n)), axes="x")
    return d


@pytest.fixture()
def full_disk(monkeypatch):
    """The disk has 200 kB free, and writing the file fails as a full disk does."""
    monkeypatch.setattr(_durable.shutil, "disk_usage", lambda p: Usage(10**9, 10**9 - 200_000, 200_000))

    def no_room(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    return no_room


def caught_both_ways(e):
    assert isinstance(e, OSError) and isinstance(e, LBDError) and isinstance(e, LBDFileError)


def test_save_on_a_full_disk(tmp_path, monkeypatch, full_disk):
    p = sweep().save(tmp_path / "s.lbd")
    raw = p.read_bytes()
    monkeypatch.setattr(io_module.Dataset, "_write", full_disk)
    with pytest.raises(LBDFileError) as e:
        sweep(2000).save(p)
    assert str(e.value) == "couldn't write s.lbd: the disk is full (200 kB free; 1.0 MB needed). Nothing was replaced."
    caught_both_ways(e.value)
    assert e.value.errno == errno.ENOSPC and p.read_bytes() == raw and not list(tmp_path.glob("*.tmp-*"))


def test_a_read_only_file_is_refused_before_anything_is_written(tmp_path, monkeypatch):
    p = sweep().save(tmp_path / "s.lbd")
    p.chmod(0o444)
    written = []
    monkeypatch.setattr(io_module.Dataset, "_write", lambda *a, **k: written.append(1))
    try:
        with pytest.raises(LBDFileError) as e:
            sweep().save(p)
        assert str(e.value) == "couldn't write s.lbd: it is read-only. Nothing was replaced."
        caught_both_ways(e.value)
        assert not written and not isinstance(e.value, PermissionError)
    finally:
        p.chmod(0o644)


def test_a_read_only_folder(tmp_path, monkeypatch):
    def refused(*a, **k):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(io_module.Dataset, "_write", refused)
    monkeypatch.setattr(_durable, "folder_writable", lambda folder: False)
    with pytest.raises(LBDFileError) as e:
        sweep().save(tmp_path / "s.lbd")
    assert str(e.value) == f"couldn't write s.lbd: the folder {tmp_path} is read-only. Nothing was replaced."


def test_a_missing_folder_is_named_not_a_temporary_file(tmp_path):
    folder = tmp_path / "cooldown7" / "2026-10-10"
    with pytest.raises(LBDFileError) as e:
        sweep().save(folder / "power sweep 000.lbd")
    assert str(e.value) == (f"couldn't write power sweep 000.lbd: the folder {folder} doesn't exist; make it "
                            "first, or save elsewhere.")
    caught_both_ways(e.value)
    assert isinstance(e.value, FileNotFoundError) and e.value.errno == errno.ENOENT
    with pytest.raises(LBDFileError) as e:                 # the Writer: before the measurement
        lbd.Writer(folder / "w.lbd")
    assert str(e.value) == f"couldn't write w.lbd: the folder {folder} doesn't exist; make it first, or save elsewhere."
    assert not (tmp_path / "cooldown7").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to replace an open file")
def test_a_held_file(tmp_path, monkeypatch):
    p = sweep().save(tmp_path / "s.lbd")
    monkeypatch.setattr(io_module, "REPLACE_WAIT", 0.2)
    with open(p, "rb"):
        with pytest.raises(LBDFileError, match=r"^couldn't write s\.lbd: it is open in .*; close it there and save again\.$") as e:
            sweep().save(p)
    caught_both_ways(e.value)


def test_a_writer_that_cant_start_on_a_full_disk(tmp_path, monkeypatch, full_disk):
    real = lbd.writer.h5py.File

    def create(name, *a, **k):
        return full_disk() if str(name).endswith(".writing") else real(name, *a, **k)

    monkeypatch.setattr(lbd.writer.h5py, "File", create)
    w = lbd.Writer(tmp_path / "m.lbd")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    with pytest.raises(LBDFileError, match=r"^couldn't write m\.lbd\.writing: the disk is full \(200 kB free;") as e:
        w.write(x=0, y=1.0)
    caught_both_ways(e.value)


def test_a_writer_whose_write_fails_on_a_full_disk(tmp_path, monkeypatch, full_disk):
    w = lbd.Writer(tmp_path / "m.lbd", flush_every=1000)
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    monkeypatch.setattr(w, "_apply", full_disk)
    w.write(x=1, y=2.0)
    with pytest.raises(LBDFileError) as e:
        w.flush()
    text = str(e.value)
    assert text.startswith("couldn't write m.lbd.writing: the disk is full (200 kB free; 1.0 MB needed).")
    assert "What was written before is in" in text and "lbd.recover" in text
    caught_both_ways(e.value)
    w._abandon()


def test_mode_w_over_a_read_only_file_is_refused_at_once(tmp_path):
    p = sweep().save(tmp_path / "m.lbd")
    p.chmod(0o444)
    try:
        with pytest.raises(LBDFileError, match=r"^couldn't write m\.lbd: it is read-only\. Nothing was replaced\.$"):
            lbd.Writer(p, mode="w")
        assert not (tmp_path / "m.lbd.writing").exists()
    finally:
        p.chmod(0o644)


def stopped(path):
    w = lbd.Writer(path)
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w._abandon()
    return w.writing_path


def test_recover_checks_the_room_for_a_whole_copy_first(tmp_path, monkeypatch):
    p = stopped(tmp_path / "m.lbd")
    raw = p.read_bytes()
    monkeypatch.setattr(_durable.shutil, "disk_usage", lambda f: Usage(10**9, 10**9 - 1000, 1000))
    with pytest.raises(LBDFileError) as e:
        lbd.recover(p)
    assert str(e.value) == (f"recovering m.lbd.writing needs room for a whole copy "
                            f"({_durable.bytes_text(len(raw))}); the disk has 1.0 kB free.")
    caught_both_ways(e.value)
    assert p.read_bytes() == raw and not (tmp_path / "m.lbd").exists()


def test_a_repair_checks_the_room_too(tmp_path, monkeypatch):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
    import broken

    p = broken.marked_finished(tmp_path / "m.lbd")
    monkeypatch.setattr(_durable.shutil, "disk_usage", lambda f: Usage(10**9, 10**9 - 1000, 1000))
    with pytest.raises(LBDFileError, match=r"^recovering m\.lbd needs room for a whole copy"):
        lbd.recover(p)
    assert not list(tmp_path.glob("*.tmp-*"))


@pytest.mark.parametrize("n, text", [(0, "0 bytes"), (999, "999 bytes"), (1000, "1.0 kB"), (200_000, "200 kB"),
                                     (1_048_576, "1.0 MB"), (5.5e9, "5.5 GB"), (12e12, "12 TB")])
def test_bytes_text(n, text):
    assert _durable.bytes_text(n) == text


def test_the_disk_is_asked_where_the_file_goes(tmp_path):
    assert _durable.cant_write(tmp_path / "new.lbd", 0, OSError("x")) is None    # room, writable: not the reason
    assert shutil.disk_usage(tmp_path).free > 0
