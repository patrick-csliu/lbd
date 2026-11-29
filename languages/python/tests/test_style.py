"""The Style model (style version 4, plan 28a §3): rcparams, kwargs, lbd and quantities; checks,
assignments, older styles, fonts, files, .mplstyle both ways."""

import json
import time

import pytest

pytest.importorskip("matplotlib")

from lbd.plot.style import (  # noqa: E402
    BUILTIN_KWARGS,
    BUILTIN_RCPARAMS,
    CALLS,
    OlderStyleError,
    QuantityStyle,
    Style,
    StyleError,
    StyleWarning,
    check_font_installed,
    deep_diff,
    deep_merge,
    from_dict,
    from_mplstyle,
    read_style_file,
    split_unusable,
    validate,
)

MM = 1 / 25.4


# ---- the built-in style ---------------------------------------------------------------


def test_the_builtin_style_is_complete_and_valid():
    s = Style()
    assert s.lbd_style == 4
    assert s.rcparams == BUILTIN_RCPARAMS and s.kwargs == BUILTIN_KWARGS
    assert s.rcparams["figure.figsize"] == [85 * MM, 64 * MM]          # exactly 85 × 64 mm (D6)
    assert s.size_mm == pytest.approx((85, 64)) and s.dpi == 600 and s.font_size == 10
    assert s.colors[:3] == ["#000000", "#0072B2", "#E69F00"]
    assert s.kw("scatter") == {"s": 6.25, "alpha": 0.6, "linewidths": 0}
    assert len(json.dumps(s.model_dump(mode="json"))) < 10_000          # the complete style is small (D6)


def test_the_builtin_styles_keys_exist_in_this_matplotlib():
    import matplotlib

    assert set(BUILTIN_RCPARAMS) <= set(matplotlib.rcParams)
    assert set(BUILTIN_KWARGS) <= set(CALLS)


def test_none_is_the_builtin_style():
    assert from_dict(None) == Style()
    assert from_dict({}) == Style()


# ---- unknown settings and checked values ----------------------------------------------------


@pytest.mark.parametrize("data, where, words", [
    ({"lbd": {"legend": {"shw": "on"}}}, "lbd.legend.shw", "did you mean 'lbd.legend.show'"),
    ({"quantities": {"S21": {"vmn": 0}}}, "quantities.S21.vmn", "vmin"),
    ({"rcparams": {"font.sise": 9}}, "rcparams.font.sise", "did you mean 'font.size'"),
    ({"kwargs": {"scater": {}}}, "kwargs.scater", "did you mean 'scatter'"),
    ({"kwargs": {"scatter": {"alpah": 1}}}, "kwargs.scatter.alpah", "did you mean 'alpha'"),
])
def test_unknown_setting_is_an_error_with_a_suggestion(data, where, words):
    with pytest.raises(StyleError) as e:
        from_dict(data)
    assert where in str(e.value) and words in str(e.value)


def test_errors_list_each_problem_with_its_path():
    with pytest.raises(StyleError) as e:
        from_dict({"rcparams": {"font.size": 500, "figure.hooks": []}})
    assert [p["path"] for p in e.value.problems] == ["rcparams.font.size", "rcparams.figure.hooks"]


def test_unknown_setting_from_a_file_warns_and_is_dropped():
    with pytest.warns(StyleWarning, match="newkey"):
        s = from_dict({"lbd": {"legend": {"show": "on", "newkey": 1}}}, unknown="warn")
    assert s.lbd.legend.show == "on"


def test_unknown_mode_argument():
    with pytest.raises(ValueError, match="unknown must be"):
        from_dict({}, unknown="ignore")


@pytest.mark.parametrize("data, where", [
    ({"lbd": {"legend": {"max_entries": 0}}}, "lbd.legend.max_entries"),
    ({"lbd": {"bars": {"width": 2}}}, "lbd.bars.width"),
    ({"lbd": {"matrix": {"cmap_signed": "nope"}}}, "lbd.matrix.cmap_signed"),
    ({"quantities": {"x": {"vmin": 2, "vmax": 1}}}, "quantities.x"),
    ({"rcparams": {"lines.linewidth": "thick"}}, "rcparams.lines.linewidth"),
    ({"kwargs": {"scatter": {"alpha": 2}}}, "kwargs.scatter.alpha"),
    ({"kwargs": {"right_lines": {"linestyle": "nope"}}}, "kwargs.right_lines.linestyle"),
])
def test_invalid_values_name_the_setting(data, where):
    with pytest.raises(StyleError, match=where.replace(".", r"\.")):
        from_dict(data)


def test_close_colour_map_name_is_suggested():
    with pytest.raises(StyleError, match="viridis"):
        from_dict({"lbd": {"bars3d": {"phase_cmap": "virdis"}}})


def test_an_unknown_colour_map_rcparam_is_refused_when_the_style_is_checked():
    """28a recheck R-3: matplotlib's check of image.cmap takes any text; only drawing a map failed."""
    with pytest.raises(StyleError, match=r"rcparams\.image\.cmap: matplotlib has no colour map 'nonesuch'; use one"):
        from_dict({"lbd_style": 4, "rcparams": {"image.cmap": "nonesuch"}})
    with pytest.raises(StyleError, match="did you mean viridis"):
        from_dict({"lbd_style": 4, "rcparams": {"image.cmap": "virdis"}})
    style, problems = from_mplstyle("image.cmap: nonesuch\n")
    assert style["rcparams"] == {} and "image.cmap" in problems[0]
    assert from_dict({"lbd_style": 4, "rcparams": {"image.cmap": "magma"}}).rc("image.cmap") == "magma"


def test_assignments_are_checked():
    s = Style()
    with pytest.raises(StyleError, match="font size"):
        s.rcparams["font.size"] = 500
    with pytest.raises(StyleError, match="figure.hooks"):
        s.rcparams["figure.hooks"] = ["os:system"]
    with pytest.raises(StyleError, match="scatter.marker"):
        s.kwargs["scatter"]["marker"] = "x"
    with pytest.raises(StyleError, match="no call"):
        s.kwargs["nope"] = {}
    with pytest.raises(StyleError):
        s.lbd.legend.max_entries = -1
    s.rcparams["font.size"] = 9
    s.kwargs["scatter"]["alpha"] = 0.3
    assert s.rc("font.size") == 9 and s.kw("scatter")["alpha"] == 0.3


def test_newer_style_version_warns():
    with pytest.warns(StyleWarning, match="newer LBD"):
        from_dict({"lbd_style": 5})


# ---- older styles are not read (D3) -----------------------------------------------------------


def test_an_older_style_is_refused_in_words():
    with pytest.raises(OlderStyleError, match="older LBD .*style version 3.*not read"):
        from_dict({"lbd_style": 3, "figure": {"width_mm": 90}})


def test_an_older_section_without_a_version_says_what_it_is():
    with pytest.raises(StyleError, match="older LBD's style.*rcparams"):
        from_dict({"figure": {"width_mm": 90}})


def test_an_older_style_file_is_refused(tmp_path):
    p = tmp_path / "old.lbd.json"
    p.write_text(json.dumps({"figure": {"width_mm": 90}}), encoding="utf-8")
    with pytest.raises(OlderStyleError, match="old.lbd.json.*older LBD"):
        Style.load(p)


@pytest.mark.parametrize("bad", [[1, 2], "text", 3])
def test_style_must_be_an_object(bad):
    with pytest.raises(StyleError, match="JSON object"):
        from_dict(bad)


def test_quantity_model_directly():
    q = QuantityStyle(vmin=1, vmax=2, scale="log", prefix="u")
    assert q.prefix == "µ"
    with pytest.raises(ValueError, match="vmin > 0"):
        QuantityStyle(vmin=0, scale="log")


# ---- rcparams ---------------------------------------------------------------------------------


def test_every_rcparam_is_classified():
    """Plan 28a §3: a test fails when matplotlib has a key LBD hasn't classified."""
    import matplotlib

    from lbd.plot.rcparams import rcparam_class

    unclassified = [k for k in matplotlib.rcParams if rcparam_class(k).kind == "unclassified"]
    assert unclassified == []
    assert rcparam_class("no.such").kind == "unknown"


@pytest.mark.parametrize("key, words", [
    ("figure.hooks", "run programs"), ("text.usetex", "LaTeX"), ("text.latex.preamble", "LaTeX"),
    ("pgf.preamble", "LaTeX"), ("animation.writer", "program"), ("backend", "program"),
    ("interactive", "program"), ("toolbar", "program"), ("keymap.save", "program"), ("webagg.port", "program"),
    ("tk.window_focus", "program"), ("macosx.window_mode", "program"), ("_internal.classic_mode", "program"),
    ("docstring.hardcopy", "program"), ("path.effects", "Python objects"), ("savefig.directory", "file"),
    ("animation.ffmpeg_path", "file"), ("timezone", "computer"), ("date.converter", "computer"),
    ("date.epoch", "computer"), ("axes.formatter.use_locale", "computer"),
    ("figure.constrained_layout.h_pad", "lays out"), ("figure.autolayout", "lays out"),
    ("figure.subplot.left", "lays out"), ("figure.dpi", "savefig.dpi"), ("figure.frameon", "facecolor"),
    ("savefig.format", "lays out"), ("svg.hashsalt", "lays out"), ("pdf.compression", "lays out"),
    ("ps.papersize", "lays out"), ("axes3d.mouserotationstyle", "interactive"),
    ("figure.constrained_layout.use", "LBD sets it"), ("svg.fonttype", "LBD sets it"),
])
def test_refused_rcparams_say_why(key, words):
    import matplotlib

    if key not in matplotlib.rcParams:
        pytest.skip(f"{key} is not in this matplotlib")
    with pytest.raises(StyleError) as e:
        from_dict({"rcparams": {key: matplotlib.rcParamsDefault.get(key)}})
    assert f"rcparams.{key}" in str(e.value) and words in str(e.value)


@pytest.mark.parametrize("key, value, words", [
    ("font.size", 2, "font size"), ("font.size", 61, "font size"), ("legend.fontsize", 100, "font size"),
    ("axes.labelsize", 0.5, "font size"), ("figure.figsize", [0.1, 2], "mm"), ("figure.figsize", [100, 2], "mm"),
    ("figure.figsize", [1, 2, 3], "2 values"), ("savefig.dpi", "figure", "a number"), ("savefig.dpi", 10, "50 to 2400"),
    ("savefig.dpi", 10_000, "50 to 2400"), ("xtick.minor.ndivs", 10_000_000, "0 to 10"),
    ("ytick.minor.ndivs", 11, "0 to 10"), ("legend.numpoints", 0, "1 to 10"), ("legend.scatterpoints", 1000, "1 to 10"),
    ("lines.dashed_pattern", [1e-9, 1e-9], "dash pattern"), ("lines.dotted_pattern", [1] * 20, "dash pattern"),
    ("grid.linestyle", [0, [1e-9, 1e-9]], "dash pattern"), ("lines.linestyle", [0, [500, 1]], "dash pattern"),
    ("lines.linewidth", float("nan"), "can be drawn"), ("image.lut", 10**6, "2 to 4096"),
    # 28a recheck R-12: widths, lengths and distances
    ("lines.linewidth", 1e6, "line width in pt, from 0 to 50"), ("axes.linewidth", -1, "from 0 to 50"),
    ("xtick.major.width", 51, "from 0 to 50"), ("grid.linewidth", 1e6, "from 0 to 50"),
    ("lines.markersize", 1e6, "length in pt, from 0 to 100"), ("xtick.major.size", 1e6, "from 0 to 100"),
    ("ytick.minor.size", 101, "from 0 to 100"), ("axes.labelpad", 1e6, "distance in pt, from -100 to 100"),
    ("xtick.major.pad", -101, "from -100 to 100"), ("legend.handlelength", 1e3, "font sizes, from -20 to 20"),
])
def test_bounds_have_upper_limits_too(key, value, words):
    with pytest.raises(StyleError, match=words):
        from_dict({"rcparams": {key: value}})


@pytest.mark.parametrize("key, value", [
    ("font.size", 3), ("font.size", 60), ("axes.labelsize", "large"), ("savefig.dpi", 300),
    ("figure.figsize", [170 * MM, 64 * MM]), ("xtick.minor.ndivs", "auto"), ("xtick.minor.ndivs", 4),
    ("grid.linestyle", "--"), ("grid.linestyle", [0, [3, 1]]), ("legend.loc", "(0.5, 0.5)"),
    ("lines.dash_capstyle", "round"), ("axes.prop_cycle", "cycler('color', ['#000000', 'red'])"),
    ("axes.prop_cycle", "cycler(color=['k', 'r']) + cycler(linestyle=['-', '--'])"),
    ("axes.prop_cycle", "cycler('color', ['k', 'r']) * cycler('linestyle', ['-', '--'])"),
    ("axes.prop_cycle", "concat(cycler('color', ['k']), cycler('color', ['r']))"),
    ("lines.linewidth", 50), ("lines.linewidth", 0), ("xtick.major.size", 100), ("axes.labelpad", -5),
    ("legend.borderaxespad", 0), ("legend.linewidth", None), ("errorbar.elinewidth", None),
])
def test_good_rcparams_are_stored_as_given(key, value):
    s = from_dict({"rcparams": {key: value}})
    assert s.rcparams[key] == value                    # not normalised: other languages merge plain JSON


# Texts that hang matplotlib's own check of a property cycle (the review's B5): LBD reads them first
HANGING_CYCLES = [
    "cycler('color', ['k']) * 100000000",
    "cycler('color', ['k'] * 100000000)",
    "100000000 * cycler('color', ['k'])",
    "cycler('color', ['k', 'r'] * 50000000) + cycler('lw', [1, 2] * 50000000)",
]


@pytest.mark.parametrize("text", HANGING_CYCLES + [
    "__import__('os').system('echo')", "cycler('color', [x for x in 'abc'])", "lambda: 1",
    "cycler(**{'color': ['k']})", "cycler('color', ['k']) ** 2", "cycler('color', " + repr(["k"] * 101) + ")",
    "cycler('color', ['k']*10) * cycler('lw', [1]*11)",
])
def test_the_property_cycle_is_read_by_lbd_first(text):
    start = time.perf_counter()
    with pytest.raises(StyleError, match="axes.prop_cycle"):
        from_dict({"rcparams": {"axes.prop_cycle": text}})
    assert time.perf_counter() - start < 1.0


def test_a_property_cycle_must_be_text():
    from cycler import cycler

    with pytest.raises(StyleError, match="text"):
        from_dict({"rcparams": {"axes.prop_cycle": cycler(color=["k"])}})


def test_lbd_draws_from_matplotlibs_own_defaults():
    """Plan 28a D8 / the review's S10: no matplotlibrc or session style reaches a figure."""
    import matplotlib

    with matplotlib.rc_context({"axes.labelcolor": "red", "xtick.major.pad": 12, "backend": matplotlib.get_backend()}):
        rc = Style().to_rcparams()
        assert rc["axes.labelcolor"] == "black" and rc["xtick.major.pad"] == 3.5
        assert "backend" not in rc and "keymap.save" not in rc        # the program's own settings are left alone
        assert rc["figure.constrained_layout.use"] is True and rc["pdf.fonttype"] == 42
        assert rc["font.size"] == 10.0


def test_rc_reads_the_style_or_matplotlibs_default():
    import matplotlib

    s = from_dict({"rcparams": {"font.size": 9}})
    assert s.rc("font.size") == 9.0
    assert s.rc("xtick.major.pad") == matplotlib.rcParamsDefault["xtick.major.pad"]
    assert s.rc("figure.figsize") == [85 * MM, 64 * MM]


def test_rcparams_from_a_file_are_dropped_with_a_warning_the_rest_kept():
    with pytest.warns(StyleWarning, match="text.usetex"):
        s = from_dict({"rcparams": {"text.usetex": True, "lines.dash_capstyle": "round"}}, unknown="warn")
    assert "text.usetex" not in s.rcparams and s.rcparams["lines.dash_capstyle"] == "round"


def test_split_keeps_what_a_newer_lbd_may_use_not_what_is_refused():
    data = {"rcparams": {"font.size": 9, "no.such": 1, "figure.hooks": []},
            "kwargs": {"scatter": {"newarg": 1, "url": "x"}, "future_call": {"a": 1}},
            "lbd": {"legend": {"show": "on", "newkey": 3}}, "newsection": {"x": 1}}
    s, kept, problems = split_unusable(data)
    assert kept == {"rcparams": {"no.such": 1}, "kwargs": {"scatter": {"newarg": 1}, "future_call": {"a": 1}},
                    "lbd": {"legend": {"newkey": 3}}, "newsection": {"x": 1}}
    assert s.rc("font.size") == 9 and s.lbd.legend.show == "on"
    assert len(problems) == 7


# ---- kwargs -----------------------------------------------------------------------------------


@pytest.mark.parametrize("call, arg, words", [
    ("scatter", "marker", "rcParam 'scatter.marker'"),
    ("scatter", "edgecolors", "rcParam 'scatter.edgecolors'"),
    ("scatter", "ec", "rcParam 'scatter.edgecolors'"),            # an alias too
    ("legend", "borderaxespad", "rcParam 'legend.borderaxespad'"),
    ("legend", "frameon", "rcParam 'legend.frameon'"),
    ("legend", "fontsize", "rcParam 'legend.fontsize'"),
    ("matrix_cells", "shading", "rcParam 'pcolor.shading'"),
    ("matrix_cells", "snap", "rcParam 'pcolormesh.snap'"),
    ("scatter", "c", "LBD passes it"), ("scatter", "cmap", "LBD passes it"), ("scatter", "label", "LBD passes it"),
    ("scatter", "fc", "LBD passes it"), ("bars", "color", "LBD passes it"), ("right_lines", "c", "LBD passes it"),
    ("matrix_numbers", "ha", "LBD passes it"), ("legend", "handles", "LBD passes it"),
    ("scatter", "url", "Python object"), ("scatter", "transform", "Python object"), ("legend", "prop", "Python object"),
    ("legend", "handler_map", "Python object"), ("legend", "bbox_transform", "Python object"),
    ("legend", "draggable", "Python object"), ("bars", "path_effects", "Python object"),
    ("bars", "picker", "Python object"), ("bars", "gid", "Python object"),
    ("view_init", "share", "no argument"),
])
def test_kwargs_refusals_say_why(call, arg, words):
    with pytest.raises(StyleError, match=words):
        from_dict({"kwargs": {call: {arg: 1}}})


def test_two_spellings_of_one_setting_are_refused():
    with pytest.raises(StyleError, match="both 'linewidth' and 'lw'"):
        from_dict({"kwargs": {"bars": {"linewidth": 1, "lw": 2}}})


def test_the_legend_takes_only_the_places_beside_the_plot_as_its_loc():
    """D4: kwargs.legend.loc is matplotlib's figure legend's own value; inside places are legend.loc."""
    for loc in ("outside right upper", "outside upper center"):
        assert from_dict({"kwargs": {"legend": {"loc": loc}}}).kw("legend")["loc"] == loc
    with pytest.raises(StyleError, match="rcParam legend.loc"):
        from_dict({"kwargs": {"legend": {"loc": "upper left"}}})


def test_a_null_legend_loc_puts_the_legend_back_inside_over_a_place_beside_the_plot():
    """28a: null in kwargs.legend.loc is "no figure legend": a style over one with an outside place
    puts the legend back at the rcParam legend.loc."""
    beside = from_dict({"kwargs": {"legend": {"loc": "outside right upper"}}}).model_dump(mode="json")
    back = from_dict({"kwargs": {"legend": {"loc": None}}, "rcparams": {"legend.loc": "upper left"}}, base=beside)
    assert back.kw("legend")["loc"] is None


def test_one_style_giving_the_legend_both_places_is_refused_naming_both():
    """D4 (28a recheck R-5): a place inside (legend.loc) and one beside the plot in one style."""
    with pytest.raises(StyleError) as e:
        from_dict({"lbd_style": 4, "rcparams": {"legend.loc": "upper left"},
                   "kwargs": {"legend": {"loc": "outside right upper"}}})
    assert "rcparams.legend.loc ('upper left'" in str(e.value) and "kwargs.legend.loc ('outside right upper'" in str(e.value)
    assert e.value.problems[0]["path"] == "kwargs.legend.loc"
    # not both: null is the place inside; a legend.loc that is the one underneath gives no new place
    from_dict({"rcparams": {"legend.loc": "upper left"}, "kwargs": {"legend": {"loc": None}}})
    whole = from_dict({"kwargs": {"legend": {"loc": "outside upper center"}}}).model_dump(mode="json")
    assert from_dict(whole).kw("legend")["loc"] == "outside upper center"      # a complete style, as saved


def test_an_upper_layers_legend_place_wins_over_a_lower_ones():
    """D4 (28a recheck R-5): in a merge of layers the upper one's place is used, inside or beside."""
    beside = from_dict({"kwargs": {"legend": {"loc": "outside right upper"}}}).model_dump(mode="json")
    inside = from_dict({"rcparams": {"legend.loc": "lower right"}}, base=beside)
    assert inside.kw("legend")["loc"] is None and inside.rc("legend.loc") == "lower right"
    stored = from_dict({"rcparams": {"legend.loc": "lower right"}}, base=beside, unknown="warn")
    assert stored.kw("legend")["loc"] is None
    lower_inside = from_dict({"rcparams": {"legend.loc": "lower right"}}).model_dump(mode="json")
    over = from_dict({"kwargs": {"legend": {"loc": "outside upper center"}}}, base=lower_inside)
    assert over.kw("legend")["loc"] == "outside upper center"
    unchanged = from_dict({"rcparams": {"font.size": 9}}, base=beside)          # no place given: the lower one's
    assert unchanged.kw("legend")["loc"] == "outside right upper"


@pytest.mark.parametrize("call, args", [
    ("scatter", {"s": 4, "alpha": 0.2, "linewidths": 0.5, "zorder": 3}),
    ("colorbar", {"fraction": 0.1, "pad": 0.02, "extend": "both", "ticks": [0, 1], "format": "%.1f"}),
    ("legend", {"ncols": 2, "title": "T", "bbox_to_anchor": [1, 1], "reverse": True, "markerfirst": False}),
    ("right_lines", {"linestyle": ":", "linewidth": 2, "marker": "o"}),
    ("bars", {"edgecolor": "red", "linewidth": 1, "hatch": "//"}),
    ("bars3d", {"edgecolors": "black", "linewidths": 0.5, "alpha": 0.8}),
    ("matrix_cells", {"edgecolors": "grey", "linewidth": 1}),
    ("matrix_numbers", {"fontsize": 8, "fontweight": "bold"}),
    ("view_init", {"elev": 20, "azim": 30, "roll": 0}),
])
def test_good_kwargs_are_taken(call, args):
    assert from_dict({"kwargs": {call: args}}).kw(call) == {**BUILTIN_KWARGS.get(call, {}), **args}


@pytest.mark.parametrize("call, args, words", [
    ("colorbar", {"fraction": 2}, "up to 1"), ("legend", {"bbox_to_anchor": [5, 5]}, "numbers from -1 to 2"),
    ("legend", {"ncols": 1.5}, "whole number"), ("scatter", {"s": -1}, "from 0"),
    ("view_init", {"elev": "up"}, "a number"), ("bars", {"edgecolor": "notacolour"}, "not a colour"),
    ("bars", {"capstyle": "nope"}, "kwargs.bars.capstyle"), ("scatter", {"zorder": float("inf")}, "finite"),
])
def test_kwargs_values_are_checked(call, args, words):
    with pytest.raises(StyleError, match=words):
        from_dict({"kwargs": {call: args}})


# ---- fonts --------------------------------------------------------------------------------


def test_missing_font_is_an_error_naming_the_alternatives():
    with pytest.raises(StyleError, match="not installed.*DejaVu Sans"):
        check_font_installed("No Such Font 123")
    with pytest.raises(StyleError, match="not installed"):
        from_dict({"rcparams": {"font.family": ["No Such Font 123"]}}).to_rcparams()


@pytest.mark.parametrize("family", ["DejaVu Sans", "serif", ["No Such Font 123", "DejaVu Sans"]])
def test_available_fonts_pass(family):
    check_font_installed(family)


def test_mplstyle_export_does_not_need_the_font():
    s = from_dict({"rcparams": {"font.family": ["No Such Font 123"]}})
    assert "font.family: No Such Font 123" in s.to_mplstyle()


# ---- files --------------------------------------------------------------------------------


def test_read_style_file_errors(tmp_path):
    with pytest.raises(StyleError, match="not found"):
        read_style_file(tmp_path / "missing.lbd.json")
    bad = tmp_path / "bad.lbd.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(StyleError, match="not a valid style file"):
        read_style_file(bad)
    arr = tmp_path / "arr.lbd.json"
    arr.write_text("[]", encoding="utf-8")
    with pytest.raises(StyleError, match="JSON object"):
        read_style_file(arr)


def test_style_load_warns_about_unknown_keys(tmp_path):
    p = tmp_path / "s.lbd.json"
    p.write_text(json.dumps({"lbd_style": 4, "rcparams": {"font.size": 9}, "newer": 1}), encoding="utf-8")
    with pytest.warns(StyleWarning, match="newer"):
        s = Style.load(p)
    assert s.rc("font.size") == 9


def test_save_load_roundtrip(tmp_path):
    s = from_dict({"rcparams": {"font.size": 9, "legend.loc": "(0.5, 0.5)"}, "kwargs": {"legend": {"ncols": 2}},
                   "lbd": {"labels": {"unit_format": "slash"}}, "quantities": {"x": {"vmin": 0}}})
    p = s.save(tmp_path / "s.lbd.json")
    assert json.loads(p.read_text(encoding="utf-8"))["lbd_style"] == 4
    assert Style.load(p) == s


def test_deep_merge_and_diff():
    base = {"a": {"b": 1, "c": 2}, "d": 3}
    merged = deep_merge(base, {"a": {"b": 5}})
    assert merged == {"a": {"b": 5, "c": 2}, "d": 3} and base["a"]["b"] == 1
    assert deep_diff(merged, base) == {"a": {"b": 5}}


def test_diff_holds_only_what_differs_from_the_builtin_style():
    assert Style().diff() == {}
    s = from_dict({"rcparams": {"font.size": 9}, "kwargs": {"scatter": {"alpha": 1}}})
    assert s.diff() == {"rcparams": {"font.size": 9}, "kwargs": {"scatter": {"alpha": 1}}}


def test_validate_names_problems():
    with pytest.raises(StyleError) as e:
        validate({**Style().model_dump(mode="json"), "lbd": {"legend": {"max_entries": 0}}})
    assert e.value.problems[0]["path"] == "lbd.legend.max_entries"


# ---- .mplstyle both ways ------------------------------------------------------------------------


def test_mplstyle_export_is_the_rcparams_part():
    import matplotlib
    import matplotlib.style

    text = Style().to_mplstyle()
    assert "font.size: 10.0" in text and "xtick.direction: in" in text
    assert "axes.prop_cycle: cycler('color', ['000000', '0072B2'" in text       # '#' starts a comment there
    assert "kwargs" in text.splitlines()[2]                                     # what is left out, said
    import tempfile                                     # matplotlib reads it back
    from pathlib import Path

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.mplstyle"
        p.write_text(text, encoding="utf-8")
        with matplotlib.style.context(str(p)):
            assert matplotlib.rcParams["font.size"] == 10.0
            assert matplotlib.rcParams["axes.prop_cycle"].by_key()["color"][1].lower() == "#0072b2"


def test_mplstyle_import_turns_texts_into_json_values_and_lists_refused_lines():
    text = ("font.size: 9\naxes.prop_cycle: cycler('color', ['1f77b4', 'ff7f0e'])\nlegend.loc: (0.5, 0.5)\n"
            "figure.hooks: x\nlines.dashed_pattern: 3, 1\ntext.usetex: True\nxtick.color: 333333\n"
            "axes.grid: True\nfont.family: serif, DejaVu Serif\nno.such: 1\n# a comment\n\n")
    data, problems = from_mplstyle(text, "my.mplstyle")
    assert data == {"lbd_style": 4, "rcparams": {
        "font.size": 9.0, "axes.prop_cycle": "cycler('color', ['1f77b4', 'ff7f0e'])", "legend.loc": "(0.5, 0.5)",
        "lines.dashed_pattern": [3.0, 1.0], "xtick.color": "#333333", "axes.grid": True,
        "font.family": ["serif", "DejaVu Serif"]}}
    assert len(problems) == 3 and all(p.startswith("my.mplstyle: line") for p in problems)
    assert from_dict(data).rc("font.size") == 9


def test_mplstyle_roundtrip_keeps_the_rcparams():
    s = from_dict({"rcparams": {"grid.linestyle": [0, [3, 1]], "legend.loc": "(0.5, 0.5)", "xtick.color": "#333333"}})
    data, problems = from_mplstyle(s.to_mplstyle())
    assert problems == []
    back = from_dict(data)
    assert {k: back.rc(k) for k in s.rcparams if k != "axes.prop_cycle"} == \
        {k: s.rc(k) for k in s.rcparams if k != "axes.prop_cycle"}
    assert [c.lower().lstrip("#") for c in back.colors] == [c.lower().lstrip("#") for c in s.colors]


# ---- the catalogue -------------------------------------------------------------------------


def test_the_catalogue_has_every_rcparam_and_call():
    import matplotlib

    from lbd.plot.style import catalogue

    c = catalogue()
    keys = {i["key"] for i in c["rcparams"]}
    assert keys == set(matplotlib.rcParams)
    lw = next(i for i in c["rcparams"] if i["key"] == "lines.linewidth")
    assert lw["kind"] == "number" and lw["default"] == 1.5 and lw["builtin"] == 1.0 and lw["class"] == "allowed"
    assert lw["help"] and lw["common"] == "Line width"
    hooks = next(i for i in c["rcparams"] if i["key"] == "figure.hooks")
    assert hooks["class"] == "refused" and "run programs" in hooks["why"]
    loc = next(i for i in c["rcparams"] if i["key"] == "legend.loc")
    assert loc["kind"] == "text" or loc["kind"] == "choice"
    scatter = next(i for i in c["kwargs"] if i["call"] == "scatter")
    assert "s" in scatter["arguments"] and "marker" not in scatter["arguments"] and "c" not in scatter["arguments"]
    assert {i["call"] for i in c["kwargs"]} == set(CALLS)
    json.dumps(c)                                        # the server sends it as JSON


def test_every_allowed_rcparam_has_help():
    """The forms show help for every setting a style may set: matplotlib's own words (its
    matplotlibrc template), else LBD's (rcparams_help.json); LBD's file names only such settings."""
    import matplotlib

    from lbd.plot import rcparams as rcp

    allowed = [k for k in matplotlib.rcParams if rcp.rcparam_class(k).kind == "allowed"]
    assert [k for k in allowed if not rcp.rcparam_help(k).strip()] == []
    own = rcp.lbd_help()
    assert [k for k in own if k not in matplotlib.rcParams or rcp.rcparam_class(k).kind != "allowed"] == []
    assert all(isinstance(t, str) and t.strip() for t in own.values())
    mpl = rcp.matplotlibrc_help()
    assert all(rcp.rcparam_help(k) == own[k] for k in own if not mpl.get(k))   # LBD's words where matplotlib has none
    assert rcp.rcparam_help("lines.linewidth") == rcp.matplotlibrc_help()["lines.linewidth"]


def test_without_matplotlibs_template_the_help_says_so(monkeypatch, tmp_path):
    """28a recheck R-13: a matplotlib without its matplotlibrc template (a packaged app that left it
    out) is said once; every setting still has words: LBD's own, or why there are none."""
    import warnings

    import matplotlib

    import lbd
    from lbd.plot import rcparams as rcp

    monkeypatch.setattr(matplotlib, "get_data_path", lambda: str(tmp_path))
    rcp.matplotlibrc_help.cache_clear()
    try:
        with pytest.warns(lbd.LBDWarning, match="matplotlibrc can't be read.*reinstall matplotlib"):
            assert rcp.rcparam_help("lines.linewidth") == rcp.NO_TEMPLATE_HELP
        with warnings.catch_warnings():
            warnings.simplefilter("error")                 # said once, not for every setting
            own = next(iter(rcp.lbd_help()))
            assert rcp.rcparam_help(own) == rcp.lbd_help()[own]
            allowed = [k for k in matplotlib.rcParams if rcp.rcparam_class(k).kind == "allowed"]
            assert all(rcp.rcparam_help(k).strip() for k in allowed)
    finally:
        rcp.matplotlibrc_help.cache_clear()


def test_every_example_style_file_loads_without_a_warning(example_files):
    """The shipped example styles hold only settings LBD knows (plan 23, F-209)."""
    import warnings

    from lbd.plot import load_style

    files = sorted(example_files.rglob("*.lbd.json"))
    assert files
    for f in files:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            load_style(f)
        data = json.loads(f.read_text(encoding="utf-8"))
        from_dict(data)                                 # as a dict too: unknown settings would be refused
