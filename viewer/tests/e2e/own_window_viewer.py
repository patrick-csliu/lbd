"""`lbd-view` for the own-window tests (test_own_window_e2e.py): the system's Save dialog is never
opened in tests, so it "chooses" the proposed name in $LBD_TEST_SAVE_DIR. Run as a program."""

import os
import sys
from pathlib import Path

from lbd_viewer import cli, server


def chosen(folder, name, fmt, title="", fallback=""):
    return str(Path(os.environ["LBD_TEST_SAVE_DIR"]) / name)


if __name__ == "__main__":
    import faulthandler
    import logging
    import signal

    if hasattr(signal, "SIGUSR1"):                # the test asks where each thread is when the viewer hangs
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    logging.basicConfig()
    logging.getLogger("pywebview").setLevel(logging.DEBUG)   # which web engine it chose, in the test's log
    server.native_save_dialog = chosen
    sys.exit(cli.main(sys.argv[1:]))
