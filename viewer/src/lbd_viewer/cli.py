"""`lbd-view`: start the viewer (or reuse a running one) and open it in the browser.

    lbd-view                      open the viewer
    lbd-view file.lbd             open a file (this is what double-clicking runs)
    lbd-view some/folder          add a folder to the folder panel and open the viewer
    lbd-view --stop               stop the running viewer gently (the installers use this)
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Sequence

import platformdirs

from . import VERSION, VERSION_SHOWN, opening

# Only the standard library and opening.py at the top: a second `lbd-view` (a double-clicked file
# while LBD runs) only hands its files to the running viewer, so it doesn't wait for the server's
# modules (matplotlib, h5py, ...: over a second). Each function imports what else it needs.
if TYPE_CHECKING:
    from .config import Config
    from .server import AppState


def lock_path() -> Path:
    """The "running viewer" record (port, token, pid), so a second `lbd-view` reuses the viewer.
    In the user's runtime folder; LBD_RUNTIME_DIR overrides it (tests, a second copy)."""
    env = os.environ.get("LBD_RUNTIME_DIR")
    d = Path(env) if env else Path(platformdirs.user_runtime_dir("lbd", appauthor=False))
    d.mkdir(parents=True, exist_ok=True)
    return d / "server.json"


def _api(port: int, token: str, method: str, path: str, body: Optional[dict] = None, timeout: float = 2.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, method=method,
        headers={"X-LBD-Token": token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "null")


def _running_server() -> Optional[dict]:
    """The lock file of a viewer that is running and answering, else None. A record that can't be
    used (missing, damaged, of another shape: F-406) means no viewer is running: a new one starts
    and writes a good record. A viewer on the same settings that keeps its record in another runtime
    folder (LBD_RUNTIME_DIR) or none (`--dev`) is found by its mark (`SettingsMark`, plan 30g): two
    viewers on one Library could both write its files and its database, so it gets the files too."""
    try:
        info = json.loads(lock_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        info = None
    if _answering(info):
        return info
    from lbd.plugins import cli as plugin_cli

    try:
        marks = plugin_cli.viewers_on(plugin_cli.settings_folder())
    except OSError:
        return None
    return next((m for m in marks if _answering(m)), None)


PING_WAIT = 6.0        # seconds a running viewer may take to say that it is there


def _answering(info: Any) -> bool:
    """Whether `info` ({"port", "token", ...}) names an LBD Viewer that answers."""
    if not (isinstance(info, dict) and isinstance(info.get("port"), int) and not isinstance(info["port"], bool)
            and 0 < info["port"] <= 65535 and isinstance(info.get("token"), str) and info["token"].isascii()):
        return False
    try:
        # (no viewer there: refused at once. One that is busy, on a busy computer, may take seconds:
        # given up too soon, a second LBD started beside it)
        pong = _api(info["port"], info["token"], "GET", "/api/ping", timeout=PING_WAIT)
    except Exception:                                  # noqa: BLE001 - whatever answers there (or not), it isn't ours
        return False
    return isinstance(pong, dict) and pong.get("app") == "lbd-viewer"


START_WAIT = 60.0      # seconds a start waits for another lbd-view that is starting a viewer (F-405)


class StartLock:
    """Only one `lbd-view` at a time looks for a running viewer and starts one (F-405): Explorer
    opens several selected files as one `lbd-view` each, at the same moment, and each found no
    viewer and started its own. The others wait here, then find the new viewer and hand it their
    files.

    An exclusive lock on `start.lock` next to the "running viewer" record: the system releases it
    when the holder's process ends, so a start that crashed never blocks the next. Held from before
    the look for a running viewer until the new one answers (`release()`, called when it serves or
    stops). Waiting longer than START_WAIT goes on without it, saying so."""

    def __init__(self, path: Optional[Path] = None):
        self.path = path or lock_path().with_name("start.lock")
        self._f = None

    def acquire(self, wait: float = START_WAIT) -> bool:
        self._f = open(self.path, "a+b")                 # noqa: SIM115 - held until release()
        deadline = time.monotonic() + wait
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    self._f.seek(0)
                    msvcrt.locking(self._f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self._f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                if time.monotonic() > deadline:
                    print(f"lbd-view: another start of the viewer took more than {wait:g} s; going on",
                          file=sys.stderr)
                    return False
                time.sleep(0.1)

    def release(self) -> None:
        f, self._f = self._f, None
        if f is not None:
            f.close()                                   # closing the file ends the lock (both systems)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PortInUse(Exception):
    """The port asked for is taken; the message says what to do."""


def _check_port(port: int, chosen: bool) -> None:
    """PortInUse if another program listens on `port` (F-2006: uvicorn's own error was a raw
    "[Errno 10048] error while attempting to bind", partly in the system's language)."""
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        how = "Choose another port, or leave --port out to pick a free one." if chosen else \
            "Stop the program using it (another viewer started with --dev?), then try again."
        raise PortInUse(f"port {port} is in use by another program. {how}") from None
    finally:
        s.close()


def viewer_url(port: int, token: str, open_path: Optional[str] = None) -> str:
    from . import scan

    q = {"token": token}
    if open_path:
        q["open"] = open_path
        if scan.is_writing(open_path):                  # being measured: Explore, never Figure
            q["in"] = "explore"
    return f"http://127.0.0.1:{port}/?{urllib.parse.urlencode(q)}"


def _split_args(paths: List[str]):
    """(files, folders) among `paths`; paths that don't exist are reported on stderr."""
    files, dirs = [], []
    for raw in paths:
        p = Path(raw).expanduser()
        if p.is_dir():
            dirs.append(str(p.resolve()))
        elif p.is_file():
            files.append(str(p.resolve()))
        else:
            print(f"lbd-view: not found: {raw}", file=sys.stderr)
    return files, dirs


def _port(text: str) -> int:
    n = int(text)
    if not 0 <= n <= 65535:
        raise argparse.ArgumentTypeError(f"{n} is not a port number (0-65535)")
    return n


def _seconds(text: str) -> float:
    v = float(text)
    if not v >= 0:
        raise argparse.ArgumentTypeError("must be 0 (never) or a positive number of seconds")
    return v


def _hand_over(port: int, token: str, method: str, path: str, body: dict) -> None:
    """Send a request to the running viewer; report (don't crash on) a refusal."""
    try:
        _api(port, token, method, path, body)
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode() or "{}").get("detail", e.reason)
        except ValueError:
            detail = e.reason
        print(f"lbd-view: the running viewer refused {body.get('path')}: {detail}", file=sys.stderr)


def _open_files_in(port: int, token: str) -> Optional[str]:
    """The running viewer's setting for double-clicked files ("viewer" or "browser-tab"); None
    from a viewer too old to have it."""
    try:
        return _api(port, token, "GET", "/api/state").get("open_files_in")
    except (OSError, ValueError):
        return None


def _deliver(port: int, token: str, files: List[str], dirs: List[str]) -> Optional[dict]:
    """Hand files and folders to the running viewer's open page (server.deliver_files).
    None if that failed: then the caller opens browser tabs as before."""
    try:
        return _api(port, token, "POST", "/api/deliver", {"files": files, "dirs": dirs}, timeout=DELIVER_WAIT)
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode() or "{}").get("detail", e.reason)
        except ValueError:
            detail = e.reason
        print(f"lbd-view: the running viewer refused the files: {detail}", file=sys.stderr)
        return None
    except (OSError, ValueError):
        return None


DELIVER_WAIT = 40.0    # seconds for the viewer's answer: it waits for a page on its way, then for that page (pages.py)
BUSY_WAIT = 20.0       # seconds to wait for files being moved between pages (a move takes at most 15 s)


def _deliver_when_moved(port: int, token: str, busy: List[str], wait: float = BUSY_WAIT,
                        clock: Callable[[], float] = time.monotonic) -> List[str]:
    """Files that were being moved between viewer pages when they were double-clicked (F-411):
    handed to the viewer again once the move has ended, so they open (or are shown where they
    went). Returns the files no page took, for new browser tabs: also those still moving after
    `wait` seconds, whose tab then says why."""
    deadline = clock() + wait
    left = list(busy)
    unplaced: List[str] = []
    while left:
        time.sleep(0.5)
        result = _deliver(port, token, left, [])
        if result is None:                       # the viewer refused or went: tabs for them
            return unplaced + left
        if not result["delivered"]:
            unplaced += [p for p in result["unplaced"] if p in left and p not in unplaced]
        left = list(result["busy"])
        if left and clock() > deadline:
            print(f"lbd-view: {', '.join(left)} still being moved between viewer pages; opening a new tab",
                  file=sys.stderr)
            return unplaced + left
    return unplaced


def _open_tabs(port: int, token: str, files: List[str], no_browser: bool, way: Optional[str] = None,
               forward_only: bool = False) -> None:
    """Show `files` (none: the viewer itself) in the running viewer on `port`, the way it opens
    its pages (opening.py: its own window, a Chrome or Edge window, a browser tab), or `way`.
    With no window the viewer can bring forward, `forward_only` does nothing. A viewer that can't
    say (an older one) gets browser tabs, as before plan 40."""
    urls = [viewer_url(port, token, f) for f in files] or [viewer_url(port, token)]
    if no_browser:
        for u in urls:
            print(u, flush=True)  # at once, also when the output goes to a pipe or a log
        return
    try:
        _api(port, token, "POST", "/api/show", {"urls": urls if files else [], "way": way, "forward_only": forward_only},
             timeout=10)
        return
    except (OSError, ValueError):
        pass
    if not forward_only:
        for u in urls:
            webbrowser.open(u)


def _plugin_options(args: argparse.Namespace, data_folders: Sequence[str] = ()) -> Optional[str]:
    """--no-plugins and --plugin-dev (plan 30): checked, and both start a new viewer (a running
    one has its own plugins). --no-plugins also turns plugins off for the viewer's processes and
    scripts it starts (LBD_NO_PLUGINS=1). A --plugin-dev folder in one of `data_folders` is
    refused: LBD never loads a plugin from a data folder. Returns what is wrong, or None."""
    from . import plugin_state

    if args.no_plugins and args.plugin_dev:
        return ("--no-plugins and --plugin-dev can't be used together: leave out --no-plugins to load the plugin, "
                "or --plugin-dev to start without plugins")
    for folder in args.plugin_dev:
        if not Path(folder).is_dir():
            return f"--plugin-dev {folder}: not a folder; give a plugin's project folder (with its pyproject.toml)"
        holder = next((d for d in data_folders if plugin_state._inside(Path(folder), Path(d))), None)
        if holder is not None:
            return f"--plugin-dev {plugin_state._in_data_folder(Path(folder).resolve(), Path(holder))}"
    if args.no_plugins:
        os.environ[plugin_state.NO_PLUGINS_ENV] = "1"
    if args.no_plugins or args.plugin_dev:
        args.new = True
    return None


def _data_folders(dirs: Sequence[str]) -> List[str]:
    """The data folders a new viewer will have: the settings' folders and those given now."""
    from .config import Config

    try:
        roots = list(Config().settings()["roots"])
    except Exception:  # noqa: BLE001 - settings that can't be read: the viewer says so when it starts
        roots = []
    return roots + list(dirs)


def build_parser() -> argparse.ArgumentParser:

    ap = argparse.ArgumentParser(prog="lbd-view", description="LBD Viewer")
    ap.add_argument("paths", nargs="*", help=".lbd files to open, or folders to add to the folder panel")
    ap.add_argument("--port", type=_port, default=0, help="port (default: any free port)")
    ap.add_argument("--no-browser", action="store_true", help="print the URL instead of opening a browser")
    ap.add_argument("--open-in", choices=opening.WAYS, default=None,
                    help="how the pages open this time: LBD's own window, a Chrome or Edge window, or a browser "
                         "tab (default: the setting, Settings > General; with --dev: a browser tab)")
    ap.add_argument("--idle-exit", type=_seconds, default=90.0,
                    help="stop after this many seconds without an open viewer tab (0 = never)")
    ap.add_argument("--dev", action="store_true",
                    help="development: port 8765, token 'dev', never exit; for the Vite dev server")
    ap.add_argument("--new", action="store_true", help="always start a new server")
    ap.add_argument("--stop", action="store_true",
                    help="stop the running viewer (labels waiting are written first) and exit")
    # plugins (plan 30): both start a new viewer, so a running one never ignores them
    ap.add_argument("--no-plugins", action="store_true",
                    help="start a new viewer with plugins turned off: none is looked for, listed or run")
    ap.add_argument("--plugin-dev", action="append", default=[], metavar="FOLDER",
                    help="load the plugin project in FOLDER, on for this run and marked development "
                         "(repeatable); starts a new viewer")
    ap.add_argument("--version", action="version", version=f"LBD Viewer {VERSION_SHOWN}")
    return ap


class Running:
    """A started viewer: `run()` serves until it stops (idle, `stop()`, Ctrl+C), in any thread."""

    def __init__(self, state: AppState, server, port: int, lock: Optional[Path]):
        self.state, self.server, self.port, self.lock = state, server, port, lock
        self.notice: Optional[str] = None     # for the user at the start (an older version: _note_version)

    def url(self, open_path: Optional[str] = None) -> str:
        return viewer_url(self.port, self.state.token, open_path)

    def stop(self) -> None:
        self.server.should_exit = True

    @property
    def stopped(self) -> bool:
        return self.server.should_exit

    def run(self) -> None:
        from lbd.plugins import cli as plugin_cli

        from . import library, plugin_draw, workers

        mark = plugin_cli.SettingsMark(self.state.config.dir)    # so a --plugin-dev viewer finds this one
        try:
            mark.hold(self.port, self.state.token)
        except OSError as e:
            print(f"lbd-view: couldn't mark this viewer as running in the settings folder: {e}", file=sys.stderr)
        try:
            self.server.run()
        finally:
            # Stopping. A second Ctrl+C now would cut short what follows (writing labels), so it
            # is ignored until the end; closing the window still stops at once.
            with _ignoring_ctrl_c():
                _wait_for_requests()             # a save still running finishes first
                try:
                    self.state.close()           # labels still waiting are written into their files
                except Exception as e:           # noqa: BLE001 - stopping anyway; said in the log
                    print(f"lbd-view: while stopping: {e}", file=sys.stderr)
                workers.close_shared()           # the drawing processes (they only read files)
                plugin_draw.close_shared()       # and those drawing with plugins (plan 30, 3c)
                library.close_pattern_pool()     # the search's pattern processes (23, F-502)
            mark.release()
            if self.lock:
                try:
                    if json.loads(self.lock.read_text(encoding="utf-8")).get("pid") == os.getpid():
                        self.lock.unlink()
                except (OSError, ValueError):
                    pass


GRACEFUL_STOP = 2.0     # seconds the server waits for running requests (a save) to answer when stopping
WAKE_GRACE = 15.0       # after the computer woke up, the open pages have this long to say they are there


class IdleWatch:
    """When the viewer stops by itself (`--idle-exit`): `idle` seconds after the last page's last
    heartbeat (every 10 s from each open page), or 60 s or more if no page ever came.

    After the computer slept, the clock has moved on (on Windows the monotonic clock counts the
    sleep), so the first look would see a long silence and stop the viewer under an open page.
    A look that comes much later than its TICK means the computer slept: the pages then get
    WAKE_GRACE seconds to send their next heartbeat (plan 16.17)."""

    TICK = 2.0

    def __init__(self, idle: float, clock: Callable[[], float] = time.monotonic):
        self.idle, self.clock = idle, clock
        self.last_look = clock()
        self.not_before = 0.0

    def should_stop(self, last_heartbeat: Optional[float], started: float) -> bool:
        if self.idle <= 0:                       # 0: never
            return False
        now = self.clock()
        if now - self.last_look > 3 * self.TICK:  # this watch didn't run: the computer slept
            self.not_before = now + WAKE_GRACE
        self.last_look = now
        if now < self.not_before:
            return False
        limit = self.idle if last_heartbeat else max(self.idle, 60)   # the first tab needs time to start
        return now - (last_heartbeat or started) > limit


def _make_server(config, on_stop: Callable[[], None]):
    """The uvicorn server, with a quick and quiet stop (plan 16.16).

    - `on_stop` runs as the stop begins: the open pages' waiting requests (long polls) answer at
      once, so the server doesn't wait for them.
    - Ctrl+C (Ctrl+Break, or the system asking the program to stop) stops it; a second one
      stops it without waiting. uvicorn's own handler raises the signal again once the server
      has stopped: that printed a KeyboardInterrupt traceback, and on Windows a Ctrl+Break
      ended the program before the waiting labels were written. This one doesn't.
    """
    import uvicorn  # imported late: it is slow to import and not needed when reusing a server

    class Server(uvicorn.Server):
        def handle_exit(self, sig, frame) -> None:
            if self.should_exit:
                self.force_exit = True
            else:
                self.should_exit = True

        async def shutdown(self, sockets=None) -> None:
            on_stop()
            await super().shutdown(sockets)

    return Server(config)


def _wait_for_requests() -> None:
    """Wait for requests still running in their threads after the server stopped (a save that
    takes longer than GRACEFUL_STOP), so the data is written before the program ends."""
    said, start = False, time.monotonic()
    idle = 0
    while idle < 2:                              # looked at twice: a request may just be starting in its thread
        idle = 0 if _requests_running() else idle + 1
        if not idle and not said and time.monotonic() - start > 1.0:
            print("lbd-view: waiting for a save to finish...", file=sys.stderr, flush=True)
            said = True
        time.sleep(0.02)


def _requests_running() -> bool:
    """Is a request at work in one of the server's threads? A thread that waits for its next request
    isn't (since anyio 4.17 such threads stay for 10 s after the server stopped): it runs
    nothing but the waiting itself, code of anyio and Python's threading and queue."""
    waiting = {"anyio", "threading", "queue"}
    frames = sys._current_frames()
    for t in threading.enumerate():
        if t.name != "AnyIO worker thread" or t is threading.current_thread():
            continue
        frame = frames.get(t.ident)
        while frame is not None:
            if frame.f_globals.get("__name__", "").partition(".")[0] not in waiting:
                return True
            frame = frame.f_back
    return False


class _ignoring_ctrl_c:
    """In the main thread: Ctrl+C and Ctrl+Break do nothing inside the `with` block."""

    SIGNALS = [s for s in (getattr(signal, "SIGINT", None), getattr(signal, "SIGBREAK", None)) if s is not None]

    def __enter__(self):
        self.saved = {}
        if threading.current_thread() is threading.main_thread():
            for s in self.SIGNALS:
                self.saved[s] = signal.signal(s, signal.SIG_IGN)
        return self

    def __exit__(self, *exc) -> None:
        for s, handler in self.saved.items():
            signal.signal(s, handler)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.stop:
        return stop_running()

    files, dirs = _split_args(args.paths)
    if args.paths and not files and not dirs:
        print("lbd-view: none of the given files or folders exist", file=sys.stderr)
        return 2
    problem = _plugin_options(args, _data_folders(dirs) if args.plugin_dev else ())

    if problem:
        print(f"lbd-view: {problem}", file=sys.stderr)
        return 2
    if args.plugin_dev or args.no_plugins:
        from lbd.plugins import cli as plugin_cli
    if args.plugin_dev and plugin_cli.viewer_on_same_settings("lbd-view"):
        return 1                                 # two viewers on one Library: said, as `lbd plugin dev` says it
    if args.no_plugins and plugin_cli.viewer_on_same_settings("lbd-view", "the --no-plugins viewer"):
        return 1                                 # the same rule: a --no-plugins viewer is a new one too

    # Reuse a running viewer: hand it the files and folders. Files open in the viewer page that is
    # already open (setting "open_files_in": "viewer"), else in new browser tabs. Without files
    # (the Start menu, the program itself, a folder) a new browser tab opens: a page that is
    # already open can't be brought to the front by the viewer (browsers don't allow it), so
    # "come forward" would show nothing.
    start_lock = None
    if not args.new and not args.dev:
        start_lock = StartLock()
        start_lock.acquire()
        running = _running_server()
        if running:
            start_lock.release()
            port, token = running["port"], running["token"]
            given = [f"--{name}" for name, default in (("port", 0), ("idle-exit", 90.0))
                     if getattr(args, name.replace("-", "_")) != default]
            if given:
                print(f"lbd-view: LBD Viewer is running already (port {port}), so {' and '.join(given)} changed nothing; "
                      "add --new to start another one with it", file=sys.stderr)
            if files and not args.no_browser and _open_files_in(port, token) == "viewer":
                result = _deliver(port, token, files, dirs)
                if result is not None:
                    unplaced = list(result["unplaced"]) if not result["delivered"] else []
                    unplaced += _deliver_when_moved(port, token, result["busy"])
                    if len(unplaced) > 1:        # no page open: one for the first file, which takes the others
                        _open_tabs(port, token, unplaced[:1], no_browser=False, way=args.open_in)
                        others = _deliver(port, token, unplaced[1:], [])
                        unplaced = unplaced[1:] if others is None else [] if others["delivered"] else list(others["unplaced"])
                    if unplaced:
                        _open_tabs(port, token, unplaced, no_browser=False, way=args.open_in)
                    else:                        # LBD's own window holding them comes forward
                        _open_tabs(port, token, [], no_browser=False, way=args.open_in, forward_only=True)
                    return 0
            for d in dirs:
                _hand_over(port, token, "POST", "/api/roots", {"path": d})
            for f in files:
                _hand_over(port, token, "POST", "/api/open", {"path": f})
            _open_tabs(port, token, files, args.no_browser, way=args.open_in)
            return 0

    choice, host = _how_to_open(args)
    try:
        if host is not None:
            _start_in_window(args, files, dirs, start_lock, choice, host)
        else:
            start(args, files, dirs, start_lock=start_lock, choice=choice, host=host).run()
    except KeyboardInterrupt:                    # Ctrl+C while starting: a normal stop too
        pass
    except PortInUse as e:
        print(f"lbd-view: {e}", file=sys.stderr)
        return 2
    finally:
        if start_lock is not None:
            start_lock.release()
    print("LBD Viewer stopped", flush=True)
    return 0


def _how_to_open(args: argparse.Namespace):
    """(opening.Choice, WindowHost or None): how this new viewer shows its pages. `--open-in`
    first, then a browser tab for `--dev` and `--no-browser`, else the setting of this computer.
    LBD's own window needs the window host, made here on the main thread. Read with the standard
    library only (where.py), so the window can show before the viewer's modules are loaded."""
    from . import where

    try:
        wanted = args.open_in or ("tab" if args.dev or args.no_browser else where.open_in(opening.WAYS, opening.DEFAULT))
    except ValueError as e:                                  # this-computer.json can't be read
        wanted, problem = "tab", f"{e}. LBD opens in a browser tab."
    else:
        problem = None
    choice = opening.pick(wanted) if problem is None else opening.Choice("tab", None, problem)
    if choice.note:
        print(f"lbd-view: {choice.note}", file=sys.stderr)
    if choice.way != "window":
        return choice, None
    from . import window_host

    try:
        local = where.local_dir()
        debug = os.environ.get("LBD_WINDOW_DEBUG_PORT")      # tests drive the window with Playwright
        return choice, window_host.WindowHost(place_file=local / "window.json",
                                              debug_port=int(debug) if debug else None)
    except Exception as e:                                   # noqa: BLE001 - said, and the next way is used
        return _without_window(f"LBD's own window couldn't be made ({e})"), None


def _without_window(problem: str) -> "opening.Choice":
    """The next way when LBD's own window failed: `problem` is said in its note."""
    choice = opening.choose("window", problem, opening.find_browser())
    print(f"lbd-view: {choice.note}", file=sys.stderr)
    return choice


WINDOW_FIRST = 15.0      # seconds the viewer waits for its window before it starts loading all the same


def _start_in_window(args: argparse.Namespace, files: List[str], dirs: List[str], start_lock: Optional[StartLock],
                     choice: "opening.Choice", host) -> None:
    """LBD's own window at once ("Starting LBD Viewer…"), then the viewer started in a thread while
    the windows' loop runs on this (main) thread; the first page is shown in that window (plan 41,
    A2: the window came only after the viewer's modules were loaded, two seconds or more). The viewer
    waits for that window to be there: loaded at the same time, the two could lock each other for
    good (WindowHost.open_starting). A start
    that fails (the port is taken, the settings can't be read) is raised here once the window
    closed. If the windows can't be shown, the pages open the next way once the viewer answers."""
    from . import where

    host.open_starting()
    started: dict = {}

    def boot():
        host.ready.wait(WINDOW_FIRST)
        try:
            started["running"] = start(args, files, dirs, start_lock=start_lock, choice=choice, host=host)
        except BaseException as e:                           # noqa: BLE001 - raised on the main thread below
            started["error"] = e
            return
        started["running"].run()

    server = threading.Thread(target=boot, name="LBD Viewer server")
    server.start()

    def stopped() -> bool:
        running = started.get("running")
        return (running is not None and running.stopped) or not server.is_alive()

    try:
        host.run(should_stop=stopped, storage=where.local_dir() / "window")
    except Exception as e:                                   # noqa: BLE001 - the pages open another way
        host.ready.set()                                     # no window to wait for
        while server.is_alive() and not started:
            time.sleep(0.05)                                 # the viewer still starting
        running = started.get("running")
        if running is not None:
            choice = _without_window(f"LBD's own window couldn't be shown ({e})")
            running.state.opener = opening.Opener(choice)
            running.state.say_once(choice.note)
            running.state.opener.show([], running.url())
    else:
        if started.get("running") is not None:
            started["running"].stop()                        # the loop ended: `stop`, or every window closed
    try:
        while server.is_alive():
            server.join(0.5)
    except KeyboardInterrupt:
        if started.get("running") is not None:
            started["running"].stop()
        server.join()
    if "error" in started:
        raise started["error"]


def _run_with_windows(running: Running, host) -> None:
    """LBD's own windows: their loop on this (main) thread, the server in a thread, until the
    viewer stops (idle, Quit, `lbd-view --stop`). If the windows can't be shown after all, the
    pages open the next way and the server goes on."""
    server = threading.Thread(target=running.run, name="LBD Viewer server")
    server.start()
    try:
        host.run(should_stop=lambda: running.stopped or not server.is_alive(),
                 storage=running.state.config.local_path.parent / "window")
    except Exception as e:                                   # noqa: BLE001 - the pages open another way
        choice = _without_window(f"LBD's own window couldn't be shown ({e})")
        running.state.opener = opening.Opener(choice)
        running.state.say_once(choice.note)
        running.state.opener.show([], running.url())
    else:
        running.stop()                                       # the loop ended: Quit (macOS) or `stop`
    try:
        while server.is_alive():
            server.join(0.5)
    except KeyboardInterrupt:
        running.stop()
        server.join()


def start(args: argparse.Namespace, files: List[str], dirs: List[str],
          on_started: Optional[Callable[[Running], None]] = None, start_lock: Optional[StartLock] = None,
          choice: Optional["opening.Choice"] = None, host=None) -> Running:
    """Set up a viewer for `files` and `dirs` (not yet serving: call `.run()`).

    on_started runs once the server answers; by default it opens the browser tabs (or prints the
    URLs with --no-browser). The macOS app passes its own (see macapp.py).
    """
    from lbd import _durable

    from . import workers
    from .config import Config, ConfigError
    from .server import AppState, create_app, deliver_files as server_deliver

    cfg = Config()
    for d in dirs:
        try:
            cfg.add_root(d)
        except ConfigError as e:
            print(f"lbd-view: {e}", file=sys.stderr)

    port = args.port or (8765 if args.dev else _free_port())
    if args.port or args.dev:
        _check_port(port, chosen=bool(args.port))
    state = AppState(cfg, token="dev" if args.dev else None, port=port)
    choice = choice or opening.Choice("tab", None, None)
    state.opener = opening.Opener(choice, host)              # how pages open (plan 40): /api/show too
    if choice.note:
        state.say_once(choice.note)
    state.plugins.use_options(no_plugins=getattr(args, "no_plugins", False), dev_folders=getattr(args, "plugin_dev", []))
    state.plugins.tidy_in_background()           # what an add or a removal left behind (plugin_state.Plugins.tidy)
    state.undo_stopped_changes()                 # data files a stopped program left half changed (plan 39)
    for f in list(files):
        try:
            state.open_file(f)
        except FileNotFoundError:
            print(f"lbd-view: not found: {f}", file=sys.stderr)
            files.remove(f)
    app = create_app(state)
    workers.shared().start()                     # the drawing processes warm up while the page loads

    import uvicorn  # imported late: it is slow to import and not needed when reusing a server

    log_config = None if sys.stdout is None else uvicorn.config.LOGGING_CONFIG  # windowed (no console) builds
    server = _make_server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                         log_config=log_config, timeout_graceful_shutdown=GRACEFUL_STOP),
                          on_stop=state.pages.close)

    lock = None
    if not args.dev and not _leave_record_alone(args, port, state.token):
        lock = lock_path()
        # in one step: another `lbd-view` (a double-clicked file) reading it half written would find
        # no running viewer
        part = lock.with_name(f"{lock.name}.tmp-{os.getpid()}")
        part.write_text(json.dumps({"port": port, "token": state.token, "pid": os.getpid(),
                                    "settings": str(cfg.dir)}), encoding="utf-8")
        _durable.replace(part, lock)
    running = Running(state, server, port, lock)
    state.on_stop = running.stop                 # POST /api/stop (lbd-view --stop)
    if not args.dev:
        running.notice = _note_version(cfg)
        _start_update_check(state)

    def after_start():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        if not (args.dev or args.no_browser):
            state.pages.expect_page()            # the first page opens now: a file opened meanwhile waits for it
        if start_lock is not None:
            start_lock.release()                 # the record names a viewer that answers: others may come
        _write_address(port, state.token)
        if on_started:
            on_started(running)
        elif args.dev:
            print(f"LBD Viewer {VERSION_SHOWN} (dev) on http://127.0.0.1:{port}/  token: dev")
        elif args.no_browser:
            for u in [running.url(f) for f in files] or [running.url()]:
                print(u, flush=True)
        else:
            first, rest = files[:1], files[1:]
            if rest and state.config.settings()["open_files_in"] != "viewer":
                first, rest = files, []          # (the setting: each file in a page of its own)
            state.opener.show([running.url(f) for f in first], running.url())
            if rest:                             # into the page just opened; a page for each it doesn't take
                unplaced = server_deliver(state, rest, [])["unplaced"]
                if unplaced:
                    state.opener.show([running.url(f) for f in unplaced], running.url())

    def watchdog():
        watch = IdleWatch(0 if args.dev else args.idle_exit)
        while watch.idle > 0 and not server.should_exit:
            time.sleep(watch.TICK)
            if watch.should_stop(state.last_heartbeat, state.started):
                server.should_exit = True

    threading.Thread(target=after_start, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()
    return running


def _leave_record_alone(args: argparse.Namespace, port: int, token: str) -> bool:
    """A separate viewer (`--new`, `--plugin-dev`) started while another one runs leaves that viewer's
    "running viewer" record alone: files you double-click and `lbd-view` keep going to the viewer
    you had, and its record isn't deleted when this one ends. (A script's `lbd-view --new
    --no-browser` took the record over: double-clicked files opened in the browser, in a viewer that
    the script ended minutes later.) Said in this viewer's first lines. True when it is left alone."""
    if not (args.new or getattr(args, "plugin_dev", None)):
        return False
    other = _running_server()
    if other is None:
        return False
    print(f"lbd-view: another LBD Viewer is running (process {other.get('pid')}, port {other['port']}); files you "
          f"open still go to it. This {'development ' if getattr(args, 'plugin_dev', None) else 'separate '}viewer runs beside it at {viewer_url(port, token)} and isn't "
          f"recorded as the running viewer.", flush=True)
    return True


ADDRESS_FILE_ENV = "LBD_ADDRESS_FILE"


def _write_address(port: int, token: str) -> None:
    """When LBD_ADDRESS_FILE names a file (`lbd plugin dev` sets it), the viewer's address is
    written there once it answers ({"port", "token"}), whether or not it has the "running viewer"
    record (`--dev`, another viewer running). A file that can't be written is said, not fatal."""
    target = os.environ.get(ADDRESS_FILE_ENV)
    if not target:
        return
    try:
        part = Path(target).with_name(Path(target).name + ".part")
        part.write_text(json.dumps({"port": port, "token": token}), encoding="utf-8")
        os.replace(part, target)
    except OSError as e:
        print(f"lbd-view: couldn't write the viewer's address to {target} ({ADDRESS_FILE_ENV}): {e}", file=sys.stderr)


def _alive(pid: int) -> bool:
    import psutil

    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:                          # gone (or no longer ours to look at)
        return False


def stop_running(wait: float = 10.0) -> int:
    """`lbd-view --stop`: ask the running viewer to stop (POST /api/stop) and wait up to `wait`
    seconds for its process to end. 0 if it stopped or none was running; 1 if it couldn't be asked
    or is still running (an installer then stops it by force)."""
    info = _running_server()
    if info is None:
        print("lbd-view: no viewer is running", flush=True)
        return 0
    pid = info.get("pid")
    try:
        _api(info["port"], info["token"], "POST", "/api/stop", {}, timeout=5)
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode() or "{}").get("detail", e.reason)
        except ValueError:
            detail = e.reason
        if e.code == 404:
            detail = "it is a version without this way to stop (older than 2.0.0)"
        print(f"lbd-view: the running viewer (process {pid}) refused to stop: {detail}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"lbd-view: couldn't ask the running viewer (process {pid}) to stop: {e}", file=sys.stderr)
        return 1
    deadline = time.monotonic() + wait
    while _alive(pid):                            # server.json always has the process id
        if time.monotonic() > deadline:
            print(f"lbd-view: the viewer (process {pid}) is still running {wait:g} s after it was asked to stop",
                  file=sys.stderr)
            return 1
        time.sleep(0.1)
    print("lbd-view: the viewer stopped", flush=True)
    return 0


def _start_update_check(state: AppState) -> None:
    """A real start (not --dev): the check for a new version, in the background, once a day; and
    the reminder for the first page that asks (updates.py). LBD_NO_UPDATE_CHECK=1 skips it (tests
    that start a real viewer, so they never ask GitHub)."""
    from .config import ConfigError

    if os.environ.get("LBD_NO_UPDATE_CHECK") == "1":
        return
    try:
        if state.config.settings().get("check_updates") is not True:   # off, or not answered yet (18.8)
            return
    except ConfigError:
        return                                   # unreadable settings: the viewer's page says so
    state.updates.automatic = True
    try:
        state.updates.start()
    except ConfigError:
        pass                                     # unreadable settings: the viewer's page says so


def _note_version(cfg: Config) -> Optional[str]:
    """Record this version as the one using the settings; the message for the user if the one
    used before was newer (an older version installed over it), else None."""
    from . import updates
    from .config import ConfigError

    try:
        notice = updates.older_than_before(cfg.note_version(VERSION))
    except ConfigError as e:                     # unreadable settings: the viewer's page says so too
        print(f"lbd-view: couldn't record the version in the settings: {e}", file=sys.stderr)
        return None
    except OSError as e:
        print(f"lbd-view: couldn't record the version in the settings: {e}", file=sys.stderr)
        return None
    if notice:
        print(f"lbd-view: {notice}", file=sys.stderr)
    return notice


if __name__ == "__main__":
    sys.exit(main())
