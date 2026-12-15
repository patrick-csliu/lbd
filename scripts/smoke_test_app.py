"""Start a built LBD Viewer and check that it works, the way a user would first use it.

    uv run python scripts/smoke_test_app.py --exe <app>/lbd-view[.exe] [--release]

Starts the viewer on a free port with an empty settings folder and the example files
(examples/make_examples.py; --data for another folder), then checks:
  - the session answers and reports the expected version and the built-in style "default";
  - the example folder lists, rabi.lbd renders, and PDF and PNG export work;
  - a plugin is added from a bundle (.lbdplugin) with a package it includes, turned on, and its
    command runs in the plugin's own process, importing that package and parts of Python's
    standard library LBD itself doesn't use (plan 30f);
with --release (an app that will be shipped), also:
  - the documentation (Help) is the real site, not the "not built" page;
  - the language modules are complete: LICENSE everywhere, and each language that has a build
    step contains its built file (the [[install]] "if_exists" pattern, e.g. lbd-*.whl, LBD.mltbx).
At the end the viewer is stopped as the installers stop it (`lbd-view --stop`), and about 3 s
later no process it started (its drawing workers, a plugin's process) may be left.
Prints one line per check and exits 1 if any fails.
"""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, List

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from check_versions import release_version  # noqa: E402

sys.path.append(str(REPO / "examples"))
from make_examples import DEFAULT_OUT, ensure_examples  # noqa: E402

sys.path.append(str(REPO / "viewer" / "tests"))
from plugin_wheels import bundle, package_wheel, write_wheel  # noqa: E402  (the standard library only)

SMOKE_MANIFEST = """lbd_plugin_api = 1
id = "lbd-smoke"
name = "Smoke"
requires_lbd = ">=3.1"

[declares]
network = { uses = false }
files = { reads = "given" }
extra = { writes = false }

[[contributions.commands]]
name = "check"
title = "Check"
function = "lbd_smoke:check"
"""
SMOKE_CODE = """import csv, decimal, sqlite3, statistics

import lbd_test_dep


def check(ctx):
    return {"package": lbd_test_dep.VALUE, "csv": csv.QUOTE_ALL, "decimal": str(decimal.Decimal("1.5") * 2),
            "sqlite": bool(sqlite3.sqlite_version), "mean": statistics.mean([1, 2, 3])}
"""


def smoke_bundle(folder: Path) -> Path:
    """A plugin bundle: the plugin lbd-smoke and the wheel of the package it needs."""
    wheels = folder / "wheels"
    plugin = write_wheel(wheels, "lbd-smoke", "0.1.0", {"lbd_smoke/__init__.py": SMOKE_CODE.encode(),
                                                        "lbd_smoke/lbd-plugin.toml": SMOKE_MANIFEST.encode()},
                         requires=["lbd-test-dep"], entry_points={"lbd-smoke": "lbd_smoke:lbd-plugin.toml"})
    return bundle(folder / "lbd-smoke.lbdplugin", [plugin, package_wheel(wheels, "lbd-test-dep", "1.0", value="7")])


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class App:
    """A running viewer and a small client for its HTTP API."""

    def __init__(self, command: List[str], data: Path, config: Path):
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.token = ""
        self.output: List[str] = []     # everything the viewer prints, read continuously
        # Its own settings and "running viewer" record: never those of an installed viewer.
        # LBD_NO_UPDATE_CHECK: a test never asks GitHub for a new version.
        # UV_OFFLINE, UV_NO_INDEX: a plugin's packages come from its bundle, never the internet.
        env = {**os.environ, "LBD_CONFIG_DIR": str(config), "LBD_RUNTIME_DIR": str(config / "runtime"),
               "LBD_NO_UPDATE_CHECK": "1", "UV_OFFLINE": "1", "UV_NO_INDEX": "1"}
        self.config = config
        self.command, self.env = command, env
        self.process = subprocess.Popen(
            [*command, "--new", "--no-browser", "--port", str(self.port), "--idle-exit", "120", str(data)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        threading.Thread(target=self._read_output, daemon=True).start()

    def _read_output(self) -> None:
        for line in self.process.stdout:
            self.output.append(line.rstrip())

    def wait(self, seconds: float = 90) -> None:
        """Wait for the URL that --no-browser prints once the viewer serves; take its token."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for line in self.output:
                m = re.search(r"[?&]token=([\w-]+)", line)
                if m:
                    self.token = m.group(1)
                    return
            if self.process.poll() is not None:
                time.sleep(0.5)            # let the reader collect the last lines
                raise RuntimeError(f"the viewer exited with code {self.process.returncode}:\n"
                                   + "\n".join(self.output[-30:]))
            time.sleep(0.2)
        raise RuntimeError(f"the viewer printed no URL within {seconds:.0f} s:\n" + "\n".join(self.output[-30:]))

    def request(self, method: str, path: str, body=None) -> bytes:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={
            "X-LBD-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()

    def get(self, path: str) -> bytes:
        return self.request("GET", path)

    def stop_as_installers_do(self) -> str:
        """`lbd-view --stop`, then: the viewer ended, and ~3 s later none of the processes it had
        started is left (they end with it). What it found; raises if something is left."""
        started = descendants(self.process.pid)
        done = subprocess.run([*self.command, "--stop"], env=self.env, capture_output=True, text=True,
                              errors="replace", timeout=60)
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"the viewer still runs 30 s after `--stop` ({done.stdout.strip()} "
                               f"{done.stderr.strip()})") from None
        assert done.returncode == 0, f"--stop ended with {done.returncode}: {done.stdout} {done.stderr}"
        time.sleep(3)
        left = sorted(set(started) & set(processes()))
        assert not left, f"processes it started are still running 3 s after it stopped: {left}"
        return f"stopped; none of its {len(started)} processes left"

    def stop(self) -> None:
        """Whatever happened before: the viewer ended (by force if it still runs)."""
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()


def own_window(command: List[str], data: Path, config: Path) -> str:
    """The app in LBD's own window (plan 40; Windows: WebView2): the window's page joins the
    viewer, which says it opened in a window, and `--stop` closes it. The window opens minimized
    (LBD_WINDOW_DEBUG_PORT, as in the tests)."""
    env = {**os.environ, "LBD_CONFIG_DIR": str(config), "LBD_RUNTIME_DIR": str(config / "runtime"),
           "LBD_NO_UPDATE_CHECK": "1", "LBD_WINDOW_DEBUG_PORT": str(free_port())}
    process = subprocess.Popen([*command, "--new", "--open-in", "window", "--idle-exit", "120", str(data)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        record = config / "runtime" / "server.json"
        deadline = time.monotonic() + 90
        while not record.exists():
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("the viewer didn't start in its own window")
            time.sleep(0.3)
        info = json.loads(record.read_text(encoding="utf-8"))

        def ask(path: str):
            req = urllib.request.Request(f"http://127.0.0.1:{info['port']}{path}", headers={"X-LBD-Token": info["token"]})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())

        while not ask("/api/pages")["pages"]:
            if time.monotonic() > deadline:
                raise RuntimeError("no page joined: the window didn't load the viewer")
            time.sleep(0.3)
        way = ask("/api/state")["opened_in"]
        assert way == "window", f"the viewer says it opened in {way!r}"
        subprocess.run([*command, "--stop"], env=env, capture_output=True, timeout=60)
        process.wait(timeout=30)
        return "the window loaded the viewer; stopped"
    finally:
        if process.poll() is None:
            process.kill()


def processes() -> dict:
    """{process id: parent's id} of every process on this computer (without psutil: the smoke
    test runs outside LBD's Python)."""
    if sys.platform == "win32":
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId)\" }"],
                             capture_output=True, text=True, timeout=60).stdout
    else:
        out = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid="], capture_output=True, text=True, timeout=60).stdout
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = int(parts[1])
    return table


def descendants(pid: int) -> list:
    """The processes `pid` started, and theirs."""
    table, found, todo = processes(), [], [pid]
    while todo:
        parent = todo.pop()
        children = [p for p, pp in table.items() if pp == parent and p != parent and p not in found]
        found += children
        todo += children
    return found


def checks(app: App, data: Path, version: str, release: bool) -> List[Callable[[], str]]:
    """The checks, each returning a short description of what it found (or raising)."""
    rabi = str(data / "rabi.lbd")

    def state():
        s = json.loads(app.get("/api/state"))
        assert s["version"] == version, f"version {s['version']}, expected {version}"
        assert "default" in s["styles"], f"styles {s['styles']}"
        return f"version {s['version']}, styles {s['styles']}"

    def listing():
        names = [f["name"] for f in json.loads(app.get(f"/api/list?path={urllib.parse.quote(str(data))}"))["files"]]
        assert "rabi.lbd" in names, f"files {names}"
        return f"{len(names)} files"

    def render():
        svg = json.loads(app.request("POST", "/api/render", {"path": rabi}))["svg"]
        assert svg.lstrip().startswith(("<?xml", "<svg")), svg[:80]
        return f"SVG, {len(svg) // 1024} KB"

    def view_names():
        """A wrong name in a view is answered with the right one, read from a data file of the lbd package."""
        try:
            app.request("PUT", "/api/file/plot", {"path": rabi, "spec": {"kind": "curve", "y_label": "x"}})
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace")
            assert "axes.ylabel" in said, f"the app lacks a file of the lbd package: {said[:300]}"
            return "y_label: did you mean axes.ylabel"
        raise AssertionError("a view with an unknown setting was saved")

    def export(fmt: str, magic: bytes):
        def check():
            out = app.request("POST", "/api/export", {"path": rabi, "format": fmt})
            assert out.startswith(magic), f"starts with {out[:8]!r}"
            return f"{len(out) // 1024} KB"
        check.__name__ = f"export {fmt.upper()}"
        return check

    def docs():
        page = app.get("/docs/index.html").decode("utf-8", "replace")
        assert "Documentation not built" not in page, "the app has no documentation (Help)"
        assert "Examples" in page, "the docs home page has no Examples section"
        return "the documentation site"

    def sdk():
        info = json.loads(app.get("/api/sdk"))
        assert info["bundled"], "the language modules are not bundled with the app"
        root = Path(info["sdk_dir"])
        problems = [] if (root / "LICENSE").is_file() else [f"{root}: no LICENSE"]
        for lang in info["languages"]:
            folder = Path(lang["folder"])
            manifest = tomllib.loads((folder / "language.toml").read_text(encoding="utf-8"))
            problems += [f"{lang['id']}: no {n}" for n in ("LICENSE", "README.md") if not (folder / n).is_file()]
            if manifest.get("sdk", {}).get("build"):
                built = [i["if_exists"] for i in manifest.get("install", []) if i.get("if_exists")]
                if not any(any(folder.glob(pattern)) for pattern in built):
                    problems.append(f"{lang['id']}: the built file ({', '.join(built)}) is missing")
        assert not problems, "; ".join(problems)
        return ", ".join(lang["id"] for lang in info["languages"])

    def plugin():
        file = smoke_bundle(app.config / "bundle")
        preview = json.loads(app.request("POST", "/api/plugins/preview", {"path": str(file)}))
        [shown] = preview["plugins"]
        assert shown["usable"], shown["error"]
        assert [(p["name"], p["source"]) for p in shown["packages"]] == [("lbd-test-dep", "included")], shown["packages"]
        added = json.loads(app.request("POST", "/api/plugins/add", {"path": str(file), "sha256": preview["sha256"],
                                                                     "packages": {"lbd-smoke": ["lbd-test-dep==1.0"]}}))
        assert added["added"] == ["lbd-smoke"], added
        folder = app.config / "plugins" / "lbd-smoke" / "0.1.0"
        assert (folder / "lbd_test_dep" / "__init__.py").is_file(), f"no lbd_test_dep in {folder}"
        app.request("POST", "/api/plugins/lbd-smoke/on")
        value = json.loads(app.request("POST", "/api/plugins/lbd-smoke/call", {"kind": "commands", "name": "check"}))
        expected = {"package": 7, "csv": 1, "decimal": "3.0", "sqlite": True, "mean": 2}
        app.request("POST", "/api/plugins/lbd-smoke/off")             # its process ends
        assert value["result"]["value"] == expected, value
        return "added from a bundle; its command ran in its own process"

    found = [state, listing, render, view_names, export("pdf", b"%PDF"), export("png", b"\x89PNG"), plugin]
    return found + ([docs, sdk] if release else [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--exe", required=True, help="the viewer's program, e.g. <app>/lbd-view.exe")
    ap.add_argument("--release", action="store_true", help="also check the docs and the language modules")
    ap.add_argument("--data", type=Path,
                    help="the folder to open (default: examples/data, or the example files made in a temporary folder)")
    args = ap.parse_args(argv)
    command = [args.exe] if Path(args.exe).exists() else args.exe.split()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        data = args.data if args.data is not None else example_files(Path(scratch))
        return run(command, data.resolve(), args.release)


def example_files(scratch: Path) -> Path:
    """examples/data when it has been made (release.yml makes it first: the smoke test itself runs
    without lbd), otherwise the example files written into `scratch`."""
    if DEFAULT_OUT.is_dir():
        return DEFAULT_OUT
    return ensure_examples(scratch / "examples")


def run(command: List[str], data: Path, release: bool) -> int:
    version = release_version()
    failed = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as config:   # a log the app still held
        app = App(command, data, Path(config))
        try:
            app.wait()
            for check in checks(app, data, version, release) + [app.stop_as_installers_do]:
                name = "stop" if check == app.stop_as_installers_do else check.__name__.replace("_", " ")
                try:
                    print(f"  ok    {name:12s} {check()}")
                except Exception as e:  # report every check, then fail
                    failed += 1
                    print(f"  FAIL  {name:12s} {type(e).__name__}: {e}")
        except RuntimeError as e:
            print(f"  FAIL  start        {e}")
            failed += 1
        finally:
            app.stop()
    if release and sys.platform == "win32":
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as config:
            try:
                print(f"  ok    {'own window':12s} {own_window(command, data, Path(config))}")
            except Exception as e:  # noqa: BLE001 - reported, then failed
                failed += 1
                print(f"  FAIL  {'own window':12s} {type(e).__name__}: {e}")
    print("SMOKE TEST PASSED" if not failed else f"SMOKE TEST FAILED ({failed} check(s))")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
