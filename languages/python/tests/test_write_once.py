"""Plan 31: a finished file's measured data is write-once. A save onto an existing file, or a
write into a file opened "r+", changes measured data only with `overwrite=True`, and then the
file notes it in `edited`. Filling points never measured, adding values or points, and changing
anything that isn't data stay free.

The numbers in the test names follow plan 31's table (rows 6–19)."""

import json
import sys
import time
from pathlib import Path

import h5py
import numpy as np
import pytest

import lbd
from lbd import _protect

README = Path(__file__).resolve().parents[3] / "tests" / "crosslang" / "README.md"


def sweep(title="ours", y=None, unit="V"):
    d = lbd.Dataset(title)
    d.add_axis("x", np.arange(4.0), unit="s")
    d.add_value("y", np.arange(4.0) ** 2 if y is None else y, axes="x", unit=unit)
    return d


def refused(*changed, name="s.lbd"):
    """The refusal's words, as a regular expression."""
    import re

    return re.escape(_protect.refusal(name, list(changed)))


def saved(tmp_path, d=None, name="s.lbd"):
    p = (d or sweep()).save(tmp_path / name)
    return p, p.read_bytes()


def leftovers(tmp_path):
    return [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


# ---- row 6, 7: a new name; only what isn't data differs ----------------------------------------


def test_6_a_new_name_is_written_without_a_note(tmp_path):
    p = sweep().save(tmp_path / "s.lbd")
    assert lbd.load(p).edited == []
    with h5py.File(p, "r") as f:
        assert "edited" not in f.attrs


def test_7_title_description_metadata_names_view_and_labels_change_freely(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.title, d.description = "new title", "new description"
    d.meta["T"] = 4.2
    d.axes["x"].label = "Time"
    d.values["y"].label = "Signal"
    d.labels.tags.add("checked")
    d.plot = {"kind": "curve", "values": ["y"], "x": "x"}
    assert d.save(p) == p
    r = lbd.load(p)
    assert r.title == "new title" and r.meta["T"] == 4.2 and r.edited == [] and "checked" in r.labels.tags
    assert lbd.load(p).values["y"].label == "Signal"


# ---- row 8: other data refused; overwrite=True replaces and notes it ---------------------------


def test_8_changed_data_is_refused_and_the_file_stays_byte_identical(tmp_path):
    p, before = saved(tmp_path)
    d = lbd.load(p)
    d.values["y"].data[1] = 99.0
    with pytest.raises(lbd.LBDError, match=refused("values/y")):
        d.save(p)
    assert p.read_bytes() == before and leftovers(tmp_path) == []
    assert d.path == p and d.edited == []                          # the dataset as it was too


def test_8_the_refusal_names_what_changed(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.axes["x"].data = np.arange(4.0) + 1
    d.values["y"].data[0] = 7.0
    with pytest.raises(lbd.LBDError) as e:
        d.save(p)
    assert str(e.value) == (
        's.lbd already holds measured data, and this save would change it (axes/x; values/y). Save to a new name, '
        'e.g. d.save("s fixed.lbd"), or if you mean to replace the measured data: d.save("s.lbd", overwrite=True)')


def test_8_the_refusal_names_at_most_five(tmp_path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(3.0))
    for k in range(7):
        d.add_value(f"v{k}", np.zeros(3), axes="x")
    p = d.save(tmp_path / "s.lbd")
    for k in range(7):
        d.values[f"v{k}"].data = np.ones(3)
    with pytest.raises(lbd.LBDError, match=r"\(values/v0; values/v1; values/v2; values/v3; values/v4; …\)"):
        d.save(p)


def test_8_overwrite_replaces_and_notes_the_edit(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.values["y"].data[1] = 99.0
    assert d.save(p, overwrite=True) == p
    r = lbd.load(p)
    assert r.values["y"].data[1] == 99.0
    (e,) = r.edited
    assert e["changed"] == ["values/y"] and e["by"] == f"python lbd {lbd.version()['package']}" == r.writer
    assert e["when"][:4].isdigit() and ("+" in e["when"][19:] or "-" in e["when"][19:])    # with its offset
    assert d.edited == r.edited                                    # the dataset follows its file
    with h5py.File(p, "r") as f:
        assert json.loads(f.attrs["edited"]) == r.edited


def test_8_overwrite_without_a_difference_notes_nothing(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.title = "only the title"
    d.save(p, overwrite=True)
    assert lbd.load(p).edited == []


def test_8_another_file_under_the_name(tmp_path):
    p, before = saved(tmp_path, sweep("theirs", y=np.full(4, 5.0)))
    with pytest.raises(lbd.LBDError, match=refused("values/y")):
        sweep("mine").save(p)
    assert p.read_bytes() == before
    sweep("mine").save(p, overwrite=True)
    assert lbd.load(p).title == "mine" and lbd.load(p).edited[0]["changed"] == ["values/y"]


def test_overwrite_must_be_true_or_false(tmp_path):
    with pytest.raises(TypeError, match="overwrite must be True or False"):
        sweep().save(tmp_path / "s.lbd", overwrite="yes")


# ---- what counts as a change -------------------------------------------------------------------


@pytest.mark.parametrize("change, what", [
    ("drop_value", "values/y"),
    ("drop_points", "axes/x; values/y"),
    ("axis_coords", "axes/x"),
    ("axis_unit", "axes/x"),
    ("value_unit", "values/y"),
    ("dtype", "values/y"),
    ("nan_over_measured", "values/y"),
])
def test_what_changes_measured_data(tmp_path, change, what):
    p, before = saved(tmp_path)
    d = lbd.load(p)
    if change == "drop_value":
        del d.values["y"]
        d.add_value("z", np.zeros(4), axes="x")
    elif change == "drop_points":
        d = sweep()
        d.axes["x"].data = np.arange(3.0)
        d.values["y"].data = np.arange(3.0)
    elif change == "axis_coords":
        d.axes["x"].data = np.array([0.0, 1.0, 2.0, 3.5])
    elif change == "axis_unit":
        d.axes["x"].unit = "ms"
    elif change == "value_unit":
        d.values["y"].unit = "mV"
    elif change == "dtype":
        d.values["y"].data = d.values["y"].data.astype(np.float32)
    elif change == "nan_over_measured":
        d.values["y"].data[2] = np.nan                            # measured → not measured
    with pytest.raises(lbd.LBDError, match=refused(*what.split("; "))):
        d.save(p)
    assert p.read_bytes() == before


def test_a_removed_axis(tmp_path):
    d = sweep()
    d.add_axis("t", np.arange(2.0))
    d.add_value("w", np.zeros(2), axes="t")
    p, before = saved(tmp_path, d)
    d = lbd.load(p)
    del d.values["w"], d.axes["t"]
    with pytest.raises(lbd.LBDError, match=refused("axes/t", "values/w")):
        d.save(p)
    assert p.read_bytes() == before


def test_a_transposed_square_value_is_a_change(tmp_path):
    d = lbd.Dataset()
    d.add_axis("a", np.arange(3.0))
    d.add_axis("b", np.arange(3.0))
    m = np.arange(9.0).reshape(3, 3)
    d.add_value("m", m, axes=["a", "b"])
    p, before = saved(tmp_path, d)
    t = lbd.Dataset()
    t.add_axis("a", np.arange(3.0))
    t.add_axis("b", np.arange(3.0))
    t.add_value("m", m.T, axes=["b", "a"])                         # the same numbers, the other order
    with pytest.raises(lbd.LBDError, match=refused("values/m")):
        t.save(p)
    assert p.read_bytes() == before


def test_elements_categories_and_point_elements_are_protected(tmp_path):
    d = lbd.Dataset()
    d.add_axis("state", elements=["ground", "excited"])
    d.add_value("n", [0, 1], axes="state", categories=["low", "high"])
    d.add_value("b", np.zeros((2, 3)), axes="state", shape=(3,), elements=["x", "y", "z"])
    p, before = saved(tmp_path, d)
    for change, what in [("axis", "axes/state"), ("categories", "values/n"), ("point", "values/b")]:
        r = lbd.load(p)
        if change == "axis":
            r.axes["state"].elements = ["g", "e"]
        elif change == "categories":
            r.values["n"].categories = ["lo", "hi"]
        else:
            r.values["b"].elements = [["X", "Y", "Z"]]
        with pytest.raises(lbd.LBDError, match=refused(what)):
            r.save(p)
        assert p.read_bytes() == before


def test_a_groups_order_and_parents_are_protected(tmp_path):
    def grouped(parents=(0, 0, 1)):
        d = lbd.Dataset()
        d.add_group("AB")
        d.add_axis("A", group="AB")
        d.add_axis("B", group="AB")
        d.add_value("f", axes=["A", "B"])
        d.write(A=1, B=1, f=1.0)
        d.write(A=1, B=2, f=2.0)
        d.write(A=2, B=1, f=3.0)
        return d

    p, before = saved(tmp_path, grouped())
    d = lbd.load(p)
    d.axes["B"].parent = np.array([0, 1, 1])
    with pytest.raises(lbd.LBDError, match=refused("axes/AB")):
        d.save(p)
    assert p.read_bytes() == before
    d = grouped()                                                  # more points: growth
    d.write(A=2, B=5, f=4.0)
    d.write(A=3, B=1, f=5.0)
    d.save(p)
    assert lbd.load(p).values["f"].data.tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]


# ---- NaN, complex, masks -----------------------------------------------------------------------


def test_nan_equals_nan_and_filling_nan_is_free(tmp_path):
    p, _ = saved(tmp_path, sweep(y=np.array([1.0, np.nan, np.nan, 4.0])))
    d = lbd.load(p)
    d.title = "again"
    d.save(p)                                                      # NaN = NaN: nothing changed
    d.values["y"].data[1] = 2.0                                    # never measured: a fill
    d.save(p)
    assert lbd.load(p).values["y"].data[1] == 2.0 and lbd.load(p).edited == []


def test_complex_nan_part_by_part(tmp_path):
    y = np.array([1 + 1j, complex(np.nan, 2.0), complex(np.nan, np.nan), 4j])
    p, before = saved(tmp_path, sweep(y=y))
    d = lbd.load(p)
    d.title = "again"
    d.save(p)                                                      # partly NaN equals itself
    d.values["y"].data[2] = 3 + 3j                                 # both parts NaN: never measured
    d.values["y"].data[1] = complex(np.nan, 5.0)                   # a NaN part: never measured either
    d.save(p)                                                      # (numpy's and MATLAB's isnan; MATLAB
    before = p.read_bytes()                                        #  writes a missing point as NaN+0i)
    d.values["y"].data[0] = 1 + 2j                                 # measured
    with pytest.raises(lbd.LBDError, match=refused("values/y")):
        d.save(p)
    assert p.read_bytes() == before


def test_masks_all_measured_equals_no_mask_and_1_to_0_is_a_change(tmp_path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(4.0))
    d.add_value("n", np.array([1, 2, 3, 4]), axes="x")
    p, _ = saved(tmp_path, d)
    with h5py.File(p, "a") as f:                                    # another writer stored an all-ones mask
        f.create_group("measured").create_dataset("n", data=np.ones(4, np.uint8))
    before = p.read_bytes()
    r = lbd.load(p)
    r.title = "again"
    r.save(p)                                                      # all measured = no mask
    r = lbd.load(p)
    r.values["n"].measured = np.array([True, True, False, True])  # a measured point made unmeasured
    with pytest.raises(lbd.LBDError, match=refused("values/n")):
        r.save(p)


def test_a_masked_point_is_filled_freely(tmp_path):
    d = lbd.Dataset()
    d.add_axis("t", unit="s", grows=True)
    d.add_axis("x", np.arange(3.0))
    d.add_value("n", axes=["t", "x"], dtype="int64")
    d.write(t=0.0, x=0, n=5)                                       # x=1, 2 never measured (mask 0)
    p = d.save(tmp_path / "s.lbd")
    r = lbd.load(p)
    r.values["n"].data[0, 1] = 7
    r.values["n"].measured[0, 1] = True
    r.save(p)
    assert lbd.load(p).values["n"].measured.tolist() == [[True, True, False]] and lbd.load(p).edited == []
    r = lbd.load(p)
    r.values["n"].data[0, 0] = 6                                   # measured: a change
    with pytest.raises(lbd.LBDError, match=refused("values/n")):
        r.save(p)


# ---- adding is allowed -------------------------------------------------------------------------


def test_a_new_value_and_more_points_on_a_growing_axis(tmp_path):
    d = lbd.Dataset()
    d.add_axis("t", unit="s", grows=True)
    d.add_value("T", axes="t")
    d.write(t=[0.0, 1.0], T=[4.0, 4.1])
    p = d.save(tmp_path / "s.lbd")
    d.write(t=2.0, T=4.2)                                          # more points
    d.save(p)
    d.add_value("P", np.ones(3), axes="t")                         # a new value
    d.save(p)
    r = lbd.load(p)
    assert r.values["T"].data.tolist() == [4.0, 4.1, 4.2] and "P" in r.values and r.edited == []


def test_an_old_form_file_resaved_with_only_its_title_changed(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from test_elements import to_old_form

    d = lbd.Dataset()
    d.add_axis("amp", np.arange(4.0))
    d.add_value("bloch", np.arange(12.0).reshape(4, 3), axes="amp", shape=(3,), elements=["x", "y", "z"])
    p = d.save(tmp_path / "s.lbd")
    to_old_form(p, "2.1")
    r = lbd.load(p)
    r.title = "only the title"
    with pytest.warns(lbd.LBDWarning, match="saved as LBD format 3.0"):
        r.save(p)
    assert lbd.load(p).title == "only the title" and lbd.load(p).edited == []


# ---- an existing file that can't be read -------------------------------------------------------


def test_a_file_that_isnt_lbd(tmp_path):
    p = tmp_path / "s.lbd"
    p.write_bytes(b"not an hdf5 file")
    with pytest.raises(lbd.LBDError, match=r"s\.lbd exists and can't be read as an LBD file; overwrite=True replaces it"):
        sweep().save(p)
    assert p.read_bytes() == b"not an hdf5 file" and leftovers(tmp_path) == []
    sweep().save(p, overwrite=True)
    assert lbd.load(p).edited == []
    with h5py.File(tmp_path / "other.lbd", "w") as f:              # HDF5, but not LBD
        f.attrs["x"] = 1
    with pytest.raises(lbd.LBDError, match="can't be read as an LBD file"):
        sweep().save(tmp_path / "other.lbd")


def writer_made(path):
    w = lbd.Writer(path, title="made by a Writer")
    w.add_axis("x", np.arange(4.0), unit="s")
    w.add_value("y", axes="x", unit="V")
    for k in range(4):
        w.write(x=k, y=float(k) ** 2)
    return w.close()


def test_a_file_hdf5_marks_as_open_for_writing(tmp_path):
    sys.path.insert(0, str(README.parent))
    import broken

    p = writer_made(tmp_path / "s.lbd")
    broken.set_superblock_flags(p, 0x01)
    before = p.read_bytes()
    with pytest.raises(lbd.LBDFileError, match=r"HDF5 marks it as open for writing .* lbd\.recover\(.*\) repairs it.*"
                       r'overwrite=True'):
        sweep().save(p)
    assert p.read_bytes() == before
    sweep().save(p, overwrite=True)
    assert lbd.load(p).title == "ours"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to share an open file")
def test_a_file_another_program_holds(tmp_path):
    import ctypes
    from ctypes import wintypes

    p, before = saved(tmp_path)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    h = k32.CreateFileW(str(p), 0x80000000, 0, None, 3, 0x80, None)      # GENERIC_READ, shared with none
    assert h != wintypes.HANDLE(-1).value
    try:
        with pytest.raises(lbd.LBDFileError, match=r"couldn't write s\.lbd: it is open in .*; close it there"):
            sweep().save(p)
    finally:
        k32.CloseHandle(h)
    assert p.read_bytes() == before and leftovers(tmp_path) == []


# ---- the `edited` note -------------------------------------------------------------------------


def test_edited_is_kept_by_later_saves_and_copied_to_a_new_name(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.values["y"].data[0] = -1.0
    d.save(p, overwrite=True)
    first = lbd.load(p).edited
    r = lbd.load(p)
    r.title = "later"
    r.save(p)
    assert lbd.load(p).edited == first
    c = r.save(tmp_path / "copy.lbd")
    assert lbd.load(c).edited == first
    r.values["y"].data[0] = -2.0
    r.save(p, overwrite=True)
    assert [e["changed"] for e in lbd.load(p).edited] == [["values/y"], ["values/y"]]
    assert r.edited == lbd.load(p).edited
    with pytest.raises(AttributeError):
        r.edited = []                                              # read-only
    r.edited.append({"more": 1})                                   # a copy
    assert len(r.edited) == 2


def test_edited_is_capped(tmp_path):
    entries = [{"when": f"2026-01-01T00:00:{k:02d}+00:00", "by": "x", "changed": [f"values/v{k}"]} for k in range(50)]
    assert _protect.capped(entries) == entries
    more = _protect.capped(entries + [{"when": "late", "by": "x", "changed": ["values/z"]}])
    assert len(more) == 51 and more[10] == {"more": 1} and more[:10] == entries[:10] and more[-1]["when"] == "late"
    again = _protect.capped(more + [{"when": "later", "by": "x", "changed": ["values/z"]}])
    assert again[10] == {"more": 2} and len(again) == 51 and again[-1]["when"] == "later"
    p, _ = saved(tmp_path)
    with h5py.File(p, "a") as f:
        f.attrs["edited"] = json.dumps(entries)
    d = lbd.load(p)
    d.values["y"].data[0] = 5.0
    d.save(p, overwrite=True)
    got = lbd.load(p).edited
    assert len(got) == 51 and got[10] == {"more": 1} and got[-1]["changed"] == ["values/y"]


def test_an_edited_note_that_isnt_json_is_kept(tmp_path):
    p, _ = saved(tmp_path)
    with h5py.File(p, "a") as f:
        f.attrs["edited"] = "not json"
    with pytest.warns(lbd.LBDWarning, match="'edited' note isn't a JSON list"):
        d = lbd.load(p)
    assert d.edited == []
    d.title = "again"
    d.save(p)
    with h5py.File(p, "r") as f:
        assert f.attrs["edited"] == "not json"


def test_recovered_by_is_read(tmp_path):
    w = lbd.Writer(tmp_path / "s.lbd")
    w.add_axis("x", np.arange(3.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w._abandon()
    p = lbd.recover(w.writing_path)
    r = lbd.info(p)
    assert r.recovered_by == f"python lbd {lbd.version()['package']}" and r.writer == f"python lbd {lbd.version()['package']}"
    assert sweep().recovered_by is None
    r = lbd.load(p)
    r.title = "again"
    r.save(p)
    assert lbd.info(p).recovered_by == r.recovered_by                # kept by a later save


# ---- rows 9–19 -----------------------------------------------------------------------------------


def test_9_a_file_changed_since_load_is_kept_beside(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    lbd.set_labels(p, tags=["theirs"])
    d.values["y"].data[0] = 5.0                                    # no refusal: it goes to a new name
    with pytest.warns(lbd.LBDWarning, match="changed since it was loaded"):
        assert d.save(p) == tmp_path / "s (2).lbd"


def test_10_11_opened_r_plus_save_in_place_and_to_another_file(tmp_path):
    p, _ = saved(tmp_path)
    other, before = saved(tmp_path, sweep("other", y=np.zeros(4)), "other.lbd")
    with lbd.open(p, mode="r+") as d:
        d.title = "in place"
        d.save()                                                   # row 10
        with pytest.raises(lbd.LBDError, match=refused("values/y", name="other.lbd")):
            d.save(other)                                          # row 11 → row 8
        assert other.read_bytes() == before
        d.save(tmp_path / "new.lbd")                               # row 11 → row 6
        d.save(other, overwrite=True)
    assert lbd.load(other).edited[0]["changed"] == ["values/y"] and lbd.load(p).edited == []


def test_12_r_plus_fills_points_never_measured(tmp_path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(3.0))
    d.add_value("y", np.array([1.0, np.nan, np.nan]), axes="x")
    d.add_value("z", np.array([1 + 1j, complex(np.nan, np.nan), 0j]), axes="x")
    d.add_value("n", np.array([1, 0, 0]), axes="x")
    d.values["n"].measured = np.array([True, False, False])
    p = d.save(tmp_path / "s.lbd")
    with lbd.open(p, mode="r+") as o:
        o.write(x=1, y=2.0, z=2j, n=4)
        o.values["y"].data[2] = 3.0
        o.values["n"].data[2] = 5
        o.values["n"].measured[2] = True
        assert o.edited == []
    r = lbd.load(p)
    assert r.values["y"].data.tolist() == [1.0, 2.0, 3.0] and r.values["n"].data.tolist() == [1, 4, 5]
    assert r.values["n"].measured is None or r.values["n"].measured.all()
    assert r.edited == []


def test_13_r_plus_over_measured_points_needs_overwrite(tmp_path):
    p, _ = saved(tmp_path)
    with lbd.open(p, mode="r+") as o:
        with pytest.raises(lbd.LBDError, match=r's\.lbd: this write would change measured points of values/y\. Open it '
                           r'with lbd\.open\("s\.lbd", mode="r\+", overwrite=True\) to change measured data, or write '
                           r"only into points not measured yet"):
            o.write(x=1, y=5.0)
        with pytest.raises(lbd.LBDError, match="would change measured points"):
            o.values["y"].data[0:2] = [0.0, 7.0]                   # direct assignment too
        o.values["y"].data[0:2] = [0.0, 1.0]                       # the same numbers: no change
    assert lbd.load(p).values["y"].data.tolist() == [0.0, 1.0, 4.0, 9.0]
    assert lbd.load(p).edited == []


def test_13_a_mask_made_0_is_a_change(tmp_path):
    d = lbd.Dataset()
    d.add_axis("x", np.arange(3.0))
    d.add_value("n", np.array([1, 2, 0]), axes="x")
    d.values["n"].measured = np.array([True, True, False])
    p = d.save(tmp_path / "s.lbd")
    with lbd.open(p, mode="r+") as o:
        with pytest.raises(lbd.LBDError, match="measured points of values/n"):
            o.values["n"].measured[0] = False
        with pytest.raises(lbd.LBDError, match="measured points of values/n"):
            o.values["n"].data[1] = 3                              # no NaN for integers: the mask says


def test_13_edited_is_written_at_the_first_change_and_updated(tmp_path):
    d = sweep()
    d.add_value("w", np.ones(4), axes="x")
    p = d.save(tmp_path / "s.lbd")
    with lbd.open(p, mode="r+", overwrite=True) as o:
        o.write(x=1, y=5.0)
        note = json.loads(o._source.run(lambda f: f.attrs["edited"]))      # in the file at once
        assert [e["changed"] for e in note] == [["values/y"]] and o.edited == note
        o.write(x=2, y=6.0, w=0.0)
        o.write(x=3, y=7.0)
        note = json.loads(o._source.run(lambda f: f.attrs["edited"]))
        assert [e["changed"] for e in note] == [["values/y", "values/w"]]   # the same entry
        copy = o.save(tmp_path / "copy.lbd")                       # the current list goes with it
    r = lbd.load(p)
    assert r.values["y"].data.tolist() == [0.0, 5.0, 6.0, 7.0]
    assert [e["changed"] for e in r.edited] == [["values/y", "values/w"]] and lbd.load(copy).edited == r.edited
    with lbd.open(p, mode="r+", overwrite=True) as o:              # a new session: a new entry
        o.write(x=0, y=-1.0)
    assert [e["changed"] for e in lbd.load(p).edited] == [["values/y", "values/w"], ["values/y"]]


def test_13_overwrite_is_for_r_plus(tmp_path):
    p, _ = saved(tmp_path)
    with pytest.raises(lbd.LBDError, match="overwrite=True is for writing over measured data, with mode='r\\+'"):
        lbd.open(p, overwrite=True)
    with pytest.raises(TypeError, match="overwrite must be True or False"):
        lbd.open(p, mode="r+", overwrite=1)


def test_13_a_session_that_wrote_is_forced_to_disk_at_close(tmp_path, monkeypatch):
    from lbd import _durable

    forced = []
    real = _durable.force
    monkeypatch.setattr(_durable, "force", lambda x: (forced.append(Path(x)), real(x)))
    p, _ = saved(tmp_path, sweep(y=np.array([0.0, np.nan, 1.0, 2.0])))
    forced.clear()
    with lbd.open(p, mode="r+") as o:
        o.values["y"].data[0]                                      # reading only
    assert forced == []
    with lbd.open(p, mode="r+") as o:
        o.write(x=1, y=1.0)
    assert forced == [p]


def test_14_15_the_writer_x_refuses_w_replaces_without_a_note(tmp_path):
    p, _ = saved(tmp_path)
    with pytest.raises(FileExistsError):
        lbd.Writer(p)
    w = lbd.Writer(p, mode="w")
    w.add_axis("x", np.arange(2.0))
    w.add_value("y", axes="x")
    w.write(x=0, y=9.0)
    w.close()
    assert lbd.load(p).edited == [] and len(lbd.load(p).axes["x"]) == 2


def test_16_17_views_and_labels_change_freely(tmp_path):
    p, _ = saved(tmp_path)
    lbd.set_plot(p, spec={"kind": "curve"})
    lbd.set_labels(p, tags=["checked"])
    lbd.remove_labels(p, tags=["checked"])
    assert lbd.load(p).edited == []


# ---- dry_run and the time it takes -------------------------------------------------------------


def test_dry_run_says_a_save_would_change_measured_data(tmp_path):
    p, _ = saved(tmp_path)
    d = lbd.load(p)
    d.values["y"].unit = "mV"
    problems = d.save(p, dry_run=True).problems
    assert any("already holds measured data, and this save would change it (values/y)" in x.what for x in problems)
    assert d.save(p, dry_run=True, overwrite=True).problems == []
    d = lbd.load(p)
    d.title = "only"
    assert d.save(p, dry_run=True).problems == []
    (tmp_path / "junk.lbd").write_bytes(b"junk")
    assert any("can't be read as an LBD file" in x.what for x in d.save(tmp_path / "junk.lbd", dry_run=True).problems)


def test_compare_time_of_a_big_file(tmp_path):
    """The compare reads both files once; on a 76 MB file (one float64 value, 9.5 million points)
    it took about 0.2 s on an SSD (2026-12-03, Windows 11). Only a save onto an existing file pays it."""
    d = lbd.Dataset()
    d.add_axis("a", np.arange(950.0))
    d.add_axis("b", np.arange(10_000.0))
    d.add_value("v", np.random.default_rng(1).random((950, 10_000)), axes=["a", "b"])
    p = d.save(tmp_path / "big.lbd")
    assert p.stat().st_size > 76e6
    q = d.save(tmp_path / "copy.lbd")
    t0 = time.perf_counter()
    assert _protect.compare_files(p, q) == []
    took = time.perf_counter() - t0
    print(f"compare of {p.stat().st_size / 1e6:.0f} MB: {took:.2f} s")
    assert took < 20


def test_an_element_axis_may_grow_but_not_rename(tmp_path):
    """As MATLAB and Julia: element names may gain entries at the end with their points."""
    p = tmp_path / "e.lbd"
    d = lbd.Dataset()
    d.add_axis("ch", [0, 1], elements=["a", "b"])
    d.add_value("v", np.array([1.0, 2.0]), axes="ch")
    d.save(p)
    grown = lbd.Dataset()
    grown.add_axis("ch", [0, 1, 2], elements=["a", "b", "c"])
    grown.add_value("v", np.array([1.0, 2.0, 3.0]), axes="ch")
    grown.save(p)                                                  # growth: allowed
    renamed = lbd.Dataset()
    renamed.add_axis("ch", [0, 1, 2], elements=["a", "x", "c"])
    renamed.add_value("v", np.array([1.0, 2.0, 3.0]), axes="ch")
    before = p.read_bytes()
    with pytest.raises(lbd.LBDError, match=refused("axes/ch", name="e.lbd")):
        renamed.save(p)
    assert p.read_bytes() == before
