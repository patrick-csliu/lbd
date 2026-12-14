"""Decision 5 (plan 24, A2; spec §7.1 "Repairing a finished file"): a finished file left with
HDF5's "open for writing" mark (a program stopped while it changed the file in place) is said in
words by every reader and repaired by `lbd.recover`: on a copy, checked, then put in its place.
Refused while a program still has it open, or when it changed meanwhile.

The kills are real processes: one killed while it holds `lbd.open(path, "r+")`, one ended inside
`set_labels` at the crash point `edit.changed` (lbd._crash)."""

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDFileError
from lbd import io as io_module
from lbd import writer as writer_module

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
import broken  # noqa: E402  (the shared broken-file helpers)

WORDS = "was being changed when its program stopped, so HDF5 still marks it as open for writing"


def writer_made(path):
    """A finished file made by the Writer (HDF5 1.10's format: its superblock can be marked)."""
    w = lbd.Writer(path, title="made by a Writer")
    w.add_axis("x", np.arange(4.0), unit="V")
    w.add_value("y", axes="x")
    w.labels.tags.update({"old"})
    w.meta = {"T": 12.5}
    for k in range(4):
        w.write(x=k, y=1.5 * k)
    return w.close()


HOLD = """
    import sys, time, lbd
    d = lbd.open(sys.argv[1], mode="r+")
    print("holding", flush=True)
    time.sleep(120)
"""

EDIT = """
    import sys, lbd
    d = lbd.open(sys.argv[1], mode="r+")
    d.labels.tags.add("new")
    d.save()
"""


def hold(path):
    p = subprocess.Popen([sys.executable, "-c", textwrap.dedent(HOLD), str(path)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "holding"
    return p


def until_released(path, timeout=10.0):
    """Windows closes a killed process's handles a moment after it ended."""
    end = time.monotonic() + timeout
    while lbd._durable.held_by(path, wait=0) is not None and time.monotonic() < end:
        time.sleep(0.05)


def check_same(path, before):
    d = lbd.load(path)
    assert d.id == before.id and d.title == before.title
    assert d.values["y"].data.tolist() == before.values["y"].data.tolist()
    assert d.axes["x"].unit == "V" and d.meta["T"] == 12.5
    assert "old" in d.labels.tags
    return d


def test_killed_while_holding_the_file_open_for_writing_then_repaired(tmp_path):
    path = writer_made(tmp_path / "m.lbd")
    before = lbd.load(path)
    child = hold(path)
    try:
        with pytest.raises(LBDFileError, match=r"m\.lbd is open in .*; close it there, then repair it"):
            lbd.recover(path)                     # refused while held
        assert not list(tmp_path.glob("*.tmp"))
    finally:
        child.kill()
        child.wait()
        child.stdout.close()
    until_released(path)
    with pytest.raises(LBDFileError) as e:
        lbd.load(path)
    assert WORDS in str(e.value) and "lbd.recover(" in str(e.value) and "Repair in LBD Viewer" in str(e.value)
    assert str(e.value).startswith("m.lbd was being changed")
    assert lbd.recover(path) == path
    assert not io_module.superblock_flags(path) and not list(tmp_path.glob("*.tmp"))
    check_same(path, before)


def test_ended_inside_set_labels_there_is_nothing_to_repair(tmp_path):
    """Plan 39: a label, a view … is written completely, or not at all."""
    path = writer_made(tmp_path / "m.lbd")
    old = path.read_bytes()
    for step in ("edit.opened", "edit.changed"):
        code = "import sys, lbd; lbd.set_labels(sys.argv[1], tags=['new'])"
        r = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, env={**os.environ, "LBD_CRASH_AT": step})
        assert r.returncode == 3, r.stderr
        until_released(path)
        assert path.read_bytes() == old and "new" not in lbd.load(path).labels.tags


def test_ended_inside_a_save_of_an_opened_file_then_repaired(tmp_path):
    path = writer_made(tmp_path / "m.lbd")
    before = lbd.load(path)
    r = subprocess.run([sys.executable, "-c", textwrap.dedent(EDIT), str(path)], capture_output=True, text=True,
                       env={**os.environ, "LBD_CRASH_AT": "edit.changed"})
    assert r.returncode == 3, r.stderr
    until_released(path)
    for read in (lbd.load, lbd.info, lbd.labels, lambda p: lbd.open(p)):
        with pytest.raises(LBDFileError, match=WORDS):
            read(path)
    with pytest.raises(LBDFileError, match=WORDS):
        lbd.set_labels(path, tags=["more"])        # an edit is refused too, naming the repair
    assert lbd.recover(path) == path
    d = check_same(path, before)
    assert "new" in d.labels.tags                   # the change had reached the file


def test_a_file_made_by_save_is_never_marked(tmp_path):
    """`save` writes HDF5's earliest format: its superblock has no mark, so a program killed
    while it had the file open for writing leaves it readable."""
    d = lbd.Dataset("saved")
    d.add_axis("x", np.arange(4.0))
    d.add_value("y", np.arange(4.0), axes="x")
    path = d.save(tmp_path / "s.lbd")
    assert io_module.superblock_flags(path) is None
    child = hold(path)
    child.kill()
    child.wait()
    child.stdout.close()
    until_released(path)
    assert lbd.load(path).values["y"].data.tolist() == [0.0, 1.0, 2.0, 3.0]
    with pytest.raises(LBDError, match=r"s\.lbd has no HDF5 .open for writing. mark.*nothing to repair"):
        lbd.recover(path)


def test_a_finished_file_without_the_mark_has_nothing_to_repair(tmp_path):
    path = writer_made(tmp_path / "m.lbd")
    raw = path.read_bytes()
    with pytest.raises(LBDError, match="nothing to repair"):
        lbd.recover(path)
    assert path.read_bytes() == raw


def test_a_file_changed_during_the_repair_is_not_replaced(tmp_path, monkeypatch):
    path = writer_made(tmp_path / "m.lbd")
    broken.set_superblock_flags(path, 0x01)
    clear = writer_module.clear_superblock_flags

    def meanwhile(p):
        clear(p)
        with open(path, "ab") as fh:                # another program changes the file meanwhile
            fh.write(b"\0" * 16)

    monkeypatch.setattr(writer_module, "clear_superblock_flags", meanwhile)
    raw_before = path.read_bytes()
    with pytest.raises(LBDFileError, match=r"m\.lbd changed while it was repaired; nothing was replaced\. Try again\."):
        lbd.recover(path)
    assert path.read_bytes() == raw_before + b"\0" * 16 and not list(tmp_path.glob("*.tmp"))


def test_a_copy_that_doesnt_read_after_the_repair_is_refused_and_the_file_kept(tmp_path):
    path = writer_made(tmp_path / "m.lbd")
    broken.set_superblock_flags(path, 0x01)
    path.write_bytes(path.read_bytes()[:-300])      # cut off as well: no repair makes it read
    raw = path.read_bytes()
    with pytest.raises(LBDError, match=r"can't be read back even without the mark.*kept as it is"):
        lbd.recover(path)
    assert path.read_bytes() == raw and not list(tmp_path.glob("*.tmp"))


def test_recover_keep_repairs_a_copy_beside_it(tmp_path):
    path = writer_made(tmp_path / "m.lbd")
    before = lbd.load(path)
    broken.set_superblock_flags(path, 0x01)
    raw = path.read_bytes()
    got = lbd.recover(path, keep=True)
    assert got.name == "m (repaired).lbd" and path.read_bytes() == raw
    check_same(got, before)


def test_a_finished_file_name_with_a_stopped_writing_file_beside_it_recovers_that(tmp_path):
    """`recover("m.lbd")` meant its `.writing` file before plan 24; a finished m.lbd without
    the mark beside a stopped m.lbd.writing keeps meaning that."""
    writer_made(tmp_path / "m.lbd")
    w = lbd.Writer(tmp_path / "m.lbd", mode="w")
    w.add_axis("x", np.arange(2.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=7.0)
    w._abandon()
    got = lbd.recover(tmp_path / "m.lbd")
    assert got.name == "m (2).lbd" and lbd.load(got).values["y"].data[0] == 7.0


def test_the_shared_helper_makes_a_marked_finished_file(tmp_path):
    """tests/crosslang/broken.py's case for every language: the words a reader must say."""
    p = broken.marked_finished(tmp_path / "marked.lbd")
    with pytest.raises(LBDFileError) as e:
        lbd.load(p)
    assert broken.judge(p.name, broken.MARKED_FINISHED, str(e.value), []) is None
    lbd.recover(p)
    d = lbd.load(p)
    for name, data in broken.MARKED_FINISHED["repair_values"].items():
        assert d.values[name].data.tolist() == data
