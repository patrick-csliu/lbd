"""LBD's own window (plan 40): `lbd-view` shows its pages with the system's web engine.

The viewer runs as `lbd-view` starts it (its own process: the windows' loop needs the program's
main thread), through own_window_viewer.py, which "chooses" every file in the Save dialog
without opening one. Every system with the engine checks the windows as pages of the viewer
(over HTTP); on Windows, Playwright also drives the window itself over WebView2's debugging
port. The test windows open minimized.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import lbd
import numpy as np
import pytest
from playwright.sync_api import expect

from lbd_viewer import opening
from lbd_viewer.config import Config

from pageui import menu, open_settings, tab, toast

# skipped on a computer without the window's engine; never on GitHub's (CI is set there), where every
# system's own window must be tried (tests.yml installs WebKitGTK and PyGObject on Linux)
pytestmark = [pytest.mark.serial,
              pytest.mark.skipif(opening.window_problem() is not None and not os.environ.get("CI"),
                                 reason=f"no own window here: {opening.window_problem()}")]

HERE = Path(__file__).parent


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class OwnWindow:
    """`lbd-view --open-in window` with scratch settings and a data folder holding one file."""

    def __init__(self, tmp_path: Path, files: int = 0):
        """`files`: open so many files as the system does for a selection, one `lbd-view` each at once."""
        self.data = tmp_path / "data"
        self.data.mkdir()
        d = lbd.Dataset(title="Rabi")                 # a small file of its own (examples/data is made, not kept in git)
        d.add_axis("t", np.linspace(0, 1, 50), unit="s")
        d.add_value("p", np.sin(np.linspace(0, 6, 50)) ** 2, axes="t")
        d.save(self.data / "rabi.lbd")
        self.saved = tmp_path / "saved"
        self.saved.mkdir()
        self.dump = tmp_path / "dump-threads"
        cfg = Config(tmp_path / "cfg")
        cfg.set_first_start_done(True)              # no first start's questions
        cfg.set_check_updates(False)
        cfg.set_open_data_in("figure")
        cfg.add_root(str(self.data), "local")
        self.debug = _free_port() if sys.platform == "win32" else None
        self.env = {**os.environ, "LBD_RUNTIME_DIR": str(tmp_path / "rt"), "LBD_CONFIG_DIR": str(tmp_path / "cfg"),
                    "LBD_NO_UPDATE_CHECK": "1", "LBD_TEST_SAVE_DIR": str(self.saved), "PYTHONIOENCODING": "utf-8",
                    "LBD_TEST_DUMP": str(tmp_path / "dump-threads")}
        if self.debug:
            self.env["LBD_WINDOW_DEBUG_PORT"] = str(self.debug)
        self.log = open(tmp_path / "viewer.log", "w", encoding="utf-8")   # noqa: SIM115 - closed in stop()
        options = ["--open-in", "window", "--idle-exit", "0"]
        chosen = []
        for i in range(files):
            chosen.append(str(self.data / f"file {i}.lbd"))
            d.save(chosen[-1])
        self.process, *self.others = [subprocess.Popen(self.command(*options, *more), env=self.env, stdout=self.log,
                                                       stderr=subprocess.STDOUT, cwd=HERE)
                                      for more in ([[f] for f in chosen] or [["--new"]])]
        record = tmp_path / "rt" / "server.json"
        deadline = time.monotonic() + 60
        while not record.exists():
            assert files or self.process.poll() is None, f"the viewer ended: {(tmp_path / 'viewer.log').read_text(encoding='utf-8')}"
            assert time.monotonic() < deadline, "the viewer didn't start"
            time.sleep(0.2)
        info = json.loads(record.read_text(encoding="utf-8"))
        self.port, self.token = info["port"], info["token"]

    def command(self, *args) -> list:
        return [sys.executable, str(HERE / "own_window_viewer.py"), *args]

    def api(self, method: str, path: str, body=None):
        r = httpx.request(method, f"http://127.0.0.1:{self.port}{path}", headers={"X-LBD-Token": self.token}, json=body, timeout=15)
        r.raise_for_status()
        return r.json()

    def wait_for_pages(self, n: int):
        deadline = time.monotonic() + 45
        while len(self.api("GET", "/api/pages")["pages"]) != n:
            assert time.monotonic() < deadline, f"expected {n} pages, have {self.api('GET', '/api/pages')['pages']}"
            time.sleep(0.25)

    def again(self, *args) -> subprocess.CompletedProcess:
        """`lbd-view` once more, as the Start menu or a double-clicked file runs it."""
        return subprocess.run(self.command(*args), env=self.env, capture_output=True, text=True, timeout=60, cwd=HERE)

    def log_text(self) -> str:
        self.log.flush()
        return (self.data.parent / "viewer.log").read_text(encoding="utf-8", errors="replace")

    def wait_stopped(self, seconds: float):
        """Wait for the viewer to end; else fail with its log and where each of its threads is."""
        try:
            self.process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            self.dump.touch()                  # own_window_viewer.py writes where each thread is
            time.sleep(2)
            pytest.fail(f"the viewer didn't stop in {seconds:g} s; its log:\n{_ends(self.log_text())}")

    def stop(self):
        if self.process.poll() is None:
            self.again("--stop")
            try:
                self.process.wait(timeout=40)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.log.close()


def _ends(text: str, keep: int = 6000) -> str:
    """The start and the end of a long log."""
    return text if len(text) <= 2 * keep else f"{text[:keep]}\n[…]\n{text[-keep:]}"


def _attach(browser, port: int):
    """Playwright on the window's WebView2, over its debugging port (which opens a moment after the page)."""
    from playwright.sync_api import Error

    deadline = time.monotonic() + 30
    while True:
        try:
            return browser.browser_type.connect_over_cdp(f"http://127.0.0.1:{port}")
        except Error:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


@pytest.fixture()
def own_window(tmp_path):
    w = OwnWindow(tmp_path)
    try:
        yield w
    finally:
        w.stop()
        print(f"---- the viewer's log ----\n{_ends((tmp_path / 'viewer.log').read_text(encoding='utf-8', errors='replace'))}")
        # (pytest shows it with a failed test only)


def test_the_viewer_opens_in_its_window_and_comes_forward_when_started_again(own_window):
    own_window.wait_for_pages(1)                                 # the window's page joined the viewer
    assert own_window.api("GET", "/api/state")["opened_in"] == "window"
    assert own_window.again().returncode == 0                    # the Start menu: no second LBD, no new page
    time.sleep(2)
    own_window.wait_for_pages(1)
    url = f"http://127.0.0.1:{own_window.port}/?token={own_window.token}"
    assert own_window.api("POST", "/api/show", {"urls": [url]}) == {"shown": True, "way": "window"}
    own_window.wait_for_pages(2)                                 # "a new page" is a second window
    own_window.again("--stop")
    own_window.wait_stopped(40)                                  # the windows closed, LBD stopped
    assert own_window.process.returncode == 0


def test_files_opened_together_share_the_first_window(tmp_path):
    """Two or more files chosen and opened: the system starts LBD once for each. The ones after the
    first hand theirs over while its window is still on its way: they wait for it (each got a window
    of its own)."""
    began = time.monotonic()
    w = OwnWindow(tmp_path, files=3)
    seen = {}                                        # what was there, and when (printed: for a failure)
    try:
        starts = [w.process, *w.others]
        while time.monotonic() < began + 60:         # all but the one that became the viewer end by themselves
            pages = [(p["number"], sorted(Path(f if isinstance(f, str) else f["path"]).name for f in p["files"])) for p in w.api("GET", "/api/pages")["pages"]]
            running = [i for i, p in enumerate(starts) if p.poll() is None]
            seen.setdefault(f"pages {pages}, lbd-view still running for files {running}", round(time.monotonic() - began, 1))
            if len(running) == 1 and pages:
                break
            time.sleep(0.1)
        w.process = starts[running[0]]
        w.wait_for_pages(1)
        time.sleep(3)                                # ... and no second one comes later
        (page,) = w.api("GET", "/api/pages")["pages"]
        assert {Path(f if isinstance(f, str) else f["path"]).name for f in page["files"]} == {"file 0.lbd", "file 1.lbd", "file 2.lbd"}
    finally:
        w.stop()
        print("---- seconds after the start ----", *(f"{t:5} {what}" for what, t in seen.items()), sep="\n")
        print(f"---- the viewer's log ----\n{_ends((tmp_path / 'viewer.log').read_text(encoding='utf-8', errors='replace'))}")


@pytest.mark.skipif(sys.platform != "win32", reason="Playwright drives WebView2 (Windows) over its debugging port")
def test_new_pages_moves_settings_and_saving_in_the_window(own_window, browser):
    own_window.wait_for_pages(1)
    connection = {"cdp": _attach(browser, own_window.debug)}
    try:
        def windows(again=False):
            """The windows' pages; `again`: connect anew, to see a window opened since."""
            if again:
                connection["cdp"] = _attach(browser, own_window.debug)
            return [p for c in connection["cdp"].contexts for p in c.pages if p.url.startswith("http://127.0.0.1")]

        page = windows()[0]
        page.evaluate("window.__first = true")                  # to tell the first window from a new one
        # a double-clicked file (lbd-view hands it over): it opens in the window, in Figure
        own_window.api("POST", "/api/deliver", {"files": [str(own_window.data / "rabi.lbd")], "dirs": []})
        expect(tab(page, "rabi.lbd")).to_be_visible(timeout=30000)

        # Move to a new page: the viewer opens a window, which takes the tab (claim, complete)
        tab(page, "rabi.lbd").click(button="right")
        menu(page, "Move to a new page").click()
        own_window.wait_for_pages(2)
        second = next(p for p in windows(again=True) if not p.evaluate("!!window.__first"))
        expect(tab(second, "rabi.lbd")).to_be_visible(timeout=30000)
        expect(tab(page, "rabi.lbd")).to_have_count(0)

        # Settings: the way this page opened, and the choice of this computer
        dialog = open_settings(page, "General")
        group = dialog.get_by_role("group", name="Open LBD Viewer in")
        expect(group.get_by_role("radio", name=re.compile("^LBD's own window"))).to_be_checked()
        expect(group.locator(".badge", has_text="this page")).to_be_visible()
        group.get_by_role("radio", name=re.compile("^A browser tab")).click()   # checked once the viewer answers
        expect(group.get_by_role("radio", name=re.compile("^A browser tab"))).to_be_checked()
        expect(toast(page, "opens in a browser tab from its next start")).to_be_visible()
        assert own_window.api("GET", "/api/open-in")["open_in"] == "tab"

        # a download goes through the Save dialog: the window has no download folder
        dialog.get_by_role("button", name="Save to a file…").click()
        expect(toast(page, "Saved ")).to_be_visible()
        saved = list(own_window.saved.iterdir())
        assert len(saved) == 1 and saved[0].name.endswith(".lbd-settings.json") and saved[0].stat().st_size > 0
    finally:
        connection["cdp"].close()
