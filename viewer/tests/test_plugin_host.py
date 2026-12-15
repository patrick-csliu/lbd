"""The plugin host (plugin_host.py, plugin_worker.py; plan 30 step 1b): one process per plugin,
JSON-RPC calls with arrays (shared memory above 1 MB), time limits, Stop, idle end, failures named
as the plugin's, the crash question with its mute, the file watcher."""

import hashlib
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import psutil
import pytest

import lbd
from lbd_viewer import plugin_host as ph
from lbd_viewer import plugin_worker as pw

from plugin_helpers import TEST_PLUGINS, commands, found, make_plugin

ECHO = """\
import os
import time
import warnings

import numpy as np

from lbd.plugins import PluginError, PluginWarning, log


def echo(**kw):
    kw.pop("ctx", None)
    return kw


def double(a):
    return {"a": a * 2, "shape": list(a.shape), "writeable": bool(a.flags.writeable)}


def pid():
    return os.getpid()


def settings(ctx):
    return dict(ctx.settings)


def warn(ctx):
    ctx.warn("a warning of this call")
    warnings.warn("a library's warning", RuntimeWarning)
    return "warned"


def quiet():
    return "nothing said"


def lines():
    log.info("an info line")
    log.debug("a debug line")
    log.error("an error line")
    return "logged"


def refuse():
    raise PluginError("fewer than 3 points in the fit range; widen the range")


def odd():
    return {1, 2}


def exit_now():
    os._exit(3)


def sleep(seconds):
    time.sleep(seconds)
    return seconds


def write_own(ctx):
    for folder in (ctx.cache_dir, ctx.temp_dir):
        with open(folder / "results.lbd", "w") as f:
            f.write("mine")
    return sorted(os.listdir(ctx.cache_dir))


def write_into(path):
    with open(path, "w") as f:
        f.write("changed")
    return "written"


def read(path):
    with open(path, "rb") as f:
        return len(f.read())


def ignore_stop():
    time.sleep(30)
    return "never"


def sleep_then_exit(seconds):
    time.sleep(seconds)
    os._exit(4)


def spawn(ctx, seconds):
    # starts a program that starts another; writes both process ids, then waits
    import subprocess
    import sys

    inner = "import time; time.sleep(120)"
    outer = (f"import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', {inner!r}]); "
             "print(p.pid, flush=True); time.sleep(120)")
    child = subprocess.Popen([sys.executable, "-c", outer], stdout=subprocess.PIPE, text=True)
    grandchild = int(child.stdout.readline())
    (ctx.cache_dir / "spawned.txt").write_text(f"{child.pid} {grandchild}")
    time.sleep(seconds)
    return "slept"


def late_line(ctx):
    from lbd.plugins import Cancelled

    try:
        while True:
            ctx.progress(0, 1, "waiting for Stop")
            time.sleep(0.05)
    except Cancelled:
        log.info("after Stop")
        raise
"""

NAMES = ("echo", "double", "pid", "settings", "warn", "quiet", "lines", "refuse", "odd", "exit_now", "sleep", "write_own",
         "write_into", "read", "ignore_stop", "late_line", "sleep_then_exit", "spawn")



@pytest.fixture(scope="module")
def plugins(tmp_path_factory):
    root = tmp_path_factory.mktemp("plugins")
    echo = make_plugin(root, "lbd-echo", ECHO, commands(*NAMES) + """
[[contributions.analyses]]
name = "slow_import"
title = "Slow import"
function = "PACKAGE.slowmod:run"
seconds = 5

[[contributions.analyses]]
name = "broken_import"
title = "Broken import"
function = "PACKAGE.brokenmod:run"
""", name="Echo", extra_modules={"slowmod": "import time\ntime.sleep(3)\ndef run(): return 1\n",
                                  "brokenmod": "raise ImportError('a package the plugin needs is missing')\n"})
    other = make_plugin(root, "lbd-other", "import os\ndef pid():\n    return os.getpid()\n", commands("pid"),
                        name="Other")
    return {f.id: f for f in (found(echo), found(other), found(TEST_PLUGINS / "lbd-crash"), found(TEST_PLUGINS / "lbd-demo"))}


class Logs(list):
    def __call__(self, plugin, version, call, level, text):
        self.append((plugin, version, call, level, text))

    def of(self, call):
        return [(level, text) for _, _, c, level, text in self if c == call]


@pytest.fixture(scope="module")
def data_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("measured")
    d = lbd.Dataset(title="sweep")
    d.add_axis("x", np.arange(5.0))
    d.add_value("y", np.arange(5.0) ** 2, axes="x")
    d.save(folder / "sweep.lbd")
    (folder / "notes.txt").write_text("notes")
    return folder


@pytest.fixture(scope="module")
def host(plugins, data_folder, tmp_path_factory):
    logs = Logs()
    h = ph.PluginHost(plugins.__getitem__, data_folders=lambda: [str(data_folder)], on_log=logs, warm=False,
                      cache_root=tmp_path_factory.mktemp("cache"), reap_every=None, stop_wait=1.0)
    h.logs = logs
    yield h
    h.close()
    assert h.processes() == []


# ---- calls ---------------------------------------------------------------------------------------


def test_a_call_round_trips_json_values_and_small_and_big_arrays(host):
    small = np.arange(10.0)
    big = np.arange(300_000.0).reshape(1000, 300)                 # 2.4 MB: by shared memory
    assert big.nbytes > pw.SMALL
    r = host.call("lbd-echo", "commands/echo", {"text": "hé", "n": 3, "nested": {"x": [1.5, None, True]}},
                  {"small": small, "big": big, "c": np.array([1 + 2j])})
    assert r.value["text"] == "hé" and r.value["n"] == 3 and r.value["nested"] == {"x": [1.5, None, True]}
    np.testing.assert_array_equal(r.value["small"], small)
    np.testing.assert_array_equal(r.value["big"], big)
    assert r.value["c"][0] == 1 + 2j and r.plugin == "lbd-echo" and r.version == "0.1.0"
    assert r.warnings == [] and r.call_id > 0 and r.seconds >= 0


def test_big_arrays_both_ways_and_the_plugin_gets_them_read_only(host):
    a = np.random.default_rng(1).normal(size=(500, 500))           # 2 MB
    r = host.call("lbd-echo", "commands/double", arrays={"a": a})
    np.testing.assert_array_equal(r.value["a"], a * 2)
    assert r.value["shape"] == [500, 500] and r.value["writeable"] is False
    r = host.call("lbd-echo", "commands/double", arrays={"a": np.arange(4.0)})
    assert r.value["writeable"] is False


def test_lbd_plugins_types_cross_the_pipe(host):
    from lbd.plugins import Curve, Grid, Mark, Number, Quantity

    grid = Grid(a=np.ones((2, 3)), x=np.arange(3.0), value=Quantity("v", "V"), xq=Quantity("t", "s"),
                labels=("a", "b"))
    r = host.call("lbd-echo", "commands/echo", {"grid": grid, "n": Number("f0", 7e9, 1e3, "Hz"),
                                                 "c": Curve([1.0, 2.0], [3.0, 4.0]), "m": Mark(x=1.0)})
    assert isinstance(r.value["grid"], Grid) and r.value["grid"].labels == ("a", "b")
    np.testing.assert_array_equal(r.value["grid"].a, grid.a)
    assert r.value["n"] == Number("f0", 7e9, 1e3, "Hz") and r.value["m"] == Mark(x=1.0)
    assert isinstance(r.value["c"], Curve)


def test_two_plugins_never_share_a_process_and_long_work_has_its_own(host):
    a = host.call("lbd-echo", "commands/pid", limit=10).value
    b = host.call("lbd-other", "commands/pid", limit=10).value
    long = host.call("lbd-echo", "commands/pid").value             # commands have no limit: long work
    assert len({a, b, long, os.getpid()}) == 4
    assert host.call("lbd-echo", "commands/pid", limit=10).value == a          # the same worker is used again
    lanes = {(p["plugin"], p["lane"]) for p in host.processes()}
    assert {("lbd-echo", "call"), ("lbd-other", "call"), ("lbd-echo", "long")} <= lanes


def test_an_unknown_contribution_is_refused_with_its_name(host):
    with pytest.raises(ph.UnknownContribution, match="no contribution 'commands/nope'"):
        host.call("lbd-echo", "commands/nope")


# ---- failures named as the plugin's --------------------------------------------------------------


def test_an_answer_too_large_to_show_is_the_plugins_failure(host, monkeypatch):
    """A part of the page that shows a plugin's answer (a view's list, a status text) takes at most
    DISPLAY_MAX of JSON; a larger answer is refused as the plugin's "result" failure."""
    monkeypatch.setattr(ph, "DISPLAY_KINDS", ("commands",))          # echo's commands stand for them
    monkeypatch.setattr(ph, "DISPLAY_MAX", 1000)
    assert host.call("lbd-echo", "commands/echo", {"text": "x" * 500}, limit=10).value == {"text": "x" * 500}
    with pytest.raises(ph.PluginFailure) as e:
        host.call("lbd-echo", "commands/echo", {"text": "x" * 2000}, limit=10)
    assert e.value.kind == "result" and "more than the 0 KB a part of the page shows" in str(e.value)
    assert "a problem in the plugin" in str(e.value) and lbd.io.cause_of(e.value) == lbd.io.A_PLUGIN


def test_a_crash_names_the_plugin_its_version_and_the_call(host):
    with pytest.raises(ph.PluginFailure) as e:
        host.call("lbd-crash", "commands/crash")
    f = e.value
    assert str(f).startswith("LBD crash (failures) 0.1.0 (Crash) failed: ValueError: crash on purpose.")
    assert "a problem in the plugin" in str(f) and "bug in LBD" not in str(f)
    assert f.kind == "fault" and f.plugin == "lbd-crash" and f.version == "0.1.0" and f.call_id
    assert "calls.py" in f.traceback and "plugin_worker" not in f.traceback
    assert lbd.io.cause_of(f) == lbd.io.A_PLUGIN
    assert f.page() == {"plugin": "lbd-crash", "version": "0.1.0", "failure": "fault", "call": f.call_id}
    assert host.call("lbd-crash", "commands/print").value == "printed"     # the same worker goes on


def test_the_plugins_own_message_is_shown_as_it_is(host):
    with pytest.raises(ph.PluginFailure) as e:
        host.call("lbd-echo", "commands/refuse")
    assert str(e.value) == "Echo 0.1.0 (Refuse): fewer than 3 points in the fit range; widen the range"
    assert e.value.kind == "error"


def test_an_answer_lbd_cant_take_is_the_plugins(host):
    with pytest.raises(ph.PluginFailure, match=r"Echo 0.1.0 \(Odd\) gave an answer LBD can't take: the result "
                                               r"is a builtins.set") as e:
        host.call("lbd-echo", "commands/odd")
    assert e.value.kind == "result"


def test_warnings_are_recorded_per_call_with_the_plugins_name(host):
    r = host.call("lbd-echo", "commands/warn")
    assert r.warnings == ["Echo: a warning of this call", "Echo: RuntimeWarning: a library's warning"]
    assert host.call("lbd-echo", "commands/quiet").warnings == []


def test_prints_and_log_lines_reach_the_log_with_their_call(host):
    r = host.call("lbd-crash", "commands/print")
    assert ("Info", "printed to stdout") in host.logs.of(r.call_id)
    assert ("Warning", "printed to stderr") in host.logs.of(r.call_id)
    r = host.call("lbd-echo", "commands/lines")
    assert host.logs.of(r.call_id) == [("Info", "an info line"), ("Debug", "a debug line"), ("Error", "an error line")]
    assert all(p == "lbd-echo" for p, _, c, _, _ in host.logs if c == r.call_id)


def test_a_failed_import_is_failed_to_load(host):
    with pytest.raises(ph.PluginFailure, match=r"^Echo 0.1.0 failed to load: importing lbd_echo.brokenmod:run failed") as e:
        host.call("lbd-echo", "analyses/broken_import")
    assert e.value.kind == "load" and "a package the plugin needs is missing" in str(e.value)
    assert "brokenmod.py" in e.value.traceback


def test_an_import_over_its_limit_is_failed_to_load(plugins, tmp_path):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, import_limit=1.0)
    try:
        with pytest.raises(ph.PluginFailure, match="failed to load: importing Slow import's code took longer than 1 s") as e:
            h.call("lbd-echo", "analyses/slow_import")
        assert e.value.kind == "load" and h.processes() == []
    finally:
        h.close()


# ---- time limits, Stop, crashes ------------------------------------------------------------------


def _pids(host, plugin, lane="call"):
    return [p["pid"] for p in host.processes() if p["plugin"] == plugin and p["lane"] == lane]


def test_a_hanging_call_is_ended_at_its_limit_and_the_next_call_works(host):
    host.call("lbd-crash", "commands/print", limit=10)
    pid_before = _pids(host, "lbd-crash")
    t = time.monotonic()
    with pytest.raises(ph.PluginTimeout) as e:
        host.call("lbd-crash", "commands/hang", limit=1.5)
    assert time.monotonic() - t < 10
    assert str(e.value).startswith("LBD crash (failures) 0.1.0 (Hang) took longer than 1.5 s and was stopped.")
    assert not psutil.pid_exists(pid_before[0]) or psutil.Process(pid_before[0]).status() == psutil.STATUS_ZOMBIE
    assert host.call("lbd-crash", "commands/print", limit=10).value == "printed"
    assert _pids(host, "lbd-crash") not in ([], pid_before)                    # in a new process
    host.questions.answer(e.value.question, keep_on=True)


def test_stop_cancels_a_call_that_reports_progress(host):
    seen = []
    call_id = host.new_call_id()

    def progress(p):
        seen.append(p)
        if len(seen) == 3:
            host.stop(call_id)

    t = time.monotonic()
    with pytest.raises(ph.PluginStopped) as e:
        host.call("lbd-crash", "commands/slow", limit=None, on_progress=progress, call_id=call_id)
    assert time.monotonic() - t < 5 and e.value.kind == "stopped" and e.value.call_id == call_id
    assert seen[0].text == "step 1 of 600" and seen[0].call_id == call_id
    assert lbd.io.cause_of(e.value) == lbd.io.YOUR_ACTION
    assert host.stop(call_id) is False                              # ended: nothing to stop
    assert host.call("lbd-crash", "commands/print", limit=None).value == "printed"   # the worker goes on


def test_stop_ends_a_call_that_doesnt_listen(host):
    call_id = host.new_call_id()
    threading.Timer(1.0, host.stop, args=(call_id,)).start()
    t = time.monotonic()
    with pytest.raises(ph.PluginStopped, match="didn't stop within 1 s, so its process was ended"):
        host.call("lbd-echo", "commands/ignore_stop", limit=None, call_id=call_id)
    assert time.monotonic() - t < 8
    assert host.call("lbd-echo", "commands/quiet", limit=None).value == "nothing said"


def test_a_call_without_a_limit_that_says_nothing_is_reported_quiet(plugins, tmp_path):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, quiet=0.5)
    try:
        seen = []
        assert h.call("lbd-echo", "commands/sleep", {"seconds": 1.5}, limit=None, on_progress=seen.append).value == 1.5
        assert [p.text for p in seen] == ["Echo hasn't reported progress for 0.5 s"] and seen[0].quiet >= 0.5
    finally:
        h.close()


def test_turning_a_plugin_off_ends_its_running_call(host):
    t = threading.Timer(1.0, host.end, args=("lbd-echo",))
    t.start()
    with pytest.raises(ph.PluginStopped, match="was turned off"):
        host.call("lbd-echo", "commands/sleep", {"seconds": 20}, limit=30)
    assert not [p for p in host.processes() if p["plugin"] == "lbd-echo"]


def test_idle_workers_end_after_ten_minutes(plugins, tmp_path):
    now = [1000.0]
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, clock=lambda: now[0])
    try:
        h.call("lbd-other", "commands/pid")
        (pid,) = [p["pid"] for p in h.processes()]
        now[0] += ph.IDLE_AFTER - 1
        assert h.end_idle() == [] and len(h.processes()) == 1
        now[0] += 2
        assert h.end_idle() == ["lbd-other"] and h.processes() == []
        assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
        assert h.call("lbd-other", "commands/pid").value != pid      # started again on the next call
    finally:
        h.close()


def test_a_crash_asks_each_time_and_a_mute_stops_the_question_not_the_count(plugins, tmp_path):
    book, asked, answered = ph.MemoryBook(), [], []
    questions = ph.CrashQuestions(book, on_ask=asked.append, on_answered=answered.append)
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, questions=questions)
    try:
        with pytest.raises(ph.PluginCrashed) as e:
            h.call("lbd-echo", "commands/exit_now")
        assert "Echo 0.1.0 stopped unexpectedly while running Exit_now (exit code 3)" in str(e.value)
        assert e.value.kind == "crash" and e.value.question == asked[0].id
        assert asked[0].page()["text"] == "Echo stopped working" and book.counts == {"lbd-echo": 1}
        with pytest.raises(ph.PluginCrashed) as e2:                  # asked again, the same question
            h.call("lbd-echo", "commands/exit_now")
        assert e2.value.question == e.value.question and asked[-1].count == 2
        assert [q.id for q in questions.pending()] == [e.value.question]

        questions.answer(e.value.question, keep_on=True, dont_ask_again=True)
        assert book.muted("lbd-echo") and answered[0].id == e.value.question and book.off == []
        with pytest.raises(KeyError):
            questions.answer(e.value.question, keep_on=True)         # another page answered it already
        with pytest.raises(ph.PluginCrashed) as e3:
            h.call("lbd-echo", "commands/exit_now")
        assert e3.value.question is None and book.counts == {"lbd-echo": 3} and len(asked) == 2

        book.mute("lbd-echo", False)                                  # undone in Settings → Plugins
        with pytest.raises(ph.PluginCrashed) as e4:
            h.call("lbd-echo", "commands/exit_now")
        h.call("lbd-echo", "commands/pid")
        questions.answer(e4.value.question, keep_on=False)            # turn it off: its processes end
        assert book.off == ["lbd-echo"] and h.processes() == []
    finally:
        h.close()


# ---- the file watcher ----------------------------------------------------------------------------


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_file_watcher_refuses_writing_into_a_measurement_file(host, data_folder, tmp_path):
    target = data_folder / "sweep.lbd"
    before = _sha(target)
    r = host.call("lbd-crash", "commands/write_data", {"path": str(target)})
    assert len(r.value) == 2 and r.value[0].startswith("open: ") and r.value[1].startswith("h5py: ")
    said = (f"LBD crash (failures) 0.1.0 tried to write into sweep.lbd. Plugins may not change measurement files; "
            f"nothing was written. {pw.WHAT_TO_DO}")
    assert r.value[0] == f"open: {said}" and r.value[1] == f"h5py: {said}"
    assert r.warnings == [said] * 2                          # the plugin named once, the file by its name
    assert _sha(target) == before
    lines = host.logs.of(r.call_id)
    assert any(level == "Warning" and text == f"the file watcher refused open(..., 'a') on {os.path.normpath(target)}"
               for level, text in lines)                     # the full path, one spelling, in the log
    assert any(level == "Warning" and "refused h5py.File(..., 'r+')" in text for level, text in lines)
    with lbd.open(target) as d:                            # still a valid file
        assert d.values["y"].shape == (5,)


def test_the_file_watcher_refuses_deleting_moving_and_cutting_short(host, data_folder):
    """Measured data is never changed by a plugin (plan 30): not deleted, renamed, moved, replaced or
    cut short, and its folder not deleted; the plugin's own cache stays free."""
    target = data_folder / "sweep.lbd"
    before, listing = _sha(target), sorted(p.name for p in data_folder.iterdir())
    r = host.call("lbd-crash", "commands/change_data", {"path": str(target)})
    assert r.value["done"] == [] and r.value["own"] == ["cache: written, moved, cut short, deleted"]
    refused = dict(x.split(": ", 1) for x in r.value["refused"])
    name = "LBD crash (failures) 0.1.0"
    rule = "Plugins may not change measurement files;"
    folders = "Plugins may not change your data folders;"
    todo = f" {pw.WHAT_TO_DO}"
    # shutil.move: its rename refused, it copies the file and then can't delete it
    for how in ("os.remove", "os.unlink", "Path.unlink", "shutil.move"):
        assert refused[how] == f"{name} tried to delete {target.name}. {rule} nothing was deleted.{todo}"
    for how in ("os.rename", "os.replace", "Path.rename"):
        assert refused[how] == f"{name} tried to rename or move {target.name}. {rule} nothing was moved.{todo}"
    assert refused["replace over it"] == f"{name} tried to write into {target.name}. {rule} nothing was written.{todo}"
    assert refused["os.truncate"] == f"{name} tried to cut short {target.name}. {rule} nothing was changed.{todo}"
    for how in ("os.rmdir", "os.removedirs", "shutil.rmtree"):
        assert refused[how] == f"{name} tried to delete the folder {data_folder.name}. {folders} nothing was deleted.{todo}"
    assert refused["shutil.rmtree of its parent"] == (f"{name} tried to delete the folder {data_folder.parent.name}. "
                                                       f"{folders} nothing was deleted.{todo}")
    assert len(refused) == 13 and len(r.warnings) == 14            # shutil.move: two refused (rename, delete)
    assert _sha(target) == before and sorted(p.name for p in data_folder.iterdir()) == listing
    lines = host.logs.of(r.call_id)
    for how in ("os.remove", "os.rename", "os.truncate", "os.rmdir", "shutil.rmtree"):
        assert any(level == "Warning" and f"refused {how} on" in text for level, text in lines), how


def test_the_file_watcher_refuses_copying_linking_low_level_hdf5_and_lbds_own_save(host, data_folder):
    """Other ways to replace measured data: shutil.copy2 (CopyFile2 on Windows), a hard link, h5py's
    h5f.open / h5f.create below h5py.File, LBD's own save over the file (a temporary file, then
    os.replace) and lbd.open for changing, which says the watcher's words, not "damaged"."""
    target = data_folder / "sweep.lbd"
    before, listing = _sha(target), sorted(p.name for p in data_folder.iterdir())
    r = host.call("lbd-crash", "commands/overwrite_data", {"path": str(target)})
    assert r.value["done"] == [] and r.value["failed"] == [], r.value
    refused = dict(x.split(": ", 1) for x in r.value["refused"])
    assert set(refused) == {"shutil.copy2", "shutil.copyfile", "os.link", "h5py.h5f.open", "h5py.h5f.create",
                            "lbd save", "lbd.open r+"}
    for how, said in refused.items():
        assert said.startswith("WriteRefused: LBD crash (failures) 0.1.0 tried to write into "), (how, said)
        assert "Plugins may not change" in said and "damaged" not in said, (how, said)
    assert "tried to write into linked.lbd." in refused["os.link"]
    assert _sha(target) == before and sorted(p.name for p in data_folder.iterdir()) == listing


def test_a_file_in_a_data_folder_by_another_spelling_is_protected(host, data_folder, tmp_path):
    """A junction (or link) to a data folder, a long-path prefix: the same folder, refused."""
    notes = data_folder / "notes.txt"
    spellings = []
    if sys.platform == "win32":
        spellings.append("\\\\?\\" + str(notes))
        junction = tmp_path / "junction"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(data_folder)], capture_output=True)
        if made.returncode == 0:
            spellings.append(str(junction / "notes.txt"))
    else:
        (tmp_path / "link").symlink_to(data_folder, target_is_directory=True)
        spellings.append(str(tmp_path / "link" / "notes.txt"))
    assert spellings
    for path in spellings:
        with pytest.raises(ph.PluginFailure, match="Plugins may not change files in your data folders"):
            host.call("lbd-echo", "commands/write_into", {"path": path})
    assert notes.read_text() == "notes"


def _soon(check, seconds=5.0):
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def test_a_call_leaves_no_temporary_folder_even_when_its_worker_is_ended(plugins, tmp_path):
    """Each worker has its own folder `.temp/<id>/<pid>-<start>`: a call's folder in it is deleted
    after the call; what an ended worker left goes when the next worker makes its first call, but
    never the folder of a process that still runs (another viewer's worker of the same plugin)."""
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path / "cache", reap_every=None)
    plugin_temp = tmp_path / "cache" / ".temp" / "lbd-echo"
    me = psutil.Process()
    living = plugin_temp / f"{me.pid}-{int(me.create_time() * 1000)}"          # as another viewer's worker
    (living / "call1-x").mkdir(parents=True)
    (plugin_temp / "call" / "call7-x").mkdir(parents=True)                      # an older LBD's
    try:
        h.call("lbd-echo", "commands/write_own", limit=10)
        (temp,) = [p for p in plugin_temp.iterdir() if p != living]             # the worker of calls with a limit
        worker = psutil.Process(h.processes()[0]["pid"])
        assert temp.name == f"{worker.pid}-{int(worker.create_time() * 1000)}"
        empty = lambda: _soon(lambda: list(temp.iterdir()) == [])          # noqa: E731 - deleted right after its answer
        assert empty()
        with pytest.raises(ph.PluginTimeout):
            h.call("lbd-echo", "commands/sleep", {"seconds": 30}, limit=1)
        assert len(list(temp.iterdir())) == 1                              # the ended worker's
        h.call("lbd-echo", "commands/quiet", limit=10)                     # the next worker removes it
        (new,) = [p for p in plugin_temp.iterdir() if p != living]
        assert new != temp and _soon(lambda: list(new.iterdir()) == [])
        assert (living / "call1-x").is_dir()                               # a process that runs keeps its folder
    finally:
        h.close()


def test_a_late_line_of_a_stopped_call_stays_that_calls(plugins, tmp_path):
    logs = Logs()
    h = ph.PluginHost(plugins.__getitem__, on_log=logs, warm=False, cache_root=tmp_path, reap_every=None, stop_wait=5.0)
    try:
        call_id = h.new_call_id()
        with pytest.raises(ph.PluginStopped):
            h.call("lbd-echo", "commands/late_line", limit=None, call_id=call_id, on_progress=lambda p: h.stop(call_id))
        r = h.call("lbd-echo", "commands/quiet")
        assert ("Info", "after Stop") in logs.of(call_id) and logs.of(r.call_id) == []
    finally:
        h.close()


def test_a_file_being_measured_is_protected_outside_the_data_folders_too(host, tmp_path):
    writing = tmp_path / "sweep.lbd.writing"
    writing.write_bytes(b"being measured")
    with pytest.raises(ph.PluginFailure, match="tried to write into"):
        host.call("lbd-echo", "commands/write_into", {"path": str(writing)})
    r = host.call("lbd-crash", "commands/change_data", {"path": str(writing)})
    assert {x.split(": ", 1)[0] for x in r.value["refused"]} >= {"os.remove", "os.rename", "os.truncate"}
    assert writing.read_bytes() == b"being measured"


def test_any_file_in_a_data_folder_and_any_lbd_file_are_protected_reading_isnt(host, data_folder, tmp_path):
    notes = data_folder / "notes.txt"
    with pytest.raises(ph.PluginFailure, match=r"^Echo 0.1.0 tried to write into notes.txt\.") as e:
        host.call("lbd-echo", "commands/write_into", {"path": str(notes)})
    assert notes.read_text() == "notes" and e.value.kind == "fault"
    assert str(e.value).count("Echo 0.1.0") == 1                    # the plugin named once
    assert str(e.value).endswith("Its call (Write_into) ended there; the details are in its log.")
    elsewhere = tmp_path / "elsewhere.lbd"
    elsewhere.write_bytes(b"x")
    with pytest.raises(ph.PluginFailure, match="tried to write into"):
        host.call("lbd-echo", "commands/write_into", {"path": str(elsewhere)})
    assert elsewhere.read_bytes() == b"x"
    assert host.call("lbd-echo", "commands/read", {"path": str(notes)}).value == 5
    free = tmp_path / "free.txt"
    assert host.call("lbd-echo", "commands/write_into", {"path": str(free)}).value == "written"


def test_the_plugins_own_folders_stay_writable(host):
    r = host.call("lbd-echo", "commands/write_own")
    assert r.value == ["results.lbd"] and r.warnings == []


def test_undeclared_internet_use_is_logged_as_a_warning(host):
    r = host.call("lbd-crash", "commands/net")
    assert r.value == "connected"
    (line,) = [t for level, t in host.logs.of(r.call_id) if level == "Warning"]
    assert line.startswith("LBD crash (failures) 0.1.0 connected to 192.0.2.7:9") and "without declaring" in line


WATCH_COST = """
import os, sys, time, tempfile
from lbd_viewer.plugin_worker import Watch
folder = tempfile.mkdtemp()
path = os.path.join(folder, "data.bin")
with open(path, "wb") as f:
    f.write(b"x" * 4096)
written = os.path.join(tempfile.mkdtemp(), "out.bin")     # not in a data folder: checked, allowed
def best(f):
    times = []
    for _ in range(7):
        t = time.perf_counter()
        for _ in range(500):
            f()
        times.append((time.perf_counter() - t) / 500)
    return min(times)
def opened(where, mode):
    with open(where, mode) as f:
        f.read() if mode == "rb" else f.write(b"x")
read, write = best(lambda: opened(path, "rb")), best(lambda: opened(written, "wb"))
watch = Watch("test", folders=[folder])
watch.install()
flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
check_read = best(lambda: watch.audit("open", (path, "rb", os.O_RDONLY)))
check_write = best(lambda: watch.audit("open", (written, "wb", flags)))
print(read, write, check_read, check_write)
"""


@pytest.mark.serial
def test_the_file_watcher_costs_nothing_you_can_see_on_open_and_read():
    """Reading isn't checked at all; opening for writing is (`protected()`: the path as written and
    as it really is), and costs little beside the open itself. The watcher's own check is timed
    (what it adds to each open), not opens with and without it: other programs (a virus scanner)
    change the time of an open by more than that."""
    out = subprocess.run([sys.executable, "-c", WATCH_COST], capture_output=True, text=True, timeout=120)
    read, write, check_read, check_write = map(float, out.stdout.split())
    assert check_read < read * 0.5 + 5e-6, (read, check_read)
    assert check_write < write + 100e-6, (write, check_write)



# ---- the worker module ---------------------------------------------------------------------------


def test_a_bare_worker_imports_nothing_at_the_top():
    code = ("import sys; import lbd_viewer.plugin_worker; "
            "print(sorted(m for m in sys.modules if m.split('.')[0] in "
            "('numpy', 'lbd', 'h5py', 'matplotlib', 'pydantic', 'fastapi', 'json')))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


def test_values_that_cant_cross_the_pipe_are_refused_with_where_they_are():
    with pytest.raises(pw.Unsendable, match=r"the result\['x'\]\[1\] is a builtins.object"):
        pw.encode({"x": [1, object()]}, [], "the result")
    with pytest.raises(pw.Unsendable, match="array of Python objects"):
        pw.encode(np.array([None, 1]), [], "the result")
    arrays = []
    assert pw.decode(pw.encode({"$own": 1, "k": (1, 2)}, arrays), arrays) == {"$own": 1, "k": [1, 2]}


def test_no_plugin_process_is_left(host):
    host.call("lbd-other", "commands/pid")
    mine = {p["pid"] for p in host.processes()}
    host.close()
    time.sleep(0.2)
    assert host.processes() == [] and not any(psutil.pid_exists(p) and psutil.Process(p).status() != psutil.STATUS_ZOMBIE
                                               for p in mine)
    host._closed = False                                   # the module's fixture closes it once more


def test_a_call_waiting_behind_a_crash_gets_a_new_process(plugins, tmp_path):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    try:
        crashing = h.call("lbd-echo", "commands/pid", limit=10).value
        out = {}

        def first():
            try:
                h.call("lbd-echo", "commands/sleep_then_exit", {"seconds": 1.0}, limit=10)
            except ph.PluginCrashed as e:
                out["first"] = e

        t = threading.Thread(target=first)
        t.start()
        assert _soon(lambda: any(p["busy"] for p in h.processes()))   # the crashing call runs
        out["second"] = h.call("lbd-echo", "commands/pid", limit=10).value      # waits behind it
        t.join()
        assert isinstance(out["first"], ph.PluginCrashed) and "exit code 4" in str(out["first"])
        assert out["second"] != crashing and psutil.pid_exists(out["second"])   # a new process
    finally:
        h.close()


class FakePlugins:
    """The viewer's plugins as plugin_state.Plugins gives them to the host (1c): get, data folders,
    state.json's crash counts and mutes, turn_off."""

    def __init__(self, plugins, folders):
        self.plugins, self.folders, self.off = plugins, folders, []
        outer = self

        class State:
            entries = {}

            def entry(self, plugin_id):
                return self.entries.setdefault(plugin_id, {"crashes": 0, "muted": False})

            def record_crash(self, plugin_id):
                self.entry(plugin_id)["crashes"] += 1
                return self.entry(plugin_id)

            def set_muted(self, plugin_id, muted):
                self.entry(plugin_id)["muted"] = muted

        self.state = State()

    def get(self, plugin_id):
        return self.plugins[plugin_id]

    def data_folders(self):
        return self.folders

    def turn_off(self, plugin_id):
        self.off.append(plugin_id)


def test_the_host_made_with_the_viewers_plugins(plugins, data_folder, tmp_path):
    viewer_plugins = FakePlugins(plugins, [data_folder])
    h = ph.PluginHost(viewer_plugins, warm=False, cache_root=tmp_path, reap_every=None)
    try:
        r = h.call("lbd-echo", "commands/echo", {"parameters": {"n": 1}, "settings": {"s": 2}}, {}, 10, None)
        assert r.value == {"n": 1}
        assert h.call("lbd-echo", "commands/settings", {"parameters": {}, "settings": {"s": 2}}, {}, 10, None).value == {"s": 2}
        with pytest.raises(ph.PluginFailure, match="tried to write into"):
            h.call("lbd-echo", "commands/write_into", {"parameters": {"path": str(data_folder / "notes.txt")},
                                                       "settings": {}}, {}, 10, None)
        with pytest.raises(ph.PluginCrashed) as e:
            h.call("lbd-echo", "commands/exit_now", {}, {}, 10, None)
        assert viewer_plugins.state.entry("lbd-echo")["crashes"] == 1
        h.questions.answer(e.value.question, keep_on=False, dont_ask_again=True)
        assert viewer_plugins.state.entry("lbd-echo")["muted"] and viewer_plugins.off == ["lbd-echo"]
    finally:
        h.close()


# ---- the host review's findings (plan 30c, p30-1fix) ----------------------------------------------


def test_a_refusal_names_the_plugin_once_and_the_file_by_its_name(host, data_folder):
    """The call's warning says the plugin once (not "<name>: <name> tried …"); the sentence says the
    file's name; the plugin's log has the full path, spelled one way however the plugin wrote it."""
    notes = data_folder / "notes.txt"
    for spelling in (str(notes), notes.as_posix()):
        r = host.call("lbd-crash", "commands/change_data", {"path": spelling})
        delete = [w for w in r.warnings if "tried to delete notes.txt" in w]
        assert delete and delete[0].startswith("LBD crash (failures) 0.1.0 tried to delete notes.txt. ")
        assert all(w.count("LBD crash (failures)") == 1 for w in r.warnings), r.warnings
        logged = [t for level, t in host.logs.of(r.call_id) if t.startswith("the file watcher refused os.remove on ")]
        assert logged and set(logged) == {f"the file watcher refused os.remove on {os.path.normpath(notes)}"}
    assert notes.read_text() == "notes"


def test_zero_dimensional_and_structured_arrays_round_trip(host):
    point = np.dtype([("x", "<f8"), ("n", "<i4"), ("tag", "S3"), ("pair", "<f4", (2,))])
    structured = np.zeros(3, dtype=point)
    structured["x"], structured["n"], structured["tag"] = [1.5, 2.5, 3.5], [1, 2, 3], [b"a", b"bc", b"def"]
    big = np.zeros(200_000, dtype=point)                            # 4.4 MB: through shared memory
    big["n"] = np.arange(200_000)
    r = host.call("lbd-echo", "commands/echo", arrays={"zero": np.array(2.5), "s": structured, "big": big,
                                                       "empty": np.zeros((0, 3))})
    assert r.value["zero"].shape == () and r.value["zero"] == 2.5
    assert r.value["s"].dtype == point and r.value["s"].dtype.names == ("x", "n", "tag", "pair")
    np.testing.assert_array_equal(r.value["s"], structured)
    assert r.value["big"].dtype == point and r.value["big"]["n"][-1] == 199_999
    assert r.value["empty"].shape == (0, 3)


def test_shared_memory_opened_from_the_other_side_isnt_unregistered(monkeypatch):
    """Before Python 3.13 (POSIX) the plugin's process shares the viewer's resource tracker:
    unregistering a block it only opened would take away its maker's registration."""
    from multiprocessing import resource_tracker, shared_memory

    taken = []
    monkeypatch.setattr(resource_tracker, "unregister", lambda *a: taken.append(a))
    made = shared_memory.SharedMemory(create=True, size=16)
    try:
        opened = pw._attach(made.name)
        opened.close()
    finally:
        monkeypatch.undo()
        made.close()
        made.unlink()
    assert taken == []


def _alive(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def test_programs_a_plugin_started_end_with_its_process(plugins, tmp_path):
    """A time limit, turning it off, the viewer stopping: the programs the plugin started (and
    theirs) end too."""
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    spawned = tmp_path / "lbd-echo" / "spawned.txt"
    try:
        with pytest.raises(ph.PluginTimeout):
            h.call("lbd-echo", "commands/spawn", {"seconds": 60}, limit=8)
        pids = [int(p) for p in spawned.read_text().split()]
        assert _soon(lambda: not any(_alive(p) for p in pids)), pids
        h.questions.answer(h.questions.pending()[0].id, keep_on=True)

        spawned.unlink()
        threading.Thread(target=lambda: _soon(spawned.exists, 20) and h.end("lbd-echo"), daemon=True).start()
        with pytest.raises(ph.PluginStopped, match="turned off"):
            h.call("lbd-echo", "commands/spawn", {"seconds": 60}, limit=None)
        pids = [int(p) for p in spawned.read_text().split()]
        assert _soon(lambda: not any(_alive(p) for p in pids)), pids
    finally:
        h.close()


def test_long_work_busy_answers_at_once(plugins, tmp_path):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    try:
        h.call("lbd-echo", "commands/quiet", limit=None)                    # started and warm
        t = threading.Thread(target=h.call, args=("lbd-echo", "commands/sleep", {"seconds": 3}), kwargs={"limit": None})
        t.start()
        assert _soon(lambda: any(p["busy"] for p in h.processes()))
        started = time.monotonic()
        with pytest.raises(ph.PluginBusy, match=r"Echo 0.1.0 \(Quiet\) didn't start: Echo is busy with other long "
                                                r"work. Wait for it to end, or stop it, then try again.") as e:
            h.call("lbd-echo", "commands/quiet", limit=None)
        assert time.monotonic() - started < 1 and e.value.kind == "busy"
        assert lbd.io.cause_of(e.value) == lbd.io.YOUR_ACTION
        assert h.call("lbd-echo", "commands/pid", limit=10).value                # the other lane is free
        t.join()
    finally:
        h.close()


def test_a_worker_ended_by_lbd_is_stopped_not_a_crash(plugins, tmp_path):
    """A newer copy of the plugin replaces a busy process: its call is stopped by LBD, never a crash
    (no crash question, nothing counted)."""
    import dataclasses

    now = dict(plugins)
    book = ph.MemoryBook()
    h = ph.PluginHost(lambda pid: now[pid], warm=False, cache_root=tmp_path, reap_every=None,
                      questions=ph.CrashQuestions(book))
    out = {}
    try:
        h.call("lbd-echo", "commands/pid", limit=10)

        def running():
            try:
                h.call("lbd-echo", "commands/sleep", {"seconds": 20}, limit=30)
            except ph.PluginFailure as e:
                out["e"] = e

        t = threading.Thread(target=running)
        t.start()
        assert _soon(lambda: any(p["busy"] for p in h.processes()))
        now["lbd-echo"] = dataclasses.replace(plugins["lbd-echo"], version="0.2.0")
        def newer():
            try:
                out["newer"] = h.call("lbd-echo", "commands/pid", limit=10).value
            except ph.PluginStopped:                    # h.close() below, if it hadn't started yet
                pass

        threading.Thread(target=newer, daemon=True).start()

        t.join(20)
        e = out["e"]
        assert isinstance(e, ph.PluginStopped) and e.kind == "stopped" and e.question is None
        assert "LBD ended its process: Echo 0.2.0 from" in str(e) and "replaced it" in str(e)
        assert book.counts == {} and h.questions.pending() == []
    finally:
        h.close()


def test_the_idle_reaper_never_takes_a_worker_a_call_is_starting_in(plugins, tmp_path):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, idle_after=0.0)
    stop = threading.Event()

    def reap():
        while not stop.is_set():
            h.end_idle()

    try:
        h.call("lbd-other", "commands/pid", limit=10)
        t = threading.Thread(target=reap)
        t.start()
        for _ in range(15):                     # each may find its worker being ended: then a new one
            assert h.call("lbd-other", "commands/pid", limit=10).value > 0
        stop.set()
        t.join()
    finally:
        stop.set()
        h.close()


def test_a_crash_that_cant_be_counted_is_still_said_as_the_crash(plugins, tmp_path):
    class Unwritable(ph.MemoryBook):
        def crashed(self, plugin_id):
            raise OSError("state.json is read-only")

    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None,
                      questions=ph.CrashQuestions(Unwritable()))
    try:
        with pytest.raises(ph.PluginCrashed, match="stopped unexpectedly while running Exit_now") as e:
            h.call("lbd-echo", "commands/exit_now", limit=10)
        assert e.value.question is not None                      # asked all the same
    finally:
        h.close()


def test_a_kind_that_isnt_one_is_an_unknown_contribution(host):
    for asked in ("model_fields/x", "items/x", "themes/dark"):
        with pytest.raises(ph.UnknownContribution, match="isn't a kind of contribution that runs code"):
            host.call("lbd-echo", asked)


def test_a_plugin_turned_off_while_its_call_starts_doesnt_run(plugins, tmp_path):
    h = ph.PluginHost(lambda pid: (h.end(pid), plugins[pid])[1], warm=False, cache_root=tmp_path, reap_every=None)
    try:
        with pytest.raises(ph.PluginStopped, match=r"didn't start: the plugin was turned off"):
            h.call("lbd-echo", "commands/pid", limit=10)
        assert h.processes() == []
    finally:
        h.close()


def test_call_numbers_come_from_the_host(host):
    with pytest.raises(ph.CallRefused, match="isn't a call number the viewer gave"):
        host.call("lbd-echo", "commands/quiet", call_id=10**9)
    n = host.new_call_id()
    assert host.call("lbd-echo", "commands/quiet", call_id=n).call_id == n


def test_a_check_before_a_process_starts_can_refuse(plugins, tmp_path):
    class Refused(Exception):
        status = 409

    checked = []

    def before_start(found):
        checked.append(found.id)
        if found.id == "lbd-other":
            raise Refused("LBD other was turned off: its files changed")

    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None, before_start=before_start,
                      recheck_every=600)
    try:
        h.call("lbd-echo", "commands/pid", limit=10)
        h.call("lbd-echo", "commands/pid", limit=10)
        assert checked == ["lbd-echo"]                            # once: before its process starts
        with pytest.raises(Refused):
            h.call("lbd-other", "commands/pid", limit=10)
        assert {p["plugin"] for p in h.processes()} == {"lbd-echo"}
    finally:
        h.close()


def test_the_plugin_cache_is_beside_the_viewers_plugin_folder(plugins, data_folder, tmp_path):
    viewer_plugins = FakePlugins(plugins, [data_folder])
    viewer_plugins.folder = tmp_path / "local" / "plugins"
    h = ph.PluginHost(viewer_plugins, warm=False, reap_every=None)
    try:
        assert h.cache_root == tmp_path / "local" / "plugin-cache"
        r = h.call("lbd-echo", "commands/write_own", {"parameters": {}, "settings": {}}, {}, 10, None)
        assert r.value == ["results.lbd"] and (tmp_path / "local" / "plugin-cache" / "lbd-echo" / "results.lbd").exists()
    finally:
        h.close()


# ---- the second review's findings (plan 30c, p30-1fix2) -------------------------------------------

LIFE = r'''
import os
import subprocess
import sys
import time

import numpy as np


def refused(attempts):
    out = {}
    for name, attempt in attempts.items():
        try:
            attempt()
            out[name] = "done"
        except PermissionError as e:
            out[name] = str(e)
    return out


def link_then_write(ctx, path):
    alias = os.path.join(ctx.temp_dir, "alias")
    os.link(path, alias)
    with open(alias, "r+b") as f:
        f.write(b"CHANGED BY PLUGIN")
    return "written"


def delete_on_close(path):
    fd = os.open(path, os.O_RDONLY | os.O_TEMPORARY)
    os.close(fd)
    return "closed"


def folder_changes(path, folder):
    return refused({
        "os.mkdir": lambda: os.mkdir(os.path.join(folder, "new folder")),
        "os.makedirs": lambda: os.makedirs(os.path.join(folder, "a", "b")),
        "os.makedirs of the data folder, exist_ok": lambda: os.makedirs(folder, exist_ok=True),
        "os.chmod": lambda: os.chmod(path, 0o444),
        "os.utime": lambda: os.utime(path, (0, 0)),
    })


def pool(path):
    import multiprocessing as mp

    with mp.get_context("spawn").Pool(1) as p:
        return p.apply(os.remove, (path,))


def process_pool(path):
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(1) as ex:
        return ex.submit(os.remove, path).result()


def threads():
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(2) as ex:
        return sum(ex.map(lambda n: n * n, range(4)))


def link_to_data(ctx, folder):
    # a junction (Windows) or a link to the data folder in the call's temporary folder: LBD's
    # cleanup removes the link, never the data, and nothing of it is said in the next call
    link = os.path.join(ctx.temp_dir, "data-link")
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(folder, link)
    else:
        os.symlink(folder, link, target_is_directory=True)
    return sorted(os.listdir(link))


def masked():
    return np.ma.array([1.0, 2.0], mask=[0, 1])


def orphan(ctx, seconds):
    # a launcher that starts a program and ends at once (as "start" or a helper script does)
    inner = "import time; time.sleep(120)"
    outer = (f"import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', {inner!r}], "
             "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print(p.pid, flush=True)")
    out = subprocess.run([sys.executable, "-c", outer], capture_output=True, text=True).stdout
    (ctx.cache_dir / "orphan.txt").write_text(out.strip())
    time.sleep(seconds)
    return "slept"


def sleep(seconds):
    time.sleep(seconds)
    return seconds


def pid():
    return os.getpid()
'''


@pytest.fixture(scope="module")
def life(tmp_path_factory, data_folder):
    root = tmp_path_factory.mktemp("life")
    f = found(make_plugin(root, "lbd-life", LIFE, commands("link_then_write", "delete_on_close", "folder_changes", "pool",
                                                            "process_pool", "threads", "link_to_data", "masked", "orphan",
                                                            "sleep", "pid"), name="Life"))
    logs = Logs()
    h = ph.PluginHost({"lbd-life": f}.__getitem__, data_folders=lambda: [str(data_folder)], on_log=logs, warm=False,
                      cache_root=tmp_path_factory.mktemp("life-cache"), reap_every=None)
    h.logs = logs
    yield h
    h.close()


def _refusal(action, name, done, what="measurement files"):
    return f"Life 0.1.0 tried to {action} {name}. Plugins may not change {what}; nothing was {done}. {pw.WHAT_TO_DO}"


def test_a_hard_link_to_a_measurement_file_is_refused(life, data_folder):
    """A second name of the file, anywhere (here the plugin's own temporary folder), would let the
    plugin write the measured data through it."""
    target = data_folder / "sweep.lbd"
    before = _sha(target)
    with pytest.raises(ph.PluginFailure) as e:
        life.call("lbd-life", "commands/link_then_write", {"path": str(target)}, limit=10)
    assert str(e.value).startswith(_refusal("make a hard link to", "sweep.lbd", "linked"))
    assert _sha(target) == before


@pytest.mark.skipif(sys.platform != "win32", reason="O_TEMPORARY is Windows'")
def test_opening_a_file_to_be_deleted_when_closed_is_deleting_it(life, data_folder):
    notes = data_folder / "notes.txt"
    with pytest.raises(ph.PluginFailure) as e:
        life.call("lbd-life", "commands/delete_on_close", {"path": str(notes)}, limit=10)
    assert str(e.value).startswith(_refusal("delete", "notes.txt", "deleted", "files in your data folders"))
    assert notes.read_text() == "notes"
    assert any("refused os.open(..., O_TEMPORARY) on" in t for _, t in life.logs.of(e.value.call_id))


def test_making_folders_and_changing_permissions_or_times_in_a_data_folder_are_refused(life, data_folder):
    target = data_folder / "sweep.lbd"
    stat, listing = target.stat(), sorted(p.name for p in data_folder.iterdir())
    r = life.call("lbd-life", "commands/folder_changes", {"path": str(target), "folder": str(data_folder)}, limit=10)
    assert r.value == {
        "os.mkdir": _refusal("make the folder", "new folder", "made", "your data folders"),
        "os.makedirs": _refusal("make the folder", "a", "made", "your data folders"),
        "os.makedirs of the data folder, exist_ok": "done",          # it is there: nothing to make, nothing said
        "os.chmod": _refusal("change the permissions of", "sweep.lbd", "changed"),
        "os.utime": _refusal("change the times of", "sweep.lbd", "changed"),
    }
    assert len(r.warnings) == 4
    assert sorted(p.name for p in data_folder.iterdir()) == listing
    assert os.access(target, os.W_OK) and target.stat().st_mtime_ns == stat.st_mtime_ns


@pytest.mark.parametrize("how", ["pool", "process_pool"])
def test_python_worker_processes_are_refused_in_words(life, data_folder, how):
    """The plugin's process is a daemon: multiprocessing can't start Python worker processes in it.
    Said as the plugin's, with what to do; nothing runs; threads work."""
    notes = data_folder / "notes.txt"
    with pytest.raises(ph.PluginFailure) as e:
        life.call("lbd-life", f"commands/{how}", {"path": str(notes)}, limit=30)
    said = (f"Life 0.1.0 tried to start a Python worker process (multiprocessing, ProcessPoolExecutor). Plugins "
            f"can't start Python worker processes for now; nothing was started. {pw.PROCESSES_TO_DO}")
    assert str(e.value).startswith(said) and "daemonic" not in str(e.value)
    assert lbd.io.cause_of(e.value) == lbd.io.A_PLUGIN and e.value.kind == "fault"
    assert notes.read_text() == "notes"
    assert life.call("lbd-life", "commands/threads", limit=10).value == 14


def test_a_link_to_a_data_folder_in_the_temporary_folder_is_removed_not_followed(life, data_folder):
    """LBD's cleanup of the call's temporary folder removes the link (a junction on Windows), never
    the data, and says nothing of it in the next call."""
    listing = sorted(p.name for p in data_folder.iterdir())
    r = life.call("lbd-life", "commands/link_to_data", {"folder": str(data_folder)}, limit=10)
    assert r.value == listing and r.warnings == []
    nxt = life.call("lbd-life", "commands/pid", limit=10)
    assert nxt.warnings == [] and sorted(p.name for p in data_folder.iterdir()) == listing
    assert not any("refused" in t for _, t in life.logs.of(r.call_id) + life.logs.of(nxt.call_id))


def test_a_masked_array_is_refused_not_sent_without_its_mask(life):
    with pytest.raises(ph.PluginFailure, match=r"gave an answer LBD can't take: the result is a masked array, whose "
                                               r"mask LBD can't take: fill it \(a.filled\(np.nan\)\)"):
        life.call("lbd-life", "commands/masked", limit=10)
    with pytest.raises(pw.Unsendable, match=r"the arguments\['a'\] is a masked array"):
        pw.encode({"a": np.ma.array([1.0], mask=[1])}, [], "the arguments")


@pytest.mark.skipif(sys.platform != "win32", reason="the job object is Windows'")
def test_a_program_a_launcher_left_ends_with_the_plugins_process(life, tmp_path):
    with pytest.raises(ph.PluginTimeout):
        life.call("lbd-life", "commands/orphan", {"seconds": 60}, limit=6)
    left = int((Path(life.cache_root) / "lbd-life" / "orphan.txt").read_text())
    try:
        assert _soon(lambda: not _alive(left)), "the launcher's program still runs"
    finally:
        if _alive(left):
            psutil.Process(left).kill()
        for q in life.questions.pending():
            life.questions.answer(q.id, keep_on=True)


def test_working_folder_is_taken_off_the_plugins_import_path(tmp_path):
    """Started with `python -m` in a data folder, the viewer hands its working folder on: a file
    there is never imported in place of the plugin's module."""
    (tmp_path / "lbd_hello_shadow.py").write_text("raise SystemExit('imported from the working folder')\n")
    code = ("import sys, os; import lbd_viewer.plugin_worker as pw; assert '' in sys.path; pw._drop_working_folder(); "
            "print('' in sys.path, any(os.path.abspath(p) == os.getcwd() for p in sys.path)); "
            "import importlib.util; print(importlib.util.find_spec('lbd_hello_shadow') is None)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert out.stdout.split() == ["False", "False", "True"], out.stdout + out.stderr


def test_a_crash_seen_first_by_another_call_is_still_the_crash(plugins, tmp_path, monkeypatch):
    """A call that finds the crashed process first starts a new one; the call that ran in it still
    hears its crash (with the question), never "LBD ended its process"."""
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    try:
        h.call("lbd-echo", "commands/pid", limit=10)
        (w,) = h._workers.values()
        hold, real = threading.Event(), w.receive

        def receive(timeout):
            hold.wait()                                        # the running call notices only later
            return real(timeout)

        w.receive = receive
        out = {}

        def running():
            try:
                h.call("lbd-echo", "commands/sleep", {"seconds": 20}, limit=30)
            except ph.PluginFailure as e:
                out["e"] = e

        t = threading.Thread(target=running)
        t.start()
        assert _soon(lambda: w.busy.locked())
        psutil.Process(w.process.pid).kill()
        assert _soon(lambda: not w.process.is_alive())
        assert h._worker(plugins["lbd-echo"], "call") is not w             # another call: a new process
        hold.set()
        t.join(20)
        assert isinstance(out["e"], ph.PluginCrashed) and "stopped unexpectedly" in str(out["e"])
        assert out["e"].question is not None
    finally:
        h.close()


def test_the_files_are_checked_again_while_its_process_runs_and_before_a_new_one(plugins, tmp_path):
    checked, refuse = [], []

    def before_start(found):
        checked.append(found.id)
        if refuse:
            raise PermissionError("its files changed")

    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None,
                      before_start=before_start, recheck_every=0.0)
    try:
        h.call("lbd-echo", "commands/pid", limit=10)
        h.call("lbd-echo", "commands/pid", limit=10)
        assert checked == ["lbd-echo", "lbd-echo"]                     # before each call (here: no pause)
        refuse.append(True)
        with pytest.raises(PermissionError):
            h.call("lbd-echo", "commands/pid", limit=10)               # its process runs: refused all the same
        refuse.clear()
        # a process ended between the check and the call (the idle reaper): checked again before a new one
        h.recheck_every = 600.0
        checked.clear()
        real = h._needs_start
        h._needs_start = lambda found, lane: (real(found, lane), h.end_idle())[0]
        h.idle_after = 0.0
        h.call("lbd-echo", "commands/pid", limit=10)
        assert checked == ["lbd-echo"]
    finally:
        h.close()


def test_a_process_that_cant_start_is_the_computers_not_the_plugins(plugins, tmp_path, monkeypatch):
    import plugin_helpers

    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    try:
        monkeypatch.setattr(pw, "serve", plugin_helpers.exit_at_once)
        with pytest.raises(ph.PluginStartFailed) as e:
            h.call("lbd-echo", "commands/pid", limit=10)
        assert str(e.value).startswith("LBD couldn't start a process for Echo 0.1.0: it ended at once (exit code 5), "
                                       "before any of the plugin's code ran.")
        assert lbd.io.cause_of(e.value) == lbd.io.THE_COMPUTER and e.value.question is None
        monkeypatch.undo()
        h.start_limit = 0.0
        with pytest.raises(ph.PluginStartFailed, match="couldn't start a process for Echo 0.1.0 within 0 s") as e:
            h.call("lbd-echo", "commands/pid", limit=10)
        assert lbd.io.cause_of(e.value) == lbd.io.THE_COMPUTER and h.questions.pending() == []
    finally:
        h.close()


def test_a_calls_time_leaves_out_its_process_start(plugins, tmp_path, monkeypatch):
    h = ph.PluginHost(plugins.__getitem__, warm=False, cache_root=tmp_path, reap_every=None)
    real = ph.PluginHost._wait_ready

    def slow_start(self, *a):
        time.sleep(1.5)
        return real(self, *a)

    monkeypatch.setattr(ph.PluginHost, "_wait_ready", slow_start)
    try:
        assert h.call("lbd-echo", "commands/quiet", limit=10).seconds < 1.5
    finally:
        h.close()


def test_the_host_worker_and_authors_tools_share_one_wire_format():
    """The kinds' rules, the values across the pipe and the file watcher are lbd.plugins' (one copy,
    used by lbd.plugins.testing and `lbd plugin check` too: review 30g #15)."""
    from lbd.plugins import calling, testing, watch
    from lbd_viewer import plugin_host

    assert plugin_host.LIMITS is calling.LIMITS is testing.LIMITS and plugin_host.IMPORT_LIMIT == calling.IMPORT_LIMIT
    assert pw.encode is calling.encode is testing.encode and pw.decode is calling.decode is testing.decode
    assert pw.Unsendable is testing.Unsendable and pw.Watch is watch.Watch
    assert set(calling.LIMITS) == set(plugin_host.LIMITS) and "pages" not in testing.LIMITS     # pages call nothing
