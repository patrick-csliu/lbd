"""The viewer shows elements and data points (format 1.2, plan 6a): legends, ticks, sliders,
cursor read-outs, the file summary and the Library's sweep size."""

import os

import lbd
import numpy as np
import pytest

from lbd.plot import render as rnd
from lbd.plot.style import Style
from lbd_viewer import library, reading
from lbd_viewer.explore import ExploreSession
from lbd_viewer.server import file_summary


@pytest.fixture()
def files(values_files):
    return {p.name: p for p in values_files}


def test_a_vector_per_point_is_curves_against_the_sweep(files):
    d = lbd.load(files["12 tomography.lbd"])
    spec = rnd.resolve_spec(d, {"values": ["bloch"]}, warn_unused=False)
    assert spec["kind"] == "curve" and spec["x"] == "amp" and spec["series"] == "bloch[1]"
    model = rnd.prepare_curves(d, spec, Style())
    assert [label for _, label in model.lines] == ["x", "y", "z"]
    cov = rnd.resolve_spec(d, {"values": ["cov"]}, warn_unused=False)
    # a matrix per point (19.16): one curve per entry, every one named, no slider
    assert cov["kind"] == "curve" and cov["x"] == "amp" and cov["series"] == "cov[1·2]" and cov["slices"] == []
    entries = rnd.prepare_curves(rnd.for_kind(d, "curve"), cov, Style())
    assert [label for _, label in entries.lines] == ["I·I", "I·Q", "Q·I", "Q·Q"]


def test_the_axis_of_a_matrix_drawn_as_curves_is_answered(client, files):
    """F-1515: the page asks for `cov[1·2]` (the curves' trace axis) to list its curves: 404."""
    r = client.get("/api/axis", params={"path": str(files["12 tomography.lbd"]), "name": "cov[1·2]"})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["values"] == [0.0, 1.0, 2.0, 3.0] and a["elements"] == ["I·I", "I·Q", "Q·I", "Q·Q"]
    r = client.get("/api/axis", params={"path": str(files["12 tomography.lbd"]), "name": "nothing"})
    assert r.status_code == 404


def test_an_axis_with_elements_names_its_ticks_and_legend(files):
    d = lbd.load(files["11 single shot iq.lbd"])
    spec = rnd.resolve_spec(d, {"values": ["I"], "kind": "heatmap", "x": "shot", "y": "state"}, warn_unused=False)
    model = rnd.prepare_map(d, spec, Style())
    assert model.y_ticks is not None and model.y_ticks[1] == ["ground", "excited"]
    assert model.x_ticks is None
    curves = rnd.resolve_spec(d, {"values": ["I"], "kind": "curve", "x": "shot", "series": "state"}, warn_unused=False)
    labels = [label for _, label in rnd.prepare_curves(d, curves, Style()).lines]
    assert labels == ["Prepared state = ground", "Prepared state = excited"]
    svg, _ = rnd.render_file(str(files["11 single shot iq.lbd"]), {"values": ["I"], "kind": "heatmap", "x": "shot",
                                                                   "y": "state"}, Style(), fmt="svg")
    assert b"excited" in svg


def test_many_elements_show_every_kth(tmp_path):
    d = lbd.Dataset()
    d.add_axis("device", elements=[f"Q{i}" for i in range(40)])
    d.add_axis("t", np.linspace(0, 1, 5))
    d.add_value("v", np.zeros((40, 5)), axes=["device", "t"])
    d.save(tmp_path / "many.lbd")
    d = lbd.load(tmp_path / "many.lbd")
    spec = rnd.resolve_spec(d, {"values": ["v"], "kind": "heatmap", "x": "t", "y": "device"}, warn_unused=False)
    ticks = rnd.prepare_map(d, spec, Style()).y_ticks
    assert len(ticks[1]) <= rnd.MAX_ELEMENT_TICKS and ticks[1][0] == "Q0"


def test_a_cursor_reads_the_element(files):
    p = files["11 single shot iq.lbd"]
    s = ExploreSession(p, "v", {"values": ["I"], "kind": "heatmap", "x": "shot", "y": "state"}, Style(), 400, 300, 1)
    try:
        assert reading._axis_item(s, "y", "state", 1)["text"] == "excited"
        assert reading._axis_item(s, "x", "shot", 3)["text"] is None
    finally:
        s.close()


def test_the_file_summary_and_the_library_know_data_points(files):
    """Plan 19 (19.16): the summary is the model's: only swept axes are axes; a value describes its
    data point (shape, names) and its dimensions as plots draw them."""
    summary = file_summary(lbd.info(files["12 tomography.lbd"]))
    axes = {a["name"]: a for a in summary["axes"]}
    assert list(axes) == ["amp"] and axes["amp"]["elements"] is None and "role" not in axes["amp"]
    values = {v["name"]: v for v in summary["values"]}
    bloch, cov = values["bloch"], values["cov"]
    assert bloch["axes"] == ["amp"] and bloch["point"]["shape"] == [3] and bloch["point"]["elements"] == [["x", "y", "z"]]
    assert [a["name"] for a in bloch["point"]["dims"]] == ["bloch[1]"] and bloch["point"]["dims"][0]["length"] == 3
    assert cov["point"]["shape"] == [2, 2] and cov["point"]["labels"] == ["row", "column"]
    assert [a["label"] for a in cov["point"]["dims"]] == ["Covariance row", "Covariance column"]
    p = files["12 tomography.lbd"]
    row = library.row_from_summary(p, str(p.parent), os.stat(p), summary)
    assert row["sweep"] == str(axes["amp"]["length"])          # the sweep, not the data point's 3 or 2×2


def test_only_the_readers_know_the_old_form_of_data_points():
    """Plan 19 (19.16): files of format 1.2 – 2.1 stored a data point's dimensions as axes with
    role "point"; only the reader (lbd/io.py) knows it, nothing else in LBD sees the old form."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    found = []
    for folder in ("languages/python/src", "viewer/src", "viewer/web/src"):
        for f in (root / folder).rglob("*"):
            if f.suffix in (".py", ".ts", ".tsx") and f.name != "io.py":
                text = f.read_text(encoding="utf-8")
                found += [f"{f.relative_to(root)}: {m.group(0)}" for m in
                          re.finditer(r"""role\W{0,4}(==|=|!=|:)\W{0,4}"point"|point_axes""", text)]
    assert not found, found


def test_a_values_categories_in_the_summary_and_the_read_out(tmp_path):
    """Plan 19 (19.6): the summary says what a value's numbers stand for; a read-out names it."""
    d = lbd.Dataset(title="states")
    d.add_axis("shot", np.arange(6.0))
    d.add_value("state", [0.0, 1.0, 1.0, 0.0, 1.0, 0.0], axes="shot", categories=["ground", "excited"])
    p = d.save(tmp_path / "states.lbd")
    summary = file_summary(lbd.info(p))
    assert summary["values"][0]["categories"] == ["ground", "excited"]
    s = ExploreSession(p, "v", {"values": ["state"], "kind": "curve"}, Style(), 400, 300, 1)
    try:
        assert reading._value_item(s, "y", "state", 1.0)["text"] == "excited"
        assert "text" not in reading._value_item(s, "y", "state", 0.5)          # not a category: the number
    finally:
        s.close()


def test_a_missing_point_of_an_axis_the_plot_makes_is_null(client, files, monkeypatch):
    import dataclasses

    from lbd_viewer import server

    real = server.rnd.for_kind

    def with_a_gap(d, kind):
        made = real(d, kind)
        a = made.axes["cov[1·2]"]
        made.axes["cov[1·2]"] = dataclasses.replace(a, data=np.array([np.nan, *np.arange(1.0, len(a.data))]))
        return made
    monkeypatch.setattr(server.rnd, "for_kind", with_a_gap)
    r = client.get("/api/axis", params={"path": str(files["12 tomography.lbd"]), "name": "cov[1·2]"})
    assert r.status_code == 200 and r.json()["values"][:2] == [None, 1.0]
