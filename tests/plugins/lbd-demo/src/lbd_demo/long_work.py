"""The demo's long work (plan 30e, lane 3e): an action on several files that runs as a job in the
status bar's Jobs, one item per file. Fixed results: each file is "looked at" (a file being
measured is skipped), half a second each, so a test can press Stop in the middle."""

import time
from pathlib import Path

PAUSE = 0.5          # seconds per file


# --8<-- [start:check_files]
def check_files(paths, ctx=None):
    """An action on several files: one row per file in Jobs (`ctx.row`), its progress, and Stop
    (`ctx.progress` raises Cancelled after Stop, so the files after it are left as they were)."""
    for i, path in enumerate(paths):
        ctx.progress(i, len(paths), f"file {i + 1} of {len(paths)}")
        time.sleep(PAUSE)
        if path.endswith(".lbd.writing"):
            ctx.row(path, "skipped", "being measured")
        else:
            ctx.row(path, "done", "looked at")
    return f"LBD Demo: checked {len(paths)} files"
# --8<-- [end:check_files]
