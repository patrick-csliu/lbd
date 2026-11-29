"""Two programs on one computer at the same file (plan 24, spec §7, §7.1), every language.

a. LBD Viewer copies a file, changes the copy and swaps it in, while a script of another
   language changes the labels in place: both changes end in the file, or the viewer refuses
   with the words and writes nothing.
b. A script loads a file, LBD Viewer saves a view into it (Save view), the script saves: the
   script's save goes to `f (2).lbd` with the warning, and both are kept.
c. A Writer with mode="w" replaces `f.lbd` only at its finish: killed before, the old file is
   still there (and what it measured is in its `.writing` file).
d. A `.writing` file whose heartbeat names another computer, both files days old: `recover`
   keeps it (a copy, `f (recovered).lbd`, and a warning naming the computer), and mode="w"
   refuses to replace it, with the words. The files' time is never the judge.
"""

from __future__ import annotations

import json
import os
import time

import lbd
import numpy as np
import pytest

from lbd_viewer import files
from together_helpers import ALL, Y, need, output, ran, run, saved_file, stopped_file

OTHERS = [lang for lang in ALL if lang != "python"]     # a Python child is the viewer tests' own case


# ---- a. copy and swap against another language's in-place label change ----------------------

def big_file(folder):
    """Big enough that copying it takes a few progress steps."""
    d = lbd.Dataset("race")
    d.add_axis("t", np.arange(300_000.0))
    d.add_value("v", np.zeros(300_000), axes="t")
    return d.save(folder / "f.lbd")


def tag_in_place(lang, folder, tag):
    r = run(lang, "tag", folder, env={"LBD_TEST_TAG": tag})
    assert ran(r), output(r)


@pytest.mark.parametrize("lang", OTHERS)
def test_a_label_change_in_place_during_the_viewers_copy_and_swap_is_kept(tmp_path, lang):
    need(lang)
    p = big_file(tmp_path)
    ran_once = []

    def progress(done):                       # the copy is being made: the other program changes the original now
        if not ran_once:
            ran_once.append(done)
            tag_in_place(lang, tmp_path, f"from-{lang}")

    files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "from-viewer"), "copy_and_swap",
                         progress=progress)
    info = lbd.info(p)
    assert ran_once and info.title == "from-viewer"                  # the viewer's change
    assert f"from-{lang}" in info.labels.tags                         # and the other language's
    assert sorted(q.name for q in tmp_path.iterdir()) == ["f.lbd"]


@pytest.mark.parametrize("lang", OTHERS)
def test_changed_again_during_the_second_try_the_viewer_writes_nothing_and_says_so(tmp_path, lang):
    need(lang)
    p = big_file(tmp_path)
    tries = []

    def progress(done):                       # every copy meets a new change of the original
        if done == 1.0:
            tries.append(done)
            tag_in_place(lang, tmp_path, f"{lang}-{len(tries)}")

    with pytest.raises(files.DataEditError, match="was changed by another program while this was saved; "
                                                  "nothing was written. Try again."):
        files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "from-viewer"), "copy_and_swap",
                             progress=progress)
    info = lbd.info(p)
    assert len(tries) == 2 and info.title == "race"                   # nothing of the viewer's edit
    assert {f"{lang}-1", f"{lang}-2"} <= set(info.labels.tags)        # every change of the other program
    assert sorted(q.name for q in tmp_path.iterdir()) == ["f.lbd"]


# ---- b. a script's save after the viewer's Save view ----------------------------------------

@pytest.fixture()
def viewer(tmp_path, monkeypatch):
    """LBD Viewer's API (no browser), with its own settings and no question to GitHub."""
    from fastapi.testclient import TestClient

    from lbd_viewer import updates
    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    monkeypatch.setenv("LBD_RUNTIME_DIR", str(tmp_path / "runtime"))

    def offline(timeout=updates.TIMEOUT):
        raise updates.CheckError("no connection to GitHub (the tests don't ask it)")

    monkeypatch.setattr(updates, "ask_github", offline)
    state = AppState(Config(tmp_path / "config"), token="t0k")
    state.preview_processes = False
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    c.headers["X-LBD-Token"] = "t0k"
    yield c
    state.close()


@pytest.mark.parametrize("lang", ALL)
def test_a_scripts_save_after_a_save_view_keeps_both(tmp_path, viewer, lang):
    need(lang)
    folder = tmp_path / "data"
    folder.mkdir()
    p = saved_file(folder / "f.lbd")
    viewer.post("/api/roots", json={"path": str(folder)}).raise_for_status()
    child = run(lang, "save_after", folder, wait=False)
    try:
        end = time.monotonic() + 300
        while not (folder / "loaded").exists() and child.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        assert (folder / "loaded").exists(), "the script never loaded the file"
        viewer.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}}).raise_for_status()
        (folder / "go").write_text("")
        out, err = child.communicate(timeout=300)
    finally:
        child.kill()
    said = out + err
    assert child.returncode == 0 and "saved as f (2).lbd" in said, said
    assert "f.lbd changed since it was loaded" in " ".join(said.split()), said      # the warning
    assert "Both are kept" in " ".join(said.split()), said
    viewers, scripts = lbd.load(p), lbd.load(folder / "f (2).lbd")
    assert viewers.plot == {"lbd_view": 2, "kind": "curve"} and viewers.title == "prepared"   # stamped (spec §1.5)
    assert scripts.title == "saved by the script"
    assert list(viewers["y"].data) == list(scripts["y"].data) == Y


# ---- c. mode="w" killed before its finish ---------------------------------------------------

REPLACE_KILLS = [(lang, point) for lang in ALL for point in ("writer.started", "writer.finish.rewritten")]


@pytest.mark.parametrize("lang,point", REPLACE_KILLS, ids=[f"{l}-{p}" for l, p in REPLACE_KILLS])
def test_mode_w_killed_before_its_finish_leaves_the_old_file(tmp_path, lang, point):
    need(lang)
    p = saved_file(tmp_path / "f.lbd")
    old = lbd.info(p).id
    r = run(lang, "writer", tmp_path, crash_at=point,
            env={"LBD_TEST_MODE": "w", "LBD_TEST_CHANGE": "1", "LBD_TEST_COPY": "0"})
    assert not ran(r), f"{lang} at {point} was not killed\n{output(r)}"
    d = lbd.load(p)                                                   # still the old one, whole
    assert (d.id, d.title, sorted(d.labels.tags), list(d["y"].data)) == (old, "prepared", ["old"], Y)
    assert (tmp_path / "f.lbd.writing").exists()                      # the new measurement, kept beside it


# ---- d. a heartbeat naming another computer, days old ---------------------------------------

OTHER = "OTHER-LAB-PC-NOT-THIS-ONE"
DAYS_AGO = time.time() - 3 * 86400


def measured_elsewhere(folder):
    """A stopped `.writing` file whose heartbeat names another computer; both files 3 days old
    (as a sync tool may leave a measurement that runs there)."""
    writing, ident = stopped_file(folder / "f.lbd")
    beat = writing.with_name("f.lbd.live")
    beat.write_text(json.dumps({"lbd_live": 1, "computer": OTHER, "process": 4120, "program": "python lbd",
                                "started": "2026-11-20T10:00:05+08:00", "updated": "2026-11-20T10:12:35+08:00",
                                "beat_every": 30, "values": {}}), encoding="utf-8")
    for f in (writing, beat):
        os.utime(f, (DAYS_AGO, DAYS_AGO))
    return writing, ident


@pytest.mark.parametrize("lang", ALL)
def test_recover_keeps_a_file_measured_on_another_computer(tmp_path, lang):
    need(lang)
    writing, ident = measured_elsewhere(tmp_path)
    r = run(lang, "recover", tmp_path)
    assert ran(r), output(r)
    assert OTHER in r.stdout + r.stderr, output(r)                    # the warning names the computer
    assert writing.exists() and writing.with_name("f.lbd.live").exists()
    copy = lbd.load(tmp_path / "f (recovered).lbd")
    assert copy.id == ident and list(copy["y"].data) == Y
    assert not (tmp_path / "f.lbd").exists()


@pytest.mark.parametrize("lang", ALL)
def test_mode_w_refuses_a_file_measured_on_another_computer(tmp_path, lang):
    need(lang)
    writing, _ = measured_elsewhere(tmp_path)
    before = writing.read_bytes()
    r = run(lang, "writer", tmp_path, env={"LBD_TEST_MODE": "w"})
    said = " ".join((r.stdout + r.stderr).split())
    assert not ran(r), output(r)
    assert f"f.lbd.writing may be measured now on {OTHER}; it is never replaced from here." in said, output(r)
    assert writing.read_bytes() == before and writing.with_name("f.lbd.live").exists()
    assert not (tmp_path / "f.lbd").exists()
