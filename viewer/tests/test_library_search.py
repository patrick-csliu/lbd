"""The Library's search over the index (plan 22): the index tables for the fields (schema 5) and
the search text turned into SQL (library.py), with the rules of search.py."""

import sqlite3
from datetime import datetime, timedelta, timezone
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
    d.save(path, overwrite=True)
    return path


# ---- B2: the index tables --------------------------------------------------------------------

def test_values_axes_and_metadata_have_their_own_tables(tmp_path):
    root = tmp_path / "data"
    f = _file(root / "a.lbd", "A", meta={"sample": "R7", "fridge": {"T_mxc": "12 mK", "T_mK": 12.0},
                                          "averages": 4, "tags": ["x", "y"], "power_dBm": -30.0})
    ix = index_of(tmp_path, [root])
    ix.scan()
    db = ix._connect()
    assert db.execute("PRAGMA user_version").fetchone()[0] == library.SCHEMA_VERSION == 10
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


# ---- B3: the search text as SQL --------------------------------------------------------------

@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    """A small library with one file per case, labelled: ({short name: path}, the index, root)."""
    from lbd_viewer import library_labels

    tmp = tmp_path_factory.mktemp("search")
    root = tmp / "data"
    z = timezone(timedelta(hours=1))
    files = {
        "rabi": _file(root / "2026" / "rabi_03.lbd", "Rabi amplitude", values=("I", "Q"), axis=("amp", "V", "Drive"),
                      meta={"sample": "A12", "fridge": {"T_mxc": "12 mK"}, "run id": 42},
                      description="cool down done", created=datetime(2026, 3, 14, 9, 30, tzinfo=z)),
        "ramsey": _file(root / "2026" / "ramsey_04.lbd", "Ramsey", values=("P1",), axis=("delay", "s", "Delay"),
                        meta={"sample": "A13", "fridge": {"T_mxc": "0.012 K"}, "when": "2026-01-20"},
                        description="cooldown repeat", created=datetime(2026, 1, 20, 12, 0, tzinfo=z)),
        "warm": _file(root / "2025" / "warm snapshot.lbd", "Warm check", values=("power",), axis=("time", "s", "Time"),
                      meta={"fridge": {"T_mxc": "50 mK"}, "level": "-30 dBm", "plain": 12},
                      created=datetime(2025, 12, 31, 23, 0, tzinfo=z)),
        "shot": _file(root / "2025" / "big_shot.lbd", "Shot noise", values=("noise",),
                      axis=("freq", "GHz", "Frequency"), meta={"fridge": {"T_mxc": "about 50 mK"}, "note": "x"},
                      created=datetime(2025, 6, 2, 10, 0, tzinfo=z)),
    }
    ix = index_of(tmp, [root])
    ix.scan()
    p = {k: str(v.resolve()) for k, v in files.items()}
    library_labels.set_labels(ix, [p["rabi"]], {"star": True, "project": "Qubit A", "add_tags": ["paper", "to check"],
                                                "add_users": ["alex"], "comment": "nice fringes"})
    library_labels.set_labels(ix, [p["ramsey"]], {"project": "Qubit A/fit", "add_tags": ["draft"], "add_users": ["bo"]})
    library_labels.set_labels(ix, [p["warm"]], {"add_tags": ["newspaper"]})
    ix.scan()
    yield p, ix, root
    ix.close()


def found(lab, q, **kw):
    p, ix, _ = lab
    names = {v: k for k, v in p.items()}
    out = ix.list(q=q, limit=1000, **kw)
    return {names[r["path"]] for r in out["rows"]}


ALL = {"rabi", "ramsey", "warm", "shot"}


@pytest.mark.parametrize("q, want", [
    ("", ALL),
    ("rabi", {"rabi"}), ("ra", {"rabi", "ramsey"}), ("-rabi", {"ramsey", "warm", "shot"}),
    ("NOT rabi", {"ramsey", "warm", "shot"}),
    ("rabi OR shot", {"rabi", "shot", "warm"}), ("(rabi OR shot) -noise", {"rabi", "warm"}), ("rabi or shot", set()),
    ('"cool down"', {"rabi"}), ("cool", {"rabi", "ramsey"}), ('"cool"', {"rabi"}),
    ("name:rabi_03", {"rabi"}), ("name:ram", {"ramsey"}), ("title:warm", {"warm"}), ('title:"shot noise"', {"shot"}),
    ("description:repeat", {"ramsey"}), ("desc:cool", {"rabi", "ramsey"}), ("folder:2025", {"warm", "shot"}),
    ("value:power", {"warm"}), ("value:p1", {"ramsey"}), ("axis:delay", {"ramsey"}), ("axis:drive", {"rabi"}),
    ("value:power -axis:time", set()), ("unit:GHz", {"shot"}), ("meta:sample", {"rabi", "ramsey"}),
    ("meta:a13", {"ramsey"}), ("meta.sample:A12", {"rabi"}), ('meta."run id":42', {"rabi"}),
    ("project:qubit", {"rabi", "ramsey"}), ('project:"Qubit A"', {"rabi", "ramsey"}), ('project:"qubit a/fit"', {"ramsey"}),
    ("tag:paper", {"rabi", "warm"}), ('tag:"paper"', {"rabi"}), ("tag:paper,draft", {"rabi", "ramsey", "warm"}),
    ("tag:paper tag:draft", set()), ('tag:"to check"', {"rabi"}), ("-user:alex", {"ramsey", "warm", "shot"}),
    ("user:alex,bo", {"rabi", "ramsey"}), ("comment:fringes", {"rabi"}),
    ("is:starred", {"rabi"}), ("-is:starred", {"ramsey", "warm", "shot"}), ("has:tag", {"rabi", "ramsey", "warm"}),
    ("no:tag", {"shot"}), ("has:comment", {"rabi"}), ("no:project", {"warm", "shot"}),
    ("has:labels", {"rabi", "ramsey", "warm"}), ("has:user,comment", {"rabi", "ramsey"}),
    ("has:description", {"rabi", "ramsey"}), ("has:view", set()), ("is:damaged", set()), ("is:unread", set()),
    ("is:measuring", set()), ("is:copy", set()), ("is:conflict", set()),
    ("date:2026", {"rabi", "ramsey"}), ("date:2026-03", {"rabi"}), ("date:2026-03-14", {"rabi"}),
    ("date:>=2026-01-20", {"rabi", "ramsey"}), ("date:>2026-01-20", {"rabi"}), ("date:<2026", {"warm", "shot"}),
    ("date:<=2025-06-02", {"shot"}), ("date:2025-07..2026-01", {"warm", "ramsey"}), ("date:2026..*", {"rabi", "ramsey"}),
    ("date:2026-03-14T09:30+01:00", {"rabi"}), ("date:>=2026-03-14T09:30:00+01:00", {"rabi"}),
    ("date:>2026-03-14T09:30:00+01:00", set()),
    ("points:5", ALL), ("points:>5", set()), ("points:1..5", ALL), ("points:*..4", set()),
    ("size:>1GB", set()), ("size:<1GB", ALL),
    (r"name:/^r.*_0[3-4]\.lbd$/", {"rabi", "ramsey"}), (r"name:/shot\.lbd$/", {"warm", "shot"}),
    (r"name:/_shot\.lbd$/", {"shot"}),
    # F-024: a name pattern is also tried on the name without .lbd
    ("name:/shot$/", {"warm", "shot"}), ("name:/^big_shot$/", {"shot"}), ("/_04$/", {"ramsey"}),
    ("-name:/3$/", {"ramsey", "warm", "shot"}),
    # F-501: * alone: the file has this entry
    ("meta.sample:*", {"rabi", "ramsey"}), ("meta.note:zzz,*", {"shot"}), ("-meta.when:*", {"rabi", "warm", "shot"}),
    ("meta.plain:*..*", {"warm"}), ("meta.when:2026-01..*", {"ramsey"}),
    # F-511: nested keys as written, and a phrase's spaces at its ends
    ("fridge.t_mxc", ALL), ('"fridge.T_mxc"', ALL), ('" Ramsey"', {"ramsey"}), ('title:"Ramsey "', {"ramsey"}),
    ("-name:/snapshot/", {"rabi", "ramsey", "shot"}), ("/^ramsey$/", {"ramsey"}), ("/(?-i)^Ramsey$/", {"ramsey"}),
    ("/(?-i)^ramsey$/", set()), ("value:/^[IQ]$/", {"rabi"}), ("meta.sample:/^A1[0-2]$/", {"rabi"}),
    ("rabi OR /^warm/", {"rabi", "warm"}), ("tag:/^to /", {"rabi"}),
])
def test_each_rule_and_field(lab, q, want):
    assert found(lab, q) == want, q


@pytest.mark.parametrize("q, want", [
    ("meta.fridge.T_mxc:<50mK", {"rabi", "ramsey"}),            # 12 mK, 0.012 K; not 50 mK, not "about 50 mK"
    ("meta.fridge.T_mxc:<=50mK", {"rabi", "ramsey", "warm"}),
    ("meta.fridge.T_mxc:12mK", {"rabi", "ramsey"}), ("meta.fridge.T_mxc:0.012K", {"rabi", "ramsey"}),
    ("meta.fridge.T_mxc:>0.02K", {"warm"}), ("meta.fridge.T_mxc:10..20mK", {"rabi", "ramsey"}),
    ("meta.fridge.T_mxc:<50", {"rabi", "ramsey"}),               # plain numbers: 12 and 0.012 (not 50)
    ("meta.fridge.T_mxc:<50dBm", set()),                         # another unit
    ("meta.level:<-20dBm", {"warm"}), ("meta.level:<-20mW", set()),
    ("meta.plain:<50mK", set()), ("meta.plain:12", {"warm"}),    # stored without a unit: only without one
    ('meta.fridge.T_mxc:"50 mK"', {"warm", "shot"}),             # quoted: text, whole words
    ("meta.fridge.T_mxc:about", {"shot"}),
    ("meta.when:>2026-01-01", {"ramsey"}), ("meta.when:2026-01", {"ramsey"}), ("meta.when:<2026-01-20", set()),
])
def test_numbers_with_units(lab, q, want):
    assert found(lab, q) == want, q


def test_a_mistake_is_searched_as_text_and_said(lab):
    p, ix, _ = lab
    out = ix.list(q="valu:power rabi")
    assert out["total"] == 0 and out["problems"][0]["message"].startswith("no field 'valu'")
    assert ix.list(q="points:many")["problems"][0]["as_text"]
    assert ix.list(q="rabi")["problems"] == []


def notes(lab, q):
    _, ix, _ = lab
    return [p["message"] for p in ix.list(q=q)["problems"]]


def test_a_unit_no_entry_has_is_said(lab):
    """F-025: a comparison with a unit that finds nothing says why when the key's entries have no
    unit, or other units; not when the entries simply don't match."""
    assert notes(lab, "meta.plain:<50mK") == [
        "meta.plain: no entry has a unit (as the file states it): leave out mK to compare plain numbers"]
    assert notes(lab, "meta.fridge.T_mxc:<50dBm") == [
        "meta.fridge.T_mxc: no entry is in dBm (they are in K): use a unit that compares with K"]
    assert notes(lab, "meta.nothing:<5mK") == ["meta.nothing: no file has this entry"]
    assert notes(lab, "meta.fridge.T_mxc:<1mK") == []                  # in K, none that small: no note
    assert notes(lab, "meta.fridge.T_mxc:<50mK") == []
    _, ix, _ = lab
    assert ix.index_problems("meta.plain:<50mK")[0]["as_text"] is False   # /parse says it too


def test_an_id_by_its_whole_its_end_or_a_start_shared_by_several(lab):
    """F-505: ids are UUID v7, whose first 12 digits are the time: a start of 8 often names
    several files; the end names one. A start shared by several ids says so."""
    p, ix, _ = lab
    ident = ix.row(p["rabi"])["id"]
    assert found(lab, f"id:{ident}") == {"rabi"} and found(lab, ident) == {"rabi"}
    assert found(lab, f"id:{ident[-12:]}") == {"rabi"} and found(lab, ident[-12:]) == {"rabi"}
    start = ident[:8]
    assert found(lab, f"id:{start}") == ALL                             # written within a minute
    assert notes(lab, f"id:{start}") == [f"4 files have an id starting with {start}: type more of it, "
                                         "or the id's end (its last 12 characters)"]
    assert notes(lab, ident) == [] and notes(lab, f"id:{ident[-12:]}") == []


def test_the_old_parameters_still_work_and_join_the_text(lab):
    p, ix, root = lab
    assert found(lab, "", tags=["paper"]) == {"rabi"}                    # a tick: that label, not "newspaper"
    assert found(lab, "", project="Qubit A") == {"rabi", "ramsey"}
    assert found(lab, "ramsey", project="Qubit A") == {"ramsey"}
    assert found(lab, "", users=["alex", "bo"], starred=True) == {"rabi"}
    assert found(lab, "", date="2025") == {"warm", "shot"}
    assert found(lab, "", folder=str(root / "2025")) == {"warm", "shot"}
    assert found(lab, f'in:"{(root / "2025").as_posix()}"') == {"warm", "shot"}
    assert found(lab, f'-in:"{(root / "2025").as_posix()}"') == {"rabi", "ramsey"}


def test_facet_counts_leave_out_their_own_field(lab):
    p, ix, _ = lab
    f = ix.facets(q="tag:draft date:2026-03")
    # the tags box: every file of March 2026 (not only the draft ones); the dates: every draft one
    assert {t["label"]: t["count"] for t in f["tags"]} == {"paper": 1, "to check": 1}
    assert f["dates"] == {"2026": {"01": {"20": 1}}}
    assert ix.facets(q="is:starred")["starred"] == 1 and ix.facets(q="is:starred tag:draft")["starred"] == 0
    assert ix.facets(q="-tag:paper")["tags"] == ix.facets()["tags"]      # a part of its own box: left out too
    # inside OR it isn't the box's own part: it narrows every box
    assert sum(t["count"] for t in ix.facets(q="(tag:draft OR rabi)")["tags"]) == 3


def test_in_with_a_relative_path_is_said(lab):
    """F-515: in: takes a full path; a relative one finds nothing, with a note."""
    _, ix, root = lab
    assert found(lab, "in:2025") == set()
    assert notes(lab, "in:2025") == ["in: takes a full path (a click on a folder in Folders writes it); "
                                     "folder: finds any part of a folder's path"]
    assert notes(lab, f'in:"{(root / "2025").as_posix()}"') == []


def test_a_label_the_search_names_stays_in_its_box(lab):
    """F-508: tag:"paper" with a part that finds no file: paper is still in the Tags box (0), so
    it can be unticked there; crossed out too."""
    _, ix, _ = lab
    for q in ('tag:"paper" title:nothing', '-tag:"paper" title:nothing', 'project:"Qubit A" user:"alex" title:nothing'):
        f = ix.facets(q=q)
        names = {k: {t["label"]: t["count"] for t in f[k]} for k in ("tags", "projects", "users")}
        if "tag" in q:
            assert names["tags"] == {"paper": 0}, q
        else:
            assert names["projects"] == {"Qubit A": 0} and names["users"] == {"alex": 0}


def test_a_slow_pattern_stops_and_says_how_many_files_were_not_checked(lab):
    p, ix, _ = lab
    ix.pattern_seconds = -1.0                           # the time is up before the first file
    try:
        out = ix.list(q="/a/")
    finally:
        ix.pattern_seconds = library.PATTERN_SECONDS
    assert out["total"] == 0
    assert out["problems"] == [{"start": 0, "end": 0, "as_text": False, "message":
                                "the pattern took too long: 4 files not checked (the list shows what it found; "
                                "narrow the search with other parts first)"}]
    assert ix.list(q="/a/")["problems"] == []


def test_patterns_run_after_the_other_parts(lab):
    p, ix, _ = lab
    assert found(lab, "/a/ name:ramsey") == {"ramsey"}
    assert ix.last_pattern_checks == 1                  # tried on ramsey only (one piece of SQL)
    assert found(lab, "(/^ramsey$/ OR rabi) -tag:draft") == {"rabi"}
    assert found(lab, "-/^ramsey$/") == ALL - {"ramsey"}


def test_a_slow_pattern_is_stopped_and_the_viewer_answers_meanwhile(tmp_path):
    """F-502: a pattern in one long match (catastrophic backtracking) is stopped at its time limit,
    in a worker, and other searches answer while it runs."""
    import threading
    import time

    root = tmp_path / "data"
    _file(root / ("a" * 30 + ".lbd"), "slow name")
    _file(root / "plain.lbd", "plain")
    ix = index_of(tmp_path, [root])
    ix.scan()
    ix.list(q="/warm the worker up/")
    out = {}

    def slow():
        t0 = time.monotonic()
        out["slow"] = ix.list(q="name:/(a+)+b/")
        out["slow_s"] = time.monotonic() - t0

    th = threading.Thread(target=slow)
    th.start()
    time.sleep(0.5)
    t0 = time.monotonic()
    assert ix.list(q="plain")["total"] == 1 and ix.facets(q="plain")["total"] == 2
    meanwhile = time.monotonic() - t0
    th.join(30)
    assert meanwhile < 1.0, meanwhile                   # not held up by the slow pattern
    assert out["slow_s"] < library.PATTERN_SECONDS + library.PATTERN_GRACE + 1.5, out["slow_s"]
    assert out["slow"]["total"] == 0
    assert out["slow"]["problems"][-1]["message"].startswith("the pattern took too long: 2 files not checked")
    assert ix.list(q="name:/^plain/")["total"] == 1      # the worker was replaced: patterns work again
