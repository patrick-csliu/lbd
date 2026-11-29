"""What can't be drawn is refused before drawing, naming the setting (plan 23: F-214, F-215, F-216,
F-218, F-210); what can be drawn is drawn, and a note is only given when it is true. Each case
comes from the engine round of 2026-11-23 (its random run, `runner.py`)."""

import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import render
from lbd.plot.style import Style, StyleError, from_dict

sys.path.insert(0, str(Path(__file__).parents[3] / "viewer" / "tests"))
import mock_values  # noqa: E402


def viewer(tmp_path, d, spec, style=None):
    """The Figure page's route (render_file, saved=False), as the round's render_viewer."""
    p = tmp_path / "f.lbd"
    d.save(p)
    return render.render_file(str(p), spec, style or lp.load_style(), fmt="svg", display=True,
                              warn_unused=False, saved=False)


# ---- F-214: five settings the checks took, that ended in a Python error ----------------------------

def test_a_colour_cycle_reference_is_refused_as_a_cycle_colour():
    with pytest.raises(StyleError, match=r"rcparams\.axes\.prop_cycle.*'C3'"):
        from_dict({"rcparams": {"axes.prop_cycle": "cycler('color', ['C3'])"}})


@pytest.mark.parametrize("call", [
    {"method": "axvspan", "args": [0, 1]},
    {"method": "axvline", "args": [1]},
    {"method": "axhline", "args": [1]},
])
def test_flat_shapes_on_3d_bars_are_refused_naming_the_call(tmp_path, call):
    with pytest.raises(render.RenderError, match=r"calls\[0\].*3D bars"):
        viewer(tmp_path, mock_values.assignment_matrix(True), {"kind": "bars3d", "calls": [call]})


def test_a_limit_too_large_for_the_axis_is_refused_naming_it(tmp_path):
    with pytest.warns(render.RenderWarning, match="log scale"), pytest.raises(render.RenderError, match=r"axes\.xlim"):
        viewer(tmp_path, mock_values.uneven_map(True), {"kind": "heatmap", "axes": {"xscale": "log", "xlim": [35, 1e300]}})


@pytest.mark.parametrize("key", ["legend.numpoints", "legend.scatterpoints"])
def test_rcparams_that_matplotlib_takes_but_cannot_draw_are_refused(key):
    with pytest.raises(StyleError, match=rf"rcparams\.{key}"):
        from_dict({"rcparams": {key: 0}})


def test_one_point_with_an_unwrapped_phase_is_drawn(tmp_path):
    spec = {"kind": "scatter", "values": ["S21"], "x": "S21", "complex": "phase_unwrap",
            "index": {"frequency": 19, "power": -1}}
    svg, _ = viewer(tmp_path, mock_values.one_value(True), spec)
    assert svg.startswith(b"<?xml")


def test_an_error_inside_matplotlib_says_so_instead_of_a_python_error(tmp_path, monkeypatch):
    """Anything matplotlib raises while LBD draws is a RenderError (shown with what to do), not a
    500 'This is a bug'; also from inside the style's rc_context."""
    import matplotlib

    import matplotlib.figure
    import matplotlib.transforms

    def broken(*a, **k):                              # a TypeError raised inside matplotlib
        matplotlib.transforms.Affine2D().rotate("not an angle")
    monkeypatch.setattr(matplotlib.figure.Figure, "savefig", broken)
    with pytest.raises(render.RenderError, match="matplotlib couldn't draw this plot"):
        viewer(tmp_path, mock_values.uneven_map(True), {"kind": "heatmap"})


# ---- F-215: matplotlib's messages name the setting -------------------------------------------------

@pytest.mark.parametrize("key", ["title", "xlabel", "ylabel"])
@pytest.mark.parametrize("text", [r"$\frac{1$", "$$"])
def test_math_text_matplotlib_cannot_read_is_refused_naming_the_setting(tmp_path, key, text):
    with pytest.raises(render.RenderError, match=rf"^axes\.{key}: .*isn't valid math text"):
        viewer(tmp_path, mock_values.uneven_map(True), {"kind": "heatmap", "axes": {key: text}})


def test_math_text_in_the_colour_bar_label_is_refused_naming_it(tmp_path):
    with pytest.raises(render.RenderError, match=r"^kwargs\.colorbar\.label: .*isn't valid math text"):
        viewer(tmp_path, mock_values.uneven_map(True),
               {"kind": "heatmap", "kwargs": {"colorbar": {"label": r"$\frac{1$"}}})


def test_a_label_from_the_file_that_isnt_math_text_is_shown_as_typed_with_a_note(tmp_path):
    d = mock_values.uneven_map(True)
    d.values["value"].label = r"$\frac{1$ gain"
    with pytest.warns(render.RenderWarning, match=r"isn't valid math text.*shown as typed"):
        svg, _ = viewer(tmp_path, d, {"kind": "heatmap"})
    assert svg.startswith(b"<?xml")


@pytest.mark.parametrize("ylim", [[0, 10], [-5, None]])
def test_a_limit_at_or_below_zero_on_a_log_axis_is_refused_naming_it(tmp_path, ylim):
    with pytest.warns(render.RenderWarning, match="log scale"), pytest.raises(render.RenderError, match=r"axes\.ylim.*log"):
        viewer(tmp_path, mock_values.uneven_map(True), {"kind": "heatmap", "axes": {"yscale": "log", "ylim": ylim}})


# ---- F-216: rcparams that would make the export and lp.save differ ---------------------------------

def test_figure_frameon_is_refused_as_a_style_rcparam():
    with pytest.raises(StyleError, match=r"figure\.frameon"):
        from_dict({"rcparams": {"figure.frameon": False}})


def _figure_rcparams():
    """Every figure.* rcparam a style may set, with a value other than matplotlib's default."""
    import matplotlib

    from lbd.plot.style import rcparam_problem

    out = {}
    for key, default in matplotlib.rcParamsDefault.items():
        if not key.startswith("figure.") or rcparam_problem(key):
            continue
        if isinstance(default, bool):
            out[key] = not default
        elif isinstance(default, (int, float)) and not isinstance(default, bool):
            out[key] = default * 0.5 if default else 0.1
    return out


@pytest.mark.parametrize("key, value", sorted(_figure_rcparams().items()))
def test_every_allowed_figure_rcparam_gives_the_same_figure_on_both_routes(tmp_path, key, value):
    """I3 (data file + style → the same figure) for each figure.* rcparam a style may set."""
    import matplotlib.pyplot as plt

    try:
        style = from_dict({"rcparams": {key: value}})
    except StyleError:
        pytest.skip(f"{key}={value!r} isn't a value matplotlib takes")
    d = mock_values.uneven_map(True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")             # e.g. a layout note: the same on both routes
        shown, _ = viewer(tmp_path, d, {"kind": "heatmap"}, style)
        p = tmp_path / "f.lbd"
        exported, _ = render.render_file(str(p), {"kind": "heatmap"}, style, fmt="svg", display=False,
                                         warn_unused=False, saved=False)
        fig = lp.plot(render.without_saved_view(lbd.load(p)), "heatmap", style=style, file_style=False)
        try:
            lp.save(fig, tmp_path / "lp.svg", style=style)
        finally:
            plt.close(fig)
    strip = render_svg_ids
    assert strip(exported) == strip((tmp_path / "lp.svg").read_bytes())


def render_svg_ids(svg: bytes) -> bytes:
    """An SVG without what differs between the routes and runs: ids, and the metadata and title
    (the viewer stores the file's title and creator, lp.save what it is given)."""
    import re

    svg = svg.replace(b"\r\n", b"\n")                 # lp.save writes a text file (Windows: CRLF)
    svg = re.sub(rb"<metadata>.*?</metadata>|<title>.*?</title>|<title/>", b"", svg, flags=re.S)
    return re.sub(rb'(id|clip-path|xlink:href|href)="[^"]*"|url\(#[^)]*\)', b"", svg)


# ---- F-218: numbers in a style are finite ----------------------------------------------------------

def _float_fields(model, prefix=""):
    """(path, field) of every number setting in the Style tree."""
    import typing

    from pydantic import BaseModel

    for name, field in model.model_fields.items():
        ann = field.annotation
        args = [a for a in typing.get_args(ann) if a is not type(None)] or [ann]
        for a in args:
            if isinstance(a, type) and issubclass(a, BaseModel):
                yield from _float_fields(a, f"{prefix}{name}.")
            elif a is float:
                yield f"{prefix}{name}"


def _nested(path, value):
    out = value
    for part in reversed(path.split(".")):
        out = {part: out}
    return out


FLOAT_FIELDS = sorted(set(_float_fields(Style)))


def test_the_style_has_number_settings_to_check():
    assert "lbd.bars.width" in FLOAT_FIELDS and len(FLOAT_FIELDS) >= 5


@pytest.mark.parametrize("path", FLOAT_FIELDS)
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_every_number_setting_refuses_nan_and_infinity(path, value):
    with pytest.raises(StyleError, match=path.replace(".", r"\.")):
        from_dict(_nested(path, value))


def test_a_quantity_limit_refuses_nan():
    with pytest.raises(StyleError, match=r"quantities"):
        from_dict({"quantities": {"y": {"vmin": math.nan}}})


def test_an_rcparam_refuses_nan():
    with pytest.raises(StyleError, match=r"rcparams\.lines\.linewidth"):
        from_dict({"rcparams": {"lines.linewidth": math.nan}})


def test_a_saved_style_is_strict_json():
    json.loads(json.dumps(Style().model_dump(mode="json"), allow_nan=False))


# ---- F-210: notes only when true -------------------------------------------------------------------

def test_3d_bars_draw_letters_without_a_note_that_they_are_ignored():
    import matplotlib.pyplot as plt

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fig = lp.plot(mock_values.assignment_matrix(True), "bars3d", "probability",
                      calls=[{"method": "annotate", "args": ["(a)"], "kwargs": {"xy": [0.02, 0.98], "xycoords": "axes fraction"}}])
    try:
        assert any(t.get_text() == "(a)" for t in fig.texts + fig.axes[0].texts)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("key, empty", [("calls", []), ("axes", {}), ("lines", [])])
def test_an_empty_setting_is_no_setting(key, empty):
    import matplotlib.pyplot as plt

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fig = lp.plot(mock_values.assignment_matrix(True), "bars3d", "probability", **{key: empty})
    plt.close(fig)


# ---- F-211 (polish): the notes are LBD's, in the page's units --------------------------------------

def _notes(tmp_path, d, spec):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        viewer(tmp_path, d, spec)
    return [f"{w.category.__name__}: {w.message}" for w in caught]


def test_a_log_axis_without_positive_values_gets_one_note_in_lbds_words(tmp_path):
    d = lbd.Dataset()
    d.add_axis("state", np.arange(3.0), elements=["a", "b", "c"])
    d.add_value("v", [-1.0, -2.0, -3.0], axes="state")
    notes = _notes(tmp_path, d, {"kind": "bars", "values": ["v"], "axes": {"yscale": "log"}})
    assert [n for n in notes if "log" in n], notes
    assert not [n for n in notes if "UserWarning" in n or "Data has no positive values" in n], notes


def test_a_layout_that_cannot_be_made_is_said_in_lbds_words(tmp_path):
    # (a call's text takes no room in the layout since plan 26, F-1226: an axis label does)
    spec = {"kind": "heatmap", "calls": [{"on": "xaxis", "method": "set_tick_params",
                                                "kwargs": {"labelsize": 2000}}]}
    notes = _notes(tmp_path, mock_values.uneven_map(True), spec)
    assert not [n for n in notes if "UserWarning" in n], notes
    assert len([n for n in notes if "too small" in n]) == 1, notes


def test_a_fixed_scale_at_or_below_0_on_a_log_axis_gets_lbds_note_only(tmp_path):
    """Plan 26, F-1415: matplotlib's "non-positive ylim" said again what LBD's note says."""
    d = lbd.Dataset()
    d.add_axis("f", np.linspace(1, 2, 20))
    d.add_value("v", np.linspace(-14, 0.5, 20), axes="f", unit="dB")
    style = lp.load_style({"quantities": {"v": {"vmin": -15, "vmax": 1}}})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        viewer(tmp_path, d, {"kind": "curve", "values": ["v"], "axes": {"yscale": "log"}}, style)
    notes = [f"{w.category.__name__}: {w.message}" for w in caught]
    assert [n for n in notes if "log scale" in n], notes
    assert not [n for n in notes if "non-positive" in n or "matplotlib:" in n], notes


def test_a_character_the_font_lacks_is_noted_in_words(tmp_path):
    """Plan 26, F-1416: which character, in which text, and what to do; not matplotlib's raw note."""
    d = lbd.Dataset()
    d.add_axis("f", np.linspace(4.995e9, 5.005e9, 21), unit="Hz")
    d.add_value("v", np.linspace(1, 2, 21), axes="f", unit="V")
    style = lp.load_style({"rcparams": {"font.family": ["cmr10"]}})            # shipped with matplotlib
    spec = {"kind": "curve", "axes": {"xticks": [4.996e9, 5e9, 5.004e9], "xticklabels": ["a", "f₀", "b"]}}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        viewer(tmp_path, d, spec, style)
    notes = [str(w.message) for w in caught]
    assert ("The font cmr10 has no '₀' (in the text 'f₀'), so it is drawn as an empty box: write it as math "
            "text between $ signs (e.g. $f_0$), or choose a font that has it") in notes, notes
    assert not [n for n in notes if n.startswith("matplotlib: Glyph")], notes


def test_the_ticks_note_gives_the_range_in_the_numbers_and_unit_shown(tmp_path):
    """The spike's point: a note writing a number with the shown unit multiplies by the prefix's factor."""
    spec = {"kind": "curve", "x": "frequency", "axes": {"xticks": [1, 7e9], "xlim": [6.99e9, 7.01e9]}}
    notes = _notes(tmp_path, mock_values.one_value(True), spec)
    assert any("1 of 2 typed ticks are outside axes.xlim (the range shown: 6.99 … 7.01 GHz)" in n for n in notes), notes
