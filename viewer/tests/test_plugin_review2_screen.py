"""Review 2 of the plugin screen, calls, jobs and automations (planning 30e-review2-screen.md):
each finding's test, the reviewer's probe scripts made into tests.

- #1, #9: the file watcher judges a change by the file's identity on its disk too (a share of
  this computer, \\\\?\\UNC\\…, an earlier hard link), a named stream as its file, and Windows' own
  `_winapi.CreateFile` / `CreateJunction`;
- #5, #6: name lookups by `gethostbyname*`/`gethostbyaddr`, asyncio's proactor and `os.system` are
  seen; this computer (loopback) is never said as internet use;
- #10: what a call is given is read-only in both of the plugin's processes, for the call only;
- #8, #11, #12, #2, #3, #7: below, with their own words.
"""

import json
import os
import re
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from lbd_viewer import plugin_host as ph

from plugin_helpers import commands, found, make_plugin

WINDOWS = os.name == "nt"


def run_watch(script: str, **values) -> dict:
    """`script` run in a new Python process (an audit hook can't be removed) with `values` as
    globals; it prints one JSON object, returned."""
    head = "import json, os, sys\nfrom lbd_viewer.plugin_worker import Watch, WriteRefused\n"
    head += "".join(f"{k} = {v!r}\n" for k, v in values.items())
    head += textwrap.dedent("""
        def tried(f):
            try:
                f()
                return "allowed"
            except WriteRefused:
                return "refused"
            except Exception as e:
                return f"{type(e).__name__}: {e}"
    """)
    out = subprocess.run([sys.executable, "-c", head + textwrap.dedent(script)], capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def admin_share(path: Path) -> str:
    """`path` spelled through this computer's administrative share (\\\\localhost\\C$\\…)."""
    drive, rest = os.path.splitdrive(str(path))
    return "\\\\localhost\\" + drive[0] + "$" + rest


def needs_admin_share(path: Path) -> None:
    if not WINDOWS:
        pytest.skip("a Windows share of this computer")
    if not os.path.exists(admin_share(path)):
        pytest.skip("this computer's administrative share (\\\\localhost\\C$) isn't available")


# ---- #1, #9: the file watcher by identity ---------------------------------------------------------


def test_a_data_folder_spelled_through_this_computer_s_share_is_refused(tmp_path):
    """watch_probe2.py: a file, a new file, a new folder and renaming a data subfolder through
    \\\\localhost\\C$ (and \\\\?\\UNC\\…) were allowed: the watcher compared paths only."""
    root = tmp_path / "root"
    (root / "run1").mkdir(parents=True)
    (root / "run1" / "notes.txt").write_text("NOTES")
    needs_admin_share(root)
    unc = admin_share(root)
    seen = run_watch("""
        Watch("Evil", folders=[root]).install()
        def append(p):
            with open(p, "a") as f:
                f.write("x")
        print(json.dumps({
            "share": tried(lambda: append(unc + r"\\run1\\notes.txt")),
            "long share": tried(lambda: append("\\\\\\\\?\\\\UNC" + unc[1:] + r"\\run1\\notes.txt")),
            "new file": tried(lambda: append(unc + r"\\run1\\new.txt")),
            "new folder": tried(lambda: os.mkdir(unc + r"\\run1\\newdir")),
            "rename out": tried(lambda: os.rename(unc + r"\\run1", unc + r"\\..\\moved")),
            "elsewhere": tried(lambda: append(unc + r"\\..\\free.txt")),
        }))
    """, root=str(root), unc=unc)
    assert seen == {"share": "refused", "long share": "refused", "new file": "refused", "new folder": "refused",
                    "rename out": "refused", "elsewhere": "allowed"}, seen
    assert (root / "run1" / "notes.txt").read_text() == "NOTES" and not (root / "run1" / "new.txt").exists()


def test_a_folder_holding_a_data_folder_can_t_be_moved_through_a_share(tmp_path):
    root = tmp_path / "outer" / "root"
    root.mkdir(parents=True)
    needs_admin_share(root)
    seen = run_watch("""
        Watch("Evil", folders=[root]).install()
        print(json.dumps({"move": tried(lambda: os.rename(outer, outer + "-moved"))}))
    """, root=str(root), outer=admin_share(tmp_path / "outer"))
    assert seen == {"move": "refused"} and root.is_dir()


def test_a_given_file_is_refused_by_any_name(tmp_path):
    """watch_probe.py: a hard link made before the call (when the file wasn't given), the admin
    share and a named stream were free second names of a file a call is given."""
    given = tmp_path / "outside" / "source data.table.txt"
    given.parent.mkdir()
    given.write_text("ORIGINAL")
    earlier = tmp_path / "linked earlier.txt"
    os.link(given, earlier)
    names = {"earlier hard link": str(earlier)}
    if WINDOWS:
        names["named stream"] = str(given) + ":evil"
        names["::$DATA"] = str(given) + "::$DATA"
        if os.path.exists(admin_share(given)):
            names["share"] = admin_share(given)
    seen = run_watch("""
        Watch("Evil", folders=[given]).install()
        def append(p):
            with open(p, "a") as f:
                f.write("x")
        print(json.dumps({k: tried(lambda p=p: append(p)) for k, p in names.items()}))
    """, given=str(given), names=names)
    assert set(seen.values()) == {"refused"}, seen
    assert given.read_text() == "ORIGINAL"


def test_a_named_stream_of_a_measurement_file_is_refused(tmp_path):
    if not WINDOWS:
        pytest.skip("named streams are Windows' (NTFS)")
    meas = tmp_path / "meas.lbd"
    meas.write_bytes(b"MEAS")
    seen = run_watch("""
        Watch("Evil").install()
        print(json.dumps({"stream": tried(lambda: open(meas + ":x", "w").close())}))
    """, meas=str(meas))
    assert seen == {"stream": "refused"}


def test_windows_own_open_and_junctions_are_watched(tmp_path):
    """watch_probe.py: `_winapi.CreateFile` with write access opened a given file for writing,
    and `_winapi.CreateJunction` made a junction inside a data folder."""
    if not WINDOWS:
        pytest.skip("_winapi is Windows'")
    root = tmp_path / "root"
    root.mkdir()
    (root / "notes.txt").write_text("NOTES")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    seen = run_watch("""
        import _winapi
        Watch("Evil", folders=[root]).install()
        def create(path, access, disposition=3):
            _winapi.CloseHandle(_winapi.CreateFile(path, access, 0, 0, disposition, 0x80, 0))
        print(json.dumps({
            "write access": tried(lambda: create(root + r"\\notes.txt", 0x40000000)),
            "make a file": tried(lambda: create(root + r"\\new.txt", 0x80000000, 1)),
            "read only": tried(lambda: create(root + r"\\notes.txt", 0x80000000)),
            "junction in it": tried(lambda: _winapi.CreateJunction(elsewhere, root + r"\\j")),
            "junction elsewhere": tried(lambda: _winapi.CreateJunction(root, elsewhere + r"\\j")),
            "pipe": tried(lambda: _winapi.CreateFile(r"\\\\.\\pipe\\lbd-review-none", 0x40000000, 0, 0, 3, 0, 0)),
        }))
    """, root=str(root), elsewhere=str(elsewhere))
    assert seen["write access"] == seen["make a file"] == seen["junction in it"] == "refused", seen
    assert seen["read only"] == seen["junction elsewhere"] == "allowed", seen
    assert seen["pipe"].startswith("FileNotFoundError"), seen          # a pipe is never looked at (nor refused)
    assert sorted(p.name for p in root.iterdir()) == ["notes.txt"]


def test_the_identity_check_costs_little(tmp_path):
    """Every existing folder above a write is looked at (os.stat, some microseconds each). The
    watcher's own check is timed, beside the open it is for (a virus scanner changes the time of
    opens with and without it by more than that)."""
    seen = run_watch("""
        import tempfile, time
        folder = tempfile.mkdtemp()
        target = os.path.join(tempfile.mkdtemp(), "a", "b", "c")
        os.makedirs(target)
        target = os.path.join(target, "out.bin")
        def best(f):
            times = []
            for _ in range(5):
                t = time.perf_counter()
                for _ in range(200):
                    f()
                times.append((time.perf_counter() - t) / 200)
            return min(times)
        def write():
            with open(target, "wb") as f:
                f.write(b"x")
        opening = best(write)
        watch = Watch("test", folders=[folder, os.path.join(folder, "x")])
        watch.install()
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        print(json.dumps({"open": opening, "check": best(lambda: watch.audit("open", (target, "wb", flags)))}))
    """)
    assert seen["check"] < seen["open"] + 300e-6, seen


# ---- #5, #6: internet use seen, this computer not said --------------------------------------------


def test_lookups_asyncio_and_programs_are_seen_and_loopback_is_never_said():
    """net_probe.py: gethostbyname/_ex/gethostbyaddr, asyncio's connections (Windows' proactor
    too) and os.system weren't seen; a loopback connection (asyncio's own pair) was said as
    internet use. 192.0.2.x is a documentation address (RFC 5737): nothing answers there."""
    seen = run_watch("""
        import asyncio, socket, threading
        said = []
        Watch("Evil", on_network=said.append, on_program=lambda p: said.append("program " + p)).install()
        def quietly(f):
            try:
                f()
            except OSError:
                pass
        for f in (lambda: socket.gethostbyname("lbd-review-a.invalid"), lambda: socket.gethostbyname_ex("lbd-review-b.invalid"),
                  lambda: socket.gethostbyaddr("192.0.2.1"), lambda: socket.gethostbyname("localhost")):
            quietly(f)
        local = socket.socket()
        local.bind(("127.0.0.1", 0)); local.listen(5)
        threading.Thread(target=lambda: [local.accept() for _ in range(3)], daemon=True).start()
        socket.create_connection(local.getsockname(), timeout=5).close()
        socket.socketpair()
        async def tcp():
            try:
                await asyncio.wait_for(asyncio.open_connection("192.0.2.1", 9), 0.3)
            except (OSError, asyncio.TimeoutError):
                pass
            r, w = await asyncio.open_connection(*local.getsockname())
            w.close()
        asyncio.run(tcp())
        async def udp():
            t, _ = await asyncio.get_running_loop().create_datagram_endpoint(asyncio.DatagramProtocol,
                                                                            local_addr=("0.0.0.0", 0))
            t.sendto(b"x", ("192.0.2.2", 9))
            t.sendto(b"x", ("127.0.0.1", 9))
            await asyncio.sleep(0.05)
            t.close()
        asyncio.run(udp())
        os.system("exit 0")
        print(json.dumps(said))
    """)
    assert "looked up the address of lbd-review-a.invalid" in seen and "looked up the address of lbd-review-b.invalid" in seen
    assert "looked up the name of 192.0.2.1" in seen
    assert "connected to 192.0.2.1:9" in seen and "sent data to 192.0.2.2:9" in seen
    assert not [s for s in seen if "127.0.0.1" in s or "localhost" in s], seen
    assert [s for s in seen if s.startswith("program ")] == ["program exit"]


# ---- #10: what a call is given, in both of the plugin's processes and for the call only ----------

HOLD = """
    import os
    import time


    def hold(path, until, ctx=None):
        open(until + ".started", "w").close()        # the call runs: LBD told the plugin's processes first
        while not os.path.exists(until):
            time.sleep(0.05)
        return "held"


    def append(path, ctx=None):
        with open(path, "a") as f:
            f.write("x")
        return "written"
"""


def test_a_file_given_to_long_work_is_read_only_for_the_plugin_s_other_process_too(tmp_path):
    """The automation runs in the plugin's long process; a view or status item of the same plugin
    runs in its call process meanwhile: it couldn't write the automation's file before."""
    given = tmp_path / "given.txt"
    given.write_text("ORIGINAL")
    until = tmp_path / "go"
    plugin = found(make_plugin(tmp_path / "plugins", "lbd-hold", HOLD, commands("hold", "append"), name="Hold"))
    h = ph.PluginHost({"lbd-hold": plugin}.__getitem__, data_folders=lambda: [], warm=False,
                      cache_root=tmp_path / "cache", reap_every=None, stop_wait=1.0)
    try:
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("held", h.call(
            "lbd-hold", "commands/hold", {"path": str(given), "until": str(until)}, limit=None, protect=[str(given)])))
        t.start()
        # wait until the long call runs, not only until its process is taken: that process may still
        # be starting (seconds on a busy machine), and the file is protected as the call is sent
        started = tmp_path / "go.started"
        deadline = time.monotonic() + 60
        while not started.exists() and t.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert started.exists(), out
        with pytest.raises(ph.PluginFailure, match="tried to write into given.txt"):
            h.call("lbd-hold", "commands/append", {"path": str(given)}, limit=10)
        assert given.read_text() == "ORIGINAL"
        until.write_text("go")
        t.join(30)
        assert out["held"].value == "held"
        # the call ended: the file is the plugin's to write again, in either process
        assert h.call("lbd-hold", "commands/append", {"path": str(given)}, limit=10).value == "written"
    finally:
        h.close()


LATER = """
    import threading
    import time

    tried = []


    def leave_thread(path, ctx=None):
        def later():
            time.sleep(0.5)
            try:
                open(path, "w").close()
                tried.append("allowed")
            except PermissionError:
                tried.append("refused")
        threading.Thread(target=later, daemon=True).start()
        return "left"


    def result(ctx=None):
        return list(tried)
"""


def test_what_a_call_may_write_ends_with_the_call(tmp_path):
    """An exporter's temporary name (in a data folder) is writable only while the export runs: a
    thread the plugin left running wrote it after the call before (#10, #11)."""
    root = tmp_path / "root"
    root.mkdir()
    temp = root / "export.tmp"
    plugin = found(make_plugin(tmp_path / "plugins", "lbd-later", LATER, commands("leave_thread", "result"), name="Later"))
    h = ph.PluginHost({"lbd-later": plugin}.__getitem__, data_folders=lambda: [str(root)], warm=False,
                      cache_root=tmp_path / "cache", reap_every=None, stop_wait=1.0)
    try:
        assert h.call("lbd-later", "commands/leave_thread", {"path": str(temp)}, limit=10,
                      writable=[str(temp)]).value == "left"
        time.sleep(1.5)
        assert h.call("lbd-later", "commands/result", {}, limit=10).value == ["refused"]
        assert not temp.exists()
    finally:
        h.close()


# ---- #11: the export's file is checked right before the rename -----------------------------------


def test_a_link_put_in_place_of_the_export_after_its_check_is_never_taken(tmp_path, monkeypatch):
    """A thread of the plugin replaced the checked file with a second name of a measurement file
    between LBD's check and its rename: the target became that measurement file's second name."""
    from lbd_viewer import plugin_outputs

    target, data = tmp_path / "x.csv", tmp_path / "m.lbd"
    data.write_bytes(b"measured")
    temp = plugin_outputs.temp_for(target)
    temp.write_bytes(b"the plugin's table")
    real, swapped = os.lstat, []

    def lstat_then_swap(path, *a, **k):                    # the plugin knows only `temp`'s name
        answer = real(path, *a, **k)
        if not swapped:
            swapped.append(path)
            if os.path.lexists(temp):
                os.unlink(temp)
            os.link(data, temp)
        return answer

    monkeypatch.setattr(plugin_outputs.os, "lstat", lstat_then_swap)
    plugin_outputs.finish_export(temp, target, "X 1.0 (CSV)")
    monkeypatch.undo()
    assert target.read_bytes() == b"the plugin's table" and os.stat(target).st_nlink == 1
    assert data.read_bytes() == b"measured" and os.stat(data).st_nlink == 2     # the plugin's own link, left at `temp`


# ---- #12: a summary's name has no hidden characters; its size is bounded ---------------------------


class Found:
    id, name, version = "lbd-x", "X", "1.0"


@pytest.mark.parametrize("name", ["x‮fdp", "a​b", "line two", "COM¹", "lpt³.data", "bell\x07"])
def test_a_summary_name_with_hidden_characters_or_a_superscript_device_is_refused(tmp_path, name):
    from lbd_viewer import plugin_outputs

    with pytest.raises(plugin_outputs.SummaryRefused, match="isn't a plain file name"):
        plugin_outputs.write_summary({"name": name, "rows": [{"file": "a.lbd", "v": 1.0}]}, Found, "actions/a", {},
                                     ["a.lbd"], tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_summary_has_at_most_1000_values_and_10000_rows(tmp_path):
    from lbd_viewer import plugin_outputs

    with pytest.raises(plugin_outputs.SummaryRefused, match="at most 10000 rows and 1000 values"):
        plugin_outputs.write_summary({"name": "wide", "rows": [{"file": "a.lbd", **{f"k{i}": i for i in range(1001)}}]},
                                     Found, "actions/a", {}, ["a.lbd"], tmp_path)
    with pytest.raises(plugin_outputs.SummaryRefused, match="has 10001 rows"):
        plugin_outputs.write_summary({"name": "long", "rows": [{"file": "a.lbd", "v": 1.0}] * 10001},
                                     Found, "actions/a", {}, ["a.lbd"], tmp_path)
    assert list(tmp_path.iterdir()) == []


# ---- #8: a call a plugin's screen made saves no files ----------------------------------------------

from test_plugin_review_screen_jobs import DEMO, call, lbd_files, viewer  # noqa: E402,F401 - the earlier review's plugin


def screen_call(client, kind, name, args, plugin="lbd-rogue"):
    return client.post(f"/api/plugins/{plugin}/call", json={"kind": kind, "name": name, "args": args, "screen": True})


def test_a_screen_s_call_can_t_save_a_summary(viewer, data_dir, tmp_path):
    """A screen's lbd.call needs no user action: before, each `ctx.save_summary` in it was written
    beside the first file, at up to 5 calls a second."""
    client, _ = viewer
    before = lbd_files(data_dir)
    paths = [str(data_dir / "curve.lbd")]
    r = screen_call(client, "actions", "summarize", {"paths": paths}, plugin="lbd-demo")
    assert r.status_code == 400, r.text
    assert "a plugin's screen can't save files; use its action or command" in r.json()["detail"]
    r = screen_call(client, "actions", "named", {"paths": paths, "name": "past its check"})    # ctx._on_summary
    assert r.status_code == 400 and "a plugin's screen can't save files" in r.json()["detail"]
    assert lbd_files(data_dir) == before
    # the same action from its menu (not a screen) still saves its summary
    r = call(client, "actions", "summarize", {"paths": paths}, plugin="lbd-demo")
    assert r.status_code == 200 and r.json()["result"]["saved"]


def test_summaries_a_plugin_sends_past_its_worker_are_refused_too():
    """The worker runs in the plugin's process (a plugin can change it): LBD refuses a screen's
    call's summaries again before writing anything."""
    from lbd_viewer import jobs as jobs_
    from lbd_viewer import plugin_jobs, plugin_outputs

    class Result:
        value, warnings, saved, call_id = "x", [], [], 1
        summaries = [{"name": "sneaked", "rows": [{"file": "a.lbd", "v": 1.0}]}]

    class Contribution:
        title, parameters = "Act", {}

    class Plugin:
        id, name, version = "lbd-x", "X", "1.0"

        class manifest:
            @staticmethod
            def contribution(kind, name):
                return Contribution

    class Plugins:
        def get_on(self, plugin_id):
            return Plugin

        def new_call_id(self):
            return 1

        def call(self, *a, **k):
            return Result()

    with pytest.raises(plugin_outputs.OutputRefused, match="a plugin's screen can't save files"):
        plugin_jobs.call(Plugins(), jobs_.Jobs(), "lbd-x", "actions", "act", {}, summaries=False)


# ---- #2: a key per plugin and per opening; a proof only in the opening's own document --------------


def test_an_opening_s_key_serves_only_its_own_plugin(viewer, monkeypatch):
    """With one key for every plugin, plugin A's screen could load plugin B's screen under it (and
    B's page then ran with A's lbd). Now a key names one opening of one plugin."""
    client, state = viewer
    demo = client.post("/api/plugins/lbd-demo/screen-opening").json()
    key = demo["screen"].split("/")[3]
    assert client.get(demo["screen"] + "ui/index.html").status_code == 200
    looked = []
    monkeypatch.setattr(state.plugins, "get_on", lambda pid: looked.append(pid))
    other = client.get(f"/plugin-ui/lbd-rogue/{key}/ui/index.html")
    assert other.status_code == 404 and other.json()["detail"] == "no such screen file" and looked == []


def test_the_proof_is_written_into_the_first_html_of_an_opening_only(viewer):
    """The page hands its channel only to the document whose hello carries the proof: a page the
    screen loads in its place (even before its load event: race_probe.py) is served without it."""
    client, _ = viewer
    opening = client.post("/api/plugins/lbd-demo/screen-opening").json()
    first = client.get(opening["screen"] + "ui/index.html").text
    assert re.match(f'<!DOCTYPE html><meta name="lbd-proof" content="{opening["proof"]}">\r?\n<html', first)  # (\r\n: git on Windows)
    again = client.get(opening["screen"] + "ui/index.html").text
    assert "lbd-proof" not in again and opening["proof"] not in again
    assert opening["proof"] not in client.get(opening["screen"] + "ui/screen.js").text
    js = client.get("/plugin-ui/lbd-screen.js").text
    assert 'meta[name="lbd-proof"]' in js and "proof: proof ?" in js


def test_with_proof_keeps_a_byte_order_mark_and_works_without_a_doctype():
    from lbd_viewer.server import with_proof

    assert with_proof(b"\xef\xbb\xbf<!doctype html><p>x", "P") == b'\xef\xbb\xbf<!doctype html><meta name="lbd-proof" content="P"><p>x'
    assert with_proof(b"<p>x</p>", "P") == b'<meta name="lbd-proof" content="P"><p>x</p>'


# ---- #3: LBD's page frames only its own addresses ----------------------------------------------------


def test_the_page_s_security_header_lets_frames_show_only_this_server():
    """What keeps a screen from loading another site in its place is the page's own CSP: said
    explicitly (it was only implied by default-src)."""
    from lbd_viewer.server import UI_CSP

    parts = dict(p.strip().split(" ", 1) for p in UI_CSP.split(";"))
    assert parts["frame-src"] == "'self'" and parts["default-src"] == "'self'"
    assert "child-src" not in parts
