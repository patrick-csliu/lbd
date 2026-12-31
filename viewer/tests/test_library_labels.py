"""Labels in the Library (library_labels.py, plan 8b): set on many files, shared by identical
copies, kept apart for copies in conflict, followed when files are renamed or moved outside LBD,
listed as missing otherwise; filters, search and the actions that change identities."""

import json
import os
import shutil
from pathlib import Path

import h5py
import pytest

import lbd
from lbd_viewer import labels, library_labels as ll
from lbd_viewer.library import LibraryIndex


def make(folder: Path, name: str, title: str = "t", created: str = "2026-10-29T10:00:00+08:00", ident: bool = True):
    folder.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title=title, created=created)
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    d.save(folder / name)
    if not ident:                                                    # as an older file
        with h5py.File(folder / name, "a") as f:
            del f.attrs["id"]
    return folder / name


@pytest.fixture()
def lib(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    make(a, "one.lbd", "One")
    make(a, "two.lbd", "Two", "2026-10-28T10:00:00+08:00")
    make(b, "three.lbd", "Three", "2026-10-27T10:00:00+08:00")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a), str(b)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    return ix, a, b


def row(ix, name):
    return next(r for r in ix.list(limit=1000)["rows"] if r["name"] == name)


def test_labels_set_on_several_files_are_listed_filtered_and_searched(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd"), str(b / "three.lbd")],
                  {"star": True, "project": "Qubit A/Device 3", "add_tags": ["flux/bias"], "add_users": ["Lab/Patrick"],
                   "comment": "good one"})
    one = row(ix, "one.lbd")
    assert one["star"] and one["project"] == "Qubit A/Device 3" and one["tags"] == ["flux/bias"] and one["comment"] == "good one"
    assert ix.list(project="Qubit A")["total"] == 2                  # a parent includes its children
    assert ix.list(tags=["flux"])["total"] == 2 and ix.list(tags=["flu"])["total"] == 0
    assert ix.list(users=["Lab/Patrick", "nobody"])["total"] == 2     # OR within a box
    assert ix.list(starred=True, project="Qubit A/Device 3", tags=["flux/bias"])["total"] == 2   # AND across
    assert ix.list(q="good one")["total"] == 2                        # labels are searched
    f = ix.facets()
    assert f["starred"] == 2 and f["projects"][0]["label"] == "Qubit A" and f["projects"][0]["children"][0]["count"] == 2
    assert json.loads((a / labels.SIDECAR).read_text())["files"][0]["id"] == lbd.info(a / "one.lbd").id


def test_identical_copies_share_labels_and_conflicts_dont(lib, tmp_path):
    ix, a, b = lib
    shutil.copy2(a / "one.lbd", b / "one.lbd")                       # a backup in the other folder
    ix.scan()
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_tags": ["shared"]})
    rows = [r for r in ix.list(limit=1000)["rows"] if r["name"] == "one.lbd"]
    assert [r["tags"] for r in rows] == [["shared"], ["shared"]]
    assert (b / labels.SIDECAR).exists()                              # written next to the copy too
    r = lbd.load(b / "one.lbd")
    r.description = "edited after copying"
    r.save(b / "one.lbd")                                             # now they differ: a conflict
    ix.scan()
    ll.set_labels(ix, [str(b / "one.lbd")], {"add_tags": ["only here"]})
    tags = {r["path"]: r["tags"] for r in ix.list(limit=1000)["rows"] if r["name"] == "one.lbd"}
    assert tags[str((a / "one.lbd").resolve())] == ["shared"]          # not synced while in conflict
    assert sorted(tags[str((b / "one.lbd").resolve())]) == ["only here", "shared"]


def test_resolving_a_conflict(lib):
    ix, a, b = lib
    shutil.copy2(a / "one.lbd", b / "one.lbd")
    r = lbd.load(b / "one.lbd")
    r.description = "changed"
    r.save(b / "one.lbd")
    ix.scan()
    assert row(ix, "one.lbd")["conflict"]
    ll.same_measurement(ix, str(b / "one.lbd"))                       # "they are the same measurement"
    assert not any(r["conflict"] for r in ix.list(limit=1000)["rows"])
    r.description = "changed again"
    r.save(b / "one.lbd")                                             # a new change: asked again
    ix.scan()
    assert any(r["conflict"] for r in ix.list(limit=1000)["rows"])
    old = lbd.info(b / "one.lbd").id
    ll.new_measurement(ix, str(b / "one.lbd"))                        # "make this a new measurement"
    info = lbd.info(b / "one.lbd")
    assert info.id != old and info.parent_id == old and lbd.info(a / "one.lbd").id == old
    assert not any(r["conflict"] for r in ix.list(limit=1000)["rows"])


def test_new_measurement_refuses_a_file_changed_meanwhile(lib):
    ix, a, b = lib
    d = lbd.load(a / "one.lbd")
    d.description = "changed after the list was read"
    d.save(a / "one.lbd")
    with pytest.raises(labels.LabelsError, match="changed since it was shown"):
        ll.new_measurement(ix, str(a / "one.lbd"))


def test_duplicate_as_new_measurement(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd")], {"star": True})
    before = (a / "one.lbd").read_bytes()
    path, _ = ll.duplicate(ix, str(a / "one.lbd"))
    assert Path(path).name == "one (copy).lbd" and (a / "one.lbd").read_bytes() == before   # original untouched
    copy = lbd.info(path)
    assert copy.parent_id == lbd.info(a / "one.lbd").id and copy.id != copy.parent_id
    assert row(ix, "one (copy).lbd")["star"]
    path2, _ = ll.duplicate(ix, str(a / "one.lbd"))
    assert Path(path2).name == "one (copy 2).lbd"                     # never replaces a file


def test_duplicate_waits_while_the_library_reads_the_new_copy(lib, monkeypatch):
    """Linux, macOS: the Library may read the new copy as soon as it appears; HDF5 then refuses
    to change it in the same program ("already open for read-only"), so Duplicate waits."""
    ix, a, b = lib
    real, refused = h5py.File, []

    def busy_once(path, mode="r", *args, **kwargs):
        if mode == "r+" and not refused:
            refused.append(path)
            raise OSError("Unable to synchronously open file (file is already open for read-only)")
        return real(path, mode, *args, **kwargs)

    monkeypatch.setattr(ll.h5py, "File", busy_once)
    path, _ = ll.duplicate(ix, str(a / "one.lbd"))
    assert refused and lbd.info(path).parent_id == lbd.info(a / "one.lbd").id


def test_labels_follow_files_renamed_or_moved_outside_lbd(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_tags": ["moved with it"]})
    os.replace(a / "one.lbd", b / "renamed.lbd")                     # Explorer: rename and move
    ix.scan()
    assert row(ix, "renamed.lbd")["tags"] == ["moved with it"]
    assert json.loads((b / labels.SIDECAR).read_text())["files"][0]["name"] == "renamed.lbd"
    assert not (a / labels.SIDECAR).exists() or not json.loads((a / labels.SIDECAR).read_text())["files"]


def test_files_without_id_are_followed_then_listed_as_missing(tmp_path):
    a = tmp_path / "A"
    make(a, "old.lbd", "Old", ident=False)
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    ll.set_labels(ix, [str(a / "old.lbd")], {"add_tags": ["no id"]})
    os.replace(a / "old.lbd", a / "older.lbd")                       # same drive: the file system's id
    ix.scan()
    assert row(ix, "older.lbd")["tags"] == ["no id"]
    (a / "older.lbd").unlink()
    ix.scan()
    assert len(ix.missing) == 1 and ix.missing[0]["tags"] == ["no id"] and ix.facets()["missing"] == 1
    make(a, "found.lbd", "Elsewhere", "2020-01-01T00:00:00+00:00", ident=False)
    ix.scan()
    ll.resolve_missing(ix, ix.missing[0], str(a / "found.lbd"))      # pointed to a file
    assert row(ix, "found.lbd")["tags"] == ["no id"] and ix.missing == []


def test_a_file_that_lost_its_id_keeps_its_labels(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_tags": ["kept"]})
    with h5py.File(a / "one.lbd", "a") as f:                         # saved again by an older program
        del f.attrs["id"]
    ix.scan()
    assert row(ix, "one.lbd")["tags"] == ["kept"] and ix.missing == []


def test_give_ids_and_renames_and_trash_in_lbd(tmp_path):
    a = tmp_path / "A"
    make(a, "old.lbd", ident=False)
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    ll.set_labels(ix, [str(a / "old.lbd")], {"star": True})
    ll.give_ids(ix, [str(a / "old.lbd")])
    ident = lbd.info(a / "old.lbd").id
    assert ident and json.loads((a / labels.SIDECAR).read_text())["files"][0]["id"] == ident
    os.replace(a / "old.lbd", a / "new.lbd")
    ll.renamed(ix, str(a / "old.lbd"), str(a / "new.lbd"))
    ix.scan()
    assert row(ix, "new.lbd")["star"]
    ll.trashed(ix, str(a / "new.lbd"), ident)
    assert not (a / labels.SIDECAR).exists()


def test_the_labels_api(client, data_dir, library_files):
    lib = client.app.state.lbd.library
    lib.trash = lambda p: Path(p).unlink()
    lib.scan()
    rows = client.get("/api/library/list", params={"q": "resonator", "limit": 3}).json()["rows"]
    paths = [r["path"] for r in rows]
    r = client.post("/api/library/labels", json={"paths": paths, "star": True, "add_tags": ["api/test"],
                                                 "project": "Qubit A", "add_users": ["Lab/Patrick"]})
    assert r.status_code == 200, r.text
    got = client.get("/api/library/list", params=[("tags", "api"), ("starred", "true"), ("limit", 10)]).json()
    assert got["total"] == 3 and all(x["star"] and x["tags"] == ["api/test"] for x in got["rows"])
    f = client.get("/api/library/facets").json()
    assert f["starred"] == 3 and f["tags"][0]["label"] == "api" and f["projects"][0]["count"] == 3
    assert client.post("/api/library/labels", json={"paths": [paths[0]], "project": ""}).status_code == 200
    assert client.get("/api/library/list", params={"project": "Qubit A"}).json()["total"] == 2   # "" removed it
    assert client.post("/api/library/labels", json={"paths": [paths[0]], "add_tags": ["a//b"]}).status_code == 409
    dup = client.post("/api/library/duplicate", json={"path": paths[1]}).json()
    assert dup["path"].endswith("(copy).lbd") and lbd.info(dup["path"]).parent_id == lbd.info(paths[1]).id
    assert client.get("/api/library/same", params={"path": paths[1]}).json()["others"] == []
    assert client.post("/api/library/resolve", json={"path": paths[1], "action": "nonsense"}).status_code == 400
    assert client.get("/api/library/missing").json() == {"missing": []}
    assert client.get("/api/state").json()["login"]


def tree_labels(nodes):
    out = []
    for n in nodes:
        out.append((n["label"], n["count"]))
        out += tree_labels(n["children"])
    return out


def test_a_label_kept_without_a_file_is_listed_with_none_and_survives_writes(lib):
    ix, a, b = lib
    ll.create_label(ix, "project", "Qubit C/Device 1", str(b))
    assert ("Qubit C/Device 1", 0) in tree_labels(ix.facets()["projects"])
    doc = json.loads((b / labels.SIDECAR).read_text())
    assert doc["labels"]["project"]["Qubit C/Device 1"][2] is True and doc["files"] == []   # kept with no file
    # another edit in that folder keeps it; so does a merge with a sync tool's copy
    ll.set_labels(ix, [str(b / "three.lbd")], {"add_tags": ["x"]})
    assert "Qubit C/Device 1" in labels.kept(labels.read(b))["project"]
    other = {"format": labels.FORMAT, "version": 1, "files": [], "future_key": {"kept": True},
             "labels": {"tags": {"later": [labels.now(), "LAPTOP", True]}}}
    merged = labels.merge_docs(labels.read(b), other)
    assert labels.kept(merged)["tags"] == ["later"] and "Qubit C/Device 1" in labels.kept(merged)["project"]
    assert merged["future_key"] == {"kept": True}                     # a newer writer's key isn't dropped
    with pytest.raises(labels.LabelsError):
        ll.create_label(ix, "colour", "red", str(b))


def test_a_label_is_renamed_moved_and_removed_on_every_file_with_its_children(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd"), str(b / "three.lbd")], {"add_tags": ["flux", "flux/bias"]})
    ll.set_labels(ix, [str(a / "two.lbd")], {"project": "Qubit A/Device 3"})
    ll.create_label(ix, "tags", "flux/new", str(a))
    # the dry run counts the files, and changes nothing
    assert ll.rename_label(ix, "tags", "flux", "flux bias", dry=True)["files"] == 2
    assert row(ix, "one.lbd")["tags"] == ["flux", "flux/bias"]
    r = ll.rename_label(ix, "tags", "flux", "flux bias")
    assert r["files"] == 2
    assert row(ix, "one.lbd")["tags"] == ["flux bias", "flux bias/bias"] and row(ix, "three.lbd")["tags"] == ["flux bias", "flux bias/bias"]
    assert ("flux bias/new", 0) in tree_labels(ix.facets()["tags"])   # a kept label follows too
    # move a project into another group
    ll.rename_label(ix, "project", "Qubit A/Device 3", "Qubit B/Device 3")
    assert row(ix, "two.lbd")["project"] == "Qubit B/Device 3"
    with pytest.raises(labels.LabelsError):                            # not inside itself
        ll.rename_label(ix, "project", "Qubit B", "Qubit B/Device 3/Qubit B")
    # remove a tag and the ones under it from every file
    assert ll.remove_label(ix, "tags", "flux bias", dry=True)["files"] == 2
    ll.remove_label(ix, "tags", "flux bias")
    assert row(ix, "one.lbd")["tags"] == [] and row(ix, "three.lbd")["tags"] == []
    assert not any(label.startswith("flux") for label, _ in tree_labels(ix.facets()["tags"]))


def test_what_removing_a_folder_changes(lib):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_tags": ["only in A", "shared"]})
    ll.set_labels(ix, [str(b / "three.lbd")], {"add_tags": ["shared"], "project": "B project"})
    s = ix.folder_summary(str(a))
    assert s["files"] == 2 and s["labelled"] == 1
    assert s["labels_only_here"] == {"project": [], "users": [], "tags": ["only in A"]}
    assert ix.folder_summary(str(b))["labels_only_here"]["project"] == ["B project"]


def test_the_folder_summary_api(client, data_dir, library_files):
    lib = client.app.state.lbd.library
    lib.scan()
    s = client.get("/api/roots/summary", params={"path": str(data_dir)}).json()
    assert s["files"] == lib.facets()["total"] and s["labelled"] == 0 and s["pages"] == 0 and s["inside"] == []
    assert client.get("/api/roots/summary", params={"path": str(data_dir / "nowhere")}).status_code == 404


# ---- a sync tool's conflict copy of the label file (F-507) -------------------------------------

def test_a_conflict_copy_of_the_label_file_is_shown_at_once_and_its_unknown_keys_kept(lib, tmp_path):
    """The other computer's edits show at once (merged in memory, written at the next edit in that
    folder); the copy's unknown keys in an entry are kept by the merge."""
    ix, a, b = lib
    binned = tmp_path / "bin"
    binned.mkdir()
    ix.trash = lambda p: shutil.move(str(p), binned / p.name)
    ll.set_labels(ix, [str(a / "one.lbd"), str(a / "two.lbd")], {"add_tags": ["base"]})
    side = a / labels.SIDECAR
    other = json.loads(side.read_text("utf-8"))
    later = "2099-01-01T00:00:00.000Z"
    for e in other["files"]:
        if e["name"] == "one.lbd":
            e["tags"].append("from laptop")
            e["changed"]["tags"]["from laptop"] = [later, "LAPTOP", True]
        else:
            e["tags"].remove("base")
            e["changed"]["tags"]["base"] = [later, "LAPTOP", False]
            e["entry_from_laptop"] = 42
    copy = a / ".lbd-library (LAPTOP's conflicted copy 2026-11-23).json"
    copy.write_text(json.dumps(other), "utf-8")
    ix.scan()
    assert sorted(row(ix, "one.lbd")["tags"]) == ["base", "from laptop"] and row(ix, "two.lbd")["tags"] == []
    assert ix.list(q='tag:"from laptop"')["total"] == 1
    assert copy.exists()                                              # nothing written yet
    ll.set_labels(ix, [str(b / "three.lbd")], {"star": True})         # an edit elsewhere: still shown
    assert sorted(row(ix, "one.lbd")["tags"]) == ["base", "from laptop"]
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_users": ["bob"]})   # an edit here: merged and written
    assert not copy.exists() and [p.name for p in binned.iterdir()] == [copy.name]
    entries = {e["name"]: e for e in json.loads(side.read_text("utf-8"))["files"]}
    assert sorted(entries["one.lbd"]["tags"]) == ["base", "from laptop"] and entries["two.lbd"]["tags"] == []
    assert entries["two.lbd"]["entry_from_laptop"] == 42                # an unknown key of the copy's entry


def test_merge_keeps_both_sides_unknown_keys():
    a = labels.new_entry("i", "f.lbd", None)
    b = dict(labels.new_entry("i", "f.lbd", None), only_b={"x": 1})
    a["only_a"] = 1
    merged = labels.merge(a, b)
    assert merged["only_a"] == 1 and merged["only_b"] == {"x": 1}


# ---- a file read again keeps its labels (F-500) and copies share them (F-506) ----------------

@pytest.mark.parametrize("details", [True, False])
def test_a_file_read_again_when_opened_keeps_its_labels(tmp_path, details):
    """Opening a file the index must read again (headers off, as for a cloud folder; or changed by
    a script before the next check) keeps its labels in the list, search and its row (F-500)."""
    a = tmp_path / "A"
    make(a, "one.lbd", "One")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: details)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    ll.set_labels(ix, [str(a / "one.lbd")], {"star": True, "add_tags": ["keep"]})
    if details:                                                       # a script saved it: out of date
        d = lbd.load(a / "one.lbd")
        d.description = "saved by a script"
        d.save(a / "one.lbd")
    ix.file(str(a / "one.lbd"))
    for _ in range(2):                                                # and after the next check
        r = row(ix, "one.lbd")
        assert (r["star"], r["tags"]) == (True, ["keep"])
        assert ix.list(q='tag:"keep"')["total"] == 1
        assert ix.row(str(a / "one.lbd"))["tags"] == ["keep"]
        ix.scan()


def test_a_file_read_again_keeps_its_copies(lib):
    ix, a, b = lib
    shutil.copy2(a / "one.lbd", b / "one.lbd")
    ix.scan()
    ix.file(str(b / "one.lbd"))
    assert [r["copies"] for r in ix.list(limit=1000)["rows"] if r["name"] == "one.lbd"] == [1, 1]


def test_a_copy_saved_in_lbd_stops_sharing_its_original_labels(tmp_path):
    """I13 seed 267: a labelled file copied by hand, then the copy saved in LBD (Save view): now a
    conflict, so the copy no longer shows the original's labels, as a fresh index wouldn't (F-506)."""
    a = tmp_path / "A"
    make(a, "f3.lbd")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    ll.set_labels(ix, [str(a / "f3.lbd")], {"add_users": ["bob"]})
    (a / "x y").mkdir()
    shutil.copy2(a / "f3.lbd", a / "x y" / "f21.lbd")
    ix.scan()
    assert row(ix, "f21.lbd")["users"] == ["bob"]                     # an identical copy shares
    with h5py.File(a / "x y" / "f21.lbd", "a") as f:                 # Save view
        f.attrs["title"] = "changed"
    ix.refresh(str(a / "x y" / "f21.lbd"))
    assert row(ix, "f21.lbd")["users"] == [] and row(ix, "f3.lbd")["users"] == ["bob"]
    fresh = LibraryIndex(tmp_path / "db2", lambda: [str(a)], lambda: True)
    fresh.scan()
    assert row(fresh, "f21.lbd")["users"] == []


def test_labels_follow_the_moved_file_not_another_copy(tmp_path):
    """I13 seed 1125: a labelled file copied, then moved next to its copy: the entry follows the
    moved file, and both identical copies show the labels, as a fresh index does (F-506)."""
    a = tmp_path / "A"
    make(a, "f18.lbd")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: True)
    ix.trash = lambda p: Path(p).unlink()
    ix.scan()
    ll.set_labels(ix, [str(a / "f18.lbd")], {"add_tags": ["t"]})
    (a / "2026").mkdir()
    shutil.copy2(a / "f18.lbd", a / "2026" / "f7.lbd")
    os.replace(a / "f18.lbd", a / "2026" / "f8.lbd")
    ix.scan()
    assert row(ix, "f7.lbd")["tags"] == ["t"] and row(ix, "f8.lbd")["tags"] == ["t"]
    assert [e["name"] for e in json.loads((a / "2026" / labels.SIDECAR).read_text())["files"]] == ["f8.lbd"]
    fresh = LibraryIndex(tmp_path / "db2", lambda: [str(a)], lambda: True)
    fresh.scan()
    assert row(fresh, "f7.lbd")["tags"] == ["t"] and row(fresh, "f8.lbd")["tags"] == ["t"]


# ---- plan 39 ---------------------------------------------------------------------------------------------


def test_recycling_one_of_two_copies_keeps_the_others_labels(lib, tmp_path):
    """Both share one entry in the label file, and it went with the first (G3)."""
    ix, root, _ = lib
    a = root / "one.lbd"
    b = a.with_name("one copy.lbd")
    shutil.copyfile(a, b)
    ix.scan()
    ll.set_labels(ix, [str(a)], {"add_tags": ["both"], "comment": "kept"})
    ident = lbd.info(a).id
    a.unlink()
    ll.trashed(ix, str(a), ident)
    (e,) = [x for x in json.loads((root / labels.SIDECAR).read_text(encoding="utf-8"))["files"] if x["id"] == ident]
    assert e["name"] == b.name and e["tags"] == ["both"] and e["comment"] == "kept"
    ix.scan()
    assert "both" in row(ix, b.name)["tags"]
    b.unlink()
    ll.trashed(ix, str(b), ident)                            # the last one: now it goes
    left = root / labels.SIDECAR
    assert not left.exists() or not json.loads(left.read_text(encoding="utf-8"))["files"]


def test_looking_at_a_label_file_still_being_copied_shows_the_files_labels_and_changes_nothing(lib):
    ix, root, _ = lib
    a = root / "two.lbd"
    lbd.set_labels(a, tags=["in-the-file"])
    ix.scan()
    side = root / labels.SIDECAR
    whole = side.read_bytes()
    side.write_bytes(whole[:30])
    notes = ll.apply(ix)
    assert len([n for n in notes if "may still be writing it" in n]) == 1
    assert not [n for n in ll.apply(ix) if "may still be writing it" in n]        # said once
    assert "in-the-file" in row(ix, a.name)["tags"]
    assert side.read_bytes() == whole[:30] and not list(root.glob("*broken*"))


def test_a_clock_that_is_ahead_is_said_once_with_its_computer(lib):
    ix, root, _ = lib
    a = root / "one.lbd"
    ix.scan()
    ll.set_labels(ix, [str(a)], {"comment": "x"})

    def ahead(doc):
        labels.apply(doc["files"][0], {"star": True}, when="2099-01-01T00:00:00.000Z", by="LAB-PC")
    labels.update(root, ahead)
    said = [n for n in ll.apply(ix) if "The clock of LAB-PC seems to be" in n]
    assert len(said) == 1 and "days ahead" in said[0]
    assert not [n for n in ll.apply(ix) if "LAB-PC" in n]


def test_a_move_whose_new_folder_cant_be_written_keeps_the_labels_and_the_other_moves(lib, monkeypatch):
    ix, a, b = lib
    ll.set_labels(ix, [str(a / "one.lbd")], {"add_tags": ["kept"]})
    ll.set_labels(ix, [str(a / "two.lbd")], {"add_tags": ["goes on"]})
    c = b / "locked"
    c.mkdir()
    os.replace(a / "one.lbd", c / "one.lbd")
    os.replace(a / "two.lbd", b / "two.lbd")
    update = labels.update

    def refuses(folder, *args, **kw):
        if Path(folder) == c:
            raise labels.LabelsError("this folder is read-only")
        return update(folder, *args, **kw)
    with monkeypatch.context() as m:
        m.setattr(labels, "update", refuses)
        ix.scan()
        assert any("one.lbd" in n and "read-only" in n for n in ix.notes)
    assert "kept" in (a / labels.SIDECAR).read_text(encoding="utf-8")       # never in neither folder
    assert row(ix, "two.lbd")["tags"] == ["goes on"]
    ix.scan()                                                                 # writable again: it follows
    assert row(ix, "one.lbd")["tags"] == ["kept"]
    assert "kept" in (c / labels.SIDECAR).read_text(encoding="utf-8")


def test_a_copy_that_cant_be_read_now_is_no_conflict(lib, monkeypatch):
    from lbd_viewer import library

    ix, a, b = lib
    shutil.copy2(a / "one.lbd", b / "one.lbd")
    os.utime(b / "one.lbd", ns=(1, 1_700_000_000_000_000_000))                 # another time: the data is compared
    real = library.data_hash

    def held(path):
        if Path(path).parent == b:
            raise OSError("held by another program")
        return real(path)
    monkeypatch.setattr(library, "data_hash", held)
    ix.scan()
    assert [r["conflict"] for r in ix.list(limit=1000)["rows"] if r["name"] == "one.lbd"] == [False, False]
