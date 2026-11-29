"""The Figure page sends its whole state (plan 20, 20a 7.2, 8 faults 1-2): the saved view and the
file's own style as shown, with the page's changes; a setting it removed is gone, not taken from
the file again."""

import lbd

MM = 1 / 25.4


def width(mm, height=64):
    """A style part with the figure's size (figure.figsize is a pair: both are written)."""
    return {"rcparams": {"figure.figsize": [mm * MM, height * MM]}}


def saved(data_dir):
    p = data_dir / "curve.lbd"
    lbd.set_plot(p, spec={"kind": "curve", "axes": {"xlabel": "Saved label"}}, style=width(120))
    return p


def test_changes_go_over_the_saved_view(client, data_dir):
    p = saved(data_dir)
    body = client.post("/api/render", json={"path": str(p), "spec": {"axes": {"title": "T"}}}).json()
    assert body["spec"]["axes"] == {"xlabel": "Saved label", "title": "T"}
    assert body["size_mm"][0] == 120


def test_the_whole_state_leaves_out_what_the_page_removed(client, data_dir):
    p = saved(data_dir)
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve"}, "style": {}, "whole": True}).json()
    assert "xlabel" not in body["spec"].get("axes", {})
    assert body["size_mm"][0] == 85                      # the preset's width: the file's own removed
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "axes": {"xlabel": "Saved label"}},
                                            "style": width(120), "whole": True}).json()
    assert body["spec"]["axes"]["xlabel"] == "Saved label" and body["size_mm"][0] == 120


def test_export_takes_the_whole_state_too(client, data_dir):
    p = saved(data_dir)
    r = client.post("/api/export", json={"path": str(p), "spec": {"kind": "curve"}, "style": {}, "whole": True, "format": "svg"})
    assert r.status_code == 200 and b"Saved label" not in r.content
    r = client.post("/api/export", json={"path": str(p), "spec": {}, "format": "svg"})
    assert b"Saved label" in r.content


def test_a_saved_histogram_sent_whole_is_a_note_and_one_typed_is_refused(client, data_dir):
    p = data_dir / "curve.lbd"
    lbd.set_plot(p, spec={"kind": "histogram", "values": ["a"]})
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "histogram", "values": ["a"]}, "style": {}, "whole": True}).json()
    assert body["spec"]["kind"] != "histogram" and any("histogram" in w for w in body["warnings"])
    lbd.set_plot(p, spec={"kind": "curve"})
    r = client.post("/api/render", json={"path": str(p), "spec": {"kind": "histogram"}, "style": {}, "whole": True})
    assert r.status_code == 400 and "histogram" in r.json()["detail"]


def test_the_styles_page_preview_takes_a_complete_style(client, data_dir):
    """Plan 20.21 bug 4: a setting removed from a preset shows removed (the style replaces the preset
    and the file's own, not merged over them)."""
    p = saved(data_dir)                                   # its own style: width 120
    client.put("/api/styles/talk", json={"preset": width(85, 90)}).raise_for_status()
    body = client.post("/api/render", json={"path": str(p), "preset": "talk", "style": width(70),
                                            "style_complete": True}).json()
    assert body["size_mm"] == [70, 64]                    # the style sent: not the preset's 90, not the file's 120
    body = client.post("/api/render", json={"path": str(p), "preset": "talk", "style": {"rcparams": {"font.size": 7}},
                                            "style_complete": True}).json()
    assert body["size_mm"] == [85, 64]                    # left out of it: the built-in size, not the preset's
