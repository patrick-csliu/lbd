"""Typed ticks never make a figure run away (plan 22, F-019): typed ticks outside the range shown
are left out with a note, and while LBD draws, a tick locator asked for more ticks than
matplotlib's limit stops with an error instead of building them."""

import sys
import time
from pathlib import Path

import numpy as np
import pytest

import lbd.plot as lp
from lbd.plot import render as rnd

sys.path.insert(0, str(Path(__file__).parents[3] / "viewer" / "tests"))
import mock_values  # noqa: E402


def test_ticks_outside_the_range_are_left_out_and_the_figure_draws(tmp_path):
    p = tmp_path / "mixed.lbd"
    mock_values.mixed_axes(False).save(p)
    spec = {"kind": "heatmap", "x": "power", "values": ["S21"], "index": {}, "ticks": {"y": {"at": [0, 1e9, 2e9]}}}
    start = time.monotonic()
    with pytest.warns(rnd.RenderWarning, match=r"ticks\.y: 3 of 3 typed ticks are outside the range shown"):
        svg, _ = rnd.render_file(str(p), spec, lp.load_style(), fmt="svg", display=True, warn_unused=False, saved=False)
    assert svg.startswith(b"<?xml") and time.monotonic() - start < 10


def test_one_tick_in_view_draws_without_minor_ticks(tmp_path):
    p = tmp_path / "mixed.lbd"
    mock_values.mixed_axes(False).save(p)
    spec = {"kind": "heatmap", "x": "power", "values": ["S21"], "ticks": {"y": {"at": [0, 7e9]}}}
    with pytest.warns(rnd.RenderWarning, match="1 of 2 typed ticks"):
        rnd.render_file(str(p), spec, lp.load_style(), fmt="svg", display=True, warn_unused=False, saved=False)


def test_a_runaway_locator_stops_the_drawing_with_an_error():
    import matplotlib.ticker as mticker

    with rnd._drawing(), pytest.raises(rnd.RenderError, match="ticks"):
        mticker.MaxNLocator().raise_if_exceeds(np.zeros(mticker.Locator.MAXTICKS + 1))
    mticker.MaxNLocator().raise_if_exceeds(np.zeros(5))                    # outside LBD's drawing: as matplotlib
