"""What two copies of one measurement differ in, in words (copies.py, plan 39 step 5): the measured data first; plugins' results
by the names in the file."""

import shutil

import lbd
import numpy as np
import pytest

from lbd_viewer import copies, files
from lbd_viewer.library import LibraryIndex


@pytest.fixture
def two(tmp_path):
    """One measurement in two folders, and the Library that knows both."""
    a, b = tmp_path / "A" / "m.lbd", tmp_path / "B" / "m.lbd"
    a.parent.mkdir(), b.parent.mkdir()
    d = lbd.Dataset(title="m")
    d.add_axis("x", np.arange(50.0), unit="Hz", label="Frequency")
    d.add_value("y", np.arange(50.0), axes="x", unit="V")
    d.meta["T"] = 1.5
    d.save(a)
    shutil.copyfile(a, b)
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a.parent), str(b.parent)], lambda: True)
    ix.trash = lambda p: p.unlink()
    yield a, b, ix
    ix.close()


def said(ix, path):
    ix.scan()
    same = ix.same_id(str(path))
    assert same["conflict"], "they differ"
    (other,) = same["others"]
    return other["data_same"], other["differs"], same["only_here"]


def fit(path, label="Fit of y along Frequency: Gaussian", plugin="lbd-fit", group="y_along_x", number=1.0):
    def change(f):
        g = f.require_group(f"plugins/{plugin}").create_group(group)
        if label:
            g.attrs["label"] = label
        g.create_dataset("centre", data=number)
    files.edit_data_file(path, change)


def test_a_fit_or_a_view_in_one_copy_isnt_other_data(two):
    """It said "the data itself" differs, so the copy with the fit could be thrown away (G7)."""
    a, b, ix = two
    fit(a)
    assert said(ix, a) == (True, ["“Fit of y along Frequency: Gaussian” (lbd-fit)"], ["“Fit of y along Frequency: Gaussian” (lbd-fit)"])
    assert said(ix, b)[2] == []                                          # nothing is only in this one
    lbd.set_plot(b, spec={"kind": "curve"})
    data_same, differs, only_here = said(ix, b)
    assert data_same and differs == ["the saved view", "“Fit of y along Frequency: Gaussian” (lbd-fit)"] and only_here == ["its saved view"]


def test_results_of_any_plugin_are_named_by_the_file(two):
    a, b, ix = two
    fit(a, label="", plugin="other-plugin")
    assert said(ix, a)[1] == ["results of the plugin other-plugin"]
    fit(b, label="Baseline", plugin="other-plugin", number=2.0)
    assert said(ix, a)[1] in (["results of the plugin other-plugin"], ["“Baseline” (other-plugin)"])


def test_other_numbers_units_or_points_are_other_data(two):
    a, b, ix = two
    d = lbd.load(a)
    d["y"].data[3] = 7
    d.save(a, overwrite=True)
    data_same, _, only_here = said(ix, a)
    assert not data_same and only_here[0] == "its measured data"


def test_a_display_name_and_metadata_arent(two):
    a, b, ix = two

    def change(f):
        f["axes/x"].attrs["label"] = "Detuning"
        f["meta"].attrs["T"] = 2.0
        f["meta"].attrs["who"] = "Ana"
    files.edit_data_file(a, change)
    assert said(ix, a)[:2] == (True, ["metadata (T, who)"])


def test_labels_never_count_and_when_a_result_was_written_doesnt(two):
    a, b, ix = two
    fit(a), fit(b)
    files.edit_data_file(a, lambda f: f["plugins/lbd-fit/y_along_x"].attrs.__setitem__("written", "2026-12-14"))
    lbd.set_labels(a, tags=["one"])
    assert copies.compare(copies.parts(a), copies.parts(b)) == {"data_same": True, "differs": []}


def test_a_file_is_read_once_per_version(two, monkeypatch):
    a, _, _ = two
    copies.parts(a)
    monkeypatch.setattr(copies, "_read", lambda p: pytest.fail("read again"))
    copies.parts(a)

