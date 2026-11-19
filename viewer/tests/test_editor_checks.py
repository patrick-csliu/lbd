"""The JSON editor's server side (plan 20a §7.4, §11.12): suggestions, and checks that answer
each problem with the setting's path."""


def test_words_for_suggestions(client):
    w = client.get("/api/editor/words").json()
    assert "right_axes" in w["targets"] and "legend" in w["targets"]
    assert "axhline" in w["methods"]["axes"] and "set_title" not in w["methods"]["axes"]   # a plot setting's job
    assert "set_title" in w["methods"]["legend"]
    assert "Rectangle" in w["patches"] and "vline" in w["marks"]
    assert "xtick.major.pad" in w["rcparams"] and "backend" not in w["rcparams"]
    assert "font.size" not in w["rcparams"]                   # set from the style's own setting


def test_a_style_is_checked_with_paths(client):
    assert client.post("/api/check/style", json={"style": {"figure": {"width_mm": 85}}}).json() == {"ok": True}
    r = client.post("/api/check/style", json={"style": {"figure": {"font": {"sise_pt": 9}}}})
    assert r.status_code == 400
    assert r.json()["problems"][0]["path"] == "figure.font.sise_pt"
    r = client.post("/api/check/style", json={"style": {"figure": {"width_mm": -3}}})
    assert r.status_code == 400 and r.json()["problems"][0]["path"] == "figure.width_mm"


def test_annotations_are_checked_with_paths(client):
    ok = [{"method": "axhline", "args": [1]}, {"mark": "vline", "x": 2}]
    assert client.post("/api/check/annotations", json={"annotations": ok}).json() == {"ok": True}
    r = client.post("/api/check/annotations", json={"annotations": [*ok, {"method": "set_title", "args": ["x"]}]})
    assert r.status_code == 400 and r.json()["problems"] == [{"path": "annotations[2]", "message": r.json()["detail"]}]
