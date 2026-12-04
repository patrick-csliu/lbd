"""The places a figure's look can grow by (plan 30, 0f): value forms, drawing additions, axis formats,
plot options. Each is a registry with LBD's own entries (or none); a test entry registered here is
listed, drawn, saved and read back; an entry a view names that isn't registered (its plugin is
missing) is said once and the figure drawn without it."""

import warnings

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot import additions, render, value_forms


def complex_file(tmp_path=None):
    d = lbd.Dataset(title="t")
    d.add_axis("f", [1.0, 2.0, 3.0], unit="Hz")
    d.add_value("z", np.array([1 + 1j, 2 - 1j, 0.5j]), axes="f", unit="V")
    return d


def drawn_y(fig):
    return list(fig.axes[0].lines[0].get_ydata())


def render_warnings(record):
    return [str(w.message) for w in record if issubclass(w.category, render.RenderWarning)]


# ---- value forms --------------------------------------------------------------------------------


@pytest.fixture()
def squared():
    """A value form registered after LBD's own (as a plugin's would be)."""
    value_forms.register(value_forms.ValueForm("test_squared", "Magnitude squared (test)",
                                               lambda z, axis: np.abs(z) ** 2, lambda text: f"|{text}|²",
                                               lambda unit: f"{unit}²" if unit else unit))
    yield
    value_forms.FORMS.pop("test_squared", None)


def test_lbds_own_value_forms_are_the_list_as_before():
    assert tuple(render.COMPLEX_MODES) == ("abs", "db", "phase", "phase_deg", "phase_unwrap", "phase_deg_unwrap",
                                           "real", "imag", "iq")
    assert [f["name"] for f in value_forms.listed()] == list(render.COMPLEX_MODES)
    assert "test_squared" not in render.COMPLEX_MODES          # magnitude squared is a plugin's, not LBD's


def test_a_value_form_registered_later_is_listed_and_drawn(squared):
    assert "test_squared" in lp.COMPLEX_MODES
    assert {"name": "test_squared", "title": "Magnitude squared (test)", "kinds": None} in value_forms.listed()
    fig = lp.plot(complex_file(), "curve", "z", complex="test_squared")
    assert np.allclose(drawn_y(fig), [2.0, 5.0, 0.25])
    assert fig.axes[0].get_ylabel().startswith("|z|²")


def test_an_analysis_gets_the_stored_numbers_and_the_form_shown(squared):
    d = complex_file()
    spec = render.resolve_spec(d, {"complex": "test_squared"})
    numbers, label, unit = value_forms.apply(d.values["z"].data, "z", "V", spec["complex"])
    assert spec["complex"] == "test_squared" and np.allclose(numbers, [2.0, 5.0, 0.25]) and unit == "V²"


def test_a_value_form_is_saved_and_read_back(squared, tmp_path):
    d = complex_file()
    d.plot = {"kind": "curve", "values": ["z"], "complex": "test_squared"}
    path = d.save(tmp_path / "x.lbd")
    again = lbd.load(path)
    assert again.plot["complex"] == "test_squared"
    assert np.allclose(drawn_y(lp.plot(again)), [2.0, 5.0, 0.25])


def test_a_missing_value_form_is_said_once_and_drawn_without(squared, tmp_path):
    d = complex_file()
    d.plot = {"kind": "curve", "values": ["z"], "complex": "test_squared"}
    path = d.save(tmp_path / "x.lbd")
    value_forms.FORMS.pop("test_squared")                     # its plugin is gone
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(lbd.load(path))
    said = render_warnings(record)
    assert len(said) == 1 and "test_squared" in said[0]
    assert np.allclose(drawn_y(fig), np.abs(complex_file().values["z"].data))    # drawn with the magnitude
    with pytest.raises(render.RenderError, match="unknown complex mode 'test_squared'"):
        lp.plot(complex_file(), "curve", "z", complex="test_squared")             # asked for: refused


def test_a_value_form_for_some_types_only():
    with pytest.raises(render.RenderError, match=r"complex='iq' \(the I/Q plane\) only exists for scatter plots"):
        render.resolve_spec(complex_file(), {"kind": "curve", "complex": "iq"})


def test_a_value_form_is_registered_once():
    with pytest.raises(ValueError, match="twice"):
        value_forms.register(value_forms.FORMS["abs"])


# ---- drawing additions --------------------------------------------------------------------------


def curve_file():
    d = lbd.Dataset(title="t")
    d.add_axis("f", [1.0, 2.0, 3.0], unit="Hz")
    d.add_value("v", [1.0, 4.0, 2.0], axes="f", unit="V")
    return d


def _check_mark(options):
    x = options.get("x")
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError(f"x must be a number, not {x!r}")
    return {"x": float(x), "label": str(options.get("label", ""))}


def _draw_mark(fig, ax, model, d, spec, style, options):
    ax.axvline(options["x"], label=options["label"] or None, gid="test-mark")


@pytest.fixture()
def mark():
    """A drawing addition registered later (LBD has none of its own)."""
    additions.register(additions.Addition("test_mark", "Mark (test)", _check_mark, _draw_mark))
    yield
    additions.ADDITIONS.pop("test_mark", None)


def marks(fig):
    return [line for line in fig.axes[0].lines if line.get_gid() == "test-mark"]


def test_lbd_has_no_drawing_additions_of_its_own():
    assert additions.listed() == []
    assert "drawings" in lbd.PLOT_SPEC_KEYS


def test_a_drawing_addition_is_listed_and_drawn_in_order(mark):
    assert additions.listed() == [{"name": "test_mark", "title": "Mark (test)", "kinds": None}]
    fig = lp.plot(curve_file(), drawings=[{"type": "test_mark", "options": {"x": 2, "label": "middle"}},
                                           {"type": "test_mark", "options": {"x": 3}}])
    assert [m.get_xdata()[0] for m in marks(fig)] == [2.0, 3.0]
    assert "middle" in [t.get_text() for t in fig.axes[0].get_legend().get_texts()]   # drawn before the legend


def test_a_drawing_addition_is_saved_and_read_back(mark, tmp_path):
    d = curve_file()
    d.plot = {"kind": "curve", "values": ["v"], "drawings": [{"type": "test_mark", "options": {"x": 2}}]}
    again = lbd.load(d.save(tmp_path / "x.lbd"))
    assert again.plot["drawings"] == [{"type": "test_mark", "options": {"x": 2}}]
    assert render.resolve_spec(again, None)["drawings"] == [{"type": "test_mark", "options": {"x": 2.0, "label": ""}}]
    assert len(marks(lp.plot(again))) == 1


def test_a_missing_drawing_addition_is_said_once_kept_and_drawn_without(mark, tmp_path):
    d = curve_file()
    d.plot = {"kind": "curve", "values": ["v"], "drawings": [{"type": "test_mark", "options": {"x": 2}},
                                                               {"type": "test_mark", "options": {"x": 3}}]}
    path = d.save(tmp_path / "x.lbd")
    additions.ADDITIONS.pop("test_mark")                       # its plugin is gone
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        again = lbd.load(path)
        resolved = render.resolve_spec(again, None)
        fig = lp.plot(again)
    assert resolved["drawings"] == again.plot["drawings"]  # kept: it comes back with its plugin
    said = [w for w in render_warnings(record) if "test_mark" in w]
    assert len(set(said)) == 1 and "drawn without it" in said[0]
    assert not marks(fig)


def test_wrong_options_are_refused_given_and_left_out_saved(mark):
    with pytest.raises(render.RenderError, match=r"drawings\[0\] \(Mark \(test\)\): x must be a number"):
        render.resolve_spec(curve_file(), {"drawings": [{"type": "test_mark", "options": {"x": "two"}}]})
    with pytest.raises(render.RenderError, match="unknown key"):
        render.resolve_spec(curve_file(), {"drawings": [{"type": "test_mark", "colour": "red"}]})
    d = curve_file()
    d.plot = {"lbd_view": 2, "kind": "curve", "values": ["v"],
              "drawings": [{"type": "test_mark", "options": {"x": "two"}}, {"type": "test_mark", "options": {"x": 3}}]}
    with pytest.warns(render.RenderWarning, match=r"saved view: drawings\[0\] \(Mark \(test\)\): x must be a number"):
        out = render.resolve_spec(d, None)
    assert out["drawings"] == [{"type": "test_mark", "options": {"x": 3.0, "label": ""}}]


def test_a_drawing_addition_for_some_plot_types(mark):
    additions.ADDITIONS["test_mark"] = additions.Addition("test_mark", "Mark (test)", _check_mark, _draw_mark,
                                                          kinds=("heatmap",))
    with pytest.raises(render.RenderError, match="isn't drawn on this plot type"):
        render.resolve_spec(curve_file(), {"drawings": [{"type": "test_mark", "options": {"x": 2}}]})
