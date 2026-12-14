"""Earlier versions (plan 39 step 6): what LBD Viewer replaced or removed in a data file is kept on this computer and can be brought
back; kept only when the change was made, at most so many, never the measured data."""

import h5py
import lbd
import numpy as np
import pytest

from lbd_viewer import earlier, files, kept


@pytest.fixture
def one(client, data_dir):
    """A file with a view, metadata and a plugin's results, in a viewer that keeps earlier versions."""
    d = lbd.Dataset(title="one")
    d.add_axis("x", np.arange(20.0), unit="Hz")
    d.add_value("y", np.arange(20.0), axes="x", unit="V")
    d.meta["T"] = 1.5
    d.plot = {"kind": "curve", "x": "x", "values": ["y"]}
    p = d.save(data_dir / "earlier.lbd")

    def results(f):
        part = f.require_group("plugins/some-plugin")
        part.attrs["plugin"] = "some-plugin"
        part.attrs["version"] = "1.0"
        g = part.create_group("y_along_x")
        g.attrs["label"] = "Baseline of y"
        g.create_dataset("level", data=3.5)
    files.edit_data_file(p, results)
    client.app.state.lbd.library.scan()
    return p


def versions(client, p):
    return client.get("/api/file/earlier", params={"path": str(p)}).json()["versions"]


def back(client, p, v):
    r = client.post("/api/file/earlier/back", json={"path": str(p), "number": v["number"]})
    assert r.status_code == 200, r.text
    return r.json()["versions"]


def test_a_view_saved_over_another_is_brought_back_and_that_can_be_undone(client, one):
    assert versions(client, one) == []
    first = lbd.info(one).plot
    r = client.put("/api/file/plot", json={"path": str(one), "spec": {"kind": "curve", "x": "x", "values": ["y"], "axes": {"title": "second"}}})
    assert r.status_code == 200, r.text
    (v,) = versions(client, one)
    assert (v["title"], v["text"], v["done"]) == ("Saved view", "curve, y", "Save view")
    after = back(client, one, v)
    assert lbd.info(one).plot == first
    assert len(after) == 2 and after[0]["done"] == "an earlier version brought back"
    back(client, one, after[0])
    assert lbd.info(one).plot["axes"]["title"] == "second"


def test_results_removed_come_back_whole_also_when_they_were_the_only_ones(client, one):
    data = lbd.load(one)["y"].data
    r = client.post("/api/file/plugin-parts/remove", json={"path": str(one), "plugin": "some-plugin", "group": "y_along_x"})
    assert r.status_code == 200, r.text
    with h5py.File(one) as f:
        assert "plugins" not in f
    (v,) = versions(client, one)
    assert (v["title"], v["text"], v["done"]) == ("Results", "Baseline of y", "removed")
    back(client, one, v)
    with h5py.File(one) as f:
        assert f["plugins/some-plugin/y_along_x/level"][()] == 3.5 and f["plugins/some-plugin"].attrs["version"] == "1.0"
    assert np.array_equal(lbd.load(one)["y"].data, data)


def test_labels_changed_several_times_in_a_row_are_one_earlier_version(client, one):
    def change(**c):
        r = client.post("/api/library/labels", json={"paths": [str(one)], **c})
        assert r.status_code == 200, r.text
    change(add_tags=["good", "cold"], comment="first")
    assert versions(client, one) == []                                   # there were none before
    change(remove_tags=["cold"])
    change(comment="second")
    (v,) = versions(client, one)
    assert v["title"] == "Labels" and v["text"] == "cold, good, “first”"
    back(client, one, v)
    row = client.app.state.lbd.library.list(paths=[str(one.resolve())])["rows"][0]
    assert row["tags"] == ["cold", "good"] and row["comment"] == "first"


def test_nothing_is_kept_of_a_change_that_wasnt_made_or_replaced_nothing(client, one):
    def refuse(f):
        del f["plot"]
        raise ValueError("no")
    with pytest.raises(ValueError):
        files.edit_data_file(one, refuse, done="x")
    files.edit_data_file(one, lambda f: f["plugins/some-plugin"].create_group("new").attrs.__setitem__("label", "n"), done="x")
    files.edit_data_file(one, lambda f: f["plot"].attrs.__setitem__("spec", "{}"))                 # LBD's own: no `done`
    assert versions(client, one) == []


def test_they_follow_a_rename_and_are_the_files_not_its_names(client, one):
    files.edit_data_file(one, lambda f: f["meta"].attrs.__setitem__("T", 2.0), done="metadata changed")
    new = client.post("/api/file/rename", json={"path": str(one), "name": "renamed.lbd"}).json()["path"]
    (v,) = versions(client, new)
    assert v["title"] == "Metadata" and v["text"] == "1 entry: T"
    back(client, new, v)
    assert lbd.load(new).meta["T"] == 1.5


def test_only_the_newest_are_kept(tmp_path, monkeypatch):
    k = kept.Kept(tmp_path)
    for i in range(30):
        k.put_versions("a.lbd", "id1", "x", [("meta", "", str(i), b"0" * 100)])
    k.put_versions("b.lbd", "id2", "x", [("meta", "", "other", b"0" * 100)])
    assert [v["text"] for v in k.versions("a.lbd", "id1")] == [str(i) for i in range(29, 9, -1)]
    monkeypatch.setattr(kept, "VERSIONS_BYTES", 1000)
    k.put_versions("b.lbd", "id2", "x", [("meta", "", "newest", b"0" * 100)])
    assert len(k.versions("a.lbd", "id1")) + len(k.versions("b.lbd", "id2")) == 10
    assert k.version("a.lbd", "id1", k.versions("b.lbd", "id2")[0]["number"]) is None    # (another file's isn't given)
    k.close()


def test_a_large_part_isnt_kept(client, one, monkeypatch):
    monkeypatch.setattr(earlier, "MOST", 4)
    files.edit_data_file(one, lambda f: f["plugins/some-plugin"].__delitem__("y_along_x"), done="x")
    assert versions(client, one) == []
