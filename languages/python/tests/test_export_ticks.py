"""Screen, PNG and PDF of one figure have the same ticks (plan 26, F-1203).

matplotlib counts automatic ticks from the plot area's height, which constrained layout makes a
fraction of a point different in each format. At 54.9 mm high (8 pt, legend beside the plot) the
SVG's plot area is just above the border of 8 ticks and the PDF's just below: −16 … 2 in steps of
2 against −15 … 2.5 in steps of 2.5, before the fix.
"""

import matplotlib
import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import render
from lbd.plot.style import from_dict

BORDER = {"rcparams": {"figure.figsize": [85 / 25.4, 54.9 / 25.4], "savefig.dpi": 600, "font.size": 8},
          "kwargs": {"legend": {"loc": "outside right upper"}}}


def data() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    f = np.linspace(4e9, 6e9, 200)
    d.add_axis("f", f, unit="Hz", label="Frequency")
    d.add_value("a", -14 * np.exp(-((f - 5e9) / 3e8) ** 2), axes="f", unit="dB", label="Transmission")
    d.add_value("b", -10 * np.exp(-((f - 5.2e9) / 3e8) ** 2), axes="f", unit="dB", label="Reflection")
    d.plot = {"kind": "curve", "values": ["a", "b"]}
    return d


def ticks_while_saved(fig, save):
    """The y and x ticks the figure has while it is drawn into the file."""
    seen = []
    ax = fig.axes[0]
    cid = fig.canvas.mpl_connect("draw_event", lambda _: seen.append(
        (tuple(np.round(ax.yaxis.get_majorticklocs(), 6)), tuple(np.round(ax.xaxis.get_majorticklocs(), 6)))))
    try:
        save()
    finally:
        fig.canvas.mpl_disconnect(cid)
    return seen[-1]


@pytest.mark.parametrize("display", [True, False])
def test_the_figure_pages_svg_png_and_pdf_have_the_same_ticks(display):
    style = from_dict(BORDER)
    d = data()
    spec = render.resolve_spec(d, {"kind": "curve", "values": ["a", "b"]})
    seen = {}
    for fmt in ("svg", "png", "pdf"):
        with matplotlib.rc_context(style.to_rcparams()):
            fig, _ = render.build_figure(d, spec, style)
            seen[fmt] = ticks_while_saved(fig, lambda: render.figure_bytes(fig, style, fmt, display and fmt == "svg", {}))
    assert seen["png"] == seen["svg"] and seen["pdf"] == seen["svg"]
    assert seen["svg"][0][:2] == (-16.0, -14.0)


def test_lp_save_gives_every_format_the_ticks_of_the_svg(tmp_path):
    seen = {}
    for fmt in ("svg", "png", "pdf"):
        fig = lp.plot(data(), style=BORDER)
        seen[fmt] = ticks_while_saved(fig, lambda: lp.save(fig, tmp_path / f"f.{fmt}", style=BORDER))
    assert seen["png"] == seen["svg"] and seen["pdf"] == seen["svg"]


def test_the_ticks_are_automatic_again_after_saving(tmp_path):
    fig = lp.plot(data(), style=BORDER)
    ax = fig.axes[0]
    before = type(ax.yaxis.get_major_locator())
    lp.save(fig, tmp_path / "f.pdf", style=BORDER)
    assert type(ax.yaxis.get_major_locator()) is before and ax.get_autoscaley_on()
