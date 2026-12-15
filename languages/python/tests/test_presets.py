"""PresetStore: names, files on disk, resolution order, the viewer's default preset."""

import json

import pytest

pytest.importorskip("matplotlib")

import lbd.plot as lp  # noqa: E402
from lbd.plot.presets import BUILTIN_PRESETS, PresetStore, check_name, config_dir, default_preset_name  # noqa: E402
from lbd.plot.style import OlderStyleError, StyleError, StyleWarning  # noqa: E402


@pytest.fixture
def store(tmp_path):
    return PresetStore(tmp_path / "styles")


# ---- construction ------------------------------------------------------------------------------


def test_default_folder_follows_lbd_config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path))
    assert config_dir() == tmp_path
    assert PresetStore().dir == tmp_path / "styles"


def test_directory_argument_checks():
    with pytest.raises(ValueError, match="empty"):
        PresetStore("")
    with pytest.raises(TypeError):
        PresetStore(5)


# ---- names -------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["paper", "Paper 2", "a.b-c_d", "x" * 64])
def test_valid_names(name):
    assert check_name(name) == name


@pytest.mark.parametrize("name", ["", " x", "../x", "a/b", "a\\b", "x" * 65, "con", "NUL.json", "com3", "end.",
                                  "end ", "瓣", 5, None])
def test_invalid_names(name):
    with pytest.raises(StyleError):
        check_name(name)


@pytest.mark.parametrize("method", ["preset", "style", "delete", "is_customized", "is_builtin"])
def test_every_method_checks_the_name(store, method):
    with pytest.raises(StyleError):
        getattr(store, method)("../escape")


def test_names_order_and_builtins(store):
    assert store.names() == ["default"]
    store.save("alpha", {})
    store.save("Zeta", {})
    assert store.names() == ["default", "alpha", "Zeta"]
    assert all(store.is_builtin(n) for n in BUILTIN_PRESETS) and not store.is_builtin("alpha")


def test_unusable_files_are_reported(store):
    store.dir.mkdir(parents=True)
    (store.dir / "con.lbd.json").write_text("{}")
    (store.dir / "old.json").write_text("{}")        # not <name>.lbd.json
    (store.dir / "folder.json").mkdir()
    with pytest.warns(StyleWarning, match="con.lbd.json, old.json"):
        names = store.names()
    assert "con" not in names and "old" not in names and "folder" not in names


def test_names_are_not_case_sensitive(store):
    store.save("paper", {})
    with pytest.raises(StyleError, match="not case-sensitive"):
        store.save("Paper", {})
    with pytest.raises(StyleError, match="already exists"):
        store.import_file("PAPER", {"lbd_style": 4})
    store.import_file("PAPER", {"lbd_style": 4, "rcparams": {"font.size": 12}}, overwrite=True)   # updates "paper"
    assert store.style("paper").rc("font.size") == 12


# ---- save / preset / style -------------------------------------------------------------------------


def test_save_stores_only_differences(store):
    stored = store.save("paper", {"rcparams": {"font.size": 9, "lines.linewidth": 1.0}})
    assert stored == {"lbd_style": 4, "name": "paper", "rcparams": {"font.size": 9}}
    on_disk = json.loads((store.dir / "paper.lbd.json").read_text(encoding="utf-8"))
    assert on_disk == stored
    assert store.preset("paper") == {"lbd_style": 4, "rcparams": {"font.size": 9}}
    assert store.style("paper").name == "paper"
    assert not list(store.dir.glob("*.tmp*"))


def test_save_rejects_bad_settings(store):
    with pytest.raises(StyleError, match="font.sise.*did you mean 'font.size'"):
        store.save("paper", {"rcparams": {"font.sise": 9}})
    with pytest.raises(StyleError, match="dict"):
        store.save("paper", [1])
    assert not (store.dir / "paper.lbd.json").exists()


def test_preset_file_problems(store):
    store.dir.mkdir(parents=True)
    (store.dir / "broken.lbd.json").write_text("{nope")
    with pytest.raises(StyleError, match="not valid JSON"):
        store.preset("broken")
    (store.dir / "listy.lbd.json").write_text("[1, 2]")
    with pytest.raises(StyleError, match="JSON object"):
        store.preset("listy")
    (store.dir / "future.lbd.json").write_text(json.dumps({"lbd_style": 4, "lbd": {"hologram": True}}))
    with pytest.warns(StyleWarning, match="hologram"):
        assert store.style("future").rc("font.size") == 10


def test_unknown_preset(store):
    with pytest.raises(KeyError, match="no style preset named 'nope'"):
        store.preset("nope")


# ---- delete --------------------------------------------------------------------------------------


def test_delete(store):
    store.save("paper", {})
    store.delete("paper")
    assert "paper" not in store.names()
    with pytest.raises(KeyError):
        store.delete("paper")
    with pytest.raises(StyleError, match="nothing to delete"):
        store.delete("default")
    store.save("default", {"rcparams": {"font.size": 12}})
    assert store.is_customized("default")
    store.delete("default")                  # resets the built-in
    assert not store.is_customized("default") and store.style("default").rc("font.size") == 10


# ---- resolve --------------------------------------------------------------------------------------


def test_resolve_layers(store):
    store.save("paper", {"rcparams": {"font.size": 9, "lines.linewidth": 2}})
    s = store.resolve("paper", file_style={"lbd_style": 4, "rcparams": {"lines.linewidth": 3}},
                      override={"rcparams": {"savefig.dpi": 300}})
    assert (s.rc("font.size"), s.rc("lines.linewidth"), s.dpi) == (9, 3, 300)
    assert s.name == "paper"


def test_resolve_leaves_out_an_older_files_own_style_with_a_warning(store):
    with pytest.warns(StyleWarning, match="file's own style changes.*older LBD.*drawn without them"):
        s = store.resolve("default", file_style={"figure": {"width_mm": 70}})
    assert s.size_mm == pytest.approx((85, 64))


def test_resolve_unknown_preset(store):
    with pytest.raises(StyleError, match="available"):
        store.resolve("nope")


def test_resolve_file_style_is_lenient_override_is_strict(store):
    with pytest.warns(StyleWarning, match="nonsense"):
        s = store.resolve("default", file_style={"lbd_style": 4, "lbd": {"nonsense": 1}, "rcparams": {"font.size": 7}})
    assert s.rc("font.size") == 7
    with pytest.raises(StyleError, match="nonsense"):
        store.resolve("default", override={"lbd": {"nonsense": 1}})


# ---- default preset ---------------------------------------------------------------------------------


def test_default_preset_name(tmp_path):
    assert default_preset_name(tmp_path) == "default"          # no settings yet: silent
    PresetStore(tmp_path / "styles").save("paper", {})
    (tmp_path / "settings.json").write_text(json.dumps({"default_style": "paper"}))
    assert default_preset_name(tmp_path) == "paper"


@pytest.mark.parametrize("content, match", [
    ("{nope", "can't read"),
    ("[1]", "not a JSON object"),
    (json.dumps({"default_style": 5}), "must be text"),
    (json.dumps({"default_style": "gone"}), "no longer exists"),
    (json.dumps({"default_style": "old"}), "made by an older LBD"),
])
def test_default_preset_problems_warn(tmp_path, content, match):
    (tmp_path / "styles").mkdir()
    (tmp_path / "styles" / "old.lbd.json").write_text(json.dumps({"lbd_style": 3, "figure": {}}))
    (tmp_path / "settings.json").write_text(content)
    with pytest.warns(StyleWarning, match=match):
        assert default_preset_name(tmp_path) == "default"


def test_lp_functions_use_the_store(tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path))
    PresetStore().save("paper", {"rcparams": {"font.size": 11}})
    assert "paper" in lp.list_styles()
    assert lp.load_style("paper").rc("font.size") == 11
    (tmp_path / "settings.json").write_text(json.dumps({"default_style": "paper"}))
    assert lp.default_style().rc("font.size") == 11


def test_default_preset_is_the_built_in_style_with_its_description(store):
    """Plan 33 item 2: the description belongs to the built-in style, so the default preset sets
    nothing of its own (the Styles page then says "built-in" beside it, as for every setting)."""
    from lbd.plot.presets import BUILTIN_PRESETS
    from lbd.plot.style import Style

    assert BUILTIN_PRESETS["default"] == {}
    assert "APS and AIP" in Style().description
    s = store.style("default")
    s.name = None
    assert s == Style()


def test_saving_keeps_settings_this_lbd_does_not_know(store):
    """A preset written by a newer LBD (or another computer) keeps its unknown settings when it is
    saved here (plan 20.21, bug 2)."""
    path = store.dir / "paper.lbd.json"
    store.dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"lbd_style": 4, "name": "paper", "rcparams": {"font.size": 9},
                                "lbd": {"legend": {"glow": True}}, "later": {"a": [1]}}), encoding="utf-8")
    stored = store.save("paper", {"rcparams": {"font.size": 12}})
    assert stored["rcparams"]["font.size"] == 12
    assert stored["lbd"]["legend"]["glow"] is True and stored["later"] == {"a": [1]}
    assert json.loads(path.read_text(encoding="utf-8")) == stored


def test_version_changes_when_the_preset_changes(store):
    assert store.version("default") is None            # an unchanged built-in: not stored
    store.save("paper", {"rcparams": {"font.size": 9}})
    v1 = store.version("paper")
    store.save("paper", {"rcparams": {"font.size": 11, "lines.linewidth": 2}})
    assert v1 and store.version("paper") != v1


# ---- presets of an older LBD: not read, not converted (plan 28a, D3) ------------------------------


def _write_older(store, name="old", data=None):
    store.dir.mkdir(parents=True, exist_ok=True)
    (store.dir / f"{name}.lbd.json").write_text(json.dumps(data or {"lbd_style": 3, "figure": {"width_mm": 90}}),
                                                encoding="utf-8")


def test_an_older_preset_is_listed_apart_and_not_read(store):
    _write_older(store)
    _write_older(store, "older_still", {"figure": {"width_mm": 90}})        # no version at all
    assert store.names() == ["default"]
    assert store.older_names() == ["old", "older_still"]
    assert store.is_older("old") and not store.is_older("default")
    with pytest.raises(OlderStyleError, match="old.lbd.json.*older LBD.*not read"):
        store.style("old")
    assert store.kept("old") == {}


def test_load_style_says_a_preset_is_older(store, tmp_path, monkeypatch):
    monkeypatch.setenv("LBD_CONFIG_DIR", str(store.dir.parent))
    _write_older(store)
    with pytest.raises(OlderStyleError, match="older LBD"):
        lp.load_style("old")


def test_an_older_changed_builtin_draws_as_built_in_with_a_note(store):
    _write_older(store, "default")
    with pytest.warns(StyleWarning, match="older LBD.*built-in 'default' is used"):
        s = store.style("default")
    assert s.rc("font.size") == 10
    assert store.is_customized("default")
    store.delete("default")                                 # the old file can be removed
    assert store.older_names() == []


def test_saving_over_an_older_preset_replaces_it_whole(store):
    _write_older(store)
    stored = store.save("old", {"rcparams": {"font.size": 9}})
    assert stored == {"lbd_style": 4, "name": "old", "rcparams": {"font.size": 9}}
    assert store.names() == ["default", "old"]


def test_an_older_style_is_not_imported_or_saved(store):
    with pytest.raises(OlderStyleError):
        store.import_file("x", {"figure": {"width_mm": 90}})
    with pytest.raises(OlderStyleError):
        store.save("x", {"lbd_style": 3, "rcparams": {}})


# ---- settings from a newer LBD: kept, never dropped (plan 23, F-202, F-203, F-700, F-701) -------

NEWER = {"lbd_style": 4, "rcparams": {"font.size": 9, "xtick.major.pad": 2, "axes.newer_mpl_key": 5},
         "lbd": {"legend": {"show": "sometimes", "future_knob": 3}},
         "kwargs": {"legend": {"newer_arg": 1}},
         "future_section": {"a": 1}}
NEWER_KEPT = {"lbd": {"legend": {"show": "sometimes", "future_knob": 3}}, "kwargs": {"legend": {"newer_arg": 1}},
              "future_section": {"a": 1}, "rcparams": {"axes.newer_mpl_key": 5}}


def _write_newer(store, name="newer"):
    store.dir.mkdir(parents=True, exist_ok=True)
    (store.dir / f"{name}.lbd.json").write_text(json.dumps(NEWER), encoding="utf-8")


def test_a_newer_value_of_a_known_setting_is_left_out_with_a_warning(store):
    """F-203: a value this version can't take (a newer LBD's choice) doesn't make the preset unusable."""
    _write_newer(store)
    with pytest.warns(StyleWarning) as rec:
        s = store.style("newer")
    text = " ".join(str(w.message) for w in rec)
    assert "lbd.legend.show" in text and "future_section" in text and "kwargs.legend.newer_arg" in text
    assert "rcparams.axes.newer_mpl_key" in text
    assert s.rc("font.size") == 9 and s.lbd.legend.show == "automatic"
    assert s.rcparams["xtick.major.pad"] == 2 and "axes.newer_mpl_key" not in s.rcparams


def test_typed_input_still_refuses_a_value_it_cant_take(store):
    with pytest.raises(StyleError, match="show"):
        store.save("x", {"lbd": {"legend": {"show": "sometimes"}}})


def test_kept_names_what_this_lbd_cant_use(store):
    _write_newer(store)
    assert store.kept("newer") == NEWER_KEPT
    assert store.kept("default") == {}


def test_saving_keeps_newer_values_and_rcparams(store):
    """F-202 and F-203: a save here writes back every part this LBD can't use."""
    _write_newer(store)
    stored = store.save("newer", {"rcparams": {"font.size": 12, "xtick.major.pad": 2}})
    assert stored["rcparams"] == {"font.size": 12, "xtick.major.pad": 2, "axes.newer_mpl_key": 5}
    assert stored["lbd"]["legend"] == {"show": "sometimes", "future_knob": 3}
    assert stored["future_section"] == {"a": 1} and stored["kwargs"]["legend"]["newer_arg"] == 1


def test_saving_the_preset_as_stored_works(store):
    """F-700: a client that sends the stored preset back whole (unknown parts included) can save."""
    _write_newer(store)
    sent = json.loads(json.dumps(NEWER))
    sent["rcparams"]["font.size"] = 11
    stored = store.save("newer", sent)
    assert stored["rcparams"]["font.size"] == 11 and stored["future_section"] == {"a": 1}
    assert stored["lbd"]["legend"]["show"] == "sometimes"


def test_a_value_set_here_replaces_the_kept_one(store):
    _write_newer(store)
    stored = store.save("newer", {"lbd": {"legend": {"show": "on"}}})
    assert stored["lbd"]["legend"]["show"] == "on"
    assert stored["lbd"]["legend"]["future_knob"] == 3


def test_a_new_unknown_setting_is_still_refused(store):
    _write_newer(store)
    with pytest.raises(StyleError, match="future_knob"):
        store.save("newer", {"lbd": {"legend": {"future_knob": 4}}})     # not what the file holds: a typo here


def test_import_keeps_what_this_lbd_cant_use_with_a_warning(store):
    """F-701: a style file from a newer LBD imports; what this version can't use is kept."""
    with pytest.warns(StyleWarning, match="future_section"):
        store.import_file("imported", NEWER)
    assert store.kept("imported") == NEWER_KEPT
    assert store.preset("imported")["rcparams"]["font.size"] == 9


def test_rename_moves_the_preset_and_remembers_the_old_name(store):
    """Plan 23 decision 11 (F-703, F-707)."""
    _write_newer(store, "paper")
    order = []
    store.rename("paper", "paper2", on_written=lambda: order.append(store.names()))
    assert order == [["default", "paper", "paper2"]]         # the new one is written before the old goes
    assert store.names() == ["default", "paper2"]
    assert store.renamed_from("paper2") == ["paper"]
    assert store.kept("paper2") == NEWER_KEPT                 # moved whole, as stored
    assert "renamed_from" not in store.preset("paper2")       # not a style setting
    store.save("paper2", {"rcparams": {"font.size": 7}})      # a save keeps the old names
    store.rename("paper2", "paper3")
    assert store.renamed_from("paper3") == ["paper", "paper2"]
    store.rename("paper3", "paper")                           # back to an old name: not its own old name
    assert store.renamed_from("paper") == ["paper2", "paper3"]


def test_rename_refusals(store):
    store.save("a", {})
    store.save("b", {})
    with pytest.raises(StyleError, match="already exists"):
        store.rename("a", "B")
    with pytest.raises(StyleError, match="built in"):
        store.rename("default", "mine")
    with pytest.raises(KeyError):
        store.rename("nope", "c")
    store.rename("a", "A")                                    # only the case: allowed
    assert "A" in store.names() and "a" not in store.names()


def test_import_with_overwrite_replaces_the_old_kept_part(store):
    _write_newer(store)
    store.import_file("newer", {"lbd_style": 4, "rcparams": {"font.size": 7}}, overwrite=True)
    assert store.kept("newer") == {}


# ---- read once until a file changes (plan 41, A4) ----------------------------------------------


def _older(store, *names, age=60.0):
    """The preset files as written `age` seconds ago (one written just now is read each time)."""
    import os
    import time

    for n in names:
        os.utime(store.dir / f"{n}.lbd.json", (time.time() - age,) * 2)


def test_the_preset_files_are_read_once_until_one_changes(store, monkeypatch):
    from lbd.plot import presets

    real, read = presets._read_older, []
    monkeypatch.setattr(presets, "_read_older", lambda p: read.append(p.name) or real(p))
    store.save("paper", {"rcparams": {"font.size": 9}})
    store.save("talk", {})
    _older(store, "paper", "talk")
    for _ in range(5):
        assert store.names() == ["default", "paper", "talk"] and store.older_names() == []
    assert sorted(read[-2:]) == ["paper.lbd.json", "talk.lbd.json"]
    n = len(read)
    store.names()
    assert len(read) == n
    # another program: a preset made by an older LBD, one more, one gone
    (store.dir / "paper.lbd.json").write_text(json.dumps({"lbd_style": 3}), encoding="utf-8")
    _older(store, "paper", age=30)
    assert store.names() == ["default", "talk"] and store.older_names() == ["paper"]
    (store.dir / "thesis.lbd.json").write_text(json.dumps({"lbd_style": 4}), encoding="utf-8")
    _older(store, "thesis")
    (store.dir / "talk.lbd.json").unlink()
    assert store.names() == ["default", "thesis"]


def test_a_stores_own_changes_are_seen_at_once(store):
    store.save("paper", {})
    _older(store, "paper")
    assert store.names() == ["default", "paper"]
    store.rename("paper", "Paper")                             # only the case: the same time and size
    assert store.names() == ["default", "Paper"]
    store.rename("Paper", "thesis")
    assert store.names() == ["default", "thesis"]
    store.delete("thesis")
    assert store.names() == ["default"]


def test_files_that_arent_presets_are_said_each_time(store):
    store.save("paper", {})
    (store.dir / "notes.json").write_text("{}", encoding="utf-8")
    _older(store, "paper")
    import os
    os.utime(store.dir / "notes.json", (1e9, 1e9))
    for _ in range(3):
        with pytest.warns(StyleWarning, match="notes.json"):
            assert store.names() == ["default", "paper"]


def test_a_preset_held_by_another_program_is_read_again_next_time(store, monkeypatch):
    from pathlib import Path

    store.save("old", {})
    (store.dir / "old.lbd.json").write_text(json.dumps({"lbd_style": 3}), encoding="utf-8")
    _older(store, "old")
    real = Path.read_text

    def held(self, *args, **kw):
        if self.name == "old.lbd.json":
            raise PermissionError(13, "used by another process", str(self))
        return real(self, *args, **kw)
    with monkeypatch.context() as m:
        m.setattr(Path, "read_text", held)
        assert store.names() == ["default", "old"]             # not known to be older
    assert store.names() == ["default"] and store.older_names() == ["old"]
