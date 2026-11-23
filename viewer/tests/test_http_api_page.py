"""The HTTP API page names every route the viewer has, and only those (plan 23, F-407).

Each table row of docs/developers/http-api.md starts with its routes, `METHOD /api/path`; a row
may name a second method of the same path (`GET /api/x` / `POST`) or a second route. Path
parameters are compared without their names (`{id}` and `{page_id}` are the same place)."""

import re
from pathlib import Path

from fastapi.routing import APIRoute

PAGE = Path(__file__).resolve().parents[2] / "docs" / "developers" / "http-api.md"
ROUTE = re.compile(r"`(GET|POST|PUT|DELETE) (/api/[^`\s]*)`(?:\s*/\s*`(GET|POST|PUT|DELETE)`)?")


def _shape(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path.split("?")[0])


def documented():
    out = set()
    for line in PAGE.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        first = line.split("|")[1]
        for method, path, other in ROUTE.findall(first):
            out.add((method, _shape(path)))
            if other:
                out.add((other, _shape(path)))
    return out


def test_every_route_is_on_the_page_and_nothing_else(client):
    routes = {(m, _shape(r.path)) for r in client.app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/")
              for m in r.methods if m != "HEAD"}
    page = documented()
    assert sorted(routes - page) == [], "routes the HTTP API page doesn't describe"
    assert sorted(page - routes) == [], "routes on the HTTP API page that the viewer doesn't have"
