"""The Library's search over HTTP (plan 22): parse, suggest and text (the contract the page builds
on), and /api/library/list and /facets with the full syntax and the older parameters."""

import pytest

import mock_library


def test_parse_gives_parts_and_problems(client):
    out = client.get("/api/library/parse", params={"q": "tag:paper,draft -user:alex valu:power"}).json()
    assert [p["chip"] for p in out["parts"]] == ["tag: paper or draft", "without user: alex", "valu:power"]
    assert out["parts"][1] == {"text": "-user:alex", "start": 16, "end": 26, "field": "user", "op": ":",
                               "values": ["alex"], "negated": True, "regex": False, "top": True,
                               "chip": "without user: alex"}
    # no file has these labels yet: said too (they match nothing)
    assert out["problems"] == [
        {"start": 0, "end": 15, "message": "no tag 'paper' (no file has it)", "as_text": False},
        {"start": 0, "end": 15, "message": "no tag 'draft' (no file has it)", "as_text": False},
        {"start": 17, "end": 26, "message": "no user 'alex' (no file has it)", "as_text": False},
        {"start": 27, "end": 37, "message": "no field 'valu' — did you mean value:?", "as_text": True}]


def test_parse_of_nothing(client):
    assert client.get("/api/library/parse").json() == {"parts": [], "problems": []}
    assert client.get("/api/library/parse", params={"q": "   "}).json() == {"parts": [], "problems": []}


def test_the_search_needs_the_token(client):
    del client.headers["X-LBD-Token"]
    for path in ("/api/library/parse", "/api/library/suggest"):
        assert client.get(path, params={"q": "x"}).status_code == 403
    assert client.post("/api/library/text", json={}).status_code == 403


@pytest.fixture()
def labelled(client, data_dir):
    """The mock library, indexed, with a few labels: (client, {name: path})."""
    files = mock_library.write_library(data_dir, 60, healthy=True)
    client.post("/api/library/check").raise_for_status()
    rows = client.get("/api/library/list", params={"limit": 1000}).json()["rows"]
    rabi = [r["path"] for r in rows if "population" in r["value_names"]]
    t1 = [r["path"] for r in rows if "P1" in r["value_names"].split(", ")]
    client.post("/api/library/labels", json={"paths": rabi[:3], "add_tags": ["paper", "to check"],
                                             "star": True}).raise_for_status()
    client.post("/api/library/labels", json={"paths": t1[:2], "add_tags": ["draft"], "project": "Qubit A"}).raise_for_status()
    return client, {"rabi": rabi, "t1": t1, "files": files}


def total(client, **params):
    return client.get("/api/library/list", params=params).json()["total"]


def test_every_field_with_a_star_answers(client, data_dir):
    """F-501 (I17): `*`, `x,*` and `*..*` in every field answer (never a 500)."""
    from lbd_viewer import search

    mock_library.write_library(data_dir, 10, healthy=True)
    client.post("/api/library/check").raise_for_status()
    for name in [*search.FIELDS, "meta.operator", "meta.fridge.T_mK"]:
        for value in ("*", "x,*", "*..*", "*,x"):
            for path in ("/api/library/list", "/api/library/facets", "/api/library/parse"):
                r = client.get(path, params={"q": f"{name}:{value}"})
                assert r.status_code == 200, (name, value, path, r.text)
    assert total(client, q="meta.operator:*") == total(client, q="has:labels OR -has:labels") - \
        total(client, q="-meta.operator:*")


def test_a_slow_pattern_doesnt_hold_up_other_requests(client, data_dir):
    """F-502 over HTTP: while a pattern in one long match runs (in a worker), the viewer answers."""
    import threading
    import time

    import lbd

    for name in ("a" * 30, "plain"):
        d = lbd.Dataset(title=name)
        d.add_axis("x", [1.0, 2.0])
        d.add_value("y", [1.0, 2.0], axes="x")
        d.save(data_dir / f"{name}.lbd")
    client.post("/api/library/check").raise_for_status()
    client.get("/api/library/list", params={"q": "/warm up/"}).raise_for_status()
    out = {}
    th = threading.Thread(target=lambda: out.setdefault(
        "slow", client.get("/api/library/list", params={"q": "name:/(a+)+b/"}).json()))
    th.start()
    time.sleep(0.5)
    t0 = time.monotonic()
    assert client.get("/api/library/status").status_code == 200
    assert client.get("/api/library/list", params={"q": "plain"}).json()["total"] == 1
    assert time.monotonic() - t0 < 1.0
    th.join(30)
    assert out["slow"]["problems"][-1]["message"].startswith("the pattern took too long")


def test_list_with_each_kind_of_field(labelled):
    client, f = labelled
    assert total(client, q="tag:paper") == 3 and total(client, q="tag:paper,draft") == 5
    assert total(client, q="is:starred -tag:draft") == 3
    assert total(client, q='project:"Qubit A"') == 2
    assert total(client, q="value:population") == len(f["rabi"])
    assert total(client, q="rabi OR value:P1") == len(f["rabi"]) + len(f["t1"])
    assert total(client, q="axis:amplitude -value:population") == 0                # Rabi: both
    assert total(client, q="value:amplitude -axis:amplitude") > 0                  # the spectroscopy files
    assert total(client, q="meta.fridge.T_mK:<=12") > 0
    # every file with the entry is below or above; the others (curve files, a file of single numbers) neither
    assert total(client, q="meta.fridge.T_mK:<=12") + total(client, q="meta.fridge.T_mK:>12") == \
        total(client, q="meta:T_mK") == total(client) - total(client, q="-meta:T_mK")
    assert total(client, q="date:2026") + total(client, q="-date:2026") == total(client)
    named = [p for p in f["rabi"] if p.replace("\\", "/").rsplit("/", 1)[-1].startswith("Rabi amplitude ")]
    assert total(client, q="name:/^rabi amplitude \\d+\\.lbd$/") == len(named) > 0
    out = client.get("/api/library/list", params={"q": "points:many"}).json()
    assert out["problems"][0]["message"].startswith("points: takes a number") and out["total"] == 0
    assert client.get("/api/library/list", params={"q": "tag:papr"}).json()["problems"] == [
        {"start": 0, "end": 8, "message": "no tag 'papr' — did you mean paper? (no file has it)", "as_text": False}]


def test_the_older_parameters_still_work(labelled):
    client, f = labelled
    assert total(client, tags=["paper"]) == 3
    assert total(client, tags=["paper", "draft"]) == 5
    assert total(client, tags=["paper"], q="-is:starred") == 0
    assert total(client, project="Qubit A", starred=False) == 2
    assert total(client, starred=True) == 3
    facets = client.get("/api/library/facets", params={"tags": ["draft"]}).json()
    # the tag box leaves out its own field: every file's tags are counted
    assert {t["label"]: t["count"] for t in facets["tags"]} == {"draft": 2, "paper": 3, "to check": 3}
    assert facets["starred"] == 0                                  # starred among the draft ones


def test_list_among_some_paths(labelled):
    client, f = labelled
    some = f["rabi"][:2] + f["t1"][:1]
    assert total(client, paths=some) == 3
    assert total(client, paths=some, q="tag:paper") == 2
    assert total(client, paths=[], q="") == total(client)            # no paths parameter: every file


def test_suggest_fields_labels_names_keys_and_words(labelled):
    client, f = labelled

    def suggest(q, at=None):
        return client.get("/api/library/suggest", params={"q": q, **({"at": at} if at is not None else {})}).json()

    out = suggest("rabi ta")
    assert (out["from"], out["to"]) == (5, 7) and out["items"][0] == {
        "insert": "tag:", "label": "tag:", "kind": "field", "detail": "tag label"}
    out = suggest("rabi tag:pa")
    assert (out["from"], out["to"]) == (5, 11)
    assert out["items"] == [{"insert": "tag:paper", "label": "paper", "kind": "tag", "detail": "3 files"}]
    out = suggest("tag:paper,")
    assert [i["insert"] for i in out["items"]] == ["tag:paper,paper", 'tag:paper,"to check"', "tag:paper,draft"]
    out = suggest("-tag:dr")
    assert out["from"] == 1 and out["items"][0]["insert"] == "tag:draft"
    assert [i["label"] for i in suggest("value:pop")["items"]] == ["population"]
    assert {i["kind"] for i in suggest("axis:")["items"]} == {"axis"}
    assert "Hz" in [i["label"] for i in suggest("unit:h")["items"]]
    out = suggest("meta.fri")
    assert out["items"][0] == {"insert": "meta.fridge.T_mK:", "label": "fridge.T_mK", "kind": "meta_key",
                               "detail": f"{total(client, q='meta.fridge.T_mK:>0')} files"}
    assert {i["label"] for i in suggest("meta.operator:")["items"]} == set(mock_library.OPERATORS)
    assert [i["label"] for i in suggest("is:st")["items"]] == ["starred", "stopped"]
    assert {i["kind"] for i in suggest("no:")["items"]} == {"word"}
    out = suggest("tag:pa rabi", at=6)                                  # the cursor inside the first part
    assert (out["from"], out["to"]) == (0, 6) and out["items"][0]["insert"] == "tag:paper"
    assert len(suggest("")["items"]) <= 20


def test_text_converts_stored_filters_once(client, data_dir):
    out = client.post("/api/library/text", json={
        "folder": "D:/Data/2026", "date": "2026-03", "project": "Qubit A", "tags": ["paper", "to check"],
        "users": [], "starred": True, "conflicts": False, "q": "rabi OR ramsey", "sort": "date", "order": "desc"}).json()
    assert out == {"q": 'in:"D:/Data/2026" date:2026-03 project:"Qubit A" tag:"paper","to check" is:starred '
                        'rabi "OR" ramsey'}
    assert client.post("/api/library/text", json={}).json() == {"q": ""}
    assert client.post("/api/library/text", json={"colour": 1}).status_code == 422
