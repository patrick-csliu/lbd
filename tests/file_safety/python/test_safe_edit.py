"""A change of a finished file is made completely, or not at all (plan 39 step 1, spec §7.1; lbd._safe_edit):
stopped at every step of many random changes, killed, with a full disk at every write, interrupted with Ctrl+C, and with
other programs about. "The old file" means byte for byte."""

import errno
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import h5py
import lbd
import numpy as np
import pytest
from lbd import _crash, _durable, _safe_edit

X = np.arange(400.0)
STEPS = ("edit.opened", "edit.changed", "edit.undo_note", "edit.longer", "edit.part", "edit.written", "edit.note_removed")


@pytest.fixture(autouse=True)
def notes(tmp_path, monkeypatch):
    """This test's own folder of undo notes."""
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path / "config" / "undo"


def made(folder, kind):
    """A finished file made by `save`, or by a measurement (another HDF5 layout: newer, with HDF5's marks)."""
    p = folder / f"{kind}.lbd"
    if kind == "save":
        d = lbd.Dataset(title="t")
        d.add_axis("x", X)
        d.add_value("y", X * 2, axes="x")
        d.save(p)
    else:
        with lbd.Writer(p, title="t") as w:
            w.add_axis("x", X)
            w.add_value("y", axes="x")
            w.write(y=X * 2)
    return p


def random_change(k):
    """Groups made, replaced and removed, long and short texts: files get longer, shorter, and reuse freed room."""
    r = random.Random(k)

    def change(f):
        g = f.require_group("plugins/lbd-fit")
        name = f"g{r.randrange(4)}"
        if name in g:
            del g[name]
        if r.random() < 0.8:
            s = g.create_group(name)
            s.attrs["t"] = "x" * r.randrange(1, 9000)
            s.create_dataset("p", data=np.random.default_rng(k).random(r.randrange(1, 4000)))
        f.require_group("meta").attrs[f"k{r.randrange(40)}"] = "v" * r.randrange(200)
        if "labels" in f:
            del f["labels"]
        f.create_group("labels").attrs["comment"] = "c" * r.randrange(3000)
    return change


def whole(p):
    """Everything in the file reads, and its measured data is what was measured."""
    with h5py.File(p, "r") as f:
        f.visititems(lambda _, o: (dict(o.attrs), o[()] if isinstance(o, h5py.Dataset) else None))
    return np.array_equal(lbd.load(p).values["y"].data, X * 2)


class Stopped(BaseException):
    """The program ends here: nothing after it runs (see `stopping`)."""


@pytest.fixture
def stopping(monkeypatch):
    """stopping(n): the n-th step (from 0) ends the program, as a kill does: no clean-up of ours runs. `seen`: the steps."""
    seen = []

    def at(n):
        seen.clear()

        def point(name, *files):
            for f in files:
                f.flush()
            seen.append(name)
            if len(seen) == n + 1:
                raise Stopped
        monkeypatch.setattr(_crash, "point", point)
        monkeypatch.setattr(_safe_edit, "_put_back", lambda *a: (_ for _ in ()).throw(Stopped()))
        return seen
    yield at


@pytest.mark.parametrize("kind", ["save", "writer"])
def test_stopped_at_every_step_the_file_is_the_old_one_or_the_new_one(tmp_path, stopping, monkeypatch, notes, kind):
    src, p = made(tmp_path, kind), tmp_path / "try.lbd"
    put_back, shorter, complete, undone = _safe_edit._put_back, 0, 0, 0
    met = set()
    for k in range(25):
        old, n = src.read_bytes(), 0
        while True:
            shutil.copyfile(src, p)
            steps = stopping(n)
            try:
                _safe_edit.edit(p, random_change(k))
                finished = True
            except Stopped:
                finished = False
            monkeypatch.setattr(_safe_edit, "_put_back", put_back)
            stopped_at = None if finished else steps[-1]
            met.add(stopped_at)
            said = _safe_edit.undo_for(p)
            now = p.read_bytes()
            if finished or stopped_at in ("edit.note_removed", "edit.written"):
                assert whole(p) and said is None
                with h5py.File(p) as f:
                    assert "labels" in f
            elif now != old:                                             # stopped right after the last place was written
                assert stopped_at == "edit.part" and said is None and whole(p), (k, n)
                complete += 1
            else:
                assert (said is None) or stopped_at in ("edit.longer", "edit.part")
                undone += said is not None
            assert not list(notes.glob("*")), "the note is used up"
            if finished:
                break
            n += 1
        shorter += len(now) < len(old)
        shutil.copyfile(p, src)                                          # the next change is made on this one
        assert whole(src)
    assert met == {None, *STEPS} and complete and undone > 25         # (every step was met, and a file that gets shorter)
    assert shorter or kind == "writer"


@pytest.mark.parametrize("kind", ["save", "writer"])
def test_a_full_disk_at_any_write_leaves_the_old_file(tmp_path, monkeypatch, notes, kind):
    p = made(tmp_path, kind)
    old = p.read_bytes()
    write, met = _safe_edit._write_at, []
    for n in range(40):
        count = [0]

        def full(f, at, data, n=n, count=count):
            count[0] += 1
            if count[0] == n + 1:
                write(f, at, bytes(data[:len(data) // 2]))               # half of it still had room
                raise OSError(errno.ENOSPC, "No space left on device")
            write(f, at, data)
        monkeypatch.setattr(_safe_edit, "_write_at", full)
        try:
            lbd.set_labels(p, comment="c" * 20_000, tags=["new"])
        except lbd.LBDFileError as e:
            met.append(str(e))
            assert p.read_bytes() == old and not list(notes.glob("*"))
            assert whole(p)
        else:
            assert count[0] <= n + 1                                   # (+ 1: only the note's mark had no room)
            break
        finally:
            monkeypatch.setattr(_safe_edit, "_write_at", write)
    assert len(met) >= 3 and "Nothing was written" in met[0]             # the note itself, then the file's own writes
    assert all("the disk is full" in m and "Nothing was replaced" in m for m in met[1:])
    assert lbd.load(p).labels.comment == "c" * 20_000


def test_ctrl_c_in_the_middle_leaves_the_old_file(tmp_path, monkeypatch, notes):
    p = made(tmp_path, "save")
    old = p.read_bytes()

    def point(name, *files):
        if name == "edit.part":
            raise KeyboardInterrupt
    monkeypatch.setattr(_crash, "point", point)
    when = p.stat().st_mtime_ns
    with pytest.raises(KeyboardInterrupt):
        lbd.set_labels(p, tags=["new"])
    assert p.stat().st_mtime_ns == when                                  # (the same version: nothing reads it again)
    assert p.read_bytes() == old and not list(notes.glob("*"))


def test_if_the_old_bytes_cant_be_put_back_the_note_stays_for_later(tmp_path, monkeypatch, notes):
    p = made(tmp_path, "save")
    old = p.read_bytes()
    put_back = _safe_edit._put_back

    def point(name, *files):
        if name == "edit.part":
            raise OSError(errno.EIO, "the drive is gone")
    monkeypatch.setattr(_crash, "point", point)
    monkeypatch.setattr(_safe_edit, "_put_back", lambda *a: (_ for _ in ()).throw(OSError(errno.EIO, "the drive is gone")))
    with pytest.raises(OSError):
        lbd.set_labels(p, tags=["new"])
    assert p.read_bytes() != old and len(list(notes.glob("*.undo"))) == 1
    monkeypatch.undo()
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "config"))
    assert _safe_edit._put_back is put_back
    with pytest.warns(lbd.LBDWarning, match="the change was undone. The file is as it was before"):
        assert not lbd.load(p).labels.tags                               # opening it is enough
    assert p.read_bytes() == old and not list(notes.glob("*"))


def left_half_changed(p, monkeypatch, at="edit.part"):
    """The file and the note as a kill at `at` leaves them."""
    code = f"import lbd; lbd.set_labels({str(p)!r}, comment='c' * 9000, tags=['new'])"
    done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "LBD_CRASH_AT": at}, capture_output=True, text=True)
    assert done.returncode == _crash.EXIT_CODE, done.stderr


def test_a_killed_program_leaves_a_file_the_next_one_puts_right(tmp_path, monkeypatch, notes):
    p = made(tmp_path, "writer")
    old = p.read_bytes()
    for step in STEPS[:-1]:
        left_half_changed(p, monkeypatch, step)
        said = _safe_edit.undo_all()
        if step == "edit.written" or p.read_bytes() != old:              # complete: kept
            assert step in ("edit.part", "edit.written") and said == [] and lbd.load(p).labels.tags == {"new"}
            p.write_bytes(old)
        else:
            assert p.read_bytes() == old, step
            assert len(said) == (1 if step in ("edit.longer", "edit.part") else 0)
        assert not list(notes.glob("*"))
    left_half_changed(p, monkeypatch, "edit.part")


def test_another_file_at_that_place_is_never_touched(tmp_path, monkeypatch, notes):
    """A sync program, or a person, put another file there before the undo."""
    p = made(tmp_path, "save")
    left_half_changed(p, monkeypatch)
    d = lbd.Dataset(title="another")
    d.add_axis("x", X)
    d.add_value("y", X * 2, axes="x")
    d.save(p.with_name("synced.lbd"))                                    # written beside it, then put in its place, as a
    os.replace(p.with_name("synced.lbd"), p)                             # sync program does (deleted first, Linux may give
    other = p.read_bytes()                                               # the new file the old one's number)
    assert _safe_edit.undo_all() == [] and p.read_bytes() == other
    assert not list(notes.glob("*"))                                     # whole: the note has no use any more

    left_half_changed(p, monkeypatch)
    broken = bytearray(p.read_bytes())
    broken[:64] = b"?" * 64                                              # damaged since by something else
    p.write_bytes(broken)
    (said,) = _safe_edit.undo_all()
    assert "LBD left it as it is" in said and p.read_bytes() == bytes(broken)
    assert len(list(notes.glob("*.undo"))) == 1                          # what was there is kept


def test_a_note_is_for_this_computer_and_waits_for_its_file(tmp_path, monkeypatch, notes):
    p = made(tmp_path, "save")
    old = p.read_bytes()
    left_half_changed(p, monkeypatch)
    away = p.rename(tmp_path / "away.lbd")                               # as on a drive that isn't there now
    assert _safe_edit.undo_all() == [] and len(list(notes.glob("*.undo"))) == 1
    away.rename(p)
    with monkeypatch.context() as m:
        m.setattr(_safe_edit, "_computer", lambda: "another-computer")
        assert _safe_edit.undo_all() == [] and p.read_bytes() != old
    assert len(_safe_edit.undo_all()) == 1 and p.read_bytes() == old


def test_a_change_going_on_isnt_undone_by_another_program(tmp_path, monkeypatch, notes):
    p = made(tmp_path, "save")
    seen = []

    def point(name, *files):
        if name in ("edit.undo_note", "edit.longer", "edit.part", "edit.written"):
            code = "from lbd import _safe_edit; print(_safe_edit.undo_all())"
            seen.append(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip())
    monkeypatch.setattr(_crash, "point", point)
    lbd.set_labels(p, tags=["new"])
    assert seen and set(seen) == {"[]"}
    assert lbd.load(p).labels.tags == {"new"}


def test_a_file_another_program_has_open_is_refused_then_waited_for(tmp_path):
    p = made(tmp_path, "save")
    old = p.read_bytes()
    with h5py.File(p, "r"):
        with pytest.raises(_durable.FileHeld):
            lbd.set_labels(p, tags=["new"])
    assert p.read_bytes() == old
    f = h5py.File(p, "r")
    threading.Timer(0.5, f.close).start()
    _safe_edit.edit(p, lambda h: h.attrs.__setitem__("title", "waited"), wait=5)
    assert lbd.info(p).title == "waited"


def test_no_other_hdf5_program_reads_it_half_changed(tmp_path, monkeypatch):
    p = made(tmp_path, "save")
    answers = []

    def point(name, *files):
        if name == "edit.part":
            code = f"import h5py\ntry:\n    h5py.File({str(p)!r}, 'r'); print('opened')\nexcept OSError: print('refused')"
            answers.append(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip())
    monkeypatch.setattr(_crash, "point", point)
    lbd.set_labels(p, tags=["new"])
    assert answers and set(answers) == {"refused"}


def test_a_failing_change_touches_nothing_and_makes_no_note(tmp_path, notes):
    p = made(tmp_path, "save")
    old = p.read_bytes()

    def change(f):
        del f["values"]
        raise ValueError("no")
    with pytest.raises(ValueError):
        _safe_edit.edit(p, change)
    with pytest.raises(OSError, match="isn't an LBD file any more"):
        _safe_edit.edit(p, lambda f: f.attrs.__delitem__("lbd_format"))
    with pytest.raises(_safe_edit.TooLarge):
        _safe_edit.edit(p, lambda f: f.create_dataset("plugins/x/big", data=np.zeros(10_000)), most=20_000)
    assert p.read_bytes() == old and not notes.exists()


def test_without_room_for_the_note_the_change_is_refused(tmp_path, monkeypatch):
    p = made(tmp_path, "save")
    old = p.read_bytes()
    (tmp_path / "a file").write_text("")
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "a file"))
    with pytest.raises(lbd.LBDFileError, match="LBD first keeps what it will replace in .* Nothing was written"):
        lbd.set_labels(p, tags=["new"])
    assert p.read_bytes() == old


@pytest.mark.slow
def test_killed_at_random_moments(tmp_path, notes):
    child = tmp_path / "child.py"
    child.write_text("""
import sys, numpy as np
from lbd import _safe_edit
rng, k = np.random.default_rng(0), 0
print("ready", flush=True)
while True:
    def change(f):
        g = f.require_group("plugins/lbd-fit")
        if "a" in g: del g["a"]
        part = g.create_group("a")
        for i in range(8): part.create_dataset(f"p{i}", data=rng.random(int(rng.integers(1, 9000))))
    _safe_edit.edit(sys.argv[1], change)
""")
    r = random.Random(5)
    undone = 0
    for kind in ("save", "writer"):
        src = made(tmp_path, kind)
        for _ in range(40):
            p = tmp_path / "t.lbd"
            shutil.copyfile(src, p)
            q = subprocess.Popen([sys.executable, str(child), str(p)], stdout=subprocess.PIPE)
            q.stdout.readline()
            time.sleep(0.02 + r.random() * 0.15)
            q.kill()
            q.wait()
            q.stdout.close()
            assert _durable.held_by(p, wait=10) is None                  # (on Windows the program ends a moment later)
            undone += len(_safe_edit.undo_all())
            assert whole(p) and not [n for n in notes.glob("*") if n.stat().st_size]
    print(f"{undone} of 80 kills met a file half changed")


@pytest.mark.slow
def test_a_large_file_is_changed_as_fast_as_a_small_one(tmp_path):
    d = lbd.Dataset(title="big")
    d.add_axis("a", np.arange(8000.0))
    d.add_axis("b", np.arange(8000.0))
    d.add_value("y", np.zeros((8000, 8000)), axes=["a", "b"])
    p = d.save(tmp_path / "big.lbd")
    lbd.set_labels(p, tags=["first"])
    t = time.perf_counter()
    for k in range(10):
        lbd.set_labels(p, tags=[f"t{k}"])
    assert (time.perf_counter() - t) / 10 < 0.25, "a label doesn't read or copy the file"
