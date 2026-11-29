"""A dense scatter is drawn the quick way (plan 26, F-1308).

matplotlib draws the points of a collection one by one unless they are one marker of one colour
with one edge; LBD's scatter has no edge ("none"), which made a million points take seconds to
minutes. A dense one-colour scatter gets an edge of its own colour and no width: the same look,
drawn as one stamped marker. The Figure page, its exports and lp.plot all build it so.
"""


import numpy as np

import lbd
import lbd.plot as lp
from lbd.plot import render
from lbd.plot.style import Style


def shots(n: int) -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    d.add_axis("shot", np.arange(float(n)))
    rng = np.random.default_rng(0)
    d.add_value("a", rng.normal(size=n), axes="shot", unit="V")
    d.add_value("b", rng.normal(size=n), axes="shot", unit="V")
    return d


def points_of(fig):
    from matplotlib.collections import PathCollection

    return [c for c in fig.axes[0].collections if isinstance(c, PathCollection)]


def test_a_dense_one_colour_scatter_is_one_stamped_marker():
    fig = lp.plot(shots(render.SCATTER_RASTER_ABOVE + 1), "scatter", "a", x="b", style=Style())
    (c,) = points_of(fig)
    assert c.get_rasterized()
    assert len(c.get_facecolor()) == 1 and len(c.get_edgecolor()) == 1     # matplotlib's quick path
    assert np.allclose(c.get_edgecolor(), c.get_facecolor()) and c.get_linewidth()[0] == 0


def test_a_small_scatter_is_drawn_as_before():
    fig = lp.plot(shots(100), "scatter", "a", x="b", style=Style())
    (c,) = points_of(fig)
    assert len(c.get_edgecolor()) == 0                                   # no edge, as the style says
