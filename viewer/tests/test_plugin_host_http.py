"""A plugin's failure over HTTP (plan 30 step 1b): the server answers with the plugin's words and
cause "a plugin", never "a bug in LBD"; the crash question goes to every page and is answered
through /api/plugins/{id}/crash (keep on, turn off, don't ask again)."""

import pytest
from fastapi.testclient import TestClient

from lbd.io import A_PLUGIN, YOUR_ACTION
from lbd_viewer import log
from lbd_viewer import plugin_host as ph
from lbd_viewer.pages import Pages
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, commands, found, make_plugin


def first(app):
    """The route just added goes before the UI's files (mounted at /, once the UI is built)."""
    app.router.routes.insert(0, app.router.routes.pop())


def events(pages, page_id, after=0):
    """The events sent to a page after the command `after` (other commands left out), and the last id."""
    out = []
    while (c := pages.poll(page_id, after=after)) is not None:
        after = c.id
        if "event" in c.data:
            out.append(c.data)
    return out, after


@pytest.fixture()
def viewer(cfg, tmp_path):
    exits = make_plugin(tmp_path, "lbd-exits", "import os\ndef exit_now():\n    os._exit(5)\n", commands("exit_now"),
                        name="Exits")
    plugins = {f.id: f for f in (found(TEST_PLUGINS / "lbd-crash"), found(exits))}
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))   # a page here never polls
    book = ph.MemoryBook()
    state.plugin_host = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path / "cache", reap_every=None,
                                      questions=ph.CrashQuestions(book))
    state.plugin_host.tell(state.pages.broadcast)
    app = create_app(state)

    # the generic call route is 1c's; here a stand-in so the failure travels over HTTP
    @app.post("/api/test-plugin-call/{plugin_id}/{kind}/{name}")
    def call(plugin_id: str, kind: str, name: str):
        return {"value": state.plugin_host.call(plugin_id, f"{kind}/{name}", limit=10).value}

    first(app)

    client = TestClient(app, base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    yield client, state, book
    state.plugin_host.close()
    state.close()


def test_a_plugins_fault_is_the_plugins_in_the_answer_and_the_log(viewer, cfg):
    client, state, _ = viewer
    r = client.post("/api/test-plugin-call/lbd-crash/commands/crash")
    body = r.json()
    assert r.status_code == 400 and body["cause"] == A_PLUGIN
    assert body["detail"].startswith("LBD crash (failures) 0.1.0 (Crash) failed: ValueError: crash on purpose.")
    assert "bug" not in body["detail"]
    assert body["plugin"] == "lbd-crash" and body["version"] == "0.1.0" and body["failure"] == "fault" and body["call"]
    line = [x for x in log.read(log.path_of(cfg.dir)) if "crash on purpose" in x["text"]][-1]
    assert line["cause"] == A_PLUGIN and line["level"] == "Error"


def test_a_crash_asks_every_page_and_the_answer_mutes_and_turns_off(viewer):
    client, state, book = viewer
    page = state.pages.register()
    r = client.post("/api/test-plugin-call/lbd-exits/commands/exit_now")
    body = r.json()
    assert r.status_code == 400 and body["failure"] == "crash" and "Exits 0.1.0 stopped unexpectedly" in body["detail"]
    question = body["question"]
    (sent,), seen = events(state.pages, page.id)
    assert sent["event"] == "plugin_crashed" and sent["question"] == question
    assert sent["text"] == "Exits stopped working" and sent["count"] == 1

    assert client.post("/api/plugins/lbd-crash/crash", json={"question": question, "keep_on": True}).status_code == 404
    r = client.post("/api/plugins/lbd-exits/crash", json={"question": question, "keep_on": False, "dont_ask_again": True})
    assert r.status_code == 200 and r.json() == {"plugin": "lbd-exits", "kept_on": False, "muted": True}
    assert book.off == ["lbd-exits"] and book.muted("lbd-exits")
    assert events(state.pages, page.id, seen)[0] == [{"event": "plugin_crash_answered", "question": question}]
    again = client.post("/api/plugins/lbd-exits/crash", json={"question": question, "keep_on": True})
    assert again.status_code == 404 and "already answered" in again.json()["detail"]

    r = client.post("/api/test-plugin-call/lbd-exits/commands/exit_now")       # muted: no question, still counted
    assert r.json()["failure"] == "crash" and "question" not in r.json() and book.counts["lbd-exits"] == 2


def test_a_stopped_call_is_your_action_and_not_logged_as_an_error(viewer, cfg):
    client, state, _ = viewer
    app = client.app

    @app.post("/api/test-stopped")
    def stopped():
        raise ph.PluginStopped("Slow of LBD crash (failures) 0.1.0 was stopped", plugin="lbd-crash",
                               name="LBD crash (failures)", version="0.1.0", title="Slow", kind="stopped", call_id=7)

    first(app)

    r = client.post("/api/test-stopped")
    assert r.status_code == 409 and r.json()["cause"] == YOUR_ACTION and r.json()["call"] == 7
    assert not [x for x in log.read(log.path_of(cfg.dir)) if "was stopped" in x["text"]]


def test_the_viewers_plugins_make_a_host_whose_questions_reach_the_pages(cfg, tmp_path):
    """With the viewer's plugins (`state.plugins`, plugin_state.py), the host they make sends its
    crash questions to every page, and the crash route finds it."""
    from test_plugin_host import FakePlugins

    exits = make_plugin(tmp_path, "lbd-exits", "import os\ndef exit_now():\n    os._exit(5)\n", commands("exit_now"),
                        name="Exits")
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))   # a page here never polls
    create_app(state)                                                  # sets the viewer's plugins' host factory
    assert state.plugins.host_factory is not None
    host = state.plugins.host_factory(FakePlugins({"lbd-exits": found(exits)}, []))
    state.plugins._host = host
    page = state.pages.register()
    try:
        with pytest.raises(ph.PluginCrashed) as e:
            host.call("lbd-exits", "commands/exit_now", limit=10)
        assert [x["event"] for x in events(state.pages, page.id)[0]] == ["plugin_crashed"]
        assert e.value.question is not None
    finally:
        host.close()
        state.close()


def test_a_page_call_without_a_limit_can_be_stopped_and_busy_answers_at_once(cfg, tmp_path):
    """The page's call of long work (a command) with a call number from /api/plugins/call-id: Stop
    names it; a second long call of the same plugin meanwhile answers 409 busy at once."""
    import threading
    import time

    from lbd_viewer.plugin_state import Plugins

    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, dev_folders=[TEST_PLUGINS / "lbd-crash"], environment=False,
                            host_factory=lambda p: ph.PluginHost(p, warm=False, reap_every=None, stop_wait=2.0))
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    try:
        n = client.post("/api/plugins/call-id").json()["call"]
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("r", client.post(
            "/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "slow", "call": n})))
        t.start()
        end = time.monotonic() + 30
        while state.plugins.host.running(n) is None or not any(p["busy"] for p in state.plugins.host.processes()):
            assert time.monotonic() < end
            time.sleep(0.05)
        started = time.monotonic()
        busy = client.post("/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "print"})
        assert busy.status_code == 409 and busy.json()["failure"] == "busy" and busy.json()["cause"] == YOUR_ACTION
        assert time.monotonic() - started < 2 and "busy with other long work" in busy.json()["detail"]
        assert client.post("/api/plugins/lbd-other/stop", json={"call": n}).status_code == 404
        assert client.post("/api/plugins/lbd-crash/stop", json={"call": n}).json() == {"stopping": n}
        t.join(20)
        r = out["r"]
        assert r.status_code == 409 and r.json()["failure"] == "stopped" and r.json()["call"] == n
        ended = client.post("/api/plugins/lbd-crash/stop", json={"call": n})
        assert ended.status_code == 404 and "(it has ended, or never started)" in ended.json()["detail"]
        again = client.post("/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "print", "call": n})
        assert again.status_code == 200 and again.json()["result"]["call_id"] == n   # a number may be used again once ended
        assert set(again.json()["result"]) == {"value", "warnings", "call_id", "seconds", "plugin", "version"}
        r = client.post("/api/plugins/lbd-crash/call", json={"kind": "commands", "name": "print", "call": 10**6})
        assert r.status_code == 409 and "isn't a call number the viewer gave" in r.json()["detail"]
    finally:
        state.close()
        assert state.plugins._host.processes() == []


# ---- the second review's findings (plan 30c, p30-1fix2) -------------------------------------------


def test_a_plugin_whose_files_change_while_its_process_runs_is_turned_off_and_its_process_ends(cfg, tmp_path):
    import shutil

    from lbd_viewer.plugin_state import Plugins

    hello = TEST_PLUGINS.parents[1] / "examples" / "plugins" / "lbd-hello"
    project = tmp_path / "lbd-hello"
    shutil.copytree(hello, project, ignore=shutil.ignore_patterns("__pycache__"))
    state = AppState(cfg, token="t", pages=Pages(offline_grace=600))
    state.plugins = Plugins(cfg.dir, environment=False,
                            host_factory=lambda p: ph.PluginHost(p, warm=False, reap_every=None, recheck_every=0.0))
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    call = {"kind": "commands", "name": "hello"}
    try:
        client.post("/api/plugins/add", json={"path": str(project)}).raise_for_status()
        client.post("/api/plugins/lbd-hello/on").raise_for_status()
        assert client.post("/api/plugins/lbd-hello/call", json=call).status_code == 200
        assert [p["plugin"] for p in state.plugins.host.processes()] == ["lbd-hello"]
        code = project / "src" / "lbd_hello" / "commands.py"
        code.write_text(code.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        r = client.post("/api/plugins/lbd-hello/call", json=call)
        assert r.status_code == 409 and "was turned off: its files changed" in r.json()["detail"]
        assert state.plugins.host.processes() == []                     # the old code runs no more
        client.post("/api/plugins/lbd-hello/on").raise_for_status()     # on again: a new process, the new files
        assert client.post("/api/plugins/lbd-hello/call", json=call).status_code == 200
    finally:
        state.close()
