"""Library and search fixes of plan 26 (lane L; findings of the second whole-project check): label
counts, metadata groups, a variable sweep's units, copies that differ, the pasted id line, and the
case of non-ASCII metadata keys."""

import shutil
from pathlib import Path

import lbd
import mock_values
import numpy as np
from lbd_viewer import library_labels as ll
from lbd_viewer import search
from lbd_viewer.library import LibraryIndex, meta_entries
from lbd_viewer.server import file_summary, jsonable


def small(path: Path, title: str = "t", meta=None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title)
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    d.meta = meta or {}
    d.save(path)
    return path


def index(tmp_path, folder: Path) -> LibraryIndex:
    ix = LibraryIndex(tmp_path / "db", lambda: [str(folder)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    return ix


def tree_counts(nodes, out=None):
    out = {} if out is None else out
    for n in nodes:
        out[n["label"]] = n["count"]
        tree_counts(n["children"], out)
    return out


def test_a_label_group_counts_each_file_once(tmp_path):
    """F-1600: a file with a/b and a/c adds 1 to a, not 2 (the counts say what a click gives)."""
    folder = tmp_path / "data"
    one, two = small(folder / "one.lbd"), small(folder / "two.lbd")
    ix = index(tmp_path, folder)
    ll.set_labels(ix, [str(one)], {"add_tags": ["a/b", "a/c"], "add_users": ["Lab/Alice", "Lab/Bob"]})
    ll.set_labels(ix, [str(two)], {"add_tags": ["a/b"]})
    f = ix.facets()
    assert tree_counts(f["tags"]) == {"a": 2, "a/b": 2, "a/c": 1}
    assert tree_counts(f["users"]) == {"Lab": 1, "Lab/Alice": 1, "Lab/Bob": 1}
    assert ix.list(q='tag:"a"')["total"] == 2


def test_a_metadata_group_with_a_key_named_array_is_a_group(tmp_path):
    """F-1302: only a large array's summary is drawn and indexed as one; a group whose entry is
    called "array" stays a group (no behaviour from names)."""
    meta = {"det": {"array": "A3", "gain": 2}}
    assert ("det.gain", "2", 2.0, "") in list(meta_entries(jsonable(meta)))
    big = jsonable({"trace": __import__("numpy").arange(1000.0)})
    entries = list(meta_entries(big))
    assert entries == [("trace", "array 1000", None, "")]
    path = small(tmp_path / "data" / "g.lbd", meta=meta)
    ix = index(tmp_path, path.parent)
    assert ix.list(q="meta.det.gain:2")["total"] == 1


def test_a_variable_sweeps_axes_keep_their_units(tmp_path):
    """F-1601: the summary's axes of a variable sweep carry the stored unit; `unit:Hz` finds it."""
    folder = tmp_path / "data"
    folder.mkdir()
    mock_values.MAKERS["13 variable sweep.lbd"](False).save(folder / "v.lbd")
    real = lbd.info(folder / "v.lbd")
    s = file_summary(real)
    units = {a["name"]: a["unit"] for a in s["axes"]}
    assert units["freq"] == real.axes["freq"].unit == "Hz" and units["power"] == real.axes["power"].unit
    ix = index(tmp_path, folder)
    assert ix.list(q="unit:Hz")["total"] == 1


def test_an_axis_summary_has_its_first_and_last_points(tmp_path):
    """F-1605: the tables' From / To follow the sweep's direction (a decreasing axis: From 8 GHz)."""
    d = lbd.Dataset(title="down")
    d.add_axis("f", [8e9, 6e9, 4e9], unit="Hz")
    d.add_value("y", [1.0, 2.0, 3.0], axes="f")
    d.save(tmp_path / "down.lbd")
    (f,) = file_summary(lbd.info(tmp_path / "down.lbd"))["axes"]
    assert (f["first"], f["last"], f["min"], f["max"]) == (8e9, 4e9, 4e9, 8e9)


def _copies_that_differ(folder: Path):
    original = small(folder / "original.lbd", "Original")
    shutil.copy2(original, folder / "identical copy.lbd")
    shutil.copy2(original, folder / "changed copy.lbd")
    d = lbd.load(folder / "changed copy.lbd")
    d.description = "changed after copying"
    d.save(folder / "changed copy.lbd")
    return original


def test_copies_that_differ_in_one_folder_dont_share_labels_before_a_choice(tmp_path):
    """F-1602: a tag on one of them stays on it; after "They are the same measurement" they share."""
    folder = tmp_path / "data"
    original = _copies_that_differ(folder)
    ix = index(tmp_path, folder)
    rows = {r["name"]: r for r in ix.list(limit=100)["rows"]}
    assert rows["changed copy.lbd"]["conflict"]
    ll.set_labels(ix, [str(original)], {"add_tags": ["mine"]})
    tags = {r["name"]: r["tags"] for r in ix.list(limit=100)["rows"]}
    assert tags == {"original.lbd": ["mine"], "identical copy.lbd": [], "changed copy.lbd": []}
    ll.set_labels(ix, [str(folder / "changed copy.lbd")], {"add_tags": ["theirs"]})
    tags = {r["name"]: r["tags"] for r in ix.list(limit=100)["rows"]}
    assert tags == {"original.lbd": ["mine"], "identical copy.lbd": [], "changed copy.lbd": ["theirs"]}
    ll.same_measurement(ix, str(folder / "changed copy.lbd"))
    tags = {r["name"]: sorted(r["tags"]) for r in ix.list(limit=100)["rows"]}
    assert tags["original.lbd"] == tags["changed copy.lbd"] == tags["identical copy.lbd"] == ["mine", "theirs"]


def test_a_pasted_id_line_has_no_mistakes():
    """F-1603: "# id: <uuid>" (a CSV's comment line) is read as the id: one part, no problems."""
    ident = "01a208fc-42b0-7c3e-9a1b-0123456789ab"
    out = search.answer(f"# id: {ident}")
    assert out["problems"] == []
    assert [p["values"] for p in out["parts"]] == [[ident]]


def test_a_metadata_key_ignores_the_case_of_any_letter(tmp_path):
    """F-1604: `meta.ω_load:50` finds a file with `Ω_load` 50, as a word does."""
    path = small(tmp_path / "data" / "omega.lbd", meta={"Ω_load": 50})
    ix = index(tmp_path, path.parent)
    for q in ("meta.Ω_load:50", "meta.ω_load:50", "meta.Ω_LOAD:50", "meta.ω_LOAD:>40"):
        assert ix.list(q=q)["total"] == 1, q


def test_a_quoted_project_ignores_the_case_of_any_letter(tmp_path):
    """F-1604: `project:"…"` compares as the box writes it, whatever the case of its letters."""
    path = small(tmp_path / "data" / "p.lbd")
    ix = index(tmp_path, path.parent)
    ll.set_labels(ix, [str(path)], {"project": "Ωmega/Δelta", "add_tags": ["Über"]})
    for q in ('project:"ωmega"', 'project:"ΩMEGA/δELTA"', 'tag:"über"'):
        assert ix.list(q=q)["total"] == 1, q


def test_an_axis_summary_says_its_step_or_that_it_is_uneven(tmp_path):
    """Plan 36: From, To and Step in the axes tables."""
    d = lbd.Dataset(title="steps")
    for name, points in {"even": np.linspace(4.5e9, 5.5e9, 201), "down": [8.0, 6.0, 4.0], "single": np.linspace(0, 1, 11, dtype="f4"),
                         "logs": np.logspace(0, 3, 7), "one": [3.0]}.items():
        d.add_axis(name, points)
        d.add_value(f"v_{name}", np.zeros(len(points)), axes=name)
    d.save(tmp_path / "steps.lbd")
    a = {x["name"]: x for x in file_summary(lbd.info(tmp_path / "steps.lbd"))["axes"]}
    assert a["even"]["step"] == 5e6 and a["down"]["step"] == -2.0 and abs(a["single"]["step"] - 0.1) < 1e-6
    assert a["logs"]["uneven"] is True and "step" not in a["logs"]
    assert "step" not in a["one"] and "uneven" not in a["one"]
