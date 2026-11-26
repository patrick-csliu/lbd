"""Classes C10 and C11 of check 2: a number with its unit is written by one rule everywhere, and
one fact about a file (its title, values, units, axes, metadata) reads the same through every
route: the file itself (`lbd.load`), the Figure page's and the Library's summaries, and the
Library's search, which must find the file by it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import fixtures
import lbd
from helpers import cases, wait_for

# ---- units -------------------------------------------------------------------------------------

# (number, unit, group): normal numbers, then the two kinds F-1305 found apart.
NUMBERS = [(0.002, "V", "normal"), (5.12e9, "Hz", "normal"), (0.000125, "V", "normal"), (45e-6, "s", "normal"),
           (-0.0035, "A", "normal"), (12.0, "K", "normal"), (2.5e-9, "s", "normal"),
           (5e12, "Hz", "outside G…p"), (2e-15, "F", "outside G…p"), (1.23e-13, "Hz", "outside G…p"),
           (999.9999, "s", "just below a step")]


@pytest.mark.parametrize("v,unit", [pytest.param(v, u, id=f"{v:g} {u}", marks=() if g == "normal" else
                                                 pytest.mark.xfail(strict=True, reason="F-1305, plan 26"))
                                    for v, u, g in NUMBERS])
def test_one_prefix_rule_for_names_and_axes(v, unit):
    """C10.3 / C11.3: a saved cut's name and title (`reading.si_text`) write a number with the
    prefix the axes use (`lbd.plot.units.prefix_scale`). Caught F-1305: names knew only G…p
    (5 THz was "5000 GHz", 2 fF "2e-15 F") and rounded up within 1e-7 where the axes don't."""
    from lbd.plot.units import prefix_scale
    from lbd_viewer.reading import si_text

    scale, shown_unit = prefix_scale([v], unit, warn=False)          # e.g. (1000.0, "mV")
    assert si_text(v, unit) == f"{v * scale:.6g} {shown_unit}"


def cut_name(viewer, path, spec, cut):
    r = viewer.post("/api/explore", json={"path": str(path), "spec": spec, "width": 600, "height": 400, "dpr": 1})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]
    try:
        named = viewer.post(f"/api/explore/{sid}/save-cut", json=cut)
        assert named.status_code == 200, named.text
        return Path(named.json()["path"]).name
    finally:
        viewer.delete(f"/api/explore/{sid}")


CUTS = {  # case: (file, spec, cut, the text the name must hold)
    "map row in µV": ("R30", {"values": ["bias"], "kind": "heatmap"}, {"which": "row", "index": {"bias_axis": 0}}, "Bias = 125 µV"),
    "map row in kHz": ("R30", {"values": ["drive"], "kind": "heatmap"}, {"which": "row", "index": {"drive_axis": 1}}, "Drive = 2 kHz"),
    "map row in a.u.": ("R30", {"values": ["gain"], "kind": "heatmap"}, {"which": "row", "index": {"gain_axis": 2}}, "Gain = 3 a.u."),
    "map row in V/cm": ("R30", {"values": ["field"], "kind": "heatmap"}, {"which": "row", "index": {"field_axis": 1}}, "Field = 2 mV/cm"),
    "map row in dBm": ("R04", {}, {"which": "row", "index": {"power": 0}}, "Power = -60 dBm"),
    "a curve's only trace": ("R01", {}, {"which": "trace", "index": {}, "trace": 0}, None),
}


@pytest.mark.parametrize("case", cases(CUTS, {"map row in V/cm": "F-1305", "a curve's only trace": "F-1306"}))
def test_a_saved_cut_is_named_by_where_it_was_cut(viewer, files, case):
    """C10.1 / C10.4: a saved cut's proposed name says where it was cut, its unit as written
    (never "V-cm" for V/cm, never a doubled prefix such as F-312's "125 mmm"), and no dash with
    nothing after it. Caught F-1305 ("Field = 0.002 V-cm") and F-1306 ("R01-… – .lbd")."""
    fid, spec, cut, want = CUTS[case]
    name = cut_name(viewer, files[fid], spec, cut)
    assert not re.search(r"–\s*\.lbd$", name), f"nothing after the dash: {name!r}"
    assert not re.search(r"\d\s?(mm|µµ|kk|MM|GG|nn|pp|mµ|µm)(V|Hz|s|A|K|W)\b", name), f"a doubled prefix: {name!r}"
    if want:
        assert want in name, f"{name!r} doesn't say {want!r}"


# ---- one fact, every route ---------------------------------------------------------------------

def facts_of_file(path: Path) -> dict:
    d = lbd.info(path)
    return {"title": d.title, "id": d.id, "format": d.lbd_version,
            "values": {n: v.unit for n, v in d.values.items()},
            "axes": {n: a.unit for n, a in d.axes.items()}}


def facts_of_summary(s: dict) -> dict:
    """The same facts from a summary the pages show (/api/file, /api/library/file). An axis of a
    variable sweep is listed by point number; its real unit may be given with its `variable`."""
    def unit(a):
        return a["unit"] or (a.get("variable") or {}).get("unit", "")
    return {"title": s["title"], "id": s["id"], "format": s["lbd_version"],
            "values": {v["name"]: v["unit"] for v in s["values"]},
            "axes": {a["name"]: unit(a) for a in s["axes"]}}


@pytest.mark.parametrize("fid", cases(list(fixtures.FILES), {"R13": "F-1601"}))
def test_the_pages_show_the_files_facts(viewer, files, fid):
    """C11.1: title, id, format, every value's and axis's unit agree between the file and the
    summaries the Figure page and the Library show. Caught F-1601: a variable sweep's axes lost
    their units (R13's Frequency in Hz, Power in dBm showed none)."""
    truth = facts_of_file(files[fid])
    for route in ("/api/file", "/api/library/file"):
        r = viewer.get(route, params={"path": str(files[fid])})
        assert r.status_code == 200, r.text
        assert facts_of_summary(r.json()) == truth, route


def indexed(viewer, folder: Path):
    """Wait until the Library has read every file of the fixture folder."""
    def done():
        rows = viewer.get("/api/library/list", params={"folder": str(folder), "limit": 500}).json()["rows"]
        st = viewer.get("/api/library/status").json()
        return len(rows) >= len(fixtures.FILES) and not st["indexing"]
    assert wait_for(done, timeout=120), "the Library didn't read the fixture folder in 2 minutes"


SEARCHES = {  # search text: the file it must find
    "unit:dBm": "R04", "unit:Hz": "R13", "series looks": "R08",
    "meta.Ω_load:50": "R22", "meta.ω_load:50": "R22", "meta.det.gain:2": "R22", "meta.fridge.stage.mxc.T_mK:<20": "R22",
}


@pytest.mark.parametrize("q", cases(SEARCHES, {"unit:Hz": "F-1601", "meta.ω_load:50": "F-1604", "meta.det.gain:2": "F-1302"}))
def test_the_search_finds_a_file_by_its_facts(viewer, files, q):
    """C11.1: the Library's search finds a file by its units and metadata. Caught F-1601 (`unit:Hz`
    missed R13's variable sweep), F-1604 (`meta.ω_load` minded the case of a non-ASCII letter)
    and F-1302 (a group with an entry named "array" was taken for an array, its entries unsearched)."""
    folder = files[SEARCHES[q]].parent
    indexed(viewer, folder)
    r = viewer.get("/api/library/list", params={"folder": str(folder), "q": q, "limit": 500})
    assert r.status_code == 200, r.text
    found = [Path(row["path"]).name for row in r.json()["rows"]]
    assert files[SEARCHES[q]].name in found, f"{q!r} found {found}"

