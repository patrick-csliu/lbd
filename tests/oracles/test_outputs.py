"""Rule 2, "data file + style → the same figure": every route that draws a file's saved view
draws the same figure. The Figure page's picture (`/api/render`), its exports (`/api/export`) and
a user's script (`lp.plot` + `lp.save`) agree; the legend names the curves as they are drawn.

Classes C11.2 and C12.2 of check 2 (`planning/project-check/check-2-classes.md`).
"""

from __future__ import annotations

import io

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex

import fixtures
import lbd.plot as lp
from helpers import as_a_script, cases, copy_to, first_difference, in_process, lp_output, same_picture, svg_norm

SAVED = fixtures.ids("saved_view", without=("numbers",))


def render(viewer, path, **body):
    r = viewer.post("/api/render", json={"path": str(path), **body})
    assert r.status_code == 200, r.text
    return r.json()


def export(viewer, path, fmt):
    r = viewer.post("/api/export", json={"path": str(path), "format": fmt})
    assert r.status_code == 200, r.text
    return r.content


@pytest.mark.parametrize("fid", cases(SAVED, {}))
def test_screen_equals_export(viewer, files, fid):
    """C11.2: what the Figure page shows of a saved view is what Export saves (SVG; a map's cells
    are placed on screen pixels on the page, so its raster picture is left out of the comparison).
    Check 2 ran it over 166 corpus files (outputs round, d1c_svg.py); it guards the shared drawing
    route."""
    shown = render(viewer, files[fid])["svg"]
    saved = export(viewer, files[fid], "svg")
    a, b = svg_norm(shown, images=False), svg_norm(saved, images=False)
    assert a == b, "the page and its SVG export differ " + first_difference(a, b)


@pytest.mark.parametrize("fid", cases(SAVED, {}))
def test_export_equals_a_script(viewer, files, fid):
    """C12.2: the viewer's SVG export of a saved view equals `lp.plot(path)` + `lp.save` in a
    user's script, ids aside. Caught F-1310: 3D bars with a 30 pt font, the box placed apart."""
    a = svg_norm(export(viewer, files[fid], "svg"))
    b = svg_norm(lp_output(files[fid], "svg"))
    assert a == b, "the viewer's export and lp.plot + lp.save differ " + first_difference(a, b)


@pytest.mark.parametrize("fid", cases(SAVED, {}))
def test_png_export_equals_a_script(viewer, files, fid):
    """C11.2: the same for PNG, pixel by pixel (F-1310: 2 % of the pixels moved)."""
    problem = same_picture(export(viewer, files[fid], "png"), lp_output(files[fid], "png"))
    assert problem is None, f"the viewer's PNG and lp.save's PNG: {problem}"


def tick_texts(fig):
    return [[t.get_text() for t in (*ax.get_xticklabels(), *ax.get_yticklabels())] for ax in fig.axes]


def ticks_per_format(path):
    """{format: the tick labels of every axes} of `lp.plot(path)`, laid out by each renderer."""
    with as_a_script():
        return _ticks_per_format(path)


def _ticks_per_format(path):
    fig = lp.plot(str(path))
    try:
        seen = {}
        for fmt in ("svg", "png", "pdf"):
            drawn = []                                    # the labels as this save draws them: read
            # during its draw, since afterwards they are worked out again for the figure as it is
            hook = fig.canvas.mpl_connect("draw_event", lambda _e: drawn.append(tick_texts(fig)))
            try:
                fig.savefig(io.BytesIO(), format=fmt)      # each renderer lays the figure out again
            finally:
                fig.canvas.mpl_disconnect(hook)
            seen[fmt] = drawn[-1] if drawn else tick_texts(fig)
        return seen
    finally:
        plt.close(fig)


@pytest.mark.parametrize("fid", cases(["R01", "R01p", "R04", "R08", "R14"], {}))
def test_ticks_are_the_same_in_every_format(files, scratch, fid):
    """C11.2: one figure has the same tick labels in SVG, PNG and PDF. Caught F-1203: P1's R01 at
    8 pt with the legend outside right had y ticks 0, −2 … −14 on screen and 0.0, −2.5 … −12.5 in
    the PNG and PDF (the automatic tick count is a floor of the axes' height, which differs by a
    fraction of a pixel between renderers). Where that border falls depends on the font's
    measures, which differ a little between systems, so R01p is tried at every half point from 6
    to 12 pt (here 8 pt meets it), so that some size meets it on any system."""
    import lbd

    paths = {None: files[fid]}
    if fid == "R01p":
        paths = {}
        for size in [6 + k / 2 for k in range(13)]:            # 6, 6.5 … 12 pt
            paths[size] = path = copy_to(files[fid], scratch, f"R01p-{size}pt.lbd")
            in_process(lambda: lbd.set_plot(path, style={"rcparams": {"font.size": size},
                                                         "kwargs": {"legend": {"loc": "outside right upper"}}}))
    differ = {}
    for size, path in paths.items():
        seen = ticks_per_format(path)
        if not seen["png"] == seen["svg"] == seen["pdf"]:
            differ[size] = seen
    assert not differ, f"tick labels per format differ (font size: labels): {differ}"


def legends(fig):
    return [*fig.legends, *(ax.get_legend() for ax in fig.axes if ax.get_legend() is not None)]


def look(artist):
    return (to_hex(artist.get_color()), artist.get_linestyle(), artist.get_marker() or "None")


@pytest.mark.parametrize("fid", cases(["R08", "R20", "R08i", "R01", "R03"], {}))
def test_the_legend_names_the_curves_as_drawn(files, fid):
    """C11 (rule 2): each legend entry has the colour, line and marker of the curve it names.
    Caught F-1202 (S1) / F-1418: with saved curve looks the legend showed the automatic colours
    and "Power = …" names, so a reader matched the wrong curves (R08, R20; outside places)."""
    fig = lp.plot(str(files[fid]))
    try:
        fig.canvas.draw()
        drawn = {line.get_label(): look(line) for ax in fig.axes for line in ax.get_lines()
                 if not line.get_label().startswith("_")}
        problems = []
        for legend in legends(fig):
            for text, handle in zip(legend.get_texts(), legend.legend_handles):
                name = text.get_text()
                if not hasattr(handle, "get_linestyle") or not hasattr(handle, "get_marker"):
                    continue                                # a band or a patch: not a curve
                if name not in drawn:
                    problems.append(f"the legend names {name!r}, which no curve is called")
                elif look(handle) != drawn[name]:
                    problems.append(f"{name!r}: legend {look(handle)}, curve {drawn[name]}")
    finally:
        plt.close(fig)
    assert not problems, "\n".join(problems)
