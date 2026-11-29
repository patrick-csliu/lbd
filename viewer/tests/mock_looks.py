"""Saved views, styles and annotations on files the mock data already has (plan 27 §3b.1–3): every
plot type with a saved view, styles set the three ways the Figure page offers (its Style section,
All style settings, View as JSON…), and calls, on about 40 files of Lab library/, Panels/ and
Examples/, not all. Each file says what it shows (mock_cases.stamp, with mock.style and mock.view).

The views are of view version 2 and the styles of style version 4 (plan 28a): matplotlib's own
settings (`axes.title`, `rcparams["font.size"]`, `kwargs.colorbar.fraction` …) and LBD's own
choices (`lbd.matrix.numbers`, `lbd.legend.show`). Every position is in the file's numbers (a line
at 7 GHz is `axvline(7e9)`, whatever prefix the axis shows).

The looks are written as a user's script would: `lbd.set_plot(path, spec=..., style=...)` on the
finished file, then `stamp`. The files' `style_name` and `style_base` are left alone (the style
combinations S1–S18 are mock_styles.py's).

`LOOKS` is the one table: a row per file, its case id `look-<plot type>-<n>`. Which row covers what
(ids without "look-"):

- **Plot types:** Curves (curves-1 to 17), Heat map (heatmap-1 to 12), Matrix (matrix-1, 2), Bars
  (bars-1 to 3), 3D bars (bars3d-1), Histogram (histogram-1, 2: Explore draws it; a figure draws the
  automatic type, with a note, so these rows expect "warn"), Scatter (scatter-1 to 3).
- **Their cases:** a variable sweep's map (heatmap-3; also heatmap-4, heatmap-7); complex views:
  magnitude (heatmap-3, curves-10), dB (heatmap-2, heatmap-10, curves-15), phase (curves-3,
  curves-11 in degrees, unwrapped), the I/Q plane (scatter-1, scatter-3), magnitude and phase
  (bars3d-1); a right-hand axis (curves-1, curves-14 chosen; curves-8 by unit); log axes
  (`axes.yscale`: curves-2, -4, -9, -13, -17; `axes.xscale`: heatmap-6; `right_axes.yscale`:
  curves-14; heatmap-12 a log colour scale); a slice at a chosen point (heatmap-1, heatmap-11,
  curves-12, matrix-2, bars3d-1, histogram-1); a value as the horizontal axis (curves-2, scatter-2).
- **Style section** (`set_with` "Style section", the Common fields): width and height
  (`figure.figsize`: curves-2, bars3d-1, bars-2, curves-16), font (curves-2) and size (curves-2,
  bars3d-1, curves-17), line width (curves-2, -4, -10), markers (curves-2, -10), ticks in/out
  (heatmap-4, curves-11, curves-17), grid (curves-4, curves-9, histogram-1, -2), colour map
  (heatmap-3, heatmap-4, heatmap-11, scatter-2), DPI (heatmap-3, curves-9); the legend's Show
  (`lbd.legend.show`: curves-3, -4, -7, -10; off: curves-15), Where: inside (`legend.loc`:
  curves-7), outside right (`kwargs.legend.loc`: curves-3, curves-10), outside top (curves-4), and
  Position (`kwargs.legend.bbox_to_anchor` with `legend.borderaxespad` 0: curves-7).
- **All style settings** (`set_with` "All style settings", any other setting): open frame
  (`axes.spines.*`: heatmap-1, curves-8, curves-13), tick length (heatmap-5, curves-13), title
  weight (matrix-1), label pads (heatmap-5, curves-13), the colour bar (`kwargs.colorbar`: heatmap-1,
  heatmap-6, heatmap-9), dashed lines (curves-12), the right-hand axis' line style
  (`kwargs.right_lines`: curves-8), quantities: a colour range (heatmap-1, -2, -6, -9, -10), a log
  scale (heatmap-12), a unit prefix (heatmap-1, -2, -5, -8, -10, scatter-1), a label as the key
  (heatmap-6); face colours (heatmap-8, heatmap-9, bars-3); matrix cells (`kwargs.matrix_cells`:
  matrix-1, -2), scatter markers (`kwargs.scatter`, `scatter.marker`: scatter-1, -3), bars
  (`lbd.bars.width`: bars-3), rcParams no form has a word for (curves-1, bars-1, curves-5,
  heatmap-7, curves-14).
- **View as JSON…** (`set_with` "JSON only"): view settings no Figure page field edits: an `axes`
  property (`xmargin`: curves-1, curves-14; `facecolor`: curves-6, bars-1; `ymargin`: curves-5) and
  `mappable.alpha` (heatmap-7). The same rows have the page's view settings too: `lines` records
  (curves-1, -5, -6, -14), ticks (`axes.yticks`: curves-1, heatmap-7, curves-6; `yticks` with
  `yticklabels`: bars-1, curves-5), limits (`axes.ylim`, `right_axes.ylim`,
  `mappable.clim`: curves-1, heatmap-7, curves-6, curves-14), the right-hand axis
  (`right`, `right_axes.ylabel`, `right_axes.yscale`: curves-1, curves-14).
- **Calls:** `axhline` (curves-1, bars-1, curves-8, heatmap-8, curves-16), `axvline` (heatmap-1,
  heatmap-2, curves-4, heatmap-10, heatmap-11), `axvspan` (heatmap-2, curves-5, curves-6, curves-9),
  `axhspan` (heatmap-8), `annotate` (curves-2, heatmap-2, bars3d-1, curves-6, scatter-1, scatter-3,
  curves-16), `text` (heatmap-5, heatmap-12, scatter-1), `plot` (a point: scatter-1); on data axes
  (heatmap-2, -5, -8, -10, -12, curves-5, curves-6, scatter-1, scatter-3) and in axes fractions
  (curves-2, heatmap-2, bars3d-1, scatter-1, scatter-3, curves-16). With a label, so the legend
  lists them: curves-1, -4, -5, -6, -8, -9, heatmap-2, -8 (legend on), scatter-1, bars-1 (the bars'
  legend is made after the calls, plan 28a); heatmap-10's one entry gets no legend (Show automatic
  needs two).
- **Title, axis labels** (curves-2, curves-13, heatmap-1, -4, -5, -9, matrix-1, bars3d-1, bars-2,
  scatter-1, scatter-2) and a style **description** (heatmap-5, curves-12; the file's own
  description is the case's, from `stamp`).

Lab library files are picked by path from `mock_library.write_library`'s default 300 files. A
smaller Library (`--files`, the tests' 30) doesn't have them all: a row whose file wasn't written
is left out, and so is a file without an id (a labels case written before format 1.1, left as it
is). The Panels/ and Examples/ rows alone cover every plot type and each of the three ways
(`test_mock_looks.py` checks it), so a small Library only has fewer looks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from mock_cases import MockCase, stamp

# The three ways the Figure page sets a look (plan 27 §3b.2; plan 28a §6).
STYLE_SECTION, ALL_SETTINGS, JSON_ONLY = "Style section", "All style settings", "JSON only"
WAYS = (STYLE_SECTION, ALL_SETTINGS, JSON_ONLY)
# The plot types of the Figure page's Plot section, as a saved view names them.
PLOT_TYPES = {"curve": "Curves", "heatmap": "Heat map", "matrix": "Matrix", "bars": "Bars",
              "bars3d": "3D bars", "histogram": "Histogram", "scatter": "Scatter"}

# The style settings of the Figure page's Style section: the Common fields
# (viewer/web/src/styleFields.ts COMMON) and the legend's drag (StyleCommon.tsx).
STYLE_SECTION_KEYS = frozenset({
    *(f"rcparams.{k}" for k in (
        "figure.figsize", "font.family", "font.size", "axes.titlesize", "axes.labelsize", "xtick.direction",
        "ytick.direction", "axes.prop_cycle", "legend.loc", "legend.fontsize", "legend.frameon", "image.cmap",
        "savefig.dpi", "axes.linewidth", "axes.grid", "lines.linewidth", "lines.markersize", "lines.marker",
        "legend.borderaxespad")),
    "kwargs.scatter.s", "kwargs.legend.loc", "kwargs.legend.bbox_to_anchor", "lbd.legend.show"})
# The view settings the Figure page's fields edit (Title, labels, Limits, Ticks, Log, Equal axes,
# the 3D angle, the colour bar's ticks and label); the other properties of these groups only the
# View as JSON… window edits. Data choices, `lines`, `calls` and `lbd` have their page controls.
PAGE_VIEW_KEYS = frozenset({
    *(f"axes.{k}" for k in ("title", "xlabel", "ylabel", "xlim", "ylim", "xticks", "xticklabels", "yticks",
                            "yticklabels", "xscale", "yscale", "aspect", "adjustable")),
    *(f"right_axes.{k}" for k in ("ylabel", "ylim", "yticks", "yticklabels", "yscale")),
    "mappable.clim", "mappable.norm", "kwargs.colorbar.ticks", "kwargs.colorbar.label",
    "kwargs.view_init.elev", "kwargs.view_init.azim", "kwargs.view_init.roll", "kwargs.set_box_aspect.zoom"})
VIEW_GROUPS = ("axes", "right_axes", "mappable", "kwargs")

HISTOGRAM_NOTE = "the saved view is a histogram, which figures don't draw"

MM = 1 / 25.4                       # inches per mm: figure.figsize is in inches


def size(width_mm: float, height_mm: float) -> List[float]:
    """`figure.figsize` for a size in mm."""
    return [width_mm * MM, height_mm * MM]


@dataclass
class Look:
    """One row of LOOKS: a file and the look it gets."""

    path: str                       # relative to the mock folder
    case: str                       # its id, "look-<n>"
    words: str                      # the look in words
    tests: str                      # what it tests, one sentence
    spec: Optional[Dict[str, Any]]  # the saved view (the whole of it), None: the file's own is kept
    style: Dict[str, Any]           # the file's own style changes
    set_with: str                   # one of WAYS
    own: str                        # the style changes in words
    view: str                       # the saved view in words
    message: List[str] = field(default_factory=list)   # a warning's words (a histogram in a figure)

    @property
    def kind(self) -> str:
        return (self.spec or {}).get("kind", "auto")


def keys(style: Dict[str, Any], prefix: str = "") -> List[str]:
    """The exact setting paths of a style's changes: `rcparams.font.size`, `kwargs.legend.loc`,
    `quantities.<name>.vmin` …"""
    out: List[str] = []
    for k, v in style.items():
        if prefix == "" and k == "rcparams":          # matplotlib's names hold dots themselves
            out += [f"rcparams.{name}" for name in v]
        elif isinstance(v, dict):
            out += keys(v, f"{prefix}{k}.")
        else:
            out.append(f"{prefix}{k}")
    return out


def json_view_keys(spec: Optional[Dict[str, Any]]) -> List[str]:
    """The view's settings only the View as JSON… window edits: the properties of its groups that
    no Figure page field has (`axes.xmargin`, `mappable.alpha` …)."""
    found = [k for k in keys({g: (spec or {})[g] for g in VIEW_GROUPS if g in (spec or {})})]
    return [k for k in found if k not in PAGE_VIEW_KEYS]


def settings(look: Look) -> List[str]:
    """The exact keys a look changes: its style's paths, and `plot.<path>` for the saved view's
    settings only JSON edits."""
    return keys(look.style) + [f"plot.{k}" for k in json_view_keys(look.spec)]


def check_way(look: Look) -> None:
    """A row's `set_with` agrees with its settings, so mock.style says how the look was made."""
    if look.set_with not in WAYS:
        raise ValueError(f"{look.case}: set_with must be one of {WAYS}, not {look.set_with!r}")
    outside = [k for k in keys(look.style) if k not in STYLE_SECTION_KEYS]
    json_only = [f"plot.{k}" for k in json_view_keys(look.spec)]
    if look.set_with == STYLE_SECTION and (outside or json_only):
        raise ValueError(f"{look.case}: the Style section has no {', '.join(outside + json_only)}")
    if look.set_with == ALL_SETTINGS and (json_only or not outside):
        raise ValueError(f"{look.case}: All style settings, but " +
                         (f"{', '.join(json_only)} are JSON only" if json_only else "every setting is in the Style section"))
    if look.set_with == JSON_ONLY and not json_only:
        raise ValueError(f"{look.case}: JSON only, but no view setting in it needs JSON (the Figure page edits "
                         f"{', '.join(sorted(PAGE_VIEW_KEYS))})")


LIB = "Lab library/Shared/"
P = "Panels/"
E = "Examples/"
OUTSIDE_RIGHT = {"loc": "outside right upper"}       # kwargs.legend: matplotlib's figure legend (D4)
OUTSIDE_TOP = {"loc": "outside upper center"}

LOOKS: List[Look] = [
    # 1 ------------------------------------------------------------------ Panels and Examples
    Look(P + "6 rabi.lbd", "look-curves-1", "curves with a right-hand axis set in JSON",
         "Curves with a chosen right-hand axis, its own label and range, line records, tick positions, an "
         "axes margin set in JSON and rcParams of All style settings.",
         {"kind": "curve", "values": ["population", "phase"], "right": ["phase"],
          "right_axes": {"ylabel": "Phase", "yscale": "linear", "ylim": [0, 0.15]},
          "lines": [{"value": "population", "color": "#0072B2", "marker": "o", "markersize": 3,
                     "label": "population"},
                    {"value": "phase", "color": "#D55E00", "linestyle": "--", "label": "phase"}],
          "axes": {"yticks": [0, 0.5, 1], "ylim": [0, 1], "xmargin": 0},
          "calls": [{"method": "axhline", "args": [0.5], "kwargs": {"color": "0.5", "label": "half"}}]},
         {"rcparams": {"xtick.major.pad": 2, "ytick.major.pad": 2}},
         JSON_ONLY, "tick numbers closer to the axes (xtick.major.pad, ytick.major.pad)",
         "curves, phase on a right-hand axis with its label and range, 2 line records, y ticks as "
         "positions, limits on y and right, no x margin (axes.xmargin, JSON), 1 call (axhline) with a label"),
    Look(P + "8 mixed axes.lbd", "look-curves-2", "a value against another value, log scale",
         "One value as the horizontal axis of another, on a log vertical axis, with the Style section's "
         "size, font, line width and markers.",
         {"kind": "curve", "values": ["Q_i"], "x": "f0",
          "axes": {"yscale": "log", "title": "Two values", "xlabel": "Resonance", "ylabel": "Internal Q"},
          "calls": [{"method": "annotate", "args": ["one point per power"],
                     "kwargs": {"xy": [0.05, 0.9], "xycoords": "axes fraction", "fontsize": 8}}]},
         {"rcparams": {"figure.figsize": size(120, 80), "font.family": ["DejaVu Serif"], "font.size": 11,
                       "lines.linewidth": 1.5, "lines.marker": "o"}},
         STYLE_SECTION, "120 × 80 mm, DejaVu Serif 11 pt, line width 1.5 pt, markers o",
         "curves of a value against a value, log y, title and axis labels, 1 annotate call in axes fraction"),
    Look(P + "10 one value.lbd", "look-curves-3", "the phase as curves, legend outside right",
         "A complex value's phase as one curve per point of an axis, with the legend outside on the right.",
         {"kind": "curve", "x": "frequency", "series": "power", "complex": "phase"},
         {"lbd": {"legend": {"show": "on"}}, "kwargs": {"legend": dict(OUTSIDE_RIGHT)}},
         STYLE_SECTION, "legend on, outside right",
         "curves of the phase, one per power"),
    Look(P + "7 spectroscopy 3d.lbd", "look-heatmap-1", "a slice of a 3-D value with a fixed colour range",
         "A heat map of a 3-D value at a chosen point of its third axis, with a fixed colour range and "
         "unit prefix, a wider colour bar and an open frame.",
         {"kind": "heatmap", "values": ["amplitude"], "x": "frequency", "y": "flux", "index": {"qubit_power": 2},
          "axes": {"title": "At the last point"}, "kwargs": {"colorbar": {"label": "Amplitude"}},
          "calls": [{"method": "axvline", "args": [5.0e9], "kwargs": {"color": "white"}}]},
         {"rcparams": {"axes.spines.top": False, "axes.spines.right": False},
          "kwargs": {"colorbar": {"fraction": 0.08, "pad": 0.02}},
          "quantities": {"amplitude": {"vmin": 0.0001, "vmax": 0.001, "prefix": "m"}}},
         ALL_SETTINGS, "open frame, colour bar 8 % wide with a 2 % gap, amplitude from 0.1 to 1 mV in mV",
         "heat map, a slice at the third point, title and colour bar label, 1 call (axvline)"),
    Look(E + "2026/resonator/power_sweep.lbd", "look-heatmap-2", "a heat map in dB with calls on the data",
         "A complex value in dB as a heat map with fixed scales, and matplotlib calls on the data axes "
         "(in Hz, the file's numbers) and in axes fractions.",
         {"kind": "heatmap", "values": ["S21"], "complex": "db",
          "calls": [
              {"method": "axvline", "args": [7.0e9], "kwargs": {"color": "white", "linestyle": ":", "label": "centre"}},
              {"method": "axvspan", "args": [6.995e9, 7.005e9], "kwargs": {"color": "white", "alpha": 0.15}},
              {"method": "annotate", "args": ["dip"], "kwargs": {"xy": [7.0e9, -30], "xytext": [0.7, 0.85],
                                                                "textcoords": "axes fraction", "color": "white",
                                                                "arrowprops": {"arrowstyle": "->", "color": "white"}}}]},
         {"lbd": {"legend": {"show": "on"}}, "rcparams": {"legend.frameon": True},
          "quantities": {"S21.db": {"vmin": -15, "vmax": 0}, "freq": {"prefix": "G"}}},
         ALL_SETTINGS, "legend on with a frame, S21 in dB from -15 to 0, frequency in GHz",
         "heat map in dB, 3 calls (axvline with a label, axvspan, annotate from the data to axes fraction)"),
    Look(P + "13 variable sweep.lbd", "look-heatmap-3", "a variable sweep's map, magnitude",
         "A variable sweep (an axis group) drawn as a map of its magnitude, with the Style section's colour "
         "map and DPI.",
         {"kind": "heatmap", "values": ["S21"], "complex": "abs"},
         {"rcparams": {"savefig.dpi": 300, "image.cmap": "magma"}},
         STYLE_SECTION, "colour map magma, 300 dpi",
         "heat map of a variable sweep, magnitude"),
    Look(P + "17 assignment matrix.lbd", "look-matrix-1", "a matrix with its numbers",
         "A matrix with two-digit numbers on a 0-to-1 colour range, a larger bold title and other cell lines.",
         {"kind": "matrix", "values": ["probability"], "axes": {"title": "Assignment"},
          "lbd": {"matrix": {"numbers": True, "digits": 2, "range": "unit"}}},
         {"rcparams": {"axes.titlesize": 14, "axes.titleweight": "bold"},
          "kwargs": {"matrix_cells": {"edgecolors": "black", "linewidth": 1}}},
         ALL_SETTINGS, "title 14 pt bold, black lines of 1 pt between the cells",
         "matrix, numbers with 2 digits, range 0 to 1, title"),
    Look(P + "18 bars.lbd", "look-bars-1", "bars with labelled lines and named ticks",
         "Bars of two values with two labelled lines, vertical ticks given texts and a plot face colour "
         "set in JSON.",
         {"kind": "bars", "values": ["population", "error"],
          "axes": {"yticks": [0, 0.5, 1], "yticklabels": ["none", "half", "all"], "facecolor": "#fbfbf6"},
          "calls": [{"method": "axhline", "args": [0.5], "kwargs": {"color": "0.4", "label": "half"}},
                    {"method": "axhline", "args": [0.05], "kwargs": {"color": "#D55E00", "linestyle": "--",
                                                                     "label": "limit"}}]},
         {"rcparams": {"hatch.linewidth": 0.5, "axes.labelweight": "bold"}},
         JSON_ONLY, "bold axis labels (axes.labelweight)",
         "bars, 2 calls (axhline) with labels, y ticks as positions with texts, plot face #fbfbf6 (axes.facecolor, JSON)"),
    Look(P + "9 many values.lbd", "look-curves-4", "many curves on a log axis, legend outside top",
         "Several curves of one unit on a log vertical axis, with a grid, wider lines and the legend "
         "outside at the top.",
         {"kind": "curve", "values": ["T_4K", "T_50K", "T_mxc", "T_still"], "axes": {"yscale": "log"},
          "calls": [{"method": "axvline", "args": [18000], "kwargs": {"color": "0.3", "label": "half way"}}]},
         {"rcparams": {"axes.grid": True, "lines.linewidth": 1.2}, "lbd": {"legend": {"show": "on"}},
          "kwargs": {"legend": dict(OUTSIDE_TOP)}},
         STYLE_SECTION, "grid, line width 1.2 pt, legend on, outside top",
         "curves of 4 values, log y, 1 call (axvline) with a label"),
    Look(P + "11 single shot iq.lbd", "look-histogram-1", "a histogram (Explore draws it)",
         "A saved histogram: Explore draws it; a figure draws the automatic plot type instead, with a note.",
         {"kind": "histogram", "values": ["I"], "all": ["shot"], "index": {"readout_power": 1},
          "lbd": {"histogram": {"bins": 30, "hist_y": "fraction"}}},
         {"rcparams": {"axes.grid": True}},
         STYLE_SECTION, "grid",
         "histogram of all shots, 30 bins, as fractions",
         message=[HISTOGRAM_NOTE]),
    Look(P + "22 uneven curve.lbd", "look-curves-5", "a curve with a line record and named ticks",
         "A curve with points, its own look (a line record), ticks with texts, a band call and a margin "
         "set in JSON.",
         {"kind": "curve", "values": ["signal"],
          "lines": [{"value": "signal", "color": "#009E73", "linestyle": "-.", "linewidth": 1.5, "label": "signal"}],
          "axes": {"yticks": [0, 0.5, 1], "yticklabels": ["low", "mid", "high"], "ymargin": 0.1},
          "calls": [{"method": "axvspan", "args": [0.2, 0.4],
                     "kwargs": {"color": "#009E73", "alpha": 0.1, "label": "region"}}]},
         {"rcparams": {"lines.marker": ".", "lines.dash_capstyle": "round"}, "quantities": {"x": {"prefix": ""}}},
         JSON_ONLY, "points (lines.marker), round dash ends (lines.dash_capstyle), x in V without a prefix",
         "curve, 1 line record, y ticks as positions with texts, a y margin (axes.ymargin, JSON), "
         "1 call (axvspan) with a label"),
    Look(P + "14 triangle.lbd", "look-heatmap-4", "a triangle of points as a heat map",
         "A variable sweep whose rows get shorter, as a heat map with the Style section's colour map and "
         "outward ticks.",
         {"kind": "heatmap", "values": ["S"], "axes": {"title": "Triangle", "xlabel": "Inner", "ylabel": "Outer"}},
         {"rcparams": {"image.cmap": "cividis", "xtick.direction": "out", "ytick.direction": "out"}},
         STYLE_SECTION, "colour map cividis, ticks out",
         "heat map, title and axis labels"),
    Look(P + "19 curved grid.lbd", "look-heatmap-5", "a curved grid with a text call",
         "A heat map on a curved grid with longer outward ticks, label gaps and a style description.",
         {"kind": "heatmap", "values": ["g"], "axes": {"title": "Curved grid", "xlabel": "Across", "ylabel": "Up"},
          "calls": [{"method": "text", "args": [0.25, 0.5, "edge"], "kwargs": {"color": "white", "fontsize": 8}}]},
         {"description": "Ticks out and long, labels further from the numbers",
          "rcparams": {"xtick.direction": "out", "ytick.direction": "out", "xtick.major.size": 6,
                       "ytick.major.size": 6, "axes.labelpad": 8},
          "quantities": {"x": {"prefix": ""}, "y": {"prefix": ""}}},
         ALL_SETTINGS, "ticks out and 6 pt long, label pad 8 pt, axes in V without a prefix, a description",
         "heat map, title and axis labels, 1 call (text) on the data"),
    Look(P + "21 log axis map.lbd", "look-heatmap-6", "a log axis map with a log colour scale",
         "A heat map on a log-spaced axis with a colour range keyed by the value's label, and a narrower "
         "colour bar.",
         {"kind": "heatmap", "x": "f", "y": "a", "axes": {"xscale": "log"}},
         {"kwargs": {"colorbar": {"fraction": 0.03}},
          "quantities": {"Gain": {"vmin": -60, "vmax": 0, "cmap": "viridis"}}},
         ALL_SETTINGS, "colour bar 3 % wide, Gain (by its label) from -60 to 0 dB",
         "heat map, log x"),
    Look(P + "15 adaptive map.lbd", "look-heatmap-7", "an adaptive map with limits and ticks",
         "Scattered points as a map, with limits on every axis, tick positions and a see-through colour set "
         "in JSON.",
         {"kind": "heatmap", "values": ["z"],
          "axes": {"xlim": [-0.8, 0.8], "ylim": [-0.8, 0.8], "xticks": [-0.5, 0, 0.5], "yticks": [-0.5, 0, 0.5]},
          "mappable": {"clim": [0, 1], "alpha": 0.9}, "kwargs": {"colorbar": {"ticks": [0, 0.5, 1]}}},
         {"rcparams": {"axes.titlecolor": "0.3"}},
         JSON_ONLY, "a grey title (axes.titlecolor)",
         "heat map of scattered points, limits on x, y and colour, ticks as positions on x, y and colour, "
         "colours at 90 % (mappable.alpha, JSON)"),
    Look(P + "16 density matrix.lbd", "look-bars3d-1", "3D bars of magnitude and phase",
         "A complex matrix as 3D bars, the height its magnitude and the colour its phase, with only text "
         "annotation (an annotate call in axes fractions).",
         {"kind": "bars3d", "values": ["rho"], "complex": "abs_phase", "index": {"amp": 1},
          "axes": {"title": "Halfway"}, "kwargs": {"view_init": {"elev": 30, "azim": -60}},
          "calls": [{"method": "annotate", "args": ["magnitude and phase"],
                     "kwargs": {"xy": [0.5, 0.02], "xycoords": "axes fraction", "ha": "center", "fontsize": 7}}]},
         {"rcparams": {"figure.figsize": size(90, 90), "font.size": 9}},
         STYLE_SECTION, "90 × 90 mm, font 9 pt",
         "3D bars, magnitude and phase, at the second point, view angles, title, 1 annotate in axes fraction"),
    Look(P + "12 tomography.lbd", "look-curves-6", "a vector's elements as curves",
         "A vector data point's elements as curves, with a line record per element, a labelled band, an "
         "arrow, limits, tick positions and a plot face colour set in JSON.",
         {"kind": "curve", "values": ["bloch"],
          "lines": [{"value": "bloch", "index": 0, "color": "#0072B2", "label": "first"},
                    {"value": "bloch", "index": 1, "color": "#E69F00", "label": "second"},
                    {"value": "bloch", "index": 2, "color": "#009E73", "linestyle": ":", "label": "third"}],
          "axes": {"ylim": [-1.1, 1.1], "yticks": [-1, 0, 1], "facecolor": "#fcfcfc"},
          "calls": [{"method": "axvspan", "args": [0.2, 0.3], "kwargs": {"color": "0.8", "label": "band"}},
                    {"method": "annotate", "args": ["here", [0.25, 0]],
                     "kwargs": {"xytext": [0.35, -0.6], "arrowprops": {"arrowstyle": "->"}}}]},
         {"quantities": {"amp": {"prefix": ""}}},
         JSON_ONLY, "amp in V without a prefix",
         "curves of a vector's 3 elements, 3 line records, limits on y, y ticks as positions, a plot face "
         "colour (axes.facecolor, JSON), 1 call (axvspan) with a label, 1 arrow (annotate)"),
    Look(P + "20 uneven map.lbd", "look-heatmap-8", "an uneven map with face colours and calls",
         "A heat map on an uneven grid with face colours, fixed prefixes and calls on the data axes.",
         {"kind": "heatmap", "x": "x", "y": "y",
          "calls": [{"method": "axhline", "args": [3], "kwargs": {"color": "white", "linewidth": 1, "label": "row 3"}},
                    {"method": "axhspan", "args": [6, 7], "kwargs": {"color": "white", "alpha": 0.2}}]},
         {"rcparams": {"figure.facecolor": "#f2f2f2", "axes.facecolor": "#fafaf0"}, "lbd": {"legend": {"show": "on"}},
          "quantities": {"x": {"prefix": ""}, "y": {"prefix": ""}}},
         ALL_SETTINGS, "figure face #f2f2f2, plot face #fafaf0, legend on, x and y in V without a prefix",
         "heat map, 2 calls (axhline with a label, axhspan) on the data"),
    Look(E + "rabi.lbd", "look-curves-7", "two curves, legend at a dragged position",
         "Two curves with the legend shown inside, at a dragged position.",
         {"kind": "curve", "values": ["P1_a", "P1_b"]},
         {"lbd": {"legend": {"show": "on"}}, "rcparams": {"legend.loc": "upper left", "legend.borderaxespad": 0},
          "kwargs": {"legend": {"bbox_to_anchor": [0.55, 0.95]}}},
         STYLE_SECTION, "legend on, upper left, at 0.55 across and 0.95 up",
         "curves of 2 values"),
    Look(E + "temperature_map.lbd", "look-heatmap-9", "a map with its own colour map and range",
         "A heat map whose quantity has its own colour map and range, with a colour bar further from the "
         "plot and a face colour.",
         {"kind": "heatmap", "values": ["temperature"], "axes": {"title": "Map"},
          "kwargs": {"colorbar": {"label": "Temperature"}}},
         {"rcparams": {"figure.facecolor": "#f8f8f8"}, "kwargs": {"colorbar": {"pad": 0.06}},
          "quantities": {"temperature": {"vmin": 300, "vmax": 340, "cmap": "inferno"}}},
         ALL_SETTINGS, "figure face #f8f8f8, colour bar 6 % from the plot, temperature from 300 to 340 K in inferno",
         "heat map, title and colour bar label"),
    Look(E + "2026/readout_iq.lbd", "look-scatter-1", "the I/Q plane with calls",
         "A complex value in the I/Q plane coloured by an axis, with a point, a text and an annotate call "
         "on the data and in axes fractions.",
         {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep",
          "axes": {"xlabel": "I", "ylabel": "Q", "aspect": "equal", "adjustable": "datalim"},
          "calls": [{"method": "plot", "args": [[0], [0]],
                     "kwargs": {"marker": "+", "color": "black", "linestyle": "", "label": "origin"}},
                    {"method": "text", "args": [0, 0, " 0"], "kwargs": {"fontsize": 7}},
                    {"method": "annotate", "args": ["two states"],
                     "kwargs": {"xy": [0.03, 0.92], "xycoords": "axes fraction"}}]},
         {"quantities": {"IQ": {"prefix": "m"}}, "kwargs": {"scatter": {"s": 9, "alpha": 0.4}}},
         ALL_SETTINGS, "IQ in mV, scatter markers 3 pt across at 40 %",
         "scatter in the I/Q plane, coloured by an axis, equal axes, axis labels, 3 calls (plot with a label, "
         "text on the data, annotate in axes fraction)"),
    # 2 ------------------------------------------------------------------ Lab library (default 300 files)
    Look(LIB + "Qubit A/Resonator sweep 20.lbd", "look-heatmap-10", "a sweep in dB with a labelled call",
         "A complex value in dB as a heat map with fixed scales and a labelled call on the data axes (in Hz).",
         {"kind": "heatmap", "values": ["S21"], "complex": "db", "x": "freq", "y": "power",
          "calls": [{"method": "axvline", "args": [7.0e9], "kwargs": {"color": "white", "label": "middle"}}]},
         {"quantities": {"S21.db": {"vmin": -14, "vmax": 0, "cmap": "Blues_r"}, "freq": {"prefix": "G"}}},
         ALL_SETTINGS, "S21 in dB from -14 to 0 in Blues_r, frequency in GHz",
         "heat map in dB, 1 call (axvline) with a label"),
    Look(LIB + "Fridge/T1 23.lbd", "look-bars-2", "a single number as a bar",
         "A single number (a value without axes) as a bar, the only plot type for it.",
         {"kind": "bars", "values": ["T1"], "axes": {"title": "One number"}, "lbd": {"bars": {"numbers": True}}},
         {"rcparams": {"figure.figsize": size(50, 50)}},
         STYLE_SECTION, "50 × 50 mm",
         "bars of a single number, its number shown, title"),
    Look(LIB + "Fridge/Fridge log 59.lbd", "look-curves-8", "a right-hand axis by unit, open frame",
         "Two values of different units, the second on a right-hand axis (automatic, by unit), with an "
         "open frame and dotted right-hand curves.",
         {"kind": "curve", "values": ["P_main", "T_mxc"],
          "calls": [{"method": "axhline", "args": [0.5], "kwargs": {"color": "0.5", "label": "level"}}]},
         {"rcparams": {"axes.spines.top": False, "axes.linewidth": 1}, "kwargs": {"right_lines": {"linestyle": ":"}}},
         ALL_SETTINGS, "no top side, frame 1 pt, right-hand curves dotted",
         "curves, a right-hand axis by unit, 1 call (axhline) with a label"),
    Look(LIB + "Qubit A/Fridge log 44.lbd", "look-curves-9", "a log curve with a grid",
         "A value on a log vertical axis with a grid, 150 dpi and a labelled band.",
         {"kind": "curve", "values": ["P_main"], "axes": {"yscale": "log"},
          "calls": [{"method": "axvspan", "args": [1200, 2400], "kwargs": {"color": "0.85", "label": "pumping"}}]},
         {"rcparams": {"savefig.dpi": 150, "axes.grid": True}},
         STYLE_SECTION, "grid, 150 dpi",
         "curve, log y, 1 call (axvspan) with a label"),
    Look(LIB + "Qubit B/Resonator sweep 5.lbd", "look-curves-10", "magnitude curves with markers",
         "A complex value's magnitude, one curve per point of an axis, with markers, thin lines and the "
         "legend outside on the right.",
         {"kind": "curve", "values": ["S21"], "complex": "abs", "x": "freq", "series": "power"},
         {"rcparams": {"lines.linewidth": 0.7, "lines.marker": "s"}, "lbd": {"legend": {"show": "on"}},
          "kwargs": {"legend": dict(OUTSIDE_RIGHT)}},
         STYLE_SECTION, "line width 0.7 pt, markers s, legend on, outside right",
         "curves of the magnitude, one per power"),
    Look(LIB + "Qubit B/Rabi amplitude 41.lbd", "look-scatter-2", "one value against another as points",
         "A value as the horizontal axis of another, as points coloured by a third value.",
         {"kind": "scatter", "values": ["Q"], "x": "I", "color": "population",
          "axes": {"xlabel": "First", "ylabel": "Second"}},
         {"rcparams": {"image.cmap": "plasma"}},
         STYLE_SECTION, "colour map plasma",
         "scatter of a value against a value, coloured by a value, axis labels"),
    Look(LIB + "Resonator chip 3/Qubit spectroscopy 2.lbd", "look-heatmap-11", "a slice of a 3-D value, last point",
         "A heat map of a 3-D value at the last point of its third axis (index -1), with a line call.",
         {"kind": "heatmap", "values": ["amplitude"], "x": "frequency", "y": "flux", "index": {"qubit_power": -1},
          "calls": [{"method": "axvline", "args": [5.0e9], "kwargs": {"color": "white", "linestyle": "--"}}]},
         {"rcparams": {"image.cmap": "inferno"}},
         STYLE_SECTION, "colour map inferno",
         "heat map, a slice at the last point, 1 call (axvline)"),
    Look(LIB + "Fridge/Resonator sweep 35.lbd", "look-scatter-3", "the I/Q plane coloured by an axis",
         "A complex value in the I/Q plane, coloured by its outer axis, with an arrow and an axes-fraction text.",
         {"kind": "scatter", "values": ["S21"], "complex": "iq", "color": "power",
          "axes": {"aspect": "equal", "adjustable": "datalim"},
          "calls": [{"method": "annotate", "args": ["far", [1.0, 0.0]],
                     "kwargs": {"xytext": [0.6, -0.2], "arrowprops": {"arrowstyle": "->"}}},
                    {"method": "annotate", "args": ["each power a colour"],
                     "kwargs": {"xy": [0.02, 0.02], "xycoords": "axes fraction", "fontsize": 7}}]},
         {"rcparams": {"scatter.marker": "^", "scatter.edgecolors": "black"},
          "kwargs": {"scatter": {"s": 25, "alpha": 0.9, "linewidths": 0.3}}},
         ALL_SETTINGS, "scatter markers ^, 5 pt across, 90 %, with a black 0.3 pt edge",
         "scatter in the I/Q plane, coloured by an axis, equal axes, 1 arrow (annotate), 1 annotate in axes fraction"),
    Look(LIB + "Qubit B/Resonator sweep 65.lbd", "look-curves-11", "the unwrapped phase in degrees",
         "A complex value's phase in degrees without its jumps, with inward-and-outward ticks.",
         {"kind": "curve", "values": ["S21"], "complex": "phase_deg_unwrap", "x": "freq", "series": "power"},
         {"rcparams": {"xtick.direction": "inout", "ytick.direction": "inout"}},
         STYLE_SECTION, "ticks in and out",
         "curves of the phase in degrees, unwrapped, one per power"),
    Look(LIB + "Qubit B/Qubit spectroscopy 17.lbd", "look-curves-12", "curves of a slice in a colour cycle",
         "Curves of a 3-D value at a chosen point of one axis, one per point of another, in a colour cycle "
         "of its own and dashed lines.",
         {"kind": "curve", "values": ["amplitude"], "x": "frequency", "series": "flux", "index": {"qubit_power": 1}},
         {"description": "Four colours of its own, dashed",
          "rcparams": {"axes.prop_cycle": "cycler('color', ['#332288', '#88CCEE', '#117733', '#CC6677'])",
                       "lines.linestyle": "--"}},
         ALL_SETTINGS, "colour cycle of 4, dashed lines, a description",
         "curves, one per flux point, a slice at the second power"),
    Look(LIB + "Qubit A/T1 8.lbd", "look-curves-13", "a decay on a log axis, open frame",
         "A curve on a log vertical axis with an open frame, long outward ticks, no minor ticks, a larger "
         "title and a label gap.",
         {"kind": "curve", "values": ["P1"], "axes": {"yscale": "log", "title": "Decay", "xlabel": "Wait"}},
         {"rcparams": {"axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 13,
                       "xtick.direction": "out", "ytick.direction": "out", "xtick.major.size": 5,
                       "ytick.major.size": 5, "xtick.top": False, "ytick.right": False,
                       "xtick.minor.visible": False, "ytick.minor.visible": False, "axes.labelpad": 6}},
         ALL_SETTINGS, "open frame, title 13 pt, ticks out, 5 pt long, not mirrored, no minor ticks, label pad 6 pt",
         "curve, log y, title and x label"),
    Look(LIB + "Qubit A/Qubit spectroscopy 32.lbd", "look-heatmap-12", "a map with a log colour scale",
         "A heat map with a log colour scale (a quantity's scale) and a text call on the data.",
         {"kind": "heatmap", "values": ["amplitude"], "x": "frequency", "y": "flux",
          "calls": [{"method": "text", "args": [4.6e9, 0.4, "corner"], "kwargs": {"color": "white"}}]},
         {"quantities": {"amplitude": {"scale": "log", "vmin": 0.01, "vmax": 1}}},
         ALL_SETTINGS, "amplitude on a log colour scale from 0.01 to 1 V",
         "heat map, log colour scale, 1 call (text)"),
    Look(LIB + "Fridge/Qubit spectroscopy 47.lbd", "look-matrix-2", "a matrix of a slice",
         "A 3-D value's slice as a matrix, without its numbers.",
         {"kind": "matrix", "values": ["amplitude"], "x": "flux", "y": "qubit_power", "index": {"frequency": 3},
          "lbd": {"matrix": {"numbers": False}}},
         {"kwargs": {"matrix_cells": {"linewidth": 0}}},
         ALL_SETTINGS, "no lines between the cells",
         "matrix of a slice at the fourth frequency, no numbers"),
    Look(LIB + "Qubit B/Fridge log 29.lbd", "look-curves-14", "a right-hand axis on a log scale, in JSON",
         "Two values on two axes, the right one chosen, on a log scale and with its own label, with line "
         "records, limits, tick positions and no margin set in JSON.",
         {"kind": "curve", "values": ["T_mxc", "P_main"], "right": ["P_main"],
          "right_axes": {"yscale": "log", "ylabel": "Pressure", "ylim": [1e-6, 2]},
          "lines": [{"value": "T_mxc", "color": "#0072B2", "linewidth": 1.5},
                    {"value": "P_main", "color": "#CC79A7", "marker": "x"}],
          "axes": {"xlim": [0, 3600], "xticks": [0, 1200, 2400, 3600], "xmargin": 0}},
         {"rcparams": {"legend.handlelength": 3}},
         JSON_ONLY, "longer legend lines (legend.handlelength)",
         "curves, a chosen right-hand axis on a log scale with its label, 2 line records, limits on x and "
         "right, x ticks as positions, no x margin (axes.xmargin, JSON)"),
    Look(LIB + "Qubit A/Resonator sweep 80.lbd", "look-curves-15", "dB curves without a legend",
         "A complex value in dB as curves, with the legend switched off.",
         {"kind": "curve", "values": ["S21"], "complex": "db", "x": "freq", "series": "power"},
         {"lbd": {"legend": {"show": "off"}}},
         STYLE_SECTION, "legend off",
         "curves in dB, one per power"),
    Look(LIB + "Fridge/Rabi amplitude 11.lbd", "look-curves-16", "a wide curve with a panel letter",
         "A curve with a horizontal line call on the data axes and a panel letter, in a wide figure.",
         {"kind": "curve", "values": ["population"],
          "calls": [{"method": "axhline", "args": [0.5], "kwargs": {"color": "0.5", "linestyle": "--"}},
                    {"method": "annotate", "args": ["(a)"],
                     "kwargs": {"xy": [0.01, 0.97], "xycoords": "axes fraction", "va": "top", "fontweight": "bold"}}]},
         {"rcparams": {"figure.figsize": size(170, 60)}},
         STYLE_SECTION, "170 × 60 mm",
         "curve, 1 call (axhline) on the data, a panel letter (annotate in axes fraction)"),
    Look(LIB + "Qubit A/Rabi amplitude 56.lbd", "look-bars-3", "stacked bars with face colours",
         "Bars of two values stacked, with figure and plot face colours.",
         {"kind": "bars", "values": ["I", "Q"], "lbd": {"bars": {"layout": "stacked"}}},
         {"rcparams": {"figure.facecolor": "#fbfbfb", "axes.facecolor": "#f0f4f8"}, "lbd": {"bars": {"width": 0.95}}},
         ALL_SETTINGS, "figure face #fbfbfb, plot face #f0f4f8, bars 0.95 wide",
         "bars, 2 values stacked"),
    Look(LIB + "Qubit B/Fridge log 89.lbd", "look-histogram-2", "a histogram of a log (Explore draws it)",
         "A saved histogram of a curve's values: Explore draws it; a figure draws the automatic plot type "
         "instead, with a note.",
         {"kind": "histogram", "values": ["T_mxc"], "all": ["time"], "lbd": {"histogram": {"hist_style": "outline"}}},
         {"rcparams": {"axes.grid": True}},
         STYLE_SECTION, "grid",
         "histogram of all points, as an outline",
         message=[HISTOGRAM_NOTE]),
    Look(LIB + "Qubit A/Fridge log 104.lbd", "look-curves-17", "a log curve with the font set",
         "A value on a log vertical axis with the Style section's font size and inward ticks.",
         {"kind": "curve", "values": ["T_mxc"], "axes": {"yscale": "log"}},
         {"rcparams": {"font.size": 8, "xtick.direction": "in", "ytick.direction": "in"}},
         STYLE_SECTION, "font 8 pt, ticks in",
         "curve, log y"),
]


def case(look: Look, path: Path) -> MockCase:
    """The row of a look (mock_cases.MockCase), with mock.style and mock.view."""
    kind = PLOT_TYPES.get(look.kind, look.kind)
    return MockCase(
        path=path, case=look.case, words=look.words, tests=look.tests,
        expect="warn" if look.message else "read", kind="look", message=list(look.message),
        style={"name": "none", "base": "none", "own": look.own, "set_with": look.set_with,
               "settings": settings(look)},
        view=f"{kind}: {look.view}" if look.spec else look.view)


def apply(folder: Path) -> List[MockCase]:
    """Give some files of `folder` (the mock data's top folder) a look, as a user's script would
    (`lbd.set_plot`), and stamp each with its row; their rows. A Panels/ or Examples/ file that
    isn't there is an error; a Lab library file is left out when the Library is smaller than its
    default 300 files, or when it has no id (a labels case written before format 1.1)."""
    import lbd

    folder = Path(folder)
    out: List[MockCase] = []
    seen = set()
    for look in LOOKS:
        check_way(look)
        if look.case in seen:
            raise ValueError(f"{look.case} is in LOOKS twice")
        seen.add(look.case)
        path = folder / look.path
        if not path.is_file():
            if look.path.startswith("Lab library/"):
                continue                       # a smaller Library (--files): this row's file wasn't written
            raise FileNotFoundError(f"mock_looks: {path} isn't there (written by mock_values or make_examples), "
                                    f"so {look.case} can't get its look")
        if look.path.startswith("Lab library/") and not lbd.info(path).id:
            continue                           # a labels case (written before format 1.1): left as it is
        if look.spec is not None:
            lbd.set_plot(path, spec=look.spec, style=look.style)
        else:
            lbd.set_plot(path, style=look.style)
        c = case(look, path)
        stamp(c)
        out.append(c)
    return out
