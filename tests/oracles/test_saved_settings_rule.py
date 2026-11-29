"""Classes C1, C2 and C10.5 of check 2: saved settings are kept or left out by the documented
rule, and two spellings of one meaning draw one figure.

The rule (plan 26 decision 1 = b, the user, 2026-11-25): only another plot type or another
horizontal axis is "another plot"; settings made for one complex mode are not used in another
(`docs/styles/plot-settings.md`, `limits`). The Figure page sends its whole view (`whole`); these
oracles send the request the page sends and compare with what `lp.plot` draws for the same choice.
"""

from __future__ import annotations

import re

import matplotlib.pyplot as plt
import pytest

import lbd
import lbd.plot as lp
from helpers import cases, saved_view, svg_norm


def figure_svg(viewer, path, spec, style=None, whole=True):
    r = viewer.post("/api/render", json={"path": str(path), "spec": spec, "style": style, "whole": whole})
    assert r.status_code == 200, r.text
    return r.json()


# Pairs of requests that mean the same (rules.py SYNONYMS of check 2): (file, spec A, spec B, style A, style B)
SAME = {
    "slider at -1 and at the last point": ("R05", {"index": {"power": -1}}, {"index": {"power": 2}}, None, None),
    "plot type auto and none": ("R01", {"kind": "auto"}, {}, None, None),
    "complex magnitude and none": ("R08", {"complex": "abs"}, {"complex": None}, None, None),
    "prefix u and µ": ("R01c", {}, {}, {"quantities": {"t": {"prefix": "u"}}}, {"quantities": {"t": {"prefix": "µ"}}}),
}


@pytest.mark.parametrize("case", cases(SAME, {}))
def test_two_spellings_of_one_meaning_draw_one_figure(viewer, files, case):
    """C2.2: two spellings of one choice give the same Figure page picture. Check 2 ran these pairs
    through the page's route, `lp.plot` and Explore (outputs round, d3_synonyms.py); only Explore
    refused one (F-1002, next oracle)."""
    fid, a, b, style_a, style_b = SAME[case]
    saved = saved_view(files[fid])
    spec_a = {k: v for k, v in {**saved, **a}.items() if v is not None}
    spec_b = {k: v for k, v in {**saved, **b}.items() if v is not None}
    own = lbd.info(files[fid]).style or {}               # the page sends the file's own style as shown
    one = figure_svg(viewer, files[fid], spec_a, {**own, **(style_a or {})})["svg"]
    two = figure_svg(viewer, files[fid], spec_b, {**own, **(style_b or {})})["svg"]
    assert svg_norm(one) == svg_norm(two)


def test_explore_reads_a_slider_at_minus_one_as_the_last_point(viewer, files):
    """C2.2: in Explore too, -1 is the last point (F-1002: 400 "the slider position -1 is outside
    the axis 'power' (0 … 2)")."""
    pictures = []
    for index in ({"power": -1}, {"power": 2}):
        r = viewer.post("/api/explore", json={"path": str(files["R05"]), "spec": {"index": index},
                                              "width": 600, "height": 400, "dpr": 1})
        assert r.status_code == 200, r.text
        sid = r.json()["session"]
        pictures.append(viewer.post(f"/api/explore/{sid}/render", json={"settings": {}, "format": "png"}).content)
        viewer.delete(f"/api/explore/{sid}")
    assert pictures[0] == pictures[1]


def test_another_complex_mode_leaves_out_limits_made_for_the_saved_one(viewer, files):
    """C1 / C11: R04 (a dB map, saved colour range −20…0) shown as phase: the viewer's route asked
    for that change over the saved view draws what `lp.plot(complex="phase")` draws, which leaves
    the dB colour range out with a note, as plot-settings.md says. Caught F-1402: the phase map
    (±0.76 rad) was drawn in −20…0, one colour, with no note. Since plan 26 the Figure page itself
    leaves the saved limits out of the whole view it sends (figureState.ts, its browser tests)."""
    path = files["R04"]
    answer = figure_svg(viewer, path, {"complex": "phase"}, whole=False)
    fig = lp.plot(str(path), complex="phase")
    try:
        script = svg_of(fig, path)
    finally:
        plt.close(fig)
    # a map's pixels are placed on whole screen pixels on the page (see svg_norm)
    assert svg_norm(answer["svg"], images=False) == svg_norm(script, images=False), \
        "the page's route and lp.plot draw the phase map differently"
    assert any("clim" in w and "complex" in w for w in answer["warnings"]), f"no note: {answer['warnings']}"


def svg_of(fig, path):
    out = path.parent / f"_svg_{path.stem}.svg"
    try:
        lp.save(fig, out)
        return out.read_bytes()
    finally:
        out.unlink(missing_ok=True)


def test_another_horizontal_axis_leaves_out_what_was_made_for_the_old_one(files):
    """C1 (rule b: another horizontal axis is another plot): R05 saved over flux with
    `axes.xlim` −0.4…0.4, shown over frequency, shows the frequency axis's data. Caught F-1403
    (lead L5): −0.4…0.4 of a 4–6 GHz axis, an empty map, no note; `lp.plot(x=…)` alike. The
    limits are the file's numbers (Hz, plan 28a D1)."""
    fig = lp.plot(str(files["R05"]), x="freq", y="flux")
    try:
        x0, x1 = fig.axes[0].get_xlim()
    finally:
        plt.close(fig)
    assert x0 <= 4.1e9 and x1 >= 5.9e9, f"x shown {x0:.3g} … {x1:.3g} Hz on a 4–6 GHz axis"


def prefix_factor(label: str, unit: str = "V") -> float:
    """The factor of the prefix in an axis label such as "Voltage (mV)"."""
    m = re.search(rf"\(([pnµumkMG]?){unit}\)", label)
    assert m, f"no unit in the axis label {label!r}"
    return {"p": 1e-12, "n": 1e-9, "µ": 1e-6, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "M": 1e6, "G": 1e9}[m.group(1)]


@pytest.mark.parametrize("fid", cases(["R01c", "R02c"], {}))
def test_annotations_stay_on_their_data_when_the_prefix_changes(files, fid):
    """C10.5 (lead L4): leaving out the 2 V drive turns the vertical axis from V to mV; the
    saved "threshold 1.5 V" line stays at 1.5 V of data. Caught F-1409: a matplotlib call in units
    shown landed at 1.5 mV, inside the response. Since plan 28a (D1) the figure draws the file's
    numbers and calls are in them, so the line is at 1.5 (V) whatever the axis shows: R02c's
    automatic label shows the mV, R01c's typed label stays as typed."""
    fig = lp.plot(str(files[fid]), values=["small"])
    try:
        ax = fig.axes[0]
        fig.canvas.draw()
        if fid == "R02c":
            assert prefix_factor(ax.get_ylabel()) == 1e-3, f"the axis doesn't show mV: {ax.get_ylabel()!r}"
        else:
            assert ax.get_ylabel() == "Voltage"
        lines = [line for line in ax.get_lines() if line.get_label() == "threshold 1.5 V"]
        assert lines, "the saved line is not drawn"
        at = lines[0].get_ydata()[0]
        assert abs(at - 1.5) < 1e-9, f"the 1.5 V line is drawn at {at:g} V of data"
    finally:
        plt.close(fig)
