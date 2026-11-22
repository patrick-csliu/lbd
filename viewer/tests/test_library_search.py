"""The Library's search over the index (plan 22): the index tables for the fields (schema 5) and
the search text turned into SQL (library.py), with the rules of search.py."""

import sqlite3
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd_viewer import library
from lbd_viewer.library import LibraryIndex


def index_of(tmp_path, roots, read=True):
    return LibraryIndex(tmp_path / "db", lambda: [str(r) for r in roots], lambda: read)


def _file(path: Path, title="", meta=None, values=("signal",), axis=("time", "s", "Time"), **kw) -> Path:
    d = lbd.Dataset(title=title, **kw)
    d.add_axis(axis[0], np.linspace(0, 1, 5), unit=axis[1], label=axis[2])
    for v in values:
        d.add_value(v, np.zeros(5), axes=axis[0], unit="V", label=v.capitalize())
    d.meta = meta or {}
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(path)
    return path


# ---- B2: the index tables --------------------------------------------------------------------

def test_values_axes_and_metadata_have_their_own_tables(tmp_path):
    root = tmp_path / "data"
    f = _file(root / "a.lbd", "A", meta={"sample": "R7", "fridge": {"T_mxc": "12 mK", "T_mK": 12.0},
                                          "averages": 4, "tags": ["x", "y"], "power_dBm": -30.0})
    ix = index_of(tmp_path, [root])
    ix.scan()
    db = ix._connect()
    assert db.execute("PRAGMA user_version").fetchone()[0] == 5
    items = db.execute("SELECT kind, name, label, unit FROM items WHERE path = ? ORDER BY kind", (str(f),)).fetchall()
    assert items == [("axis", "time", "Time", "s"), ("value", "signal", "Signal", "V")]
    meta = {r[0]: r[1:] for r in db.execute("SELECT key, text, number, unit, base, scaled FROM meta WHERE path = ?",
                                            (str(f),))}
    assert meta["sample"] == ("R7", None, "", "", None)
    assert meta["fridge.T_mxc"] == ("12 mK", 12.0, "mK", "K", 0.012)       # the unit as the file states it
    assert meta["fridge.T_mK"] == ("12.0", 12.0, "", "", 12.0)             # never from the key's name
    assert meta["power_dBm"][2] == ""
    assert meta["averages"][:2] == ("4", 4.0)
    assert meta["tags"][0] == "x, y"


def test_a_changed_or_removed_file_leaves_no_old_entries(tmp_path):
    root = tmp_path / "data"
    f = _file(root / "a.lbd", meta={"sample": "R7"})
    ix = index_of(tmp_path, [root])
    ix.scan()
    _file(f, meta={"other": 1}, values=("x", "y"))
    ix.scan()
    db = ix._connect()
    assert [k for (k,) in db.execute("SELECT key FROM meta")] == ["other"]
    assert db.execute("SELECT COUNT(*) FROM items WHERE kind = 'value'").fetchone()[0] == 2
    f.unlink()
    ix.scan()
    assert db.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 0


def test_without_reading_details_only_the_name_is_indexed(tmp_path):
    root = tmp_path / "data"
    _file(root / "a.lbd", "A", meta={"sample": "R7"})
    ix = index_of(tmp_path, [root], read=False)
    ix.scan()
    db = ix._connect()
    assert db.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0
    assert db.execute("SELECT read, pieces FROM files").fetchone() == (0, "a.lbd")


def test_an_index_of_schema_4_is_built_again(tmp_path):
    root = tmp_path / "data"
    _file(root / "a.lbd", "A", meta={"sample": "R7"})
    (tmp_path / "db").mkdir()
    old = sqlite3.connect(tmp_path / "db" / library.LIBRARY_FILE)
    old.execute("CREATE TABLE files (path TEXT PRIMARY KEY)")
    old.execute("PRAGMA user_version = 4")
    old.commit()
    old.close()
    ix = index_of(tmp_path, [root])
    ix.scan()
    assert ix.list()["total"] == 1
    assert ix._connect().execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 1


def test_pieces_keep_their_case_one_per_line(tmp_path):
    root = tmp_path / "data"
    f = _file(root / "Run_03.lbd", "T1 Fit", meta={"sample": "A12"})
    ix = index_of(tmp_path, [root])
    ix.scan()
    pieces = ix._connect().execute("SELECT pieces FROM files WHERE path = ?", (str(f),)).fetchone()[0].split("\n")
    assert "T1 Fit" in pieces and "Run_03.lbd" in pieces and "sample" in pieces and "A12" in pieces
