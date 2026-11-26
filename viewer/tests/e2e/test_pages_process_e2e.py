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
    profile = tmp_path / "profile"
    second = None
    try:
        # a browser of its own (a second Chromium, with its own profile), killed below as a crash
        # or the Task Manager would: no goodbye, its connections just drop
        second = browser.browser_type.launch_persistent_context(str(profile), headless=True)
        page = second.new_page()
        page.goto(f"http://127.0.0.1:{port}/?token={token}")
        deadline = time.monotonic() + 30
        while not _pages(port, token):
            assert time.monotonic() < deadline, "the browser's page never joined"
            time.sleep(0.2)
        time.sleep(1.5)                                   # its long poll is waiting now
        assert len(_pages(port, token)) == 1
        mine = [p for p in psutil.process_iter(["cmdline"])
                if any(str(profile) in part for part in (p.info["cmdline"] or []))]
        assert mine, "the second browser's processes weren't found"
        for p in mine:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        killed = time.monotonic()
        while _pages(port, token):
            assert time.monotonic() - killed < 5, "the killed browser's page is still listed"
            time.sleep(0.2)
    finally:
        if second is not None:
            try:
                second.close()
            except Exception:                              # killed: its connection is gone
                pass
        viewer.kill()
        viewer.wait(timeout=10)
