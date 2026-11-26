"""Class C7 of check 2: automatic choices must suit real data, not only tidy data. The bins of a
histogram resolve the data's shape: a cluster with a few outliers, whole numbers, a constant, two
clouds side by side. Checked on the drawing code's own functions (`lbd.plot`), which Explore and
the Figure page both use.
"""

from __future__ import annotations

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


@pytest.mark.xfail(strict=True, reason="F-1303, plan 26")
def test_bins_resolve_a_cluster_with_outliers(files):
    """C7.2: the main cluster gets at least 8 bins across its width. Caught F-1303: with 1 % far
    outliers, Auto spread 200 bins over the whole range, so the body (|x| < 4) got about 2.4."""
    edges = edges_of(files["families"], "outliers")
    width = np.diff(edges).max()
    across = 8 / width                                      # the body spans about −4 … 4 V
    assert across >= 8, f"the cluster gets {across:.1f} bins ({len(edges) - 1} bins of {width:.3g})"


@pytest.mark.xfail(strict=True, reason="F-1304, plan 26")
def test_whole_numbers_get_a_bin_each(files):
    """C7 / C21: "whole numbers in a small range get a bin each" (docs, Explore) also when they are
    stored as floats. Caught F-1304: 0…5 as float64 got 23 bins of 0.217, most of them empty."""
    edges = edges_of(files["families"], "whole")
    np.testing.assert_allclose(edges, np.arange(-0.5, 6.0))


@pytest.mark.xfail(strict=True, reason="F-1309, plan 26")
def test_a_constant_is_shown_at_its_own_size(files):
    """C7: a constant's histogram is drawn around it, at its size. Caught F-1309: 2.5 mV everywhere
    got 16 bins from −497.5 to 502.5 mV (widened by 0.5 in stored units, whatever the size)."""
    edges = edges_of(files["families"], "constant")
    assert edges[-1] - edges[0] <= 2 * 2.5e-3, f"the bins span {edges[0]:.4g} … {edges[-1]:.4g} V"


@pytest.mark.xfail(strict=True, reason="plan 26 item 6 (side histograms)")
def test_side_histograms_of_one_unit_have_alike_bins(files):
    """C7.1: a scatter's two side histograms of one unit at one scale have bin widths within a
    factor of 1.5. Caught plan 26 item 6 (the user's own test, check 2's calibration): two I/Q
    clouds side by side gave the horizontal strip bins 4.5 times as wide as the vertical one."""
    iq = lbd.load(files["R06"]).values["IQ"].data           # two prepared states × shots, in V
    groups = list(iq)
    widths = {}
    for axis, part in (("horizontal", np.real), ("vertical", np.imag)):
        numbers = [part(g) for g in groups]
        lim = (min(x.min() for x in numbers), max(x.max() for x in numbers))
        widths[axis] = float(np.diff(scatter.side_bins(numbers, lim, "linear")["edges"]).mean())
    ratio = max(widths.values()) / min(widths.values())
    assert ratio <= 1.5, f"bin widths {widths} (factor {ratio:.1f})"
