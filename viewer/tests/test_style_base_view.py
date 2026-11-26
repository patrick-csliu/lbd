"""The Figure page with a file's complete saved style (plan 20a §11.11): Save view writes the look
as shown, whole; drawing uses it; a preset of the same name that differs here is reported."""

import lbd


def width(body):
    return body["size_mm"][0]


def render(client, p, **extra):
    r = client.post("/api/render", json={"path": str(p), **extra})
    r.raise_for_status()
    return r.json()


def test_save_view_writes_the_preset_in_use_whole(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    d = lbd.load(p)
    assert d.style_name == "talk"
    assert d.style_base["figure"]["width_mm"] == 160
    assert d.style_base["figure"]["axes"]["legend"]["max_entries"] == 6


def test_save_view_without_a_preset_saves_the_default_one(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": None}).raise_for_status()
    d = lbd.load(p)
    assert d.style_name == "default" and d.style_base is not None


def test_a_saved_style_draws_the_same_after_the_preset_changes_and_says_how_it_differs(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    body = render(client, p)
    assert width(body) == 160 and body["style_saved"] and body["style_differences"] == []
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 120}}}).raise_for_status()
    body = render(client, p)
    assert width(body) == 160                                   # as saved in the file
    assert body["style_differences"] == [{"setting": "figure.width_mm", "file": 160.0, "computer": 120.0}]
    assert width(render(client, p, preset="talk")) == 120       # chosen now: this computer's
    client.delete("/api/styles/talk").raise_for_status()
    body = render(client, p)
    assert width(body) == 160 and body["style_differences"] == [] and not body["warnings"]


def test_a_description_only_change_is_no_difference(client, data_dir):
    """F-1709: changing only the preset's description showed "⚠ differs" though the figure is the same."""
    p = data_dir / "curve.lbd"
    client.put("/api/styles/thesis", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "thesis"}).raise_for_status()
    client.put("/api/styles/thesis", json={"preset": {"figure": {"width_mm": 160}, "description": "new words"}}).raise_for_status()
    body = render(client, p)
    assert body["style_differences"] == [] and not body["warnings"]


def test_save_view_keeps_the_files_style_or_takes_this_computers(client, data_dir):
    p = data_dir / "curve.lbd"
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk"}).raise_for_status()
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 120}}}).raise_for_status()
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "title": "A"},
                                       "style_name": "talk"}).raise_for_status()
    assert lbd.load(p).style_base["figure"]["width_mm"] == 160  # drawn with the file's: kept
    client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve"}, "style_name": "talk",
                                       "style_from": "computer"}).raise_for_status()
    assert lbd.load(p).style_base["figure"]["width_mm"] == 120
    assert render(client, p)["style_differences"] == []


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
