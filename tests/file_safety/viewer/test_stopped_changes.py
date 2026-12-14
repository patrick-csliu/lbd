"""LBD Viewer and a change that a stopped program left half made (plan 39 step 1): put right when the viewer starts, and
said once; every edit of the viewer goes through the same safe change (lbd._safe_edit)."""

import errno
import os
import subprocess
import sys

import h5py
import lbd
import numpy as np
import pytest
from lbd import _crash, _safe_edit

from lbd_viewer import files, versions
from lbd_viewer.config import Config
from lbd_viewer.server import AppState, create_app


@pytest.fixture
def a_file(tmp_path):
    d = lbd.Dataset(title="one")
    d.add_axis("x", np.arange(50.0))
    d.add_value("y", np.arange(50.0), axes="x")
    return d.save(tmp_path / "a.lbd")


def stop_while_changing(p, at="edit.part"):
    code = f"import lbd; lbd.set_labels({str(p)!r}, comment='c' * 9000)"
    assert subprocess.run([sys.executable, "-c", code], env={**os.environ, "LBD_CRASH_AT": at}).returncode == _crash.EXIT_CODE


def test_the_viewers_start_puts_a_half_changed_file_right_and_says_so_once(a_file, tmp_path):
    from fastapi.testclient import TestClient

    old = a_file.read_bytes()
    stop_while_changing(a_file, "edit.longer")
    assert a_file.read_bytes() != old
    state = AppState(Config(tmp_path / "config"), token="t")
    state.undo_stopped_changes()
    assert a_file.read_bytes() == old
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    said = [w for w in client.get("/api/state").json()["warnings"] if "a.lbd" in w]
    assert len(said) == 1 and "the change was undone. The file is as it was before" in said[0]
    assert not [w for w in client.get("/api/state").json()["warnings"] if "a.lbd" in w]
    state.close()


def test_an_edit_on_a_full_disk_is_refused_and_the_file_is_the_old_one(a_file, monkeypatch):
    old, version = a_file.read_bytes(), versions.content(a_file)
    write, count = _safe_edit._write_at, [0]

    def full(f, at, data):
        count[0] += 1
        if count[0] == 2:                                                # after the note: the file itself
            raise OSError(errno.ENOSPC, "No space left on device")
        write(f, at, data)
    monkeypatch.setattr(_safe_edit, "_write_at", full)
    with pytest.raises(files.DataEditError, match="the disk is full.* Nothing was replaced"):
        files.edit_data_file(a_file, lambda f: f.attrs.__setitem__("title", "t" * 9000))
    assert a_file.read_bytes() == old
    monkeypatch.setattr(_safe_edit, "_write_at", write)
    files.edit_data_file(a_file, lambda f: f.attrs.__setitem__("title", "new"), expect=version if a_file.stat().st_mtime_ns else None)
    assert lbd.info(a_file).title == "new"


def test_a_change_too_large_for_memory_is_made_on_a_copy(a_file, monkeypatch):
    monkeypatch.setattr(_safe_edit, "MOST", 10_000)
    monkeypatch.setattr(_safe_edit.edit, "__kwdefaults__", {**_safe_edit.edit.__kwdefaults__, "most": 10_000})
    files.edit_data_file(a_file, lambda f: f.require_group("plugins/p").create_dataset("big", data=np.arange(9000.0)))
    with h5py.File(a_file) as f:
        assert f["plugins/p/big"][8999] == 8999
    assert np.array_equal(lbd.load(a_file).values["y"].data, np.arange(50.0))


def test_a_file_changed_between_the_question_and_the_change_is_refused(a_file, monkeypatch):
    """Looked at again once the file is ours alone: a script's change made just before isn't written over."""
    shown = versions.content(a_file)
    undo_for = _safe_edit.undo_for
    calls = [0]

    def meanwhile(path):
        calls[0] += 1
        if calls[0] == 2:                                                # after the first look, before the file is locked
            monkeypatch.setattr(_safe_edit, "undo_for", undo_for)
            lbd.set_labels(a_file, tags=["theirs"])
        return undo_for(path)
    monkeypatch.setattr(_safe_edit, "undo_for", meanwhile)
    with pytest.raises(files.DataEditError, match="changed since it was shown"):
        files.edit_data_file(a_file, lambda f: f.attrs.__setitem__("title", "mine"), expect=shown)
    assert lbd.load(a_file).labels.tags == {"theirs"} and lbd.info(a_file).title == "one"
