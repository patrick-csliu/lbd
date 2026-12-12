"""Plugins' drawing parts in lp.plot (plan 30, 3c): the demo's plot type, drawing addition, axis
format and plot options. `import lbd.plot` loads no plugin: a view that uses a plugin's part is drawn
without it and says so once, until the script asks for the plugin (`lbd.plugins.use`); then it is
drawn with it. The view records the plugins its parts come from, with their versions."""

import sys
import warnings

import numpy as np
import pytest

from plugins_helpers import DEMO, install_copy

import lbd
import lbd.plot as lp
import lbd.plugins
from lbd.plot import additions, kinds, plugin_parts, render, ticks
from lbd.plugins import using


@pytest.fixture
def clean(monkeypatch):
    """No plugin used before; what a test loads and registers is taken out after it."""
    monkeypatch.setattr(using, "_USED", {})
    monkeypatch.setattr(using, "_HOOKS", {})
    monkeypatch.delenv("LBD_NO_PLUGINS", raising=False)
    before = set(sys.modules)
    yield
    for pid in list(plugin_parts.PLUGINS):
        plugin_parts.remove(pid)
    for name in set(sys.modules) - before:
        if name.startswith("lbd_demo"):
            del sys.modules[name]


@pytest.fixture
def demo(tmp_path, monkeypatch, clean):
    """The demo installed (a copy) in a scratch folder this Python finds; not yet used."""
    monkeypatch.syspath_prepend(str(install_copy(DEMO, tmp_path / "site")))


def sweep():
    d = lbd.Dataset(title="sweep")
    d.add_axis("f", np.linspace(1.0, 2.0, 5), unit="Hz", label="Frequency")
    d.add_axis("p", [0.0, 1.0, 2.0], unit="dBm", label="Power")
    z = (np.arange(15.0) + 1j * np.arange(15.0)[::-1]).reshape(5, 3)
    d.add_value("z", z, axes=["f", "p"], unit="V")
    d.add_value("v", np.arange(15.0).reshape(5, 3), axes=["f", "p"], unit="V")
    return d


def said(record, text=""):
    return [str(w.message) for w in record if issubclass(w.category, render.RenderWarning) and text in str(w.message)]


def gids(fig, gid):
    return [line for line in fig.axes[0].lines if line.get_gid() == gid]


POLAR_VIEW = {"kind": "lbd-demo:polar", "values": ["z"], "x": "f", "lbd": {"lbd-demo:polar": {"unit_circle": True}},
              "plugins": {"lbd-demo": "0.1.0"}}


HOMEPAGE = "https://example.org/lbd-demo"           # the demo's [project.urls] Homepage
RECORD = {"lbd-demo": {"version": "0.1.0", "name": "LBD Demo", "homepage": HOMEPAGE,
                       "parts": {"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "curve"}}}}


def test_a_view_of_plan_30_without_a_fallback_is_drawn_without_the_saved_view(demo, tmp_path):
    """Plan 30's record ({id: version}) is still read: it has no fallback, so the figure is drawn
    without the saved view, as plan 30 drew it; the words name what the view records."""
    d = sweep()
    d.plot = POLAR_VIEW
    path = d.save(tmp_path / "s.lbd")
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(lbd.load(path))
    words = said(record, "lbd-demo:polar")
    assert len(set(words)) == 1
    assert ("This view uses the plot type 'lbd-demo:polar' of the plugin lbd-demo 0.1.0 (not here). Ask whoever made "
            "the file. The figure is drawn without the saved view (in a script, run lbd.plugins.use('lbd-demo') before "
            "lp.plot to draw it).") in words[0]
    assert fig.axes[0].name != "polar" and "lbd_demo.drawing" not in sys.modules
    assert lbd.load(path).plot == {**POLAR_VIEW, "lbd_view": 2}            # the file is not changed
    with pytest.raises(render.RenderError, match=r"plot type 'lbd-demo:polar' of the plugin lbd-demo \(not here\)\. "
                                                 "Ask whoever made the file. Choose another plot type"):
        lp.plot(sweep(), "lbd-demo:polar")                                  # asked for: refused


def test_a_saved_view_records_the_plugins_name_homepage_and_the_types_fallback(demo, tmp_path):
    """Plan 35 §19a.1: Save view (lbd.set_plot of the resolved view) records where to get the plugin."""
    lbd.plugins.use("lbd-demo")
    resolved = render.resolve_spec(sweep(), {"kind": "lbd-demo:polar", "values": ["z"], "x": "f"})
    assert resolved["plugins"] == RECORD


def test_without_the_plugin_a_saved_view_draws_as_its_fallback_and_says_where_to_get_it(demo, tmp_path):
    """Plan 35 §19a.2 and 4: no lbd.plugins.use: the saved view is drawn as the plot type's fallback
    (curves) with the view's settings; the warning names the plugin, its version and homepage; the
    plugin is never loaded and the file never changed. Asked for again by the page (kind sent back):
    the same."""
    d = sweep()
    d.plot = {**POLAR_VIEW, "series": "p", "axes": {"title": "Kept"}, "plugins": RECORD}
    path = d.save(tmp_path / "s.lbd")
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(lbd.load(path))
        resolved = render.resolve_spec(lbd.load(path), None)
    words = set(said(record, "Polar (demo)"))
    assert words == {"s.lbd: This view uses the plot type 'Polar (demo)' of the plugin LBD Demo 0.1.0 (not here). Get it "
                     f"from {HOMEPAGE}, or ask whoever made the file. Drawn as Curves instead (in a script, run "
                     "lbd.plugins.use('lbd-demo') before lp.plot to draw it)."}
    ax = fig.axes[0]
    assert ax.name != "polar" and len(ax.lines) == 3 and ax.get_title() == "Kept"      # curves, with the view's settings
    assert "lbd_demo.drawing" not in sys.modules and "lbd-demo" not in plugin_parts.PLUGINS
    assert resolved["kind"] == "curve" and resolved["plugins"] == RECORD                # the record kept as saved
    assert resolved["lbd"]["lbd-demo:polar"] == {"unit_circle": True}                   # its options kept for later
    assert resolved["drawn_as"] == {"kind": "curve", "title": "Curves", "type": "lbd-demo:polar",
                                    "type_title": "Polar (demo)", "needs": "LBD Demo 0.1.0", "words": next(iter(words))[7:]}
    assert lbd.load(path).plot == {**d.plot, "lbd_view": 2}                            # the file is not changed
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", render.RenderWarning)
        again = render.resolve_spec(lbd.load(path), {k: v for k, v in resolved.items() if k != "drawn_as"})
        assert again["kind"] == "curve" and again["drawn_as"]["needs"] == "LBD Demo 0.1.0" and again["series"] == "p"
        assert "drawn_as" not in render.resolve_spec(lbd.load(path), {"kind": "heatmap"})  # another type chosen: no mark
        sent_back = render.resolve_spec(lbd.load(path), {"kind": "lbd-demo:polar"})          # the saved kind, sent back
    assert sent_back["kind"] == "curve" and "drawn_as" in sent_back


def test_a_fallback_that_cant_draw_the_values_falls_to_lbds_choice(demo, tmp_path):
    """Never blank: a recorded fallback that can't draw the saved values (a heat map of one curve)
    is said and LBD chooses the plot type, as for any saved type that doesn't fit."""
    d = lbd.Dataset()
    d.add_axis("f", np.linspace(1.0, 2.0, 5))
    d.add_value("v", np.arange(5.0), axes=["f"])
    record = {"lbd-demo": {**RECORD["lbd-demo"], "parts": {"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "heatmap"}}}}
    d.plot = {"kind": "lbd-demo:polar", "values": ["v"], "plugins": record}
    with warnings.catch_warnings(record=True) as record_:
        warnings.simplefilter("always")
        resolved = render.resolve_spec(d, None)
    assert resolved["kind"] == "curve" and "drawn_as" not in resolved
    assert said(record_, "Drawn as Heat map instead") and said(record_, "using the default instead")


def test_after_use_the_plugin_plot_type_draws_and_is_recorded(demo, tmp_path):
    lbd.plugins.use("lbd-demo")
    d = sweep()
    d.plot = POLAR_VIEW
    again = lbd.load(d.save(tmp_path / "s.lbd"))
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(again)
    assert not said(record)
    ax = fig.axes[0]
    assert ax.name == "polar"
    drawn = gids(fig, "lbd-demo-polar")
    assert len(drawn) == 3 and len(gids(fig, "lbd-demo-unit-circle")) == 1          # one per trace (Power)
    z = d.values["z"].data
    assert np.allclose(drawn[0].get_ydata(), np.abs(z[:, 0])) and np.allclose(drawn[0].get_xdata(), np.angle(z[:, 0]))
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Power = 0 dBm", "Power = 1 dBm", "Power = 2 dBm"]
    resolved = render.resolve_spec(again, None)
    assert resolved["kind"] == "lbd-demo:polar" and resolved["plugins"] == RECORD      # plan 30's record made new
    assert resolved["lbd"]["lbd-demo:polar"] == {"unit_circle": True}
    assert render.resolve_spec(sweep(), {"kind": "lbd-demo:polar", "values": ["z"]})["lbd"]["lbd-demo:polar"] == \
        {"unit_circle": False}                                              # its default, written out


def test_a_plugin_plot_types_rules_and_options_are_checked(demo):
    lbd.plugins.use("lbd-demo")
    assert kinds.KINDS["lbd-demo:polar"].title == "Polar (demo)"
    with pytest.raises(render.RenderError, match=r"lbd.lbd-demo:polar \(Polar \(demo\)\): unit_circle should be boolean"):
        render.resolve_spec(sweep(), {"kind": "lbd-demo:polar", "lbd": {"lbd-demo:polar": {"unit_circle": "yes"}}})
    with pytest.raises(render.RenderError, match=r"unknown option\(s\) \['colour'\]"):
        render.resolve_spec(sweep(), {"kind": "lbd-demo:polar", "lbd": {"lbd-demo:polar": {"colour": "red"}}})
    d = sweep()
    d.add_value("w", np.ones((5, 3)), axes=["f", "p"])
    with pytest.raises(render.RenderError, match="draws at least 1 and at most 2 values, not 3"):
        render.resolve_spec(d, {"kind": "lbd-demo:polar", "values": ["z", "v", "w"]})
    d.plot = {"kind": "lbd-demo:polar", "values": ["z"], "lbd": {"lbd-demo:polar": {"unit_circle": 3}}}
    with pytest.warns(render.RenderWarning, match="saved view: lbd.lbd-demo:polar .*; its defaults are used"):
        assert render.resolve_spec(d, None)["lbd"]["lbd-demo:polar"] == {"unit_circle": False}
    with pytest.raises(render.RenderError, match="is a single number"):
        d.add_value("one", 3.0)
        render.resolve_spec(d, {"kind": "lbd-demo:polar", "values": ["one"]})


DECORATED = {"kind": "curve", "values": ["v"], "x": "f", "series": "p",
             "drawings": [{"type": "lbd-demo:mean_line", "options": {"label": "average"}}],
             "lbd": {"curve": {"axis_formats": {"x": "lbd-demo:degrees"},
                               "plugins": {"lbd-demo:baseline": {"level": 2.5}}}}}


def test_drawing_additions_axis_formats_and_plot_options_after_use(demo, tmp_path):
    lbd.plugins.use("lbd-demo")
    d = sweep()
    d.plot = DECORATED
    again = lbd.load(d.save(tmp_path / "s.lbd"))
    fig = lp.plot(again)
    fig.canvas.draw()
    ax = fig.axes[0]
    (mean,) = gids(fig, "lbd-demo-mean")
    assert mean.get_ydata()[0] == pytest.approx(np.mean(d.values["v"].data[:, 0]))
    assert "average" in [t.get_text() for t in ax.get_legend().get_texts()]
    (base,) = gids(fig, "lbd-demo-baseline")
    assert base.get_ydata()[0] == 2.5
    labels = [t.get_text() for t in ax.get_xticklabels() if t.get_text()]
    assert labels and all(t.endswith("°") for t in labels)
    resolved = render.resolve_spec(again, None)
    assert resolved["plugins"] == {"lbd-demo": {                          # recorded: the parts' plugin
        "version": "0.1.0", "name": "LBD Demo", "homepage": HOMEPAGE,
        "parts": {"lbd-demo:mean_line": {"title": "Mean line (demo)"}, "lbd-demo:degrees": {"title": "Degrees (demo)"},
                  "lbd-demo:baseline": {"title": "Baseline (demo)"}}}}
    assert resolved["drawings"] == [{"type": "lbd-demo:mean_line", "options": {"label": "average"}}]
    assert {"name": "lbd-demo:mean_line", "title": "Mean line (demo)", "kinds": ["curve"]} in additions.listed()
    assert {"name": "lbd-demo:degrees", "title": "Degrees (demo)", "kinds": None} in ticks.listed_formats()
    assert {"name": "lbd-demo:baseline", "title": "Baseline (demo)", "kinds": ["curve"]} in kinds.listed_options()


def test_without_use_the_parts_are_kept_said_and_not_drawn(demo, tmp_path):
    d = sweep()
    d.plot = DECORATED
    path = d.save(tmp_path / "s.lbd")
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        again = lbd.load(path)
        resolved = render.resolve_spec(again, None)
        fig = lp.plot(again)
    for name, undo in (("lbd-demo:mean_line", "The plot is drawn without it"),
                       ("lbd-demo:degrees", "The axis shows LBD's numbers"), ("lbd-demo:baseline", "The plot is drawn without them")):
        words = set(said(record, name))
        assert len(words) == 1, name
        text = words.pop()
        assert f"'{name}' of the plugin lbd-demo (not here). Ask whoever made the file. {undo}" in text, text
        assert "lbd.plugins.use('lbd-demo')" in text, name
    assert not gids(fig, "lbd-demo-mean") and not gids(fig, "lbd-demo-baseline")
    assert resolved["drawings"] == DECORATED["drawings"]                    # kept: they come back with the plugin
    assert resolved["lbd"]["curve"] == DECORATED["lbd"]["curve"]
    assert "plugins" not in resolved                                       # no version known: none recorded


def test_without_use_the_other_parts_say_what_is_missing_and_where_to_get_it(demo, tmp_path):
    """Plan 35 §19a.5: a drawing addition, axis format or plot options of a plugin that isn't here:
    each says its title, the plugin, version and homepage; the figure is drawn without it."""
    lbd.plugins.use("lbd-demo")
    d = sweep()
    d.plot = DECORATED
    resolved = render.resolve_spec(d, None)
    plugin_parts.remove("lbd-demo")                                         # as on a computer without it
    d.plot = {**DECORATED, "plugins": resolved["plugins"]}
    path = d.save(tmp_path / "s.lbd")
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(lbd.load(path))
    for what, title in (("drawing addition", "Mean line (demo)"), ("axis format", "Degrees (demo)"),
                        ("plot options", "Baseline (demo)")):
        assert set(said(record, f"the {what} '{title}' of the plugin LBD Demo 0.1.0 (not here). Get it from {HOMEPAGE}, "
                                "or ask whoever made the file.")), what
    assert not gids(fig, "lbd-demo-mean") and not gids(fig, "lbd-demo-baseline") and len(fig.axes[0].lines) == 3


def test_the_record_is_made_again_from_the_parts_used(demo):
    lbd.plugins.use("lbd-demo")
    d = sweep()
    d.plot = {**DECORATED, "plugins": {"lbd-demo": "0.1.0", "lbd-other": "2.0"}}
    resolved = render.resolve_spec(d, None)
    assert list(resolved["plugins"]) == ["lbd-demo"]                       # lbd-other: no part of it is used
    with pytest.raises(render.RenderError, match="plugins must be an object"):
        render.resolve_spec(sweep(), {"plugins": ["lbd-demo"]})
    d.plot = {"kind": "curve", "values": ["v"], "plugins": {"not an id": "1"}}
    with pytest.warns(render.RenderWarning, match=r"saved view: plugins: .not an id. isn.t a plugin id .*; left out"):
        render.resolve_spec(d, None)


def test_another_version_of_the_plugin_draws_with_a_note(demo):
    lbd.plugins.use("lbd-demo")
    d = sweep()
    d.plot = {**POLAR_VIEW, "plugins": {"lbd-demo": "0.0.7"}}
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fig = lp.plot(d)
        resolved = render.resolve_spec(d, None)
    words = set(said(record, "0.0.7"))
    assert words == {"this view's plot type 'lbd-demo:polar' is drawn with LBD Demo 0.1.0 (lbd-demo); the view was "
                     "saved with 0.0.7, which may have drawn it differently"}
    assert fig.axes[0].name == "polar" and resolved["plugins"] == RECORD


def test_registered_parts_are_taken_out_with_their_plugin(demo):
    lbd.plugins.use("lbd-demo")
    assert "lbd-demo:polar" in lp.KINDS and "lbd-demo:polar" in render.KINDS
    plugin_parts.remove("lbd-demo")
    assert "lbd-demo:polar" not in kinds.KINDS and "lbd-demo:mean_line" not in additions.ADDITIONS
    assert "lbd-demo:degrees" not in ticks.AXIS_FORMATS and ("curve", "lbd-demo:baseline") not in kinds.PLOT_OPTIONS
    assert plugin_parts.PLUGINS == {}


def test_registering_is_all_or_nothing(clean):
    """Review 30e #1: a part that can't be registered (here the same plot options twice) takes out
    every part registered for the plugin before it, and the error is raised; nothing is left."""
    from types import SimpleNamespace as NS

    option = NS(name="base", title="Base", kinds=["curve"], options={})
    addition = NS(name="mark", title="Mark", offered_on=["curve"], options={})
    c = NS(plot_types=[], drawing_additions=[addition], axis_formats=[], style_presets=[],
           plot_options=[option, option])
    before = (dict(kinds.PLOT_OPTIONS), dict(additions.ADDITIONS))
    with pytest.raises(ValueError, match="registered twice"):
        plugin_parts.add("lbd-dup", "Dup", "1.0", c)
    assert (dict(kinds.PLOT_OPTIONS), dict(additions.ADDITIONS)) == before
    assert "lbd-dup" not in plugin_parts.PLUGINS and "lbd-dup" not in plugin_parts._PARTS
    c.plot_options = [option]                                 # put right: registered, and taken out whole
    plugin_parts.add("lbd-dup", "Dup", "1.0", c)
    assert ("curve", "lbd-dup:base") in kinds.PLOT_OPTIONS and "lbd-dup:mark" in additions.ADDITIONS
    plugin_parts.remove("lbd-dup")
    assert (dict(kinds.PLOT_OPTIONS), dict(additions.ADDITIONS)) == before


def test_the_lists_of_parts_are_read_from_a_copy(monkeypatch):
    """Review 30e #14: the viewer turns a plugin on (its parts registered) while another request
    lists the parts: the list is made from a copy, never "dictionary changed size"."""
    class Late:
        """A part whose title, when read, registers another part (as a turn-on meanwhile does)."""
        def __init__(self, registry, key):
            self.registry, self.key, self.name, self.owner, self.kind, self.kinds = registry, key, "lbd-late:x", "lbd-late:x", "curve", None

        @property
        def title(self):
            self.registry.setdefault(self.key, self)
            return "Late"

    for registry, key, listed in ((additions.ADDITIONS, "lbd-late:y", additions.listed),
                                  (kinds.PLOT_OPTIONS, ("curve", "lbd-late:y"), kinds.listed_options),
                                  (ticks.AXIS_FORMATS, "lbd-late:y", ticks.listed_formats)):
        monkeypatch.setitem(registry, "lbd-late:x" if registry is not kinds.PLOT_OPTIONS else ("curve", "lbd-late:x"),
                            Late(registry, key))
        assert "Late" in [p["title"] for p in listed()]
        registry.pop(key, None)


def test_the_parts_of_a_damaged_view_are_found_without_failing():
    """Review 30e #2: a saved view of any shape (a damaged file) gives its plugins' parts, or none."""
    for spec in ({"kind": "curve", "drawings": 5}, {"drawings": "lbd-demo:x"}, {"lbd": 5}, {"lbd": {"curve": 5}},
                 {"lbd": {"curve": {"axis_formats": ["lbd-demo:degrees"], "plugins": 3}}}, {"kind": ["lbd-demo:polar"]},
                 5, None, [1, 2]):
        assert plugin_parts.parts_of(spec) == {}, spec
    assert plugin_parts.parts_of({"kind": "lbd-demo:polar", "drawings": [5, {"type": "lbd-demo:mean_line"}]}) == {
        "lbd-demo": [("plot type", "lbd-demo:polar"), ("drawing addition", "lbd-demo:mean_line")]}


def test_a_part_whose_code_isnt_loaded_says_so():
    """Registered from the manifest only (as the viewer's server does), never drawn there."""
    from lbd.plugins import read_manifest

    manifest = read_manifest(DEMO / "src" / "lbd_demo" / "lbd-plugin.toml")
    plugin_parts.add("lbd-demo", "LBD Demo", "0.1.0", manifest.contributions)
    try:
        assert render.resolve_spec(sweep(), {"kind": "lbd-demo:polar", "values": ["z"]})["plugins"] == {"lbd-demo": {
            "version": "0.1.0", "name": "LBD Demo", "parts": {"lbd-demo:polar": {"title": "Polar (demo)", "fallback": "curve"}}}}
        with pytest.raises(render.RenderError, match="is known here, but its code isn't loaded in this process"):
            lp.plot(sweep(), "lbd-demo:polar", "z")
    finally:
        plugin_parts.remove("lbd-demo")


def test_a_plugins_style_preset_after_use(demo, tmp_path):
    """The demo's preset is "lbd-demo.print", beside LBD's built-in ones (changed, it is a file here;
    deleting the file goes back to the plugin's), until the plugin's parts are taken out."""
    from lbd.plot.presets import PLUGIN_PRESETS

    store = lp.PresetStore(tmp_path / "styles")
    assert "lbd-demo.print" not in store.names() and PLUGIN_PRESETS == {}
    lbd.plugins.use("lbd-demo")
    assert store.names()[0] == "default" and "lbd-demo.print" in store.names()
    assert store.is_builtin("lbd-demo.print") and store.plugin_of("lbd-demo.print") == "LBD Demo"
    assert store.plugin_of("default") is None
    assert store.title_of("lbd-demo.print") == "Demo print" and store.title_of("default") is None
    s = store.style("lbd-demo.print")
    assert s.rc("font.size") == 7 and s.description.startswith("The demo's preset")
    store.save("lbd-demo.print", {"rcparams": {"font.size": 9}})
    assert store.style("lbd-demo.print").rc("font.size") == 9 and store.is_customized("lbd-demo.print")
    store.delete("lbd-demo.print")                                   # back to the plugin's
    assert store.style("lbd-demo.print").rc("font.size") == 7
    with pytest.raises(lp.StyleError, match="built in and unchanged"):
        store.delete("lbd-demo.print")
    plugin_parts.remove("lbd-demo")
    assert "lbd-demo.print" not in store.names()
    assert store.title_of("lbd-demo.print") is None


def test_a_preset_file_that_cant_be_used_is_a_note(tmp_path):
    from types import SimpleNamespace as NS

    (tmp_path / "bad.lbd.json").write_text('{"lbd_style": 4, "rcparams": {"font.size": "big"}}', encoding="utf-8")
    (tmp_path / "old.lbd.json").write_text('{"font_size": 9}', encoding="utf-8")
    c = NS(plot_types=[], drawing_additions=[], axis_formats=[], plot_options=[],
           style_presets=[NS(name="bad", title="Bad", file="bad.lbd.json"), NS(name="old", title="Old", file="old.lbd.json"),
                          NS(name="out", title="Out", file="../out.lbd.json")])
    try:
        notes = plugin_parts.add("lbd-x", "X", "1.0", c, tmp_path)
    finally:
        plugin_parts.remove("lbd-x")
    assert len(notes) == 3 and all(n.startswith("X 1.0: its style preset") for n in notes)
    assert "older LBD" in notes[1] and "in the plugin's package" in notes[2]


def test_the_words_of_the_hint_work_after_import_lbd_alone(tmp_path):
    """F-3205: the warning says to run lbd.plugins.use('…'); with only `import lbd, lbd.plot` it was
    an AttributeError. Reading files still doesn't import the plugin tools."""
    import subprocess
    import sys

    code = ("import sys, lbd, lbd.plot\n"
            "assert 'lbd.plugins.using' not in sys.modules\n"
            "print(callable(lbd.plugins.use))\n"
            "try:\n    lbd.nothing_like_it\nexcept AttributeError as e:\n    print(e)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=tmp_path)
    assert out.stdout.splitlines() == ["True", "module 'lbd' has no attribute 'nothing_like_it'"], out.stderr


def test_a_plugin_that_is_turned_off_is_said_so_with_its_titles(clean):
    """F-3219: in LBD Viewer, a plugin that is here but off isn't "not here", and a view that records
    nothing of it (a panel's) still gets its titles."""
    from lbd.plot import plugin_parts

    record = {"lbd-demo": {"name": "LBD Demo", "version": "0.1.0", "parts": {"lbd-demo:steps": {"title": "Steps (demo)"}}}}
    hint = plugin_parts.HINT
    try:
        plugin_parts.in_viewer(record)
        assert plugin_parts.missing("plot type", "lbd-demo:steps", {}, "choose another plot type") == (
            "This view uses the plot type 'Steps (demo)' of the plugin LBD Demo 0.1.0, which is turned off. Choose another "
            "plot type (turn it on in Settings → Plugins to draw it).")
    finally:
        plugin_parts.in_viewer({})
        plugin_parts.HINT = hint
