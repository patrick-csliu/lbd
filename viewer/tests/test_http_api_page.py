"""The HTTP API pages name every route the viewer has, and only those (plan 23, F-407).

The routes are on one page per area, docs/developers/http-api-*.md (plan 25); the index,
http-api.md, has the rules they share and the routes outside /api/. Each table row starts with
its routes, `METHOD /api/path`; a row may name a second method of the same path
(`GET /api/x` / `POST`) or a second route. Path parameters are compared without their names
(`{id}` and `{page_id}` are the same place)."""

import re
from pathlib import Path

from fastapi.routing import APIRoute

DEVELOPERS = Path(__file__).resolve().parents[2] / "docs" / "developers"
PAGES = sorted(DEVELOPERS.glob("http-api*.md"))
ROUTE = re.compile(r"`(GET|POST|PUT|DELETE) (/api/[^`\s]*)`(?:\s*/\s*`(GET|POST|PUT|DELETE)`)?")


def _shape(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path.split("?")[0])


def documented():
    out = set()
    for page in PAGES:
        for line in page.read_text(encoding="utf-8").splitlines():
            if not line.startswith("| `"):
                continue
            first = line.split("|")[1]
            for method, path, other in ROUTE.findall(first):
                out.add((method, _shape(path)))
                if other:
                    out.add((other, _shape(path)))
    return out


def test_the_routes_are_on_area_pages():
    assert len(PAGES) > 1, "the HTTP API is split into docs/developers/http-api-*.md"


def test_every_route_is_on_the_page_and_nothing_else(client):
    routes = {(m, _shape(r.path)) for r in client.app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/")
              for m in r.methods if m != "HEAD"}
    page = documented()
    assert sorted(routes - page) == [], "routes the HTTP API pages don't describe"
    assert sorted(page - routes) == [], "routes on the HTTP API pages that the viewer doesn't have"
