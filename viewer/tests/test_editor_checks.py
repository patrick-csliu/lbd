"""The JSON editor's server side (plan 20a §7.4, §11.12; plan 28a): suggestions, and checks that
answer each problem with the setting's path."""


def test_words_for_suggestions(client):
    w = client.get("/api/editor/words").json()
    assert "right_axes" in w["targets"] and "legend" in w["targets"]
    assert "axhline" in w["methods"]["axes"] and "set_title" not in w["methods"]["axes"]   # axes.title's job
    assert "set_title" in w["methods"]["legend"]
    assert "Rectangle" in w["patches"] and "marks" not in w                 # marks are gone: calls
    assert "xtick.major.pad" in w["rcparams"] and "font.size" in w["rcparams"]
    assert "backend" not in w["rcparams"] and "figure.hooks" not in w["rcparams"]
    # the view's groups
    assert "title" in w["axes"] and "xlim" in w["axes"] and "position" not in w["axes"]
    assert "ylim" in w["right_axes"] and "xlim" not in w["right_axes"]
    assert "linestyle" in w["lines"] and "xdata" not in w["lines"]
    assert w["mappable"] == ["clim", "norm", "cmap", "alpha"]
    assert "ticks" in w["view_kwargs"]["colorbar"] and "label" in w["view_kwargs"]["colorbar"]
    assert w["view_kwargs"]["set_box_aspect"] == ["aspect", "zoom"]
    # the style's calls
    assert "s" in w["style_kwargs"]["scatter"] and "fontsize" not in w["style_kwargs"]["legend"]


def test_a_style_is_checked_with_paths(client):
    assert client.post("/api/check/style", json={"style": {"rcparams": {"font.size": 9}}}).json() == {"ok": True}
    r = client.post("/api/check/style", json={"style": {"rcparams": {"font.sise": 9}}})
    assert r.status_code == 400
    assert r.json()["problems"][0]["path"] == "rcparams.font.sise" and "font.size" in r.json()["detail"]
    r = client.post("/api/check/style", json={"style": {"rcparams": {"font.size": -3}}})
    assert r.status_code == 400 and r.json()["problems"][0]["path"] == "rcparams.font.size"
    r = client.post("/api/check/style", json={"style": {"lbd": {"legend": {"max_entries": 0}}}})
    assert r.status_code == 400 and r.json()["problems"][0]["path"] == "lbd.legend.max_entries"
    r = client.post("/api/check/style", json={"style": {"lbd_style": 3, "figure": {"width_mm": 85}}})
    assert r.status_code == 400 and "older LBD" in r.json()["detail"]


def test_calls_are_checked_with_paths(client):
    ok = [{"method": "axhline", "args": [1]}, {"patch": "Rectangle", "args": [[0, 0], 1, 1]}]
    assert client.post("/api/check/calls", json={"calls": ok}).json() == {"ok": True}
    r = client.post("/api/check/calls", json={"calls": [*ok, {"method": "set_title", "args": ["x"]}]})
    assert r.status_code == 400 and r.json()["problems"] == [{"path": "calls[2]", "message": r.json()["detail"]}]
    assert "axes.title" in r.json()["detail"]                              # one home: named
    r = client.post("/api/check/calls", json={"calls": [{"mark": "vline", "x": 2}]})
    assert r.status_code == 400 and "marks are gone" in r.json()["detail"]
    r = client.post("/api/check/calls", json={"annotations": ok})
    assert r.status_code == 400 and "send the calls" in r.json()["detail"]
    assert client.post("/api/check/annotations", json={"annotations": ok}).status_code in (404, 405)
