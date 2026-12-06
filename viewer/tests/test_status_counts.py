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
    assert state.library.count(f"{COLUMN}:>1") == (2, None)
    assert state.library.count(f"-{COLUMN}:1..2") == (1, None)
    for q in ("", "is:starred", "name:a", "points:5"):                # the Library's own total
        assert state.library.count(q) == (client.get("/api/library/list", params={"q": q}).json()["total"], None)
    fields = client.get("/api/library/suggest", params={"q": "co", "at": 2}).json()["items"]
    assert any(i["insert"] == "col." for i in fields)
    keys = client.get("/api/library/suggest", params={"q": "col.", "at": 4}).json()["items"]
    assert [(i["insert"], i["kind"], i["detail"]) for i in keys] == [
        (f"{COLUMN}:", "column", "3 files"), ("col.lbd-demo.first_word:", "column", "2 files")]


# ---- the counts, live


def test_the_manifests_counts_are_counted_and_kept_current(viewer, folder):  # noqa: F811
    client, state, told = viewer
    counts = demo_counts(client)
    assert [(c["name"], c["source"], c["count"], c["refused"], c["unchecked"]) for c in counts] == [
        ("starred", "manifest", 0, None, None), ("untagged", "manifest", 3, None, None)]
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
    status = {"indexing": False}

    def count(self, q, if_free=False):
        return len(q), None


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


# ---- a count is never too low, and counting gives way to the user's work (safety review 1, 2)


def test_a_pattern_that_left_files_unchecked_gives_no_count_but_why(viewer, monkeypatch):
    """The Library's search says how many files a /pattern/ didn't check (its time limit, the
    workers busy); a count of it would be too low, so it isn't one: null, with the reason."""
    client, state, _ = viewer
    real = type(state.library)._patterns

    def patterns(self, tree, *a, **k):
        resolved, _ = real(self, tree, *a, **k)
        return resolved, [{"start": 0, "end": 0, "as_text": False, "message":
                           "the pattern took too long: 2 files not checked (the list shows what it found; "
                           "narrow the search with other parts first)"}]

    monkeypatch.setattr(type(state.library), "_patterns", patterns)
    assert state.library.count("name:/a/") == (1, "the pattern took too long: 2 files not checked")
    found = _found(counts=[{"name": "p", "title": "By pattern", "search": "name:/a/"}])
    sc = StatusCounts(lambda: state.library, lambda: [found], lambda: _Logs(), lambda e, **d: None)
    (rule,) = sc.answer()["plugins"]["lbd-demo"]["items"]["s"]
    assert rule["count"] is None and rule["unchecked"] == "the pattern took too long: 2 files not checked"


def test_a_pattern_isnt_counted_in_the_background_while_the_workers_run_a_search(viewer, monkeypatch):
    client, state, _ = viewer
    from lbd_viewer import library, workers

    monkeypatch.setattr(workers.Pool, "busy", property(lambda self: True))
    n, why = state.library.count("name:/a/", if_free=True)
    assert n is None and why == "the Library's search is busy with a pattern"
    assert state.library.count("is:starred", if_free=True) == (0, None)      # no pattern: counted
    assert state.library.count("name:/a/")[0] == 1                           # a page asking: counted
    assert library.pattern_pool().busy                                       # (the patched pool)


class _Counting:
    """An index that records each count, with a generation and an indexing state to change."""

    def __init__(self, answers=None):
        self.generation, self.status, self.asked = 1, {"indexing": False}, []
        self.answers = list(answers or [])

    def count(self, q, if_free=False):
        self.asked.append((q, if_free))
        return self.answers.pop(0) if self.answers else (7, None)


def _counting(index):
    found = _found(counts=[{"name": "c", "title": "C", "search": "is:starred"}])
    told = []
    sc = StatusCounts(lambda: index, lambda: [found], lambda: _Logs(), lambda e, **d: told.append(d["revision"]))
    return sc, told


def test_a_page_asking_is_served_the_counts_last_made(monkeypatch):
    """GET counts nothing again: a rule counted before is served as last made (the thread counts
    after a change), a rule never counted is counted once, however many pages ask at once."""
    import threading

    index = _Counting()
    sc, _ = _counting(index)
    pages = [threading.Thread(target=sc.answer) for _ in range(6)]
    for t in pages:
        t.start()
    for t in pages:
        t.join(10)
    assert index.asked == [("is:starred", False)]
    index.generation = 2                                                     # the index changed
    assert sc.answer()["plugins"]["lbd-demo"]["items"]["s"][0]["count"] == 7
    assert len(index.asked) == 1                                             # served, not counted
    sc.answer(fresh=True)                                                    # the thread's counting
    assert index.asked[1:] == [("is:starred", True)]


def test_counting_waits_while_the_library_is_indexed_and_runs_at_most_every_min_gap(monkeypatch):
    monkeypatch.setattr(plugin_counts, "QUIET", 0.05)
    monkeypatch.setattr(plugin_counts, "MIN_GAP", 1.0)
    index = _Counting()
    sc, _ = _counting(index)
    index.status["indexing"] = True
    sc.start()
    try:
        sc.changed()
        time.sleep(0.5)
        assert index.asked == []                                             # not while indexing
        index.status["indexing"] = False
        until(lambda: len(index.asked) == 1)
        start = time.monotonic()
        for g in range(3, 8):                                                # changes in a row
            index.generation = g
            sc.changed()
            time.sleep(0.1)
        until(lambda: len(index.asked) >= 2)
        assert time.monotonic() - start >= 0.8                               # not before MIN_GAP
        time.sleep(0.3)
        assert len(index.asked) == 2                                         # the burst counted once
    finally:
        sc.stop()


def test_a_count_not_whole_is_made_again_later_by_itself(monkeypatch):
    monkeypatch.setattr(plugin_counts, "QUIET", 0.05)
    monkeypatch.setattr(plugin_counts, "MIN_GAP", 0.1)
    monkeypatch.setattr(plugin_counts, "RETRY", 0.3)
    index = _Counting([(None, "busy")] * 2)        # the first counts, then the thread's first
    sc, told = _counting(index)
    first = sc.answer()["plugins"]["lbd-demo"]["items"]["s"][0]
    assert first["count"] is None and first["unchecked"] == "busy"
    sc.start()
    try:
        sc.changed()
        until(lambda: told)                                                  # counted again, the pages told
        rule = sc.answer()["plugins"]["lbd-demo"]["items"]["s"][0]
        assert (rule["count"], rule["unchecked"]) == (7, None)
    finally:
        sc.stop()


def test_no_count_before_the_library_has_read_the_folders_once(monkeypatch):
    """Review p35-install #3: an index made afresh holds no file until its first read of the folders
    ends; a count then would be 0, too low. It is null with why, and made when the read has ended
    (the pages told)."""
    monkeypatch.setattr(plugin_counts, "QUIET", 0.05)
    monkeypatch.setattr(plugin_counts, "MIN_GAP", 0.1)
    index = _Counting()
    index.status["scans"] = 0                                                # still reading the folders
    sc, told = _counting(index)
    rule = sc.answer()["plugins"]["lbd-demo"]["items"]["s"][0]
    assert (rule["count"], rule["unchecked"]) == (None, "the Library is still reading your folders")
    assert index.asked == []
    sc.start()
    try:
        time.sleep(0.5)
        assert index.asked == []                                             # waits for the read
        index.status["scans"] = 1
        until(lambda: told)
        rule = sc.answer()["plugins"]["lbd-demo"]["items"]["s"][0]
        assert (rule["count"], rule["unchecked"]) == (7, None)
    finally:
        sc.stop()


def test_the_viewers_counts_wait_for_the_librarys_first_read(cfg, folder, monkeypatch):  # noqa: F811
    from lbd_viewer.library import LibraryIndex

    with monkeypatch.context() as m:
        m.setattr(LibraryIndex, "scan", lambda self, folders=None: None)     # _viewer's own read: not yet
        client, state = _viewer(cfg, folder)
    try:
        assert state.library.status["scans"] == 0
        counts = demo_counts(client)
        assert {(c["count"], c["unchecked"]) for c in counts} == {(None, plugin_counts.FIRST_READ)}
        state.status_counts.start()
        state.library.scan()                                                 # the first read ends
        until(lambda: [c["count"] for c in demo_counts(client)] == [0, 3])
    finally:
        state.close()
