"""The small set of files the oracles run over, written by Python on every test run.

Each file stands for a shape that check 2's corpus (R01–R34, `planning/project-check/rounds/
check-2-corpus/gen_realistic.py`) showed to matter: saved views that fill every group (titles,
labels, limits, ticks with and without their labels, curve looks, matplotlib calls), file
styles, odd units, metadata groups, single numbers, newer-LBD keys and the "loud" files of class
C6 (a saved view that is easy to see where it must not be). The ids keep the corpus's names, so a
finding's "R04" is the file `R04-heatmap-db.lbd` here too.

The views are of view version 2 and the styles of style version 4 (plan 28a): matplotlib's own
settings (`axes.title`, `rcparams["font.size"]` …), and every position in the file's numbers (a
line at 5 GHz is `axvline(5e9)`, whatever prefix the axis shows).

`write_all(folder, only=())` writes them (or those of `only`) and returns {id: path}; the seeded
random browser runs use them too (`viewer/tests/e2e/random_walk.py`). `FILES` describes each one
(`Fixture`): what its saved view holds, so an oracle can pick the files it is about without
opening them (`ids(*tags)`).
Fixed seeds: the same numbers every run (ids and `created` are new on every save).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, FrozenSet, Iterable

import h5py
import numpy as np

import lbd

CREATED = "2026-11-20T14:30:00+08:00"


@dataclass(frozen=True)
class Fixture:
    """One file of the set: its id (R01, poison-curve …), its file name, what it holds (`tags`)
    and how it is made."""

    id: str
    name: str
    make: Callable[[], lbd.Dataset]
    tags: FrozenSet[str] = field(default_factory=frozenset)
    after: Callable[[Path], None] = lambda path: None     # a change made with h5py after the save


FILES: Dict[str, Fixture] = {}


def fixture(fid: str, name: str, *tags: str, after: Callable[[Path], None] = lambda path: None):
    def register(make):
        FILES[fid] = Fixture(fid, f"{fid}-{name}.lbd", make, frozenset(tags), after)
        return make
    return register


def dataset(title: str) -> lbd.Dataset:
    return lbd.Dataset(title=title, description=f"oracle fixture: {title}", created=CREATED)


def with_default_style(d: lbd.Dataset) -> lbd.Dataset:
    """The style saved whole in the file, as Save view writes it (`style_base` of the default)."""
    d.set_style("default")
    return d


# ---- shared data -----------------------------------------------------------------------------

def two_db_curves(d: lbd.Dataset) -> None:
    """R01's data: a transmission and a reflection in dB on one frequency axis."""
    f = np.linspace(4.9e9, 5.1e9, 401)
    lorentz = 1 / (1 + (2 * (f - 5.0e9) / 4e6) ** 2)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21_dB", -0.5 - 12 * lorentz + 0.05 * np.sin(f / 7e6), axes="freq", unit="dB", label="Transmission")
    d.add_value("S11_dB", -14 + 13 * lorentz + 0.05 * np.cos(f / 5e6), axes="freq", unit="dB", label="Reflection")


def two_volt_curves(d: lbd.Dataset) -> None:
    """R01c's data: a drive of about 2 V and a response of about 5 mV, so leaving out the drive
    changes the vertical axis's automatic prefix from V to mV (lead L4)."""
    t = np.linspace(0, 1e-3, 301)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("big", 2.0 + 0.1 * np.sin(2 * np.pi * t / 2e-4), axes="t", unit="V", label="Drive")
    d.add_value("small", 5e-3 * np.cos(2 * np.pi * t / 3e-4), axes="t", unit="V", label="Response")


def power_freq_s21(d: lbd.Dataset, npow: int = 31, nf: int = 201) -> None:
    """R04's data: complex S21 over power × frequency, a resonance that moves with power."""
    rng = np.random.default_rng(4)
    p = np.linspace(-60, 0, npow)
    f = np.linspace(4.99e9, 5.01e9, nf)
    f0 = 5.0e9 - 1.5e6 * 10 ** (p / 20)
    s = 1 - 0.8 / (1 + 2j * (f[None, :] - f0[:, None]) / 0.8e6)
    s = s * np.exp(-2j * np.pi * f[None, :] * 3e-9) + 0.005 * (rng.normal(size=s.shape) + 1j * rng.normal(size=s.shape))
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", s, axes=["power", "freq"], label="S21")


def iq_clouds(d: lbd.Dataset, n: int = 2000) -> None:
    """R06's data: single shots of two prepared states, two clouds side by side in the I/Q plane."""
    rng = np.random.default_rng(6)
    d.add_axis("prep", elements=["ground", "excited"], label="Prepared state")
    d.add_axis("shot", np.arange(n), label="Shot")
    z = np.empty((2, n), complex)
    for k, centre in enumerate((-1e-3, 1e-3)):
        z[k] = (centre + rng.normal(0, 0.3e-3, n)) + 1j * rng.normal(0, 0.3e-3, n)
    d.add_value("IQ", z, axes=["prep", "shot"], unit="V", label="Readout")


def series_s21(d: lbd.Dataset) -> None:
    """R08's data: complex S21 and a flat reference over power (5) × frequency (401)."""
    rng = np.random.default_rng(8)
    p = np.array([-50.0, -40, -30, -20, -10])
    f = np.linspace(6.99e9, 7.01e9, 401)
    f0 = 7e9 - 1e6 * 10 ** (p / 20)
    s = 1 - 0.7 / (1 + 2j * (f[None, :] - f0[:, None]) / 1e6) + 0.003 * rng.normal(size=(5, 401))
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", s, axes=["power", "freq"], label="S21")
    d.add_value("S21_ref", np.ones((5, 401)) * (0.98 + 0.01j), axes=["power", "freq"], label="S21 reference")


def density(d: lbd.Dataset) -> None:
    """R10's data: a complex 4 × 4 density matrix at three times."""
    rng = np.random.default_rng(10)
    rhos = []
    for _ in range(3):
        a = rng.normal(size=(4, 4)) + 1j * rng.normal(size=(4, 4))
        r = a @ a.conj().T
        rhos.append(r / np.trace(r).real)
    d.add_axis("t", np.array([0.0, 1e-6, 2e-6]), unit="s", label="Time")
    d.add_value("rho", np.array(rhos), axes="t", shape=(4, 4),
                elements=[["00", "01", "10", "11"], ["00", "01", "10", "11"]], label="Density matrix")


def qubit_bars(d: lbd.Dataset) -> None:
    d.add_axis("qubit", elements=["Q1", "Q2", "Q3", "Q4"], label="Qubit")
    d.add_value("T1", np.array([45e-6, 61e-6, 38e-6, 52e-6]), axes="qubit", unit="s", label="T1")
    d.add_value("T2", np.array([30e-6, 72e-6, 22e-6, 40e-6]), axes="qubit", unit="s", label="T2 echo")


# ---- saved views -------------------------------------------------------------------------------

R01_VIEW = {
    "kind": "curve", "values": ["S21_dB", "S11_dB"],
    "axes": {"title": "Resonator at 5 GHz", "ylabel": "Magnitude"},
    "calls": [
        {"method": "axhspan", "args": [-1, 1], "kwargs": {"color": "0.85", "alpha": 0.5, "label": "±1 dB"}},
        {"method": "axhline", "args": [-3], "kwargs": {"color": "C2", "linestyle": "--", "label": "−3 dB"}},
    ],
}
R04_VIEW = {
    "kind": "heatmap", "values": ["S21"], "complex": "db", "x": "freq", "y": "power",
    "mappable": {"clim": [-20, 0]},
    "axes": {"xticks": [4.995e9, 5.0e9, 5.005e9], "xticklabels": ["-5 MHz", "f0", "+5 MHz"]},
    "kwargs": {"colorbar": {"label": "|S21|"}},
    "calls": [
        {"method": "axvline", "args": [5.0e9], "kwargs": {"color": "white", "linestyle": ":"}},
        {"method": "axvline", "args": [5.001e9], "kwargs": {"color": "red", "linewidth": 0.8}},   # in Hz, as stored
    ],
}
R08_VIEW = {
    "kind": "curve", "values": ["S21"], "series": "power", "complex": "db",
    "lines": [
        {"value": "S21", "index": 0, "color": "#0072B2", "linestyle": "-", "label": "-50 dBm"},
        {"value": "S21", "index": 2, "color": "#D55E00", "linestyle": "--", "label": "-30 dBm"},
        {"value": "S21", "index": 4, "color": "#009E73", "linestyle": ":", "marker": "o", "markersize": 2,
         "label": "-10 dBm"},
    ],
}
# The legend beside the plot is matplotlib's figure legend, with its own place (plan 28a, D4)
OUTSIDE_RIGHT = {"kwargs": {"legend": {"loc": "outside right upper"}}}
OUTSIDE_TOP = {"kwargs": {"legend": {"loc": "outside upper center"}}}


def copy(view: dict) -> dict:
    return json.loads(json.dumps(view))


def with_title(view: dict, title: str) -> dict:
    """`view` with `axes.title` set (the other axes properties kept)."""
    view = copy(view)
    view["axes"] = {**view.get("axes", {}), "title": title}
    return view


# ---- the files ---------------------------------------------------------------------------------

@fixture("R01", "two-curves-annotated", "saved_view", "calls")
def r01():
    d = dataset("two curves annotated")
    two_db_curves(d)
    d.plot = copy(R01_VIEW)
    return with_default_style(d)


@fixture("R01p", "legend-right-8pt", "saved_view", "calls")
def r01p():
    """R01 as persona P1 had it (F-1203): 8 pt text and the legend outside right."""
    d = r01()
    d.style = {"rcparams": {"font.size": 8}, **OUTSIDE_RIGHT}
    return d


@fixture("R01c", "two-curves-volts", "saved_view", "calls")
def r01c():
    """Its vertical axis shows V; leaving out the 2 V drive makes it mV. The calls are in volts
    (the file's numbers), so they stay on their data."""
    d = dataset("drive and response")
    two_volt_curves(d)
    d.plot = {"kind": "curve", "values": ["big", "small"], "axes": {"title": "Drive and response", "ylabel": "Voltage"},
              "calls": [{"method": "axhspan", "args": [1.9, 2.1], "kwargs": {"color": "0.85", "label": "drive band"}},
                        {"method": "axhline", "args": [1.5], "kwargs": {"color": "C3", "label": "threshold 1.5 V"}}]}
    return with_default_style(d)


@fixture("R02","two-curves-page-calls", "saved_view", "calls")
def r02():
    """R01's band and line as the Figure page's add-buttons write them (a call with its look in
    its arguments), and a text placed with annotate."""
    d = dataset("two curves, the page's calls")
    two_db_curves(d)
    view = copy(R01_VIEW)
    view["calls"] = [{"method": "axhspan", "args": [-1, 1], "kwargs": {"color": "0.85", "alpha": 0.5, "label": "±1 dB"}},
                     {"method": "axhline", "args": [-3], "kwargs": {"color": "C2", "linestyle": "--", "label": "−3 dB"}},
                     {"method": "annotate", "args": ["dip", [5.0e9, -12]], "kwargs": {"color": "C3"}}]
    d.plot = view
    return with_default_style(d)


@fixture("R02c", "two-curves-volts-page-calls", "saved_view", "calls")
def r02c():
    """R01c with an automatic vertical label (no typed one): it shows the unit with its prefix."""
    d = dataset("drive and response, the page's calls")
    two_volt_curves(d)
    d.plot = {"kind": "curve", "values": ["big", "small"], "axes": {"title": "Drive and response"},
              "calls": [{"method": "axhspan", "args": [1.9, 2.1], "kwargs": {"color": "0.85", "label": "drive band"}},
                        {"method": "axhline", "args": [1.5], "kwargs": {"color": "C3", "label": "threshold 1.5 V"}}]}
    return with_default_style(d)


@fixture("R03", "right-axis", "saved_view", "calls")
def r03():
    d = dataset("right axis")
    t = np.linspace(0, 3600, 721)
    d.add_axis("time", t, unit="s", label="Time")
    d.add_value("V_bias", 1e-3 * (1 + 0.2 * np.sin(t / 300)), axes="time", unit="V", label="Bias")
    d.add_value("T_MXC", 0.010 + 2.0 * np.exp(-t / 400), axes="time", unit="K", label="Mixing chamber")
    d.plot = {"kind": "curve", "values": ["V_bias", "T_MXC"], "right": ["T_MXC"],
              "axes": {"xlabel": "Elapsed time"}, "right_axes": {"ylabel": "Temperature", "yscale": "log"},
              "calls": [{"on": "right_axes", "method": "axhspan", "args": [0.009, 0.02],
                         "kwargs": {"color": "C1", "alpha": 0.15, "label": "base"}}]}
    d.style = copy(OUTSIDE_RIGHT)
    return with_default_style(d)


@fixture("R04", "heatmap-db", "saved_view", "calls", "ticks")
def r04():
    d = dataset("heatmap db")
    power_freq_s21(d)
    d.plot = copy(R04_VIEW)
    return with_default_style(d)


@fixture("R05", "map-3d-slider", "saved_view", "calls", "ticks")
def r05():
    d = dataset("map 3d slider")
    phi = np.linspace(-0.5, 0.5, 41)
    f = np.linspace(4e9, 6e9, 101)
    p = np.array([-40.0, -30, -20])
    fr = 5e9 + 0.8e9 * np.cos(np.pi * phi)
    a = np.empty((41, 101, 3))
    for k, pk in enumerate(p):
        a[:, :, k] = 1 - (0.6 + 0.01 * pk) / (1 + (2 * (f[None, :] - fr[:, None]) / 30e6) ** 2)
    d.add_axis("flux", phi, unit="", label="Flux")
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_axis("power", p, unit="dBm", label="Power")
    d.add_value("amp", a, axes=["flux", "freq", "power"], unit="V", label="Amplitude")
    d.plot = {"kind": "heatmap", "values": ["amp"], "x": "flux", "y": "freq", "index": {"power": -1},
              "axes": {"xlim": [-0.4, 0.4], "xticks": [-0.4, -0.2, 0, 0.2, 0.4],
                       "title": r"$|S_{21}|$ at the highest power"},
              "calls": [{"method": "axvline", "args": [0.0], "kwargs": {"color": "white", "label": "sweet spot"}}]}
    return with_default_style(d)


@fixture("R06", "iq-two-clouds", "saved_view", "calls")
def r06():
    """Equal axes (`aspect` equal with `adjustable` datalim) and two circles placed in volts."""
    d = dataset("iq two clouds")
    iq_clouds(d)
    d.plot = {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep",
              "axes": {"aspect": "equal", "adjustable": "datalim"},
              "calls": [
                  {"patch": "Ellipse", "args": [[-1.0e-3, 0.0], 1.8e-3, 1.8e-3], "kwargs": {"fill": False, "color": "C0", "label": "ground"}},
                  {"patch": "Ellipse", "args": [[1.0e-3, 0.0], 1.8e-3, 1.8e-3], "kwargs": {"fill": False, "color": "C1", "label": "excited"}}]}
    return with_default_style(d)


@fixture("R07", "value-vs-value", "saved_view")
def r07():
    rng = np.random.default_rng(7)
    d = dataset("value vs value")
    n = 500
    d.add_axis("n", np.arange(n), label="Point")
    i = rng.normal(0, 1e-3, n)
    d.add_value("I", i, axes="n", unit="V")
    d.add_value("Q", 0.5 * i + rng.normal(0, 0.3e-3, n), axes="n", unit="V")
    d.add_value("T", 0.02 + 0.01 * rng.random(n), axes="n", unit="K", label="Temperature")
    d.plot = {"kind": "scatter", "values": ["Q"], "x": "I", "color": "T", "all": ["n"]}
    return with_default_style(d)


@fixture("R08", "series-looks", "saved_view", "curve_looks")
def r08():
    d = dataset("series looks")
    series_s21(d)
    d.plot = copy(R08_VIEW)
    d.style = copy(OUTSIDE_TOP)
    return with_default_style(d)


@fixture("R08i", "series-looks-legend-inside", "saved_view", "curve_looks")
def r08i():
    """R08 with the legend inside the plot (F-1202 said inside places were right)."""
    d = r08()
    d.style = {"rcparams": {"legend.loc": "upper right"}}
    return d


@fixture("R09", "value-as-x", "saved_view")
def r09():
    rng = np.random.default_rng(9)
    d = dataset("value as x")
    n = 300
    d.add_axis("n", np.arange(n), label="Point")
    mag = rng.uniform(0.1, 1.0, n) * 1e-3
    d.add_value("mag", mag, axes="n", unit="V", label="Magnitude")
    d.add_value("phase", np.arctan(mag / 3e-4) + 0.02 * rng.normal(size=n), axes="n", unit="rad", label="Phase")
    d.plot = {"kind": "curve", "values": ["phase"], "x": "mag"}
    return with_default_style(d)


@fixture("R10", "matrix-density", "saved_view", "own_choices")
def r10():
    d = dataset("matrix density")
    density(d)
    d.plot = {"kind": "matrix", "values": ["rho"], "complex": "re_im",
              "lbd": {"matrix": {"numbers": True, "digits": 2, "range": "signed"}},
              "axes": {"title": "Density matrix at t = 0"}}
    return with_default_style(d)


@fixture("R11", "bars-elements", "saved_view", "own_choices")
def r11():
    d = dataset("bars elements")
    qubit_bars(d)
    d.plot = {"kind": "bars", "values": ["T1", "T2"], "lbd": {"bars": {"layout": "grouped", "numbers": True}}}
    return with_default_style(d)


@fixture("R11b", "bars-stacked", "saved_view", "own_choices")
def r11b():
    d = dataset("bars elements stacked")
    qubit_bars(d)
    d.plot = {"kind": "bars", "values": ["T1", "T2"], "lbd": {"bars": {"layout": "stacked", "numbers": True}}}
    return with_default_style(d)


@fixture("R12", "bars3d-angle", "saved_view", "calls", "own_choices")
def r12():
    """The 3D view as the arguments of matplotlib's calls (`kwargs.view_init`, `set_box_aspect`)."""
    d = dataset("bars3d angle")
    density(d)
    d.plot = {"kind": "bars3d", "values": ["rho"], "complex": "abs",
              "kwargs": {"view_init": {"elev": 25, "azim": -60}, "set_box_aspect": {"zoom": 0.9}},
              "calls": [{"method": "text2D", "args": [0.02, 0.95, "|00>"]}]}
    return with_default_style(d)


@fixture("R13", "variable-sweep", "saved_view", "calls", "own_choices")
def r13():
    rng = np.random.default_rng(13)
    d = dataset("variable sweep")
    d.add_group("scan")
    d.add_axis("power", group="scan", unit="dBm", label="Power")
    d.add_axis("freq", group="scan", unit="Hz", label="Frequency")
    d.add_value("S21", axes=["power", "freq"], dtype="complex128", label="S21")
    for p in np.linspace(-50, -10, 9):
        f0 = 7e9 - 2e6 * 10 ** (p / 20)
        n = 30 + int(-p / 2)
        f = np.linspace(f0 - 3e6, f0 + 3e6, n)
        d.write(power=p, freq=f, S21=1 - 0.8 / (1 + 2j * (f - f0) / 0.6e6) + 0.01 * rng.normal(size=n))
    d.plot = {"kind": "heatmap", "values": ["S21"], "complex": "db", "lbd": {"heatmap": {"cells": "rows"}},
              "calls": [{"method": "axvline", "args": [7.0e9], "kwargs": {"color": "white"}},
                        {"method": "axhline", "args": [-30], "kwargs": {"color": "white", "linestyle": ":"}}]}
    return with_default_style(d)


@fixture("R14", "noise-loglog", "saved_view", "calls", "ticks")
def r14():
    rng = np.random.default_rng(14)
    d = dataset("noise loglog")
    f = np.logspace(0, 6, 601)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("psd", 1e-15 * (1 + 1e3 / f) * np.exp(0.1 * rng.normal(size=f.size)), axes="freq", unit="V²/Hz", label="Noise")
    d.plot = {"kind": "curve", "values": ["psd"],
              "axes": {"xscale": "log", "yscale": "log", "xticks": [1, 1e2, 1e4, 1e6],
                       "yticks": [1e-15, 1e-13, 1e-12], "yticklabels": ["1f", "100f", "1p"]},
              "calls": [{"method": "axhline", "args": [1e-15], "kwargs": {"color": "0.5", "label": "white noise"}}]}
    return with_default_style(d)


def _newer_keys(path: Path, style_section: bool) -> None:
    """R16: what a newer LBD could have written, put in with h5py (lbd refuses to write it): an
    unknown setting, an unknown `/plot` attribute, and (R16 only) an unknown section of the file's
    own style."""
    with h5py.File(path, "r+") as f:
        g = f["plot"]
        spec = json.loads(g.attrs["spec"])
        spec["future_key"] = {"from": "LBD 9"}
        g.attrs["spec"] = json.dumps(spec)
        g.attrs["future_attribute"] = "kept?"
        if style_section:
            style = json.loads(g.attrs["style"]) if "style" in g.attrs else {"lbd_style": 4}
            style["future_section"] = {"glow": True}
            g.attrs["style"] = json.dumps(style)


@fixture("R16", "newer-lbd-keys", "saved_view", "calls", "newer", after=lambda p: _newer_keys(p, True))
def r16():
    d = dataset("newer lbd keys")
    two_db_curves(d)
    d.plot = copy(R01_VIEW)
    return with_default_style(d)


@fixture("R16s", "newer-lbd-keys-no-style", "saved_view", "calls", "newer", after=lambda p: _newer_keys(p, False))
def r16s():
    d = dataset("newer lbd keys, no style section")
    two_db_curves(d)
    d.plot = copy(R01_VIEW)
    return with_default_style(d)


def _newer_version(path: Path) -> None:
    with h5py.File(path, "r+") as f:
        f.attrs["lbd_version"] = "3.1"


@fixture("R16b", "newer-lbd-version", "saved_view", "calls", "newer", after=_newer_version)
def r16b():
    d = dataset("newer lbd version")
    two_db_curves(d)
    d.plot = copy(R01_VIEW)
    return with_default_style(d)


def _older_lbd(path: Path) -> None:
    """R18: a saved view, own style changes and complete style as LBD 2 wrote them (view version
    1, style version 3), put in with h5py (lbd writes only this LBD's versions)."""
    with h5py.File(path, "r+") as f:
        g = f["plot"]
        g.attrs["spec"] = json.dumps({"kind": "curve", "values": ["S21_dB"], "title": "Old title", "x_scale": "log",
                                      "annotations": [{"mark": "vline", "x": 5.0e9}]})
        g.attrs["style"] = json.dumps({"lbd_style": 3, "figure": {"font": {"size_pt": 8}}})
        g.attrs["style_base"] = json.dumps({"figure": {"width_mm": 120}})


@fixture("R18", "older-lbd-view-and-style", "older", after=_older_lbd)
def r18():
    """A file an older LBD saved a view and style in: none of it is read (spec §1.5); it draws as
    a file without a saved view, with the preset it names, and reading it says so once each."""
    d = dataset("older lbd view and style")
    two_db_curves(d)
    d.plot = {"kind": "curve"}
    return with_default_style(d)


@fixture("R17", "style-name-only", "saved_view", "calls")
def r17():
    """A saved view with only a preset's name, no complete style (an older writer)."""
    d = dataset("style name only")
    two_db_curves(d)
    d.plot = copy(R01_VIEW)
    d.style_name = "default"
    return d


@fixture("R20", "style-every-section", "saved_view", "curve_looks")
def r20():
    """A file's own style with a setting in every part: rcParams, a call's arguments, quantities."""
    d = dataset("style every section")
    series_s21(d)
    d.plot = copy(R08_VIEW)
    colors = ["#332288", "#88CCEE", "#44AA99", "#117733", "#999933"]
    d.style = {
        "rcparams": {"figure.figsize": [120 / 25.4, 75 / 25.4], "figure.facecolor": "#fafafa",
                     "font.family": ["serif"], "font.size": 8,
                     "axes.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.linestyle": ":", "legend.frameon": True,
                     "axes.prop_cycle": f"cycler('color', {colors!r})"},
        **copy(OUTSIDE_RIGHT),
        "quantities": {"freq": {"prefix": "M"}, "S21.db": {"vmin": -15, "vmax": 1}},
    }
    return with_default_style(d)


@fixture("R22", "metadata-zoo", "metadata")
def r22():
    d = dataset("metadata zoo")
    d.add_axis("x", np.linspace(0, 1, 11), unit="s")
    d.add_value("y", np.linspace(0, 1, 11) ** 2, axes="x", unit="V")
    d.add_value("outcome", np.array([0, 1, 1, 0, 2, 1, 0, 0, 1, 2, 1]), axes="x", categories=["g", "e", "f"])
    d.meta = {
        "fridge": {"name": "Triton 2", "stage": {"mxc": {"T_mK": 11.5, "heater": {"on": False}}}},
        # a group with an entry named "array" (F-1302: taken for LBD's own summary of a large array)
        "det": {"array": "A3", "gain": 2},
        "matrix": np.eye(5), "Ω_load": 50.0, "key with spaces": "spaces", "T_mK": 12, "on": True,
        "i8": np.int8(-8), "u16": np.uint16(60000), "f32": np.float32(1.5), "notes": "line one\nline two",
        "names": ["alpha", "beta", "γ"],
    }
    return d


@fixture("R23", "long-names", "saved_view", "odd_units")
def r23():
    d = dataset("long names " + "with a title that is long enough to be cut in a list " * 2)
    t = np.linspace(0, 1, 101)
    axis = "position_along_the_sample_measured_from_the_left_edge_in_cm"
    long1 = "a_value_name_that_is_exactly_sixty_characters_long_for_tests"
    d.add_axis(axis, t * 1e-2, unit="m", label="Position")
    d.add_value(long1, np.sin(6 * t), axes=axis, unit="V/cm", label="Field strength along the sample")
    d.add_value("signal", np.cos(6 * t), axes=axis, unit="a.u.", label="Signal")
    d.add_value("temp_C", 20 + t, axes=axis, unit="°C", label="Temperature")
    d.add_value("R_ohm", 50 + t, axes=axis, unit="Ω", label="Resistance")
    d.plot = {"kind": "curve", "values": [long1, "temp_C"],
              "axes": {"title": ("A title of one hundred characters: " + "x" * 100)[:100],
                       "ylabel": r"$E_\parallel$ along the sample"}}
    return with_default_style(d)


@fixture("R24", "single-numbers", "numbers")
def r24():
    d = dataset("single numbers")
    d.add_value("T1", 45e-6, unit="s", label="T1")
    d.add_value("T2", 30e-6, unit="s", label="T2")
    d.add_value("f_q", 5.123e9, unit="Hz", label="Qubit frequency")
    d.add_value("fidelity", 0.987, label="Readout fidelity")
    return d


@fixture("R24c", "single-numbers-bars", "numbers", "saved_view")
def r24c():
    """R24 with a saved view of bars of two numbers, as a script writes it (F-1417)."""
    d = r24()
    d.plot = {"kind": "bars", "values": ["T1", "T2"], "axes": {"title": "Coherence times"}}
    return d


@fixture("R26", "constant", "edge")
def r26():
    d = dataset("constant")
    d.add_axis("y", np.linspace(-1, 1, 21), unit="V")
    d.add_axis("x", np.linspace(0, 1, 51), unit="s")
    d.add_value("curve", np.full(51, 2.5e-3), axes="x", unit="V")
    d.add_value("map", np.full((21, 51), 7.0), axes=["y", "x"], unit="K")
    return d


@fixture("R28", "one-point", "edge")
def r28():
    d = dataset("one point")
    d.add_axis("x", np.array([0.0]), unit="s")
    d.add_value("v", np.array([1e-3]), axes="x", unit="V")
    return d


@fixture("R30", "units-maps", "odd_units")
def r30():
    """Maps whose vertical axis has a unit of each kind (whole, prefixed, combined, off the list):
    saved cuts are named by that axis's position (F-1305: "V/cm" became "V-cm")."""
    d = dataset("units maps")
    x = np.linspace(0, 1e-3, 21)
    d.add_axis("t", x, unit="s", label="Time")
    for name, unit, values in (("field", "V/cm", [0.001, 0.002, 0.003]), ("bias", "V", [0.000125, 0.00025, 0.0005]),
                               ("drive", "kHz", [1.0, 2.0, 3.0]), ("gain", "a.u.", [1.0, 2.0, 3.0])):
        d.add_axis(f"{name}_axis", np.asarray(values), unit=unit, label=name.capitalize())
        d.add_value(name, np.outer(np.arange(1.0, 4.0), np.sin(x * 1e4)), axes=[f"{name}_axis", "t"], unit="V")
    return d


@fixture("families", "histogram-families", "edge")
def families():
    """Data families for the automatic bins (class C7, `check-2-lib/families.py`): one cluster
    with 1 % far outliers, whole numbers stored as floats (as MATLAB and most instruments write
    them), and a constant of a few mV."""
    rng = np.random.default_rng(31)
    n = 10_000
    d = dataset("histogram families")
    d.add_axis("n", np.arange(n), label="Shot")
    body = rng.normal(0, 1, n)
    outliers = rng.random(n) < 0.01
    body[outliers] = rng.normal(0, 50, outliers.sum())
    d.add_value("outliers", body, axes="n", unit="V")
    d.add_value("whole", rng.integers(0, 6, n).astype(float), axes="n", label="Counts")
    d.add_value("constant", np.full(n, 2.5e-3), axes="n", unit="V")
    return d


def _loud(d: lbd.Dataset, spec: dict, x_range, y_range, prefix_quantity: str, looks: bool) -> lbd.Dataset:
    """Class C6's "loud" saved view: every group set to something easy to find in a picture: a red
    band over half the plot, a title, limits to 1 % of the range, magenta curve looks, a 30 pt
    font, a fixed prefix "n" and a dark figure background. Ranges are the file's numbers."""
    spec = dict(spec, axes={"title": "LOUD TITLE"})
    if x_range is not None:
        spec["axes"]["xlim"] = [x_range[0], x_range[0] + 0.01 * (x_range[1] - x_range[0])]
    spec["calls"] = [{"method": "axhspan", "args": [y_range[0], (y_range[0] + y_range[1]) / 2],
                      "kwargs": {"color": "#ff0000", "alpha": 1.0, "label": "LOUD band"}}]
    if looks:
        spec["lines"] = [{"value": spec["values"][0], "color": "#ff00ff", "linewidth": 4}]
    d.plot = spec
    d.style = {"rcparams": {"figure.facecolor": "#202020", "font.size": 30},
               "quantities": {prefix_quantity: {"prefix": "n"}}}
    return with_default_style(d)


@fixture("poison-curve", "loud", "saved_view", "calls", "loud")
def poison_curve():
    d = dataset("loud curve")
    t = np.linspace(0, 1e-3, 201)
    d.add_axis("t", t, unit="s")
    d.add_value("v", np.sin(2 * np.pi * t / 2e-4), axes="t", unit="V")
    return _loud(d, {"kind": "curve", "values": ["v"]}, (0, 1e-3), (-1, 1), "t", True)


@fixture("poison-heatmap", "loud", "saved_view", "calls", "loud")
def poison_heatmap():
    d = dataset("loud heatmap")
    power_freq_s21(d, npow=11, nf=101)
    return _loud(d, {"kind": "heatmap", "values": ["S21"], "complex": "db"}, (4.99e9, 5.01e9), (-60, 0), "freq", False)


@fixture("poison-scatter", "loud", "saved_view", "calls", "loud")
def poison_scatter():
    d = dataset("loud scatter")
    iq_clouds(d, n=500)
    return _loud(d, {"kind": "scatter", "values": ["IQ"], "complex": "iq", "color": "prep"}, (-2e-3, 2e-3),
                 (-2e-3, 2e-3), "IQ", False)


@fixture("poison-bars3d", "loud", "saved_view", "calls", "loud")
def poison_bars3d():
    """3D bars with a 30 pt font: the export and `lp.plot` placed the box differently (F-1310)."""
    d = dataset("loud bars3d")
    density(d)
    d.plot = {"kind": "bars3d", "values": ["rho"], "complex": "abs", "axes": {"title": "LOUD TITLE"},
              "calls": [{"method": "text2D", "args": [0.02, 0.95, "LOUD"], "kwargs": {"color": "#ff0000", "fontsize": 30}}]}
    d.style = {"rcparams": {"figure.facecolor": "#202020", "font.size": 30}}
    return with_default_style(d)


def write_all(folder: Path, only: Iterable[str] = ()) -> Dict[str, Path]:
    """Write every file of `FILES` (or those of `only`) into `folder`; {id: path}."""
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for f in (FILES[i] for i in only) if only else FILES.values():
        path = folder / f.name
        f.make().save(path)
        f.after(path)
        out[f.id] = path
    return out


def ids(*with_tags: str, without: tuple = ()) -> list:
    """The ids of the files that have every tag of `with_tags` and none of `without`."""
    return [f.id for f in FILES.values() if set(with_tags) <= f.tags and not (set(without) & f.tags)]
