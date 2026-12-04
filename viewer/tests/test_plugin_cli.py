"""Plan 30 step 1c: lbd-view --no-plugins and --plugin-dev <folder>."""

import os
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

    monkeypatch.setattr(cli, "start", lambda args, files, dirs, start_lock=None: started.append(args) or Started())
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
