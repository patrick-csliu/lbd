"""Class C7 of check 2: automatic choices must suit real data, not only tidy data. The bins of a
histogram cover the data: a cluster with a few outliers (every number), whole numbers, a constant,
two clouds side by side. Checked on the drawing code's own functions (`lbd.plot`), which Explore and
the Figure page both use.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

import lbd
from lbd.plot import histogram
from lbd.plot import render as rnd
from lbd.plot import scatter


def edges_of(path, value):
    """The bins Auto chooses for a histogram of `value` (as Explore's Histogram type counts it)."""
    d = rnd.flat(lbd.load(path))
    spec = rnd.resolve_spec(d, {"kind": "histogram", "values": [value]})
    return np.asarray(histogram.count(d, spec).edges)


def test_bins_with_outliers_cover_every_number(files):
    """C7.2, as the user decided in plan 28 (item 20): the histogram is a simple tool, so Auto's
    bins run from the lowest number to the highest (Freedman-Diaconis, at most 200) even with 1 %
    far outliers, and every number is counted. F-1303's central-99 % bins were taken back."""
    d = rnd.flat(lbd.load(files["families"]))
    numbers = d.values["outliers"].data
    edges = edges_of(files["families"], "outliers")
    assert edges[0] == pytest.approx(numbers.min()) and edges[-1] == pytest.approx(numbers.max())
    assert len(edges) - 1 == histogram.auto_bins(numbers)


def test_whole_numbers_get_a_bin_each(files):
    """C7 / C21: "whole numbers in a small range get a bin each" (docs, Explore) also when they are
    stored as floats. Caught F-1304: 0…5 as float64 got 23 bins of 0.217, most of them empty."""
    edges = edges_of(files["families"], "whole")
    np.testing.assert_allclose(edges, np.arange(-0.5, 6.0))


def test_a_constant_is_shown_at_its_own_size(files):
    """C7: a constant's histogram is drawn around it, at its size. Caught F-1309: 2.5 mV everywhere
    got 16 bins from −497.5 to 502.5 mV (widened by 0.5 in stored units, whatever the size)."""
    edges = edges_of(files["families"], "constant")
    assert edges[-1] - edges[0] <= 2 * 2.5e-3, f"the bins span {edges[0]:.4g} … {edges[-1]:.4g} V"


def test_side_histograms_of_one_unit_have_alike_bins(files):
    """C7.1: a scatter's two side histograms of one unit at one scale have bin widths within a
    factor of 1.5. Caught plan 26 item 6 (the user's own test, check 2's calibration): two I/Q
    clouds side by side gave the horizontal strip bins 4.5 times as wide as the vertical one."""
    iq = lbd.load(files["R06"]).values["IQ"].data           # two prepared states × shots, in V
    groups = list(iq)
    xs, ys = [np.real(g) for g in groups], [np.imag(g) for g in groups]
    xlim = (min(x.min() for x in xs), max(x.max() for x in xs))
    ylim = (min(y.min() for y in ys), max(y.max() for y in ys))
    # the I/Q plane in stored units, as the panel draws it (`side_counts` takes what it needs of a model)
    model = SimpleNamespace(iq=True, x_text=("Re", "V"), y_text=("Im", "V"), xf=1.0, yf=1.0)
    nx, ny = scatter.side_counts(model, xs, ys, xlim, ylim, ("linear", "linear"))
    widths = {"horizontal": (xlim[1] - xlim[0]) / nx, "vertical": (ylim[1] - ylim[0]) / ny}
    ratio = max(widths.values()) / min(widths.values())
    assert ratio <= 1.5, f"bin widths {widths} (factor {ratio:.1f})"
