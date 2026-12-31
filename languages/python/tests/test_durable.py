"""Decision 6 (plan 24, A1; spec §7.1): nothing is renamed over a file before it is on the disk.

A power cut can't be simulated faithfully, so the test is a spy: every rename the Python module
makes (`os.replace`, `os.rename`) has a source that `lbd._durable.force` forced to the disk first,
and the folder is forced after it; every in-place edit forces the file after closing it."""

import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd import _durable
from lbd.plot.presets import PresetStore


@pytest.fixture()
def spy(monkeypatch):
    """Records what was forced and renamed, in order; a rename of a source not forced is noted."""
    log = {"forced": [], "folders": [], "renamed": [], "unforced": []}
    force, force_folder = _durable.force, _durable.force_folder

    def forced(path):
        log["forced"].append(Path(path if isinstance(path, (str, Path)) else path.name).resolve())        # (its path, or an open file)
        return force(path)

    def folder(path):
        log["folders"].append(Path(path).resolve())
        return force_folder(path)

    def renaming(real):
        def rename(src, dst, *a, **k):
            src_path = Path(src).resolve()
            if src_path not in log["forced"]:
                log["unforced"].append((src_path.name, Path(dst).name))
            real(src, dst, *a, **k)
            log["renamed"].append(Path(dst).resolve())
        return rename

    monkeypatch.setattr(_durable, "force", forced)
    monkeypatch.setattr(_durable, "force_folder", folder)
    monkeypatch.setattr(os, "replace", renaming(os.replace))
    monkeypatch.setattr(os, "rename", renaming(os.rename))
    return log


def sweep():
    d = lbd.Dataset("durable")
    d.add_axis("x", np.arange(4.0))
    d.add_value("y", np.arange(4.0) ** 2, axes="x")
    return d


def writer_made(path, mode="x"):
    w = lbd.Writer(path, mode=mode)
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    for k in range(3):
        w.write(x=k, y=float(k))
    w.title = "set after the start"
    return w.close()


def check(spy, *renamed):
    assert not spy["unforced"], f"renamed before forced to the disk: {spy['unforced']}"
    for p in renamed:
        p = Path(p).resolve()
        assert p in spy["renamed"], (p, spy["renamed"])
        assert p.parent in spy["folders"], f"the folder of {p.name} was not forced after the rename"


def test_save_forces_its_temporary_file_before_the_rename(tmp_path, spy):
    p = sweep().save(tmp_path / "a.lbd")
    sweep().save(p)                                  # over an existing file
    check(spy, p)


@pytest.mark.parametrize("mode", ["x", "w"])
def test_the_writers_finish_forces_the_file_before_the_rename(tmp_path, spy, mode):
    if mode == "w":
        sweep().save(tmp_path / "m.lbd")
    p = writer_made(tmp_path / "m.lbd", mode)
    check(spy, p)
    assert lbd.load(p).title == "set after the start"


def test_the_heartbeat_is_forced_before_it_replaces_the_last(tmp_path, spy):
    w = lbd.Writer(tmp_path / "m.lbd")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w._beat_now(force=True)
    w.close()
    check(spy, tmp_path / "m.lbd.live")


def test_recover_forces_what_it_saved(tmp_path, spy):
    w = lbd.Writer(tmp_path / "m.lbd")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w._abandon()
    check(spy, lbd.recover(w.writing_path))


def test_presets_and_tables_are_forced_before_their_rename(tmp_path, spy):
    store = PresetStore(tmp_path / "styles")
    store.save("thesis", {"rcparams": {"font.size": 9}})
    store.rename("thesis", "Thesis")                 # only the case: the same file renamed
    store.rename("Thesis", "paper")
    d = sweep()
    a = lp.table(d, "curve", "y", x="x").to_csv(tmp_path / "a.csv")
    b = lp.table(d, group="y").to_csv(tmp_path / "b.csv")
    check(spy, a, b, *(tmp_path / "styles").glob("*.json"))


@pytest.mark.parametrize("edit", ["set_labels", "remove_labels", "set_plot", "save_in_place"])
def test_an_in_place_edit_forces_the_file_after_it(tmp_path, spy, edit):
    p = writer_made(tmp_path / "m.lbd")
    spy["forced"].clear()
    if edit == "set_labels":
        lbd.set_labels(p, tags=["checked"])
    elif edit == "remove_labels":
        lbd.remove_labels(p, tags=["checked"])
    elif edit == "set_plot":
        lbd.set_plot(p, spec={"kind": "curve"})
    else:
        with lbd.open(p, mode="r+") as d:
            d.title = "changed"
            d.save()
    assert Path(p).resolve() in spy["forced"]


def test_force_and_force_folder_work_on_real_files(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"x" * 1000)
    _durable.force(p)
    with open(p, "r+b") as fh:
        _durable.force(fh.fileno())                  # an open handle
    _durable.force_folder(tmp_path)
    p.chmod(0o444)                                   # read-only: nothing to force, no error
    try:
        _durable.force(p)
    finally:
        p.chmod(0o644)


def test_replace_puts_the_file_in_place(tmp_path):
    tmp, p = tmp_path / "a.tmp", tmp_path / "a.txt"
    p.write_text("old", encoding="utf-8")
    tmp.write_text("new", encoding="utf-8")
    _durable.replace(tmp, p)
    assert p.read_text(encoding="utf-8") == "new" and not tmp.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to replace an open file")
def test_replace_says_who_holds_the_file(tmp_path):
    tmp, p = tmp_path / "a.tmp", tmp_path / "a.txt"
    p.write_text("old", encoding="utf-8")
    tmp.write_text("new", encoding="utf-8")
    with open(p, "rb"):
        t0 = time.monotonic()
        with pytest.raises(PermissionError, match=r"couldn't write a\.txt: it is open in .*; close it there and save again") as e:
            _durable.replace(tmp, p, wait=0.3)
    assert time.monotonic() - t0 >= 0.25 and isinstance(e.value, lbd.LBDError) and p.read_text(encoding="utf-8") == "old"


@pytest.mark.skipif(sys.platform != "win32", reason="the read-only attribute is Windows'")
def test_replace_says_a_read_only_file_is_read_only(tmp_path):
    tmp, p = tmp_path / "a.tmp", tmp_path / "a.txt"
    p.write_text("old", encoding="utf-8")
    tmp.write_text("new", encoding="utf-8")
    p.chmod(0o444)
    try:
        t0 = time.monotonic()
        with pytest.raises(lbd.LBDFileError, match=r"couldn't write a\.txt: it is read-only\. Nothing was replaced") as e:
            _durable.replace(tmp, p)
        assert time.monotonic() - t0 < 1 and not isinstance(e.value, PermissionError)
    finally:
        p.chmod(0o644)


@pytest.mark.skipif(sys.platform == "win32", reason="a file has its folder's permissions on Windows")
def test_a_file_replaced_keeps_its_permissions(tmp_path):
    d = lbd.Dataset(title="private")
    d.add_axis("x", [1.0])
    path = d.save(tmp_path / "private.lbd")
    os.chmod(path, 0o600)
    d.description = "changed"
    d.save(path)
    assert os.stat(path).st_mode & 0o777 == 0o600
