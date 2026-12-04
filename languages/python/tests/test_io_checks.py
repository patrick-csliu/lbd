"""Every parameter of lbd's file API, and every error and warning: nothing is accepted silently."""

import json
import warnings

import h5py
import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDWarning


def base(n=4):
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(n, dtype=float), unit="s")
    return d


# ---- Dataset() ------------------------------------------------------------------------------


@pytest.mark.parametrize("kw", [{"title": 5}, {"description": None}, {"title": b"x"}])
def test_dataset_text_must_be_str(kw):
    with pytest.raises(TypeError, match="must be a string"):
        lbd.Dataset(**kw)


def test_repr_lists_axes_and_values():
    d = base()
    d.add_value("y", np.ones(4), axes="x", unit="V")
    text = repr(d)
    assert "axis  x[4] s" in text and "value y(x) float64 V" in text


def test_getitem_and_contains():
    d = base()
    d.add_value("y", np.ones(4), axes="x")
    assert d["y"].name == "y" and d["x"].name == "x"
    assert "y" in d and "x" in d and "z" not in d
    with pytest.raises(KeyError, match="no axis or value named 'z'"):
        d["z"]


# ---- add_axis ---------------------------------------------------------------------------------


@pytest.mark.parametrize("data, match", [
    ([], "empty"),
    ([[1, 2], [3, 4]], "1-D"),
    (5.0, "1-D"),
    ([1.0, np.nan], "NaN or inf"),
    ([1.0, np.inf], "NaN or inf"),
    ([True, False], "real numeric"),
    ([1j, 2j], "real numeric"),
    (["a", "b"], "real numeric"),
    (np.ma.masked_array([1.0, 2.0], mask=[0, 1]), "masked"),
])
def test_add_axis_rejects(data, match):
    with pytest.raises(LBDError, match=match):
        lbd.Dataset().add_axis("x", data)


@pytest.mark.parametrize("kw", [{"unit": None}, {"unit": 3}, {"label": 1.5}])
def test_add_axis_text_arguments(kw):
    with pytest.raises(TypeError):
        lbd.Dataset().add_axis("x", [1.0, 2.0], **kw)


def test_add_axis_label_defaults_to_name():
    assert lbd.Dataset().add_axis("freq", [1.0, 2.0]).label == "freq"


@pytest.mark.parametrize("name", ["1x", "", "a b", "x" * 64, None, 3, "_x", "ä"])
def test_invalid_names(name):
    with pytest.raises(LBDError, match="invalid name"):
        lbd.Dataset().add_axis(name, [1.0])


def test_non_monotonic_axis_warns():
    with pytest.warns(LBDWarning, match="not strictly increasing"):
        lbd.Dataset().add_axis("x", [0.0, 2.0, 1.0])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        lbd.Dataset().add_axis("x", [3.0, 2.0, 1.0])   # decreasing is fine
        lbd.Dataset().add_axis("y", [1.0, 1.0])        # two points: no check


def test_long_double_warns_and_is_stored_as_float64():
    if np.dtype(np.longdouble).itemsize <= 8:
        pytest.skip("long double is float64 on this platform")
    with pytest.warns(LBDWarning, match="long double"):
        a = lbd.Dataset().add_axis("x", np.array([1.0, 2.0], dtype=np.longdouble))
    assert a.data.dtype == np.float64


def test_float16_is_stored_as_float32_silently():
    a = lbd.Dataset().add_axis("x", np.array([1.0, 2.0], dtype=np.float16))
    assert a.data.dtype == np.float32


def test_big_endian_is_made_native():
    a = lbd.Dataset().add_axis("x", np.array([1.0, 2.0], dtype=">f8"))
    assert a.data.dtype.byteorder in ("=", "|", "<")


# ---- add_value -------------------------------------------------------------------------------


@pytest.mark.parametrize("axes", ["x", ["x"], ("x",), "x,", np.array(["x"])])
def test_axes_forms(axes):
    d = base()
    if axes == "x,":
        with pytest.raises(LBDError):
            d.add_value("y", np.ones(4), axes=axes)
        return
    assert d.add_value("y", np.ones(4), axes=axes).axes == ["x"]


def test_axes_errors():
    d = base()
    d.add_axis("z", [1.0, 2.0, 3.0, 4.0])
    with pytest.raises(TypeError, match="dict"):
        d.add_value("y", np.ones(4), axes={"x": 0})
    with pytest.raises(TypeError, match="strings"):
        d.add_value("y", np.ones(4), axes=[1])
    with pytest.raises(TypeError):
        d.add_value("y", np.ones(4), axes=5)
    with pytest.raises(LBDError, match="more than once"):
        d.add_value("y", np.ones((4, 4)), axes=["x", "x"])
    with pytest.raises(LBDError, match="does not exist"):
        d.add_value("y", np.ones(4), axes="nope")
    with pytest.raises(LBDError, match="dimension"):
        d.add_value("y", np.ones(4), axes=["x", "z"])
    with pytest.raises(LBDError, match="size 3"):
        d.add_value("y", np.ones(3), axes="x")


def test_scalar_value_with_empty_axes_string():
    d = lbd.Dataset()
    assert d.add_value("q", 3.5, axes="").shape == ()
    assert d.add_value("r", 2.0).axes == []


@pytest.mark.parametrize("data", [["a"], [None], np.array([object()]), np.ma.masked_array([1.0], mask=[1])])
def test_add_value_rejects_non_numeric(data):
    d = lbd.Dataset()
    d.add_axis("x", [0.0])
    with pytest.raises(LBDError):
        d.add_value("y", data, axes="x")


def test_ragged_data():
    d = lbd.Dataset()
    d.add_axis("x", [0.0, 1.0])
    with pytest.raises(LBDError):
        d.add_value("y", [[1.0], [1.0, 2.0]], axes="x")


@pytest.mark.parametrize("dtype, data, ok", [
    ("int32", [1.0, 2.0], True),
    ("int32", [1.5, 2.0], False),          # would truncate
    ("int32", [np.nan, 1.0], False),
    ("uint8", [300, 1], False),            # would wrap
    ("uint8", [-1, 1], False),
    ("int8", [127, -128], True),
    ("bool", [0, 1], True),
    ("bool", [0, 2], False),
    ("float32", [1e39, 1.0], False),       # would become inf
    ("float32", [1.5, 2.5], True),
    ("float64", [1, 2], True),
    ("complex64", [1 + 1j, 2], True),
    ("float64", [1 + 1j, 2], False),       # would drop the imaginary part
    ("complex64", [1e39 + 0j, 0], False),
    ("float128", [1.0, 2.0], False),       # not an LBD type
    ("str", [1.0, 2.0], False),
])
def test_forced_dtype(dtype, data, ok):
    d = lbd.Dataset()
    d.add_axis("x", [0.0, 1.0])
    if ok:
        v = d.add_value("y", data, axes="x", dtype=dtype)
        assert v.dtype == dtype
        assert np.allclose(np.asarray(v.data, dtype=complex), np.asarray(data, dtype=complex))
    else:
        with pytest.raises(LBDError):
            d.add_value("y", data, axes="x", dtype=dtype)


def test_dtype_must_be_str():
    d = base()
    with pytest.raises(TypeError, match="dtype"):
        d.add_value("y", np.ones(4), axes="x", dtype=np.float32)


@pytest.mark.parametrize("kw", [{"unit": None}, {"label": 3}])
def test_add_value_text_arguments(kw):
    with pytest.raises(TypeError):
        base().add_value("y", np.ones(4), axes="x", **kw)


def test_name_shared_between_axis_and_value():
    d = base()
    with pytest.raises(LBDError, match="already used"):
        d.add_value("x", np.ones(4), axes="x")


# ---- save: everything is checked again -----------------------------------------------------


def test_save_rechecks_values_edited_by_hand(tmp_path):
    d = base()
    d.add_value("y", np.ones(4), axes="x")
    d.values["y"].data = np.ones(5)
    with pytest.raises(LBDError, match=r"size 5.*a\.lbd\.rescue"):
        d.save(tmp_path / "a.lbd")
    d.values["y"].data = np.array(["a"] * 4)
    with pytest.raises(LBDError, match="unsupported dtype"):
        d.save(tmp_path / "a.lbd")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.lbd.2.rescue", "a.lbd.rescue"]   # no .lbd


def test_bad_data_is_kept_in_a_rescue_file_that_recover_reads(tmp_path):
    d = base()
    d.add_value("y", np.arange(4.0), axes="x", unit="V")
    d.meta["T_mK"] = 12
    d.add_tags("kept")
    d.values["y"].data = np.arange(5.0)                  # no longer fits its axis
    with pytest.raises(LBDError, match="lbd.recover"):
        d.save(tmp_path / "a.lbd")
    r = lbd.recover(tmp_path / "a.lbd.rescue")
    assert "size 5" in r["error"] and r["meta"] == {"T_mK": 12} and r["labels"]["tags"] == ["kept"]
    np.testing.assert_array_equal(r["values"]["y"]["data"], np.arange(5.0))
    assert r["values"]["y"]["unit"] == "V" and r["values"]["y"]["axes"] == ["x"]
    np.testing.assert_array_equal(r["axes"]["x"]["data"], np.arange(4.0))


def test_a_setting_that_cant_be_stored_is_left_out_and_the_data_saved(tmp_path):
    d = base()
    d.add_value("y", np.arange(4.0), axes="x")
    d.meta["ok"] = 1
    d.meta["vec"] = [1.0, 2.0]
    d.meta["vec"].append(None)                           # changed by hand after the check
    d.plot = {"kind": "curve"}
    d.plot["xscale"] = "log"
    with pytest.warns(LBDWarning, match=r"saved without plot, meta/vec.*/extra/not_saved"):
        report = d.save(tmp_path / "a.lbd")
    assert report == tmp_path / "a.lbd" and [i.where for i in report.left_out] == ["plot", "meta/vec"]
    e = lbd.load(report)
    np.testing.assert_array_equal(e["y"].data, np.arange(4.0))
    assert e.meta == {"ok": 1} and e.plot is None
    with h5py.File(report, "r") as f:
        kept = dict(f["extra/not_saved"].attrs)
    assert "None" in kept["meta.vec"] and "xscale" in kept["plot"]


def test_check_and_a_dry_run_say_what_a_save_would_do(tmp_path):
    d = base()
    d.add_value("y", np.arange(4.0), axes="x")
    assert d.check() == []
    d.plot = {"kind": "curve"}
    d.plot["xscale"] = "log"
    d.values["y"].data = np.ones(5)
    problems = d.check()
    assert [p.where for p in problems] == ["data", "plot"] and "size 5" in str(problems[0])
    report = d.save(tmp_path / "nowhere" / "a.lbd", dry_run=True)
    assert [p.where for p in report.problems] == ["data", "plot", "path"]
    assert "doesn't exist" in report.problems[-1].what
    assert not (tmp_path / "nowhere").exists() and not list(tmp_path.iterdir())


def test_save_rechecks_axes_and_names(tmp_path):
    d = base()
    d.axes["x"].data = np.array([1.0, np.nan, 2.0, 3.0])
    with pytest.raises(LBDError, match="NaN"):
        d.save(tmp_path / "a.lbd")
    d = base()
    d.axes["y"] = d.axes["x"]
    with pytest.raises(LBDError, match="key and the name"):
        d.save(tmp_path / "a.lbd")
    d = base()
    d.axes["x"] = "not an axis"
    with pytest.raises(LBDError, match="not an lbd.Axis"):
        d.save(tmp_path / "a.lbd")
    d = base()
    with pytest.raises(TypeError):
        d.title = 5


def test_save_refuses_unloaded_values(tmp_path):
    d = base()
    d.add_value("y", np.ones(4), axes="x")
    d.save(tmp_path / "a.lbd")
    info = lbd.info(tmp_path / "a.lbd")
    with pytest.raises(LBDError, match="not loaded"):
        info.save(tmp_path / "b.lbd")


@pytest.mark.parametrize("plot, match", [
    ({"kind": "curve", "xscale": "log"}, "unknown plot setting"),
    ({"axes": {"xlim": [float("nan"), 1]}}, "NaN"),
    (["curve"], "must be a dict"),
    ({"axes": {"title": object()}}, "JSON"),
])
def test_save_checks_the_saved_view(tmp_path, plot, match):
    d = base()
    d.add_value("y", np.ones(4), axes="x")
    with pytest.raises(LBDError, match=match):            # when it is set
        d.plot = plot
    assert d.plot is None


def test_save_checks_style_and_style_name(tmp_path):
    d = base()
    with pytest.raises(LBDError, match="style must be a dict"):
        d.style = "big"
    with pytest.raises(LBDError, match="empty"):
        d.style_name = ""
    with pytest.raises(TypeError):
        d.style_name = 5


def test_save_compression_argument(tmp_path):
    with pytest.raises(LBDError, match="compression"):
        base().save(tmp_path / "a.lbd", compression="zip")


def test_save_extension_warning(tmp_path):
    with pytest.warns(LBDWarning, match=".lbd extension"):
        base().save(tmp_path / "a.h5")


def test_failed_save_keeps_old_file_and_attributes(tmp_path):
    d = base()
    d.save(tmp_path / "a.lbd")
    created = d.created
    d.axes["x"].data = np.array([1.0, np.nan, 2.0, 3.0])
    with pytest.raises(LBDError):
        d.save(tmp_path / "a.lbd")
    assert d.created == created                     # not changed by the failed save
    assert not np.isnan(lbd.load(tmp_path / "a.lbd")["x"].data).any()   # old file intact


# ---- meta ------------------------------------------------------------------------------------


@pytest.mark.parametrize("value, match", [
    (None, "None"),
    (["a", 1], "only text or only numbers"),
    ([[1, 2], [3]], "can't store"),
    ([{"a": 1}], "dicts or None"),
    (2 ** 70, "int64"),
    (object(), "can't store a value"),
    (np.ma.masked_array([1.0]), "masked"),
    (np.array([["a", "b"], ["c", "d"]]), "1-D"),
])
def test_meta_rejects(tmp_path, value, match):
    d = base()
    with pytest.raises(LBDError, match=match):
        d.meta["k"] = value
    with pytest.raises(LBDError, match=match):
        d.meta["group"] = {"inner": {"k": value}}     # nested too
    assert d.meta == {}


@pytest.mark.parametrize("key", ["", "a/b", ".", 5])
def test_meta_bad_keys(tmp_path, key):
    d = base()
    with pytest.raises(LBDError, match="invalid meta key"):
        d.meta[key] = 1


def test_meta_numpy_scalars_and_bool_arrays(tmp_path):
    d = base()
    d.meta.update({"f": np.float32(1.5), "i": np.int16(3), "b": np.array([True, False]), "empty": []})
    d.save(tmp_path / "a.lbd")
    m = lbd.load(tmp_path / "a.lbd").meta
    assert m["f"] == pytest.approx(1.5) and m["i"] == 3
    assert list(m["b"]) == [1, 0] and len(m["empty"]) == 0


def test_meta_must_be_a_dict(tmp_path):
    d = base()
    with pytest.raises(LBDError, match="meta must be a dict"):
        d.meta = [1, 2]
    d.meta = {"a": {"b": 1}}
    assert isinstance(d.meta["a"], lbd.Meta)


# ---- load / info -------------------------------------------------------------------------------


def saved(tmp_path, name="a.lbd"):
    d = base()
    d.add_value("y", np.ones(4), axes="x")
    d.add_value("z", np.zeros(4), axes="x")
    return d.save(tmp_path / name)


def test_load_values_forms(tmp_path):
    p = saved(tmp_path)
    assert lbd.load(p, values="y").values["z"].data is None      # a single name, not its letters
    assert lbd.load(p, values=["y", "z"]).values["z"].data is not None
    assert lbd.load(p, values=()).values["y"].data is None
    with pytest.raises(KeyError, match="no value"):
        lbd.load(p, values="nope")
    with pytest.raises(TypeError):
        lbd.load(p, values=5)
    with pytest.raises(TypeError):
        lbd.load(p, values=[1])


def test_load_missing_and_not_lbd(tmp_path):
    with pytest.raises(FileNotFoundError):
        lbd.load(tmp_path / "nope.lbd")
    (tmp_path / "text.lbd").write_text("hello")
    with pytest.raises(LBDError, match="not an HDF5"):
        lbd.load(tmp_path / "text.lbd")
    with pytest.raises(LBDError, match="folder"):
        lbd.load(tmp_path)


def _raw(tmp_path, build):
    p = tmp_path / "raw.lbd"
    with h5py.File(p, "w") as f:
        f.attrs.update({"lbd_format": "LBD", "lbd_version": "1.0", "title": "", "description": "",
                        "created": "", "writer": "test"})
        f.create_group("meta")
        build(f)
    return p


def test_load_format_violations(tmp_path):
    def no_groups(f):
        pass
    with pytest.raises(LBDError, match="no /axes"):
        lbd.load(_raw(tmp_path, no_groups))

    def bad_name(f):
        f.create_group("axes").create_dataset("1bad", data=[1.0])
        f.create_group("values")
    with pytest.raises(LBDError, match="invalid axis/value name"):
        lbd.load(_raw(tmp_path, bad_name))

    def string_axis(f):
        f.create_group("axes").create_dataset("x", data=np.array([b"a"]))
        f.create_group("values")
    with pytest.raises(LBDError, match="1-D real"):
        lbd.load(_raw(tmp_path, string_axis))

    def string_value(f):
        f.create_group("axes").create_dataset("x", data=[1.0])
        ds = f.create_group("values").create_dataset("v", data=np.array([b"a"]))
        ds.attrs["axes"] = "x"
    with pytest.raises(LBDError, match="unsupported type"):
        lbd.load(_raw(tmp_path, string_value))

    def same_name(f):
        f.create_group("axes").create_dataset("x", data=[1.0])
        ds = f.create_group("values").create_dataset("x", data=[1.0])
        ds.attrs["axes"] = "x"
    with pytest.raises(LBDError, match="axis and a value"):
        lbd.load(_raw(tmp_path, same_name))

    def bad_bool(f):
        f.create_group("axes").create_dataset("x", data=[1.0])
        ds = f.create_group("values").create_dataset("v", data=np.array([0, 1], dtype=np.uint8)[:1])
        ds.attrs["axes"] = "x"
        ds.attrs["lbd_bool"] = np.int64(2)
    with pytest.raises(LBDError, match="lbd_bool"):
        lbd.load(_raw(tmp_path, bad_bool))


def test_load_warnings(tmp_path):
    def odd(f):
        f.create_group("axes").create_dataset("x", data=[1.0, 2.0])
        ds = f.create_group("values").create_dataset("v", data=np.array([0, 5], dtype=np.uint8))
        ds.attrs["axes"] = "x"
        ds.attrs["lbd_bool"] = np.int64(1)
        f["meta"].create_dataset("table", data=[1, 2, 3])
        g = f.create_group("plot")
        g.attrs["spec"] = json.dumps({"lbd_view": 2, "kind": "curve", "colour": "x"})
        g.attrs["style"] = json.dumps([1, 2])
    with pytest.warns(LBDWarning) as rec:
        d = lbd.load(_raw(tmp_path, odd))
    text = " | ".join(str(w.message) for w in rec)
    assert "other than 0 and 1" in text
    assert "/meta/table is a dataset" in text
    assert "setting(s) this LBD doesn't know: 'colour' (did you mean 'color'?)" in text
    assert "must be a JSON object" in text
    assert d.plot == {"lbd_view": 2, "kind": "curve"} and d.style is None


# ---- saved-view settings this LBD doesn't know (plan 20.17) ---------------------------------


def _with_unknown_spec(tmp_path, spec):
    def body(f):
        f.create_group("axes").create_dataset("x", data=[1.0, 2.0])
        f.create_group("values").create_dataset("v", data=[3.0, 4.0]).attrs["axes"] = "x"
        f.create_group("plot").attrs["spec"] = json.dumps(spec)
    return _raw(tmp_path, body)


def _saved_spec(path):
    with h5py.File(path, "r") as f:
        return json.loads(f["plot"].attrs["spec"])


def test_unknown_saved_view_settings_survive_save(tmp_path):
    """A view saved by a newer LBD (here `later_setting`, `zzz`) loses nothing when this LBD saves the file."""
    spec = {"lbd_view": 2, "kind": "curve", "values": ["v"], "later_setting": {"x": [1, 2]}, "zzz": [1, {"a": None}]}
    p = _with_unknown_spec(tmp_path, spec)
    with pytest.warns(LBDWarning, match="kept in the file but not used"):
        d = lbd.load(p)
    assert d.plot == {"lbd_view": 2, "kind": "curve", "values": ["v"]}          # what this LBD can use
    out = tmp_path / "out.lbd"
    d.save(out)
    assert _saved_spec(out) == spec
    d.plot = {**d.plot, "axes": {"title": "T"}}                            # a change of a known setting
    d.save(tmp_path / "out2.lbd")
    assert _saved_spec(tmp_path / "out2.lbd") == {**spec, "axes": {"title": "T"}}


def test_unknown_saved_view_settings_go_with_the_view(tmp_path):
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve", "zzz": 1})
    with pytest.warns(LBDWarning):
        d = lbd.load(p)
    d.plot = None                                                # the saved view removed: all of it
    d.save(tmp_path / "out.lbd")
    with h5py.File(tmp_path / "out.lbd", "r") as f:
        assert "plot" not in f


def test_set_plot_keeps_unknown_settings(tmp_path):
    """lbd.set_plot (and LBD Viewer's Save view, which uses the same code) keeps them too."""
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve", "zzz": 1})
    lbd.set_plot(p, spec={"kind": "heatmap"})
    assert _saved_spec(p) == {"lbd_view": 2, "kind": "heatmap", "zzz": 1}


# ---- older saved views (plan 28a, D3; spec §1.5) -----------------------------------------------

OLDER = {"kind": "curve", "values": ["v"], "title": "Old", "x_scale": "log", "annotations": [{"mark": "vline", "x": 1}]}
# Reading a file with an older view or style says so (checked by the tests that read it first);
# the tests' later readings of the same file hear it again
OLDER_SAID = pytest.mark.filterwarnings("ignore:.*made by an older LBD:lbd.LBDWarning")


@OLDER_SAID
def test_an_older_view_is_not_read_and_kept_unchanged(tmp_path):
    """Spec §1.5: an older view is not read (None, with a flag) and written back unchanged. Reading
    says so once, in words (as MATLAB and Julia do)."""
    p = _with_unknown_spec(tmp_path, OLDER)
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        d = lbd.load(p)
    texts = [str(w.message) for w in said]
    assert len(texts) == 1 and "its saved view was made by an older LBD (no view version" in texts[0], texts
    assert d.plot is None and d.plot_older
    d.title = "renamed"
    d.save(tmp_path / "out.lbd")
    assert _saved_spec(tmp_path / "out.lbd") == OLDER           # not read, not lost
    with lbd.open(p, mode="r+") as d2:
        d2.title = "x"
        d2.save()
    assert _saved_spec(p) == OLDER


@OLDER_SAID
def test_a_new_view_replaces_an_older_one_whole(tmp_path):
    """B2 of the review: none of an older view's keys are kept in a new one (d.plot, set_plot and
    LBD Viewer's Save view)."""
    p = _with_unknown_spec(tmp_path, OLDER)
    lbd.set_plot(p, spec={"kind": "heatmap"})
    assert _saved_spec(p) == {"lbd_view": 2, "kind": "heatmap"}
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["spec"] = json.dumps(OLDER)
    d = lbd.load(p)
    d.plot = {"kind": "curve"}
    d.save(tmp_path / "new.lbd")
    assert _saved_spec(tmp_path / "new.lbd") == {"lbd_view": 2, "kind": "curve"}


OLDER_STYLE = {"lbd_style": 3, "figure": {"width_mm": 120}}
OLDER_BASE = {"figure": {"width_mm": 85}}                      # no version: an older LBD's


def _with_older_styles(tmp_path):
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve"})
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["style"] = json.dumps(OLDER_STYLE)
        f["plot"].attrs["style_base"] = json.dumps(OLDER_BASE)
        f["plot"].attrs["style_name"] = "thesis"
    return p


def _saved_attr(p, key):
    with h5py.File(p, "r") as f:
        return json.loads(f["plot"].attrs[key]) if key in f["plot"].attrs else None


@OLDER_SAID
def test_an_older_style_is_not_read_and_kept_unchanged(tmp_path):
    """Spec §1.5: a style or style_base without lbd_style 4 is not read (None, with a flag) and
    written back unchanged by every save until it is replaced. Reading says so once each, in
    words (as MATLAB and Julia do)."""
    p = _with_older_styles(tmp_path)
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        d = lbd.load(p)
    texts = [str(w.message) for w in said]
    assert len(texts) == 2, texts
    assert "own style changes (/plot style) were made by an older LBD (style version 3" in texts[0]
    assert "complete style (/plot style_base) was made by an older LBD (no style version" in texts[1]
    assert "the preset named by the file ('thesis')" in texts[1]
    assert d.style is None and d.style_older
    assert d.style_base is None and d.style_base_older
    assert d.style_name == "thesis" and d.plot is not None and not d.plot_older
    d.title = "renamed"
    out = d.save(tmp_path / "out.lbd")
    assert _saved_attr(out, "style") == OLDER_STYLE and _saved_attr(out, "style_base") == OLDER_BASE
    with lbd.open(p, mode="r+") as d2:                          # saved in place: the same
        assert d2.style is None and d2.style_older
        d2.title = "x"
        d2.save()
    assert _saved_attr(p, "style") == OLDER_STYLE and _saved_attr(p, "style_base") == OLDER_BASE
    i = lbd.info(p)
    assert i.style is None and i.style_older and i.style_base_older


@OLDER_SAID
def test_a_new_style_replaces_an_older_one_whole(tmp_path):
    d = lbd.load(_with_older_styles(tmp_path))
    d.style = {"rcparams": {"font.size": 9}}
    d.style_base = None                                          # removing it removes the older one too
    assert not d.style_older and not d.style_base_older
    out = d.save(tmp_path / "new.lbd")
    assert _saved_attr(out, "style") == {"lbd_style": 4, "rcparams": {"font.size": 9}}
    assert _saved_attr(out, "style_base") is None
    r = lbd.load(out)
    assert r.style["lbd_style"] == 4 and not r.style_older


def test_every_python_writer_stamps_the_view_version(tmp_path):
    d = base()
    d.plot = {"kind": "curve"}
    assert d.plot == {"lbd_view": 2, "kind": "curve"}
    p = d.save(tmp_path / "s.lbd")
    assert _saved_spec(p)["lbd_view"] == 2
    lbd.set_plot(p, spec={"kind": "heatmap"})
    assert _saved_spec(p)["lbd_view"] == 2
    with pytest.raises(LBDError, match="lbd_view 1 is a view of an older LBD"):
        d.plot = {"lbd_view": 1, "kind": "curve"}
    with pytest.raises(LBDError, match="lbd_view is the view's version"):
        lbd.set_plot(p, spec={"lbd_view": "2"})


def test_a_typed_unknown_setting_is_still_an_error(tmp_path):
    d = lbd.Dataset()
    with pytest.raises(LBDError, match="unknown plot setting"):
        d.plot = {"knd": "curve"}


# The user's case (plan 29 item 7): a script set the title, the y label and lines at the top of
# the view; in view 2 they are axes.title, axes.ylabel and calls.
# 'annotations' is close to 'operations' (a view's name since plan 30, 0b2: ratio 0.67)
USERS_CASE = ("'annotations' (did you mean 'operations'?), 'title' (did you mean 'axes.title'?), "
              "'y_label' (did you mean 'axes.ylabel'?)")


def test_a_view_set_with_unknown_names_is_refused_with_did_you_mean():
    d = lbd.Dataset()
    with pytest.raises(LBDError) as e:
        d.plot = {"kind": "curve", "title": "T", "y_label": "Y", "annotations": [{"method": "axvline"}]}
    assert USERS_CASE in str(e.value)
    assert "a view's names are lbd_view, kind, values," in str(e.value) and "see Plot settings" in str(e.value)
    assert d.plot is None                                          # nothing was set
    with pytest.raises(LBDError, match=r"'colour' \(did you mean 'color'\?\)"):
        d.plot = {"colour": "z"}


def test_did_you_mean_close_names_only():
    # the closest of the view's names and its groups' names (as paths); no hint when none is close
    hint = lbd.io._view_name_hint
    assert hint("title") == "axes.title"
    assert hint("y_label") == "axes.ylabel"
    assert hint("x_label") == "axes.xlabel"
    assert hint("colour") == "color"
    assert hint("xlim") == "axes.xlim"                       # the axes before right_axes
    assert hint("clim") == "mappable.clim"
    assert hint("annotations") == "operations"               # close by the rule (0.67), since plan 30's key
    assert hint("drawing") is None
    assert hint("legend") is None
    assert hint("q" * 300) is None                           # a long name: no hint, no error


def test_the_readers_words_for_unknown_names(tmp_path):
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve", "values": ["v"], "title": "T",
                                      "y_label": "Y", "annotations": []})
    with pytest.warns(LBDWarning) as rec:
        d = lbd.load(p)
    assert [str(w.message) for w in rec] == [
        f"{p.name}: the saved view has setting(s) this LBD doesn't know: {USERS_CASE}. They are kept in the file but "
        "not used. If a program wrote them, see Plot settings for the names LBD reads; if a newer LBD wrote them, "
        "update LBD."]
    d.save(tmp_path / "out.lbd")                                   # read and written back: kept
    assert _saved_spec(tmp_path / "out.lbd") == _saved_spec(p)


def test_the_view_names_file_is_the_views_names():
    # the copy every module reads (scripts/write_view_names.py); tests/scripts checks the others
    names, paths = lbd.io._view_names()
    assert set(names) == lbd.PLOT_SPEC_KEYS and len(names) == len(lbd.PLOT_SPEC_KEYS)
    assert "axes.title" in paths and "mappable.clim" in paths


def test_version_rules(tmp_path):
    def body(f):
        f.create_group("axes")
        f.create_group("values")
    p = _raw(tmp_path, body)
    for ver, exc in (("0.9", LBDError), ("4.0", lbd.LBDVersionError), ("x", LBDError)):
        with h5py.File(p, "r+") as f:
            f.attrs["lbd_version"] = ver
        with pytest.raises(exc):
            lbd.load(p)
    with h5py.File(p, "r+") as f:
        f.attrs["lbd_version"] = "1.7"
    with pytest.warns(LBDWarning, match="newer") as rec:
        lbd.load(p)
    assert rec[0].filename == __file__      # the warning points at the caller, not at lbd


def test_invalid_utf8_warns(tmp_path):
    def body(f):
        f.create_group("axes")
        f.create_group("values")
        f["meta"].attrs["note"] = np.bytes_(b"caf\xe9")
    with pytest.warns(LBDWarning, match="UTF-8"):
        d = lbd.load(_raw(tmp_path, body))
    assert d.meta["note"].startswith("caf")


# ---- set_plot -------------------------------------------------------------------------------


def test_set_plot_arguments(tmp_path):
    p = saved(tmp_path)
    with pytest.raises(TypeError, match="at least one"):
        lbd.set_plot(p)
    with pytest.raises(LBDError, match="unknown plot setting"):
        lbd.set_plot(p, spec={"knd": "curve"})
    with pytest.raises(LBDError, match="NaN"):
        lbd.set_plot(p, spec={"axes": {"xlim": [0, float("inf")]}})
    with pytest.raises(LBDError, match="style must be a dict"):
        lbd.set_plot(p, style=[1])
    with pytest.raises(LBDError, match="empty"):
        lbd.set_plot(p, style_name=" ")
    with pytest.raises(TypeError):
        lbd.set_plot(p, style_name=3)


def test_set_plot_set_and_remove(tmp_path):
    p = saved(tmp_path)
    lbd.set_plot(p, spec={"kind": "curve"}, style={"rcparams": {"font.size": 9}}, style_name="thesis")
    d = lbd.info(p)
    assert d.plot == {"lbd_view": 2, "kind": "curve"} and d.style_name == "thesis" and d.style["rcparams"]["font.size"] == 9
    lbd.set_plot(p, style_name=None)
    assert lbd.info(p).style_name is None and lbd.info(p).plot == {"lbd_view": 2, "kind": "curve"}
    lbd.set_plot(p, spec=None, style=None)
    with h5py.File(p) as f:
        assert "plot" not in f


def test_set_plot_on_other_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        lbd.set_plot(tmp_path / "nope.lbd", spec=None)
    (tmp_path / "x.lbd").write_text("no")
    with pytest.raises(LBDError):
        lbd.set_plot(tmp_path / "x.lbd", spec=None)
    p = tmp_path / "plain.lbd"
    with h5py.File(p, "w") as f:
        f.attrs["something"] = 1
    with pytest.raises(LBDError, match="not an LBD file"):
        lbd.set_plot(p, spec=None)


def test_set_plot_extension_warning(tmp_path):
    d = base()
    with pytest.warns(LBDWarning):
        p = d.save(tmp_path / "a.h5")
    with pytest.warns(LBDWarning, match=".lbd extension"):
        lbd.set_plot(p, spec={"kind": "auto"})


def test_errors_are_value_errors():
    assert issubclass(LBDError, ValueError) and issubclass(lbd.LBDVersionError, LBDError)
    assert issubclass(LBDWarning, UserWarning)
    assert lbd.PLOT_SPEC_KEYS >= {"kind", "values", "index"}


def test_unknown_settings_survive_saving_in_place(tmp_path):
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve", "zzz": 1})
    with pytest.warns(LBDWarning):
        d = lbd.open(p, mode="r+")
    with d:
        d.title = "renamed"
        d.save()
    assert _saved_spec(p) == {"lbd_view": 2, "kind": "curve", "zzz": 1}


def test_unknown_plot_attributes_survive_save(tmp_path):
    p = _with_unknown_spec(tmp_path, {"lbd_view": 2, "kind": "curve"})
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["zzz_attr"] = "kept"
    d = lbd.load(p)
    d.save(tmp_path / "out.lbd")
    with h5py.File(tmp_path / "out.lbd", "r") as f:
        assert f["plot"].attrs["zzz_attr"] == "kept"
    with lbd.open(p, mode="r+") as d2:
        d2.title = "x"
        d2.save()
    with h5py.File(p, "r") as f:
        assert f["plot"].attrs["zzz_attr"] == "kept"
