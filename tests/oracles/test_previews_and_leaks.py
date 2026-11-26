"""Class C6 of check 2: something meant for one place must not leak into another. A file's saved
figure view (`/plot`: title, labels, annotations, limits, ticks, curve looks, options) and its
style are for the Figure page, exports and `lp.plot`. Explore takes only the data choices of its
first view (F-615), and so does the Library's preview, which "belongs to Explore" (the user's
decision on F-1001 / F-1300, 2026-11-25): it never draws annotations.

Each file is compared with its "data twin": the same file with the saved view cut to those data
choices and no style (helpers.data_twin). A route that may use only the data choices draws both
the same, pixel for pixel. The loud fixtures make a leak easy to see: a red band over half the
plot, magenta curves, a 30 pt font.
"""

from __future__ import annotations

import json

import pytest

import fixtures
from helpers import FIRST_VIEW_KEYS, cases, copy_to, data_twin, loud_share, programmer_text, same_picture, saved_view, wait_for

SAVED = fixtures.ids("saved_view", without=("numbers",))
# Today's preview draws the whole saved view (F-1300); one with a mark can't be drawn at all
# (F-1001: "Cannot access local variable 'name' …"). Measured on dev 3224ec6.
PREVIEW_FAILS = {fid: "F-1001" for fid in ("R02", "R02c", "R04", "R05", "R13", "R14")}
PREVIEW_LEAKS = {**{fid: "F-1300" for fid in ("R01", "R01p", "R01c", "R06", "R11", "R11b", "R12", "R16", "R16s",
                                             "R16b", "R17", "poison-curve", "poison-heatmap", "poison-scatter")},
                 **PREVIEW_FAILS}


def automatic_preview(viewer, path):
    """The Library's automatic picture of a file (WebP bytes), or the answer that says why not."""
    def answer():
        r = viewer.get("/api/library/preview", params={"path": str(path)})
        assert r.status_code == 200, r.text
        if r.headers["content-type"] == "image/webp":
            return r.content
        return None if r.json()["state"] == "drawing" else r.json()
    return wait_for(answer, timeout=60)


def chosen_preview(viewer, path, spec):
    """Explore's "Library preview": one panel showing `spec` becomes the file's picture."""
    r = viewer.post("/api/library/preview/choose", json={
        "path": str(path), "panels": [{"spec": spec, "settings": {}, "view": None}], "grid": [1, 1]})
    if r.status_code != 200:
        return r.json()
    return viewer.get("/api/library/preview", params={"path": str(path)}).content


@pytest.mark.parametrize("fid", cases(SAVED, PREVIEW_FAILS))
def test_every_file_gets_a_preview(viewer, files, fid):
    """C12.1: a valid file gets a Library picture, not an error. Caught F-1001: every file whose
    saved view has a mark failed with a programmer's text (28 of 308 corpus files)."""
    got = automatic_preview(viewer, files[fid])
    assert isinstance(got, bytes), f"no picture: {got}"


@pytest.mark.parametrize("fid", cases(SAVED, PREVIEW_LEAKS))
def test_the_preview_draws_the_first_view_only(viewer, files, scratch, fid):
    """C6.1: the automatic preview is the same picture as its data twin's. Caught lead L1 /
    F-1300: the loud files' previews were 44–49 % red (the saved band), R01's showed its band and
    line, stacked bars and matrix row sums their options."""
    mine = automatic_preview(viewer, files[fid])
    twin = automatic_preview(viewer, data_twin(files[fid], scratch))
    assert isinstance(mine, bytes) and isinstance(twin, bytes), f"no picture: {mine if not isinstance(mine, bytes) else twin}"
    problem = same_picture(mine, twin)
    assert problem is None, f"the preview differs from its data twin's: {problem}; loud pixels {loud_share(mine)}"


@pytest.mark.parametrize("fid", cases(fixtures.ids("loud"), {fid: "F-1300" for fid in ("poison-curve", "poison-heatmap",
                                                                                     "poison-scatter")}))
def test_a_chosen_preview_draws_the_first_view_only(viewer, files, scratch, fid):
    """C6.1: the picture chosen in Explore ("Library preview") is that of Explore's panel, so the
    same as its data twin's. Caught F-1300: the chosen picture drew the saved band too, and failed
    for every file with a mark (422 with F-1001's text)."""
    first = {k: v for k, v in saved_view(files[fid]).items() if k in FIRST_VIEW_KEYS}
    # copies: choosing a picture changes the file's preview for the other oracles
    mine = chosen_preview(viewer, copy_to(files[fid], scratch), first)
    twin = chosen_preview(viewer, data_twin(files[fid], scratch), first)
    assert isinstance(mine, bytes) and isinstance(twin, bytes), f"no picture: {mine if not isinstance(mine, bytes) else twin}"
    problem = same_picture(mine, twin)
    assert problem is None, f"the chosen preview differs from its data twin's: {problem}; loud pixels {loud_share(mine)}"


def explore_answers(viewer, path, spec):
    """Everything Explore answers for a file with this first view: the panel, its picture, the
    cursors at the centre and (maps) the contrast histogram. Timings and ids left out."""
    r = viewer.post("/api/explore", json={"path": str(path), "spec": spec, "width": 600, "height": 400, "dpr": 1})
    assert r.status_code == 200, r.text
    opened = r.json()
    sid = opened.pop("session")
    out = {"open": opened}
    picture = viewer.post(f"/api/explore/{sid}/render", json={"settings": {}, "format": "png"})
    assert picture.status_code == 200, picture.text
    frame = json.loads(picture.headers["X-LBD-Frame"])
    out["frame"] = {k: v for k, v in frame.items() if k not in ("ms", "session")}
    out["picture"] = picture.content
    (x0, x1), (y0, y1) = opened["full"]
    cursors = viewer.post(f"/api/explore/{sid}/cursors", json={
        "cursors": [{"x": (x0 + x1) / 2, "y": (y0 + y1) / 2}], "xlim": [x0, x1], "ylim": [y0, y1], "width": 600, "height": 400})
    out["cursors"] = cursors.json() if cursors.status_code == 200 else cursors.status_code
    if opened["kind"] == "heatmap":
        out["histogram"] = viewer.post(f"/api/explore/{sid}/histogram", json={"settings": {}}).json()
    viewer.delete(f"/api/explore/{sid}")
    return out


def without_names(obj, *names):
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    for n in names:
        text = text.replace(n, "§")
    return json.loads(text)


@pytest.mark.parametrize("fid", cases(SAVED, {"R05": "F-1002"}))
def test_explore_takes_the_first_view_only(viewer, files, scratch, fid):
    """C6.1 / C6.2: Explore answers the same for a file and its data twin: the panel, the
    picture byte for byte, cursors and the contrast histogram. Guards F-615's fix (Explore drew
    the saved annotations and labels); check 2 found it holding on 17 files × 9 routes, after the
    same oracle had caught the preview's leak (L1)."""
    twin = data_twin(files[fid], scratch)
    first = {k: v for k, v in saved_view(files[fid]).items() if k in FIRST_VIEW_KEYS}
    for spec in ({}, first):
        mine, theirs = explore_answers(viewer, files[fid], spec), explore_answers(viewer, twin, spec)
        assert mine.pop("picture") == theirs.pop("picture"), f"Explore's picture differs from its data twin's (spec {spec})"
        # The notes may differ: those about the file itself (a newer LBD's settings, its preset's
        # name) are said of it and not of its twin. They never change what is drawn.
        notes = mine["open"].pop("warnings"), theirs["open"].pop("warnings")
        names = (files[fid].stem, twin.stem, files[fid].name, twin.name)
        assert without_names(mine, *names) == without_names(theirs, *names)
        assert not programmer_text(notes[0])
