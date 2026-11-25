"""Rule 5, "nothing fails silently, and a message says what happened and what to do": every page
action on a valid file answers without a server error, and no answer carries a programmer's text;
each note is said once; the annotations' prefix warning shows exactly where it can help.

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
from helpers import FIRST_VIEW_KEYS, cases, programmer_text, saved_view, wait_for

ALL = list(fixtures.FILES)
SAVED = fixtures.ids("saved_view", without=("numbers",))

# The page never offers "Save trace" on these plot types, but the route answers 500 with
# "AttributeError: 'ScatterModel' object has no attribute 'lines'. This is a bug" (F-1307).
SAVE_CUT_500 = {"R06": "F-1307", "R07": "F-1307", "poison-scatter": "F-1307"}
# Save as CSV of a panel whose horizontal axis is a value (R09, a phase against a magnitude): 500
# "IndexError: list index out of range" (export.one_table: `_same` answers False for a list, so the
# first panel isn't found to share its own axes). Not a check-2 finding: found by this oracle.
CSV_500 = {"R09": "new, not yet filed"}
# The preview's reason for a saved view with a mark: "Cannot access local variable 'name' …" (F-1001).
PREVIEW_TEXT = {fid: "F-1001" for fid in ("R02", "R02c", "R04", "R05", "R13", "R14")}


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


@pytest.mark.parametrize("fid", cases(ALL, {**SAVE_CUT_500, **CSV_500}))
def test_no_page_action_gives_a_server_error(viewer, files, fid):
    """C12.1: a valid file never breaks a page action: no route answers 5xx. Caught F-1307 (a
    saved cut of a scatter: 500 "This is a bug")."""
    errors = [(route, status, texts) for route, status, texts in route_answers(viewer, str(files[fid])) if status >= 500]
    assert not errors, f"server errors: {errors}"


@pytest.mark.parametrize("fid", cases(ALL, {**PREVIEW_TEXT, **SAVE_CUT_500, **CSV_500}))
def test_no_programmer_text_reaches_the_user(viewer, files, fid):
    """C9.3 (rule 5): no answer a page shows holds a programmer's text (an exception's name, a
    traceback, h5py's words, "This is a bug"). Caught F-1001's preview reason "Cannot access local
    variable 'name' …" and F-1307's "AttributeError: …"."""
    bad = [(route, t) for route, _, texts in route_answers(viewer, str(files[fid])) for t in programmer_text(texts)]
    assert not bad, f"programmer's text shown: {bad}"


@pytest.mark.parametrize("fid", cases(SAVED, {"R05": "F-1002"}))
def test_explore_opens_every_saved_view(viewer, files, fid):
    """C12.1 / C2.2: Explore opens a file with its saved first view (what the page sends). Caught
    F-1002: a saved slider at -1 ("the last point", as the docs say) was refused, 400 "the slider
    position -1 is outside the axis", while the Figure page and lp.plot drew it."""
    first = {k: v for k, v in saved_view(files[fid]).items() if k in FIRST_VIEW_KEYS}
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


@pytest.mark.parametrize("fid", cases(SAVED, {"R16": "F-1004", "R16s": "F-1004", "R16b": "F-1004"}))
def test_a_script_hears_each_warning_once(files, fid):
    """C9.4: `lp.plot` gives each warning once. Caught F-1004: the "newer LBD" warnings (an
    unknown saved setting; format 3.1) came twice."""
    texts = said(lambda: plt.close(lp.plot(str(files[fid]))))
    assert not twice(texts), f"said twice: {twice(texts)}"


@pytest.mark.parametrize("change", cases(["saved view", "log y"], {"log y": "F-1415"}))
def test_a_figure_page_note_is_said_once(viewer, files, change):
    """C9.4: no note shown twice, by LBD and by matplotlib. Caught F-1415: R20 (its style fixes the
    dB range to −15…1) with Log y showed LBD's "values <= 0 … not drawn" and matplotlib's
    "Attempt to set non-positive ylim on a log-scaled axis will be ignored." under it."""
    import lbd

    path = files["R20"]
    spec = dict(saved_view(path), **({"y_scale": "log"} if change == "log y" else {}))
    # as the page sends it: the whole view, and the file's own style as shown
    r = viewer.post("/api/render", json={"path": str(path), "spec": spec, "style": lbd.info(path).style, "whole": True})
    assert r.status_code == 200, r.text
    notes = r.json()["warnings"]
    assert not twice(notes), f"said twice: {twice(notes)}"
    assert not [n for n in notes if n.startswith("matplotlib")], f"matplotlib's words beside LBD's: {notes}"


PREFIX_WARNING = "annotations use the units shown on the axes"
# Which files' annotations call matplotlib in units shown on an axis whose prefix is automatic:
# the warning helps there and only there (C9.6). By hand from fixtures.py: R01's band and line are
# on the dB axis (no prefix), the loud heat map's band on the dBm axis, the loud scatter's style
# fixes its prefix; marks are in stored units and never need it.
PREFIX_MATTERS = {"R01c": True, "R03": True, "R04": True, "R06": True, "poison-curve": True}


@pytest.mark.parametrize("fid", cases(fixtures.ids("calls") + fixtures.ids("marks", without=("calls",)),
                                      {fid: "F-1408" for fid in ("R01", "R01p", "R16", "R16s", "R16b", "R17")}))
def test_the_prefix_warning_shows_where_it_helps(viewer, files, fid):
    """C9.6: the annotations' prefix warning shows on the Figure page only for matplotlib calls on
    an axis with an automatic prefix: never for marks, never in Explore or a preview. Caught
    F-1408: R01's band and line on the dB axis got it ("the unit prefix of 'freq' (now GHz) …")."""
    r = viewer.post("/api/render", json={"path": str(files[fid])})
    assert r.status_code == 200, r.text
    warned = any(PREFIX_WARNING in w for w in r.json()["warnings"])
    assert warned == PREFIX_MATTERS.get(fid, False), f"warned: {warned}; notes {r.json()['warnings']}"
    e = viewer.post("/api/explore", json={"path": str(files[fid]), "spec": {}, "width": 600, "height": 400, "dpr": 1})
    if e.status_code == 200:
        assert not [w for w in e.json()["warnings"] if PREFIX_WARNING in w], "the warning shows in Explore"
        viewer.delete(f"/api/explore/{e.json()['session']}")
