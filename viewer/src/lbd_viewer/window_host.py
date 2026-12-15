"""LBD's own windows (plan 40): the viewer's pages shown by the system's web engine, through
pywebview (WebView2 on Windows, WebKit on macOS, WebKitGTK on Linux).

The windows' event loop must run on the program's main thread, so the web server then runs in a
thread (as in the macOS app). One hidden window lives as long as the program: the loop keeps
running after the last visible window is closed, so starting LBD again (the Start menu, a
double-clicked file) opens a new window in this program instead of a second LBD.

Every window is a viewer page like a browser tab: it sends heartbeats, takes part in the
multi-page rules (pages.py), and when the last one is closed LBD stops after `--idle-exit`
seconds, as it does when the last tab is closed (on macOS, LBD stays until Quit).
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, List, Optional

TITLE = "LBD Viewer"
DEFAULT_SIZE = (1280, 860)
MIN_SIZE = (640, 420)
STOP_WAIT = 5.0          # seconds the loop may take to end after its windows were closed


def _end_loop() -> None:
    """End the windows' loop itself, when closing every window didn't (GTK's main loop)."""
    if sys.platform.startswith("linux"):
        try:
            from gi.repository import GLib, Gtk

            GLib.idle_add(Gtk.main_quit)
        except Exception:                      # noqa: BLE001 - not GTK: nothing more to do
            pass


class WindowHost:
    """Opens, brings forward and closes LBD's windows. `open` and `focus` may be called from any
    thread (the server's requests); `run` runs the loop on the main thread until `stop`."""

    def __init__(self, place_file: Optional[Path] = None, debug_port: Optional[int] = None):
        import webview

        self.webview = webview
        self.place_file = place_file          # the last window's size and place, on this computer
        self.debug_port = debug_port          # tests: WebView2's debugging port, for Playwright;
                                              # their windows open minimized, out of the way
        self._lock = threading.Lock()
        self._windows: List[Any] = []         # the visible windows, last opened or focused last
        self._keeper = None
        self._stopping = False
        self._running = False                 # the loop runs (webview.start hasn't returned)
        self._engine_said = False
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True   # Help and other links: the default browser
        webview.settings["ALLOW_DOWNLOADS"] = False                 # saving goes through the Save dialog (api.ts)

    # -- windows

    def open(self, url: str) -> None:
        """A new window showing `url`."""
        size, place = self._remembered()
        if self._windows:                     # a second window: a little below and right of the last
            place = None
        with self._lock:
            w = self.webview.create_window(TITLE, url, width=size[0], height=size[1],
                                           x=place[0] if place else None, y=place[1] if place else None,
                                           min_size=MIN_SIZE, text_select=True, minimized=bool(self.debug_port))
            self._windows.append(w)
        # its size and place as they change (pywebview's events), written when it closes: asking the
        # window then would wait for the loop's own thread, where GTK (Linux) runs `closing`
        known = {"width": size[0], "height": size[1], **({"x": place[0], "y": place[1]} if place else {})}

        def resized(width, height):
            known.update(width=width, height=height)

        def moved(x, y):
            known.update(x=x, y=y)

        w.events.resized += resized
        w.events.moved += moved
        w.events.closing += lambda: self._remember(known)
        w.events.closed += lambda: self._closed(w)
        w.events.loaded += self._said_engine

    def focus(self) -> bool:
        """Bring the last window to the front; False when there is no window to bring."""
        with self._lock:
            w = self._windows[-1] if self._windows else None
        if w is None:
            return False
        try:
            w.restore()                        # from the taskbar or the Dock, if it was minimized
            w.show()
            w.on_top = True                    # the systems don't let a program simply take the front;
            w.on_top = False                   # "always on top" for a moment does it on all three
        except Exception:                      # noqa: BLE001 - a window closing meanwhile: open a new one
            return False
        return True

    def count(self) -> int:
        with self._lock:
            return len(self._windows)

    def _closed(self, w) -> None:
        with self._lock:
            if w in self._windows:
                self._windows.remove(w)

    def _said_engine(self) -> None:
        """Once, in the log: the web engine the windows use (pywebview's renderer)."""
        if not self._engine_said:
            self._engine_said = True
            from . import log

            log.write("Info", f"LBD's own window shows the pages with {getattr(self.webview, 'renderer', None) or 'the system web engine'}")

    # -- the loop

    def run(self, should_stop: Callable[[], bool], storage: Optional[Path] = None) -> None:
        """Run the windows' loop on this (the main) thread until `should_stop()` (the server stopped)."""
        if self.debug_port:                    # (pywebview's own setting: the arguments it gives WebView2
            self.webview.settings["REMOTE_DEBUGGING_PORT"] = self.debug_port   # replace an environment variable's)
        self._keeper = self.webview.create_window(TITLE, html="<title>LBD Viewer</title>", hidden=True)

        def watch():
            while not should_stop():
                time.sleep(0.2)
            self.stop()
            deadline = time.monotonic() + STOP_WAIT
            while self._running and time.monotonic() < deadline:
                time.sleep(0.2)
            if self._running:                  # the loop didn't end with its windows (seen with GTK on Linux)
                _end_loop()

        threading.Thread(target=watch, daemon=True, name="LBD windows' watch").start()
        kw: dict = {"private_mode": storage is None}
        if storage is not None:
            storage.mkdir(parents=True, exist_ok=True)
            kw["storage_path"] = str(storage)
        icon = _icon()
        if icon and sys.platform.startswith("linux"):
            kw["icon"] = icon                  # Windows and macOS take the program's own icon
        self._running = True
        try:
            self.webview.start(**kw)
        finally:
            self._running = False

    def stop(self) -> None:
        """Close every window and end the loop."""
        if self._stopping:
            return
        self._stopping = True
        with self._lock:
            windows = list(self._windows)
        def destroy(w):
            try:
                w.destroy()
            except Exception:                  # noqa: BLE001 - already gone
                pass

        for w in windows + ([self._keeper] if self._keeper else []):   # each on its own: one that waits for
            threading.Thread(target=destroy, args=(w,), daemon=True).start()   # its window doesn't hold the rest

    # -- size and place

    def _remembered(self):
        try:
            data = json.loads(self.place_file.read_text(encoding="utf-8")) if self.place_file else {}
            size = (max(MIN_SIZE[0], int(data["width"])), max(MIN_SIZE[1], int(data["height"])))
            place = (int(data["x"]), int(data["y"])) if "x" in data else None
            return size, place
        except (OSError, ValueError, KeyError, TypeError):
            return DEFAULT_SIZE, None

    def _remember(self, known: dict) -> None:
        """Write a closing window's last size and place (`known`), for the next window."""
        if not self.place_file:
            return
        try:
            data = {k: int(v) for k, v in known.items() if v is not None}
            if data["width"] < MIN_SIZE[0] or data["height"] < MIN_SIZE[1]:
                return                        # minimized: keep the size it had
            self.place_file.parent.mkdir(parents=True, exist_ok=True)
            self.place_file.write_text(json.dumps(data), encoding="utf-8")
        except Exception:                     # noqa: BLE001 - only a convenience; the next window takes the default
            pass


def _icon() -> Optional[str]:
    """LBD's icon as a file, where the system wants one given (Linux)."""
    here = Path(__file__).parent / "static" / "lbd.png"
    return str(here) if here.is_file() else None
