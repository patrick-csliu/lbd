"""Renaming a preset on the server (plan 23 decision 11, F-703, F-707): the default moves with it,
the preset remembers its old names, and Files using it… lists the files saved with them."""

import lbd

from test_style_users import saved_with, wait_listed


def test_renaming_the_default_keeps_it_the_default(client):
    """F-703: renaming the default made `default` the default style."""
    client.put("/api/styles/paper", json={"preset": {"figure": {"width_mm": 90}}}).raise_for_status()
    client.put("/api/settings", json={"default_style": "paper"}).raise_for_status()
    r = client.post("/api/styles/paper/rename", json={"name": "paper2"})
    assert r.status_code == 200, r.text
    styles = {s["name"]: s for s in r.json()}
    assert "paper" not in styles and styles["paper2"]["default"]
    s = client.get("/api/styles/paper2").json()
    assert s["renamed_from"] == ["paper"] and s["resolved"]["figure"]["width_mm"] == 90


def test_rename_refusals(client):
    client.put("/api/styles/a", json={"preset": {}}).raise_for_status()
    client.put("/api/styles/b", json={"preset": {}}).raise_for_status()
    assert client.post("/api/styles/a/rename", json={"name": "B"}).status_code == 400
    assert client.post("/api/styles/nope/rename", json={"name": "c"}).status_code == 404
    assert client.post("/api/styles/default/rename", json={"name": "c"}).status_code == 400
    assert client.post("/api/styles/a/rename", json={"name": "../x"}).status_code == 400


def test_files_saved_with_an_old_name_are_listed_and_updated_to_the_new(client, data_dir):
    """F-707: after Rename, Files using it… of the new name lists the files saved with the old one."""
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    a = data_dir / "curve.lbd"
    saved_with(client, a, "talk")
    wait_listed(client, "talk", 1)
    client.post("/api/styles/talk/rename", json={"name": "slides"}).raise_for_status()
    files = client.get("/api/styles/slides/files").json()["files"]
    assert [f["name"] for f in files] == ["curve.lbd"] and files[0]["style_name"] == "talk"
    r = client.post("/api/styles/slides/files", json={"paths": [str(a)]}).json()
    assert len(r["updated"]) == 1, r
    assert lbd.load(a).style_name == "slides"


def test_a_file_saved_with_another_preset_since_is_not_updated(client, data_dir):
    """Decision 11 / I5: the page's list may be outdated; a file saved with another preset is skipped."""
    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    client.put("/api/styles/other", json={"preset": {}}).raise_for_status()
    a = data_dir / "curve.lbd"
    saved_with(client, a, "other")
    r = client.post("/api/styles/talk/files", json={"paths": [str(a)]}).json()
    assert r["updated"] == [] and "saved with 'other'" in r["skipped"][0]["reason"]
    assert lbd.load(a).style_name == "other"
