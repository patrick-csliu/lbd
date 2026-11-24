"""A read-only file (spec §7.1; the words: tests/crosslang/README.md, "File safety"), every
language: saving over it, or changing its labels in place, is refused with "couldn't write
f.lbd: it is read-only. Nothing was replaced." and the file is as it was.

Read-only: the Windows read-only attribute, elsewhere the file's write permission taken away
(`os.chmod`; both are what `stat.S_IREAD` does). Run as root on Linux, chmod doesn't stop a
write: the test is skipped then.

A full disk is not faked here: every language judges it by the disk's real free room after a
failed write, and nothing cheap makes that small for a child of MATLAB or Julia (a file size
limit, RLIMIT_FSIZE, fails the write with "file too large", not a full disk). Each language's
own suite fakes the free room in-process; across languages it is a hand check (a nearly full
USB stick).
"""

from __future__ import annotations

import os
import stat
import sys

import lbd
import pytest

from together_helpers import ALL, Y, need, output, ran, run, writer_file

WORDS = "couldn't write f.lbd: it is read-only. Nothing was replaced."
# Product bug (plan 24, found by lane E): an in-place change of a read-only file (set_labels,
# open "r+") doesn't say "read-only" in any language. Python says "another program holds it, or
# this user may not read it (permission denied). Try again once it is released" (wrong: nobody
# holds it, and trying again never helps); MATLAB and Julia pass on HDF5's own "unable to
# open/access" error. The file itself is kept whole. A save over it says the words.
IN_PLACE_BUG = pytest.mark.xfail(strict=True, reason="an in-place change of a read-only file doesn't say "
                                 "'it is read-only' (Python: 'another program holds it'; MATLAB, Julia: HDF5's error)")
STEPS = ["save", pytest.param("edit", marks=IN_PLACE_BUG), pytest.param("edit_open", marks=IN_PLACE_BUG)]


STEP_IDS = ["save", "edit", "edit_open"]


@pytest.fixture(scope="module")
def refused(tmp_path_factory):
    """Each language's try at each step on a read-only file, run once for both tests below:
    {(lang, step): (the finished child, the file's bytes before, the file, the folder after)}."""
    done = {}

    def attempt(lang, step):
        if (lang, step) not in done:
            folder = tmp_path_factory.mktemp(f"{lang}-{step}")
            p = writer_file(folder / "f.lbd")
            os.chmod(p, stat.S_IREAD)
            try:
                if sys.platform != "win32" and os.access(p, os.W_OK):
                    pytest.skip("run as root: a read-only permission doesn't stop a write")
                before = p.read_bytes()
                r = run(lang, step, folder)
                done[(lang, step)] = (r, before, p, sorted(q.name for q in folder.iterdir()))
            finally:
                os.chmod(p, stat.S_IREAD | stat.S_IWRITE)            # so the test folder can be removed
        return done[(lang, step)]

    return attempt


@pytest.mark.parametrize("step", STEP_IDS)
@pytest.mark.parametrize("lang", ALL)
def test_a_read_only_file_is_kept_whole(refused, lang, step):
    need(lang)
    r, before, p, after = refused(lang, step)
    assert not ran(r), f"{lang} {step} wrote a read-only file\n{output(r)}"
    assert p.read_bytes() == before                                # nothing lost, nothing changed
    d = lbd.load(p)
    assert (d.title, sorted(d.labels.tags), list(d["y"].data)) == ("prepared", ["old"], Y)
    assert after == ["f.lbd"]                                      # no copy, no temporary file left


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("lang", ALL)
def test_a_read_only_file_is_refused_with_the_words(refused, lang, step):
    need(lang)
    r = refused(lang, step)[0]
    assert WORDS in " ".join((r.stdout + r.stderr).split()), output(r)
