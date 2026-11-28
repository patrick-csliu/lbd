"""Save view writes only a view that can be drawn (plan 21.5c, F-004, F-018): the server checks the
plot settings and the style like a figure before it touches the file; answers of the figure sent
back with the settings (`along` among them) are not saved."""

import numpy as np

import lbd


def two_values(data_dir):
    d = lbd.Dataset("pair")
    t = np.linspace(0, 1, 20)
    d.add_axis("t", t, unit="s")
    d.add_value("a", np.sin(t), axes="t", unit="V")
    d.add_value("b", np.cos(t), axes="t", unit="V")
    d.plot = {"kind": "curve", "values": ["a"]}
    p = data_dir / "pair.lbd"
    d.save(p)
    return p


def test_a_style_the_figure_refuses_is_not_saved(client, data_dir):
    p = two_values(data_dir)
    before = p.read_bytes()
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a"]},
                                           "style": {"rcparams": {"savefig.dpi": 20}}})
    assert r.status_code == 400 and "dpi" in r.json()["detail"]
    assert p.read_bytes() == before


def test_settings_the_figure_refuses_are_not_saved(client, data_dir):
    p = two_values(data_dir)
    before = p.read_bytes()
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a", "b"], "right": ["c"]}})
    assert r.status_code == 400 and "right" in r.json()["detail"]
    assert p.read_bytes() == before


def test_a_value_as_the_horizontal_axis_is_saved(client, data_dir):
    p = two_values(data_dir)
    answer = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "values": ["b"], "x": "a"}, "whole": True})
    answer.raise_for_status()
    spec = answer.json()["spec"]
    assert "along" in spec                                       # an answer of the figure
    spec.pop("slices", None)                                     # as the page sends it
    r = client.put("/api/file/plot", json={"path": str(p), "spec": spec})
    assert r.status_code == 200, r.json()
    saved = lbd.load(p).plot
    assert saved["x"] == "a" and "along" not in saved


def test_a_style_setting_from_a_newer_lbd_is_kept_by_save_view(client, data_dir):
    """F-1003: the figure draws it with a note; Save view kept refusing the whole view."""
    import h5py
    import json

    p = two_values(data_dir)
    with h5py.File(p, "r+") as f:                       # as a newer LBD could write it
        f["plot"].attrs["style"] = json.dumps({"lbd_style": 4, "rcparams": {"font.size": 9}, "future_section": {"a": 1}})
    page_style = {"lbd_style": 4, "rcparams": {"font.size": 9}, "future_section": {"a": 1}}   # the style as shown
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a"], "axes": {"title": "New"}},
                                           "style": page_style})
    assert r.status_code == 200, r.json()
    with h5py.File(p, "r") as f:
        style = json.loads(f["plot"].attrs["style"])
        spec = json.loads(f["plot"].attrs["spec"])
    assert style["future_section"] == {"a": 1} and spec["axes"]["title"] == "New"


def test_an_older_style_of_the_file_is_not_read_by_save_view(client, data_dir):
    """Plan 28a, D3: the file's own style of an older LBD isn't read (the summary leaves it out and
    says so); Save view draws without it and saves."""
    import h5py
    import json

    p = two_values(data_dir)
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["style"] = json.dumps({"figure": {"width_mm": 90}})
    info = client.get("/api/file", params={"path": str(p)}).json()
    assert info["style"] is None and "older LBD" in info["style_older"]
    body = client.post("/api/render", json={"path": str(p)}).json()
    assert any("older LBD" in w for w in body["warnings"]) and body["size_mm"] == [85, 64]
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a"]}})
    assert r.status_code == 200, r.json()


def test_the_notes_on_an_older_own_style_are_in_the_viewer_s_words(client, data_dir):
    """Recheck R-9: the viewer's notes said "until d.style is set" (Python's words). In the viewer
    they say Save view; Python's lbd.load keeps its own words."""
    import h5py
    import json
    import warnings

    p = two_values(data_dir)
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["style"] = json.dumps({"figure": {"width_mm": 90}})
        f["plot"].attrs["style_base"] = json.dumps({"lbd_style": 3, "figure": {"width_mm": 90}})
    said = client.get("/api/file", params={"path": str(p)}).json()["warnings"] + \
        client.post("/api/render", json={"path": str(p)}).json()["warnings"]
    older = [w for w in said if "older LBD" in w]
    assert any("Save view replaces them" in w for w in older) and any("Save view replaces it" in w for w in older)
    assert not any("d.style" in w or "d.set_style" in w for w in said), said
    lbd.io.OLDER_PART_WORDS = "python"                  # as in a program (create_app set the viewer's)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            lbd.load(p)
        assert any("until d.style is set" in str(w.message) for w in caught)
    finally:
        lbd.io.OLDER_PART_WORDS = "viewer"


def test_the_summary_names_the_older_parts_save_view_replaces(client, data_dir):
    """Recheck R-8: Save view replaced an older LBD's view and style without a word, as the page
    didn't know they were there. The summary names them; after Save view they are gone."""
    import h5py
    import json

    p = two_values(data_dir)
    assert client.get("/api/file", params={"path": str(p)}).json()["older_parts"] == []
    with h5py.File(p, "r+") as f:
        f["plot"].attrs["spec"] = json.dumps({"kind": "curve", "values": ["a"], "x_scale": "log"})
        f["plot"].attrs["style"] = json.dumps({"figure": {"width_mm": 90}})
        f["plot"].attrs["style_base"] = json.dumps({"lbd_style": 3, "figure": {"width_mm": 90}})
    info = client.get("/api/file", params={"path": str(p)}).json()
    assert info["plot"] is None
    assert info["older_parts"] == ["its saved view", "its own style changes", "the style saved in it whole"]
    r = client.put("/api/file/plot", json={"path": str(p), "spec": {"kind": "curve", "values": ["a"]},
                                           "style": None, "style_name": None})      # as the page sends it
    assert r.status_code == 200, r.json()
    assert r.json()["older_parts"] == []
