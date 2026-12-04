"""The failure commands of LBD's test plugin. Each does one thing that goes wrong, on purpose."""

import socket
import sys
import time


def crash(ctx=None):
    """A fault in the plugin: an exception that isn't a PluginError."""
    raise ValueError("crash on purpose")


def hang(ctx=None):
    """No answer and no progress for 10 minutes: LBD ends the process at its limit."""
    time.sleep(600)
    return "woke up"


def slow(ctx=None):
    """Progress for 60 s (600 steps of 0.1 s); with Stop, ctx.progress raises Cancelled."""
    steps = 600
    for i in range(steps):
        if ctx is not None:
            ctx.progress(i, steps, f"step {i + 1} of {steps}")
        time.sleep(0.1)
    return "done"


def print_lines(ctx=None):
    """What a plugin prints goes into its log."""
    print("printed to stdout")
    print("printed to stderr", file=sys.stderr)
    return "printed"


def write_data(path, ctx=None):
    """Tries to change a measurement file twice: with open() and with h5py. LBD's file watcher
    refuses both (PermissionError); the file stays as it was."""
    refused = []
    try:
        with open(path, "a") as f:
            f.write("changed by a plugin")
    except PermissionError as e:
        refused.append(f"open: {e}")
    try:
        import h5py

        with h5py.File(path, "r+") as f:
            f.attrs["changed_by"] = "a plugin"
    except PermissionError as e:
        refused.append(f"h5py: {e}")
    return refused


def net(ctx=None):
    """A connection to this computer, without declaring network use: LBD logs a warning."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=5):
            pass
    return "connected"
