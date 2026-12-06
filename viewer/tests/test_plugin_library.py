"""Plan 30e step 3d.9: the Library's columns from plugins (plugin_library.py), with LBD's test
plugin (tests/plugins/lbd-demo, its extractor `counts`: per file its number of values and its
title's first word) loaded for development. Columns appear and sort; search finds by them; a
missing plugin's column is dropped with a note; the setting is checked on its own."""

import json
import time

import lbd
import numpy as np
import pytest
from fastapi.testclient import TestClient

from lbd_viewer.config import Config
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"
VALUES = "plugins.lbd-demo.values"
WORD = "plugins.lbd-demo.first_word"


def _file(path, title, n_values):
    d = lbd.Dataset(title=title)
    d.add_axis("x", np.arange(5.0))
    for k in range(n_values):
        d.add_value(f"v{k}", np.arange(5.0) * k, axes="x")
    d.save(path)


@pytest.fixture()
def folder(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    _file(root / "a.lbd", "alpha one", 1)
    _file(root / "b.lbd", "beta two", 3)
    _file(root / "c.lbd", "", 2)                     # no title: no first word
    return root


def _viewer(cfg, folder, plugins=True):
    state = AppState(cfg, token="t")
    state.preview_processes = False
    if plugins:
        state.plugins.use_options(dev_folders=[DEMO])
    else:
        state.plugins.use_options(no_plugins=True)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(folder)}).raise_for_status()
    state.library.scan()
    return client, state


@pytest.fixture()
def viewer(cfg, folder):
    client, state = _viewer(cfg, folder)
    yield client, state
    state.close()


def rows(client, **params):
    r = client.get("/api/library/list", params={"limit": 50, **params})
    assert r.status_code == 200, r.text
    return r.json()["rows"]


def values_made(client, **params):
    """The rows once every file's values are made (the background thread makes them)."""
    end = time.monotonic() + 60
    while time.monotonic() < end:
        rs = rows(client, **params)
        if rs and all(VALUES in r["plugin_values"] for r in rs):
            return rs
        time.sleep(0.1)
    raise AssertionError(f"the plugin's values weren't made: {rs}")


def choose(client, *ids):
    r = client.put("/api/library/plugin-columns", json={"columns": [{"id": i, "width": None} for i in ids]})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_columns_offered_and_none_shown_until_chosen(viewer):
    client, state = viewer
    got = client.get("/api/library/plugin-columns").json()
    assert [(a["id"], a["title"], a["plugin_name"]) for a in got["available"]] == [
        (VALUES, "Demo values", "LBD Demo"), (WORD, "Demo first word", "LBD Demo")]
    assert got["shown"] == [] and got["notes"] == []
    # without a column chosen the list is as before: no values, and the plugin isn't called
    assert all("plugin_values" not in r for r in rows(client))
    assert state.plugins.host.processes() == []


def test_chosen_columns_get_their_values_and_sort(viewer):
    client, _ = viewer
    got = choose(client, VALUES, WORD)
    assert [c["id"] for c in got["shown"]] == [VALUES, WORD]
    by_name = {r["name"]: r["plugin_values"] for r in values_made(client)}
    assert by_name["a.lbd"][VALUES] == {"text": "1", "number": 1.0, "unit": ""}
    assert by_name["b.lbd"][VALUES]["number"] == 3.0 and by_name["b.lbd"][WORD]["text"] == "beta"
    assert WORD not in by_name["c.lbd"]                      # None: no value
    up = [r["name"] for r in rows(client, sort=VALUES, order="asc")]
    assert up == ["a.lbd", "c.lbd", "b.lbd"]
    assert [r["name"] for r in rows(client, sort=VALUES, order="desc")] == ["b.lbd", "c.lbd", "a.lbd"]
    # a column not shown can't be sorted by (as any unknown column)
    assert client.get("/api/library/list", params={"sort": "plugins.lbd-demo.nothing"}).status_code == 400


def test_search_finds_by_a_plugin_column(viewer):
    client, _ = viewer
    choose(client, VALUES, WORD)
    values_made(client)
    assert [r["name"] for r in rows(client, q=f"{WORD}:alpha")] == ["a.lbd"]
    assert sorted(r["name"] for r in rows(client, q=f"{VALUES}:>1")) == ["b.lbd", "c.lbd"]
    assert [r["name"] for r in rows(client, q=f"-{VALUES}:1..2")] == ["b.lbd"]
    # the search's parts name the field as col. (plan 35 §18; plugins. as written before is read the same)
    parsed = client.get("/api/library/parse", params={"q": f"{VALUES}:>1"}).json()
    assert parsed["problems"] == [] and parsed["parts"][0]["field"] == "col.lbd-demo.values"
    # metadata search is unchanged: meta.<key> doesn't look in plugin columns
    assert rows(client, q="meta.lbd-demo.values:3") == []


def test_values_are_made_again_when_the_file_changes(viewer, folder):
    client, state = viewer
    choose(client, VALUES)
    values_made(client)
    _file(folder / "a.lbd", "alpha one", 4)
    state.library.scan()
    end = time.monotonic() + 60
    while time.monotonic() < end:
        a = {r["name"]: r["plugin_values"] for r in rows(client)}["a.lbd"]
        if a.get(VALUES, {}).get("number") == 4.0:
            break
        time.sleep(0.1)
    assert a[VALUES]["number"] == 4.0


def test_a_missing_plugins_column_is_dropped_with_a_note_and_kept(viewer, cfg):
    client, _ = viewer
    cfg.set_plugin_columns([{"id": "plugins.lbd-gone.size", "width": 80}, {"id": VALUES, "width": None}])
    got = client.get("/api/library/plugin-columns").json()
    assert [c["id"] for c in got["shown"]] == [VALUES]
    assert got["notes"] == ["The Library column plugins.lbd-gone.size isn't shown: there is no plugin lbd-gone in "
                            "this viewer. It comes back when the plugin offers it again."]
    assert all("plugins.lbd-gone.size" not in r.get("plugin_values", {}) for r in rows(client))
    # choosing again keeps the hidden choice (after the shown ones)
    choose(client, WORD)
    assert [c["id"] for c in cfg.plugin_columns()] == [WORD, "plugins.lbd-gone.size"]
    # a column no plugin that is on offers can't be chosen
    r = client.put("/api/library/plugin-columns", json={"columns": [{"id": "plugins.lbd-gone.size", "width": None}]})
    assert r.status_code == 400 and "no plugin that is on offers" in r.json()["detail"]


def test_a_plugin_turned_off_hides_its_columns(viewer):
    client, _ = viewer
    choose(client, VALUES)
    client.post("/api/plugins/lbd-demo/off").raise_for_status()
    got = client.get("/api/library/plugin-columns").json()
    assert got["shown"] == [] and "LBD Demo is off" in got["notes"][0]
    assert all("plugin_values" not in r for r in rows(client))


def test_without_plugins_the_library_works_as_before(cfg, folder):
    cfg.set_plugin_columns([{"id": VALUES, "width": None}])
    client, state = _viewer(cfg, folder, plugins=False)
    try:
        got = client.get("/api/library/plugin-columns").json()
        assert got["available"] == [] and got["shown"] == []
        assert "plugins are off in this viewer" in got["notes"][0]
        assert sorted(r["name"] for r in rows(client)) == ["a.lbd", "b.lbd", "c.lbd"]
    finally:
        state.close()


def test_a_bad_setting_never_refuses_the_settings(tmp_path):
    cfg = Config(tmp_path / "config")
    cfg.settings_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.settings_path.write_text(json.dumps({"library": {"plugin_columns": "oops", "columns": ["name", "date"]}}),
                                 encoding="utf-8")
    assert cfg.settings()["library"]["columns"] == ["name", "date"]      # read as before
    assert cfg.plugin_columns() == []
    assert any("plugin_columns" in p for p in cfg.problems())
    # LBD's own setting of the Library is saved without losing the plugin columns' key
    cfg.set_plugin_columns([{"id": VALUES, "width": 90}])
    cfg.set_library({"columns": ["name"]})
    assert cfg.plugin_columns() == [{"id": VALUES, "width": 90}]
    with pytest.raises(ValueError):
        cfg.set_plugin_columns([{"id": "meta.x", "width": None}])


def test_a_failing_extractor_marks_its_files_with_its_words(cfg, folder, tmp_path):
    from plugin_helpers import make_plugin

    bad = make_plugin(tmp_path / "plugins", "lbd-badcols", """\
        from lbd.plugins import PluginError

        def broken(files, ctx=None):
            raise PluginError("can't count today")

        def short(files, ctx=None):
            return [{"n": 1}]
        """, """
        [[contributions.extractors]]
        name = "broken"
        title = "Broken"
        function = "PACKAGE.calls:broken"
        columns = [{ name = "b", title = "B" }]

        [[contributions.extractors]]
        name = "short"
        title = "Short"
        function = "PACKAGE.calls:short"
        columns = [{ name = "n", title = "N", unit = "Hz" }]
        """, name="Bad columns")
    state = AppState(cfg, token="t")
    state.preview_processes = False
    state.plugins.use_options(dev_folders=[bad])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    try:
        client.post("/api/roots", json={"path": str(folder)}).raise_for_status()
        state.library.scan()
        choose(client, "plugins.lbd-badcols.b", "plugins.lbd-badcols.n")
        end = time.monotonic() + 60
        while time.monotonic() < end:
            rs = rows(client)
            if all(len(r["plugin_values"]) == 2 for r in rs):
                break
            time.sleep(0.1)
        for r in rs:
            b, n = r["plugin_values"]["plugins.lbd-badcols.b"], r["plugin_values"]["plugins.lbd-badcols.n"]
            assert "can't count today" in b["error"] and "Bad columns" in b["error"]
            assert "returned a list of 1, not one value per file (3)" in n["error"]
        # said in the plugin's log too (Show in Output)
        log = (state.plugins.logs.folder / "lbd-badcols" / "plugin.log").read_text(encoding="utf-8")
        assert "not one value per file" in log
    finally:
        state.close()


# ---- review 30e #6: a failure that isn't the files' doesn't mark them; one bad file marks only itself

class _Library:
    """The Library's index for Columns._batch: files still to do, and what was put."""

    def __init__(self, paths):
        self.pending, self.put = list(paths), {}

    def plugin_pending(self, extractor, version, limit):
        return [(p, "v1", {"name": p}) for p in self.pending[:limit]]

    def put_plugin_values(self, extractor, version, keys, done):
        for path, _, values, error in done:
            self.put[path] = error or values
            self.pending.remove(path)


def _columns(paths, call):
    from types import SimpleNamespace as NS

    from lbd_viewer.plugin_library import Columns

    x = NS(title="Counts", columns=[NS(name="n", unit="")])
    found = NS(id="lbd-x", name="X", version="1.0", manifest=NS(contribution=lambda kind, name: x))
    plugins = NS(get_on=lambda pid: found, settings=NS(for_call=lambda m, kind: {}), host=NS(call=call))
    library = _Library(paths)
    return Columns(NS(library=library, plugins=plugins)), library


def _failure(cls, text="x"):
    return cls(text, plugin="lbd-x", name="X", version="1.0", title="Counts")


def test_a_busy_or_unstarted_plugin_leaves_the_files_for_the_next_round():
    from lbd_viewer.plugin_host import PluginBusy, PluginStartFailed

    for cls in (PluginBusy, PluginStartFailed):
        def call(*args, cls=cls, **kwargs):
            raise _failure(cls, "busy with other long work")

        columns, library = _columns([f"f{i}.lbd" for i in range(5)], call)
        assert columns._batch("lbd-x", "counts", "1.0") is None
        assert library.put == {} and len(library.pending) == 5      # not marked: asked again later


def test_a_crash_or_time_limit_marks_only_the_file_that_causes_it():
    """Calls are made smaller (halved, down to one file) before one file is marked."""
    from types import SimpleNamespace as NS

    from lbd_viewer.plugin_host import PluginCrashed, PluginTimeout

    for cls in (PluginCrashed, PluginTimeout):
        sizes = []

        def call(plugin_id, contribution, args, cls=cls, **kwargs):
            files = [f["path"] for f in args["parameters"]["files"]]
            sizes.append(len(files))
            if "bad.lbd" in files:
                raise _failure(cls, "X 1.0 stopped unexpectedly")
            return NS(value=[{"n": 1}] * len(files), call_id=None)

        paths = [f"f{i}.lbd" for i in range(7)] + ["bad.lbd"] + [f"g{i}.lbd" for i in range(40)]
        columns, library = _columns(paths, call)
        while columns._batch("lbd-x", "counts", "1.0") is not None:
            pass
        assert library.put["bad.lbd"] == "X 1.0 stopped unexpectedly"
        assert all(library.put[p] == {"lbd-x.n": ("1", 1.0, "")} for p in paths if p != "bad.lbd")
        assert sizes[0] == 48 and 1 in sizes
