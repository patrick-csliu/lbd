"""What an independent review of the safe change found (plan 39): who may undo and when, what happens to a half changed file that
can't be put right now, large changes, and a file that gets shorter and longer again. Each test failed before its fix."""

import errno
import io
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import tracemalloc

import h5py
import lbd
import numpy as np
import pytest
from lbd import _crash, _durable, _safe_edit

X = np.arange(400.0)
CHANGE = "lbd.set_labels({!r}, comment='c' * 9000, tags=['new'])"


@pytest.fixture(autouse=True)
def notes(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "config"))
    _safe_edit._told.clear()
    return tmp_path / "config" / "undo"


@pytest.fixture
def p(tmp_path):
    d = lbd.Dataset(title="t")
    d.add_axis("x", X)
    d.add_value("y", X * 2, axes="x")
    return d.save(tmp_path / "a.lbd")


def run(code, **env):
    return subprocess.run([sys.executable, "-c", "import lbd, h5py\nfrom lbd import _safe_edit\n" + code], env={**os.environ, **env},
                          capture_output=True, text=True, encoding="utf-8")


def stop(p, at="edit.part"):
    """As a kill at `at` leaves the file and its note."""
    assert run(CHANGE.format(str(p)), LBD_CRASH_AT=at).returncode == _crash.EXIT_CODE


def waiting_at(p, at, folder, **env):
    """A program that is changing `p` and waits at `at` until the file `go` is in `folder`."""
    folder.mkdir()
    proc = subprocess.Popen([sys.executable, "-c", "import lbd\n" + CHANGE.format(str(p))],
                            env={**os.environ, "LBD_WAIT_AT": at, "LBD_WAIT_DIR": str(folder), **env})
    end = time.monotonic() + 60
    while not any(folder.iterdir()):
        assert time.monotonic() < end and proc.poll() is None
        time.sleep(0.02)
    return proc


# ---- who may undo, and when


@pytest.mark.parametrize("at", ["edit.longer", "edit.part"])
def test_a_change_going_on_isnt_undone_with_hdf5s_locks_switched_off(p, tmp_path, notes, at):
    """The setting is for HDF5's files, not for LBD's notes: the other program undid a live change, and the file was lost."""
    off = {"HDF5_USE_FILE_LOCKING": "FALSE"}
    live = waiting_at(p, at, tmp_path / "wait", **off)
    other = run(f"print(_safe_edit.undo_all())\ntry: lbd.info({str(p)!r})\nexcept Exception as e: print(type(e).__name__)", **off)
    assert "undone" not in other.stdout + other.stderr and len(list(notes.glob("*.undo"))) == 1
    (tmp_path / "wait" / "go").touch()
    assert live.wait(60) == 0
    assert lbd.load(p).labels.tags == {"new"} and not list(notes.glob("*"))


def test_two_programs_changing_one_file_without_locks_dont_meet(p, tmp_path):
    off = {"HDF5_USE_FILE_LOCKING": "FALSE"}
    live = waiting_at(p, "edit.undo_note", tmp_path / "wait", **off)
    second = run(f"lbd.set_labels({str(p)!r}, project='b')", **off)
    assert second.returncode == 1 and "close it there" in second.stderr, second.stderr
    (tmp_path / "wait" / "go").touch()
    assert live.wait(60) == 0
    assert lbd.load(p).labels.tags == {"new"}


def test_without_locks_a_note_is_used_only_when_its_program_is_gone(p, notes, monkeypatch):
    old = p.read_bytes()
    stop(p)
    monkeypatch.setattr(_safe_edit, "_lock", lambda f: None)                 # a file system that has none
    with monkeypatch.context() as m:
        m.setattr(_safe_edit, "_started", lambda pid: "")                    # it may still be running: can't be said
        assert _safe_edit.undo_all() == [] and p.read_bytes() != old
    assert len(_safe_edit.undo_all()) == 1 and p.read_bytes() == old


def test_whether_a_program_is_gone():
    me = _safe_edit._started(os.getpid())
    assert me == _safe_edit._started(os.getpid()) and me is not None
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    pid = proc.pid
    proc.wait()
    assert _safe_edit._gone({"pid": pid, "started": "then"})
    if me:
        assert not _safe_edit._gone({"pid": os.getpid(), "started": me})
        assert _safe_edit._gone({"pid": os.getpid(), "started": "another program with this number"})


def test_the_computers_name_may_change(p, monkeypatch):
    old = p.read_bytes()
    stop(p)
    monkeypatch.setattr("socket.gethostname", lambda: "as-the-network-calls-it")
    assert len(_safe_edit.undo_all()) == 1 and p.read_bytes() == old


def test_a_note_found_once_the_file_is_free_is_used_first(p, tmp_path, notes):
    """B waits for the file A is changing, and A is killed: B's change was made on the half changed file."""
    live = waiting_at(p, "edit.part", tmp_path / "wait")
    threading.Timer(1.5, live.kill).start()
    said = []
    _safe_edit.edit(p, lambda f: f.attrs.__setitem__("title", "b"), wait=20, said=said.append)
    live.wait()
    d = lbd.load(p)
    assert d.title == "b" and not d.labels.tags and np.array_equal(d.values["y"].data, X * 2)
    assert len(said) == 1 and "the change was undone" in said[0] and not list(notes.glob("*"))


# ---- a half changed file that can't be put right now


def test_a_half_changed_file_another_program_has_open_is_refused_not_read(p):
    old = p.read_bytes()
    stop(p)
    reader = open(p, "rb")
    try:
        if sys.platform != "win32":
            import fcntl
            fcntl.flock(reader, fcntl.LOCK_SH)
        else:                                                                # as h5py keeps a file open: a lock others can share
            import ctypes
            import msvcrt
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32")
            k32.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
            assert k32.LockFileEx(msvcrt.get_osfhandle(reader.fileno()), 1, 0, 0xFFFFFFFF, 0xFFFFFFFF, ctypes.create_string_buffer(32))
        with pytest.raises(_safe_edit.HalfChanged, match="half changed.* open in .*opens? it again"):
            lbd.load(p)
        with pytest.raises(_safe_edit.HalfChanged):
            lbd.set_labels(p, project="x")
    finally:
        reader.close()
    with pytest.warns(lbd.LBDWarning, match="undone"):
        lbd.load(p)
    assert p.read_bytes() == old


def test_a_half_changed_file_that_is_read_only_now_is_refused(p):
    stop(p)
    p.chmod(0o444)
    if os.access(p, os.W_OK):
        pytest.skip("this user may write read-only files")
    try:
        with pytest.raises(_safe_edit.HalfChanged, match="read-only. Make it writable"):
            lbd.load(p)
    finally:
        p.chmod(0o644)
    with pytest.warns(lbd.LBDWarning, match="undone"):
        assert not lbd.load(p).labels.tags


def test_a_half_changed_file_renamed_since_is_found(p, tmp_path, notes):
    old = p.read_bytes()
    other = shutil.copyfile(p, tmp_path / "another.lbd")                     # whole, the same size as the file once was
    stop(p)
    copy = shutil.copyfile(p, tmp_path / "copy.lbd")
    with pytest.warns(lbd.LBDWarning, match="copy.lbd.*undone"):
        lbd.load(copy)
    assert list(notes.glob("*.undo")), "the file itself still needs it"
    away = p.rename(tmp_path / "renamed.lbd")
    assert lbd.load(other).title == "t"
    with pytest.warns(lbd.LBDWarning, match="renamed.lbd.*undone"):
        lbd.load(away)
    assert away.read_bytes() == old and copy.read_bytes() == old and not list(notes.glob("*"))


def test_a_half_changed_file_changed_again_by_another_program_is_said(p, notes):
    """Nothing can put it right any more; the note was removed without a word."""
    stop(p)
    with h5py.File(p, "r+") as f:
        f.attrs["by_another"] = "x" * 50
    now = p.read_bytes()
    with pytest.warns(lbd.LBDWarning, match="some of it may be damaged. What was there before is kept in"):
        lbd.load(p)
    lbd.load(p)                                                              # once in each program
    assert p.read_bytes() == now and len(list(notes.glob("*.undo"))) == 1


def test_if_the_old_bytes_cant_be_put_back_the_words_say_so(p, monkeypatch):
    def gone(*a):
        raise OSError(errno.EIO, "the drive is gone")
    monkeypatch.setattr(_crash, "point", lambda name, *f: gone() if name == "edit.part" else None)
    monkeypatch.setattr(_safe_edit, "_put_back", gone)
    with pytest.raises(_safe_edit.HalfChanged, match="is half changed.*LBD puts it right the next time") as e:
        lbd.set_labels(p, tags=["new"], comment="c" * 9000)
    assert "Nothing was" not in str(e.value)


# ---- a change that is finished stays


@pytest.mark.parametrize("stopped", ["killed", "can't be removed"])
def test_a_finished_change_is_never_undone(p, notes, monkeypatch, stopped):
    if stopped == "killed":                                                  # between the mark and the removal
        run("import os\n_safe_edit._remove = lambda note: os._exit(1)\n" + CHANGE.format(str(p)))
    else:
        monkeypatch.setattr(_safe_edit, "_remove", lambda note: None)
        lbd.set_labels(p, comment="c" * 9000, tags=["new"])
        monkeypatch.undo()
        monkeypatch.setenv("LBD_CONFIG_DIR", str(notes.parent))
    (note,) = notes.glob("*.undo")
    with open(note, "rb") as f:
        info, places = _safe_edit._read_note(f)
    assert info["finished"]
    with open(p, "r+b") as f:                                                # later, some of it is as before again
        f.seek(places[-1][0])
        f.write(places[-1][1])
    now = p.read_bytes()
    assert _safe_edit.undo_all() == [] and p.read_bytes() == now and not list(notes.glob("*"))


def test_a_note_being_written_is_left_alone(p, notes):
    notes.mkdir(parents=True)
    half = notes / (_safe_edit._key(p) + "-1-abc.undo")
    half.touch()                                                             # made, and not locked yet
    assert _safe_edit.undo_for(p) is None and half.exists()
    os.utime(half, (time.time() - 2 * 3600,) * 2)
    assert _safe_edit.undo_for(p) is None and not half.exists()
    half.write_bytes(b"LBDUN")                                               # its program locked it, and was stopped
    assert _safe_edit.undo_for(p) is None and not half.exists()


def test_a_sector_written_up_to_somewhere():
    old, new = bytes(512), bytes(range(1, 256)) * 2 + b"xx"
    assert _safe_edit._written_up_to_somewhere(new[:200] + old[200:], old, new)
    assert not _safe_edit._written_up_to_somewhere(old[:200] + b"?" * 100 + old[300:], old, new)


# ---- large changes


def test_a_large_change_is_quick_and_one_too_large_is_refused_soon(p):
    data = np.random.default_rng(1).random(32 * 2**20 // 8)
    _safe_edit.edit(p, lambda f: f.require_group("plugins/a").create_dataset("big", data=data))
    start = time.monotonic()
    _safe_edit.edit(p, lambda f: f["plugins/a/big"].write_direct(data[::-1].copy()))       # 32 MB, all old places
    assert time.monotonic() - start < 8, "it took over half a minute"
    before = p.stat()
    tracemalloc.start()
    with pytest.raises(_safe_edit.TooLarge):
        _safe_edit.edit(p, lambda f: f["plugins/a"].create_dataset("more", shape=(64 * 2**20 // 8,), data=np.zeros(64 * 2**20 // 8)), most=4 * 2**20)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 64 * 2**20 + 24 * 2**20, peak                              # (the data itself is 64 MB)
    assert (p.stat().st_size, p.stat().st_mtime_ns) == (before.st_size, before.st_mtime_ns)
    tracemalloc.start()
    _safe_edit.edit(p, lambda f: f["plugins/a"].__delitem__("big"))          # what is cut off takes no memory
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 4 * 2**20, peak
    assert np.array_equal(lbd.load(p).values["y"].data, X * 2)


# ---- a file that gets shorter and longer again


def test_the_file_in_memory_reads_as_a_real_one(tmp_path):
    P = _safe_edit.PAGE
    for k in range(300):
        r = random.Random(k)
        start = r.randbytes(r.randrange(1, 5 * P))
        overlay, real = _safe_edit._Overlay(io.BytesIO(start), len(start)), io.BytesIO(start)
        for _ in range(r.randrange(1, 14)):
            if r.random() < 0.5:
                at = r.randrange(0, 7 * P)
                data = r.randbytes(r.randrange(1, 2 * P))
                for f in (overlay, real):
                    f.seek(at)
                    f.write(data)
            else:
                size = r.randrange(0, 7 * P)
                overlay.truncate(size)
                real.truncate(size)
                if len(real.getvalue()) < size:                              # (BytesIO doesn't get longer by itself)
                    real.seek(0, 2)
                    real.write(bytes(size - real.tell()))
        want = real.getvalue()
        overlay.seek(0)
        got = bytearray(overlay.size)
        overlay.readinto(got)
        assert bytes(got) == want, k
        now = bytearray(start[:len(want)].ljust(len(want), b"\0"))           # and what would be written makes that file
        for at, old, new in overlay.places():
            assert start[at:at + len(old)] == old
            now[at:at + len(new)] = new
        for at, data in overlay.added():
            now[at:at + len(data)] = data
        assert bytes(now) == want, k


# ---- a save or a copy that waits for another program's change


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere a rename doesn't wait for a file that is open")
def test_a_save_that_waits_for_another_programs_change_keeps_it(p, tmp_path, monkeypatch):
    d = lbd.load(p)
    d.values["y"].label = "mine"
    tried = []
    replace = os.replace

    def once_held(a, b):                                                     # another program has it open, and changes it
        if not tried:
            tried.append(1)
            lbd.set_labels(p, tags=["theirs"])
            raise PermissionError(errno.EACCES, "in use")
        replace(a, b)
    monkeypatch.setattr(_durable.os, "replace", once_held)
    with pytest.warns(lbd.LBDWarning, match="Both are kept"):
        d.save(p)
    assert lbd.load(p).labels.tags == {"theirs"}
    assert lbd.load(tmp_path / "a (2).lbd").values["y"].label == "mine"


def test_nothing_is_replaced_when_the_file_changed(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("new"), b.write_text("old")
    assert _durable.replace(a, b, changed=lambda: True) is False and b.read_text() == "old" and a.exists()
    assert _durable.replace(a, b, changed=lambda: False) is True and b.read_text() == "new"
