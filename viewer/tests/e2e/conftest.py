"""End-to-end tests: a real viewer server and real browser pages (Playwright, headless Chromium).

These test what the rule tests can't: the web UI's side of the page rules, with several pages
open at once. Setup (once):

    uv sync --all-packages
    uv run playwright install chromium

Without Chromium (or without the built web UI) every test here is skipped with the reason.
The viewer runs in this process with short page timeouts, so a test waits seconds, not minutes.
"""

import re
import shutil
import socket
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed: uv sync --all-packages")

import uvicorn  # noqa: E402

from lbd_viewer import server  # noqa: E402
from lbd_viewer.pages import Pages  # noqa: E402
from lbd_viewer.server import AppState, create_app  # noqa: E402

TOKEN = "e2e"
TIMEOUT_MS = 10_000   # the longest any single step may take before the test fails


@pytest.fixture(scope="session")
def playwright():
    """The one Playwright of the test run (a second one can't run in the same thread): Chromium's
    `browser` and test_webkit_e2e.py's WebKit come from it."""
    if not (server.STATIC_DIR / "index.html").is_file():
        pytest.skip("the web UI is not built: npm run build in viewer/web")
    with sync_api.sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(playwright):
    try:
        b = playwright.chromium.launch()
    except sync_api.Error as e:
        pytest.skip(f"Chromium for Playwright is missing (uv run playwright install chromium): {e}")
    yield b
    b.close()


def _listening_socket() -> socket.socket:
    """A socket already bound to a free port: tests running side by side (pytest -n) can't pick the
    same port between choosing it and the server taking it."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    return s


def _test_limit() -> float:
    """Seconds one browser test may take (LBD_E2E_TEST_LIMIT, default 300; 0: no limit)."""
    import os

    try:
        return max(0.0, float(os.environ.get("LBD_E2E_TEST_LIMIT", "300")))
    except ValueError:
        return 300.0


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """A watchdog per test: a test still running after the limit (a page waiting for ever, F-109)
    prints where every thread is and ends its process, so the run goes on (pytest-xdist reports
    the test as crashed and starts a new worker) instead of hanging. faulthandler is in the
    standard library."""
    import faulthandler
    import sys

    limit = _test_limit()
    if limit and item.get_closest_marker("slow"):
        limit *= 3                      # a seeded random run is 20 steps, each one a short test
    if limit:
        # the real stderr: pytest's capture stream has no file descriptor for faulthandler
        faulthandler.dump_traceback_later(limit, exit=True, file=sys.__stderr__)
    try:
        yield
    finally:
        if limit:
            faulthandler.cancel_dump_traceback_later()


def pytest_collection_modifyitems(config, items):
    """The seeded random runs (marked `slow`, a few minutes) run when asked for: by a marker
    expression (`-m slow`, as `test_all.py --perf` does) or by naming only them (their file). In a
    run of the whole folder without one they are deselected, and pytest's summary counts them
    ("N deselected").
    LBD_SHARD=i/N: only this shard's test files (shards.py), for CI jobs side by side."""
    import os

    import shards

    if not config.option.markexpr:
        slow = [item for item in items if item.get_closest_marker("slow")]
        if slow and len(slow) < len(items):
            config.hook.pytest_deselected(items=slow)
            items[:] = [item for item in items if item not in slow]
    shard = shards.parse(os.environ.get("LBD_SHARD"))
    if not shard:
        return
    i, n = shard
    files = sorted({Path(item.fspath).name for item in items})
    mine = set(shards.assign(files, n)[i - 1])
    keep = [item for item in items if Path(item.fspath).name in mine]
    config.hook.pytest_deselected(items=[item for item in items if item not in keep])
    items[:] = keep


class Viewer:
    """A viewer server on a free port, plus a data folder with three files: a.lbd, b.lbd, c.lbd."""

    def __init__(self, cfg, data_dir: Path):
        self.data = data_dir
        for name in ("a", "b", "c"):
            shutil.copy(data_dir / "curve.lbd", data_dir / f"{name}.lbd")
        self.socket = _listening_socket()
        self.port = self.socket.getsockname()[1]
        pages = Pages(ack_timeout=1, transfer_timeout=2, new_tab_timeout=3, offline_grace=2)
        self.state = AppState(cfg, token=TOKEN, port=self.port, pages=pages)
        cfg.add_root(str(data_dir))
        # These tests are about files opened as figures (tabs that own their file, moving between
        # pages); Explore has tests of its own (test_explore_e2e.py), which choose it.
        cfg.set_open_data_in("figure")
        # Most tests find files in the folder tree: the Files sidebar offers it ("folders"), and
        # every page starts on it (`context`). The sidebar's other lists have tests of their own
        # (test_files_sidebar_e2e.py), which choose them.
        cfg.set_library({"sidebar_scopes": ["library", "folders", "starred", "recent"]})
        config = uvicorn.Config(create_app(self.state), host="127.0.0.1", port=self.port,
                                log_level="warning", timeout_graceful_shutdown=1)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            if time.monotonic() > deadline or not self.thread.is_alive():
                raise RuntimeError("the viewer server didn't start")
            time.sleep(0.02)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?token={TOKEN}"

    def path(self, name: str) -> str:
        return str((self.data / name).resolve())

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)
        self.socket.close()
        self.state.close()                          # the Library's indexing thread, the databases


@pytest.fixture
def viewer(cfg, data_dir, monkeypatch):
    # "Move to the Recycle Bin" deletes the file at once: tests never fill the real trash.
    monkeypatch.setattr(server.files.send2trash, "send2trash", lambda p: Path(p).unlink())

    def no_dialog(*a):                                 # tests never open a real window; a test may set its own
        raise server.HTTPException(501, "no save dialog in the tests")

    monkeypatch.setattr(server, "native_save_dialog", no_dialog)
    # most tests look at several panels, as a new file opened before 16.45; the default (1) and
    # the setting are tested in test_panels_e2e.py
    cfg.set_explore({"new_panels": 4})
    # past the first start's questions (18.8), never online; test_first_start_e2e.py asks them
    cfg.set_first_start_done(True)
    cfg.set_check_updates(False)
    v = Viewer(cfg, data_dir)
    yield v
    v.stop()


DEMO_PLUGIN = Path(__file__).resolve().parents[3] / "tests" / "plugins" / "lbd-demo"


@pytest.fixture
def demo_viewer(viewer):
    """The viewer as with `lbd-view --plugin-dev tests/plugins/lbd-demo` (plan 30d): LBD's test
    plugin loaded for development, so on for this run, with one item in every place a plugin can
    use. Ask for it before `new_page` (the pages read the plugins when they come). Without it no
    plugin is loaded, and every page looks as without plugins."""
    viewer.state.plugins.use_options(dev_folders=[DEMO_PLUGIN])
    return viewer


@pytest.fixture
def context(browser, viewer):
    """One browser window: its pages share pop-ups (a "new browser tab" opens in it).
    Closed before the viewer stops (it uses `viewer`), so no page is still waiting on it."""
    c = browser.new_context(viewport={"width": 1280, "height": 800})
    # each browser tab starts with the Files sidebar on the folder tree (see Viewer)
    c.add_init_script("try { if (!sessionStorage.getItem('lbd-sidebar-scope')) sessionStorage.setItem('lbd-sidebar-scope', 'folders') } catch (e) {}")
    # Explore's control sections (Data, Display, Processing) all open, as the tests reach into each
    c.add_init_script("try { if (!localStorage.getItem('lbd-explore-sections')) localStorage.setItem('lbd-explore-sections', '{\"data\":true,\"display\":true,\"processing\":true}'); if (!localStorage.getItem('lbd-explore-inspector-open')) localStorage.setItem('lbd-explore-inspector-open', 'yes') } catch (e) {}")
    c.set_default_timeout(TIMEOUT_MS)
    sync_api.expect.set_options(timeout=TIMEOUT_MS)
    yield c
    c.close()


@pytest.fixture
def new_page(context, viewer):
    """Open the viewer in a new browser tab; returns the Playwright page once it has its number,
    showing the Figure workspace (or `workspace`)."""

    def open_page(workspace: str = "Figure"):
        page = context.new_page()
        page.goto(viewer.url)
        sync_api.expect(page).to_have_title(re.compile(r"Page \d+$"))
        page.get_by_role("tab", name=workspace, exact=True).click()
        return page

    return open_page
