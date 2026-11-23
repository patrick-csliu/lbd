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


# --- plan 23, F-204 / F-026: typed ticks on a wide axis. matplotlib's automatic minor ticks fill
# the whole axis at the spacing of the typed ticks, so two close ticks gave millions (a refusal)
# or billions (built before any check: the render never ended). Minor ticks now go only between
# evenly typed ticks.

def _mixed(tmp_path):
    p = tmp_path / "mixed.lbd"
    mock_values.mixed_axes(True).save(p)
    return p


def _minor_ticks(fig):
    return list(fig.axes[0].yaxis.get_minorticklocs())


def test_few_typed_ticks_on_a_wide_axis_draw_with_both_routes(tmp_path):
    """F-026: ticks 1, 1.5 on an axis 200 000 wide: drawn (was: 'an axis would get 2,000,000 ticks')."""
    import lbd
    import matplotlib.pyplot as plt

    p = _mixed(tmp_path)
    spec = {"kind": "curve", "values": ["Q_i"], "ticks": {"y": [1, 1.5]}}
    svg, _ = rnd.render_file(str(p), spec, lp.load_style(), fmt="svg", display=True, warn_unused=False, saved=False)
    assert svg.startswith(b"<?xml")
    fig = lp.plot(rnd.without_saved_view(lbd.load(p)), "curve", ["Q_i"], file_style=False, ticks={"y": [1, 1.5]})
    try:
        minor = fig.axes[0].yaxis.get_minor_locator()()      # (matplotlib hides those this close to a major tick)
        assert np.allclose(minor, [1.1, 1.2, 1.3, 1.4])              # between the typed ticks only
        lp.save(fig, tmp_path / "f.svg")
    finally:
        plt.close(fig)


def test_evenly_typed_ticks_get_minor_ticks_between_them(tmp_path):
    import lbd
    import matplotlib.pyplot as plt

    fig = lp.plot(rnd.without_saved_view(lbd.load(_mixed(tmp_path))), "curve", ["Q_i"], file_style=False,
                  ticks={"y": [0, 50000, 100000, 150000]})
    try:
        minor = _minor_ticks(fig)
        assert np.allclose(minor, [x for x in range(10000, 150000, 10000) if x % 50000])   # 5 parts a step
    finally:
        plt.close(fig)


def test_unevenly_typed_ticks_get_no_minor_ticks(tmp_path):
    import lbd
    import matplotlib.pyplot as plt

    fig = lp.plot(rnd.without_saved_view(lbd.load(_mixed(tmp_path))), "curve", ["Q_i"], file_style=False,
                  ticks={"y": [0, 30000, 100000]})
    try:
        assert _minor_ticks(fig) == []
    finally:
        plt.close(fig)


_CLOSE_TICKS = r"""
import json, sys, time
sys.path.insert(0, {tests!r})
import mock_values, lbd, lbd.plot as lp
from lbd.plot import render as rnd
p = {path!r}
mock_values.mixed_axes(True).save(p)
spec = json.loads({spec!r})
t = time.monotonic()
rnd.render_file(p, dict(spec), lp.load_style(), fmt="svg", display=True, warn_unused=False, saved=False)
kind, values = spec.pop("kind"), spec.pop("values")
fig = lp.plot(rnd.without_saved_view(lbd.load(p)), kind, values, file_style=False, **spec)
lp.save(fig, p + ".svg")
print("DONE", round(time.monotonic() - t, 1))
"""


@pytest.mark.parametrize("spec", [
    {"kind": "curve", "values": ["Q_i"], "ticks": {"y": [1, 1.001]}},
    {"kind": "heatmap", "values": ["S21"], "ticks": {"color": [1, 1.001]}},
    # the same through an annotation call (engine round: density matrix seed 344, one value seed 385)
    {"kind": "curve", "values": ["Q_i"], "annotations": [{"method": "set_ticks", "args": [[1, 1.001]], "on": "yaxis"}]},
    {"kind": "curve", "values": ["Q_i"], "annotations": [{"method": "set_ticks", "args": [[1, 1.001]], "on": "yaxis"},
                                                       {"method": "minorticks_on"}]},
])
def test_two_close_typed_ticks_draw_at_once(tmp_path, spec):
    """F-204: ticks 1, 1.001 on an axis 200 000 wide made matplotlib build ~10^9 minor ticks
    (8 GB) before any check. Run in a child process so a regression ends with a timeout, not a
    computer out of memory."""
    import json
    import subprocess

    code = _CLOSE_TICKS.format(tests=str(Path(mock_values.__file__).parent), path=str(tmp_path / "m.lbd"),
                               spec=json.dumps(spec))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "DONE" in out.stdout, out.stderr[-2000:]
    assert float(out.stdout.split()[-1]) < 10
