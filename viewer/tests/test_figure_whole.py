"""The Figure page sends its whole state (plan 20, 20a 7.2, 8 faults 1-2): the saved view and the
file's own style as shown, with the page's changes; a setting it removed is gone, not taken from
the file again."""

import lbd


def saved(data_dir):
    p = data_dir / "curve.lbd"
    lbd.set_plot(p, spec={"kind": "curve", "x_label": "Saved label"}, style={"figure": {"width_mm": 120}})
    return p


def test_changes_go_over_the_saved_view(client, data_dir):
    p = saved(data_dir)
    body = client.post("/api/render", json={"path": str(p), "spec": {"title": "T"}}).json()
    assert body["spec"]["x_label"] == "Saved label" and body["spec"]["title"] == "T"
    assert body["size_mm"][0] == 120


def test_the_whole_state_leaves_out_what_the_page_removed(client, data_dir):
    p = saved(data_dir)
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve"}, "style": {}, "whole": True}).json()
    assert "x_label" not in body["spec"]
    assert body["size_mm"][0] == 85                      # the preset's width: the file's own removed
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "x_label": "Saved label"},
                                            "style": {"figure": {"width_mm": 120}}, "whole": True}).json()
    assert body["spec"]["x_label"] == "Saved label" and body["size_mm"][0] == 120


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
