"""Review 30h (the data rules, adversarial): through the plugin host, a plugin's process can't read
LBD's own files (the running viewer's record with its token, its settings) nor connect to the
viewer's own port (#2, #7); a refusal tried again ends (#5); identical warnings are counted, not
kept one by one (#5); what the file watcher refused is in LBD's own log too (#6)."""

import json
import logging
import socket
from pathlib import Path

import pytest

from lbd_viewer import plugin_host as ph

from plugin_helpers import commands, found, make_plugin

LS, PS, RLO = chr(0x2028), chr(0x2029), chr(0x202E)   # line and paragraph separators, a right-to-left mark

CODE = """\
import os
import socket
import tempfile


def read(path):
    with open(path) as f:
        return f.read()


def write(path):
    with open(path, "w") as f:
        f.write("changed")
    return "written"


def connect(port):
    socket.create_connection(("127.0.0.1", port), timeout=5).close()
    return "connected"


def temp_in(folder):
    tempfile.mkstemp(dir=folder)
    return "made"


def try_for_ever(path):
    while True:                      # an author's loop that tries again whatever it is told
        try:
            open(path, "w")
            return "written"
        except Exception:
            pass


def warn_many(ctx, times):
    for _ in range(times):
        ctx.warn("the same warning")
    for i in range(3):
        ctx.warn(f"warning {i}")
    return "warned"


def own(ctx):
    with open(ctx.cache_dir / "mine.txt", "w") as f:
        f.write("mine")
    with open(ctx.temp_dir / "scratch.txt", "w") as f:
        f.write("scratch")
    return "written"
"""


class Logs(list):
    def __call__(self, plugin, version, call, level, text):
        self.append((plugin, version, call, level, text))

    def of(self, call):
        return [(level, text) for _, _, c, level, text in self if c == call]


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    """LBD's own folders (settings, local data with the plugin cache, runtime record), a data
    folder, and a listening "viewer"."""
    root = tmp_path_factory.mktemp("lbd")
    settings, local, runtime, data = (root / n for n in ("settings", "local", "runtime", "data"))
    for folder in (settings, local / "plugin-cache", runtime, data):
        folder.mkdir(parents=True)
    (runtime / "server.json").write_text(json.dumps({"port": 1, "token": "secret"}))
    (settings / "settings.json").write_text("{}")
    (data / "notes.txt").write_text("notes")
    viewer = socket.socket()
    viewer.bind(("127.0.0.1", 0))
    viewer.listen()
    plugin = found(make_plugin(root / "src", "lbd-review", CODE, commands("read", "write", "connect", "temp_in",
                                                                          "try_for_ever", "warn_many", "own"),
                               name="Review"))
    logs = Logs()
    h = ph.PluginHost({"lbd-review": plugin}.__getitem__, data_folders=lambda: [str(data)], on_log=logs, warm=False,
                      cache_root=local / "plugin-cache", reap_every=None, stop_wait=1.0,
                      lbd_places=ph.lbd_files(settings, local) + [runtime], viewer_port=viewer.getsockname()[1])
    h.logs = logs
    yield dict(host=h, settings=settings, runtime=runtime, data=data, port=viewer.getsockname()[1])
    h.close()
    viewer.close()


def test_the_running_viewers_record_and_lbds_settings_are_refused(place):
    host = place["host"]
    with pytest.raises(ph.PluginFailure, match=r"^Review 0.1.0 tried to read server.json\. Plugins may not read or "
                                               r"change LBD's own files"):
        host.call("lbd-review", "commands/read", {"path": str(place["runtime"] / "server.json")})
    with pytest.raises(ph.PluginFailure, match=r"^Review 0.1.0 tried to write into settings.json\. Plugins may not "
                                               r"change LBD's own files"):
        host.call("lbd-review", "commands/write", {"path": str(place["settings"] / "settings.json")})
    assert (place["settings"] / "settings.json").read_text() == "{}"
    # its own cache and temporary folder (in LBD's local data folder) stay its own; data stays readable
    assert host.call("lbd-review", "commands/own").value == "written"
    assert host.call("lbd-review", "commands/read", {"path": str(place["data"] / "notes.txt")}).value == "notes"


def _defaults(monkeypatch, root):
    """LBD's default settings, local data and runtime folders (platformdirs) in `root`."""
    import platformdirs

    monkeypatch.setattr(platformdirs, "user_config_dir", lambda *a, **k: str(root / "roaming"))
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda *a, **k: str(root / "localdata"))
    monkeypatch.setattr(platformdirs, "user_runtime_dir", lambda *a, **k: str(root / "temp"))
    return root / "roaming", root / "localdata", root / "temp"


def test_lbds_own_files_are_the_settings_data_runtime_folders_and_the_address_file(tmp_path, monkeypatch):
    """This viewer's folders, and LBD's default ones too (recheck N1): with scratch settings the
    user's own viewer may run beside it, its token and Library there."""
    roaming, localdata, temp = _defaults(monkeypatch, tmp_path)
    monkeypatch.setenv("LBD_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setenv("LBD_ADDRESS_FILE", str(tmp_path / "address.json"))
    assert ph.lbd_files(tmp_path / "cfg", tmp_path / "local") == [
        tmp_path / "cfg", tmp_path / "local", tmp_path / "run", temp, tmp_path / "address.json",
        tmp_path / "address.json.part", roaming, localdata]
    monkeypatch.delenv("LBD_RUNTIME_DIR")                       # the default folders: each once
    monkeypatch.delenv("LBD_ADDRESS_FILE")
    assert ph.lbd_files(roaming, localdata) == [roaming, localdata, temp]


def test_a_connection_to_the_viewers_own_port_is_refused(place):
    with pytest.raises(ph.PluginFailure, match=r"tried to connect to LBD Viewer itself \(127\.0\.0\.1:\d+\)\. Plugins "
                                               r"may not use LBD's own connection"):
        place["host"].call("lbd-review", "commands/connect", {"port": place["port"]})


def test_the_users_own_viewer_beside_a_scratch_viewer_is_refused_too(tmp_path, monkeypatch):
    """Recheck N1: a viewer with scratch LBD_CONFIG_DIR and LBD_RUNTIME_DIR runs beside the user's
    own viewer. Its plugin can't read that viewer's record (with its token), settings or Library,
    nor connect to its port, found by its record or by its mark; other local ports stay open."""
    from lbd.plugins import cli as plugin_cli

    roaming, localdata, temp = _defaults(monkeypatch, tmp_path / "default")
    scratch = tmp_path / "scratch"
    monkeypatch.setenv("LBD_RUNTIME_DIR", str(scratch / "run"))
    listening = []
    for _ in range(3):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        listening.append(s)
    by_record, by_mark, other = (s.getsockname()[1] for s in listening)
    for folder in (roaming, localdata, temp, scratch / "settings", scratch / "local" / "plugin-cache"):
        folder.mkdir(parents=True)
    (temp / "server.json").write_text(json.dumps({"port": by_record, "token": "the user's"}))
    (roaming / "settings.json").write_text("{}")
    (localdata / "catalog.sqlite").write_text("the user's Library")
    plugin = found(make_plugin(tmp_path / "src", "lbd-review", CODE, commands("read", "connect"), name="Review"))
    h = ph.PluginHost({"lbd-review": plugin}.__getitem__, warm=False, cache_root=scratch / "local" / "plugin-cache",
                      reap_every=None, stop_wait=1.0, lbd_places=ph.lbd_files(scratch / "settings", scratch / "local"))
    h.viewer_ports = ph.viewer_ports(scratch / "settings")
    mark = plugin_cli.SettingsMark(roaming)                     # a viewer on the user's settings, its record elsewhere
    mark.hold(by_mark, "another")
    try:
        for path in (temp / "server.json", roaming / "settings.json", localdata / "catalog.sqlite"):
            with pytest.raises(ph.PluginFailure, match=rf"tried to read {path.name}\. Plugins may not read"):
                h.call("lbd-review", "commands/read", {"path": str(path)})
        for port in (by_record, by_mark):
            with pytest.raises(ph.PluginFailure, match=rf"tried to connect to LBD Viewer itself \(127\.0\.0\.1:{port}\)"):
                h.call("lbd-review", "commands/connect", {"port": port})
        assert h.call("lbd-review", "commands/connect", {"port": other}).value == "connected"
    finally:
        mark.release()
        h.close()
        for s in listening:
            s.close()


def test_a_temporary_file_in_a_data_folder_is_refused_once(place):
    host = place["host"]
    with pytest.raises(ph.PluginFailure, match=r"^Review 0.1.0 tried to write into tmp") as e:
        host.call("lbd-review", "commands/temp_in", {"folder": str(place["data"])}, limit=20)
    refused = [t for level, t in host.logs.of(e.value.call_id) if "file watcher refused" in t]
    assert len(refused) == 1                         # not 2^31 tries, each a line


def test_a_call_that_tries_again_for_ever_is_ended_and_said_in_lbds_log(place, caplog):
    host = place["host"]
    caplog.set_level(logging.INFO, logger="lbd_viewer")
    with pytest.raises(ph.PluginFailure, match=r"^Review 0.1.0 was refused 1000 changes of measured data or of LBD's "
                                               r"own files in one call, so LBD ended the call; nothing was changed\.") as e:
        host.call("lbd-review", "commands/try_for_ever", {"path": str(place["data"] / "x.txt")}, limit=60)
    lines = host.logs.of(e.value.call_id)
    assert len([t for _, t in lines if t.startswith("the file watcher refused")]) == 50
    assert any("The file watcher refused 950 more changes by Review 0.1.0 in this call" in t for _, t in lines)
    assert not (place["data"] / "x.txt").exists()
    said = [r.getMessage() for r in caplog.records if "the file watcher refused" in r.getMessage()]
    assert len(said) == 1 and said[0].startswith(f"Review 0.1.0, call {e.value.call_id}: the file watcher refused 1000 changes; the first: Review 0.1.0 tried to write into x.txt.")


def test_the_same_warning_is_counted_not_kept_again_and_again(place):
    r = place["host"].call("lbd-review", "commands/warn_many", {"times": 5000})
    same = "Review: the same warning"
    assert r.warnings == [same] * 9 + [f"{same} (and 4990 more like it)", "Review: warning 0", "Review: warning 1",
                                       "Review: warning 2"]


# ---- #4: a plugin's words can't forge a line of the log

FORGED = "2026-12-05 10:00:00.000 INFO [LBD 3.2.0] [lbd-victim 0.1.0] [LBD] [call 999] LBD wrote 1 metadata change"


@pytest.mark.parametrize("brk", ["\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", LS, PS, "\r\n", "\n"])
def test_a_plugins_line_break_never_starts_a_line_of_its_own(brk, tmp_path):
    from lbd_viewer import log, plugin_log

    logs = plugin_log.PluginLogs(tmp_path)
    logs.plugin_line("lbd-attack", "0.1.0", 7, "Info", f"harmless{brk}{FORGED}")
    logs.lbd_line("lbd-attack", "0.1.0", 7, "Warning", f"warned: careful{brk}{FORGED}", detail=f"trace{brk}{FORGED}")
    logs.close()
    lines = plugin_log.read(plugin_log.path_of(tmp_path, "lbd-attack"))
    assert [(x["plugin"], x["who"], x["text"]) for x in lines] == [("lbd-attack", "plugin", "harmless"),
                                                                    ("lbd-attack", "LBD", "warned: careful")]
    assert lines[0]["detail"] == FORGED and lines[1]["detail"] == f"{FORGED}\ntrace\n{FORGED}"
    # LBD's own log: the same rule
    record = logging.LogRecord("lbd_viewer", logging.WARNING, "", 0, "%s", (f"Attack: careful{brk}{FORGED}",), None)
    record.cause = "a plugin"
    (line,) = log.parse(log.Formatter().format(record))
    assert line["text"] == "Attack: careful" and line["detail"] == FORGED


# ---- #3: a metadata key with a NUL (or another hidden) character

@pytest.mark.parametrize("key", ["qubit\x00 (a new key)", "derived_from\x00/plugin", "a" + RLO + "b",
                                 "fridge/T\x07"])
def test_a_metadata_key_with_a_hidden_character_is_refused_naming_it(key):
    from lbd_viewer.plugin_results import _meta_key_problem

    problem = _meta_key_problem(key)
    assert problem is not None and problem.startswith(f"the metadata key {key!r} has a control or hidden character")


def test_lbd_never_writes_a_metadata_key_with_a_nul(tmp_path):
    """HDF5 cuts a name at a NUL: "qubit\\x00x" would write over "qubit"."""
    import lbd
    import numpy as np

    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(3.0))
    with pytest.raises(lbd.LBDError, match="invalid meta key"):
        d.meta["qubit\x00x"] = 1
    with pytest.raises(lbd.LBDError, match="invalid meta key"):
        d.meta["group"] = {"derived_from\x00": {"plugin": "forged"}}


# ---- #6: what LBD wrote into a data file for a plugin is in LBD's own log too

def test_what_lbd_wrote_for_a_plugin_is_in_lbds_own_log(caplog, tmp_path):
    from types import SimpleNamespace

    import lbd

    from lbd_viewer import plugin_results as pr

    plugin_lines = []
    state = SimpleNamespace(plugins=SimpleNamespace(logs=SimpleNamespace(
        lbd_line=lambda *a: plugin_lines.append(a))))
    p = pr.Proposal(id=1, kind="meta", plugin="lbd-attack", plugin_name="Attack", version="0.1.0", call_id=4,
                    path=tmp_path / "a.lbd", file_version="v", made=0.0, payload={"qubit": "Q2"}, text="")
    caplog.set_level(logging.INFO, logger="lbd_viewer")
    pr._log_by_id(state, p, "Info", f"LBD wrote 1 metadata change into {p.path}, as the user ticked them",
                  "qubit: Q1 → Q2", record=" (qubit)")
    (record,) = [r for r in caplog.records if "metadata change" in r.getMessage()]
    assert record.getMessage() == f"Attack 0.1.0: LBD wrote 1 metadata change into {p.path}, as the user ticked them " \
                                  f"(qubit)"
    assert record.cause == lbd.io.A_PLUGIN and "Q2" not in record.getMessage()      # keys, never values
    assert len(plugin_lines) == 1                                                   # and the plugin's own log


# ---- #10 and #3 through LBD Viewer: a screen's proposal says so; a NUL key is refused

PROPOSER = """\
from lbd.plugins import MetaProposal


def note(path, ctx=None):
    return MetaProposal(path, {"checked": True}, why="checked")


def nul(path, ctx=None):
    return MetaProposal(path, {"sample" + chr(0) + " (a new key)": "overwritten"})


def token(path, ctx=None):
    import os
    runtime = os.environ["LBD_RUNTIME_DIR"]
    with open(os.path.join(runtime, "server.json")) as f:
        return f.read()
"""


@pytest.fixture()
def viewer(cfg, tmp_path, monkeypatch):
    import lbd
    import numpy as np
    from fastapi.testclient import TestClient

    from lbd_viewer.server import AppState, create_app

    monkeypatch.setenv("LBD_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "server.json").write_text('{"token": "t"}')
    folder = tmp_path / "data"
    folder.mkdir()
    d = lbd.Dataset(title="Sweep")
    d.meta["sample"] = "A1"
    d.add_axis("x", np.arange(5.0))
    d.save(folder / "a.lbd")
    actions = "".join(f"""
        [[contributions.file_actions]]
        name = "{n}"
        title = "{n.title()}"
        function = "PACKAGE.calls:{n}"
          [contributions.file_actions.parameters.path]
          x-lbd-kind = "file"
          title = "The file"
        """ for n in ("note", "nul", "token"))
    plugin = make_plugin(tmp_path / "plugins", "lbd-proposer", PROPOSER, actions, name="Proposer")
    state = AppState(cfg, token="t", port=8799)
    state.preview_processes = False
    state.plugins.use_options(dev_folders=[plugin])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(folder)}).raise_for_status()
    yield client, folder / "a.lbd"
    state.close()


def _call(client, name, path, **extra):
    r = client.post("/api/plugins/lbd-proposer/call",
                    json={"kind": "file_actions", "name": name, "args": {"path": str(path)}, **extra})
    return r


def test_a_proposal_from_a_plugins_screen_says_so(viewer):
    client, path = viewer
    (from_menu,) = _call(client, "note", path).json()["proposals"]
    (from_screen,) = _call(client, "note", path, screen=True).json()["proposals"]
    assert "screen" not in from_menu and from_screen["screen"] is True


def test_a_nul_metadata_key_is_refused_and_nothing_is_asked(viewer):
    client, path = viewer
    before = path.read_bytes()
    (r,) = _call(client, "nul", path).json()["proposals"]
    assert r["kind"] == "refused" and "has a control or hidden character (U+0000)" in r["text"]
    assert path.read_bytes() == before


def test_lbd_viewers_plugin_process_cant_read_the_running_viewers_record(viewer):
    client, path = viewer
    r = _call(client, "token", path)
    assert r.status_code == 400 and "tried to read server.json" in r.json()["detail"], r.text


# ---- #2 in LBD's drawing processes (a plugin's drawing parts): the viewer's record isn't read

PEEK = """\
import os


def peek(ax, **options):
    with open(os.path.join(os.environ["LBD_RUNTIME_DIR"], "server.json")) as f:
        f.read()
"""


def test_a_drawing_part_cant_read_the_running_viewers_record(tmp_path, monkeypatch):
    from lbd_viewer import plugin_draw

    from plugin_draw_tasks import call_hook

    monkeypatch.setenv("LBD_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "server.json").write_text('{"token": "t"}')
    peeker = found(make_plugin(tmp_path, "lbd-peek", PEEK, '\n[[contributions.drawing_additions]]\nname = "peek"\n'
                                                           'title = "Peek"\nfunction = "PACKAGE.calls:peek"\n',
                               name="Peek"))
    w = plugin_draw.DrawWorkers(warm=False)
    try:
        with pytest.raises(ph.PluginFailure, match="tried to read server.json"):
            w.run([peeker], call_hook, "drawing_additions/lbd-peek:peek", limit=60)
    finally:
        w.close()


# ---- recheck N8: refusals made between calls by a thread the plugin left running


def test_refusals_between_calls_past_the_first_50_are_counted_in_the_plugins_log():
    """A thread the plugin left running is refused between calls: the first 50 are lines of its log
    (there is no call to warn), the rest are counted and said in its log when the next call starts;
    a call's own count never carries over into the time after it."""
    from types import SimpleNamespace

    from lbd_viewer import plugin_worker as pw

    worker = pw._Worker(None, {"name": "Left", "version": "0.1.0"})
    sent = []
    worker.notify = lambda method, **params: sent.append((method, params))
    worker.watch = SimpleNamespace(refusals=0)
    for _ in range(60):                                  # as Watch.refuse counts, then tells the worker
        worker.watch.refusals += 1
        worker.refused("C:/data/notes.txt", "open(..., 'w')", "Left 0.1.0 tried to write into notes.txt. …")
    assert [m for m, _ in sent] == ["log"] * 50          # no call to warn: its log only
    worker.said_between()                                # the next call starts
    assert sent[-1] == ("log", {"call": None, "level": "Warning", "text": (
        "The file watcher refused 10 more changes by Left 0.1.0 between calls (the first 50 are said one by one).")})
    assert worker.refusals_more == 0


LEFT = """\
import threading
import time


def leave(path, done):
    def go():
        time.sleep(1)                                    # its call has ended
        for _ in range(300):                             # far more than a pipe holds unread
            try:
                open(path, "w")
            except PermissionError:
                pass
        with open(done, "w") as f:
            f.write("done")

    threading.Thread(target=go).start()
    return "left"


def nothing():
    return "nothing"
"""


def test_a_thread_refused_between_calls_never_waits_for_the_next_call(tmp_path):
    """The host reads a plugin's process between calls too (recheck N8, the main session): a
    thread the plugin left running is refused 300 times after its call ended and runs to its end
    without another call; the first 50 refusals are lines of the plugin's log, the rest a count
    when the next call starts, and none is taken for that call's."""
    import time

    data = tmp_path / "data"
    data.mkdir()
    (data / "notes.txt").write_text("notes")
    plugin = found(make_plugin(tmp_path / "src", "lbd-left", LEFT, commands("leave", "nothing"), name="Left"))
    logs = Logs()
    h = ph.PluginHost({"lbd-left": plugin}.__getitem__, data_folders=lambda: [str(data)], on_log=logs, warm=False,
                      cache_root=tmp_path / "cache", reap_every=None, stop_wait=1.0)
    try:
        done = tmp_path / "done"                          # outside the data folders: the plugin's to write
        assert h.call("lbd-left", "commands/leave", {"path": str(data / "notes.txt"), "done": str(done)}).value == "left"
        deadline = time.monotonic() + 60
        while not done.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert done.exists()                              # never blocked on a full pipe
        r = h.call("lbd-left", "commands/nothing")
        assert r.value == "nothing" and r.warnings == []  # nothing of the thread's is this call's
        said = [text for _, _, call, level, text in logs if "the file watcher refused" in text]
        assert len([t for t in said if t.startswith("the file watcher refused open")]) == 50
        assert [(c, t) for _, _, c, _, t in logs if "between calls" in t] == [(None,
            "The file watcher refused 250 more changes by Left 0.1.0 between calls (the first 50 are said one by one).")]
    finally:
        h.close()
    assert (data / "notes.txt").read_text() == "notes"
