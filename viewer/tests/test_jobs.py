"""The one jobs system (jobs.py, plan 30 step 0d): long work in the background with progress, Stop
that keeps what is finished, a result per item, several jobs at once, and the list served at
/api/jobs with each change told to the pages by the long poll."""

import threading

from lbd_viewer.jobs import Cancelled, Jobs


def gated(gate: threading.Event, done: list):
    """Work that finishes its items one by one, each after the gate opens once."""
    def work(job):
        for k, item in enumerate(job.items):
            job.item_started(k)
            job.step(k / len(job.items), f"doing {item.name}")
            assert gate.wait(10)
            gate.clear()
            job.item_done(k, item.name.upper())
            done.append(item.name)
    return work


def wait_until(test, timeout=10.0):
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if test():
            return
        time.sleep(0.01)
    raise AssertionError("not reached in time")


def test_a_job_runs_in_the_background_and_ends_done():
    js = Jobs()
    job = js.start("Make things", "LBD", ["a", "b"], lambda job: job.each(lambda item: item.name * 2))
    info = js.wait(job.id)
    assert info["state"] == "done" and info["fraction"] == 1.0 and info["owner"] == "LBD"
    assert [i["state"] for i in info["items"]] == ["done", "done"]
    assert job.results == {"a": "aa", "b": "bb"}


def test_stop_keeps_the_finished_items():
    js, gate, done = Jobs(), threading.Event(), []
    job = js.start("Three files", "LBD", ["one", "two", "three"], gated(gate, done))
    gate.set()
    wait_until(lambda: done == ["one"] and job.items[1].state == "running")
    assert js.stop(job.id)
    gate.set()                                   # "two" finishes; the next step sees Stop
    info = js.wait(job.id)
    assert info["state"] == "stopped" and info["stopping"]
    assert [i["state"] for i in info["items"]] == ["done", "done", "stopped"]
    assert job.results == {"one": "ONE", "two": "TWO"}
    assert not js.stop(job.id)                   # ended: nothing to stop


def test_two_jobs_at_once():
    js = Jobs()
    gates, done = [threading.Event(), threading.Event()], [[], []]
    a = js.start("A", "LBD", ["a1"], gated(gates[0], done[0]))
    b = js.start("B", "a-plugin", ["b1"], gated(gates[1], done[1]))
    wait_until(lambda: a.text == "doing a1" and b.text == "doing b1")
    assert [j["state"] for j in js.list()] == ["running", "running"]
    gates[1].set()
    assert js.wait(b.id)["state"] == "done"
    assert js.get(a.id).state == "running"      # the other goes on
    gates[0].set()
    assert js.wait(a.id)["state"] == "done"
    assert [(j["title"], j["owner"]) for j in js.list()] == [("A", "LBD"), ("B", "a-plugin")]


def test_a_failing_item_is_said_and_the_others_go_on():
    def fn(item):
        if item.name == "bad":
            raise ValueError("bad can't be read: it is not an LBD file")
        return 1

    js = Jobs()
    job = js.start("Read", "LBD", ["ok", "bad", "ok too"], lambda job: job.each(fn))
    info = js.wait(job.id)
    assert info["state"] == "done"
    assert [(i["state"], i["error"]) for i in info["items"]] == [
        ("done", None), ("failed", "bad can't be read: it is not an LBD file"), ("done", None)]


def test_failing_work_says_why():
    def work(job):
        job.item_started(0)
        raise OSError("the disk is full")

    js = Jobs()
    info = js.wait(js.start("Write", "LBD", ["x", "y"], work).id)
    assert info["state"] == "failed" and info["error"] == "the disk is full"
    assert [(i["state"], i["error"]) for i in info["items"]] == [("failed", "the disk is full"), ("stopped", None)]


def test_a_bug_is_named_as_one():
    js = Jobs()
    info = js.wait(js.start("Bug", "LBD", [], lambda job: {}["missing"]).id)
    assert info["state"] == "failed" and info["error"] == "KeyError: 'missing'"


def test_step_raises_cancelled_after_stop():
    js, seen = Jobs(), []
    started = threading.Event()

    def work(job):
        started.set()
        while True:
            try:
                job.step(0.5)
            except Cancelled:
                seen.append("cancelled")
                raise

    job = js.start("Loop", "LBD", [], work)
    assert started.wait(10)
    js.stop(job.id)
    assert js.wait(job.id)["state"] == "stopped" and seen == ["cancelled"]


def test_each_change_raises_the_revision_and_ended_jobs_are_forgotten():
    told = []
    js = Jobs(on_change=told.append, keep_done=-1.0)
    job = js.start("Two", "LBD", ["a", "b"], lambda job: job.each(lambda item: None))
    js.wait(job.id)
    # started, a done, b done, ended
    assert sorted(told) == [1, 2, 3, 4] and js.revision == 4
    assert js.list() == []                       # kept for keep_done seconds only


def test_a_broken_listener_doesnt_break_the_work():
    def deaf(revision):
        raise RuntimeError("the page list is closed")

    js = Jobs(on_change=deaf)
    assert js.wait(js.start("Quiet", "LBD", ["a"], lambda job: job.each(lambda i: 1)).id)["state"] == "done"


# ---- over HTTP ----

def test_api_lists_and_stops_jobs(client):
    js = client.app.state.lbd.jobs
    gate, done = threading.Event(), []
    job = js.start("Slow", "LBD", ["a", "b"], gated(gate, done))
    wait_until(lambda: job.text == "doing a")
    out = client.get("/api/jobs").json()
    assert out["revision"] == js.revision
    (listed,) = out["jobs"]
    assert listed["id"] == job.id and listed["title"] == "Slow" and listed["state"] == "running"
    assert listed["items"] == [{"name": "a", "state": "running", "error": None},
                               {"name": "b", "state": "waiting", "error": None}]
    assert client.post("/api/jobs/stop", json={"job": job.id}).json() == {"ok": True}
    gate.set()
    assert js.wait(job.id)["state"] == "stopped"
    r = client.post("/api/jobs/stop", json={"job": job.id})
    assert r.status_code == 404 and "isn't running any more" in r.json()["detail"]
    assert client.post("/api/jobs/stop", json={"job": "nope"}).status_code == 404


def test_the_pages_are_told_by_the_long_poll(client):
    page = client.post("/api/pages").json()["page"]
    client.get(f"/api/pages/{page}/next", params={"wait": 0}).raise_for_status()
    js = client.app.state.lbd.jobs
    job = js.start("Quick", "LBD", ["a", "b", "c"], lambda job: job.each(lambda i: None))
    js.wait(job.id)
    after, events = 0, []
    while True:
        command = client.get(f"/api/pages/{page}/next", params={"wait": 0, "after": after}).json()
        if not command:
            break
        after = command["id"]
        if command["kind"] == "event":
            events.append(command["data"])
    # only the newest "jobs_changed" is still queued: the queue doesn't grow while jobs run
    assert events == [{"event": "jobs_changed", "revision": js.revision}]

