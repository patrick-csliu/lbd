"""The legend: when it shows (`legend.show`), where it goes (`location`, `anchor`), plan 21.2."""

import json

import numpy as np
import pytest

import lbd
import lbd.plot as lp
from lbd.plot.presets import PresetStore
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
