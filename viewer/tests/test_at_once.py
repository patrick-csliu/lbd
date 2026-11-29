"""Things done at the same moment (plan 23: F-405, F-408, F-410, F-411) and the settings file's
edges (F-404), plus the Save dialog brought to the front (F-314)."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import h5py
import lbd
import numpy as np
import pytest

from lbd_viewer import cli, export, files, server
from lbd_viewer.config import Config, ConfigError
from lbd_viewer.explore import ExploreError


# ---- F-410: two edits of one file at once ----

def test_two_copy_and_swap_edits_of_one_file_both_end_in_it(tmp_path):
    d = lbd.Dataset(title="big")
    d.add_axis("t", np.arange(400_000.0))
    d.add_value("v", np.zeros(400_000), axes="t")
    p = d.save(tmp_path / "big.lbd")
    errors = []

    def mark(name):
        try:
            files.edit_data_file(p, lambda f: f.attrs.__setitem__(name, 1), "copy_and_swap")
        except Exception as e:                       # noqa: BLE001 - the test reports it
            errors.append(e)

    threads = [threading.Thread(target=mark, args=(f"mark{k}",)) for k in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    with h5py.File(p, "r") as f:
        assert {"mark0", "mark1", "mark2"} <= set(f.attrs)
    assert [q.name for q in tmp_path.iterdir()] == ["big.lbd"]       # no temporary copy left
    lbd.info(p)


# ---- F-408: two saves to one new CSV name at once ----

class SlowTable:
    def __init__(self, gate):
        self.gate, self.closed = gate, False

    def to_csv(self, path, layout, rows_are, progress=None):
        self.gate.wait(10)
        Path(path).write_text("x\n1\n")

    def close(self):
        self.closed = True


def test_a_csv_being_saved_is_not_saved_again_at_once(tmp_path):
    ex = export.Exports()
    gate = threading.Event()
    target = tmp_path / "x-ok.csv"
    first = ex.start([(SlowTable(gate), target)], "columns", "x")
    second = SlowTable(gate)
    with pytest.raises(ExploreError, match="'x-ok.csv' is being saved already; choose another name"):
        ex.start([(second, target)], "columns", "x")
    assert second.closed
    gate.set()
    for _ in range(100):
        if ex.info()[0]["state"] != "writing":
            break
        time.sleep(0.05)
    assert [j["state"] for j in ex.info()] == ["done"] and first
    ex.start([(SlowTable(gate), target)], "columns", "x")             # once done, the name is free again


# ---- F-405: several lbd-view started at once give one viewer ----

def test_files_opened_together_get_one_viewer(tmp_path):
    runtime, config = tmp_path / "rt", tmp_path / "cfg"
    runtime.mkdir()
    names = []
    for k in range(3):
        d = lbd.Dataset(title=f"f{k}")
        d.add_axis("t", [0.0, 1.0])
        d.add_value("v", [1.0, 2.0], axes="t")
        names.append(str(d.save(tmp_path / f"f{k}.lbd")))
    env = {**os.environ, "LBD_RUNTIME_DIR": str(runtime), "LBD_CONFIG_DIR": str(config), "LBD_NO_UPDATE_CHECK": "1"}
    procs = [subprocess.Popen([sys.executable, "-m", "lbd_viewer", "--no-browser", "--idle-exit", "20", n], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for n in names]
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and sum(p.poll() is None for p in procs) > 1:
            time.sleep(0.5)
        alive = [p for p in procs if p.poll() is None]
        assert len(alive) == 1, [p.communicate(timeout=5) for p in procs if p.poll() is not None]
        assert all(p.returncode == 0 for p in procs if p is not alive[0])
        info = json.loads((runtime / "server.json").read_text(encoding="utf-8"))
        import psutil                                 # a venv's python.exe may start the real one as its child
        assert alive[0].pid in (info["pid"], psutil.Process(info["pid"]).ppid())
    finally:
        r = subprocess.run([sys.executable, "-m", "lbd_viewer", "--stop"], env=env, capture_output=True, timeout=60)
        for p in procs:
            if p.poll() is None:
                p.kill()
            p.communicate(timeout=10)
        assert r.returncode == 0, r.stderr


def test_the_start_lock_is_one_at_a_time(tmp_path):
    a, b = cli.StartLock(tmp_path / "start.lock"), cli.StartLock(tmp_path / "start.lock")
    assert a.acquire(wait=1)
    t0 = time.monotonic()
    assert not b.acquire(wait=0.5)                    # waits, then goes on without it, saying so
    assert time.monotonic() - t0 >= 0.4
    b.release()
    a.release()
    assert b.acquire(wait=1)
    b.release()


# ---- F-411: a double-clicked file being moved between pages ----

def test_a_file_being_moved_is_delivered_once_the_move_ends(monkeypatch):
    answers = [{"delivered": True, "shown": [], "busy": ["a.lbd"], "unplaced": []},
               {"delivered": True, "shown": ["a.lbd"], "busy": [], "unplaced": []}]
    sent = []

    def deliver(port, token, paths, dirs):
        sent.append(list(paths))
        return answers.pop(0)
    monkeypatch.setattr(cli, "_deliver", deliver)
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    assert cli._deliver_when_moved(1, "t", ["a.lbd"]) == []
    assert sent == [["a.lbd"], ["a.lbd"]]


def test_a_file_still_moving_gets_a_tab(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_deliver", lambda *a: {"delivered": True, "shown": [], "busy": ["a.lbd"], "unplaced": []})
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    now = iter(range(0, 1000, 5))
    assert cli._deliver_when_moved(1, "t", ["a.lbd"], wait=20, clock=lambda: next(now)) == ["a.lbd"]
    assert "still being moved" in capsys.readouterr().err


# ---- F-404: settings.json edges ----

def test_settings_with_a_bom_read(tmp_path):
    cfg = Config(tmp_path / "cfg")
    cfg.settings_path.write_text('{"theme": "dark"}', encoding="utf-8-sig")
    assert cfg.settings()["theme"] == "dark"


@pytest.mark.skipif(sys.platform != "win32", reason="a read-only file can still be replaced elsewhere")
def test_a_read_only_settings_file_says_so_and_leaves_no_temp(tmp_path):
    cfg = Config(tmp_path / "cfg")
    cfg.settings()
    cfg.add_root(str(tmp_path))
    os.chmod(cfg.settings_path, 0o444)
    try:
        with pytest.raises(ConfigError, match=r"couldn't write settings.json: it is read-only\. Nothing was replaced\. The settings weren't saved"):
            cfg.add_root(str(tmp_path / "cfg"))
        assert sorted(p.name for p in cfg.settings_path.parent.iterdir() if "settings" in p.name) == ["settings.json"]
    finally:
        os.chmod(cfg.settings_path, 0o666)


# ---- F-314: the dialog's owner brought to the front ----

class FakeRoot:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*a, **k):
            self.calls.append(name)
            return 100 if name.startswith("winfo") else None
        return call


def test_the_dialog_owner_is_brought_to_the_front(monkeypatch):
    """What a script can check: the calls are made (that the dialog really is in front of the
    browser on Windows is a check by hand). Without Windows' foreground call here: it would join
    the input of whatever program is in front while the tests run."""
    monkeypatch.setattr(server.sys, "platform", "linux")
    root = FakeRoot()
    server._to_front(root)
    for name in ("deiconify", "lift", "focus_force", "update"):
        assert name in root.calls
    assert root.calls.index("deiconify") < root.calls.index("focus_force")
