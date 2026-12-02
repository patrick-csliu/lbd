"""Every language and the viewer together, on one computer (plan 24, lane E).

Each language has one child script in `children/` (together.py, together.m, together.jl) that
does one step of LBD, named by a KIND (below). A test makes the files in Python,
runs a step in a child of each language (killed at a crash point with `LBD_CRASH_AT`, or racing
another program), then reads the result in every language.

Languages are found as tests/crosslang finds them: `languages/<id>/language.toml`, skipped when
the program its `[crosslang]` section requires isn't on PATH. A language found without a child
script here is skipped too, saying so: add `children/together.<ext>` and a line in `CHILD`.

The KINDs, the same in every child (`together <kind> <folder>`; the file is `<folder>/f.lbd`):

    writer      a Writer measures y = 1.5, 2.5, 3.5 on x = 1, 2, 3, tagged "together"
                (LBD_TEST_COPY=1: finish_on_copy; LBD_TEST_CHANGE=1: the description set after
                the start, so the finish rewrites it; LBD_TEST_MODE=w: mode "w", replacing)
    save        load f.lbd, change the title, save it back
    save_after  load f.lbd, make the file <folder>/loaded, wait for a file <folder>/go, change
                the title, save it back; prints "saved as <name>"
    edit        set_labels(f.lbd, star) in place
    tag         set_labels(f.lbd, tags=[LBD_TEST_TAG]) in place
    edit_open   open(f.lbd, "r+"), change the title, save in place
    overwrite   load f.lbd, change measured y[2] (from 1) to 9.5, save it back with overwrite
    edit_data   open(f.lbd, "r+", overwrite), write 9.5 over measured y[2] (from 1), close
    recover     recover(f.lbd.writing)
    repair      recover(f.lbd), a finished file with HDF5's mark
    check       <folder> holds case folders: every .lbd and .lbd.writing file in each is loaded,
                or recovered first; the answers in <case>/<language>.json (with each
                file's `edited` note as a list of each edit's `changed`)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

import lbd

HERE = Path(__file__).resolve().parent
CHILDREN = HERE / "children"
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests" / "crosslang"))
from languages import discover  # noqa: E402

Y = [1.5, 2.5, 3.5]          # the y of every file these tests make
Y_NEW = [1.5, 9.5, 3.5]      # ... after `overwrite` or `edit_data` changed its measured y[2] (from 1)
TIMEOUT = 600                # a MATLAB child on a busy computer takes a while to start


def _command(lang, kind, folder):
    if lang.id == "python":
        return [sys.executable, str(CHILDREN / "together.py"), kind, str(folder)]
    if lang.id == "julia":
        return lang.command(["julia", f"--project={lang.dir}", "--startup-file=no",
                             str(CHILDREN / "together.jl"), kind, str(folder)])
    if lang.id == "matlab":       # MATLAB reads its paths from the environment: nothing quoted
        return lang.command(["matlab", "-batch", "addpath(getenv('LBD_LANG_DIR')); addpath(getenv('LBD_TOGETHER')); "
                                                 "together(getenv('LBD_KIND'), getenv('LBD_FOLDER'))"])
    raise KeyError(lang.id)


CHILD = {"python", "matlab", "julia"}      # the languages with a child script in children/


def _available():
    """The languages to run: found and installed (LBD_TOGETHER_ONLY=python,julia: only those)."""
    only = set(filter(None, os.environ.get("LBD_TOGETHER_ONLY", "").split(",")))
    found, skipped = {}, {}
    for lang in discover():
        if not lang.section("crosslang"):
            continue
        if only and lang.id not in only:
            skipped[lang.id] = f"{lang.name}: not in LBD_TOGETHER_ONLY"
            continue
        missing = lang.missing_tool("crosslang")
        if missing:
            skipped[lang.id] = f"{lang.name}: {missing} not on PATH"
        elif lang.id not in CHILD:
            skipped[lang.id] = f"{lang.name}: no children/together.* script for it in tests/file_safety/together"
        else:
            found[lang.id] = lang
    return found, skipped


LANGS, SKIPPED = _available()
ALL = sorted(set(LANGS) | set(SKIPPED) | CHILD, key=lambda i: (LANGS[i].order if i in LANGS else 100, i))


def need(lang_id):
    """The language, or skip the test when it isn't installed here."""
    if lang_id not in LANGS:
        pytest.skip(SKIPPED.get(lang_id, f"{lang_id}: not found in languages/"))
    return LANGS[lang_id]


def run(lang_id, kind, folder, crash_at=None, env=None, timeout=TIMEOUT, wait=True):
    """Run one step in a child of that language. Returns the finished process (wait=False: the
    running one, its output in pipes)."""
    lang = LANGS[lang_id]
    e = lang.env()
    e.pop("LBD_CRASH_AT", None)
    e.update({"LBD_TOGETHER": str(CHILDREN), "LBD_KIND": kind, "LBD_FOLDER": str(folder)})
    if crash_at:
        e["LBD_CRASH_AT"] = crash_at
    e.update(env or {})
    cmd = _command(lang, kind, folder)
    if not wait:
        return subprocess.Popen(cmd, cwd=lang.dir, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace")
    return subprocess.run(cmd, cwd=lang.dir, env=e, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def ran(r):
    """The child got to its end (it prints "done")."""
    return r.returncode == 0 and "done" in r.stdout


def output(r):
    return f"exit code {r.returncode}\n--- stdout\n{r.stdout[-3000:]}\n--- stderr\n{r.stderr[-3000:]}"


def settle(folder, seconds=15):
    """Wait until a killed child's files are free: Windows releases them (and the Writer's guard)
    a moment after the process ended."""
    end = time.monotonic() + seconds
    for w in folder.glob("*.lbd.writing"):
        while lbd.writing_status(w) == "measuring" and time.monotonic() < end:
            time.sleep(0.05)
    for f in folder.iterdir():
        while f.is_file() and time.monotonic() < end:
            try:
                with open(f, "r+b"):
                    break
            except PermissionError:
                time.sleep(0.05)


def checked(lang_id, root):
    """Every case folder in `root` read (or recovered) by that language: {case: {file: answer}}."""
    r = run(lang_id, "check", root)
    assert ran(r), output(r)
    return {case.name: json.loads((case / f"{lang_id}.json").read_text(encoding="utf-8"))
            for case in sorted(q for q in root.iterdir() if q.is_dir())}


# The files the tests start from, made in Python (so every other language reads a file it didn't
# write). Each holds y = Y on x = 1, 2, 3 and the tag "old".

def saved_file(path):
    """Made by Dataset.save (HDF5's earliest format: HDF5 never marks it)."""
    d = lbd.Dataset("prepared")
    d.add_axis("x", np.array([1.0, 2.0, 3.0]))
    d.add_value("y", np.array(Y), axes="x")
    d.labels.tags.add("old")
    return d.save(path)


def writer_file(path):
    """Made by a Writer (the newer HDF5 format a kill while changing it in place leaves marked)."""
    w = lbd.Writer(path, title="prepared")
    w.add_axis("x", np.array([1.0, 2.0, 3.0]))
    w.add_value("y", axes="x")
    w.labels.tags.add("old")
    for i in (1, 2, 3):
        w.write(x=i - 1, y=i + 0.5)          # x: the index of the position
    return w.close()


def stopped_file(path):
    """A `.writing` file as a crash leaves it: stopped, everything flushed, this computer's."""
    w = lbd.Writer(path, title="prepared")
    w.add_axis("x", np.array([1.0, 2.0, 3.0]))
    w.add_value("y", axes="x")
    w.labels.tags.add("old")
    for i in (1, 2, 3):
        w.write(x=i - 1, y=i + 0.5)          # x: the index of the position
    ident = w.id
    w._abandon()
    return Path(str(path) + ".writing"), ident


def marked_file(path):
    """A finished file left with HDF5's "open for writing" mark (killed while changed in place)."""
    import broken

    writer_file(path)
    ident = lbd.info(path).id
    broken.set_superblock_flags(path, 0x01)
    return path, ident


def edited_notes(folder):
    """Each .lbd file's `edited` note in `folder`, read raw: "list" (complete JSON, a list),
    "none" (no note), or what is wrong with it. A file HDF5 can't open is left out (the
    languages' answers say what happened to it)."""
    import h5py

    out = {}
    for f in sorted(folder.glob("*.lbd")):
        try:
            with h5py.File(f, "r") as h:
                text = h.attrs.get("edited")
        except OSError:
            continue
        if text is None:
            out[f.name] = "none"
            continue
        text = text.decode() if isinstance(text, bytes) else str(text)
        try:
            out[f.name] = "list" if isinstance(json.loads(text), list) else f"not a list: {text!r}"
        except ValueError as e:
            out[f.name] = f"not complete JSON ({e}): {text!r}"
    return out


def copy_case(src, dest):
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(src, dest)


def names(folder):
    return sorted(q.name for q in folder.iterdir() if not q.name.endswith(".json"))


def scratch_root(tmp_path_factory, name):
    """A scratch folder; LBD_TOGETHER_KEEP=<dir> keeps it there to look at afterwards."""
    keep = os.environ.get("LBD_TOGETHER_KEEP")
    if keep:
        root = Path(keep) / name
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir(parents=True)
        return root
    return tmp_path_factory.mktemp(name)
