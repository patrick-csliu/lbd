"""A title wider than the figure is cut off at both ends: the Figure page gets a note with the
picture (plan 21.5n, F-013), from the same warning `lbd.plot` gives."""

LONG_TITLE = "A very long figure title that goes on and on, much wider than a narrow figure can show"
NOTE = "The title is wider than the figure: shorten it or make the figure wider"


def test_a_title_wider_than_the_figure_is_a_note(client, data_dir):
    p = data_dir / "curve.lbd"
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "axes": {"title": LONG_TITLE}},
                                            "style": {"rcparams": {"figure.figsize": [60 / 25.4, 64 / 25.4]}}, "whole": True}).json()
    assert NOTE in body["warnings"]
    body = client.post("/api/render", json={"path": str(p), "spec": {"kind": "curve", "axes": {"title": "Fits"}},
                                            "style": {"rcparams": {"figure.figsize": [60 / 25.4, 64 / 25.4]}}, "whole": True}).json()
    assert not any("title" in w for w in body["warnings"])
