"""A log per plugin (plugin_log.py, plan 30c step 1d): each call's lines in its own plugin's log with
its call id and level, never in another plugin's; LBD's own lines around each call (asked, took,
worked or failed with the traceback) without data values; rotation keeps one older file; Debug and
Trace written only with Write Debug (the settings group `plugins`, checked alone) or for a plugin
loaded with --plugin-dev, whose lines are also printed to the terminal; the plugins' views in
/api/output."""

import io
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lbd.io import A_PLUGIN
from lbd_viewer import log, plugin_log
from lbd_viewer import plugin_host as ph
from lbd_viewer.config import Config
from lbd_viewer.plugin_state import Plugins
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, commands, found, make_plugin

REPO = Path(__file__).resolve().parents[2]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"
CRASH = TEST_PLUGINS / "lbd-crash"
# numbers no line would hold by chance: none of them may reach LBD's own lines
KNOWN = [123.456789, 987.654321]


# ---- the log file -------------------------------------------------------------------------------


def test_a_line_in_the_one_format_and_read_back(tmp_path):
    logs = plugin_log.PluginLogs(tmp_path)
    logs.lbd_line("lbd-demo", "0.1.0", 17, "Error", "failed", "Traceback (most recent call last):\n  boom")
    logs.plugin_line("lbd-demo", "0.1.0", None, "Info", "a line of its own")
    text = plugin_log.path_of(tmp_path, "lbd-demo").read_text(encoding="utf-8")
    first, second, third, fourth = text.splitlines()
    assert first.endswith(f" ERROR [LBD {log.VERSION_SHOWN}] [lbd-demo 0.1.0] [LBD] [call 17] failed")
    assert second == "    Traceback (most recent call last):" and third == "      boom"
    assert fourth.endswith("INFO [LBD " + log.VERSION_SHOWN + "] [lbd-demo 0.1.0] [plugin] a line of its own")
    a, b = plugin_log.read(plugin_log.path_of(tmp_path, "lbd-demo"))
    assert (a["level"], a["cause"], a["plugin"], a["who"], a["call"], a["text"]) == ("Error", A_PLUGIN, "lbd-demo", "LBD", 17, "failed")
    assert a["detail"] == "Traceback (most recent call last):\n  boom"
    assert (b["who"], b["call"], b["level"]) == ("plugin", None, "Info")
    logs.close()


def test_debug_and_trace_only_with_write_debug_or_development(tmp_path):
    debug, dev = set(), set()
    terminal = io.StringIO()
    logs = plugin_log.PluginLogs(tmp_path, development=dev.__contains__, debug=debug.__contains__, terminal=terminal)
    for level in ("Trace", "Debug", "Info"):
        logs.plugin_line("lbd-a", "1.0", 1, level, f"{level} before")
    debug.add("lbd-a")
    for level in ("Trace", "Debug"):
        logs.plugin_line("lbd-a", "1.0", 2, level, f"{level} with Write Debug")
        logs.plugin_line("lbd-b", "1.0", 2, level, f"{level} of another plugin")
    assert terminal.getvalue() == ""                      # only with --plugin-dev
    dev.add("lbd-b")                                      # lbd-b loaded with --plugin-dev, lbd-c not
    logs.plugin_line("lbd-b", "1.0", 3, "Debug", "Debug in development")
    logs.plugin_line("lbd-c", "1.0", 4, "Debug", "Debug of a plugin not in development")
    logs.plugin_line("lbd-c", "1.0", 4, "Info", "Info of a plugin not in development")
    texts = [x["text"] for x in plugin_log.read(plugin_log.path_of(tmp_path, "lbd-a"))]
    assert texts == ["Info before", "Trace with Write Debug", "Debug with Write Debug"]
    assert [x["text"] for x in plugin_log.read(plugin_log.path_of(tmp_path, "lbd-b"))] == ["Debug in development"]
    assert [x["text"] for x in plugin_log.read(plugin_log.path_of(tmp_path, "lbd-c"))] == ["Info of a plugin not in development"]
    assert "[lbd-b 1.0] [plugin] [call 3] Debug in development" in terminal.getvalue()
    assert "lbd-c" not in terminal.getvalue()             # only the --plugin-dev plugins print to the terminal
    logs.close()


def test_rotation_keeps_one_older_file(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "MAX_BYTES", 2000)
    logs = plugin_log.PluginLogs(tmp_path)
    for i in range(200):
        logs.plugin_line("lbd-a", "1.0", i, "Info", f"line {i:04d} " + "x" * 40)
    logs.close()
    folder = tmp_path / "lbd-a"
    assert sorted(p.name for p in folder.iterdir()) == ["plugin.log", "plugin.log.1"]
    lines = plugin_log.read(folder / "plugin.log")
    assert lines[-1]["text"].startswith("line 0199") and len(lines) < 200
    assert [x["call"] for x in lines] == sorted(x["call"] for x in lines)   # the older file's first


def test_removed_with_the_plugin(tmp_path):
    logs = plugin_log.PluginLogs(tmp_path)
    logs.plugin_line("lbd-a", "1.0", 1, "Info", "hello")
    assert logs.files() == {"lbd-a": tmp_path / "lbd-a" / "plugin.log"}
    logs.remove("lbd-a")
    assert not (tmp_path / "lbd-a").exists() and logs.files() == {}


# ---- the plugin host writes them ----------------------------------------------------------------

ECHO = """\
from lbd.plugins import log


def echo(x, y, ctx=None):
    log.info("got %d numbers", len(y))
    return float(x)
"""


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    root = tmp_path_factory.mktemp("plugins")
    echo = make_plugin(root, "lbd-echo", ECHO, commands("echo"), name="Echo")
    plugins = {f.id: f for f in (found(echo), found(CRASH))}
    logs = plugin_log.PluginLogs(root / "logs")
    h = ph.PluginHost(plugins.__getitem__, plugin_log=logs, warm=False, cache_root=root / "cache", reap_every=None)
    h.folder = root / "logs"
    yield h
    h.close()
    logs.close()


def _lines(host, plugin_id):
    return plugin_log.read(plugin_log.path_of(host.folder, plugin_id))


def test_each_calls_lines_in_its_own_plugins_log_with_its_call_id(host):
    printed = host.call("lbd-crash", "commands/print")
    with pytest.raises(ph.PluginFailure) as e:
        host.call("lbd-crash", "commands/crash")
    echoed = host.call("lbd-echo", "commands/echo", {"x": KNOWN[0]}, {"y": np.array(KNOWN)})
    crash, echo = _lines(host, "lbd-crash"), _lines(host, "lbd-echo")
    of = lambda lines, call: [(x["who"], x["level"], x["text"]) for x in lines if x["call"] == call]   # noqa: E731
    p = of(crash, printed.call_id)
    assert p[0][:2] == ("LBD", "Info") and p[0][2].startswith("asked: commands/print (Print)")
    assert ("plugin", "Info", "printed to stdout") in p and ("plugin", "Warning", "printed to stderr") in p
    assert p[-1][:2] == ("LBD", "Info") and p[-1][2].startswith("worked in ")
    c = [x for x in crash if x["call"] == e.value.call_id]
    assert c[0]["text"].startswith("asked: commands/crash") and c[-1]["level"] == "Error"
    assert c[-1]["text"].startswith("failed (fault) after ") and "ValueError: crash on purpose" in c[-1]["text"]
    assert "crash on purpose" in c[-1]["detail"] and "calls.py" in c[-1]["detail"]          # the traceback
    assert ("plugin", "Info", "got 2 numbers") in of(echo, echoed.call_id)
    # never in another plugin's log
    assert all(x["plugin"] == "lbd-crash" for x in crash) and all(x["plugin"] == "lbd-echo" for x in echo)
    assert not {x["call"] for x in echo} & {printed.call_id, e.value.call_id}


def test_lbds_own_lines_never_carry_data_values(host):
    r = host.call("lbd-echo", "commands/echo", {"x": KNOWN[1]}, {"y": np.array(KNOWN)})
    mine = [x for x in _lines(host, "lbd-echo") if x["call"] == r.call_id and x["who"] == "LBD"]
    asked = mine[0]["text"]
    assert asked == "asked: commands/echo (Echo) with parameters x; array y (float64, (2,))", asked
    for x in mine:
        assert not any(str(k)[:6] in x["text"] + x["detail"] for k in KNOWN), x


def test_warnings_and_a_time_limit_are_in_the_log(host):
    with pytest.raises(ph.PluginTimeout) as e:
        host.call("lbd-crash", "commands/hang", limit=1)
    (last,) = [x for x in _lines(host, "lbd-crash") if x["call"] == e.value.call_id][-1:]
    assert last["level"] == "Error" and last["text"].startswith("failed (timeout)") and "took longer than 1 s" in last["text"]


# ---- Write Debug: the settings group `plugins` --------------------------------------------------


def test_a_bad_plugins_group_gives_its_defaults_and_a_note_and_the_rest_is_read(tmp_path):
    cfg = Config(tmp_path)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    cfg.add_root(str(data_dir))
    stored = json.loads(cfg.settings_path.read_text(encoding="utf-8"))
    for bad in ("text", {"debug": "lbd-a"}, {"debug": ["not an id"]}):
        cfg.settings_path.write_text(json.dumps({**stored, "plugins": bad}), encoding="utf-8")
        assert cfg.settings()["roots"] == [str(data_dir.resolve())]        # never refused whole
        assert cfg.plugin_settings() == {"debug": []}
        (note,) = [p for p in cfg.problems() if "plugin" in p]
        assert "the plugin settings' defaults are used" in note
        # not an object: its automations are gone too, and the note says so (plan 30h, finding 10)
        assert ("no background automation runs" in note) == (not isinstance(bad, dict))
    assert cfg.set_plugin_debug("lbd-a", True) == ["lbd-a"]                 # a bad group replaced when saved
    assert cfg.plugin_settings() == {"debug": ["lbd-a"]} and not [p for p in cfg.problems() if "plugin" in p]
    assert cfg.set_plugin_debug("lbd-b", True) == ["lbd-a", "lbd-b"]
    assert cfg.set_plugin_debug("lbd-a", False) == ["lbd-b"]
    assert cfg.settings()["roots"] == [str(data_dir.resolve())]
    saved = json.loads(cfg.settings_path.read_text(encoding="utf-8"))
    saved["plugins"]["newer"] = 1                                          # a newer LBD's key: kept, not refused
    cfg.settings_path.write_text(json.dumps(saved), encoding="utf-8")
    assert cfg.plugin_settings() == {"debug": ["lbd-b"]}
    cfg.set_plugin_debug("lbd-c", True)
    assert json.loads(cfg.settings_path.read_text(encoding="utf-8"))["plugins"]["newer"] == 1


def test_write_debug_reaches_the_plugins_log(tmp_path):
    plugins = Plugins(tmp_path / "config", environment=False)
    plugins.logs.plugin_line("lbd-a", "1.0", 1, "Debug", "not yet")
    plugins.set_debug("lbd-a", True)
    plugins.logs.plugin_line("lbd-a", "1.0", 2, "Debug", "now")
    assert [x["text"] for x in plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-a"))] == ["now"]
    assert Plugins(tmp_path / "config", environment=False).debug_on("lbd-a")   # kept for the next start
    plugins.close()


# ---- the views in /api/output -------------------------------------------------------------------


@pytest.fixture()
def viewer(cfg, data_dir):
    state = AppState(cfg, token="t")
    state.plugins = Plugins(cfg.dir, environment=False, dev_folders=[HELLO, CRASH],
                            data_folders=lambda: cfg.settings()["roots"])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


def test_a_view_per_plugin_with_only_its_lines_and_all_mixes_them_by_time(viewer, capsys):
    client, state = viewer
    views = client.get("/api/output").json()["views"]
    assert [v["id"] for v in views] == ["files", "lbd", "lbd-hello", "lbd-crash", "all"]   # by name: Hello, LBD crash
    hello = next(v for v in views if v["id"] == "lbd-hello")
    assert hello == {"id": "lbd-hello", "name": "Hello", "causes": [A_PLUGIN], "plugin": "lbd-hello",
                     "debug": False, "development": True}
    assert client.post("/api/plugins/lbd-hello/call", json={"kind": "commands", "name": "hello"}).json() == {
        "result": {"value": "Hello, world!", "warnings": [], "call_id": 1, "seconds": pytest.approx(0, abs=60),
                   "plugin": "lbd-hello", "version": "0.1.0"}}
    failed = client.post("/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "crash"}).json()
    assert failed["plugin"] == "lbd-crash" and failed["call"] == 2

    lines = client.get("/api/output", params={"view": "lbd-hello"}).json()["lines"]
    assert lines and all(x["plugin"] == "lbd-hello" and x["cause"] == A_PLUGIN for x in lines)
    assert lines[0]["text"].startswith("loaded for development (--plugin-dev) from ")
    said = [x for x in lines if x["text"] == "said hello to world"]
    assert said and said[0]["who"] == "plugin" and said[0]["call"] == 1
    crash = client.get("/api/output", params={"view": "lbd-crash"}).json()["lines"]
    of_call = [x for x in crash if x["call"] == failed["call"]]           # Show in Output's filter
    assert of_call[-1]["level"] == "Error" and "crash on purpose" in of_call[-1]["detail"]
    assert all(x["plugin"] == "lbd-crash" for x in crash)

    everything = client.get("/api/output", params={"view": "all"}).json()["lines"]
    assert {x.get("plugin") for x in everything} >= {None, "lbd-hello", "lbd-crash"}
    assert [x["time"] for x in everything] == sorted(x["time"] for x in everything)
    ids = [x["id"] for x in everything]
    assert ids == sorted(ids, key=log._key) and len(set(ids)) == len(ids)
    after = client.get("/api/output", params={"view": "all", "after": ids[-1]}).json()["lines"]
    assert after == []
    for view in ("files", "lbd"):                                       # never in LBD's views
        assert not [x for x in client.get("/api/output", params={"view": view}).json()["lines"] if x.get("plugin")]
    assert "said hello to world" in capsys.readouterr().err                # --plugin-dev: also the terminal


def test_a_plugins_failure_is_one_line_in_all(viewer):
    """Plan 30h, finding 6: a failed call is said once, in the plugin's log (with its call), not
    also in LBD's viewer.log: All (and the status bar's count over it) has it once."""
    client, state = viewer
    failed = client.post("/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "crash"}).json()
    everything = client.get("/api/output", params={"view": "all"}).json()["lines"]
    said = [x for x in everything if "crash on purpose" in x["text"]]
    assert len(said) == 1 and said[0]["plugin"] == "lbd-crash" and said[0]["call"] == failed["call"]
    assert said[0]["level"] == "Error"


def test_lbds_records_of_a_plugins_lines_are_in_its_file_and_said_once(viewer, tmp_path):
    """Recheck N5: what the file watcher refused in a call and what LBD wrote into a data file for
    a plugin are in viewer.log as LBD's records (a plugin's lines never rotate them away), but
    Output reads them in the plugin's log: All and the status bar's count have each once."""
    import logging

    client, state = viewer
    path = log.setup(state.config.dir)
    log.write("Warning", "Hello 0.1.0, call 3: the file watcher refused 2 changes; the first: …", cause=A_PLUGIN,
              record="lbd-hello")
    log.write("Warning", "a plugin's warning of its own in LBD's log", cause=A_PLUGIN)
    for h in logging.getLogger(log.LOGGER).handlers:
        h.flush()
    text = path.read_text(encoding="utf-8")
    assert f"[{A_PLUGIN}] [record lbd-hello] Hello 0.1.0, call 3: the file watcher refused" in text      # kept in the file
    (kept,) = [x for x in log.parse(text) if "refused 2 changes" in x["text"]]
    assert kept["record"] == "lbd-hello" and kept["text"].startswith("Hello 0.1.0, call 3:")
    for view in ("all", "files", "lbd"):
        lines = client.get("/api/output", params={"view": view}).json()["lines"]
        assert not [x for x in lines if "refused 2 changes" in x["text"]], view
    everything = client.get("/api/output", params={"view": "all"}).json()["lines"]
    assert [x for x in everything if x["text"] == "a plugin's warning of its own in LBD's log"]   # not a record: as before


def test_lbds_own_lines_a_plugins_log_holds_are_records_too(viewer):
    """The main session (after recheck N5): "LBD removed the results…" (LBD's own act, cause LBD)
    is in the plugin's log and, as a record, in viewer.log: said and counted once; for a plugin
    not in this viewer (no log of its own here) it is LBD's line as before."""
    import logging

    from lbd_viewer import plugin_results as pr

    client, state = viewer
    log.setup(state.config.dir)
    pr._record(None, "lbd-hello", "LBD removed the results of the plugin lbd-hello from x.lbd, as the user asked",
               record=True)
    pr._record(None, "lbd-gone", "LBD removed the results of the plugin lbd-gone from x.lbd, as the user asked")
    for h in logging.getLogger(log.LOGGER).handlers:
        h.flush()
    text = log.path_of(state.config.dir).read_text(encoding="utf-8")
    assert "[LBD] [record lbd-hello] LBD removed the results of the plugin lbd-hello" in text
    for view in ("all", "lbd"):
        lines = [x["text"] for x in client.get("/api/output", params={"view": view}).json()["lines"]]
        assert not [t for t in lines if "plugin lbd-hello from" in t], view
        assert [t for t in lines if "plugin lbd-gone from" in t], view


def test_a_record_whose_plugins_log_isnt_read_with_it_is_shown(viewer, tmp_path):
    """Safety review 9: a record is left out of Output only when the log of the plugin that holds the
    line is mixed into the same answer. A plugin removed (its log gone), or a record of an older
    LBD that doesn't name its plugin: shown, never lost."""
    import logging

    client, state = viewer
    path = log.setup(state.config.dir)
    log.write("Warning", "Gone 1.0, call 1: the file watcher refused 1 change; the first: …", cause=A_PLUGIN,
              record="lbd-gone")
    for h in logging.getLogger(log.LOGGER).handlers:
        h.flush()
    lines = [x["text"] for x in client.get("/api/output", params={"view": "all"}).json()["lines"]]
    assert [t for t in lines if t.startswith("Gone 1.0, call 1:")]
    assert "lbd-gone" not in {v["id"] for v in client.get("/api/output").json()["views"]}
    older = tmp_path / "older.log"
    older.write_text("2026-12-01 10:00:00.000 WARNING [LBD 3.2.0] [a plugin] [record] Old 1.0: refused\n", encoding="utf-8")
    (line,) = log.parse(older.read_text(encoding="utf-8"))
    assert line["record"] is True and line["text"] == "Old 1.0: refused"
    mixed = {"lbd-hello": tmp_path / "hello" / "plugin.log"}                  # a plugin's log read with it
    assert [x["text"] for x in log.read(older, plugins=mixed)] == ["Old 1.0: refused"]


def test_lbd_writes_its_own_line_when_a_plugins_log_cant_be_written(viewer, monkeypatch, caplog):
    """A line meant for the plugin's log and, as a record, LBD's: when the plugin's log can't be
    written, LBD's line is LBD's own (not a record), saying so."""
    from types import SimpleNamespace

    client, state = viewer

    def broken(*a, **k):
        raise OSError("the disk is full")

    monkeypatch.setattr(state.plugins.logs, "lbd_line", broken)
    found = SimpleNamespace(id="lbd-hello", name="Hello", version="0.1.0")
    with caplog.at_level("WARNING", logger=log.LOGGER):
        state.plugins._log(found, "Warning", "its drawing parts are left out", viewer=False, record=True)
    (said,) = [r for r in caplog.records if "drawing parts are left out" in r.getMessage()]
    assert "its own log couldn't be written: the disk is full" in said.getMessage()
    assert not getattr(said, "record", None)


def test_write_debug_through_the_route(viewer):
    client, state = viewer
    client.get("/api/output")
    assert client.put("/api/output/debug", json={"plugin": "lbd-hello", "on": True}).json() == {"debug": ["lbd-hello"]}
    hello = next(v for v in client.get("/api/output").json()["views"] if v["id"] == "lbd-hello")
    assert hello["debug"] is True
    assert client.put("/api/output/debug", json={"plugin": "lbd-hello"}).status_code == 400
    assert client.get("/api/output", params={"view": "lbd-nothing"}).status_code == 400


def test_no_plugin_views_with_no_plugins(cfg, data_dir):
    logs = plugin_log.PluginLogs(Plugins(cfg.dir, environment=False).folder)
    logs.plugin_line("lbd-a", "1.0", 1, "Info", "from an earlier run")
    logs.close()
    state = AppState(cfg, token="t")
    state.plugins = Plugins(cfg.dir, environment=False, enabled=False)
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    answer = client.get("/api/output").json()
    assert [v["id"] for v in answer["views"]] == ["files", "lbd", "all"]
    assert not [x for x in answer["lines"] if x.get("plugin")]
    state.close()


def test_on_off_added_and_refused_are_in_the_plugins_log_and_lbds(cfg, tmp_path):
    plugins = Plugins(cfg.dir, environment=False)
    log.setup(cfg.dir)
    plugins.add(str(HELLO))
    plugins.turn_on("lbd-hello")
    plugins.turn_off("lbd-hello")
    broken = make_plugin(tmp_path, "lbd-broken", "", commands("x"), name="Broken")
    toml = broken / "src" / "lbd_broken" / "lbd-plugin.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace('requires_lbd = ">=3.1"', 'requires_lbd = ">=99"'),
                    encoding="utf-8")
    plugins.add(str(broken))
    plugins.found()
    texts = [x["text"] for x in plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-hello"))]
    assert texts[0].startswith("added from ") and texts[1].startswith("turned on (development") and texts[2] == "turned off"
    (refused,) = plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-broken"))[-1:]
    assert refused["level"] == "Warning" and refused["text"].startswith("can't be used: ") and "99" in refused["text"]
    viewer_lines = [x["text"] for x in log.read(log.path_of(cfg.dir))]
    assert "Hello 0.1.0: turned off" in viewer_lines
    assert any(t.startswith("Broken 0.1.0: can't be used: ") for t in viewer_lines)
    plugins.remove("lbd-hello")
    assert not plugin_log.path_of(plugins.folder, "lbd-hello").exists()
    assert "Hello 0.1.0: removed" in " ".join(x["text"] for x in log.read(log.path_of(cfg.dir)))
    plugins.close()


def test_plugin_dev_writes_debug_and_prints_only_for_its_own_plugins(cfg):
    """Lane 1d's note (plan 30d, 2a): `--plugin-dev` writes Debug and prints to the terminal only
    for the plugins loaded with it; a plugin added in the viewer in the same run logs as usual."""
    plugins = Plugins(cfg.dir, environment=False, dev_folders=[HELLO])
    plugins.add(str(CRASH))                               # added (development folder), not --plugin-dev
    plugins.found()
    assert plugins.plugin_dev_id("lbd-hello") and not plugins.plugin_dev_id("lbd-crash")
    assert not plugins.plugin_dev_id("lbd-nothing")
    terminal = io.StringIO()
    plugins.logs.terminal = terminal
    plugins.logs.plugin_line("lbd-hello", "0.1.0", 1, "Debug", "debug of the plugin in development")
    plugins.logs.plugin_line("lbd-crash", "0.1.0", 2, "Debug", "debug of the added plugin")
    plugins.logs.plugin_line("lbd-crash", "0.1.0", 2, "Info", "info of the added plugin")
    hello = [x["text"] for x in plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-hello"))]
    crash = [x["text"] for x in plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-crash"))]
    assert "debug of the plugin in development" in hello
    assert "debug of the added plugin" not in crash and "info of the added plugin" in crash
    assert "debug of the plugin in development" in terminal.getvalue()
    assert "lbd-crash" not in terminal.getvalue()
    plugins.close()


def test_the_output_view_says_development_only_for_plugin_dev_plugins(cfg, data_dir):
    state = AppState(cfg, token="t")
    state.plugins = Plugins(cfg.dir, environment=False, dev_folders=[HELLO])
    state.plugins.add(str(CRASH))
    state.plugins.logs.lbd_line("lbd-crash", "0.1.0", None, "Info", "a line, so it has a log")
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    views = {v["id"]: v for v in client.get("/api/output").json()["views"]}
    assert views["lbd-hello"]["development"] is True and views["lbd-crash"]["development"] is False
    state.close()


def test_plugin_dev_warns_of_an_installed_copy_of_its_package(cfg, tmp_path, monkeypatch):
    """The main session (plan 35): `lbd-view --plugin-dev` says, in the plugin's log, LBD's and the
    terminal, when the plugin's package is also installed elsewhere: its process would import that
    copy instead of the source."""
    site = tmp_path / "site-packages"
    (site / "lbd_hello").mkdir(parents=True)
    (site / "lbd_hello" / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(site))
    plugins = Plugins(cfg.dir, environment=False, dev_folders=[HELLO])
    terminal = io.StringIO()
    plugins.logs.terminal = terminal
    plugins.found()
    hello = plugin_log.read(plugin_log.path_of(plugins.folder, "lbd-hello"))
    (said,) = [x for x in hello if "an installed copy" in x["text"]]
    assert said["level"] == "Warning" and str(site / "lbd_hello") in said["text"] and "pip uninstall lbd-hello" in said["text"]
    assert "an installed copy" in terminal.getvalue()
    plugins.close()
