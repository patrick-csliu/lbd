"""Plan 30e step 17 (lane 3e): internet only if declared. A plugin that declares internet use
(`[declares] network = { uses = true, why = … }`) connects without a word; one that doesn't is
still let through (LBD can't stop a connection reliably) but each address it connects to is
said once per call as a Warning in its log (the worker's audit hook, plan 30 1b). The card and
the Add dialog say what it declares (PluginCard.tsx `declaresOf`)."""

import pytest

from lbd_viewer.server import AppState

from plugin_helpers import make_plugin

NET = """
    import socket


    def net(ctx=None):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(("127.0.0.1", 0))
            server.listen(5)
            for _ in range(2):                                   # the same address twice: said once
                with socket.create_connection(server.getsockname(), timeout=5):
                    pass
        return "connected"
"""

COMMAND = """
    [[contributions.commands]]
    name = "net"
    title = "Connect"
    function = "PACKAGE.calls:net"
"""


@pytest.fixture()
def plugins(cfg, tmp_path):
    root = tmp_path / "plugins"
    make_plugin(root, "lbd-declared", NET, COMMAND, name="Declared", network=True)
    make_plugin(root, "lbd-undeclared", NET, COMMAND, name="Undeclared")
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=sorted(root.glob("*")))
    yield state.plugins
    state.close()


def warnings(plugins, plugin_id):
    """The Warning lines of its log (plugin.log, as the Output panel reads it)."""
    from lbd_viewer import plugin_log

    r = plugins.call(plugin_id, "commands", "net", {})
    assert r.value == "connected"
    return [e["text"] for e in plugin_log.read(plugins.logs.files()[plugin_id]) if e["level"] == "Warning"]


def test_declared_internet_use_is_not_warned_about(plugins):
    assert plugins.get_on("lbd-declared").manifest.declares.network.uses is True
    assert warnings(plugins, "lbd-declared") == []


def test_undeclared_internet_use_is_a_warning_in_its_log(plugins):
    (line,) = warnings(plugins, "lbd-undeclared")                # the same address twice: said once
    assert line.startswith("Undeclared 0.1.0 connected to 127.0.0.1:")
    assert "without declaring internet use (the manifest's [declares] network)" in line
