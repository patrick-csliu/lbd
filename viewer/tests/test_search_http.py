"""The Library's search over HTTP (plan 22): GET /api/library/parse (the contract the page builds on)."""


def test_parse_gives_parts_and_problems(client):
    out = client.get("/api/library/parse", params={"q": "tag:paper,draft -user:alex valu:power"}).json()
    assert [p["chip"] for p in out["parts"]] == ["tag: paper or draft", "without user: alex", "valu:power"]
    assert out["parts"][1] == {"text": "-user:alex", "start": 16, "end": 26, "field": "user", "op": ":",
                               "values": ["alex"], "negated": True, "regex": False, "top": True,
                               "chip": "without user: alex"}
    assert out["problems"] == [{"start": 27, "end": 37, "message": "no field 'valu' — did you mean value:?",
                                "as_text": True}]


def test_parse_of_nothing(client):
    assert client.get("/api/library/parse").json() == {"parts": [], "problems": []}
    assert client.get("/api/library/parse", params={"q": "   "}).json() == {"parts": [], "problems": []}


def test_parse_needs_the_token(client):
    del client.headers["X-LBD-Token"]
    assert client.get("/api/library/parse", params={"q": "x"}).status_code == 403
