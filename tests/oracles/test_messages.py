"""Rule 5, "nothing fails silently, and a message says what happened and what to do": every page
action on a valid file answers without a server error, and no answer carries a programmer's text;
each note is said once; no note says a call moves with the unit prefix (calls are in the file's
numbers since plan 28a).

Classes C12.1, C9.3, C9.4 and C9.6 of check 2. One sweep of the routes a page uses per file
(`route_answers`), shared by the first two oracles.
"""

from __future__ import annotations

import json
import warnings
from functools import lru_cache
from typing import List, Tuple

import matplotlib.pyplot as plt
import pytest

import fixtures
import lbd.plot as lp
from helpers import cases, first_view, programmer_text, saved_view, wait_for

ALL = list(fixtures.FILES)
SAVED = fixtures.ids("saved_view", without=("numbers",))



def texts_of(r) -> List[str]:
    """What an answer could show a user: its error, warnings, notes, reasons."""
    out: List[str] = []
    if "json" in r.headers.get("content-type", ""):
        body = r.json()

        def walk(x, key=""):
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v, k)
            elif isinstance(x, list):
                for v in x:
                    walk(v, key)
            elif isinstance(x, str) and key in ("detail", "warnings", "notes", "reason", "error", "why", "refused", "message"):
                out.append(x)
        walk(body)
    out += json.loads(r.headers.get("X-LBD-Warnings", "[]"))
    if "X-LBD-Frame" in r.headers:
        out += json.loads(r.headers["X-LBD-Frame"]).get("notes") or []
    return out


@lru_cache(maxsize=None)
def route_answers(viewer, path_text: str) -> Tuple[Tuple[str, int, Tuple[str, ...]], ...]:
    """(route, status, texts) for each route a page uses on this file: file facts, the Library's
    summary and preview, the Figure page's picture and export, the plot types offered, Explore's
    panel, picture, Save as CSV plan and a saved cut's name."""
    path = str(path_text)
    got = []

    def note(route, r):
        got.append((route, r.status_code, tuple(texts_of(r))))
        return r

    note("file", viewer.get("/api/file", params={"path": path}))
    note("library file", viewer.get("/api/library/file", params={"path": path}))
    note("figure", viewer.post("/api/render", json={"path": path}))
    note("export", viewer.post("/api/export", json={"path": path, "format": "svg"}))
    note("plot types", viewer.post("/api/kinds", json={"path": path}))
    opened = note("explore", viewer.post("/api/explore", json={"path": path, "spec": {}, "width": 600, "height": 400, "dpr": 1}))
    if opened.status_code == 200:
        sid, kind = opened.json()["session"], opened.json()["kind"]
        note("explore picture", viewer.post(f"/api/explore/{sid}/render", json={"settings": {}, "format": "png"}))
        note("explore csv", viewer.post("/api/explore/export-csv", json={"sessions": [sid]}))
        spec = opened.json()["spec"]
        cut = ({"which": "row", "index": {spec.get("y"): 0}} if kind == "heatmap" and spec.get("y")
               else {"which": "trace", "index": {}, "trace": 0})
        note("saved cut name", viewer.post(f"/api/explore/{sid}/save-cut", json=cut))
        viewer.delete(f"/api/explore/{sid}")

    def preview():
        r = viewer.get("/api/library/preview", params={"path": path})
        return r if r.headers["content-type"] != "application/json" or r.json()["state"] != "drawing" else None
    note("preview", wait_for(preview, timeout=60))
    return tuple(got)


@pytest.mark.parametrize("fid", cases(ALL, {}))
def test_no_page_action_gives_a_server_error(viewer, files, fid):
    """C12.1: a valid file never breaks a page action: no route answers 5xx. Caught F-1307 (a
    saved cut of a scatter: 500 "This is a bug")."""
    errors = [(route, status, texts) for route, status, texts in route_answers(viewer, str(files[fid])) if status >= 500]
    assert not errors, f"server errors: {errors}"


@pytest.mark.parametrize("fid", cases(ALL, {}))
def test_no_programmer_text_reaches_the_user(viewer, files, fid):
    """C9.3 (rule 5): no answer a page shows holds a programmer's text (an exception's name, a
    traceback, h5py's words, "This is a bug"). Caught F-1001's preview reason "Cannot access local
    variable 'name' …" and F-1307's "AttributeError: …"."""
    bad = [(route, t) for route, _, texts in route_answers(viewer, str(files[fid])) for t in programmer_text(texts)]
    assert not bad, f"programmer's text shown: {bad}"


@pytest.mark.parametrize("fid", cases(SAVED, {}))
def test_explore_opens_every_saved_view(viewer, files, fid):
    """C12.1 / C2.2: Explore opens a file with its saved first view (what the page sends). Caught
    F-1002: a saved slider at -1 ("the last point", as the docs say) was refused, 400 "the slider
    position -1 is outside the axis", while the Figure page and lp.plot drew it."""
    first = first_view(saved_view(files[fid]))
    r = viewer.post("/api/explore", json={"path": str(files[fid]), "spec": first, "width": 600, "height": 400, "dpr": 1})
    assert r.status_code == 200, r.text
    viewer.delete(f"/api/explore/{r.json()['session']}")


def said(fn) -> List[str]:
    """Every warning `fn()` gives (LBD's and matplotlib's)."""
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        fn()
    return [str(x.message) for x in w]


def twice(texts: List[str]) -> List[str]:
    return sorted({t for t in texts if texts.count(t) > 1})


@pytest.mark.parametrize("fid", cases(SAVED, {}))
def test_a_script_hears_each_warning_once(files, fid):
    """C9.4: `lp.plot` gives each warning once. Caught F-1004: the "newer LBD" warnings (an
    unknown saved setting; format 3.1) came twice."""
    texts = said(lambda: plt.close(lp.plot(str(files[fid]))))
    assert not twice(texts), f"said twice: {twice(texts)}"


OLDER_NOTES = ("its saved view was made by an older LBD", "its own style changes (/plot style) were made by an older LBD",
               "its complete style (/plot style_base) was made by an older LBD")


def test_an_older_lbds_view_and_style_are_said_once(viewer, files):
    """C9.4 and rule 5 for plan 28a's D3: a file whose view and styles an older LBD wrote (R18) is
    drawn without them, and `lp.plot` and the Figure page each say so once per part, in words."""
    texts = said(lambda: plt.close(lp.plot(str(files["R18"]))))
    for note in OLDER_NOTES:
        assert len([t for t in texts if note in t]) == 1, (note, texts)
    r = viewer.post("/api/render", json={"path": str(files["R18"])})
    assert r.status_code == 200, r.text
    for note in OLDER_NOTES[:1]:
        assert len([t for t in r.json()["warnings"] if note in t]) == 1, (note, r.json()["warnings"])
    assert not twice(r.json()["warnings"]), f"said twice: {twice(r.json()['warnings'])}"


@pytest.mark.parametrize("change", cases(["saved view", "log y"], {}))
def test_a_figure_page_note_is_said_once(viewer, files, change):
    """C9.4: no note shown twice, by LBD and by matplotlib. Caught F-1415: R20 (its style fixes the
    dB range to −15…1) with Log y showed LBD's "values <= 0 … not drawn" and matplotlib's
    "Attempt to set non-positive ylim on a log-scaled axis will be ignored." under it."""
    import lbd

    path = files["R20"]
    spec = saved_view(path)
    if change == "log y":
        spec["axes"] = {**spec.get("axes", {}), "yscale": "log"}
    # as the page sends it: the whole view, and the file's own style as shown
    r = viewer.post("/api/render", json={"path": str(path), "spec": spec, "style": lbd.info(path).style, "whole": True})
    assert r.status_code == 200, r.text
    notes = r.json()["warnings"]
    assert not twice(notes), f"said twice: {twice(notes)}"
    assert not [n for n in notes if n.startswith("matplotlib")], f"matplotlib's words beside LBD's: {notes}"


# The note check 2's C9.6 was about ("annotations use the units shown on the axes …"): calls were
# in the units shown, so a prefix change moved them. Since plan 28a (D1) calls are in the file's
# numbers and stay on their data whatever prefix an axis shows: no such note is needed anywhere.
PREFIX_WORDS = ("units shown on the axes", "unit prefix of")


def prefix_notes(notes: List[str]) -> List[str]:
    return [n for n in notes if any(w in n for w in PREFIX_WORDS)]


@pytest.mark.parametrize("fid", cases(fixtures.ids("calls"), {}))
def test_no_note_says_the_calls_move_with_the_prefix(viewer, files, fid):
    """C9.6 under D1: neither the Figure page nor Explore says a call may move with the unit
    prefix (calls are in the file's numbers). Check 2 caught F-1408: R01's band and line on the
    dB axis got that note ("the unit prefix of 'freq' (now GHz) …")."""
    r = viewer.post("/api/render", json={"path": str(files[fid])})
    assert r.status_code == 200, r.text
    assert not prefix_notes(r.json()["warnings"]), r.json()["warnings"]
    e = viewer.post("/api/explore", json={"path": str(files[fid]), "spec": {}, "width": 600, "height": 400, "dpr": 1})
    if e.status_code == 200:
        assert not prefix_notes(e.json()["warnings"]), e.json()["warnings"]
        viewer.delete(f"/api/explore/{e.json()['session']}")
