"""Tasks the drawing-worker tests run in a plugin drawing worker (test_plugin_host_draw.py). A
module of its own with nothing heavy at the top: the worker imports it to find each task."""

import os


def probe():
    from lbd.plugins import using

    return {"pid": os.getpid(), "used": sorted(using.used()), "hooks": sorted(using._HOOKS)}


def call_hook(key):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from lbd.plugins import using

    fig, ax = plt.subplots()
    try:
        using._HOOKS[key](ax)
    finally:
        plt.close(fig)
    return "drawn"


def crash():
    os._exit(7)


def lbd_error():
    import lbd

    raise lbd.LBDError("an LBD error, not a plugin's", cause=lbd.io.YOUR_ACTION)


def slow(seconds, started=None):
    """Sleep `seconds`; `started`: a file made when it begins (a test waits for it)."""
    import time

    if started:
        open(started, "w").close()
    time.sleep(seconds)
    return seconds
