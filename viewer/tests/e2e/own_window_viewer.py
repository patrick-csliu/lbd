"""`lbd-view` for the own-window tests (test_own_window_e2e.py): the system's Save dialog is never
opened in tests, so it "chooses" the proposed name in $LBD_TEST_SAVE_DIR. Run as a program."""

import os
import sys
from pathlib import Path

from hidden_desktop import run_hidden

if __name__ == "__main__":
    run_hidden()                             # no test window on the screen of whoever runs the tests (Windows)

from lbd_viewer import cli, server  # noqa: E402 - after it: that first run only starts the second


def chosen(folder, name, fmt, title="", fallback=""):
    return str(Path(os.environ["LBD_TEST_SAVE_DIR"]) / name)


if __name__ == "__main__":
    import faulthandler
    import logging
    import threading
    import time

    def dump_when_asked(path: Path):
        """Where each thread is, when the test asks by making `path` (a signal can't: WebKit uses SIGUSR1)."""
        while True:
            if path.exists():
                path.unlink()
                faulthandler.dump_traceback(all_threads=True)
            time.sleep(0.2)

    if os.environ.get("LBD_TEST_DUMP"):
        threading.Thread(target=dump_when_asked, args=(Path(os.environ["LBD_TEST_DUMP"]),), daemon=True).start()
    logging.basicConfig()
    logging.getLogger("pywebview").setLevel(logging.DEBUG)   # which web engine it chose, in the test's log
    server.native_save_dialog = chosen
    sys.exit(cli.main(sys.argv[1:]))
