"""The property cycle over HTTP (plan 29, item 5): POST /api/style/cycle reads a cycle's text into
a table of entries, POST /api/style/cycle-text writes a table back as text; the style catalogue
says each property's input."""

import json
from pathlib import Path

from lbd.plot.style import BUILTIN_RCPARAMS

CREAM = json.loads((Path(__file__).parent / "data" / "cream.lbd.json").read_text(encoding="utf-8"))


def test_the_cream_cycle_is_a_table_of_six_entries_and_written_back_the_same(client):
    text = CREAM["rcparams"]["axes.prop_cycle"]
    r = client.post("/api/style/cycle", json={"text": text})
    r.raise_for_status()
    table = r.json()
    assert table["problem"] is None and table["props"] == ["color", "linestyle"]
    assert [e["linestyle"] for e in table["entries"]] == ["-", "-", ":", "--", "--", ":"]
    assert table["colours"] == ["#D4A373", "#000000", "#000000", "#7F7F7F", "#D4A373", "#7F7F7F"]
    r = client.post("/api/style/cycle-text", json={"props": table["props"], "entries": table["entries"]})
    assert r.json() == {"text": text, "problem": None, "cell": None}


def test_the_default_cycle_and_one_without_colours(client):
    r = client.post("/api/style/cycle", json={"text": None}).json()
    assert r["props"] == ["color"] and len(r["entries"]) == 10 and r["colours"][0] == "#1f77b4"
    r = client.post("/api/style/cycle", json={"text": "cycler('linestyle', ['-', ':'])"}).json()
    assert r["props"] == ["linestyle"] and r["colours"][0] == "#1f77b4"     # C0 is matplotlib's then


def test_a_refused_cycle_and_a_refused_cell_say_why(client):
    r = client.post("/api/style/cycle", json={"text": "cycler('colour', ['r'])"}).json()
    assert "Unknown artist propert" in r["problem"] and r["entries"] == [] and r["colours"] == []
    r = client.post("/api/style/cycle-text", json={"props": ["color"], "entries": [{"color": "r"}, {"color": "nocolour"}]}).json()
    assert r["text"] is None and r["cell"] == {"entry": 1, "prop": "color"}
    assert client.post("/api/style/cycle", json={"text": 3}).status_code == 400


def test_the_built_in_cycle_is_written_back_unchanged(client):
    text = BUILTIN_RCPARAMS["axes.prop_cycle"]
    table = client.post("/api/style/cycle", json={"text": text}).json()
    assert client.post("/api/style/cycle-text", json=table).json()["text"] == text


def test_the_catalogue_says_each_propertys_input(client):
    props = {p["prop"]: p for p in client.get("/api/style-catalogue").json()["cycle"]}
    assert len(props) >= 17
    assert props["color"]["kind"] == "color" and props["linewidth"]["bounds"] == [0.0, 50.0]
    assert props["marker"]["kind"] == "marker" and props["fillstyle"]["kind"] == "choice"
