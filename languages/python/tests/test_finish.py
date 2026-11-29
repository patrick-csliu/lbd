"""Decision 4 (plan 24, A3; spec §7): the Writer's finish.

- Everything given before the first `write` is in the file from the start, the saved view too;
  when nothing was set or changed after it, the finish doesn't open the file outside SWMR at all
  (the complete masks stay, read as no mask, spec §1.7): no moment where a kill can damage it.
- Something set after the start is rewritten in place at the finish (as before), or, with
  `finish_on_copy=True`, on a copy `name.lbd.finishing` that is checked, forced to the disk and
  renamed: a kill at any moment leaves a readable file."""

import os
import shutil
import subprocess
import sys
import textwrap
import time
from collections import namedtuple

import h5py
import numpy as np
import pytest

import lbd
from lbd import LBDFileError, _durable
from lbd import writer as writer_module


@pytest.fixture()
def opened(monkeypatch):
    """Every h5py.File the Writer module opens: (file name, mode)."""
    seen = []
    real = writer_module.h5py.File

    def spy(name, mode="r", *a, **k):
        if not str(name).startswith("lbd-meta-check-"):     # the metadata's check, in memory only
            seen.append((os.path.basename(str(name)), mode))
        return real(name, mode, *a, **k)

    monkeypatch.setattr(writer_module.h5py, "File", spy)
    return seen


def build(path, **kw):
    w = lbd.Writer(path, title="given at the start", description="all of it", **kw)
    w.meta = {"T": 12.5, "fridge": {"stage": "MXC"}}
    w.plot = {"kind": "curve", "values": ["y"]}
    w.style = {"lbd_style": 4, "rcparams": {"font.size": 9}}
    w.style_name = "thesis"
    w.labels.tags.update({"calibration"})
    w.add_axis("x", np.arange(4.0))
    w.add_value("y", axes="x")
    w.add_value("n", axes="x", dtype="int32")
    return w


def measure(w):
    for k in range(4):
        w.write(x=k, y=1.5 * k, n=k)


def check_complete(path):
    d = lbd.load(path)
    assert (d.title, d.description) == ("given at the start", "all of it")
    assert d.meta["T"] == 12.5 and d.meta["fridge"]["stage"] == "MXC"
    assert d.plot["kind"] == "curve" and d.style == {"lbd_style": 4, "rcparams": {"font.size": 9}} and d.style_name == "thesis"
    assert "calibration" in d.labels.tags
    assert d.values["y"].data.tolist() == [0.0, 1.5, 3.0, 4.5]
    assert d.values["n"].data.tolist() == [0, 1, 2, 3] and d.values["n"].measured is None
    return d


def test_the_saved_view_is_in_the_file_from_the_start(tmp_path):
    w = build(tmp_path / "m.lbd")
    w.write(x=0, y=0.0, n=0)
    w.flush()
    with pytest.warns(lbd.LBDWarning, match="still being written"):
        d = lbd.load(w.writing_path)
    assert d.plot["kind"] == "curve" and d.style_name == "thesis" and d.style == {"lbd_style": 4, "rcparams": {"font.size": 9}}
    w.close(stopped=True)


def test_nothing_set_after_the_start_finishes_without_opening_the_file_outside_swmr(tmp_path, opened):
    w = build(tmp_path / "m.lbd")
    measure(w)
    opened.clear()
    p = w.close()
    assert [m for _, m in opened if m != "r"] == [], opened       # only read, never "r+"
    check_complete(p)
    with h5py.File(p, "r") as f:                   # the complete mask stays (spec §1.7)
        assert np.all(f["measured"]["n"][()])


def test_a_mask_not_complete_is_still_said(tmp_path, opened):
    w = build(tmp_path / "m.lbd")
    w.write(x=0, y=0.0, n=0)
    with pytest.warns(lbd.LBDWarning, match="n not measured everywhere"):
        p = w.close()
    assert lbd.load(p).values["n"].measured.tolist() == [True, False, False, False]


def test_something_set_after_the_start_is_rewritten_in_place(tmp_path, opened):
    w = build(tmp_path / "m.lbd")
    measure(w)
    w.meta["T_end"] = 13.0
    opened.clear()
    p = w.close()
    assert ("m.lbd.writing", "r+") in opened and not any(n.endswith(".finishing") for n, _ in opened)
    assert lbd.load(p).meta["T_end"] == 13.0
    check_complete(p)


@pytest.mark.parametrize("late", ["title", "meta", "plot", "labels", "style"])
def test_with_finish_on_copy_a_change_is_finished_on_a_copy(tmp_path, opened, late):
    w = build(tmp_path / "m.lbd", finish_on_copy=True)
    measure(w)
    if late == "title":
        w.description = "all of it"                 # the same text again: no change
        w.title = "given at the start"
        w.meta["late"] = 1                          # … so one more, to have one
    elif late == "meta":
        w.meta["late"] = 1
    elif late == "plot":
        w.plot = {"kind": "curve", "values": ["y"], "x": "x"}
    elif late == "labels":
        w.labels.tags.add("late")
    else:
        w.style = {"lbd_style": 4, "rcparams": {"font.size": 12}}
    opened.clear()
    p = w.close()
    assert ("m.lbd.finishing", "r+") in opened and ("m.lbd.writing", "r+") not in opened
    assert p == tmp_path / "m.lbd" and sorted(x.name for x in tmp_path.iterdir()) == ["m.lbd"]
    d = lbd.load(p)
    assert d.values["y"].data.tolist() == [0.0, 1.5, 3.0, 4.5] and d.values["n"].measured is None
    if late == "labels":
        assert "late" in d.labels.tags
    elif late == "style":
        assert d.style == {"lbd_style": 4, "rcparams": {"font.size": 12}}
    elif late == "plot":
        assert d.plot["x"] == "x"
    else:
        assert d.meta["late"] == 1


def test_with_finish_on_copy_and_nothing_changed_no_copy_is_made(tmp_path, opened):
    w = build(tmp_path / "m.lbd", finish_on_copy=True)
    measure(w)
    opened.clear()
    check_complete(w.close())
    assert not any(n.endswith(".finishing") for n, _ in opened) and [m for _, m in opened if m != "r"] == []


Usage = namedtuple("Usage", "total used free")


def test_finish_on_copy_without_room_is_refused_with_the_numbers(tmp_path, monkeypatch):
    w = build(tmp_path / "m.lbd", finish_on_copy=True)
    measure(w)
    w.meta["late"] = 1
    monkeypatch.setattr(_durable.shutil, "disk_usage", lambda f: Usage(10**9, 10**9 - 2000, 2000))
    with pytest.raises(LBDFileError) as e:
        w.close()
    need = _durable.bytes_text(w.writing_path.stat().st_size)
    assert str(e.value).startswith(f"m.lbd couldn't be finished on a copy: it needs {need}, the disk has 2.0 kB "
                                   "free. Free some room, or finish without finish_on_copy.")
    assert w.writing_path.exists() and not (tmp_path / "m.lbd.finishing").exists() and not (tmp_path / "m.lbd").exists()
    monkeypatch.undo()
    assert lbd.load(lbd.recover(w.writing_path)).values["y"].data.tolist() == [0.0, 1.5, 3.0, 4.5]


def test_the_option_is_checked(tmp_path):
    with pytest.raises(TypeError, match="finish_on_copy must be True or False"):
        lbd.Writer(tmp_path / "m.lbd", finish_on_copy="yes")


KILLED = """
    import sys, numpy as np, lbd
    path, on_copy = sys.argv[1], sys.argv[2] == "1"
    w = lbd.Writer(path, title="killed", finish_on_copy=on_copy)
    w.add_axis("x", np.arange(4.0))
    w.add_value("y", axes="x")
    w.add_value("n", axes="x", dtype="int32")
    for k in range(4):
        w.write(x=k, y=1.5 * k, n=k)
    w.meta = {f"k{i}": float(i) for i in range(50)}       # after the start: rewritten at the finish
    w.close()
"""


def readable_after(tmp_path):
    """The measurement after a kill: the finished file, or the `.writing` file recovered. Every
    point measured is there."""
    done, writing = tmp_path / "m.lbd", tmp_path / "m.lbd.writing"
    end = time.monotonic() + 10
    while writing.exists() and lbd.writing_status(writing) == "measuring" and time.monotonic() < end:
        time.sleep(0.05)                           # Windows releases a killed process's lock a moment later
    if not done.exists():
        done = lbd.recover(writing)
    d = lbd.load(done)
    assert d.values["y"].data.tolist() == [0.0, 1.5, 3.0, 4.5]
    return d


@pytest.mark.parametrize("step", ["writer.finish.copied", "writer.finish.reopened", "writer.finish.rewritten",
                                  "writer.finish.renamed"])
def test_with_finish_on_copy_a_kill_at_every_step_of_the_finish_leaves_a_readable_file(tmp_path, step):
    r = subprocess.run([sys.executable, "-c", textwrap.dedent(KILLED), str(tmp_path / "m.lbd"), "1"],
                       capture_output=True, text=True, env={**os.environ, "LBD_CRASH_AT": step})
    assert r.returncode == 3, r.stderr
    d = readable_after(tmp_path)
    if step == "writer.finish.renamed":
        assert d.meta["k49"] == 49.0                # the finished file, with what was set at the end


def test_close_time_with_and_without_the_copy(tmp_path):
    """Measured here for the record (A3); the benchmark for 0.5 GiB runs through the slot."""
    times = {}
    for on_copy in (False, True):
        w = lbd.Writer(tmp_path / f"m{int(on_copy)}.lbd", finish_on_copy=on_copy)
        w.add_axis("x", np.arange(64.0))
        w.add_axis("f", np.arange(16384.0))
        w.add_value("y", axes=["x", "f"])
        for k in range(64):
            w.write(x=k, y=np.full(16384, float(k)))
        w.meta["late"] = 1
        t0 = time.perf_counter()
        w.close()
        times[on_copy] = time.perf_counter() - t0
    assert all(t < 30 for t in times.values()), times
    shutil.rmtree(tmp_path, ignore_errors=True)
