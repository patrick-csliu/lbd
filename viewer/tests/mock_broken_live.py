"""Broken/while-measuring/ and Broken/limits/ of the mock data (plan 27 §3, lane B2): the states a
measurement, a save or a change in place can leave a file in, and files at LBD's limits. Each file
comes with its row (`MockCase`): what it tests and what LBD should do with it. mock_broken.write_all
calls `write_all`; a README.txt in each folder lists the files.

    uv run python viewer/tests/mock_broken_live.py FOLDER

Every file is made with LBD's own code, as plan 24's file-safety tests make these states
(tests/file_safety): a writer is killed at a chosen point in a child process, so what is left is
what a real crash leaves. The named points are lbd's `LBD_CRASH_AT` steps (lbd/_crash.py); a kill
in the middle of a measurement (no named step there) is the same kill, after the rows are flushed.

Readable files carry their row (`stamp`). A `.writing` file can't be stamped (only its Writer
writes it), so its Writer is given the same title, description and `mock` metadata when it starts:
after Recover the file says what it was.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import textwrap
import time
import warnings
from pathlib import Path
from typing import List, Tuple

import h5py
import numpy as np

import lbd
from mock_cases import MockCase, stamp

WHILE = "while-measuring"
LIMITS = "limits"
OTHER_COMPUTER = "OTHER-PC"                  # the computer the copied heartbeat names
OLD_BEAT = "2026-01-05T10:06:00+00:00"       # the copied heartbeat's last beat: long ago
OLD_BEAT_EPOCH = 1767607560                  # the same, as the heartbeat file's time

# The words LBD says, as the code says them (lbd/io.py, lbd/writer.py, lbd/_durable.py, the
# viewer's live.py and MeasuringStatus.tsx).
W_STOPPED = "stopped before finishing"
W_FINISHING = "was being finished when its program stopped, so HDF5 still marks it as open for writing"
W_CHANGED = "was being changed when its program stopped, so HDF5 still marks it as open for writing"
W_RESCUE = "reads it back, to fix and save"
W_KEPT_BOTH = "changed since it was loaded (by another program, or LBD Viewer), so this was saved as"
W_READ_ONLY = "it is read-only. Nothing was replaced."
W_NO_SIGN = "No sign from OTHER-PC since"
W_ELSEWHERE = "may still be measured on OTHER-PC"
W_NOTHING = "nothing was measured yet"

# The child that measures and is killed (sys.argv: kind, the .lbd path, the row as JSON). It gives
# its Writer the row's title, description and `mock` metadata, so a recovered file says what it was.
CHILD = textwrap.dedent("""
    import json, sys
    import numpy as np
    import lbd
    from lbd import _crash

    kind, path, row = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
    rng = np.random.default_rng(27)

    def started(w):
        w.meta = {"mock": row["meta"]}

    def killed(w):
        w.flush()                         # the rows on the disk, as a writer's thread puts them there
        _crash._kill_self()               # as Task Manager or a power cut for the files: no cleanup

    if kind == "stopped":                 # a sweep of 12 points, killed after 6
        w = lbd.Writer(path, title=row["title"], description=row["description"])
        started(w)
        w.add_axis("x", np.linspace(0, 1, 12), unit="V", label="Bias")
        w.add_value("y", axes="x", unit="A", label="Current")
        for i in range(6):
            w.write(x=i, y=1e-6 * np.tanh(4 * (i / 11 - 0.5)) + 1e-8 * rng.normal())
        killed(w)
    elif kind == "log":                   # a log on a growing time axis, killed after 20 points
        w = lbd.Writer(path, title=row["title"], description=row["description"])
        started(w)
        w.add_axis("time", unit="s", grows=True, label="Time")
        w.add_value("T", axes="time", unit="K", label="Temperature")
        for i in range(20):
            w.write(time=float(i), T=4.0 + 0.1 * np.exp(-i / 5) + 0.001 * rng.normal())
        killed(w)
    elif kind == "finishing":             # killed by LBD_CRASH_AT=writer.finish.rewritten in close()
        w = lbd.Writer(path, title=row["title"])
        started(w)
        w.add_axis("x", np.linspace(0, 1, 8), unit="V", label="Bias")
        w.add_value("y", axes="x", unit="A", label="Current")
        for i in range(8):
            w.write(x=i, y=1e-6 * i / 7)
        w.description = row["description"]   # set after the start: the finish rewrites it
        w.close()
    elif kind == "change_in_place":       # killed by LBD_CRASH_AT=edit.changed
        d = lbd.open(path, mode="r+")       # (a label or a view is written completely or not at all: plan 39)
        d.labels.star = True
        d.save()
    elif kind == "empty":                 # started, nothing measured
        w = lbd.Writer(path, title=row["title"], description=row["description"])
        started(w)
        w.add_axis("time", unit="s", grows=True, label="Time")
        w.add_value("T", axes="time", unit="K", label="Temperature")
        w.start()
        killed(w)
    elif kind == "variable":              # a variable sweep: 3 rows whole, the 4th half written
        w = lbd.Writer(path, title=row["title"], description=row["description"])
        started(w)
        w.add_group("scan")
        w.add_axis("power", group="scan", unit="dBm", label="Power")
        w.add_axis("freq", group="scan", unit="Hz", label="Frequency")
        w.add_value("S21", axes=["power", "freq"], dtype="complex128")
        w.add_value("Q", axes="power", label="Quality factor")
        for k, p in enumerate([-40.0, -30.0, -20.0, -10.0]):
            f0 = 7e9 - 1e6 * k
            f = np.linspace(f0 - 3e6, f0 + 3e6, 10 + 2 * k)
            s21 = 1 - 0.8 / (1 + 2j * (f - f0) / 0.6e6)
            i = w.write(power=p)
            last = k == 3
            for j in range(len(f) // 2 if last else len(f)):    # point by point along the row
                w.write(parent=i, freq=f[j], S21=s21[j])
            if not last:
                w.write(power=p, Q=1e4 * (1 + 0.05 * k))
        killed(w)
    else:
        sys.exit("unknown kind " + kind)
    print("not killed", flush=True)
""")


def _row(c: MockCase) -> str:
    return json.dumps({"title": f"{c.case} · {c.words}", "description": c.description(), "meta": c.meta()})


def _children(jobs: List[Tuple[str, Path, MockCase, str]]) -> None:
    """Run the children side by side (kind, the .lbd path, its row, LBD_CRASH_AT or ""); each must
    be killed. Raises, naming the file and why, if one wasn't."""
    procs = []
    for kind, path, c, crash in jobs:
        env = {k: v for k, v in os.environ.items() if k != "LBD_CRASH_AT"}
        if crash:
            env["LBD_CRASH_AT"] = crash
        procs.append((path, subprocess.Popen([sys.executable, "-c", CHILD, kind, str(path), _row(c)], env=env,
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                             encoding="utf-8", errors="replace")))
    for path, p in procs:
        out, err = p.communicate(timeout=120)
        if p.returncode != 3:                # lbd._crash.EXIT_CODE: killed where it should be
            raise RuntimeError(f"mock data: {path.name} was not made as it should be: its writer was to be killed "
                               f"(exit code 3), but it ended with {p.returncode}\n{out[-2000:]}\n{err[-2000:]}")
    for path, _ in procs:
        _settle(path)


def _settle(path: Path, seconds: float = 15) -> None:
    """Wait until a killed child's files are free: Windows releases them (and the Writer's guard)
    a moment after the process ended (as together_helpers.settle)."""
    end = time.monotonic() + seconds
    w = path.with_name(path.name + ".writing")
    while w.exists() and lbd.writing_status(w) == "measuring" and time.monotonic() < end:
        time.sleep(0.05)
    for f in (path, w):
        while f.is_file() and time.monotonic() < end:
            try:
                with open(f, "r+b"):
                    break
            except PermissionError:
                time.sleep(0.05)


def _curve(title: str = "") -> lbd.Dataset:
    rng = np.random.default_rng(27)
    d = lbd.Dataset(title=title)
    x = np.linspace(0, 1, 21)
    d.add_axis("x", x, unit="V", label="Bias")
    d.add_value("y", 1e-6 * np.tanh(4 * (x - 0.5)) + 1e-8 * rng.normal(size=x.size), axes="x", unit="A", label="Current")
    return d


def _quiet(fn, *args, **kw):
    """Call `fn`, its LBDWarnings expected (the state is made on purpose): returns (result, the warnings' texts)."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", lbd.LBDWarning)
        out = fn(*args, **kw)
    return out, [str(w.message) for w in caught if issubclass(w.category, lbd.LBDWarning)]


# ---- Broken/while-measuring/ -------------------------------------------------


def write_while_measuring(folder: Path) -> List[MockCase]:
    """The states a measurement, a save or a change in place leaves a file in."""
    folder.mkdir(parents=True, exist_ok=True)
    cases: List[MockCase] = []

    def case(name: str, cid: str, words: str, tests: str, expect: str, message: List[str]) -> MockCase:
        c = MockCase(folder / name, cid, words, tests, expect, WHILE, message)
        cases.append(c)
        return c

    stopped = case("stopped before finishing.lbd.writing", "W1", "stopped before finishing",
                   "A measurement whose program was killed halfway (6 of 12 points), so its .writing file stopped.",
                   "recover", [W_STOPPED])
    finishing = case("killed while finishing.lbd.writing", "W2", "killed while finishing",
                     "A measurement killed while its Writer rewrote the description at the finish "
                     "(writer.finish.rewritten), so HDF5 still marks the .writing file as open for writing; Recover "
                     "clears the mark.", "recover", [W_FINISHING])
    marked = case("killed while changed in place.lbd", "W3", "killed while changed in place",
                  "A finished file whose program was killed while it had it open to change it (edit.changed), so "
                  "HDF5 still marks it as open for writing and every reader refuses it; its data is intact.",
                  "repair", [W_CHANGED, "Repair"])
    rescue = case("failed save.lbd.rescue", "W4", "the rescue file of a failed save",
                  "The rescue file a save leaves when the data can't make a valid file (a value whose shape no "
                  "longer matches its axis): everything given, kept as it was.", "recover", [W_RESCUE])
    original = case("changed while open.lbd", "W5", "the original of a save that kept both",
                    "A file changed by another program after a script loaded it; the script's save kept both: this "
                    "one, and its save beside it as 'changed while open (2).lbd'.", "read", [])
    both = case("changed while open (2).lbd", "W6", "a save over a changed file, kept as (2)",
                "The script's save over a file changed since it was loaded: saved beside it, the original kept.",
                "read", [W_KEPT_BOTH])
    read_only = case("read only.lbd", "W7", "a read-only file",
                     "A read-only file: it reads and draws; a change in place (a label, a saved view) or a save over "
                     "it is refused, and the file stays as it was.", "read",
                     [f"couldn't write read only.lbd: {W_READ_ONLY}"])
    elsewhere = case("from another computer.lbd.writing", "W8", "from another computer, its heartbeat old",
                     f"A .writing file and its heartbeat copied as a sync tool brings them from {OTHER_COMPUTER}, the "
                     "heartbeat not changing: 'Measuring on' at first, 'No sign from' once it stays silent; Recover "
                     "makes a copy and keeps both.", "recover", [W_NO_SIGN, W_ELSEWHERE])
    empty = case("nothing measured yet.lbd.writing", "W9", "an empty .writing, nothing measured yet",
                 "A measurement killed right after it started, before its first point: there is nothing to recover, "
                 "and the file can be deleted.", "refuse", [W_NOTHING])
    variable = case("variable sweep stopped mid-row.lbd.writing", "W10", "a variable sweep stopped in the middle of a row",
                    "A variable sweep (an axis group) killed while writing its fourth row point by point: 3 rows "
                    "whole, the fourth half, its fit not written.", "recover", [W_STOPPED])

    # the finished file a child changes in place (a Writer's file: the format a kill there marks)
    w = lbd.Writer(marked.path, title=f"{marked.case} · {marked.words}", description=marked.description())
    w.meta = {"mock": marked.meta()}
    w.add_axis("x", np.linspace(0, 1, 8), unit="V", label="Bias")
    w.add_value("y", axes="x", unit="A", label="Current")
    for i in range(8):
        w.write(x=i, y=1e-6 * i / 7)
    w.close()

    beat_tmp = folder / "_from another computer"      # measured here, then copied as from elsewhere
    beat_tmp.mkdir()
    _children([("stopped", stopped.path.with_suffix(""), stopped, ""),
               ("finishing", finishing.path.with_suffix(""), finishing, "writer.finish.rewritten"),
               ("change_in_place", marked.path, marked, "edit.changed"),
               ("stopped", beat_tmp / elsewhere.path.with_suffix("").name, elsewhere, ""),
               ("empty", empty.path.with_suffix(""), empty, ""),
               ("variable", variable.path.with_suffix(""), variable, "")])
    if not lbd.writer.marked(marked.path):
        raise RuntimeError(f"mock data: {marked.path.name} should carry HDF5's open-for-writing mark, but doesn't")
    _copy_as_synced(beat_tmp / elsewhere.path.name, elsewhere.path)
    shutil.rmtree(beat_tmp)

    # the rescue file: a save whose value no longer fits its axis
    d = _curve(f"{rescue.case} · {rescue.words}")
    d.description = rescue.description()
    d.meta = {"mock": rescue.meta()}
    d.values["y"].data = np.ones(5)
    target = rescue.path.with_name(rescue.path.name[: -len(".rescue")])
    try:
        d.save(target)
    except lbd.LBDError as e:
        if W_RESCUE not in str(e):
            raise
    else:
        raise RuntimeError(f"mock data: saving {target.name} should have failed and left {rescue.path.name}")
    if not rescue.path.is_file():
        raise RuntimeError(f"mock data: the failed save left no {rescue.path.name}")

    # a save over a file changed since it was loaded: both kept
    _curve().save(original.path)
    loaded = lbd.load(original.path)
    time.sleep(0.01)                                  # the file's time moves on, also on a coarse clock
    lbd.set_labels(original.path, tags=["changed by another program"])
    loaded.title = "saved by the script"
    report, said = _quiet(loaded.save, original.path)
    if Path(report) != both.path or not any(W_KEPT_BOTH in s for s in said):
        raise RuntimeError(f"mock data: the save over {original.path.name} should have kept both as "
                           f"{both.path.name}, but wrote {Path(report).name} ({said})")
    stamp(original)
    stamp(both)

    # a read-only file
    _curve().save(read_only.path)
    stamp(read_only)
    os.chmod(read_only.path, stat.S_IREAD)

    _readme(folder, cases)
    return cases


def _copy_as_synced(src: Path, dest: Path) -> None:
    """The .writing file and its heartbeat, copied as a sync tool brings them from another computer
    (as mock_live.copy_as_synced): no lock travels; the heartbeat names OTHER_COMPUTER, its last
    beat long ago, and its file time that old too."""
    shutil.copyfile(src, dest)
    beat_src, beat = lbd.live.live_path(src), lbd.live.live_path(dest)
    content = json.loads(beat_src.read_text(encoding="utf-8"))
    content.update(computer=OTHER_COMPUTER, process=1, started=OLD_BEAT, updated=OLD_BEAT)
    beat.write_text(json.dumps(content), encoding="utf-8")
    for f in (dest, beat):
        os.utime(f, (OLD_BEAT_EPOCH, OLD_BEAT_EPOCH))


# ---- Broken/limits/ ----------------------------------------------------------

BIG_KEY = "trace"
BIG = np.linspace(0.0, 1.0, 100_000)                  # 800 KB: over the 64 KB a metadata entry holds now
UNDER = np.linspace(0.0, 1.0, 7_999)                  # 63 992 bytes + the key: just under 64 000


def write_limits(folder: Path) -> List[MockCase]:
    """Files at LBD's limits: metadata around 64 KB, a recovered file, a fully valid format 3.0 file,
    what a save left out."""
    folder.mkdir(parents=True, exist_ok=True)
    cases: List[MockCase] = []

    def case(name: str, cid: str, words: str, tests: str, expect: str = "read") -> MockCase:
        c = MockCase(folder / name, cid, words, tests, expect, LIMITS)
        cases.append(c)
        return c

    over = case("metadata over 64 KB from an older writer.lbd", "L1", "metadata over 64 KB, from an older writer",
                "A metadata entry of 800 KB (100 000 numbers), stored as an older writer stored it (HDF5's dense "
                "attribute storage, as Julia did before plan 26): read whole, and kept whole on save.")
    recovered = case("recovered by this program.lbd", "L2", "a recovered file, with recovered_by",
                     "A measurement killed halfway and then recovered: its writer stays the program that measured, "
                     "and recovered_by names the program that recovered it.")
    valid = case("categories and data points, all valid.lbd", "L3", "a format 3.0 file, all valid",
                 "Format 3.0 with categories, named positions and data points of a shape, all valid: the healthy "
                 "counterpart of the broken ones in Broken/format/.")
    left_out = case("what a save left out.lbd", "L4", "what a save left out, in /extra/not_saved",
                    "A save that left out a metadata entry grown past 64 KB after it was set: the rest saved, and "
                    "the entry's text kept whole in the file's /extra/not_saved.")
    under = case("metadata just under 64 KB.lbd", "L5", "metadata just under 64 KB",
                 "A metadata entry of 63 997 bytes (its key and 7 999 numbers), just under the 64 KB one holds: "
                 "saved and read as any other.")

    # L1: saved by lbd, then its metadata group made again as HDF5.jl made it, with the large entry
    d = _curve()
    d.meta = {"T_mK": 12.0}
    d.save(over.path)
    with h5py.File(over.path, "r+") as f:
        attrs = dict(f["meta"].attrs)
        del f["meta"]
        g = f.create_group("meta", track_order=True)      # an object header that holds large attributes
        for k, v in attrs.items():
            g.attrs[k] = v
        g.attrs[BIG_KEY] = BIG

    # L2: killed halfway in a child, then recovered here
    _children([("log", recovered.path, recovered, "")])
    made = lbd.recover(recovered.path.with_name(recovered.path.name + ".writing"))
    if Path(made) != recovered.path:
        raise RuntimeError(f"mock data: recovering {recovered.path.name}.writing made {Path(made).name}")

    # L3: categories, named positions (elements) and data points of a shape, format 3.0
    rng = np.random.default_rng(27)
    d = lbd.Dataset()
    d.add_axis("amp", np.linspace(0, 0.5, 6), unit="V", label="Drive amplitude")
    d.add_axis("state", [0.0, 1.0], label="Prepared state", elements=["ground", "excited"])
    d.add_axis("shot", np.arange(8.0), label="Shot")
    d.add_value("called", rng.integers(0, 2, (6, 2, 8)).astype(float), axes=["amp", "state", "shot"],
                label="State called", categories=["ground", "excited"])
    theta = np.pi * np.linspace(0, 0.5, 6) / 0.25
    d.add_value("bloch", np.stack([np.sin(theta), np.zeros(6), np.cos(theta)], axis=1), axes="amp", shape=(3,),
                elements=["x", "y", "z"], label="Bloch vector")
    d.add_value("cov", np.tile(np.array([[1.0, 0.1], [0.1, 0.9]]) * 1e-8, (6, 1, 1)), axes="amp", shape=(2, 2),
                elements=[["I", "Q"], ["I", "Q"]], unit="V^2", label="Covariance", point_labels=["row", "column"])
    d.save(valid.path)

    # L4: an entry grown by hand after it was set: the save leaves it out, its text in /extra/not_saved
    d = _curve()
    d.meta["vec"] = [0.5]
    d.meta["vec"].extend([0.25] * 9999)
    report, said = _quiet(d.save, left_out.path)
    if [i.where for i in report.left_out] != ["meta/vec"] or not any("/extra/not_saved" in s for s in said):
        raise RuntimeError(f"mock data: the save of {left_out.path.name} should have left out meta/vec, "
                           f"keeping it in /extra/not_saved ({said})")

    # L5: just under the limit
    d = _curve()
    d.meta = {BIG_KEY: UNDER}
    d.save(under.path)

    for c in cases:
        stamp(c)
    _readme(folder, cases)
    return cases


# ---- both ----------------------------------------------------------------------

DO = {"read": "read", "warn": "warn", "refuse": "refuse", "repair": "Repair", "recover": "Recover"}


def _readme(folder: Path, cases: List[MockCase]) -> None:
    """README.txt: a line per file, what is wrong and what LBD should do."""
    lines = [f"{folder.name}/ of the mock data (plan 27): what each file tests, and what LBD should do with it.", ""]
    for c in cases:
        said = ("; " + " / ".join(f'"{m}"' for m in c.message)) if c.message else ""
        lines.append(f"{c.path.name}  [{c.case}] {c.tests} LBD should: {DO[c.expect]}{said}.")
    if any(c.path.name == "read only.lbd" for c in cases):
        lines += ["", ("read only.lbd is read-only: to delete this folder, take that away first (Windows: the "
                       "file's Properties; elsewhere chmod u+w).")]
    (folder / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_all(folder: Path) -> List[MockCase]:
    """Write Broken/while-measuring/ and Broken/limits/ into `folder` (the mock data's top folder);
    their rows."""
    broken = Path(folder) / "Broken"
    return write_while_measuring(broken / WHILE) + write_limits(broken / LIMITS)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    for c in write_all(ap.parse_args().folder):
        print(f"{c.case:4} {c.expect:8} {c.path}")
