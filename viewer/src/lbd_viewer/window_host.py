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
STARTING_WAIT = 10.0     # seconds to wait for the windows' loop, or for the "Starting" window
# What LBD's window shows while the viewer starts (plan 41, A2): the window comes at once, the page
# about a second later, in the same window.
STARTING_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>LBD Viewer</title><style>
html, body { height: 100%; margin: 0; }
body { display: flex; align-items: center; justify-content: center; font: 15px system-ui, sans-serif;
       color: #555; background: #f6f7f9; }
@media (prefers-color-scheme: dark) { body { color: #bbb; background: #1e1f22; } }
</style></head><body>Starting LBD Viewer…</body></html>"""


def _end_loop() -> None:
    """End the windows' loop itself, when closing every window didn't (GTK's main loop)."""
    if sys.platform.startswith("linux"):
        try:
            from gi.repository import GLib, Gtk

            GLib.idle_add(Gtk.main_quit)
        except Exception:                      # noqa: BLE001 - not GTK: nothing more to do
            pass


def _to_front(w: Any) -> None:
    """The systems don't let a program simply take the front; "always on top" for a moment does it.

    On Windows asked of the system itself (`SetWindowPos`), not through pywebview's `on_top`: that
    sets a .NET property from this thread while holding Python's lock and waits for the window's
    thread, which may be waiting for that lock: LBD froze for good when it was started again on a
    busy computer (plan 41). ctypes lets go of the lock, and the system doesn't wait for the window."""
    if sys.platform != "win32":
        w.on_top = True
        w.on_top = False
        return
    import ctypes
    from ctypes import wintypes

    place = ctypes.WinDLL("user32").SetWindowPos
    place.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    hwnd = wintypes.HWND(w.native.Handle.ToInt64())
    flags = 0x0001 | 0x0002 | 0x4000           # keep its size, keep its place, don't wait for its thread
    for where in (-1, -2):                     # HWND_TOPMOST, then HWND_NOTOPMOST
        place(hwnd, wintypes.HWND(where), 0, 0, 0, 0, flags)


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
        self._starting_wanted = False         # `open_starting` was asked: `run` shows that window first
        self._starting_made = threading.Event()   # ... and it is there (or couldn't be made)
        self.ready = threading.Event()        # a window has shown its page, or none will come: see `open_starting`
        self._starting = None                 # the window shown while the viewer starts, until its first page
        self._starting_closed = False         # ... closed by the user before that: no first window then
        self._stopping = False
        self._running = False                 # the loop runs (webview.start hasn't returned)
        self._engine_said = False
        self._page_asked = False              # a viewer page was opened (`open`)
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True   # Help and other links: the default browser
        webview.settings["ALLOW_DOWNLOADS"] = False                 # saving goes through the Save dialog (api.ts)

    # -- windows

    def open_starting(self) -> None:
        """Ask for the window shown while the viewer starts ("Starting LBD Viewer…"): `run` opens it
        as soon as its loop runs, and the first page opened (`open`) is shown in it.

        Not made here, before the loop: pywebview runs the whole loop in the first window made, which
        must be the hidden one that lives as long as the program. With this one first, bringing it
        forward (LBD started again) froze the program on Windows.

        `ready` is set once it shows its words. Load nothing big in another thread before: the web
        engine's own loading (.NET and WebView2 on Windows) at the same time as a compiled Python
        module's (matplotlib's) locked Windows' loader for good in about one start in nine."""
        self._starting_wanted = True

    def _make_starting(self) -> None:
        """Open the "Starting" window (in a thread of its own, once the hidden window is there)."""
        try:
            self._keeper.events.shown.wait(STARTING_WAIT)
            with self._lock:
                if self._stopping:
                    return
            w = self._new(html=STARTING_HTML)
            with self._lock:
                if w in self._windows:        # (else closed already)
                    self._starting = w
                else:
                    self._starting_closed = True
        except Exception as e:                # noqa: BLE001 - the first page then opens a window of its own
            from . import log

            log.write("Warning", f"the window shown while LBD Viewer starts couldn't be opened: {e}")
            self.ready.set()
        finally:
            self._starting_made.set()

    def open(self, url: str) -> None:
        """A window showing `url`: the "Starting" window when it is still waiting for its page, else
        a new one. Nothing when the user closed the "Starting" window before the first page: they
        didn't want LBD's window after all (LBD stops after its idle time, as with no page)."""
        self._page_asked = True
        if self._starting_wanted:
            self._starting_made.wait(STARTING_WAIT)      # the viewer was ready before its window
        with self._lock:
            starting, self._starting = self._starting, None
            closed, self._starting_closed = self._starting_closed, False
        if closed:
            return
        if starting is not None:
            starting.load_url(url)
            return
        self._new(url=url)

    def _new(self, url: Optional[str] = None, html: Optional[str] = None):
        """A new visible window (a page's address, or `html`), its size and place followed."""
        size, place = self._remembered()
        if self._windows:                     # a second window: a little below and right of the last
            place = None
        with self._lock:
            w = self.webview.create_window(TITLE, url, html=html, width=size[0], height=size[1],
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
        return w

    def focus(self) -> bool:
        """Bring the last window to the front; False when there is no window to bring."""
        with self._lock:
            w = self._windows[-1] if self._windows else None
        if w is None or w is self._starting:   # (still "Starting": its page comes with `open`)
            return False
        try:
            w.restore()                        # from the taskbar or the Dock, if it was minimized
            w.show()
            _to_front(w)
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
            if w is self._starting:
                self._starting = None
                self._starting_closed = True
                self.ready.set()

    def _said_engine(self) -> None:
        """A window shows its page. Once, in the log: the web engine the windows use (pywebview's renderer)."""
        self.ready.set()
        if self._page_asked and not self._engine_said:   # (not for the "Starting" words: the log loads the
                                                         # viewer's modules, which are on their way then)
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
        if self._starting_wanted:
            threading.Thread(target=self._make_starting, daemon=True, name="LBD's first window").start()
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
