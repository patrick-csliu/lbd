"""A load → save keeps what the file had (plan 23: F-101, F-102, F-104, F-116; rule 4): every
/plot attribute, /extra and other parts this LBD doesn't know, attributes it doesn't know, and
each metadata entry's type. Through `save` (same file, another file) and `lbd.open(r+)` + `save()`."""

import json
import sys
from pathlib import Path

import h5py
import numpy as np
import pytest

import lbd
from lbd import LBDWarning

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
from old_form import to_old_form  # noqa: E402

STYLE_BASE = {"lbd_style": 4, "rcparams": {"savefig.dpi": 300}, "lines": {"linewidth": 1.25}}


def a_file(path, **plot):
    d = lbd.Dataset("kept")
    d.add_axis("x", np.arange(4.0), unit="s")
    d.add_group("G")
    d.add_axis("A", group="G")
    d.add_axis("B", group="G")
    d.add_value("y", np.arange(4.0) ** 2, axes="x", unit="V")
    d.add_value("f", axes=["A", "B"])
    i = d.write(A=1.0)
    d.write(parent=i, B=[10.0, 20.0], f=[1.0, 2.0])
    d.meta["T"] = 12
    for k, v in plot.items():
        setattr(d, k, v)
    d.save(path)
    return path


def ways(tmp_path):
    """The three saves: in place, to another file, lbd.open(r+) + save()."""
    def same(p):
        d = lbd.load(p)
        d.meta["changed"] = 1
        d.save(p)
        return p

    def other(p):
        d = lbd.load(p)
        d.meta["changed"] = 1
        return d.save(p.with_name("other.lbd"))

    def rplus(p):
        with lbd.open(p, mode="r+") as o:
            o.meta["changed"] = 1
            o.save()
        return p

    return {"same": same, "other": other, "rplus": rplus}


@pytest.mark.parametrize("way", ["same", "other", "rplus"])
def test_every_plot_attribute_survives_a_save(tmp_path, way):
    """F-101: style_base too (lbd.open(r+) + save() dropped it), and one only style_base had."""
    p = a_file(tmp_path / "a.lbd", plot={"kind": "curve", "values": ["y"]}, style={"lines": {"linewidth": 2}},
               style_name="paper", style_base=STYLE_BASE)
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["zzz_attr"] = "from a newer LBD"
    with h5py.File(p) as f:
        before = {k: f["plot"].attrs[k] for k in f["plot"].attrs if k != "matplotlib"}
    got = ways(tmp_path)[way](p)
    with h5py.File(got) as f:
        after = {k: f["plot"].attrs[k] for k in f["plot"].attrs if k != "matplotlib"}
    assert set(after) == set(before)
    for k in before:
        if k in ("spec", "style", "style_base"):
            assert json.loads(after[k]) == json.loads(before[k]), k
        else:
            assert after[k] == before[k], k
    assert lbd.load(got).style_base == STYLE_BASE


def test_style_base_alone_survives_open_rplus(tmp_path):
    p = a_file(tmp_path / "a.lbd", style_base=STYLE_BASE)
    with lbd.open(p, mode="r+") as o:
        o.title = "new"
        o.save()
    assert lbd.load(p).style_base == STYLE_BASE


def add_unknown_parts(p):
    """What another tool or a newer LBD may put in a file: /extra, a group of its own, attributes
    on the root, an axis, a group, a value, and a dataset in /meta."""
    with h5py.File(p, "r+") as f:
        extra = f.create_group("extra")
        extra.create_dataset("raw", data=np.arange(6, dtype=np.int16).reshape(2, 3))
        extra["raw"].attrs["note"] = "the instrument's raw counts"
        extra.create_group("deep").attrs["n"] = np.uint8(7)
        f.create_group("tool_x").attrs["version"] = "4.2"
        f.attrs["zz_root"] = np.float32(1.5)
        f.attrs.create("zz_fixed", np.bytes_(b"fixed"), dtype="S5")
        f["axes/x"].attrs["calibration"] = np.array([1.0, 2.0])
        f["axes/G"].attrs["zz_group"] = "g"
        f["axes/G/B"].attrs["zz_level"] = np.int32(3)
        f["values/y"].attrs["zz_value"] = "v"
        f["meta"].create_dataset("arr", data=np.arange(3))


def unknown_parts(p):
    def attrs(obj, skip):
        return {k: (np.asarray(obj.attrs[k]).tolist(), obj.attrs.get_id(k).dtype.str) for k in obj.attrs if k not in skip}

    with h5py.File(p) as f:
        return {
            "extra/raw": (f["extra/raw"][()].tolist(), f["extra/raw"].dtype.str, f["extra/raw"].attrs["note"]),
            "extra/deep": f["extra/deep"].attrs["n"],
            "tool_x": f["tool_x"].attrs["version"],
            "root": attrs(f, {"lbd_format", "lbd_version", "title", "description", "created", "writer", "id",
                              "parent_id"}),
            "axis": attrs(f["axes/x"], {"unit", "label"}),
            "group": attrs(f["axes/G"], {"order"}),
            "level": attrs(f["axes/G/B"], {"unit", "label"}),
            "value": attrs(f["values/y"], {"unit", "label", "axes"}),
            "meta/arr": f["meta/arr"][()].tolist(),
        }


@pytest.mark.parametrize("way", ["same", "other", "rplus"])
def test_extra_unknown_groups_and_attributes_survive_a_save(tmp_path, way):
    """F-102: nothing an LBD reader ignores is lost by saving the file again."""
    p = a_file(tmp_path / "a.lbd")
    add_unknown_parts(p)
    before = unknown_parts(p)
    with pytest.warns(LBDWarning, match="/meta/arr is a dataset"):
        got = ways(tmp_path)[way](p)
    assert unknown_parts(got) == before
    with pytest.warns(LBDWarning, match="/meta/arr is a dataset"):
        d = lbd.load(got)
    assert d.meta["changed"] == 1 and d.values["y"].data.tolist() == [0.0, 1.0, 4.0, 9.0]


def test_a_save_after_the_source_changed_says_what_it_left_out(tmp_path):
    p = a_file(tmp_path / "a.lbd")
    add_unknown_parts(p)
    with pytest.warns(LBDWarning, match="/meta/arr"):
        d = lbd.load(p)
    p.unlink()
    with pytest.warns(LBDWarning, match=r"saved without /extra, /tool_x and /meta/arr.*a\.lbd.*is gone"):
        d.save(tmp_path / "b.lbd")
    with h5py.File(tmp_path / "b.lbd") as f:
        assert "extra" not in f and f.attrs["zz_root"] == np.float32(1.5)       # the attributes were read


def test_extra_not_saved_is_added_to_a_kept_extra(tmp_path):
    p = a_file(tmp_path / "a.lbd")
    add_unknown_parts(p)
    with pytest.warns(LBDWarning):
        d = lbd.load(p)
    dict.__setitem__(d.meta, "bad", None)                 # changed by hand past its check
    with pytest.warns(LBDWarning, match="saved without meta/bad"):
        d.save(p)
    with h5py.File(p) as f:
        assert "raw" in f["extra"] and "meta.bad" in f["extra/not_saved"].attrs


TYPED = {"i8": np.int8(-3), "i16": np.int16(300), "i32": np.int32(-70000), "u8": np.uint8(200),
         "u32": np.uint32(4_000_000_000), "u64": np.uint64(2 ** 64 - 1), "f32": np.float32(0.1),
         "c64": np.complex64(1 - 2j), "i64": np.int64(5), "f64": np.float64(0.25),
         "a_i16": np.array([1, 2, 3], dtype=np.int16), "a_f32": np.array([[0.5, 1.5]], dtype=np.float32)}


@pytest.mark.parametrize("way", ["same", "other", "rplus"])
def test_metadata_keep_their_type_through_a_save(tmp_path, way):
    """F-104: a uint64 serial number or a float32 setting stays what it was (Python read every
    integer as int64 and every float as float64, and refused a uint64 above int64's range)."""
    p = a_file(tmp_path / "a.lbd")
    with h5py.File(p, "r+") as f:
        f["meta"].create_group("sub")
        for k, v in TYPED.items():
            f["meta"].attrs[k] = v
            f["meta/sub"].attrs[k] = v
    got = ways(tmp_path)[way](p)
    with h5py.File(got) as f:
        for where in ("meta", "meta/sub"):
            for k, v in TYPED.items():
                stored = f[where].attrs[k]
                assert np.asarray(stored).dtype == np.asarray(v).dtype, (where, k)
                assert np.array_equal(stored, v), (where, k)


def test_metadata_read_as_python_numbers_when_stored_as_int64_and_float64(tmp_path):
    p = a_file(tmp_path / "a.lbd")
    d = lbd.load(p)
    assert type(d.meta["T"]) is int
    with h5py.File(p, "r+") as f:
        f["meta"].attrs["small"] = np.int16(3)
    assert lbd.load(p).meta["small"] == 3 and lbd.load(p).meta["small"].dtype == np.int16


def test_a_save_that_raises_the_major_version_warns(tmp_path):
    """F-116: an old file whose data point has a shape becomes 3.0, which older LBD can't open."""
    d = lbd.Dataset("old")
    d.add_axis("amp", np.arange(3.0))
    d.add_value("bloch", np.zeros((3, 3)), axes="amp", shape=[3])
    p = tmp_path / "old.lbd"
    d.save(p)
    to_old_form(p, "2.1")
    d = lbd.load(p)
    assert d.lbd_version == "2.1"
    d.meta["x"] = 1
    with pytest.warns(LBDWarning, match=r"old\.lbd is saved as LBD format 3\.0 \(it was 2\.1\).*older LBD"):
        d.save(p)
    d.save(p)                                             # 3.0 already: no warning (pytest: an error)


def test_a_save_that_adds_labels_doesnt_warn(tmp_path):
    p = a_file(tmp_path / "a.lbd")
    d = lbd.load(p)
    d.add_tags("t")
    d.save(p)
    assert lbd.load(p).lbd_version == "2.1"
