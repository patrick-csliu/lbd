"""The demo's commands (☰ → Tools), file actions (a file's right-click, the selected file's box) and
its action on several files: each returns a fixed text naming its place. The real API they will
receive (`ctx`: files, progress, Stop, LBD's save) is settled by plan 30."""


def convert_folder(ctx=None):
    return "LBD Demo: command ran"


def fit_selected(ctx=None):
    return "LBD Demo: command “Fit every selected file” ran"


def summary(ctx=None):
    return "LBD Demo: command “Make a summary” ran"


def fit_file(ctx=None):
    return "LBD Demo: file action ran"


def count_files(paths=(), ctx=None):
    return f"LBD Demo: {len(paths)} files"


def count_slowly(ctx=None):
    """Long work for the status bar's Jobs: counts to 20, one step every 0.2 s, saying how far it
    is; Stop ends it at the next step (`ctx.progress` raises Cancelled)."""
    import time

    for i in range(20):
        if ctx is not None:
            ctx.progress(i, 20, f"step {i + 1} of 20")
        time.sleep(0.2)
    return "LBD Demo: counted to 20"
