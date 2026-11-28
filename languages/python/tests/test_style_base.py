"""The file carries its complete style (plan 20a §11.11): `style_base` beside `style_name`, so a
file draws the same figure on every computer, whatever presets are there."""

import warnings

import numpy as np
import pytest

pytest.importorskip("matplotlib")

import lbd  # noqa: E402
import lbd.plot as lp  # noqa: E402
from lbd.plot import api  # noqa: E402
from lbd.plot.presets import PresetStore  # noqa: E402
from lbd.plot.style import StyleWarning  # noqa: E402


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "config"))
    api._WARNED_DIFFERENT.clear()
    PresetStore().save("paper", sized(91, font=9))


def sized(width_mm, height_mm=64, font=None):
    """A style's settings for a figure size in mm (and a font size)."""
    rc = {"figure.figsize": [width_mm / 25.4, height_mm / 25.4]}
    if font is not None:
        rc["font.size"] = font
    return {"rcparams": rc}


def data():
    d = lbd.Dataset("ramp")
    d.add_axis("t", np.linspace(0, 1, 11), unit="s")
    d.add_value("v", np.linspace(0, 2, 11), axes="t", unit="V")
    d.plot = {"kind": "curve"}
    return d


def saved(tmp_path, style="paper"):
    d = data()
    d.set_style(style)
    p = tmp_path / "ramp.lbd"
    d.save(p)
    return p


def width(fig):
    return round(fig.get_size_inches()[0] * 25.4)


def test_a_files_style_never_runs_a_figure_hook(tmp_path, capsys):
    """Plan 28 item 11: `figure.hooks` names functions pyplot calls when lp.plot makes its figure.
    A data file's own style with one is drawn without it, with a warning; nothing is called."""
    import h5py
    import json

    p = tmp_path / "ramp.lbd"
    data().save(p)
    with h5py.File(p, "a") as f:
        f["plot"].attrs["style"] = json.dumps({"lbd_style": 4, "rcparams": {"figure.hooks": ["builtins:print"]}})
    with pytest.warns(StyleWarning, match="figure.hooks"):
        fig = lp.plot(p)
    assert "Figure" not in capsys.readouterr().out             # print(fig) was not called
    assert fig is not None


def test_set_style_stores_the_name_and_the_complete_style(tmp_path):
    p = saved(tmp_path)
    d = lbd.load(p)
    assert d.style_name == "paper"
    assert round(d.style_base["rcparams"]["figure.figsize"][0] * 25.4) == 91
    assert d.style_base["lbd"]["legend"]["max_entries"] == 6                 # the built-in style too
    assert d.style_base["rcparams"]["xtick.direction"] == "in" and d.style_base["lbd_style"] == 4
    assert "name" not in d.style_base


def test_a_file_draws_the_same_after_its_preset_is_deleted_without_a_warning(tmp_path):
    p = saved(tmp_path)
    PresetStore().delete("paper")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert width(lp.plot(p)) == 91


def test_a_changed_preset_warns_once_per_style_and_draws_as_saved(tmp_path):
    p = saved(tmp_path)
    PresetStore().save("paper", sized(91, font=11))
    with pytest.warns(StyleWarning, match=r"'paper' saved in ramp.lbd differs.*rcparams.font.size 9 → 11.*style='paper'"):
        assert lp.plot(p).axes[0].xaxis.label.get_size() == 9
    with warnings.catch_warnings():
        warnings.simplefilter("error")                  # a loop over many files: said once
        lp.plot(p)
    assert lp.style_differences(p) == [{"setting": "rcparams.font.size", "file": 9, "computer": 11}]


def test_a_style_passed_now_wins(tmp_path):
    p = saved(tmp_path)
    PresetStore().save("paper", sized(120))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert width(lp.plot(p, style="paper")) == 120


def test_the_files_own_changes_go_on_top_of_the_saved_style(tmp_path):
    d = data()
    d.set_style("paper")
    d.style = sized(91, 50)
    p = tmp_path / "own.lbd"
    d.save(p)
    fig = lp.plot(p)
    assert width(fig) == 91 and round(fig.get_size_inches()[1] * 25.4) == 50


def test_no_differences_when_the_same_or_no_preset_here(tmp_path):
    p = saved(tmp_path)
    assert lp.style_differences(p) == []
    PresetStore().delete("paper")
    assert lp.style_differences(p) == []


def test_code_without_a_style_writes_none(tmp_path):
    d = data()
    p = tmp_path / "plain.lbd"
    d.save(p)
    assert lbd.load(p).style_base is None


def test_an_old_file_draws_as_before(tmp_path):
    d = data()
    d.style_name = "paper"                     # only the name: an older LBD's file
    p = tmp_path / "old.lbd"
    d.save(p)
    assert width(lp.plot(p)) == 91
    PresetStore().delete("paper")
    with pytest.warns(StyleWarning, match="doesn't exist here"):
        lp.plot(p)


def test_a_changed_builtin_default_doesnt_change_a_saved_figure(tmp_path):
    """The saved style holds every setting: one whose built-in default was another when the file
    was saved (here: a height of 77 mm) draws as saved, not with today's default."""
    p = saved(tmp_path, sized(80))                            # a style without a preset's name
    base = lbd.load(p).style_base
    base["rcparams"]["figure.figsize"] = [80 / 25.4, 77 / 25.4]
    lbd.set_plot(p, style_base=base)
    assert round(lp.plot(p).get_size_inches()[1] * 25.4) == 77


def test_restyle_updates_chosen_files_only_in_their_style(tmp_path):
    p = saved(tmp_path)
    PresetStore().save("paper", sized(120))
    before = lbd.load(p)
    with pytest.warns(StyleWarning, match="not restyled"):
        done = lp.restyle([p, tmp_path / "missing.lbd"], "paper")
    assert done == [p]
    after = lbd.load(p)
    assert round(after.style_base["rcparams"]["figure.figsize"][0] * 25.4) == 120
    assert after.plot == before.plot and after.style == before.style
    np.testing.assert_array_equal(after.values["v"].data, before.values["v"].data)
    assert lp.style_differences(p) == []


def test_set_plot_writes_and_removes_style_base(tmp_path):
    p = saved(tmp_path)
    lbd.set_plot(p, spec=None, style=None, style_name=None, style_base=None)
    d = lbd.load(p)
    assert d.style_base is None and d.style_name is None


def test_a_huge_style_is_a_clear_message():
    d = data()
    with pytest.raises(lbd.LBDError, match="at most 60 KB"):
        d.style_base = {"quantities": {f"q{i}": {"label": "x" * 100} for i in range(1000)}}


def test_the_writer_saves_the_style_whole(tmp_path):
    p = tmp_path / "live.lbd"
    with lbd.Writer(p) as w:
        w.add_axis("t", np.arange(3.0))
        w.add_value("v", axes="t")
        w.set_style("paper")
        w.write(t=0, v=1.0)
    d = lbd.load(p)
    assert d.style_name == "paper" and round(d.style_base["rcparams"]["figure.figsize"][0] * 25.4) == 91


def test_an_unreadable_saved_style_falls_back_with_a_warning(tmp_path):
    p = saved(tmp_path)
    # values that don't fit together (no one setting to leave out): the whole saved style
    lbd.set_plot(p, style_base={**sized(70), "quantities": {"v": {"vmin": 2, "vmax": 1}}})
    with pytest.warns(StyleWarning, match="the style saved in the file can't be used"):
        assert width(lp.plot(p)) == 91              # the preset named by the file


def test_a_value_this_version_cant_take_is_left_out_of_the_saved_style(tmp_path):
    """F-203: one value a newer LBD may write is left out, naming it; the rest of the saved style stays."""
    p = saved(tmp_path)
    lbd.set_plot(p, style_base={**sized(70), "lbd": {"legend": {"show": "sometimes"}}})
    with pytest.warns(StyleWarning) as rec:
        assert width(lp.plot(p)) == 70
    assert any("lbd.legend.show" in str(w.message) for w in rec)


def test_an_unknown_setting_in_the_saved_style_is_said_once(tmp_path):
    """A saved style with a setting only a newer LBD knows, of a preset that is here: the reading
    says so once (plan 27: lp.plot said it twice, once more while comparing with the preset)."""
    p = saved(tmp_path)
    d = lbd.load(p)
    base = dict(d.style_base)
    base["lbd"] = dict(base["lbd"], glow=True)
    lbd.set_plot(p, style_name="paper", style_base=base)
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        lp.plot(p)
    unknown = [w for w in said if "glow" in str(w.message)]
    assert len(unknown) == 1, [str(w.message) for w in said]


# ---- older saved styles are not read (plan 28a, D3) ---------------------------------------------


def test_an_older_saved_style_is_not_read_the_preset_draws(tmp_path):
    p = saved(tmp_path)
    lbd.set_plot(p, style_base={"lbd_style": 3, "figure": {"width_mm": 70}})
    said = older_said(lambda: width(lp.plot(p)), 91)
    assert len(said) == 1, said                                 # by the reading, not again by the drawing
    assert "complete style (/plot style_base) was made by an older LBD (style version 3" in said[0]
    assert "the preset named by the file ('paper')" in said[0]


def older_said(draw, want):
    """The older-LBD warnings `draw()` gives, checking that it returns `want`."""
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter("always")
        assert draw() == want
    return [str(w.message) for w in rec if "older LBD" in str(w.message)]


def test_a_style_base_an_older_program_sets_is_said_when_drawn():
    """One set in code with an older version: nothing read it, so drawing says so (once)."""
    d = data()
    d.style_name = "paper"
    d.style_base = {"lbd_style": 3, "figure": {"width_mm": 70}}
    said = older_said(lambda: width(lp.plot(d)), 91)
    assert len(said) == 1 and "style saved in the file" in said[0] and "preset named by the file" in said[0], said


def test_an_older_files_own_style_is_not_read(tmp_path):
    import h5py
    import json

    p = saved(tmp_path)
    with h5py.File(p, "a") as f:
        f["plot"].attrs["style"] = json.dumps({"figure": {"width_mm": 70}})       # no lbd_style: an older LBD's
    said = older_said(lambda: width(lp.plot(p)), 91)
    assert len(said) == 1, said                                 # by the reading, not again by the drawing
    assert "own style changes (/plot style) were made by an older LBD (no style version" in said[0]
    assert "drawn without them" in said[0]


def test_a_style_a_program_sets_is_stamped_with_the_version(tmp_path):
    """D3: every writer stamps lbd_style 4, so a reader tells it from an older LBD's."""
    d = data()
    d.style = {"rcparams": {"font.size": 9}}
    assert d.style == {"lbd_style": 4, "rcparams": {"font.size": 9}}
    p = tmp_path / "s.lbd"
    d.save(p)
    lbd.set_plot(p, style={"quantities": {"v": {"vmin": 0}}})
    assert lbd.load(p).style == {"lbd_style": 4, "quantities": {"v": {"vmin": 0}}}
