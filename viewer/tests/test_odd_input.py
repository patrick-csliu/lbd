"""No input gives a 500 (I8), and no token but the session's gets in (I17): every route walked with
odd input (the server round's probe as a test, plan 23: F-400, F-401, F-402).

The routes come from FastAPI itself, so a new route is walked too. For each: a non-ASCII token
(403), paths with a NUL character, bodies that aren't objects, and each body field and query
parameter with values of the wrong type. Routes that open the system's windows or stop the
viewer get only the token checks.
"""

import typing

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

TOKEN_ONLY = {"/api/stop", "/api/pick-folder", "/api/pick-save", "/api/export/save", "/api/updates/check",
              "/api/reveal", "/api/sdk/reveal"}
PATHY = {"path", "root", "folder", "file", "style_file", "paths", "files", "dirs"}
WRONG = [123, None, [], {}, "x", True, -1, 1e300, "\x00", "é" * 2000]


def routes(app):
    out = []
    for r in app.routes:
        if not isinstance(r, APIRoute):
            continue
        dep = r.dependant
        model = None
        kind = None
        if dep.body_params:
            ann = dep.body_params[0].field_info.annotation
            model = next((a for a in (ann, *typing.get_args(ann)) if hasattr(a, "model_fields")), None)
            kind = "model" if model else "dict"
        for m in sorted(r.methods):
            out.append({"method": m, "path": r.path, "query": [(q.name, str(q.field_info.annotation)) for q in dep.query_params],
                        "params": [p.name for p in dep.path_params], "body": kind,
                        "fields": {k: str(f.annotation) for k, f in (model.model_fields.items() if model else [])}})
    return out


def default_for(name, ann, path):
    a = ann.lower()
    if name in PATHY:
        return [path] if "list" in a else path
    if "list[str]" in a:
        return ["x"]
    if "list" in a:
        return []
    if "dict" in a:
        return {}
    if "bool" in a:
        return False
    if "int" in a:
        return 1
    if "float" in a:
        return 1.0
    return "x"


def body_for(ep, path):
    if ep["body"] == "dict":
        return {"paths": [path], "style": {}, "annotations": []}
    if ep["body"] == "model":
        return {k: default_for(k, a, path) for k, a in ep["fields"].items()}
    return None


def query_for(ep, path):
    q = {}
    for name, ann in ep["query"]:
        if name in PATHY:
            q[name] = [path] if name == "paths" else path
        elif "bool" in ann.lower():
            q[name] = "false"
        elif "int" in ann.lower() or "float" in ann.lower():
            q[name] = "1"
        else:
            q[name] = "x"
    return q


def url(ep):
    u = ep["path"]
    for p in ep["params"]:
        u = u.replace("{" + p + "}", "x")
    return u


@pytest.fixture()
def answers(client):
    """The test client, answering a server error with its 500 instead of raising it here."""
    c = TestClient(client.app, base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    c.headers["X-LBD-Token"] = client.headers["X-LBD-Token"]
    return c


@pytest.fixture()
def walk(answers, data_dir):
    client = answers
    missing = str(data_dir / "does-not-exist.lbd")        # inside the folder, missing: nothing is touched
    eps = routes(client.app)
    assert len(eps) > 100
    bad = []

    def send(ep, path, body=None, query=None, raw=None, headers=None):
        kw = {"params": query if query is not None else query_for(ep, path)}
        if raw is not None:
            kw["content"], kw["headers"] = raw, {"content-type": "application/json"}
        elif ep["body"]:
            kw["json"] = body if body is not None else body_for(ep, path)
        if headers:
            kw["headers"] = {**kw.get("headers", {}), **headers}
        r = client.request(ep["method"], url(ep), **kw)
        return r

    def check(ep, what, r, expect=None):
        ok = r.status_code == expect if expect else r.status_code < 500
        if not ok:
            bad.append(f"{ep['method']} {ep['path']} | {what} -> {r.status_code}: {r.text[:200]}")

    return eps, missing, send, check, bad


def test_a_non_ascii_token_is_refused_everywhere(walk, answers):
    client = answers
    eps, missing, send, check, bad = walk
    for ep in eps:
        if not ep["path"].startswith("/api/"):          # the page and the docs need no token
            continue
        for token in ("é".encode("latin-1"), b"\xff\xfe", "t0ké".encode("utf-8")):
            r = client.request(ep["method"], url(ep), headers={"X-LBD-Token": token})
            check(ep, f"token {token!r}", r, expect=403)
    assert not bad, "\n".join(bad)


def test_a_nul_character_in_a_path_is_refused_everywhere(walk, answers, data_dir):
    client = answers
    eps, missing, send, check, bad = walk
    nul = str(data_dir / "curve.lbd") + "\x00.txt"
    for ep in eps:
        if ep["path"] in TOKEN_ONLY:
            continue
        takes = any(n in PATHY for n, _ in ep["query"]) or any(k in PATHY for k in ep["fields"]) or ep["body"] == "dict"
        if takes:
            check(ep, "NUL in a path", send(ep, nul))
        for p in ep["params"]:
            u = ep["path"].replace("{" + p + "}", "a%00b")
            for other in ep["params"]:
                u = u.replace("{" + other + "}", "x")
            kw = {"json": body_for(ep, missing)} if ep["body"] else {}
            check(ep, f"NUL in {p}", client.request(ep["method"], u, params=query_for(ep, missing), **kw))
    assert not bad, "\n".join(bad)


def test_odd_bodies_and_fields_never_answer_500(walk):
    eps, missing, send, check, bad = walk
    for ep in eps:
        if ep["path"] in TOKEN_ONLY:
            continue
        if ep["body"]:
            for label, raw in [("invalid JSON", b"{nope"), ("JSON list", b"[]"), ("JSON null", b"null"),
                               ("empty", b""), ("JSON string", b'"x"'), ("JSON number", b"7")]:
                check(ep, label, send(ep, missing, raw=raw))
            check(ep, "{}", send(ep, missing, body={}))
            for k in list(ep["fields"]) or ["paths", "style", "annotations"]:
                for w in WRONG:
                    b = body_for(ep, missing) or {}
                    b[k] = w
                    check(ep, f"{k}={w!r:.20}", send(ep, missing, body=b))
        for name, _ in ep["query"]:
            for w in ("\x00", "", "é" * 2000, "-1", "1e300", "nan"):
                q = query_for(ep, missing)
                q[name] = w
                check(ep, f"?{name}={w!r:.20}", send(ep, missing, query=q))
    assert not bad, "\n".join(bad)


def test_the_known_failures_say_what_is_wrong(answers, data_dir):
    client = answers
    """F-402: a label kind that isn't one, a missing-label entry of the wrong shape."""
    r = client.post("/api/library/labels/rename", json={"kind": "x", "old": "a", "new": "b"})
    assert r.status_code in (400, 422) and "kind" in r.text
    r = client.post("/api/library/labels/remove", json={"kind": "x", "label": "a"})
    assert r.status_code in (400, 422) and "kind" in r.text
    r = client.post("/api/library/missing", json={"entry": {}})
    assert r.status_code in (400, 422) and "folder" in r.text
    r = client.get("/api/file", params={"path": str(data_dir / "curve.lbd") + "\x00.txt"})
    assert r.status_code == 400 and "NUL" in r.json()["detail"]
