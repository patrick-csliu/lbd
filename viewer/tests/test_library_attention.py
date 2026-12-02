"""The Library's "Needs attention" (plan 29, item 3): the index tells the kind of each file it
can't read by what the reader found (`error_kind`), never by the message's words; the search words
`is:unreadable` (`is:damaged` the same), `unreadable:<kind>`, `is:stopped`, `is:silent`,
`is:conflict`; their counts with the other filters, each leaving the fold's own parts out."""

import shutil
import sys
from pathlib import Path

import h5py
import lbd
import numpy as np
import pytest

from lbd_viewer import live, search
from lbd_viewer.library import LibraryIndex, UNREADABLE_KINDS

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "crosslang"))
import broken  # noqa: E402  (the shared broken-file cases)

import mock_live  # noqa: E402


def small(path: Path, title: str = "t") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title)
    d.add_axis("x", [1.0, 2.0, 3.0])
    d.add_value("y", [1.0, 2.0, 3.0], axes="x")
    d.save(path)
    return path


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    """Every broken case (cut off, left open, a newer major version, format errors), a stopped
    measurement, one stopped before its first point, two copies that differ, a good file."""
    root = tmp_path_factory.mktemp("attention")
    broken.make_all(root / "cases")
    (root / "measuring").mkdir()
    mock_live.stopped(root / "measuring")
    w = lbd.Writer(root / "measuring" / "empty.lbd", title="empty")
    w.add_axis("t", unit="s", grows=True)
    w.add_value("T", axes="t", unit="K")
    w.start()
    w._abandon()                                       # stopped before its first point
    one = small(root / "copies" / "one.lbd", "one")
    shutil.copyfile(one, root / "copies" / "other.lbd")
    with h5py.File(root / "copies" / "other.lbd", "a") as f:     # the same id, other data
        f["values/y"][...] = np.array([3.0, 2.0, 1.0])
    small(root / "good.lbd")
    return root


def index(root: Path, tmp: Path, summarize=None) -> LibraryIndex:
    ix = LibraryIndex(tmp / "db", lambda: [str(root)], lambda: True, summarize)
    ix.scan()
    return ix


def total(ix, q):
    out = ix.list(q=q, limit=1000)
    assert out["problems"] == [], out["problems"]
    return out["total"]


def test_the_kinds_are_told_by_what_the_reader_found(folder, tmp_path):
    ix = index(folder, tmp_path)
    kinds = dict(ix._connect().execute("SELECT name, error_kind FROM files WHERE error IS NOT NULL"))
    assert kinds["marked.lbd"] == "left-open" and kinds["stuck.lbd.writing"] == "left-open"
    assert kinds["future_major.lbd"] == "newer"
    assert kinds["empty.lbd.writing"] == "nothing-measured"
    assert len([k for k in kinds.values() if k == "cut-off"]) == 2               # the two cut from valid.lbd
    assert all(k in (*UNREADABLE_KINDS, "other") for k in kinds.values())
    row = next(r for r in ix.list(q="is:unreadable", limit=1000)["rows"] if r["name"] == "marked.lbd")
    assert row["error_kind"] == "left-open"                       # the page gets it with the row


def test_the_kinds_add_up_to_cant_be_read_and_each_word_finds_its_files(folder, tmp_path):
    ix = index(folder, tmp_path)
    att = ix.facets()["attention"]
    n = total(ix, "is:unreadable")
    assert n == att["unreadable"] == total(ix, "is:damaged") == ix._connect().execute(
        "SELECT COUNT(*) FROM files WHERE error IS NOT NULL").fetchone()[0]
    assert sum(att[k] for k in (*UNREADABLE_KINDS, "other")) == n                  # (a)
    for k in (*UNREADABLE_KINDS, "other"):
        assert total(ix, f"unreadable:{k}") == att[k]
    assert att["left-open"] == 2 and att["cut-off"] == 2 and att["newer"] == 1 and att["nothing-measured"] == 1
    assert total(ix, "unreadable:left-open,cut-off") == 4 == total(ix, "unreadable:left-open OR unreadable:cut-off")
    assert total(ix, "-is:unreadable") == ix.facets()["total"] - n


def test_the_two_warning_entries_choose_exactly_the_rows_shown_with_a_warning(folder, tmp_path):
    ix = index(folder, tmp_path)
    rows = ix.list(limit=1000)["rows"]
    warned = {r["path"] for r in rows if r["error"] or r["conflict"]}                 # (b)
    chosen = {r["path"] for r in ix.list(q="is:conflict OR is:unreadable", limit=1000)["rows"]}
    assert chosen == warned and ix.facets()["attention"]["conflict"] == 2


def test_an_error_never_seen_before_is_under_other(folder, tmp_path):
    from lbd_viewer.server import read_summary

    class NewKindOfError(Exception):
        pass

    def summarize(p: Path):
        if p.name == "good.lbd":
            raise NewKindOfError("something no one has seen")
        return read_summary(p)

    ix = index(folder, tmp_path, summarize)                                        # (c)
    assert "good.lbd" in [r["name"] for r in ix.list(q="unreadable:other", limit=1000)["rows"]]
    assert "good.lbd" in [r["name"] for r in ix.list(q="is:unreadable", limit=1000)["rows"]]


def test_a_stopped_measurement_is_counted_and_once_recovered_is_under_nothing(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    path = mock_live.stopped(root)
    ix = index(root, tmp_path)
    assert ix.facets()["attention"]["stopped"] == 1 and total(ix, "is:stopped") == 1    # (d)
    lbd.recover(path)
    ix.scan()
    att = ix.facets()["attention"]
    assert att["stopped"] == 0 and total(ix, "is:stopped") == 0 and att["unreadable"] == 0
    assert total(ix, "is:conflict OR is:unreadable OR is:stopped OR is:silent") == 0


def test_a_silent_measurement_follows_the_live_watch_without_its_file_changing(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    mock_live.stopped(root)
    ix = index(root, tmp_path)
    before = ix.generation
    monkeypatch.setattr("lbd_viewer.library.writing_status", lambda p: "silent")
    assert ix.writing_states(every=0) and ix.generation > before                 # a new generation
    assert total(ix, "is:silent") == 1 and ix.facets()["attention"]["silent"] == 1
    assert not ix.writing_states(every=0)                                         # nothing new


def test_the_counts_follow_the_other_filters_and_leave_the_folds_parts_out(folder, tmp_path):
    ix = index(folder, tmp_path)
    everything = ix.facets()["attention"]
    # chosen entries don't change the fold's own counts (several chosen: any of them)
    assert ix.facets(q="unreadable:cut-off")["attention"] == everything
    assert ix.facets(q="is:conflict OR unreadable:newer")["attention"] == everything
    assert ix.facets(q="-is:unreadable")["attention"] == everything
    # another filter narrows them
    narrowed = ix.facets(q=f'in:"{folder / "copies"}"')["attention"]
    assert narrowed["conflict"] == 2 and narrowed["unreadable"] == 0
    assert ix.facets(q="is:starred")["attention"]["unreadable"] == 0              # ★ isn't the fold's


def test_the_words_are_checked_and_suggested(tmp_path):
    assert search.parse("unreadable:cut-off is:stopped is:silent").problems == []
    bad = search.parse("unreadable:cutoff").problems
    assert bad and "cut-off" in bad[0].message
    ix = LibraryIndex(tmp_path / "db", lambda: [], lambda: True)
    words = [i["label"] for i in ix.suggest("unreadable:", 11)["items"]]
    assert words == ["left-open", "cut-off", "newer", "nothing-measured", "other"]
    assert {"unreadable", "stopped", "silent"} <= {i["label"] for i in ix.suggest("is:", 3)["items"]}
    assert search.parts(search.parse("-unreadable:cut-off"))[0]["chip"] == "not can't be read: cut-off"


def test_a_library_made_before_keeps_its_rows_and_reads_unreadable_files_again(folder, tmp_path):
    import sqlite3

    ix = index(folder, tmp_path)
    n = ix.facets()["total"]
    ix.close()
    db = sqlite3.connect(tmp_path / "db" / "library.sqlite")                     # as LBD 3.0 left it
    db.execute("ALTER TABLE files DROP COLUMN error_kind")
    db.execute("ALTER TABLE files DROP COLUMN live")
    db.commit()
    db.close()
    again = LibraryIndex(tmp_path / "db", lambda: [str(folder)], lambda: True)
    found = again.scan()
    assert again.facets()["total"] == n and found.new == []
    assert again.facets()["attention"]["left-open"] == 2                         # told after reading them again
