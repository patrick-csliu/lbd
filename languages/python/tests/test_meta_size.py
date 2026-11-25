"""A metadata entry holds at most 64 KB (spec §1.4, F-1000): refused when it is set, in one plain
message; an entry that large read from a file (written by an older writer) is saved back as it
is, never dropped; what a save leaves out is kept whole in /extra/not_saved."""

import h5py
import numpy as np
import pytest

import lbd
from lbd import LBDError, LBDWarning

BIG = "metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value"


def base():
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(4.0), unit="s")
    d.add_value("y", np.arange(4.0), axes="x")
    return d


def old_file(path, big=None):
    """A file as an older writer made it: a 100 000-number metadata array (stored densely, as
    HDF5.jl does)."""
    d = base()
    d.meta["T_mK"] = 12
    d.save(path)
    big = np.arange(100000.0) if big is None else big
    with h5py.File(path, "r+") as f:
        attrs = dict(f["meta"].attrs)
        del f["meta"]
        g = f.create_group("meta", track_order=True)      # an object header that holds large attributes
        for k, v in attrs.items():
            g.attrs[k] = v
        g.attrs["big_array"] = big
    return big


def test_a_large_metadata_entry_is_refused_when_set():
    d = base()
    with pytest.raises(LBDError) as e:
        d.meta["big_array"] = np.arange(100000.0)
    assert str(e.value) == BIG
    assert "big_array" not in d.meta
    with pytest.raises(LBDError, match=r"^metadata 'vna/trace' is 80 KB; metadata holds at most 64 KB"):
        d.meta["vna"] = {"trace": np.zeros(10000)}
    with pytest.raises(LBDError, match=r"^metadata 'big_array' is 800 KB"):
        d.meta = {"big_array": list(range(100000))}
    with pytest.raises(LBDError, match=r"^metadata 'names' is .* KB; metadata holds at most 64 KB"):
        d.meta["names"] = ["x"] * 5000                     # each text of a list takes room too


def test_an_entry_under_the_limit_is_saved_and_read(tmp_path):
    d = base()
    d.meta["a"] = np.arange(7000.0)                        # 56 KB
    d.save(tmp_path / "a.lbd")
    np.testing.assert_array_equal(lbd.load(tmp_path / "a.lbd").meta["a"], np.arange(7000.0))


def test_the_writer_refuses_it_when_set_before_anything_is_written(tmp_path):
    w = lbd.Writer(tmp_path / "w.lbd")
    with pytest.raises(LBDError) as e:
        w.meta["big_array"] = np.arange(100000.0)
    assert str(e.value) == BIG
    with pytest.raises(LBDError, match="^metadata 'big_array' is 800 KB"):
        w.meta = {"big_array": np.arange(100000.0)}
    assert list(tmp_path.iterdir()) == []


def test_an_old_file_with_a_large_entry_is_saved_back_with_it(tmp_path):
    p = tmp_path / "old.lbd"
    big = old_file(p)
    d = lbd.load(p)
    np.testing.assert_array_equal(d.meta["big_array"], big)
    d.title = "edited"
    d.meta["note"] = "changed"
    report = d.save(p)                                     # no warning: nothing left out
    assert report.left_out == []
    e = lbd.load(p)
    assert e.title == "edited" and e.meta["note"] == "changed" and e.meta["T_mK"] == 12
    np.testing.assert_array_equal(e.meta["big_array"], big)
    with h5py.File(p, "r") as f:
        assert "extra" not in f and f["meta"].attrs["big_array"].dtype == np.float64
    d.save(tmp_path / "copy.lbd")                          # also to another file
    np.testing.assert_array_equal(lbd.load(tmp_path / "copy.lbd").meta["big_array"], big)
    d.meta = {**d.meta, "more": 1}                         # the metadata given again, with the entry read
    d.save(p)
    np.testing.assert_array_equal(lbd.load(p).meta["big_array"], big)


def test_an_old_large_entry_is_kept_in_a_nested_group_and_by_a_save_in_place(tmp_path):
    p = tmp_path / "old.lbd"
    big = old_file(p, np.arange(20000, dtype=np.int32))
    with lbd.open(p, mode="r+") as d:
        d.description = "in place"
        d.save()
    e = lbd.load(p)
    assert e.description == "in place" and e.meta["big_array"].dtype == np.int32
    np.testing.assert_array_equal(e.meta["big_array"], big)
    e.meta["vna"] = {"ifbw": 10}
    e.save(p)
    np.testing.assert_array_equal(lbd.load(p).meta["big_array"], big)


def test_an_old_large_entry_replaced_by_another_large_one_is_refused(tmp_path):
    p = tmp_path / "old.lbd"
    old_file(p)
    d = lbd.load(p)
    with pytest.raises(LBDError, match="^metadata 'big_array' is 800 KB"):
        d.meta["big_array"] = np.arange(100000.0) + 1
    d.meta["big_array"] = 5.0                              # a small one replaces it
    d.save(p)
    assert lbd.load(p).meta["big_array"] == 5.0


def test_what_a_save_leaves_out_is_kept_whole_in_not_saved(tmp_path):
    d = base()
    d.meta["vec"] = [0.5]
    d.meta["vec"].extend([0.25] * 9999)                    # grown by hand after the check
    with pytest.warns(LBDWarning, match=r"saved without meta/vec: metadata 'vec' is 80 KB; .*/extra/not_saved"):
        report = d.save(tmp_path / "a.lbd")
    assert [i.where for i in report.left_out] == ["meta/vec"]
    with h5py.File(report, "r") as f:
        kept = f["extra/not_saved"].attrs["meta.vec"]
    assert kept.count("0.25") == 9999                      # every number, not a shortened text


def test_a_rescue_keeps_a_large_numpy_entry_whole(tmp_path):
    p = tmp_path / "old.lbd"
    big = old_file(p)
    d = lbd.load(p)
    d.values["y"].data = np.ones(5)                        # no longer fits its axis
    with pytest.raises(LBDError, match="lbd.recover"):
        d.save(tmp_path / "b.lbd")
    r = lbd.recover(tmp_path / "b.lbd.rescue")
    np.testing.assert_array_equal(r["meta"]["big_array"], big)
