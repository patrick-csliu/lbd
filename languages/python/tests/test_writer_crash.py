"""A measurement stopped at any moment (plan 23: F-100, F-113, F-114, F-311): what is left is
recovered whole, or `recover` says why not. The kills are real processes (`os._exit` /
`TerminateProcess`), which never close the HDF5 file."""

import json
import os
import random
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDWarning
from lbd import io as io_module
from lbd import writer as writer_module

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
import broken  # noqa: E402  (the shared broken-file cases)


def stopped_writing(path, n=4, written=4, grows=False, meta=5):
    """A `.writing` file whose Writer stopped (as a crash leaves it): `written` of `n` rows."""
    w = lbd.Writer(path, title="stopped")
    w.meta = {f"k{i}": float(i) for i in range(meta)}
    if grows:
        w.add_axis("t", grows=True, unit="s")
        w.add_value("y", axes="t")
    else:
        w.add_axis("power", np.arange(float(n)), unit="dBm")
        w.add_value("y", axes="power")
        w.add_value("n", axes="power", dtype="int32")
    w.start()
    for k in range(written):
        w.write(**({"t": float(k), "y": 1.5 * k} if grows else {"power": k, "y": 1.5 * k, "n": k}))
    w._abandon()
    return w.writing_path


def recover_after_the_kill(path, **kw):
    """Recover once the killed writer's guard lock is gone (Windows releases it a moment after
    the process ended)."""
    end = time.monotonic() + 10
    while lbd.writing_status(path) == "measuring" and time.monotonic() < end:
        time.sleep(0.05)
    return lbd.recover(path, **kw)


# ---- F-311: a crash soon after the last writes ------------------------------------------------

CHILD_ROWS = """
    import sys, time, numpy as np, lbd
    path, n, gap = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
    w = lbd.Writer(path, title="f311")
    w.add_axis("power", np.arange(n, dtype=float))
    w.add_axis("freq", np.linspace(0, 1, 201))
    w.add_value("S21", axes=["power", "freq"], dtype="complex128")
    for k in range(n):
        w.write(power=k, S21=np.full(201, k + 1j))
        print("W", k, time.monotonic(), flush=True)
        time.sleep(gap)
    time.sleep(60)
"""


@pytest.mark.parametrize("seed", range(6))
def test_a_kill_soon_after_the_last_writes_loses_at_most_the_last_flush(tmp_path, seed):
    """F-311 (not reproduced: 24 tries in plan 23, kept as this probe): killed 0 … 0.5 s after a
    write, every row written more than `flush_every` before the kill is in the recovered file,
    and every row there is right."""
    r = random.Random(seed)
    n, target, delay = 8, r.randint(2, 7), r.uniform(0.0, 0.5)
    path = tmp_path / "m.lbd"
    p = subprocess.Popen([sys.executable, "-c", textwrap.dedent(CHILD_ROWS), str(path), str(n), "0.2"],
                         stdout=subprocess.PIPE, text=True)
    written = {}
    for line in p.stdout:
        _, k, t = line.split()
        written[int(k)] = float(t)
        if int(k) == target:
            time.sleep(delay)
            p.kill()
            break
    p.wait()
    killed = time.monotonic()
    data = lbd.load(recover_after_the_kill(path.with_name("m.lbd.writing"))).values["S21"].data
    flushed = [k for k, t in written.items() if killed - t > 0.5 + 0.15]       # flush_every + a margin
    assert all(not np.isnan(data[k]).any() for k in flushed), (flushed, data[:, 0])
    for k in range(n):
        assert np.isnan(data[k]).all() or np.allclose(data[k], k + 1j)


# ---- F-100: stopped while finishing -----------------------------------------------------------


def test_a_file_stopped_while_finished_is_refused_with_what_happened(tmp_path):
    p = broken.stuck_writing(tmp_path / "m.lbd.writing")
    with pytest.warns(LBDWarning, match="still being written"):
        with pytest.raises(LBDError) as e:
            lbd.load(p)
    assert "being finished when its program stopped" in str(e.value) and "lbd.recover" in str(e.value)
    assert isinstance(e.value, OSError)                  # also an OSError, as before
    with pytest.warns(LBDWarning, match="still being written"):
        with pytest.raises(LBDError, match="being finished"):
            lbd.open(p)


def test_recover_repairs_a_file_stopped_while_finished(tmp_path):
    p = broken.stuck_writing(tmp_path / "m.lbd.writing")
    got = lbd.recover(p)
    d = lbd.load(got)
    for name, data in broken.STUCK_WRITING["recover_values"].items():
        assert d.values[name].data.tolist() == data
    assert d.meta["T"] == 12 and not p.exists()


def test_recover_keep_repairs_a_copy_and_leaves_the_file_as_it_is(tmp_path):
    p = broken.stuck_writing(tmp_path / "m.lbd.writing")
    before = p.read_bytes()
    got = lbd.recover(p, keep=True)
    assert got.name == "m (recovered).lbd" and p.read_bytes() == before
    assert lbd.load(got).values["S"].data.shape == (3, 4)


def test_a_half_written_finish_is_refused_at_once_and_the_file_kept(tmp_path):
    """Killed during HDF5's close of the finish, a file can also hold half-written metadata
    (crash seed 158; here: the superblock's end of file moved before its objects). Recover says
    so at once and puts the mark back, so readers keep refusing it at once (in SWMR mode HDF5
    reads such a file again and again for minutes)."""
    p = broken.stuck_writing(tmp_path / "m.lbd.writing")
    beat = {"lbd_live": 1, "computer": socket.gethostname(), "values": {}}             # it was measuring here
    (tmp_path / "m.lbd.live").write_text(json.dumps(beat), encoding="utf-8")
    with open(p, "r+b") as fh:                          # end-of-file address: bytes 28 … 35
        head = bytearray(fh.read(48))
        head[28:36] = (800).to_bytes(8, "little")
        head[44:48] = broken.lookup3(bytes(head[:44])).to_bytes(4, "little")
        fh.seek(0)
        fh.write(head)
    before = p.read_bytes()
    start = time.monotonic()
    with pytest.raises(LBDError, match="only part of the file's description.*kept as it is"):
        lbd.recover(p)
    assert time.monotonic() - start < 5 and p.read_bytes() == before
    (tmp_path / "m.lbd.live").unlink()                  # no heartbeat: stopped while it was being made
    with pytest.raises(LBDError, match="while the file was being made.*nothing to recover"):
        lbd.recover(p)
    with pytest.warns(LBDWarning, match="still being written"):
        with pytest.raises(LBDError, match="being finished"):
            lbd.load(p)


def test_the_superblock_repair_matches_hdf5s_checksum(tmp_path):
    """The flags and checksum written are what HDF5 reads: the round's helper and lbd's agree,
    and HDF5 opens the file after the repair."""
    p = broken.stuck_writing(tmp_path / "m.lbd.writing")
    assert io_module.superblock_flags(p) == 0x01
    io_module.clear_superblock_flags(p)
    assert io_module.superblock_flags(p) == 0
    assert broken.set_superblock_flags(p, 0x01) == 0          # verifies lbd's checksum first
    io_module.clear_superblock_flags(p)
    with pytest.warns(LBDWarning, match="still being written"):
        assert lbd.load(p).values["n"].data.tolist() == [1, 0, 1]


KILL_IN = """
    import sys, numpy as np, lbd
    path, meta = sys.argv[1], int(sys.argv[2])
    w = lbd.Writer(path, title="killed")
    w.add_axis("power", np.arange(4.0))
    w.add_value("y", axes="power")
    w.add_value("n", axes="power", dtype="int32")
    for k in range(4):
        w.write(power=k, y=k * 1.5, n=k)
    w.meta = {f"k{i}": float(i) for i in range(meta)}       # after the start: rewritten at the finish
    w.close()
"""


def killed_at(step, path, meta):
    """Run KILL_IN in a child that ends at the crash point `step` (LBD_CRASH_AT, lbd._crash)."""
    env = {**os.environ, "LBD_CRASH_AT": step}
    return subprocess.run([sys.executable, "-c", textwrap.dedent(KILL_IN), str(path), str(meta)],
                          capture_output=True, text=True, env=env)


@pytest.mark.parametrize("mark", [None, 0x01])
def test_killed_inside_the_finish_then_recovered_whole(tmp_path, mark):
    """F-100: killed while the finish rewrites the description; `mark` 0x01: as a kill during
    HDF5's close leaves the superblock (the round's failing seeds)."""
    path = tmp_path / "m.lbd"
    r = killed_at("writer.finish.rewritten", path, 2000)
    assert r.returncode == 3, r.stderr
    writing = tmp_path / "m.lbd.writing"
    if mark is not None:
        broken.set_superblock_flags(writing, mark)
    d = lbd.load(recover_after_the_kill(writing))
    assert d.values["y"].data.tolist() == [0.0, 1.5, 3.0, 4.5]
    assert d.values["n"].data.tolist() == [0, 1, 2, 3] and d.values["n"].measured is None
    assert d.meta["k1999"] == 1999.0


def test_killed_in_start_then_recovered(tmp_path):
    """Seed 143: killed after the file was made, before anything was written: an .lbd with
    nothing measured (NaN, and the integer value masked)."""
    path = tmp_path / "m.lbd"
    r = killed_at("writer.started", path, 5)
    assert r.returncode == 3, r.stderr
    d = lbd.load(recover_after_the_kill(tmp_path / "m.lbd.writing"))
    assert np.isnan(d.values["y"].data).all() and not d.values["n"].measured.any()


# ---- F-113: nothing measured yet ---------------------------------------------------------------


def test_recover_with_nothing_measured_on_a_growing_axis_says_so(tmp_path):
    p = stopped_writing(tmp_path / "m.lbd", written=0, grows=True)
    with pytest.raises(LBDError, match="nothing was measured yet.*can be deleted"):
        lbd.recover(p)
    assert p.exists() and not list(tmp_path.glob("*.rescue")) and not (tmp_path / "m.lbd").exists()


def test_recover_of_a_growing_axis_with_points(tmp_path):
    p = stopped_writing(tmp_path / "m.lbd", written=3, grows=True)
    assert lbd.load(lbd.recover(p)).values["y"].data.tolist() == [0.0, 1.5, 3.0]


@pytest.mark.parametrize("keep", [False, True])
def test_recover_keeps_the_program_that_measured_and_names_the_recovering_one(tmp_path, keep):
    import h5py

    p = stopped_writing(tmp_path / "m.lbd")
    with h5py.File(p, "r+") as f:                          # measured by another language's Writer
        f.attrs["writer"] = "matlab lbd 2.1.0"
    d = lbd.load(lbd.recover(p, keep=keep))
    assert d.writer == "matlab lbd 2.1.0"
    with h5py.File(d.path, "r") as f:
        assert f.attrs["recovered_by"] == f"python lbd {lbd.version()['package']}"
    d.title = "edited"                                     # saved again later: written by this program
    d.save(d.path)
    e = lbd.load(d.path)
    assert e.writer == f"python lbd {lbd.version()['package']}"
    with h5py.File(e.path, "r") as f:
        assert f.attrs["recovered_by"] == f"python lbd {lbd.version()['package']}"   # kept, as known


# ---- F-114: the final rename failed ------------------------------------------------------------


def test_close_again_after_a_failed_rename_says_to_recover(tmp_path, monkeypatch):
    w = lbd.Writer(tmp_path / "m.lbd")
    w.add_axis("x", [0.0, 1.0])
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w.write(x=1, y=2.0)

    def refused(*a):
        raise PermissionError("held by another program")

    monkeypatch.setattr(writer_module, "FINISH_WAIT", 0.2)
    monkeypatch.setattr(writer_module.os, "rename", refused)
    with pytest.raises(PermissionError, match="couldn't be renamed"):
        w.close()
    monkeypatch.undo()
    with pytest.raises(LBDError, match="stopped before the measurement was finished.*lbd.recover"):
        w.close()
    with pytest.raises(LBDError, match="closed"):
        w.write(x=0, y=3.0)
    assert lbd.load(lbd.recover(w.writing_path)).values["y"].data.tolist() == [1.0, 2.0]


# ---- decision 6: measured on another computer ----------------------------------------------------


def _beat_from(path, computer):
    beat = path.with_name(path.name[: -len(".writing")] + ".live")
    data = json.loads(beat.read_text(encoding="utf-8")) if beat.exists() else {"lbd_live": 1, "values": {}}
    data["computer"] = computer
    beat.write_text(json.dumps(data), encoding="utf-8")
    return beat


def test_recover_keeps_a_file_another_computer_may_still_measure(tmp_path):
    p = stopped_writing(tmp_path / "m.lbd")
    beat = _beat_from(p, "OTHER-PC-THAT-IS-NOT-THIS-ONE")
    with pytest.warns(LBDWarning, match="may still be measured on OTHER-PC.*copy"):
        got = lbd.recover(p)
    assert got.name == "m (recovered).lbd" and p.exists() and beat.exists()


def test_recover_never_judges_another_computers_heartbeat_by_its_time(tmp_path, monkeypatch):
    """Plan 24, decision 10: silent for an hour, it may still run there: a copy, the file kept."""
    p = stopped_writing(tmp_path / "m.lbd")
    _beat_from(p, "OTHER-PC-THAT-IS-NOT-THIS-ONE")
    monkeypatch.setattr(lbd.live, "_now", lambda: time.time() + 3600)      # an hour later
    with pytest.warns(LBDWarning, match="may still be measured on OTHER-PC"):
        assert lbd.recover(p).name == "m (recovered).lbd"
    assert p.exists()
