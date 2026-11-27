"""Built-in sample figures: made-up data to check a style with.

No single figure shows every style setting (a colour bar and a legend of curves don't belong
together), so there are a few samples, each made for a group of settings. LBD Viewer's Styles page
draws them as its preview, and [`preview`][lbd.plot.preview] draws them from Python.

The data is fixed (no randomness): a sample looks the same every time, so only the style changes
the picture. Each sample carries its plot settings as its saved view (`d.plot`).
"""

from __future__ import annotations

from typing import Callable, Dict, List

import numpy as np

import lbd


def _curves() -> "lbd.Dataset":
    """Four damped oscillations against time, one per setting: colours, lines, markers, legend."""
    d = lbd.Dataset("Curves")
    t = np.linspace(0, 10, 26)
    setting = np.array([1.0, 2.0, 3.0, 4.0])
    d.add_axis("setting", setting, label="Setting")
    d.add_axis("time", t, unit="s", label="Time")
    signal = np.array([np.exp(-t / (2 + k)) * np.cos(t * (0.6 + 0.15 * k)) * (1 + 0.2 * k) for k in setting])
    d.add_value("signal", signal, axes=("setting", "time"), unit="V", label="Signal")
    d.plot = {"kind": "curve", "values": ["signal"], "x": "time", "series": "setting", "axes": {"title": "Curves"}}
    return d


def _map() -> "lbd.Dataset":
    """A smooth landscape of two bumps over a plane: the colour map and the colour bar."""
    d = lbd.Dataset("Heat map")
    x = np.linspace(0, 10, 61)
    y = np.linspace(0, 8, 49)
    d.add_axis("y", y, unit="mm", label="Position y")
    d.add_axis("x", x, unit="mm", label="Position x")
    xx, yy = np.meshgrid(x, y)
    level = (np.exp(-((xx - 3) ** 2 + (yy - 5) ** 2) / 4) + 0.6 * np.exp(-((xx - 7) ** 2 + (yy - 2.5) ** 2) / 6)
             + 0.05 * np.sin(xx) * np.cos(yy))
    d.add_value("level", level, axes=("y", "x"), unit="V", label="Level")
    d.plot = {"kind": "heatmap", "values": ["level"], "x": "x", "y": "y", "axes": {"title": "Heat map"}}
    return d


def _scatter() -> "lbd.Dataset":
    """Three clouds of points, coloured by group (a short axis with names): markers and legend."""
    d = lbd.Dataset("Scatter")
    n = 60
    d.add_axis("group", np.arange(3), label="Group", elements=["A", "B", "C"])
    d.add_axis("point", np.arange(n), label="Point")
    # sunflower spirals: evenly spread points, the same every time
    k = np.arange(n)
    r = np.sqrt((k + 0.5) / n)
    angle = k * np.pi * (3 - np.sqrt(5))
    centres = [(2.0, 2.0, 1.2), (5.0, 4.5, 1.6), (8.0, 2.5, 1.0)]
    px = np.array([cx + s * r * np.cos(angle) for cx, cy, s in centres])
    py = np.array([cy + s * r * np.sin(angle) for cx, cy, s in centres])
    d.add_value("x_position", px, axes=("group", "point"), unit="mm", label="Position x")
    d.add_value("y_position", py, axes=("group", "point"), unit="mm", label="Position y")
    d.plot = {"kind": "scatter", "values": ["y_position"], "x": "x_position", "color": "group", "axes": {"title": "Scatter"}}
    return d


def _two_axes() -> "lbd.Dataset":
    """Two values in different units against time: the right-hand axis."""
    d = lbd.Dataset("Two axes")
    t = np.linspace(0, 10, 26)
    d.add_axis("time", t, unit="s", label="Time")
    d.add_value("signal", 2 + np.sin(0.8 * t), axes="time", unit="V", label="Signal")
    d.add_value("current", (3 + np.cos(0.5 * t)) * 1e-3, axes="time", unit="A", label="Current")
    d.plot = {"kind": "curve", "values": ["signal", "current"], "x": "time", "right": ["current"],
              "axes": {"title": "Two axes"}}
    return d


# name -> (title, what it shows, how it is made); the order is the Styles page's
_SAMPLES: Dict[str, tuple] = {
    "curves": ("Curves", "colours, lines, markers, legend, title, axis labels, ticks, grid, frame", _curves),
    "map": ("Heat map", "colour map, colour bar and its label", _map),
    "scatter": ("Scatter", "markers, colours by group, legend", _scatter),
    "two_axes": ("Two axes", "the right-hand axis", _two_axes),
}


def names() -> List[str]:
    """The names of the samples, in the order LBD Viewer lists them."""
    return list(_SAMPLES)


def describe() -> List[Dict[str, str]]:
    """Each sample's `name`, `title` (as LBD Viewer's buttons say it) and what it `shows`."""
    return [{"name": n, "title": title, "shows": shows} for n, (title, shows, _) in _SAMPLES.items()]


def sample(name: str) -> "lbd.Dataset":
    """A built-in sample figure's data, with its plot settings as the saved view (`d.plot`).

    Parameters
    ----------
    name : {"curves", "map", "scatter", "two_axes"}
        Which sample.

    Returns
    -------
    lbd.Dataset
        Made-up data in memory (never saved), the same every time.

    Raises
    ------
    ValueError
        `name` is not a sample; the message lists the samples.
    """
    try:
        make: Callable[[], "lbd.Dataset"] = _SAMPLES[name][2]
    except (KeyError, TypeError):
        raise ValueError(f"there is no sample figure {name!r}; the samples are {', '.join(names())}") from None
    return make()
