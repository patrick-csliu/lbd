"""Every plot type drawn on x/y axes says what its axes show (plan 26, F-2200).

The Figure page turns a click into a mark's position with `shown.x` and `shown.y` (the numbers
shown per base-unit number): a plot type without them can't get click-placed marks.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd.plot import render
from lbd.plot.style import Style

sys.path.insert(0, str(Path(__file__).parents[3] / "viewer" / "tests"))
import mock_values  # noqa: E402


def iq() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    d.add_axis("shot", np.arange(50.0))
    d.add_axis("prep", [0.0, 1.0], elements=["g", "e"])
    rng = np.random.default_rng(1)
    d.add_value("IQ", (rng.normal(size=(2, 50)) + 1j * rng.normal(size=(2, 50))) * 1e-3, axes=["prep", "shot"], unit="V")
    return d


def sweep() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    d.add_axis("f", np.linspace(4e9, 6e9, 20), unit="Hz", label="Frequency")
    d.add_value("a", np.linspace(0, 2e-3, 20), axes="f", unit="V")
    d.add_value("b", np.linspace(1e-3, 0, 20), axes="f", unit="V")
    return d


def matrix_data() -> lbd.Dataset:
    d = lbd.Dataset(title="t")
    d.add_axis("prepared", [0.0, 1.0, 2.0], elements=["g", "e", "f"])
    d.add_axis("measured", [0.0, 1.0], label="Measured")
    d.add_value("p", np.arange(6.0).reshape(3, 2), axes=["prepared", "measured"])
    return d


CASES = {
    "curve": (sweep, {"kind": "curve", "values": ["a"]}, ("V", "mV")),
    "heatmap": (lambda: mock_values.uneven_map(True), {"kind": "heatmap"}, ("V", "V")),
    "groupmap": (lambda: mock_values.curved_grid(True), {"kind": "heatmap"}, None),
    "scatter iq": (iq, {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}, ("mV", "mV")),
    "scatter": (sweep, {"kind": "scatter", "values": ["a"], "x": "b"}, ("mV", "mV")),
    "bars": (sweep, {"kind": "bars", "values": ["a", "b"], "index": {"f": 0}}, None),
    "matrix": (matrix_data, {"kind": "matrix", "values": ["p"]}, ("", "")),
}


@pytest.mark.parametrize("case", list(CASES))
def test_render_dataset_answers_what_x_and_y_show(case):
    make, spec, units = CASES[case]
    _, resolved = render.render_dataset(make(), spec, Style(), "svg", display=True, warn_unused=False)
    shown = resolved.get("shown") or {}
    assert "x" in shown and "y" in shown, shown
    for axis in ("x", "y"):
        assert shown[axis]["factor"] > 0
    if units and case != "curve":
        assert (shown["x"]["unit"], shown["y"]["unit"]) == units


def test_a_scatter_click_lands_on_the_data():
    """What the page does with a click: shown number / factor = the base-unit number."""
    _, resolved = render.render_dataset(iq(), CASES["scatter iq"][1], Style(), "svg", display=True)
    shown = resolved["shown"]
    assert shown["x"]["factor"] == pytest.approx(1000.0)          # mV shown, V stored
    assert 0.5 / shown["x"]["factor"] == pytest.approx(0.5e-3)
