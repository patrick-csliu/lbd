"""The legend: when it shows (`legend.show`), where it goes (`location`, `anchor`), plan 21.2."""

import json

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot.presets import PresetStore
from lbd.plot.render import RenderError, RenderWarning
from lbd.plot.style import Style, StyleError, StyleWarning, from_dict


def curves(n: int) -> lbd.Dataset:
    """A file with `n` values on one axis: `n` curves in one plot."""
    d = lbd.Dataset(title="t")
    d.add_axis("t", np.arange(10.0))
    for i in range(n):
        d.add_value(f"v{i}", np.arange(10.0) * (i + 1), axes="t")
    return d


def legend_of(n: int, **legend):
    fig = lp.plot(curves(n), "curve", [f"v{i}" for i in range(n)], style={"figure": {"axes": {"legend": legend}}})
    return fig.axes[0].get_legend()


# ---- Show: automatic / on / off (21.2d) ----------------------------------------------------------

def test_automatic_is_the_default_and_keeps_the_old_rule():
    assert Style().figure.axes.legend.show == "automatic"
    assert legend_of(1) is None                      # one entry: no legend
    assert legend_of(2) is not None
    assert legend_of(7) is None                      # above max_entries (6)
    assert legend_of(7, max_entries=7) is not None


def test_on_shows_one_entry_and_more_than_max_entries():
    assert [t.get_text() for t in legend_of(1, show="on").get_texts()] == ["v0"]
    assert len(legend_of(8, show="on").get_texts()) == 8


def test_off_never_shows_a_legend():
    assert legend_of(2, show="off") is None


def test_on_without_any_entry_draws_no_empty_legend():
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(5.0))
    d.add_axis("y", np.arange(4.0))
    d.add_value("z", np.arange(20.0).reshape(5, 4), axes=["x", "y"])
    fig = lp.plot(d, "heatmap", "z", style={"figure": {"axes": {"legend": {"show": "on"}}}})
    assert fig.axes[0].get_legend() is None


def test_bars_follow_the_same_rule():
    d = lbd.Dataset(title="t")
    d.add_axis("group", np.arange(3.0))
    d.add_value("a", np.array([1.0, 2.0, 3.0]), axes="group")
    d.add_value("b", np.array([2.0, 1.0, 2.0]), axes="group")
    off = lp.plot(d, "bars", ["a", "b"], style={"figure": {"axes": {"legend": {"show": "off"}}}})
    on = lp.plot(d, "bars", ["a", "b"])
    assert off.axes[0].get_legend() is None and on.axes[0].get_legend() is not None


def test_show_takes_only_its_three_words():
    with pytest.raises(StyleError, match="figure.axes.legend.show"):
        from_dict({"figure": {"axes": {"legend": {"show": "yes"}}}})


def test_old_visible_true_reads_as_automatic_quietly():
    s = from_dict({"figure": {"axes": {"legend": {"visible": True}}}}, unknown="warn")
    assert s.figure.axes.legend.show == "automatic"


def test_old_visible_false_reads_as_off_and_says_so():
    with pytest.warns(StyleWarning, match=r"legend.visible: false is now figure.axes.legend.show: 'off'"):
        s = from_dict({"figure": {"axes": {"legend": {"visible": False}}}}, unknown="warn", where="old.lbd.json")
    assert s.figure.axes.legend.show == "off"


def test_old_visible_with_show_given_too_show_wins():
    with pytest.warns(StyleWarning, match="visible \\(false\\) ignored"):
        s = from_dict({"figure": {"axes": {"legend": {"visible": False, "show": "on"}}}})
    assert s.figure.axes.legend.show == "on"


def test_a_file_saved_by_lbd_2_draws_the_same(tmp_path):
    """Its style_base has the old complete legend {"visible": true, …}: read without a warning."""
    old = Style().model_dump(mode="json")
    legend = old["figure"]["axes"]["legend"]
    legend.pop("show")
    legend["visible"] = True
    d = curves(2)
    d.style_base, d.style_name = old, "old"
    p = tmp_path / "old.lbd"
    d.save(p)
    assert lp.plot(lbd.load(p), "curve", ["v0", "v1"]).axes[0].get_legend() is not None


def test_an_old_preset_is_read_and_saved_the_new_way(tmp_path):
    store = PresetStore(tmp_path)
    (tmp_path / "old.lbd.json").write_text(json.dumps(
        {"lbd_style": 3, "name": "old", "figure": {"axes": {"legend": {"visible": False}}}}), encoding="utf-8")
    with pytest.warns(StyleWarning, match="show: 'off'"):
        assert store.style("old").figure.axes.legend.show == "off"
    stored = store.save("old", {"figure": {"axes": {"legend": {"show": "off"}}}})
    assert stored["figure"]["axes"]["legend"] == {"show": "off"}       # the old key isn't kept beside it


# ---- Position across / up (21.2a) ----------------------------------------------------------------

def anchor_point(legend):
    """The legend's anchor as parts of its axes (0..1 across and up)."""
    ax = legend.axes
    box = legend.get_bbox_to_anchor()
    return tuple(float(v) for v in np.round(ax.transAxes.inverted().transform((box.x0, box.y0)), 6))


def loc_code(name: str) -> int:
    from matplotlib.legend import Legend

    return Legend.codes[name]


def test_the_position_reaches_the_legend_with_its_location_corner():
    legend = legend_of(2, location="lower left", anchor=[0.3, 0.4])
    assert anchor_point(legend) == (0.3, 0.4)
    assert legend._loc == loc_code("lower left")


def test_best_with_a_position_puts_the_upper_right_corner_there():
    legend = legend_of(2, anchor=[0.5, 0.5])
    assert legend._loc == loc_code("upper right") and anchor_point(legend) == (0.5, 0.5)


def test_without_a_position_the_location_places_it():
    legend = legend_of(2, location="lower right")
    assert legend._loc == loc_code("lower right") and anchor_point(legend) == (0.0, 0.0)   # the whole axes


@pytest.mark.parametrize("anchor", [[0.5], [0.5, 0.5, 0.5], ["a", 0.5], [3.0, 0.5], [0.5, float("nan")]])
def test_a_position_is_two_numbers_near_the_plot(anchor):
    with pytest.raises(StyleError, match="figure.axes.legend.anchor"):
        from_dict({"figure": {"axes": {"legend": {"anchor": anchor}}}})


def test_the_position_goes_through_json_and_the_schema():
    s = from_dict({"figure": {"axes": {"legend": {"anchor": [0.25, 1.1]}}}})
    again = from_dict(json.loads(json.dumps(s.model_dump(mode="json"))))
    assert again.figure.axes.legend.anchor == (0.25, 1.1)
    assert Style().figure.axes.legend.anchor is None
    field = Style.model_json_schema()["$defs"]["LegendStyle"]["properties"]["anchor"]
    assert field["x-item-names"] == ["across", "up"]


@pytest.mark.parametrize("method", ["set_bbox_to_anchor", "set_loc"])
def test_legend_calls_doing_the_positions_job_are_refused(method):
    with pytest.raises(RenderError, match="legend position"):
        lp.plot(curves(2), "curve", ["v0", "v1"], annotations=[{"on": "legend", "method": method, "args": ["center"]}])


def test_a_saved_legend_position_call_is_left_out_with_a_warning():
    d = curves(2)
    d.plot = {"kind": "curve", "values": ["v0", "v1"],
              "annotations": [{"on": "legend", "method": "set_bbox_to_anchor", "args": [[0.5, 0.5]]}]}
    with pytest.warns(RenderWarning, match=r"annotations\[0\].*left out"):
        fig = lp.plot(d)
    assert anchor_point(fig.axes[0].get_legend()) == (0.0, 0.0)


@pytest.mark.parametrize("suffix", [".pdf", ".png", ".svg"])
def test_an_export_at_the_real_size_keeps_the_position(tmp_path, suffix):
    style = {"figure": {"axes": {"legend": {"anchor": [0.5, 0.5]}}}}
    fig = lp.plot(curves(2), "curve", ["v0", "v1"], style=style)
    size = tuple(fig.get_size_inches())
    path = tmp_path / f"f{suffix}"
    lp.save(fig, path, style=style)
    assert path.stat().st_size > 0 and tuple(fig.get_size_inches()) == size
    assert anchor_point(fig.axes[0].get_legend()) == (0.5, 0.5)
