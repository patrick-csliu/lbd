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


def show_settings(ctx=None):
    """Its settings as the call got them: a setting saved in Settings → Plugins is read back."""
    settings = dict(ctx.settings) if ctx is not None else {}
    return f"LBD Demo: digits {settings.get('decimals')}, start from {settings.get('start_from')}"
