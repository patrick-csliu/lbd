"""Plan 27: Broken/ of the mock data (mock_broken.py). Broken/format/ holds every case of
tests/crosslang/broken.py and Broken/saved-views/ every check-2 oracle file; each file has a row,
does what its row says, is listed in its folder's README, and (when readable) carries its row.
make_mock_data.py --healthy leaves Broken/ out, and --broken-only writes only it."""

import importlib.util
import warnings
from pathlib import Path

import pytest

import lbd
import mock_broken
from mock_broken import broken, fixtures

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mock")
    rows = mock_broken.write_all(folder)
    return folder / "Broken", {r.path: r for r in rows if r.kind in ("format", "saved-view")}


def rows_of(made, kind):
    return [r for r in made[1].values() if r.kind == kind]


def quietly_load(path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        d = lbd.load(path)
    return d, [str(w.message) for w in caught]


def test_every_broken_case_has_a_file_and_a_row(made):
    top, _ = made
    rows = rows_of(made, "format")
    assert sorted(r.case for r in rows) == sorted(broken.CASES)
    for r in rows:
        assert r.path.parent == top / "format" and r.path.is_file()
        c = broken.CASES[r.case]
        if c.expect == "read-or-warn":
            assert r.expect in ("read", "warn")
        else:
            assert (r.expect, r.message) == (c.expect, c.words)


def test_every_oracle_file_has_a_file_and_a_row(made):
    top, _ = made
    rows = rows_of(made, "saved-view")
    assert sorted(r.case for r in rows) == sorted(fixtures.FILES)
    for r in rows:
        assert r.path == top / "saved-views" / fixtures.FILES[r.case].name and r.path.is_file()
        assert r.tests.startswith(f"Check-2 oracle file {r.case} (")


def test_the_names_are_distinct_and_in_words(made):
    names = [r.path.name for r in rows_of(made, "format")]
    assert len({n.lower() for n in names}) == len(names)        # distinct, also where case doesn't count
    for r in rows_of(made, "format"):
        assert r.path.stem == r.words and " " in r.words and "_" not in r.words, r.path.name


def test_each_file_is_its_own_measurement(made):
    """Plan 28, item 5: every file of Broken/format/ and Broken/saved-views/ has an id of its own,
    so the Library never shows them as copies of one measurement that differ; the case about the
    id itself keeps its broken one. (Copies are tested in Lab library/.)"""
    import h5py

    owners = {}
    for r in made[1].values():
        with h5py.File(r.path, "r") as f:
            file_id = f.attrs.get("id")
        if r.case == "id_not_uuid":
            assert file_id == "hello"
            continue
        assert file_id, f"{r.path.name} has no id"
        assert file_id not in owners, f"{r.path.name} has the id of {owners.get(file_id)}"
        owners[file_id] = r.path.name
    assert broken.BASE_ID not in owners                         # none is a copy of broken.base's file


def test_the_crosslang_files_have_ids_of_their_own(tmp_path):
    """broken.make_all: each case's file has its own id (a version 7 UUID, the same every run),
    except the damaged files cut from valid.lbd and the case about the id; the cases' meaning is
    unchanged (the table is as before)."""
    import uuid

    import h5py

    import shutil

    table = broken.make_all(tmp_path / "made")
    seen = {}
    for name in table:
        if name.startswith("damaged_") or name == "id_not_uuid.lbd":
            continue
        path = tmp_path / name                                   # a copy: the marked ones are opened unmarked
        shutil.copyfile(tmp_path / "made" / name, path)
        if name in ("stuck.lbd.writing", "marked.lbd"):
            broken.set_superblock_flags(path, 0)
        with h5py.File(path, "r") as f:
            file_id = f.attrs["id"]
        assert uuid.UUID(file_id).version == 7 and file_id == file_id.lower(), name
        assert file_id not in seen, f"{name} has the id of {seen.get(file_id)}"
        seen[file_id] = name
    assert seen[broken.BASE_ID] == "valid.lbd"
    assert broken.case_id("axis_nan") == broken.case_id("axis_nan") != broken.case_id("axis_2d")


def test_the_readmes_list_every_file(made):
    top, _ = made
    for sub in ("format", "saved-views"):
        readme = (top / sub / "README.txt").read_text("utf-8")
        files = [p for p in (top / sub).iterdir() if p.name != "README.txt"]
        assert files and readme.startswith(f"Broken/{sub}/: {len(files)} files")
        for p in files:
            r = made[1][p]
            assert f"\n{p.name}\n    case: {r.case}\n" in readme
            for m in r.message:
                assert f'"{m}"' in readme


def test_each_file_does_what_its_row_says(made):
    """Reading: refused with the row's words, warned with them, or read with nothing to say."""
    for r in made[1].values():
        error, said = mock_broken._outcome(r.path)
        if r.expect == "refuse":
            assert error is not None and all(m.lower() in error.lower() for m in r.message), (r.case, error)
        else:
            assert error is None, (r.case, error)
        if r.kind == "format":
            assert broken.judge(r.path.name, {"expect": r.expect, "words": r.message}, error, said) is None


def test_the_saved_views_draw_as_their_rows_say(made):
    """Drawing an oracle file says only the notes its row names (SAVED_VIEW_NOTES); a file of
    single numbers has nothing to draw."""
    import matplotlib.pyplot as plt

    import lbd.plot as lp

    for r in rows_of(made, "saved-view"):
        d, _ = quietly_load(r.path)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            if r.case in mock_broken.NOTHING_TO_DRAW:
                with pytest.raises(lp.RenderError, match="nothing to plot"):
                    lp.plot(d)
            else:
                lp.plot(d)
            plt.close("all")
        said = " ".join(str(w.message) for w in caught)
        drawn = mock_broken.SAVED_VIEW_NOTES.get(r.case, {}).get("d", [])
        assert all(m in said for m in drawn) and bool(said) == bool(drawn), (r.case, said)


def test_the_readable_files_carry_their_row(made):
    for r in made[1].values():
        if r.expect == "refuse":
            continue
        d, _ = quietly_load(r.path)
        assert d.title.startswith(f"{r.case} · "), (r.case, d.title)
        assert d.description == r.description()
        if r.case in mock_broken.NO_MOCK_META:
            assert "mock" not in d.meta
        else:
            assert d.meta["mock"]["case"] == r.case and d.meta["mock"]["expect"] == r.expect


def test_stamping_keeps_the_saved_view(made):
    """The oracles' files in Broken/ hold the same saved view as the oracles' own copies."""
    top, _ = made
    for fid in ("R16", "R16b", "R17", "R20"):
        fresh = fixtures.write_all(top.parent / "fresh", only=[fid])[fid]
        assert mock_broken._plot_attrs(fresh) == mock_broken._plot_attrs(top / "saved-views" / fresh.name)


def _make_mock_data():
    spec = importlib.util.spec_from_file_location("make_mock_data", REPO / "scripts" / "make_mock_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_healthy_leaves_broken_out_and_broken_only_writes_only_it(tmp_path, capsys):
    make = _make_mock_data()
    make.main([str(tmp_path / "healthy"), "--healthy", "--small", "--no-labels", "--files", "5"])
    assert (tmp_path / "healthy" / "Lab library").is_dir() and not (tmp_path / "healthy" / "Broken").exists()
    make.main([str(tmp_path / "broken"), "--broken-only"])
    assert {p.name for p in (tmp_path / "broken").iterdir()} <= {"Broken", "MOCK-INDEX.md"}
    assert {"format", "saved-views"} <= {p.name for p in (tmp_path / "broken" / "Broken").iterdir()}
