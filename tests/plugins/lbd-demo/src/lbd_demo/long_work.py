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


# --8<-- [start:summarize]
def summarize(paths, ctx=None):
    """An action that asks LBD for a summary file: per file, the length of its name and its place
    in the selection (fixed results). LBD writes "Demo summary.lbd" beside the first file."""
    rows = [{"file": p, "letters": len(Path(p).name), "place": (i + 1, 0.5)} for i, p in enumerate(paths)]
    ctx.save_summary(rows, name="Demo summary")
    return f"LBD Demo: a summary of {len(paths)} files"
# --8<-- [end:summarize]


# --8<-- [start:add_noise]
def add_noise(grid, scale=0.1, ctx=None):
    """An operation with random numbers (`random = true`): noise from `ctx.rng`, whose seed LBD
    records, so the same seed gives the same numbers."""
    return grid.with_values(grid.a + scale * ctx.rng.standard_normal(grid.a.shape))
# --8<-- [end:add_noise]


# --8<-- [start:note_new_file]
def note_new_file(path, ctx=None):
    """A background automation: run by itself on each new file in a folder it is turned on for.
    It only reads the file; LBD writes the summary it asks for into the output folder chosen when
    it was turned on (fixed result: the length of the file's name)."""
    name = Path(path).name
    ctx.save_summary([{"file": path, "letters": len(name)}], name=f"{name} (demo note)")
    return f"LBD Demo: noted {name}"
# --8<-- [end:note_new_file]
