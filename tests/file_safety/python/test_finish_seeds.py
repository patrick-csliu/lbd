"""Plan 24, A3 (decision 4): kills aimed at the Writer's finish, at a random moment each (a seed
per run). The finish is where HDF5 rewrites the file outside SWMR; HDF5 has no journal, so
without a copy a kill there can leave a file no program reads (1 in 200 such seeds in plan 23).

- `finish_on_copy=True`, something set after the start: every kill leaves a readable file.
- Nothing set after the start (the default finish rewrites nothing): every kill too.

Readable: the finished `m.lbd` loads, or the `.writing` file is recovered; every measured row is
there. `LBD_FINISH_SEEDS` sets how many seeds (default 200 for each case)."""

import os
import random
import subprocess
import sys
import textwrap
import time

import pytest

import lbd

SEEDS = int(os.environ.get("LBD_FINISH_SEEDS", "200"))

CHILD = """
    import sys, time, numpy as np, lbd
    path, case = sys.argv[1], sys.argv[2]
    w = lbd.Writer(path, title="seed", finish_on_copy=(case == "on_copy"))
    w.add_axis("x", np.arange(8.0))
    w.add_axis("f", np.arange(2048.0))
    w.add_value("y", axes=["x", "f"])
    w.add_value("n", axes="x", dtype="int32")
    if case == "nothing_after_start":
        w.meta = {f"k{i}": float(i) for i in range(2000)}
    for k in range(8):
        w.write(x=k, y=np.full(2048, float(k)), n=k)
    if case == "on_copy":
        w.meta = {f"k{i}": float(i) for i in range(2000)}     # after the start: rewritten at the finish
    w.flush()
    print("closing", flush=True)
    w.close()
    print("closed", flush=True)
    time.sleep(30)
"""


def kill_inside_the_finish(tmp_path, case, seed):
    delay = random.Random(seed).uniform(0.0, 0.6)
    p = subprocess.Popen([sys.executable, "-c", textwrap.dedent(CHILD), str(tmp_path / "m.lbd"), case],
                         stdout=subprocess.PIPE, text=True)
    try:
        for line in p.stdout:
            if line.strip() == "closing":
                time.sleep(delay)
                break
    finally:
        p.kill()                                  # as Task Manager: TerminateProcess / SIGKILL
        p.wait()
        p.stdout.close()


def measurement_after(tmp_path):
    done, writing = tmp_path / "m.lbd", tmp_path / "m.lbd.writing"
    end = time.monotonic() + 10
    while writing.exists() and lbd.writing_status(writing) == "measuring" and time.monotonic() < end:
        time.sleep(0.05)                          # the killed writer's lock goes a moment later (Windows)
    if done.exists():
        return load_once_released(done)
    assert writing.exists(), sorted(x.name for x in tmp_path.iterdir())
    return lbd.load(lbd.recover(writing))


def load_once_released(path):
    """Load a file another program may hold for a moment right after the kill: on a busy Windows
    computer the virus scanner opens a freshly renamed file, and the read says "another program
    holds it ... Try again". Held is not damaged: wait up to 10 s, then read for real."""
    end = time.monotonic() + 10
    while True:
        try:
            return lbd.load(path)
        except lbd.LBDFileError as e:
            if "another program holds it" not in str(e) or time.monotonic() > end:
                raise
            time.sleep(0.2)


@pytest.mark.parametrize("case", ["on_copy", "nothing_after_start"])
@pytest.mark.parametrize("seed", range(SEEDS))
def test_a_kill_inside_the_finish_leaves_a_readable_file(tmp_path, case, seed):
    kill_inside_the_finish(tmp_path, case, seed)
    d = measurement_after(tmp_path)
    assert d.values["n"].data.tolist() == list(range(8))
    assert [float(row[0]) for row in d.values["y"].data] == [float(k) for k in range(8)]
