"""The pool of worker processes (workers.py, plan 23 decision 7): a task past its limit is stopped
and its worker replaced, the pool keeps answering, a crash and the task's own errors are reported."""

import os
import threading
import time
import warnings

import pytest

import lbd
from lbd_viewer import workers


# ---- tasks (top level: they are pickled by name and run in the worker) ----

def add(a, b):
    return a + b


def pid():
    return os.getpid()


def sleep(seconds):
    time.sleep(seconds)
    return seconds


def fail(text):
    raise ValueError(text)


def crash(code):
    os._exit(code)


def warn(text):
    warnings.warn(text, lbd.LBDWarning)
    return "drawn"


class Odd(Exception):
    """An exception that can't be rebuilt from its args (pickles, but doesn't unpickle)."""

    def __init__(self, a, b):
        super().__init__(f"{a} and {b}")


def odd():
    raise Odd(1, 2)


def unpicklable():
    return threading.Lock()


@pytest.fixture(scope="module")
def pool():
    p = workers.Pool(size=2, warm=False)      # warming (matplotlib) isn't what these tests are about
    p.start()
    yield p
    p.close()


def test_runs_a_task_in_another_process(pool):
    assert pool.run(add, 2, 3, limit=30).value == 5
    assert pool.run(pid, limit=30).value != os.getpid()


def test_a_slow_task_is_stopped_and_the_pool_still_answers(pool):
    before = pool.replaced
    t0 = time.monotonic()
    with pytest.raises(workers.TaskTimeout, match="took longer than 1 s"):
        pool.run(sleep, 60, limit=1, what="drawing the figure")
    assert time.monotonic() - t0 < 15
    assert pool.replaced == before + 1
    # both workers answer again (the stopped one was replaced)
    results = []
    threads = [threading.Thread(target=lambda: results.append(pool.run(sleep, 0.2, limit=30).value)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [0.2] * 4


def test_other_tasks_run_while_one_is_slow(pool):
    slow = threading.Thread(target=lambda: pool.run(sleep, 3, limit=30))
    slow.start()
    time.sleep(0.3)
    t0 = time.monotonic()
    assert pool.run(add, 1, 1, limit=30).value == 2
    assert time.monotonic() - t0 < 2.5            # didn't wait for the slow one
    slow.join()


def test_a_crash_is_reported_and_the_worker_replaced(pool):
    with pytest.raises(workers.WorkerCrashed, match="exit code 3"):
        pool.run(crash, 3, limit=30, what="drawing")
    assert pool.run(add, 1, 2, limit=30).value == 3


def test_the_tasks_error_comes_back_as_itself(pool):
    with pytest.raises(ValueError, match="no such axis") as info:
        pool.run(fail, "no such axis", limit=30)
    assert any("in the worker process" in n for n in getattr(info.value, "__notes__", []))
    with pytest.raises(RuntimeError, match="Odd: 1 and 2"):
        pool.run(odd, limit=30)
    with pytest.raises(RuntimeError, match="couldn't be sent back"):
        pool.run(unpicklable, limit=30)
    assert pool.run(add, 2, 2, limit=30).value == 4


def test_warnings_come_back_with_the_value(pool):
    r = pool.run(warn, "ticks outside the range", limit=30)
    assert r.value == "drawn"
    assert r.warnings == [(lbd.LBDWarning, "ticks outside the range")]


def test_waiting_for_a_busy_pool_has_a_limit():
    p = workers.Pool(size=1, warm=False)
    try:
        p.start()
        busy = threading.Thread(target=lambda: p.run(sleep, 3, limit=30))
        busy.start()
        time.sleep(0.5)
        with pytest.raises(workers.PoolBusy):
            p.run(add, 1, 1, limit=0.5)
        busy.join()
        assert p.run(add, 1, 1, limit=30).value == 2
    finally:
        p.close()


def test_a_closed_pool_refuses():
    p = workers.Pool(size=1, warm=False)
    p.close()
    with pytest.raises(workers.WorkerError, match="stopping"):
        p.run(add, 1, 1, limit=1)


def backend():
    import sys

    import matplotlib

    return matplotlib.get_backend().lower(), "lbd.plot.render" in sys.modules


def test_a_warmed_worker_has_matplotlib_ready():
    p = workers.Pool(size=1)
    try:
        assert p.run(backend, limit=60).value == ("agg", True)
    finally:
        p.close()


def test_closing_with_end_busy_ends_a_running_task_at_once():
    """A plugin's drawing workers end when it is turned off or removed, a busy one too (plugin_draw.py);
    without `end_busy` a busy worker ends when its task hands it back."""
    p = workers.Pool(size=1, warm=False)
    failed = []

    def run():
        try:
            p.run(sleep, 60, limit=120)
        except workers.WorkerError as e:
            failed.append(e)

    p.start()
    thread = threading.Thread(target=run)
    thread.start()
    time.sleep(1.0)
    started = time.monotonic()
    p.close(end_busy=True)
    thread.join(30)
    assert not thread.is_alive() and time.monotonic() - started < 20
    assert isinstance(failed[0], workers.WorkerCrashed) and p.ended_busy


def test_a_task_no_longer_wanted_is_dropped_while_it_waits_but_never_once_started():
    """Plan 41, A1: a figure replaced by a newer one of the same page isn't drawn when it is still
    waiting for a worker; one already running finishes (stopping it would end its worker)."""
    p = workers.Pool(size=1, warm=False)
    asked = []                                            # how often the waiting task was asked whether it is wanted
    try:
        p.run(add, 0, 0, limit=60)                        # the only worker is there
        wanted, done = [True], {}
        first = threading.Thread(target=lambda: done.setdefault(
            "first", p.run(sleep, 3, limit=60, drop_if=lambda: not wanted[0]).value))
        first.start()
        while not p.busy:                                 # the first is running on it
            time.sleep(0.01)
        wanted[0] = False                                 # ... and is replaced: it runs on all the same
        # the second waits for the worker, and is replaced the third time it is asked
        done["second"] = _outcome(lambda: p.run(sleep, 0.1, limit=60, drop_if=lambda: asked.append(1) or len(asked) >= 3))
        assert done == {"second": "stopped"}              # dropped while the first still ran
        first.join(30)
        assert done["first"] == 3
        assert p.run(add, 1, 2, limit=60).value == 3      # the worker is still there, ready
    finally:
        p.close()


def _outcome(run):
    try:
        return run().value
    except workers.TaskStopped:
        return "stopped"
