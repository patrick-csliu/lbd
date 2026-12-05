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
        for _ in range(2):                                       # the same address twice: said once
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setblocking(False)                             # begun, not waited for
                try:
                    s.connect(("192.0.2.7", 443))                # a documentation address (RFC 5737)
                except OSError:
                    pass
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(("127.0.0.1", 0))                        # this computer: not internet use, not said
            server.listen(5)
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
    assert line.startswith("Undeclared 0.1.0 connected to 192.0.2.7:443 ")
    assert "without declaring internet use (the manifest's [declares] network)" in line


# ---- review 30e (screen-jobs) #18: UDP, name lookups and programs started are seen too

OTHER = """
    import socket
    import subprocess
    import sys


    def udp(ctx=None):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(b"x", ("192.0.2.7", 9))                        # UDP: no connection the hook sees
            s.sendto(b"x", ("127.0.0.1", 9))                        # this computer: not said
        return "connected"


    def lookup(ctx=None):
        try:
            socket.getaddrinfo("lbd-review.invalid", 80)            # DNS can carry data out too
        except OSError:
            pass
        socket.getaddrinfo("localhost", 80)                         # a local name: not said
        return "connected"


    def program(ctx=None):
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        return "connected"
"""

OTHER_COMMANDS = """
    [[contributions.commands]]
    name = "udp"
    title = "UDP"
    function = "PACKAGE.calls:udp"

    [[contributions.commands]]
    name = "lookup"
    title = "Look up"
    function = "PACKAGE.calls:lookup"

    [[contributions.commands]]
    name = "program"
    title = "Program"
    function = "PACKAGE.calls:program"
"""


@pytest.fixture()
def other(cfg, tmp_path):
    root = tmp_path / "plugins"
    make_plugin(root, "lbd-sender", OTHER, OTHER_COMMANDS, name="Sender")
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=sorted(root.glob("*")))
    yield state.plugins
    state.close()


def lines(plugins, name, level):
    from lbd_viewer import plugin_log

    assert plugins.call("lbd-sender", "commands", name, {}).value == "connected"
    return [e["text"] for e in plugin_log.read(plugins.logs.files()["lbd-sender"]) if e["level"] == level]


def test_udp_and_name_lookups_without_declaring_are_warnings(other):
    sent = [t for t in lines(other, "udp", "Warning") if "sent data" in t]
    assert sent == ["Sender 0.1.0 sent data to 192.0.2.7:9 without declaring internet use (the manifest's "
                    "[declares] network)"]
    looked = [t for t in lines(other, "lookup", "Warning") if "looked up" in t]
    assert looked == ["Sender 0.1.0 looked up the address of lbd-review.invalid without declaring internet use "
                      "(the manifest's [declares] network)"]


def test_a_program_it_starts_is_logged(other):
    (line,) = [t for t in lines(other, "program", "Info") if "started the program" in t]
    assert line.startswith("Sender 0.1.0 started the program python") and "doesn't watch" in line
