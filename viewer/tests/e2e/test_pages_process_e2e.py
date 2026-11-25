"""The viewer as `lbd-view` starts it (its own process) and a browser that is killed (F-2008).

The other browser tests run the viewer in the test's process and close tabs from Playwright. A
browser that crashed or was killed says nothing: its connections just drop. The viewer must
notice that at once, so the other pages stop offering the gone one ("Move to Page N", a
double-clicked file sent there), not 40–65 s later.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil
import pytest

pytestmark = pytest.mark.serial


def _start_viewer(tmp_path: Path):
    env = {**os.environ, "LBD_RUNTIME_DIR": str(tmp_path / "rt"), "LBD_CONFIG_DIR": str(tmp_path / "cfg"),
           "LBD_NO_UPDATE_CHECK": "1"}
    viewer = subprocess.Popen([sys.executable, "-m", "lbd_viewer", "--no-browser", "--new", "--idle-exit", "0"],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    for _ in range(300):
        line = viewer.stdout.readline()
        if line.startswith("http://"):
            break
    record = json.loads((tmp_path / "rt" / "server.json").read_text(encoding="utf-8"))
    return viewer, record["port"], record["token"]


def _pages(port: int, token: str) -> list:
    r = httpx.get(f"http://127.0.0.1:{port}/api/pages", headers={"X-LBD-Token": token}, timeout=5)
    return r.json()["pages"]


def test_a_killed_browser_leaves_the_pages_within_seconds(tmp_path, browser):
    viewer, port, token = _start_viewer(tmp_path)
    chrome = None
    try:
        url = f"http://127.0.0.1:{port}/?token={token}"
        # a browser of its own (a second Chromium), killed below as a crash or the Task Manager would
        chrome = subprocess.Popen([browser.browser_type.executable_path, "--headless=new", "--no-first-run",
                                   "--no-default-browser-check", f"--user-data-dir={tmp_path / 'profile'}",
                                   "--remote-debugging-port=0", url],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 30
        while not _pages(port, token):
            assert time.monotonic() < deadline, "the browser's page never joined"
            time.sleep(0.2)
        time.sleep(1.5)                                   # its long poll is waiting now
        assert len(_pages(port, token)) == 1
        for p in psutil.Process(chrome.pid).children(recursive=True) + [psutil.Process(chrome.pid)]:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        killed = time.monotonic()
        while _pages(port, token):
            assert time.monotonic() - killed < 5, "the killed browser's page is still listed"
            time.sleep(0.2)
    finally:
        if chrome is not None and chrome.poll() is None:
            chrome.kill()
        viewer.kill()
        viewer.wait(timeout=10)
