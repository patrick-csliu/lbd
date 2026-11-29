"""Broken files (L2): Python's reader against the table every language shares
(tests/crosslang/broken.py; plan 23: F-105, F-110, F-111, F-112, F-100)."""

import json
import sys
import warnings
from pathlib import Path

import h5py
import pytest

import lbd
from lbd import LBDError, LBDWarning

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "crosslang"))
import broken  # noqa: E402

WRITING = "still being written"          # every .writing file is read with this warning


@pytest.fixture(scope="module")
def cases(tmp_path_factory):
    out = tmp_path_factory.mktemp("broken")
    return out, broken.make_all(out)


def outcome(path):
    """(the error's text or None, the warnings' texts) of reading `path`."""
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            lbd.load(path)
            error = None
        except Exception as e:                  # noqa: BLE001 - judged below
            error = f"{type(e).__name__}: {e}"
    return error, [str(w.message) for w in seen if WRITING not in str(w.message)]


def test_the_table_has_every_case(cases):
    out, table = cases
    assert len(table) == len(broken.CASES) + len(broken.DAMAGED) + 4
    assert json.loads((out / "cases.json").read_text(encoding="utf-8")) == json.loads(json.dumps(table))


@pytest.mark.parametrize("name", ["valid.lbd", "newest_format.lbd", "stuck.lbd.writing", "marked.lbd"]
                         + [f"{c}.lbd" for c in broken.CASES] + [f"damaged_{c}.lbd" for c in broken.DAMAGED])
def test_python_reads_each_broken_file_as_the_table_says(cases, name):
    out, table = cases
    error, warned = outcome(out / name)
    problem = broken.judge(name, table[name], error, warned, "python")
    assert problem is None, problem
    if error is not None:
        assert "Traceback" not in error and not error.startswith(("KeyError", "RuntimeError", "TypeError"))


def test_lbd_open_reads_them_alike(cases):
    """lbd.open has its own mask check (F-105: it took a mask of another shape)."""
    out, table = cases
    with pytest.warns(LBDWarning, match="measured mask of 'n'.*ignored"):
        with lbd.open(out / "mask_wrong_shape.lbd") as d:
            assert d.values["n"].measured is None


@pytest.mark.parametrize("name", [n for n, c in broken.CASES.items() if c.save == "refuse"])
def test_a_save_of_a_file_the_spec_forbids_is_refused_and_kept(cases, name, tmp_path):
    out, table = cases
    with pytest.warns(LBDWarning):
        d = lbd.load(out / f"{name}.lbd")
    with pytest.raises(LBDError) as e:
        d.save(tmp_path / "again.lbd")
    assert all(w in str(e.value) for w in table[f"{name}.lbd"]["save_words"]) and "rescue" in str(e.value)
    assert (tmp_path / "again.lbd.rescue").exists() and not (tmp_path / "again.lbd").exists()


def test_a_created_that_isnt_iso_is_kept_unchanged(cases, tmp_path):
    out, _ = cases
    with pytest.warns(LBDWarning, match="created 'yesterday' isn't an ISO-8601"):
        d = lbd.load(out / "created_not_iso.lbd")
    d.meta["x"] = 1
    d.save(tmp_path / "again.lbd")
    with h5py.File(tmp_path / "again.lbd") as f:
        assert f.attrs["created"] == "yesterday"
    with pytest.raises(LBDError, match="created must be a date and time"):
        d.created = "tomorrow"                  # one given by the user is still checked


def test_a_stopped_writing_recovers_as_the_table_says(cases, tmp_path):
    out, table = cases
    copy = tmp_path / "stuck.lbd.writing"
    copy.write_bytes((out / "stuck.lbd.writing").read_bytes())
    d = lbd.load(lbd.recover(copy))
    for name, data in table["stuck.lbd.writing"]["recover_values"].items():
        assert d.values[name].data.tolist() == data


def test_a_marked_finished_file_is_repaired_as_the_table_says(cases, tmp_path):
    out, table = cases
    copy = tmp_path / "marked.lbd"
    copy.write_bytes((out / "marked.lbd").read_bytes())
    assert lbd.recover(copy) == copy
    d = lbd.load(copy)
    for name, data in table["marked.lbd"]["repair_values"].items():
        assert d.values[name].data.tolist() == data
