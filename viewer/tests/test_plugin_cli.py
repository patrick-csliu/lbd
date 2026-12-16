"""Plan 30 step 1c: lbd-view --no-plugins and --plugin-dev <folder>."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lbd_viewer import cli, workers

REPO = Path(__file__).resolve().parents[2]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"
DEMO = REPO / "tests" / "plugins" / "lbd-demo"


@pytest.fixture(autouse=True)
def no_env(monkeypatch):
    """--no-plugins sets LBD_NO_PLUGINS in this process: taken back after each test."""
    monkeypatch.setenv("LBD_NO_PLUGINS", "")
    monkeypatch.delenv("LBD_NO_PLUGINS")


def _args(*argv):
    return cli.build_parser().parse_args(list(argv))


def test_plugin_dev_is_repeatable_and_starts_a_new_viewer():
    args = _args("--plugin-dev", str(HELLO), "--plugin-dev", str(DEMO))
    assert args.plugin_dev == [str(HELLO), str(DEMO)] and not args.new
    assert cli._plugin_options(args) is None and args.new
    assert "LBD_NO_PLUGINS" not in os.environ


def test_no_plugins_starts_a_new_viewer_and_turns_plugins_off_for_its_processes(monkeypatch):
    args = _args("--no-plugins")
    assert cli._plugin_options(args) is None and args.new
    assert os.environ["LBD_NO_PLUGINS"] == "1"


def test_the_options_are_checked(tmp_path):
    assert "can't be used together" in cli._plugin_options(_args("--no-plugins", "--plugin-dev", str(HELLO)))
    assert "not a folder" in cli._plugin_options(_args("--plugin-dev", str(tmp_path / "none")))


def test_a_running_viewer_is_not_reused_with_plugin_options(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_running_server", lambda: {"port": 1, "token": "t", "pid": 4242})
    monkeypatch.setattr(cli, "_hand_over", lambda *a: pytest.fail("handed over to the running viewer"))
    started = []

    class Started:
        def run(self):
            pass

    monkeypatch.setattr(cli, "start", lambda args, files, dirs, start_lock=None, **how: started.append(args) or Started())
    assert cli.main(["--no-plugins", "--no-browser"]) == 0
    assert cli.main(["--plugin-dev", str(HELLO), "--no-browser"]) == 0
    assert [a.new for a in started] == [True, True]
    assert cli.main(["--no-plugins", "--plugin-dev", str(HELLO)]) == 2
    assert "can't be used together" in capsys.readouterr().err


@pytest.fixture()
def started(tmp_path, monkeypatch):
    """cli.start without serving and without the drawing processes."""
    import uvicorn

    monkeypatch.setattr(cli, "lock_path", lambda: tmp_path / "server.json")
    monkeypatch.setattr(uvicorn.Server, "run", lambda self: None)
    monkeypatch.setattr(workers, "shared", lambda *a: type("NoPool", (), {"start": lambda self: None})())
    out = []

    def start(*argv):
        args = _args("--no-browser", *argv)
        assert cli._plugin_options(args) is None
        running = cli.start(args, [], [], on_started=lambda r: None)
        out.append(running)
        return running

    yield start
    for running in out:
        running.stop()
        running.state.close()


def test_plugin_dev_twice_loads_two_that_are_on(started):
    running = started("--plugin-dev", str(HELLO), "--plugin-dev", str(DEMO))
    plugins = running.state.plugins
    plugins.environment = False
    listing = plugins.listing()
    assert [(p["id"], p["on"], p["plugin_dev"]) for p in listing["plugins"]] == [
        ("lbd-demo", True, True), ("lbd-hello", True, True)]
    assert plugins.development


def test_no_plugins_lists_none_and_starts_no_plugin_process(started, monkeypatch):
    from lbd_viewer import plugin_state

    monkeypatch.setattr(plugin_state.Plugins, "_discover", lambda self, *a: pytest.fail("plugins were looked for"))
    running = started("--no-plugins")
    assert running.state.plugins.listing() == {"enabled": False, "revision": 0, "plugins": []}
    assert running.state.plugins._host is None


def test_plugin_dev_from_a_data_folder_is_refused(tmp_path):
    import shutil

    data = tmp_path / "data"
    shutil.copytree(HELLO, data / "lbd-hello")
    said = cli._plugin_options(_args("--plugin-dev", str(data / "lbd-hello")), [str(data)])
    assert said.startswith("--plugin-dev ") and "LBD never loads a plugin from a data folder" in said
    assert cli._plugin_options(_args("--plugin-dev", str(HELLO)), [str(data)]) is None
    both = cli._plugin_options(_args("--no-plugins", "--plugin-dev", str(HELLO)))
    assert "leave out --no-plugins" in both                       # says what to do


# ---- a --plugin-dev viewer beside a running one (review 2 of 30g, N3)

def test_a_plugin_dev_viewer_leaves_a_running_viewers_record_alone(started, tmp_path, monkeypatch, capsys):
    record = tmp_path / "server.json"
    theirs = json.dumps({"port": 1, "token": "t", "pid": 4242})
    record.write_text(theirs, encoding="utf-8")
    monkeypatch.setattr(cli, "_running_server", lambda: {"port": 1, "token": "t", "pid": 4242})
    running = started("--plugin-dev", str(HELLO))
    assert running.lock is None and record.read_text(encoding="utf-8") == theirs
    out = capsys.readouterr().out
    assert "another LBD Viewer is running (process 4242, port 1); files you open still go to it" in out
    assert f"runs beside it at http://127.0.0.1:{running.port}/?token=" in out


def test_with_no_viewer_running_a_plugin_dev_viewer_is_recorded_with_its_settings_folder(started, tmp_path,
                                                                                         monkeypatch, capsys):
    monkeypatch.setattr(cli, "_running_server", lambda: None)
    running = started("--plugin-dev", str(HELLO))
    info = json.loads((tmp_path / "server.json").read_text(encoding="utf-8"))
    assert running.lock == tmp_path / "server.json"
    assert info == {"port": running.port, "token": running.state.token, "pid": os.getpid(),
                    "settings": str(running.state.config.dir)}
    assert "another LBD Viewer" not in capsys.readouterr().out


def test_the_viewers_address_is_written_where_lbd_plugin_dev_asks(tmp_path, monkeypatch, capsys):
    cli._write_address(8799, "abc")                                       # not asked: nothing
    monkeypatch.setenv("LBD_ADDRESS_FILE", str(tmp_path / "address.json"))
    cli._write_address(8799, "abc")
    assert json.loads((tmp_path / "address.json").read_text(encoding="utf-8")) == {"port": 8799, "token": "abc"}
    monkeypatch.setenv("LBD_ADDRESS_FILE", str(tmp_path / "none" / "address.json"))
    cli._write_address(8799, "abc")                                       # can't be written: said
    assert "couldn't write the viewer's address" in capsys.readouterr().err


def _wait_for(check, what, timeout=90.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            found = check()
        except OSError:                                  # (the record is written as the server starts listening)
            found = None
        if found:
            return found
        time.sleep(0.2)
    pytest.fail(f"waited {timeout:g} s for {what}")


def test_lbd_plugin_dev_beside_a_running_viewer_keeps_its_record(tmp_path):
    """Real processes: a viewer runs; `lbd plugin dev` on the same settings refuses; on scratch
    settings (the same runtime folder) its viewer starts beside it, prints its address, and the
    first viewer's record stays while it runs and after it stops."""
    runtime, config = tmp_path / "rt", tmp_path / "cfg"
    env = {**os.environ, "LBD_RUNTIME_DIR": str(runtime), "LBD_CONFIG_DIR": str(config), "LBD_NO_UPDATE_CHECK": "1"}
    env.pop("LBD_ADDRESS_FILE", None)
    record = runtime / "server.json"
    viewer = [sys.executable, "-m", "lbd_viewer", "--no-browser", "--idle-exit", "0"]
    first = subprocess.Popen(viewer, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    dev = None
    try:
        _wait_for(lambda: record.is_file() and cli._api(*_port_token(record), "GET", "/api/ping"), "the first viewer")
        theirs = record.read_text(encoding="utf-8")
        assert json.loads(theirs)["settings"] == str(config)
        dev_command = [sys.executable, "-c", "import sys; from lbd.cli import main; sys.exit(main())",
                       "plugin", "dev", str(HELLO), "--no-browser", "--idle-exit", "0"]
        refused = subprocess.run(dev_command, env=env, capture_output=True, text=True, timeout=120)
        assert refused.returncode == 1, refused
        assert "already running on the same settings and Library" in refused.stderr and "isn't started" in refused.stderr
        assert record.read_text(encoding="utf-8") == theirs
        out = tmp_path / "dev.out"
        with open(out, "w", encoding="utf-8") as sink:
            dev = subprocess.Popen(dev_command, env={**env, "LBD_CONFIG_DIR": str(tmp_path / "scratch-cfg")},
                                   stdout=sink, stderr=subprocess.STDOUT, text=True)
            said = _wait_for(lambda: "LBD Viewer, with the plugin from" in out.read_text(encoding="utf-8")
                             and out.read_text(encoding="utf-8"), "lbd plugin dev's address")
        assert "another LBD Viewer is running" in said and "isn't recorded as the running viewer" in said
        address = said.split("LBD Viewer, with the plugin from")[1].split(": ", 1)[1].split()[0]
        port, token = int(address.split(":")[2].split("/")[0]), address.split("token=")[1]
        assert cli._api(port, token, "GET", "/api/ping")["app"] == "lbd-viewer"
        assert record.read_text(encoding="utf-8") == theirs                 # while it runs
        cli._api(port, token, "POST", "/api/stop", {})
        dev.wait(timeout=60)
        assert record.read_text(encoding="utf-8") == theirs                 # and after it ended
        assert cli._api(*_port_token(record), "GET", "/api/ping")["app"] == "lbd-viewer"
    finally:
        subprocess.run([sys.executable, "-m", "lbd_viewer", "--stop"], env=env, capture_output=True, timeout=60)
        for p in (dev, first):
            if p is not None and p.poll() is None:
                p.kill()
                p.wait(timeout=10)


def test_a_separate_viewer_leaves_the_running_ones_record_alone(tmp_path):
    """`lbd-view --new --no-browser file` (a script looking at its own plot) beside the viewer you work
    in: double-clicked files still go to yours, while it runs and after it ended. It took the record
    over: they opened in the browser, in a viewer that was gone minutes later."""
    runtime = tmp_path / "rt"
    env = {**os.environ, "LBD_RUNTIME_DIR": str(runtime), "LBD_CONFIG_DIR": str(tmp_path / "cfg"), "LBD_NO_UPDATE_CHECK": "1"}
    record = runtime / "server.json"
    viewer = [sys.executable, "-m", "lbd_viewer", "--no-browser", "--idle-exit", "0"]
    first = subprocess.Popen(viewer, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    second = None
    try:
        _wait_for(lambda: record.is_file() and cli._api(*_port_token(record), "GET", "/api/ping"), "the first viewer")
        theirs = record.read_text(encoding="utf-8")
        out = tmp_path / "second.out"
        with open(out, "w", encoding="utf-8") as sink:
            second = subprocess.Popen([*viewer, "--new"], env=env, stdout=sink, stderr=subprocess.STDOUT, text=True)
            said = _wait_for(lambda: "token=" in out.read_text(encoding="utf-8") and out.read_text(encoding="utf-8"), "the second")
        assert "another LBD Viewer is running" in said and "separate viewer" in said
        assert record.read_text(encoding="utf-8") == theirs                 # while it runs
        second.kill()                                                       # ended as a script's time limit does
        second.wait(timeout=20)
        assert record.read_text(encoding="utf-8") == theirs
        assert cli._api(*_port_token(record), "GET", "/api/ping")["app"] == "lbd-viewer"
    finally:
        subprocess.run([sys.executable, "-m", "lbd_viewer", "--stop"], env=env, capture_output=True, timeout=60)
        for p in (second, first):
            if p is not None and p.poll() is None:
                p.kill()
                p.wait(timeout=10)


def _port_token(record):
    info = json.loads(record.read_text(encoding="utf-8"))
    return info["port"], info["token"]


def test_plugin_dev_by_hand_refuses_beside_a_viewer_on_the_same_settings(monkeypatch, capsys):
    """`lbd-view --plugin-dev` started by hand, not through `lbd plugin dev`, refuses as that does
    (30h): two viewers on one Library could both write its files and its database."""
    from lbd.plugins import cli as plugin_cli

    monkeypatch.setattr(cli, "start", lambda *a, **k: pytest.fail("started beside the running viewer"))
    folder = plugin_cli.settings_folder()
    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: {"port": 1, "token": "t", "pid": 4242, "settings": str(folder)})
    assert cli.main(["--plugin-dev", str(HELLO), "--no-browser"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("lbd-view: LBD Viewer is already running on the same settings and Library")
    assert "process 4242" in err and "`lbd-view --stop`" in err and "LBD_CONFIG_DIR" in err


def test_a_viewer_on_another_runtime_folder_is_found_by_its_mark_in_the_settings(monkeypatch, capsys):
    """A viewer keeping its "running viewer" record elsewhere (another LBD_RUNTIME_DIR, or --dev)
    holds a mark in the settings folder while it serves; --plugin-dev on those settings refuses."""
    from lbd.plugins import cli as plugin_cli

    monkeypatch.setattr(cli, "start", lambda *a, **k: pytest.fail("started beside the running viewer"))
    folder = plugin_cli.settings_folder()
    seen = []

    class Server:
        should_exit = False

        def run(self):
            seen.append(plugin_cli.viewers_on(folder))
            seen.append(cli.main(["--plugin-dev", str(HELLO), "--no-browser"]))

    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState

    state = AppState(Config(folder), token="tok")
    cli.Running(state, Server(), 8127, lock=None).run()
    assert seen == [[{"pid": os.getpid(), "port": 8127, "token": "tok"}], 1]
    assert "lbd-view: LBD Viewer is already running on the same settings and Library" in capsys.readouterr().err
    assert plugin_cli.viewers_on(folder) == [] and not list(plugin_cli.marks_folder(folder).iterdir())   # gone when it stops


def test_no_plugins_refuses_beside_a_viewer_on_the_same_settings(monkeypatch, capsys):
    """`lbd-view --no-plugins` starts a new viewer too, so it refuses as --plugin-dev does (30h,
    finding 8): found by the "running viewer" record, and by a viewer's mark in the settings folder
    (one whose record is in another LBD_RUNTIME_DIR)."""
    from lbd.plugins import cli as plugin_cli

    monkeypatch.setattr(cli, "start", lambda *a, **k: pytest.fail("started beside the running viewer"))
    folder = plugin_cli.settings_folder()
    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: {"port": 1, "token": "t", "pid": 4242, "settings": str(folder)})
    assert cli.main(["--no-plugins", "--no-browser"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("lbd-view: LBD Viewer is already running on the same settings and Library")
    assert "so the --no-plugins viewer isn't started" in err
    assert "process 4242" in err and "`lbd-view --stop`" in err and "LBD_CONFIG_DIR" in err

    monkeypatch.setattr(plugin_cli, "running_viewer", lambda: None)
    mark = plugin_cli.SettingsMark(folder)
    mark.hold(8127)
    try:
        assert cli.main(["--no-plugins", "--no-browser"]) == 1
        assert f"process {os.getpid()}" in capsys.readouterr().err
    finally:
        mark.release()


def test_a_viewers_marks_stay_on_this_computer(tmp_path, monkeypatch):
    """The marks of running viewers are this computer's (review 30h N9): never in the roaming
    settings folder, and, for settings moved on purpose (LBD_CONFIG_DIR, maybe in a synced
    folder), in a folder named after this computer, so another computer never takes or deletes them."""
    import platformdirs

    from lbd.plugins import cli as plugin_cli

    roaming, local = tmp_path / "roaming", tmp_path / "local"
    monkeypatch.setattr(platformdirs, "user_config_dir", lambda *a, **k: str(roaming))
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda *a, **k: str(local))
    monkeypatch.setattr("platform.node", lambda: "lab pc/1")
    assert plugin_cli.marks_folder(roaming) == local / "running" / "lab_pc_1"     # LBD's own settings: local data
    moved = tmp_path / "synced" / "settings"
    assert plugin_cli.marks_folder(moved) == moved / "running" / "lab_pc_1"

    mark = plugin_cli.SettingsMark(moved)
    mark.hold(8127, "tok")
    try:
        assert mark.path.parent == moved / "running" / "lab_pc_1"
        assert plugin_cli.viewers_on(moved) == [{"pid": os.getpid(), "port": 8127, "token": "tok"}]
        monkeypatch.setattr("platform.node", lambda: "other-pc")                 # another computer looks
        assert plugin_cli.viewers_on(moved) == [] and mark.path.exists()          # ... and neither sees nor deletes it
    finally:
        mark.release()
    assert not mark.path.exists()


def test_a_viewer_on_another_runtime_folder_gets_the_files_of_a_plain_start(monkeypatch, tmp_path):
    """Plan 30g: a viewer on the same settings whose record is in another runtime folder is found by
    its mark, and a plain `lbd-view file` hands it the file instead of starting a second viewer on
    the same Library."""
    from lbd.plugins import cli as plugin_cli

    monkeypatch.setattr(cli, "start", lambda *a, **k: pytest.fail("started beside the running viewer"))
    pinged, handed = [], []

    def api(port, token, method, path, body=None, timeout=None):
        if path == "/api/ping":
            pinged.append((port, token))
            return {"app": "lbd-viewer"}
        handed.append((method, path, body))
        return {}

    monkeypatch.setattr(cli, "_api", api)
    monkeypatch.setattr(cli, "_open_files_in", lambda port, token: "tabs")
    monkeypatch.setattr(cli, "_open_tabs", lambda *a, **k: None)
    f = tmp_path / "a.lbd"
    f.write_bytes(b"")
    assert cli._running_server() is None                                      # nothing runs: a new viewer starts
    mark = plugin_cli.SettingsMark(plugin_cli.settings_folder())
    mark.hold(8127, "tok")
    try:
        assert cli._running_server() == {"pid": os.getpid(), "port": 8127, "token": "tok"}
        assert cli.main([str(f), "--no-browser"]) == 0
    finally:
        mark.release()
    assert (8127, "tok") in pinged and ("POST", "/api/open", {"path": str(f)}) in handed
