"""The demo's commands (☰ → Tools, a file's right-click, the selected file's box): placeholders
that report what they would do. The real API they will receive (`ctx`: files, progress, Stop,
LBD's save) is settled by plan 30."""


def convert_folder(ctx=None):
    return "would convert every demo table in a folder into new .lbd files"


def fit_selected(ctx=None):
    return "would fit each selected file and save one summary file"


def summary(ctx=None):
    return "would write a new .lbd with one row per selected file"


def fit_file(ctx=None):
    return "would open the file in Explore with its fit"
