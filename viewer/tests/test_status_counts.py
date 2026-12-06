"""Plan 35 §18: the counts in plugins' status items. A counting rule is a title and a Library search;
LBD counts it over the whole Library (`LibraryIndex.count`, the Library's own total for that
search), keeps it current (the pages are told, `status_counts_changed`), and refuses a search the
Library would read differently (`search.refused`), saying which rule and why in the plugin's log and
its problems. At most 20 rules per plugin. The new search field `col.<plugin-id>.<column>:` finds
by a plugin's Library column, so a rule can count by one."""

import copy
import sys
import time
from types import SimpleNamespace

import pytest
from test_plugin_library import VALUES, _viewer, choose, folder, rows, values_made  # noqa: F401  (fixtures)

from lbd.plugins import manifest as mf
from lbd_viewer import plugin_counts, search
from lbd_viewer.plugin_counts import StatusCounts
from plugin_helpers import TEST_PLUGINS

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

COLUMN = "col.lbd-demo.values"


@pytest.fixture()
def viewer(cfg, folder):  # noqa: F811
    client, state = _viewer(cfg, folder)
    told = []
    counts = state.status_counts
    counts.broadcast = lambda event, **data: told.append((event, data))
    yield client, state, told
    state.close()


def demo_counts(client, item="status"):
    r = client.get("/api/plugins/status-counts")
    assert r.status_code == 200, r.text
    return r.json()["plugins"]["lbd-demo"]["items"][item]


def until(check, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    raise AssertionError("not in time")


# ---- the search: which texts can be a count, and the plugins' columns


@pytest.mark.parametrize("q", ["is:starred", "no:tag", "-tag:checked", "points:>4", "name:run OR tag:x",
                               f"{COLUMN}:>2", "plugins.lbd-demo.values:>2", "meta.T:<5", "date:2026"])
def test_a_valid_search_is_counted(q):
    assert search.refused(q) is None


@pytest.mark.parametrize("q, why", [
    ("colour:red", "no field 'colour'"),
    ('"cool down', "a quote isn't closed"),
    ("name:/[/", "can't be used"),
    ("col.lbd-demo:3", "col.<plugin-id>.<column>: names a plugin and one of its Library columns"),
    ("points:many", "points"),
    ("   ", "the search is empty"),
])
def test_a_search_the_library_would_read_as_plain_text_is_refused_with_the_reason(q, why):
    assert why in search.refused(q)


def test_col_is_the_search_field_of_a_plugins_column():
    q = search.parse(f"{COLUMN}:>2 col.\"lbd x\".n:*")
    a, b = q.tree.items
    assert (a.field, a.key, a.op, a.values) == ("plugins", ["lbd-demo", "values"], ">", ["2"])
    assert (b.field, b.key) == ("plugins", ["lbd x", "n"])
    assert search.term_text(a) == f"{COLUMN}:>2"                         # written back as col.
    # as written before (plan 30e): read the same, written back as col.
    old = search.parse("plugins.lbd-demo.values:>2").tree
    assert (old.field, old.key) == ("plugins", ["lbd-demo", "values"]) and search.term_text(old) == f"{COLUMN}:>2"


def test_the_library_finds_counts_and_suggests_by_col(viewer):
    client, state, _ = viewer
    choose(client, VALUES)
    values_made(client)
    assert sorted(r["name"] for r in rows(client, q=f"{COLUMN}:>1")) == ["b.lbd", "c.lbd"]
    assert state.library.count(f"{COLUMN}:>1") == 2
    assert state.library.count(f"-{COLUMN}:1..2") == 1
    for q in ("", "is:starred", "name:a", "points:5"):                # the Library's own total
        assert state.library.count(q) == client.get("/api/library/list", params={"q": q}).json()["total"]
    fields = client.get("/api/library/suggest", params={"q": "co", "at": 2}).json()["items"]
    assert any(i["insert"] == "col." for i in fields)
    keys = client.get("/api/library/suggest", params={"q": "col.", "at": 4}).json()["items"]
    assert [(i["insert"], i["kind"], i["detail"]) for i in keys] == [
        (f"{COLUMN}:", "column", "3 files"), ("col.lbd-demo.first_word:", "column", "2 files")]


# ---- the counts, live


def test_the_manifests_counts_are_counted_and_kept_current(viewer, folder):  # noqa: F811
    client, state, told = viewer
    counts = demo_counts(client)
    assert [(c["name"], c["source"], c["count"], c["refused"]) for c in counts] == [
        ("starred", "manifest", 0, None), ("untagged", "manifest", 3, None)]
    # starring a file is pushed: the pages are told, and the count is 1
    r = client.post("/api/library/labels", json={"paths": [str(folder / "a.lbd")], "star": True})
    assert r.status_code == 200, r.text
    until(lambda: any(e == "status_counts_changed" for e, _ in told))
    assert [c["count"] for c in demo_counts(client)] == [1, 3]
    assert client.get("/api/plugins/status-counts").json()["revision"] == told[-1][1]["revision"]
    # nothing changed: nothing is told
    n = len(told)
    state.status_counts.changed()
    time.sleep(plugin_counts.QUIET + 0.5)
    assert len(told) == n


def test_the_functions_counts_come_with_its_answer(viewer):
    client, state, _ = viewer
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "status_items", "name": "status"})
    assert r.status_code == 200, r.text
    value = r.json()["result"]["value"]
    assert value == [["Digits shown", 4], {"title": "More than 4 points", "search": "points:>4"}]
    counts = demo_counts(client)
    assert [(c["title"], c["source"], c["count"]) for c in counts] == [
        ("Starred files", "manifest", 0), ("Files without a tag", "manifest", 3),
        ("More than 4 points", "function", 3)]
    # the function's next answer replaces its rules (its setting changed)
    client.put("/api/plugins/lbd-demo/settings", json={"values": {"decimals": 6}}).raise_for_status()
    client.post("/api/plugins/lbd-demo/call", json={"kind": "status_items", "name": "status"}).raise_for_status()
    assert [(c["title"], c["count"]) for c in demo_counts(client)][2:] == [("More than 6 points", 0)]


# ---- refused rules, and at most 20 (StatusCounts on its own)


def _found(**item):
    data = tomllib.loads((TEST_PLUGINS / "lbd-demo" / "src" / "lbd_demo" / "lbd-plugin.toml").read_text(encoding="utf-8"))
    data["contributions"]["status_items"] = [{"name": "s", "title": "S", "function": "lbd_demo.views:status", **item}]
    return SimpleNamespace(id="lbd-demo", name="LBD Demo", version="0.1.0", manifest=mf.parse(copy.deepcopy(data)))


class _Index:
    generation = 1

    def count(self, q):
        return len(q)


class _Logs:
    def __init__(self):
        self.lines = []

    def lbd_line(self, plugin_id, version, call_id, level, text):
        self.lines.append((plugin_id, level, text))


def _counts(found):
    logs = _Logs()
    told = []
    return StatusCounts(lambda: _Index(), lambda: [found], lambda: logs, lambda e, **d: told.append(e)), logs, told


def test_an_invalid_search_is_refused_and_said_once_in_the_log_and_the_problems():
    found = _found(counts=[{"name": "bad", "title": "Bad one", "search": "colour:red"},
                           {"name": "good", "title": "Good one", "search": "is:starred"}])
    sc, logs, _ = _counts(found)
    got = sc.answer()["plugins"]["lbd-demo"]
    bad, good = got["items"]["s"]
    assert bad["count"] is None and "no field 'colour'" in bad["refused"]
    assert good["count"] == len("is:starred") and good["refused"] is None
    assert got["problems"] == [f"Status item 's': the count “Bad one” (its manifest) isn't counted: its search "
                               f"'colour:red' is refused: {bad['refused']}. Write it as in the Library's search box."]
    sc.answer()
    assert [(lvl, text) for _, lvl, text in logs.lines] == [("Warning", got["problems"][0])]   # once


def test_at_most_20_rules_per_plugin_the_rest_refused():
    from lbd.plugins import Count

    found = _found(counts=[{"name": f"c{i}", "title": f"Count {i}", "search": "is:starred"} for i in range(18)])
    sc, logs, told = _counts(found)
    sc.from_answer(found, "s", [Count("More", "no:tag"), ("Row", 1), Count("Even more", "no:tag"),
                                Count("Too many", "no:tag")])
    rules = sc.answer()["plugins"]["lbd-demo"]["items"]["s"]
    assert len(rules) == 21 and [r["source"] for r in rules[18:]] == ["function"] * 3
    assert all(r["refused"] is None for r in rules[:20])
    assert "at most 20 counting rules" in rules[20]["refused"]
    # the function's rules are replaced by its next answer; the change is told
    sc.from_answer(found, "s", [("Row", 2)])
    assert len(sc.answer()["plugins"]["lbd-demo"]["items"]["s"]) == 18
    assert told == ["status_counts_changed"]


def test_a_count_crosses_between_the_plugin_and_lbd():
    from lbd.plugins import Count
    from lbd.plugins.calling import decode, encode

    arrays = []
    sent = encode([Count("Starred", "is:starred"), ("a", 1)], arrays)
    assert sent[0] == {"$type": "Count", "fields": {"title": "Starred", "search": "is:starred"}}
    assert decode(sent, arrays) == [Count("Starred", "is:starred"), ["a", 1]]
