"""Killed in one language, read or repaired in every language (plan 24, spec §7, §7.1).

A child of the writing language is killed at a named step (`LBD_CRASH_AT`). Then each
language, on its own copy of what was left, loads every file, or recovers it first (a stopped
`.writing` file; a finished file with HDF5's "open for writing" mark). Every language must get
the same data, labels and id, and nothing may be gone for good except a `.writing` file that
was recovered (with its heartbeat).

The matrix, kept affordable (a MATLAB or Julia child takes 10-20 s to start):

- Python is killed at every step (22 cases: the 14 names, the finish with and without
  `finish_on_copy`, the in-place edit by `set_labels` and by `open(mode="r+")`, a save that
  replaces measured data (`overwrite`) and a write over a measured point in a file opened
  `r+` with overwrite (`edit_data`), plan 31).
- MATLAB and Julia are killed at one step of each kind of work (`KILLED_BY_EACH`): the risky
  finish rewrite, the finish on a copy, a save, an in-place edit, a recover, a repair, a save
  over measured data and a write over a measured point. Each
  of them is killed at every step in its own suite (test_lbd.m, file_safety.jl) and read there
  by itself; here the other languages read what it left.
- Every case is read by every language, so each language repairs files the others left.

Files the step works on (to save, edit, recover or repair) are made in Python beforehand.

A step that changes measured data on purpose (`overwrite`, `edit_data`) leaves either the old
data, or the new data with the file's `edited` note naming `values/y`; the old data may carry
the note too (killed at `edit.noted`: the note is written before the data). Every note left is
complete JSON (read raw, after each language's check).
"""

from __future__ import annotations

import time

import pytest

from together_helpers import (ALL, LANGS, Y, Y_NEW, checked, copy_case, edited_notes, marked_file, names, need,
                              output, ran, run, saved_file, scratch_root, settle, stopped_file, writer_file)

# (kind, crash point, finish_on_copy, description set after the start, does the child die there)
CASES = {
    "writer.started": ("writer", "writer.started", "0", "1", True),
    "writer.finish.reopened": ("writer", "writer.finish.reopened", "0", "1", True),
    "writer.finish.rewritten": ("writer", "writer.finish.rewritten", "0", "1", True),
    "writer.finish.renamed": ("writer", "writer.finish.renamed", "0", "1", True),
    "on_copy.copied": ("writer", "writer.finish.copied", "1", "1", True),
    "on_copy.rewritten": ("writer", "writer.finish.rewritten", "1", "1", True),
    "on_copy.renamed": ("writer", "writer.finish.renamed", "1", "1", True),
    "unchanged.reopened": ("writer", "writer.finish.reopened", "0", "0", False),   # nothing to rewrite: never reopened
    "save.tmp_written": ("save", "save.tmp_written", "0", "0", True),
    "save.renamed": ("save", "save.renamed", "0", "0", True),
    "edit.opened": ("edit", "edit.opened", "0", "0", True),
    "edit.changed": ("edit", "edit.changed", "0", "0", True),
    "edit_open.changed": ("edit_open", "edit.changed", "0", "0", True),
    "recover.copied": ("recover", "recover.copied", "0", "0", True),
    "recover.saved": ("recover", "recover.saved", "0", "0", True),
    "repair.copied": ("repair", "repair.copied", "0", "0", True),
    "repair.cleared": ("repair", "repair.cleared", "0", "0", True),
    "overwrite.tmp_written": ("overwrite", "save.tmp_written", "0", "0", True),
    "overwrite.renamed": ("overwrite", "save.renamed", "0", "0", True),
    "edit_data.opened": ("edit_data", "edit.opened", "0", "0", True),
    "edit_data.noted": ("edit_data", "edit.noted", "0", "0", True),
    "edit_data.changed": ("edit_data", "edit.changed", "0", "0", True),
}
KILLED_BY_EACH = ["writer.finish.rewritten", "on_copy.copied", "save.tmp_written", "edit.changed",
                  "recover.saved", "repair.cleared", "overwrite.renamed", "edit_data.noted"]
KILLED_BY = {lang: list(CASES) if lang == "python" else KILLED_BY_EACH for lang in ALL}
MATRIX = [(lang, case) for lang in ALL for case in KILLED_BY[lang]]
# Crash points a language's module doesn't have yet (the child runs to its end instead of dying
# there). Strict: the test fails once the point exists, so this list is kept true.
NO_CRASH_POINT = {
    ("python", "edit_data.opened"): "Python's lbd.open(mode='r+') has no crash point edit.opened "
                                    "(MATLAB's and Julia's open have one)",
    ("python", "edit_data.changed"): "Python's OnDisk.__setitem__ has no crash point edit.changed after "
                                     "writing the data (MATLAB's parenAssign and Julia's setindex! have one)",
}
PARAMS = [pytest.param(lang, case, id=f"{lang}-{case}",
                       marks=[pytest.mark.xfail(strict=True, reason=NO_CRASH_POINT[(lang, case)])]
                       if (lang, case) in NO_CRASH_POINT else [])
          for lang, case in MATRIX]


def prepare(kind, folder):
    """The file the step works on, and its id (None: the step makes the file)."""
    p = folder / "f.lbd"
    if kind in ("save", "overwrite"):
        return lbd_id(saved_file(p))
    if kind in ("edit", "edit_open", "edit_data"):
        return lbd_id(writer_file(p))
    if kind == "recover":
        return stopped_file(p)[1]
    if kind == "repair":
        return marked_file(p)[1]
    return None


def lbd_id(path):
    import lbd

    return lbd.info(path).id


@pytest.fixture(scope="module")
def matrix(tmp_path_factory):
    """Every kill of MATRIX (for the languages installed here), then every language's check.
    {(writer, case): {"id", "killed", "child", "left", checker: {"answers", "after"}}}."""
    root = scratch_root(tmp_path_factory, "kills")
    kills = root / "killed"
    kills.mkdir()
    out, started = {}, time.monotonic()
    for lang, case in MATRIX:
        if lang not in LANGS:
            continue
        kind, point, copy, change, _ = CASES[case]
        folder = kills / f"{lang}-{case}"
        folder.mkdir()
        ident = prepare(kind, folder)
        r = run(lang, kind, folder, crash_at=point, env={"LBD_TEST_COPY": copy, "LBD_TEST_CHANGE": change})
        settle(folder)
        out[(lang, case)] = {"id": ident, "killed": not ran(r), "child": output(r), "left": names(folder)}
    for checker in LANGS:
        mine = root / f"read-by-{checker}"
        copy_case(kills, mine)
        answers = checked(checker, mine)
        for (lang, case), res in out.items():
            name = f"{lang}-{case}"
            res[checker] = {"answers": answers[name], "after": names(mine / name),
                            "notes": edited_notes(mine / name)}
    print(f"\n{len(out)} kills, read by {len(LANGS)} languages, in {time.monotonic() - started:.0f} s")
    return out


@pytest.mark.parametrize("writer,case", PARAMS)
def test_killed_in_one_language_read_or_repaired_in_every_language(matrix, writer, case):
    need(writer)
    kind, point, _, _, dies = CASES[case]
    res = matrix[(writer, case)]
    assert res["killed"] == dies, f"{writer} child at {point}: expected {'a kill' if dies else 'no kill'}\n{res['child']}"
    may_be_empty = point == "writer.started"          # killed before anything was written
    seen = {}                                         # file -> (checker, answer), to compare languages
    for checker in LANGS:
        answers, after = res[checker]["answers"], res[checker]["after"]
        what = f"{writer} killed at {case}, read by {checker}"
        full = 0
        for name, a in answers.items():
            if a["how"] == "error":
                assert may_be_empty and "nothing to recover" in a["error"], f"{what}: {name}: {a['error']}"
                continue
            if may_be_empty and all(v is None for v in a["y"]):
                continue
            if kind in ("overwrite", "edit_data"):          # changes measured data on purpose (plan 31)
                assert a["y"] in (Y, Y_NEW), f"{what}: {name} holds y = {a['y']}"
                # the new data with its note; the old data without one, or with it (edit.noted)
                allowed = [[["values/y"]]] if a["y"] == Y_NEW else [[], [["values/y"]]]
                assert a["edited"] in allowed, f"{what}: {name} holds y = {a['y']} and the edits {a['edited']}"
            else:
                assert a["y"] == Y, f"{what}: {name} holds y = {a['y']}"
                assert a["edited"] == [], f"{what}: {name} notes edits {a['edited']}"
            full += 1
            assert a["tags"] == (["together"] if kind == "writer" else ["old"]), f"{what}: {name} tags {a['tags']}"
            if res["id"] is not None:
                assert a["id"] == res["id"], f"{what}: {name} has the id {a['id']}, not the file's {res['id']}"
            if name in seen:
                other, b = seen[name]
                same = {k: a[k] for k in ("file", "y", "id", "tags", "star", "title", "edited")}
                assert same == {k: b[k] for k in same}, f"{what}: {name} reads differently in {other}: {b}"
            else:
                seen[name] = (checker, a)
        assert full or may_be_empty, f"{what}: no file holds the data; left: {res['left']}; answers {answers}"
        assert_nothing_lost(what, res["left"], after, answers)
        for name, note in res[checker]["notes"].items():
            assert note in ("list", "none"), f"{what}: {name}'s edited note is {note}"
    ids = {a["id"] for _, a in seen.values()}
    assert len(ids) <= 1, f"{writer} killed at {case}: one measurement, but the ids {ids}"


def assert_nothing_lost(what, left, after, answers):
    """Every file the kill left is still there after the check, except a `.writing` file that was
    recovered into an `.lbd` file (its heartbeat and an unfinished `.finishing` copy go with it)."""
    recovered = {name[: -len(".writing")] for name, a in answers.items()
                 if name.endswith(".writing") and a["how"] == "recovered" and a["file"] in after}
    for name in set(left) - set(after):
        base = next((b for b in recovered if name in (b + ".writing", b + ".live", b + ".finishing")), None)
        assert base, f"{what}: {name} is gone (left after the kill: {left}; after the check: {after})"
