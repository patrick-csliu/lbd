"""lbd.Writer(path, mode=...) (plan 23, R-1, decision 16): "x" refuses a file that exists (the
default), "w" replaces it, never a measurement that runs."""

import json
import time

import numpy as np
import pytest

import lbd
from lbd import LBDError


def measure(path, values=(1.0, 2.0), **kw):
    with lbd.Writer(path, title="new", **kw) as w:
        w.add_axis("x", np.arange(float(len(values))))
        w.add_value("y", axes="x")
        for i, v in enumerate(values):
            w.write(x=i, y=v)
    return w


def old_file(path):
    d = lbd.Dataset("old")
    d.add_axis("x", [0.0])
    d.add_value("y", [9.0], axes="x")
    d.save(path)


def stopped(path):
    w = lbd.Writer(path, title="stopped")
    w.add_axis("x", [0.0, 1.0])
    w.add_value("y", axes="x")
    w.write(x=0, y=5.0)
    w._abandon()
    return w.writing_path


@pytest.mark.parametrize("which", ["lbd", "writing"])
def test_mode_x_refuses_a_file_that_exists_and_names_mode_w(tmp_path, which):
    p = tmp_path / "m.lbd"
    if which == "lbd":
        old_file(p)
    else:
        stopped(p)
    with pytest.raises(FileExistsError, match='exists.*use mode="w" to replace it'):
        lbd.Writer(p)
    with pytest.raises(FileExistsError, match='mode="w"'):
        lbd.Writer(p, mode="x")


def test_mode_w_replaces_a_finished_file_when_the_new_one_finishes(tmp_path):
    p = tmp_path / "m.lbd"
    old_file(p)
    w = lbd.Writer(p, mode="w")
    w.add_axis("x", [0.0, 1.0])
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w.flush()
    assert lbd.load(p).title == "old"                   # until the finish, the old file is there
    w.write(x=1, y=2.0)
    assert w.close() == p
    d = lbd.load(p)
    assert d.title == "" and d.values["y"].data.tolist() == [1.0, 2.0]
    assert not (tmp_path / "m (2).lbd").exists()


def test_mode_w_replaces_a_stopped_writing_and_its_heartbeat(tmp_path):
    p = tmp_path / "m.lbd"
    writing = stopped(p)
    beat = tmp_path / "m.lbd.live"
    assert writing.exists() and beat.exists()
    measure(p, mode="w")
    assert not writing.exists() and not beat.exists()
    assert lbd.load(p).values["y"].data.tolist() == [1.0, 2.0]


def test_mode_w_never_replaces_a_measurement_that_runs_here(tmp_path):
    p = tmp_path / "m.lbd"
    running = lbd.Writer(p)
    running.add_axis("x", [0.0])
    running.add_value("y", axes="x")
    running.write(x=0, y=1.0)
    try:
        with pytest.raises(LBDError, match='being measured now on this computer.*mode="w" never replaces'):
            lbd.Writer(p, mode="w")
    finally:
        running.close()


def test_mode_w_never_replaces_a_measurement_another_computer_may_run(tmp_path):
    p = tmp_path / "m.lbd"
    writing = stopped(p)
    beat = tmp_path / "m.lbd.live"
    data = json.loads(beat.read_text(encoding="utf-8"))
    beat.write_text(json.dumps({**data, "computer": "OTHER-PC-THAT-IS-NOT-THIS-ONE"}), encoding="utf-8")
    with pytest.raises(LBDError, match="may be measured now on OTHER-PC.*never replaced from here"):
        lbd.Writer(p, mode="w")
    assert writing.exists() and beat.exists()


def test_mode_w_never_judges_another_computers_heartbeat_by_its_time(tmp_path, monkeypatch):
    """Plan 24, decision 10: an hour of silence doesn't mean it stopped there (a sync tool may be
    late, clocks differ): still refused."""
    p = tmp_path / "m.lbd"
    stopped(p)
    beat = tmp_path / "m.lbd.live"
    beat.write_text(json.dumps({"lbd_live": 1, "computer": "OTHER-PC-THAT-IS-NOT-THIS-ONE", "values": {}}),
                    encoding="utf-8")
    monkeypatch.setattr(lbd.live, "_now", lambda: time.time() + 3600)
    with pytest.raises(LBDError, match="may be measured now on OTHER-PC.*by hand once you know it stopped"):
        measure(p, mode="w")


def test_an_unknown_mode_is_refused(tmp_path):
    with pytest.raises(LBDError, match="mode must be 'x'.*or 'w'"):
        lbd.Writer(tmp_path / "m.lbd", mode="a")
