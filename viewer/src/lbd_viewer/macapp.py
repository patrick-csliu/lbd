"""The macOS app (LBD Viewer.app): double-clicked .lbd files, the Dock icon and Quit.

On macOS, opening a file from Finder doesn't start a program with the file name. macOS sends the
app an "open documents" event, starting the app first if needed. These events arrive only on the
main thread, so the app runs an event loop there and the web server in a background thread:

- in LBD's own window (plan 40), the windows' loop (Cocoa, through pywebview), with Finder's
  events and the Dock click added to its app delegate. As Mac apps do, LBD stays in the Dock
  after its last window is closed, until Quit;
- with a Chrome or Edge window or a browser tab, Tk's loop, which receives the same events.

packaging/entry.py runs this when Finder starts the app; `lbd-view` with arguments (Terminal,
the smoke test) works as on every other system.
"""

from __future__ import annotations

import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable, List

from . import cli
from .config import ConfigError
from .server import deliver_files

TICK_MS = 200          # how often the event loop checks for work
FIRST_TAB_AFTER = 1.0  # seconds to wait for a document from Finder before opening the main tab


def show_alert(message: str) -> None:
    """A macOS alert, in its own process so the event loop keeps running."""
    text = message.replace("\\", "\\\\").replace('"', '\\"')
    subprocess.Popen(["osascript", "-e", f'display alert "LBD Viewer" message "{text}" as warning'])


class MacApp:
    """What the app does with macOS's events. Tk only calls these; tests call them directly."""

    def __init__(self, running: cli.Running, open_url: Callable[[str], object] = webbrowser.open,
                 alert: Callable[[str], None] = show_alert, forward: Callable[[], bool] = lambda: False):
        self.running, self.open_url, self.alert = running, open_url, alert
        self.forward = forward           # bring LBD's window to the front; False: there is none
        self.pending: List[str] = []     # documents that arrived before the server answered
        self.shown = False               # a viewer tab has been opened
        self.started_at = None

    # -- event handlers (called by Tk on the main thread)

    def open_documents(self, *paths: str) -> None:
        """Finder: open these files or folders (also the document that started the app)."""
        self.pending.extend(paths)

    def reopen(self) -> None:
        """The Dock icon was clicked while the app runs: show the viewer (its window, if it has one)."""
        if self.running.server.started:
            if not self.forward():
                self.open_url(self.running.url())
            self.shown = True

    def quit(self) -> None:
        """⌘Q or Dock > Quit."""
        self.running.stop()

    # -- the work, done on each tick of the event loop

    def tick(self, now: float) -> bool:
        """Open pending documents once the server answers. False when the app should quit."""
        if self.running.stopped:
            return False
        if not self.running.server.started:
            return True
        if self.started_at is None:
            self.started_at = now
        if self.pending:
            paths, self.pending = self.pending, []
            self._open(paths)
        elif not self.shown and now - self.started_at >= FIRST_TAB_AFTER:
            self.open_url(self.running.url())      # started from the Dock or Launchpad
            self.shown = True
        return True

    def _open(self, paths: List[str]) -> None:
        """Like lbd-view: files and folders go to the open viewer page (setting "open_files_in":
        "viewer"); a browser tab opens only for what no page took, or with "browser-tab"."""
        state = self.running.state
        problems = [f"{p}: not found" for p in paths if not Path(p).exists()]
        files = [p for p in paths if Path(p).is_file()]
        dirs = []
        for d in (p for p in paths if Path(p).is_dir()):
            try:
                state.config.add_root(d)
                dirs.append(d)
            except ConfigError as e:
                problems.append(f"{d}: {e}")

        tabs, main_tab = files, bool(dirs)    # what needs browser tabs, unless a page takes it
        if state.config.settings()["open_files_in"] == "viewer":
            result = deliver_files(state, files, dirs)
            problems += [f"{p}: being moved between viewer pages; try again in a moment" for p in result["busy"]]
            tabs = result["unplaced"]
            main_tab = bool(dirs) and not files     # only folders: show them (a page can't come forward)
            self.shown = self.shown or result["delivered"]
        for f in tabs:
            self.open_url(self.running.url(state.open_file(f)))
        if main_tab and not self.forward():
            self.open_url(self.running.url())
        self.shown = self.shown or bool(tabs) or main_tab
        if problems:
            self.alert("Couldn't open:\n" + "\n".join(problems))


def run() -> int:
    """Run the app until Quit: in LBD's own window, or (a browser's) until it is idle, no viewer
    tab for 90 s, as on other systems."""
    args = cli.build_parser().parse_args([])
    choice, host = cli._how_to_open(args)
    if host is not None:
        args.idle_exit = 0                            # a Mac app stays in the Dock until Quit
        return _run_with_windows(args, choice, host)
    import tkinter

    running = cli.start(args, [], [], on_started=lambda r: None, choice=choice)
    app = MacApp(running, open_url=lambda url: running.state.opener.show([url], url))
    if running.notice:                                # older than the version used before
        app.alert(running.notice)
    server = threading.Thread(target=running.run, daemon=True)
    server.start()

    root = tkinter.Tk()
    root.withdraw()                                   # no window: the viewer is in the browser
    root.createcommand("::tk::mac::OpenDocument", app.open_documents)
    root.createcommand("::tk::mac::ReopenApplication", app.reopen)
    root.createcommand("::tk::mac::Quit", app.quit)

    def poll():
        if app.tick(time.monotonic()):
            root.after(TICK_MS, poll)
        else:
            root.quit()

    root.after(TICK_MS, poll)
    root.mainloop()
    running.stop()
    server.join(timeout=10)
    return 0


def _run_with_windows(args, choice, host) -> int:
    """LBD's own windows: Finder's documents and the Dock click come through pywebview's app
    delegate; the documents are handed over on a thread, as Tk's loop does on its ticks."""
    running = cli.start(args, [], [], on_started=lambda r: None, choice=choice, host=host)
    app = MacApp(running, open_url=host.open, forward=host.focus)
    if running.notice:
        app.alert(running.notice)
    _add_to_app_delegate(app)

    def ticks():
        while app.tick(time.monotonic()):
            time.sleep(TICK_MS / 1000)

    threading.Thread(target=ticks, daemon=True, name="Finder's documents").start()
    cli._run_with_windows(running, host)
    return 0


def _add_to_app_delegate(app: MacApp) -> None:
    """Finder's "open documents" and the Dock click, on pywebview's app delegate (PyObjC)."""
    import objc
    from webview.platforms.cocoa import BrowserView

    def application_openFiles_(self, sender, paths):
        app.open_documents(*[str(p) for p in paths])
        sender.replyToOpenOrPrint_(0)                 # NSApplicationDelegateReplySuccess

    def applicationShouldHandleReopen_hasVisibleWindows_(self, sender, visible):
        app.reopen()
        return True

    objc.classAddMethods(BrowserView.AppDelegate, [
        objc.selector(application_openFiles_, selector=b"application:openFiles:", signature=b"v@:@@"),
        objc.selector(applicationShouldHandleReopen_hasVisibleWindows_,
                      selector=b"applicationShouldHandleReopen:hasVisibleWindows:", signature=b"Z@:@Z"),
    ])
