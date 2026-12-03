"""Workers report progress and can be stopped, and long work has a lane of its own (workers.py,
plan 30 step 0d2): drawing never waits behind long work. A job runs its long work there."""

import threading
import time

import pytest

from lbd_viewer import workers
from lbd_viewer.jobs import Cancelled, Jobs


# ---- tasks (top level: they are pickled by name and run in the worker) ----

def counting(n):
    for k in range(1, n + 1):
        workers.progress(k / n, f"step {k} of {n}")
    return n


def reporting_forever():
    k = 0
    while True:
        k += 1
        workers.progress(None, f"round {k}")
        time.sleep(0.02)


def busy(seconds):
    """Long work that reports how far it is."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        workers.progress(1 - (end - time.monotonic()) / seconds)
        time.sleep(0.05)
    return "long work done"


def silent(seconds):
    time.sleep(seconds)
    return seconds


def add(a, b):
    return a + b


@pytest.fixture(scope="module")
def pool():
    p = workers.Pool(size=1, warm=False)
    p.start()
    yield p
    p.close()


@pytest.fixture(scope="module")
def lanes():
    """The shared lanes, made of workers without matplotlib (warming isn't tested here)."""
    made = {"pool": workers.Pool(workers.LANES["draw"], warm=False), "long": workers.Pool(workers.LANES["long"], warm=False)}
    kept = dict(workers._shared)
    workers._shared.clear()
    workers._shared.update(made)
    for p in made.values():
        p.start()
        ready = [threading.Thread(target=lambda p=p: p.run(add, 0, 0, limit=60)) for _ in range(p.size)]
        for t in ready:                          # every worker started and answering
            t.start()
        for t in ready:
            t.join()
    yield made
    workers.close_shared()
    workers._shared.update(kept)


def test_progress_arrives_while_the_task_runs(pool):
    heard = []
    r = pool.run(counting, 4, limit=30, on_progress=lambda f, text: heard.append((f, text)))
    assert r.value == 4
    assert heard == [(0.25, "step 1 of 4"), (0.5, "step 2 of 4"), (0.75, "step 3 of 4"), (1.0, "step 4 of 4")]
    assert pool.run(counting, 2, limit=30).value == 2         # reports nobody listens to are fine


def test_progress_outside_a_worker_does_nothing():
    assert counting(3) == 3


def test_stop_ends_a_reporting_task_and_keeps_its_worker(pool):
    before = pool.replaced
    asked = threading.Event()
    threading.Timer(0.3, asked.set).start()
    t0 = time.monotonic()
    with pytest.raises(workers.TaskStopped, match="counting rounds was stopped"):
        pool.run(reporting_forever, limit=None, what="counting rounds", stop=asked.is_set)
    assert time.monotonic() - t0 < 5
    assert pool.replaced == before                              # it stopped at its next report
    assert pool.run(add, 1, 2, limit=30).value == 3


def test_a_task_that_doesnt_report_is_ended_after_a_while(pool, monkeypatch):
    monkeypatch.setattr(workers, "END_WAIT", 0.5)
    before = pool.replaced
    asked = threading.Event()
    threading.Timer(0.3, asked.set).start()
    with pytest.raises(workers.TaskStopped):
        pool.run(silent, 60, limit=None, stop=asked.is_set)
    assert pool.replaced == before + 1
    assert pool.run(add, 2, 2, limit=30).value == 4


def test_a_listener_that_raises_stops_the_task(pool):
    def stopped_job(f, text):
        raise Cancelled()

    with pytest.raises(Cancelled):
        pool.run(reporting_forever, limit=None, on_progress=stopped_job)
    assert pool.run(add, 3, 3, limit=30).value == 6


def test_drawing_is_not_blocked_by_long_work(lanes):
    long = workers.shared("long")
    assert long is lanes["long"] and workers.shared() is lanes["pool"]
    running = [threading.Thread(target=lambda: long.run(busy, 3, limit=None))]         # the long lane is full
    for t in running:
        t.start()
    time.sleep(0.5)
    t0 = time.monotonic()
    answers = []
    draws = [threading.Thread(target=lambda: answers.append(workers.shared().run(add, 1, 1, limit=30).value))
             for _ in range(workers.LANES["draw"])]
    for t in draws:
        t.start()
    for t in draws:
        t.join()
    assert answers == [2] * workers.LANES["draw"]
    assert time.monotonic() - t0 < 2.5                          # every drawing worker was free
    for t in running:
        t.join()


def test_an_unknown_lane_is_refused():
    with pytest.raises(ValueError, match="no worker lane 'fast'"):
        workers.shared("fast")


def test_a_job_runs_long_work_in_its_lane(lanes):
    js = Jobs()
    heard = []

    def work(job):
        r = job.in_worker(counting, 5, what="counting")
        heard.append((job.fraction, job.text))
        return r.value

    info = js.wait(js.start("Count", "LBD", [], work).id)
    assert info["state"] == "done" and heard == [(1.0, "step 5 of 5")]


def test_stop_reaches_a_jobs_work_in_the_worker(lanes):
    js = Jobs()
    job = js.start("Rounds", "LBD", ["only"], lambda job: job.in_worker(reporting_forever, what="rounds"))
    end = time.monotonic() + 10
    while not job.text and time.monotonic() < end:
        time.sleep(0.02)
    assert job.text.startswith("round ")
    js.stop(job.id)
    info = js.wait(job.id)
    assert info["state"] == "stopped" and [i["state"] for i in info["items"]] == ["stopped"]
    assert lanes["long"].run(add, 1, 1, limit=30).value == 2   # the lane answers again
