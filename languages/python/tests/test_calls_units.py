"""Annotation calls are written in the numbers an axis shows (plan 26, F-1409, F-1700).

A matplotlib call such as `axhline(1.5)` means 1.5 of what the axis shows when the view was
saved (1.5 V). When the axis shows another prefix (mV: a value was left out; MHz: a preset fixes
the prefix), the same number is somewhere else in the data. Such a call is left out with a note
naming it (`plot`, the Figure page and every export alike), and updating files to a style that
would move a call is refused for that file, saying why.
"""

import warnings

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import api, render
from lbd.plot.presets import PresetStore
from lbd.plot.render import RenderWarning
from lbd.plot.style import Style, StyleWarning

BAND = {"method": "axhspan", "args": [1.9, 2.1], "kwargs": {"alpha": 0.2, "label": "drive band"}}
THRESHOLD = {"method": "axhline", "args": [1.5], "kwargs": {"label": "threshold 1.5 V"}}
MARK = {"mark": "hline", "y": 1.5}


def drive_and_response() -> lbd.Dataset:
    """Drive about 2 V, Response about 5 mV: with Drive the axis shows V, without it mV."""
    d = lbd.Dataset(title="R01c")
    t = np.linspace(0, 1, 50)
    d.add_axis("t", t, unit="s", label="Time")
    d.add_value("Drive", 2 + 0.05 * np.sin(8 * t), axes="t", unit="V")
    d.add_value("Response", 5e-3 * np.sin(8 * t), axes="t", unit="V")
    d.plot = {"kind": "curve", "values": ["Drive", "Response"], "annotations": [BAND, THRESHOLD, MARK]}
    return d


def notes(draw):
    """(what `draw` returns, the texts of the warnings it gave)."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        out = draw()
    return out, [str(w.message) for w in caught]


def flat_lines(ax, axis="y"):
    return [float((ln.get_ydata() if axis == "y" else ln.get_xdata())[0]) for ln in ax.lines]


def test_the_saved_view_draws_its_calls_without_a_note():
    fig, said = notes(lambda: lp.plot(drive_and_response()))
    assert not [n for n in said if "left out" in n]
    ax = fig.axes[0]
    assert len(ax.patches) == 1                                          # the band
    assert 1.5 in flat_lines(ax)


def test_calls_written_for_volts_are_left_out_when_the_axis_shows_millivolts():
    fig, said = notes(lambda: lp.plot(drive_and_response(), values=["Response"]))
    left = [n for n in said if "left out" in n]
    assert len(left) == 1 and left[0].startswith(
        "annotations[0] (axhspan 'drive band') and [1] (axhline 'threshold 1.5 V') are left out: they were written for the vertical axis in V, "
        "which now shows mV")
    ax = fig.axes[0]
    assert len(ax.patches) == 0                                          # no band at 1.9–2.1 mV
    assert 1.5 not in flat_lines(ax)                                     # no line at 1.5 mV
    assert 1500.0 in flat_lines(ax)                                      # the mark: on its data (1.5 V)
    labels = [t.get_text() for t in ax.get_legend().get_texts()] if ax.get_legend() else []
    assert "drive band" not in labels and "threshold 1.5 V" not in labels


def test_a_call_added_for_the_axis_as_shown_now_is_drawn():
    mine = {"method": "axhline", "args": [4.0]}                          # 4 mV, written now
    fig, said = notes(lambda: lp.plot(drive_and_response(), values=["Response"], annotations=[BAND, THRESHOLD, mine]))
    assert [n for n in said if "left out" in n]
    assert 4.0 in flat_lines(fig.axes[0])


def test_the_figure_page_and_its_export_leave_them_out_too(tmp_path):
    d = drive_and_response()
    path = tmp_path / "r01c.lbd"
    d.save(path)
    spec = {**d.plot, "values": ["Response"]}
    pictures = []
    for fmt, display in (("svg", True), ("svg", False), ("png", False), ("pdf", False)):
        (data, _), said = notes(lambda: render.render_file(path, spec, Style(), fmt, display=display, saved=False))
        assert [n for n in said if "are left out" in n], fmt
        pictures.append(data)
    own = tmp_path / "own.svg"
    _, said = notes(lambda: lp.save(lp.plot(path, values=["Response"], style=Style()), own, style=Style()))
    assert [n for n in said if "are left out" in n]
    for svg in (pictures[0].decode(), pictures[1].decode(), own.read_text(encoding="utf-8")):
        assert "drive band" not in svg and "threshold" not in svg


def test_calls_on_the_axis_that_keeps_its_prefix_stay():
    """An axvline on the time axis (s, the same with or without Drive) stays."""
    d = drive_and_response()
    d.plot = {**d.plot, "annotations": [{"method": "axvline", "args": [0.5]}, THRESHOLD]}
    fig, said = notes(lambda: lp.plot(d, values=["Response"]))
    assert [n for n in said if n.startswith("annotations[1] (axhline 'threshold 1.5 V') is left out")]
    assert 0.5 in flat_lines(fig.axes[0], "x")


# ---- Update files to a style that fixes another prefix (F-1700) -----------------------------------

@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "config"))
    api._WARNED_DIFFERENT.clear()
    PresetStore().save("journal", {"rcparams": {"figure.figsize": [85 / 25.4, 64 / 25.4]}})


def resonance(tmp_path):
    d = lbd.Dataset(title="R04")
    f = np.linspace(4.99e9, 5.01e9, 101)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.5 / (1 + ((f - 5e9) / 1e6) ** 2), axes="freq", label="Signal")
    d.plot = {"kind": "curve", "annotations": [{"mark": "vline", "x": 5e9},
                                               {"method": "axvline", "args": [5.0], "kwargs": {"color": "red"}}]}
    d.set_style("journal")
    p = tmp_path / "r04.lbd"
    d.save(p)
    return p


def test_restyle_to_a_fixed_prefix_that_moves_a_call_leaves_the_file_and_says_why(tmp_path, config):
    p = resonance(tmp_path)
    PresetStore().save("journal", {"rcparams": {"figure.figsize": [85 / 25.4, 64 / 25.4]}, "quantities": {"freq": {"prefix": "M"}}})
    before = lbd.load(p).style_base
    with pytest.warns(StyleWarning, match=r"r04.lbd: not restyled: its annotations\[1\] \(axvline\) is written for "
                      r"the horizontal axis in GHz; with this style it shows MHz"):
        done = lp.restyle(p, "journal")
    assert done == []
    assert lbd.load(p).style_base == before


def test_restyle_that_keeps_the_prefixes_goes_on(tmp_path, config):
    p = resonance(tmp_path)
    PresetStore().save("journal", {"rcparams": {"figure.figsize": [120 / 25.4, 64 / 25.4]}})
    assert lp.restyle(p, "journal") == [p]
    assert round(lbd.load(p).style_base["rcparams"]["figure.figsize"][0] * 25.4) == 120


def test_calls_moved_names_the_calls(tmp_path, config):
    p = resonance(tmp_path)
    old = lp.load_style("journal")
    new = lp.load_style({"rcparams": {"figure.figsize": [85 / 25.4, 64 / 25.4]}, "quantities": {"freq": {"prefix": "M"}}})
    why = render.calls_moved(lbd.load(p), old, new)
    assert why == ("its annotations[1] (axvline) is written for the horizontal axis in GHz; with this style it "
                   "shows MHz, so the call would be somewhere else in the data: open the file on the Figure page "
                   "to change the call or the style")
    assert render.calls_moved(lbd.load(p), old, old) is None
