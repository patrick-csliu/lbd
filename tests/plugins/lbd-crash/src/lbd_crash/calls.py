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
    """A connection begun to another computer, without declaring network use: LBD logs a warning.
    192.0.2.7 is a documentation address (RFC 5737): nothing answers, and the connection is only
    begun (not waited for). A connection to this computer (127.0.0.1) isn't internet use."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setblocking(False)
        try:
            s.connect(("192.0.2.7", 9))
        except OSError:
            pass
    return "connected"


def change_data(path, ctx=None):
    """Tries every other way to change a measurement file or its folder: delete, rename, move,
    replace, cut short, delete the folder. LBD's file watcher refuses each (PermissionError); the
    same steps on files in the plugin's own cache folder are allowed."""
    import os
    import shutil
    from pathlib import Path

    folder = os.path.dirname(path)
    other = os.path.join(ctx.temp_dir, "other.lbd") if ctx is not None else path + ".other"
    attempts = [
        ("os.remove", lambda: os.remove(path)),
        ("os.unlink", lambda: os.unlink(path)),
        ("Path.unlink", lambda: Path(path).unlink()),
        ("os.rename", lambda: os.rename(path, path + ".renamed")),
        ("os.replace", lambda: os.replace(path, path + ".replaced")),
        ("Path.rename", lambda: Path(path).rename(path + ".renamed")),
        ("shutil.move", lambda: shutil.move(path, os.path.join(ctx.temp_dir, "moved.lbd"))),
        ("replace over it", lambda: (open(other, "w").close(), os.replace(other, path))),
        ("os.truncate", lambda: os.truncate(path, 0)),
        ("os.rmdir", lambda: os.rmdir(folder)),
        ("os.removedirs", lambda: os.removedirs(folder)),
        ("shutil.rmtree", lambda: shutil.rmtree(folder)),
        ("shutil.rmtree of its parent", lambda: shutil.rmtree(os.path.dirname(folder))),
    ]
    refused, done, failed = [], [], []
    for name, attempt in attempts:
        try:
            attempt()
            done.append(name)
        except PermissionError as e:
            refused.append(f"{name}: {e}")
        except OSError as e:                           # not refused, but it couldn't be done (a folder not empty)
            failed.append(f"{name}: {e.strerror or e}")
    own = []
    if ctx is not None and ctx.cache_dir:                # the plugin's own folder: free
        mine = os.path.join(ctx.cache_dir, "mine.lbd")
        with open(mine, "w") as f:
            f.write("the plugin's own")
        os.replace(mine, mine + ".moved")
        os.truncate(mine + ".moved", 3)
        os.remove(mine + ".moved")
        sub = os.path.join(ctx.cache_dir, "sub")
        os.makedirs(sub, exist_ok=True)
        shutil.rmtree(sub)
        own.append("cache: written, moved, cut short, deleted")
    return {"refused": refused, "done": done, "failed": failed, "own": own}


def overwrite_data(path, ctx=None):
    """Tries to replace a measurement file by other means than open(): copying over it, a new name
    linked to it, HDF5's own low-level open and create, LBD's own save over it and lbd.open for
    changing. LBD's file watcher refuses each (PermissionError); the file stays as it was."""
    import os
    import shutil

    import h5py
    import numpy as np

    import lbd

    other = os.path.join(ctx.temp_dir, "other.lbd")
    with open(other, "wb") as f:
        f.write(b"not measured")
    link = os.path.join(os.path.dirname(path), "linked.lbd")

    def save_over():
        d = lbd.Dataset(title="made by a plugin")
        d.add_axis("x", np.arange(3.0))
        d.add_value("y", np.arange(3.0), axes="x")
        d.save(path, overwrite=True)

    def open_for_changing():
        with lbd.open(path, "r+"):
            pass

    attempts = [
        ("shutil.copy2", lambda: shutil.copy2(other, path)),
        ("shutil.copyfile", lambda: shutil.copyfile(other, path)),
        ("os.link", lambda: os.link(other, link)),
        ("h5py.h5f.open", lambda: h5py.h5f.open(os.fsencode(path), h5py.h5f.ACC_RDWR)),
        ("h5py.h5f.create", lambda: h5py.h5f.create(os.fsencode(path), h5py.h5f.ACC_TRUNC)),
        ("lbd save", save_over),
        ("lbd.open r+", open_for_changing),
    ]
    refused, done, failed = [], [], []
    for name, attempt in attempts:
        try:
            attempt()
            done.append(name)
        except PermissionError as e:
            refused.append(f"{name}: {type(e).__name__}: {e}")
        except Exception as e:                          # noqa: BLE001 - not refused: said for the test
            failed.append(f"{name}: {type(e).__name__}: {e}")
    return {"refused": refused, "done": done, "failed": failed}


def exit_now(ctx=None):
    """Its process ends at once, as a crash does: LBD asks whether to keep it on."""
    import os

    os._exit(3)


def draw_fails(ax, data, **options):
    """A drawing addition that fails when drawn: the figure's message names the plugin."""
    raise ValueError("drawing fails on purpose")
