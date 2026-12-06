"""The demo's commands (☰ → Tools), file actions (a file's right-click, the selected file's box) and
its action on several files: each returns a fixed text naming its place. Files reach a function only
through a parameter its manifest declares with `x-lbd-kind = "file"` (one path) or `"files"` (a
list of paths); LBD fills it with the right-clicked or selected files."""

from pathlib import Path

from lbd.plugins import OpenWindow


def say_hello(ctx=None):
    return "LBD Demo: command ran"


# --8<-- [start:open_window]
def open_window(ctx=None):
    """Open the demo's window for "A": a second time, that copy comes to the front."""
    return OpenWindow("demo_window", key="A", title="A")
# --8<-- [end:open_window]


def fit_selected(ctx=None):
    return "LBD Demo: command “Fit every selected file” ran"


def summary(ctx=None):
    return "LBD Demo: command “Make a summary” ran"


# --8<-- [start:fit_file]
def fit_file(path, model="peak", ctx=None):
    """A file action: `path` is the file it was chosen on, `model` comes from its form."""
    return f"LBD Demo: file action ran on {Path(path).name} ({model})"
# --8<-- [end:fit_file]


# --8<-- [start:count_files]
def count_files(paths, ctx=None):
    """An action on several files: `paths` holds every selected file."""
    return f"LBD Demo: {len(paths)} files"
# --8<-- [end:count_files]


def show_settings(ctx=None):
    """Its settings as the call got them: a setting saved in Settings → Plugins is read back."""
    settings = dict(ctx.settings) if ctx is not None else {}
    return f"LBD Demo: digits {settings.get('decimals')}, start from {settings.get('start_from')}"


def count_slowly(ctx=None):
    """Long work for the status bar's Jobs: counts to 20, one step every 0.2 s, saying how far it
    is; Stop ends it at the next step (`ctx.progress` raises Cancelled)."""
    import time

    for i in range(20):
        if ctx is not None:
            ctx.progress(i, 20, f"step {i + 1} of 20")
        time.sleep(0.2)
    return "LBD Demo: counted to 20"
