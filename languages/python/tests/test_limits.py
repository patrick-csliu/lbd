"""Limits on what one figure may ask for (plan 23, decision 9): bars and export size. Beyond them
the figure is refused at once, saying why and what to do, instead of drawing for minutes or
running out of memory."""

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import bars, render


def long_and_short(n=2500):
    d = lbd.Dataset(title="t")
    d.add_axis("pair", [0.0, 1.0])
    d.add_axis("long", np.arange(float(n)))
    d.add_value("thin", np.ones((2, n)), axes=["pair", "long"])
    d.add_value("line", np.ones(n), axes="long")
    return d


# ---- bars (F-207) -------------------------------------------------------------------------------

def test_bars_are_not_offered_for_a_value_whose_every_axis_is_too_long():
    why = bars.KIND.fits(render.flat(long_and_short()), "line")
    assert why and f"{bars.MOST:,}" in why and "Curves" in why


def test_bars_are_offered_when_a_short_axis_can_give_the_groups():
    assert bars.KIND.fits(render.flat(long_and_short()), "thin") is None


def test_too_many_bars_are_refused_before_drawing():
    d = long_and_short()
    with pytest.raises(render.RenderError, match=r"at most 2,000 bars; this has 5,000 \(2,500 groups × 2 in a group\).*Curves"):
        render.resolve_spec(d, {"kind": "bars", "values": ["thin"], "x": "long"})
    with pytest.raises(render.RenderError, match="at most 2,000 bars"):
        lp.plot(d, "bars", ["line"])


def test_bars_up_to_the_limit_are_drawn():
    d = long_and_short(bars.MOST)
    spec = render.resolve_spec(d, {"kind": "bars", "values": ["thin"], "x": "long", "series": "none"})
    assert spec["x"] == "long"


# ---- export size (F-206) ------------------------------------------------------------------------

def test_an_export_larger_than_the_limit_is_refused_with_its_size(tmp_path):
    import matplotlib.pyplot as plt

    style = lp.load_style({"rcparams": {"figure.figsize": [1000 / 25.4, 1000 / 25.4], "savefig.dpi": 2400}})
    fig = lp.plot(long_and_short(), "curve", ["line"], style=style)
    try:
        with pytest.raises(render.RenderError, match=r"94,488 × 94,488 px.*20,000 px a side.*savefig\.dpi"):
            lp.save(fig, tmp_path / "big.png", style=style)
        with pytest.raises(render.RenderError, match="94,488 × 94,488 px"):
            lp.save(fig, tmp_path / "big.pdf", style=style)
        with pytest.raises(render.RenderError, match=r"at 1200 dpi"):
            lp.save(fig, tmp_path / "big.png", style=style, dpi=1200)
    finally:
        plt.close(fig)
    assert not list(tmp_path.iterdir())


def test_the_pixel_count_limit_holds_for_a_figure_within_the_side_limit():
    with pytest.raises(render.RenderError, match="200 Mpx"):
        render.check_export_size(15000 / 600, 15000 / 600, 600)             # 15 000 × 15 000 px = 225 Mpx
    render.check_export_size(85 / 25.4, 64 / 25.4, 2400)                     # one column at 2400 dpi: fine


def test_the_viewer_route_refuses_a_too_large_export(tmp_path):
    p = tmp_path / "f.lbd"
    long_and_short(10).save(p)
    style = lp.load_style({"rcparams": {"figure.figsize": [600 / 25.4, 400 / 25.4], "savefig.dpi": 2400}})
    with pytest.raises(render.RenderError, match="px"):
        render.render_file(str(p), {"kind": "curve", "values": ["line"]}, style, fmt="png", display=False,
                           warn_unused=False, saved=False)
    svg, _ = render.render_file(str(p), {"kind": "curve", "values": ["line"]}, style, fmt="svg", display=True,
                                warn_unused=False, saved=False)                  # on screen: 200 dpi
    assert svg.startswith(b"<?xml")
