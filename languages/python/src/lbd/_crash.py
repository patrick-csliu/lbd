"""Crash points for tests (plan 24, A0): end the process at a named step.

With the environment variable `LBD_CRASH_AT=<name>`, the process ends at once (exit code 3, no
cleanup, like a kill or a power cut for the files) when it reaches the step of that name; without
it, `point` does nothing. The names are the same in every language (tests/crosslang/README.md,
"File safety"):

    writer.started            the .writing file made, before SWMR is on
    writer.finish.reopened    the finish opened the file outside SWMR
    writer.finish.rewritten   the finish rewrote the description, file still open
    writer.finish.copied      finish_on_copy: the copy made, not yet finished
    writer.finish.renamed     the finished file renamed to name.lbd, heartbeat not yet removed
    save.tmp_written          save: the temporary file written, not yet renamed
    save.renamed              save: renamed into place
    edit.opened               an edit opened the file (or its copy)
    edit.changed              an edit changed it, file still open
    edit.undo_note            the undo note is written, the file not yet touched (Python, LBD Viewer)
    edit.longer               the file made longer for the new part
    edit.part                 one more of its places changed
    edit.written              every place changed, the note not yet removed
    edit.note_removed         the change is complete
    edit.noted                a write over measured data (overwrite) wrote the file's `edited` note,
                              the data not yet written (plan 31)
    recover.copied            recover read what the .writing file holds, nothing saved yet
    recover.saved             recover saved the .lbd file, the .writing file not yet removed
    repair.copied             repair made its temporary copy
    repair.cleared            repair cleared the mark on the copy, not yet put in place

`LBD_WAIT_AT=<name>` instead makes the process wait at that step, so a test can let another program act just then: it
makes the file `waiting` in the folder `LBD_WAIT_DIR` and goes on when there is a file `go` in it.

Reaching a point costs one look at the environment.
"""

from __future__ import annotations

import os
import sys
import time
from typing import Any

ENV = "LBD_CRASH_AT"
EXIT_CODE = 3


def point(name: str, *files: Any) -> None:
    """End the process here when `LBD_CRASH_AT` is `name`. `files`: open HDF5 files to flush
    first, so the step's changes are in the file as a kill right after them would leave them
    (HDF5 keeps changes in memory until it flushes)."""
    if os.environ.get(ENV) != name:
        if os.environ.get("LBD_WAIT_AT") == name:
            _wait()
        return
    for f in files:
        f.flush()
    _kill_self()


def _wait() -> None:
    folder = os.environ["LBD_WAIT_DIR"]
    open(os.path.join(folder, "waiting"), "w").close()
    end = time.monotonic() + 300
    while not os.path.exists(os.path.join(folder, "go")) and time.monotonic() < end:
        time.sleep(0.02)


def _kill_self() -> None:
    """End this process as a kill does. On Windows `os._exit` still lets every DLL say goodbye,
    and HDF5's then closes its files cleanly (clearing the "open for writing" mark a kill
    leaves), so the process is terminated instead, as Task Manager or `Popen.kill` do."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateProcess(wintypes.HANDLE(-1), EXIT_CODE)      # -1: this process
    os._exit(EXIT_CODE)
