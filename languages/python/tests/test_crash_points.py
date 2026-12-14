"""Crash points (plan 24, A0): with `LBD_CRASH_AT=<name>` the process ends at that step (exit code
3), and nothing happens without it. Every name in tests/crosslang/README.md ("File safety") is
reached by the step it names."""

import os
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd import _crash

README = Path(__file__).resolve().parents[3] / "tests" / "crosslang" / "README.md"


def readme_names():
    """The crash point names as the README lists them (one list for every language)."""
    text = README.read_text(encoding="utf-8").replace("\r\n", "\n")
    part = text[text.index("Crash points"):]
    part = (part + "\n\n")[: (part + "\n\n").index("\n\n", part.index("The names"))]
    return re.findall(r"`([a-z_]+(?:\.[a-z_]+)+)`", part)


# Named here until tests/crosslang/README.md lists them (plan 31 adds `edit.noted`).
NEW_NAMES = ["edit.noted"]
NAMES = readme_names() + [n for n in NEW_NAMES if n not in readme_names()]

# What each step's child does: the operation that passes the step. `{path}` is a file in the
# test's folder, made by `prepare` below where the operation needs one.
WRITER = """
    w = lbd.Writer(path, title="killed")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    for k in range(3):
        w.write(x=k, y=float(k))
    w.title = "set after the start"           # so the finish rewrites the description
    w.close()
"""
SAVE = """
    d = lbd.Dataset("saved")
    d.add_axis("x", np.arange(3.0))
    d.add_value("y", np.arange(3.0), axes="x")
    d.save(path)
"""
EDITS = {
    "set_labels": "lbd.set_labels(path, tags=['checked'])",
    "remove_labels": "lbd.remove_labels(path, tags=['old'])",
    "set_plot": "lbd.set_plot(path, spec={'kind': 'curve'})",
    "save_in_place": "d = lbd.open(path, mode='r+'); d.title = 'changed'; d.save(); d.close()",
}
# a change of a finished file (plan 39): its steps, all passed by a change that makes the file longer
EDITED = "lbd.set_labels(path, comment='c' * 9000)"
# plan 31: a write over measured points, allowed; the file's `edited` note is written first
OVERWRITE_DATA = "d = lbd.open(path, mode='r+', overwrite=True); d.write(x=1, y=5.0); d.close()"
RECOVER = "lbd.recover(path)"
REPAIR = "lbd.recover(path)"

STEPS = {
    "edit.noted": OVERWRITE_DATA,
    "writer.": WRITER,
    "save.": SAVE,
    "edit.": EDITED,
    "recover.": RECOVER,
    "repair.": REPAIR,
}

NOT_YET = {}
ON_COPY = {"writer.finish.copied"}             # steps only a Writer with finish_on_copy=True takes


def child(code, path, crash_at):
    script = "import sys, numpy as np, lbd\npath = sys.argv[1]\n" + textwrap.dedent(code) + "\nprint('done')\n"
    env = {**os.environ, _crash.ENV: crash_at} if crash_at else {k: v for k, v in os.environ.items() if k != _crash.ENV}
    return subprocess.run([sys.executable, "-c", script, str(path)], capture_output=True, text=True, env=env,
                          timeout=120)


def prepare(name, tmp_path):
    """The file the step's operation works on."""
    if name.startswith(("writer.", "save.")):
        return tmp_path / "m.lbd"
    if name.startswith("edit."):
        return writer_made(tmp_path / "m.lbd")
    if name.startswith("recover."):
        w = lbd.Writer(tmp_path / "m.lbd")
        w.add_axis("x", np.arange(3.0))
        w.add_value("y", axes="x")
        w.write(x=0, y=1.0)
        w._abandon()                          # as a crash leaves it: stopped
        return w.writing_path
    return marked(tmp_path / "m.lbd")


def writer_made(path, labels=("old",)):
    w = lbd.Writer(path, title="made by a Writer")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.labels.tags.update(labels)
    for k in range(3):
        w.write(x=k, y=float(k))
    return w.close()


def marked(path):
    """A finished file left with HDF5's "open for writing" mark (a program stopped while it
    changed it in place)."""
    sys.path.insert(0, str(README.parent))
    import broken

    writer_made(path)
    broken.set_superblock_flags(path, 0x01)
    return path


def test_the_names_are_the_readmes():
    assert len(NAMES) == 19 and "writer.finish.rewritten" in NAMES and "repair.cleared" in NAMES
    assert all(any(n.startswith(k) for k in STEPS) for n in NAMES)


def test_without_the_variable_nothing_happens(tmp_path):
    r = child(SAVE, tmp_path / "m.lbd", None)
    assert r.returncode == 0 and "done" in r.stdout, r.stderr
    _crash.point("save.tmp_written")             # not set in this process: returns


@pytest.mark.parametrize("name", NAMES)
def test_each_named_step_is_reached(tmp_path, name):
    if name in NOT_YET:
        pytest.xfail(NOT_YET[name])
    path = prepare(name, tmp_path)
    code = next(v for k, v in STEPS.items() if name.startswith(k))
    if name in ON_COPY:
        code = code.replace('title="killed"', 'title="killed", finish_on_copy=True')
    r = child(code, path, name)
    assert r.returncode == _crash.EXIT_CODE and "done" not in r.stdout, (r.returncode, r.stdout, r.stderr)


def test_a_crash_point_ends_the_process_as_a_kill_does(tmp_path):
    """HDF5 doesn't close the file: a Writer-made file open for writing keeps HDF5's mark, as
    after a real kill (on Windows `os._exit` would let HDF5 close it cleanly)."""
    path = writer_made(tmp_path / "m.lbd")
    r = child(EDITS["save_in_place"], path, "edit.opened")
    assert r.returncode == _crash.EXIT_CODE, r.stderr
    from lbd import io

    end = time.monotonic() + 10                      # Windows releases a killed process's files a moment later
    while io.superblock_flags(path) is None and time.monotonic() < end:
        time.sleep(0.05)
    assert io.superblock_flags(path) & io.SUPERBLOCK_WRITE


@pytest.mark.parametrize("edit", sorted(EDITS))
@pytest.mark.parametrize("step", ["edit.opened", "edit.changed"])
def test_every_in_place_edit_passes_the_edit_steps(tmp_path, edit, step):
    path = writer_made(tmp_path / "m.lbd")
    r = child(EDITS[edit], path, step)
    assert r.returncode == _crash.EXIT_CODE and "done" not in r.stdout, (r.returncode, r.stdout, r.stderr)


def test_a_kill_after_edit_noted_leaves_the_note_and_old_data(tmp_path):
    """Plan 31: the `edited` note is in the file before the data changes; `lbd.recover` repairs
    the file a kill leaves marked, and it reads with the note."""
    path = writer_made(tmp_path / "m.lbd")
    r = child(OVERWRITE_DATA, path, "edit.noted")
    assert r.returncode == _crash.EXIT_CODE, r.stderr
    end = time.monotonic() + 10
    while time.monotonic() < end:
        try:
            lbd.recover(path)
            break
        except OSError:                              # Windows releases a killed process's files a moment later
            time.sleep(0.1)
    d = lbd.load(path)
    assert [e["changed"] for e in d.edited] == [["values/y"]] and d.values["y"].data.tolist() == [0.0, 1.0, 2.0]
