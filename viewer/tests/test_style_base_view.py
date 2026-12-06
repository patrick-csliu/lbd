"""The Figure page with a file's complete saved style (plan 20a §11.11): Save view writes the look
as shown, whole; drawing uses it; a preset of the same name that differs here is reported."""

import lbd

MM = 1 / 25.4


def wide(mm, **more):
    """A preset whose figure is `mm` wide (figure.figsize is a pair: the height, 64 mm, is written too)."""
    return {"preset": {"rcparams": {"figure.figsize": [mm * MM, 64 * MM]}, **more}}


def saved_width(p):
    return round(lbd.load(p).style_base["rcparams"]["figure.figsize"][0] / MM, 6)


def width(body):
    return body["size_mm"][0]


def render(client, p, **extra):
    r = client.post("/api/render", json={"path": str(p), **extra})
    r.raise_for_status()
    return r.json()


def test_save_view_writes_the_preset_in_use_whole(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json=wide(160)).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    d = lbd.load(p)
    assert d.style_name == "talk"
    assert d.style_base["lbd_style"] == 4 and saved_width(p) == 160
    assert d.style_base["lbd"]["legend"]["max_entries"] == 6          # complete: LBD's built-in set too
    assert d.style_base["rcparams"]["font.family"] == ["Arial"]


def test_save_view_without_a_preset_saves_the_default_one(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": None}).raise_for_status()
    d = lbd.load(p)
    assert d.style_name == "default" and d.style_base is not None


def test_a_saved_style_draws_the_same_after_the_preset_changes_and_says_how_it_differs(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json=wide(160)).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    body = render(client, p)
    assert width(body) == 160 and body["style_saved"] and body["style_differences"] == []
    client.put("/api/styles/talk", json=wide(120)).raise_for_status()
    body = render(client, p)
    assert width(body) == 160                                   # as saved in the file
    assert [(x["setting"], round(x["file"][0] / MM), round(x["computer"][0] / MM)) for x in body["style_differences"]] \
        == [("rcparams.figure.figsize", 160, 120)]
    chosen = render(client, p, preset="talk")
    assert width(chosen) == 120                                 # chosen now: this computer's
    # the differences are known whichever is drawn, so Figure's style choice reads the same (plan 35 §17)
    assert not chosen["style_saved"] and chosen["style_in_file"]
    assert [x["setting"] for x in chosen["style_differences"]] == ["rcparams.figure.figsize"]
    client.delete("/api/styles/talk").raise_for_status()
    body = render(client, p)
    assert width(body) == 160 and body["style_differences"] == [] and not body["warnings"]
    assert body["style_in_file"]                                # saved, with no preset of its name here


def test_a_description_only_change_is_no_difference(client, data_dir):
    """F-1709: changing only the preset's description showed "⚠ differs" though the figure is the same."""
    p = data_dir / "curve.lbd"
    client.put("/api/styles/thesis", json=wide(160)).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "thesis"}).raise_for_status()
    client.put("/api/styles/thesis", json=wide(160, description="new words")).raise_for_status()
    body = render(client, p)
    assert body["style_differences"] == [] and not body["warnings"]


def test_save_view_keeps_the_files_style_or_takes_this_computers(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json=wide(160)).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    client.put("/api/styles/talk", json=wide(120)).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "axes": {"title": "A"}},
                                       "style_name": "talk"}).raise_for_status()
    assert saved_width(p) == 160                                # drawn with the file's: kept
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk",
                                       "style_from": "computer"}).raise_for_status()
    assert saved_width(p) == 120
    assert render(client, p)["style_differences"] == []


def test_an_older_saved_style_is_not_read_and_said_in_words(client, data_dir):
    """Plan 28a, D3: a complete style an older LBD saved isn't read: the summary leaves it out with
    its line, the figure draws with the preset named by the file and says so, and Save view saves
    this computer's preset whole in its place."""
    import h5py
    import json

    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json=wide(160)).raise_for_status()
    lbd.set_plot(p, spec={"kind": "curve"}, style_name="talk")
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["style_base"] = json.dumps({"lbd_style": 3, "figure": {"width_mm": 120}})
    info = client.get("/api/file", params={"path": str(p)}).json()
    assert info["style_base"] is None and "older LBD" in info["style_older"]
    body = render(client, p)
    assert width(body) == 160 and not body["style_saved"] and not body["style_in_file"]
    assert any("older LBD" in w for w in body["warnings"])
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}}).raise_for_status()
    assert saved_width(p) == 160 and lbd.load(p).style_base["lbd_style"] == 4


def test_remove_saved_view_removes_the_saved_style(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "default"}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": None, "style": None, "style_name": None}).raise_for_status()
    d = lbd.load(p)
    assert d.plot is None and d.style_base is None and d.style_name is None


def test_style_from_is_checked(client, data_dir):
    r = client.put("/api/file/plot", json={"path": str(data_dir / "curve.lbd"), "spec": {"kind": "curve"},
                                           "style_from": "mine"})
    assert r.status_code == 400 and "style_from" in r.json()["detail"]
