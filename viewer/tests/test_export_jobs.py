"""Explore's Save as CSV runs as a job of the one jobs system (plan 30 step 0d.2): listed in
/api/jobs with progress and Stop, while the dialog keeps its own progress (/api/exports). The
large-file summary is not a job: its status stays on the page (/api/summaries)."""

import threading

from lbd_viewer import summaries
from test_export import CURVES, ask, open_view, sweep  # noqa: F401  (fixture)
from test_large_view import MAP, big, little_room  # noqa: F401  (fixture)


def slow_steps(monkeypatch, gate: threading.Event):
    """Writing waits at each step until `gate` opens (Stop is seen at the next step)."""
    monkeypatch.setattr("lbd.plot.tables.BLOCK_NUMBERS", 4)
    real = summaries.Job.step

    def slow(self, fraction):
        gate.wait(10)
        real(self, fraction)

    monkeypatch.setattr(summaries.Job, "step", slow)


def test_two_saves_at_once_are_two_jobs(client, sweep, monkeypatch):  # noqa: F811
    path, _ = sweep
    gate = threading.Event()
    slow_steps(monkeypatch, gate)
    sid = open_view(client, path, CURVES)
    one = ask(client, [sid], path=str(path.with_name("one.csv")))
    two = ask(client, [sid], path=str(path.with_name("two.csv")))
    listed = {j["id"]: j for j in client.get("/api/jobs").json()["jobs"]}
    assert set(listed) == {one["job"], two["job"]}
    for out in (one, two):
        j = listed[out["job"]]
        assert (j["title"], j["owner"], j["state"]) == ("Save as CSV", "LBD", "running")
        assert [i["name"] for i in j["items"]] == out["paths"]
    gate.set()
    ex = client.app.state.lbd.exports
    assert ex.wait(one["job"])["state"] == "done" and ex.wait(two["job"])["state"] == "done"
    ended = {j["id"]: j for j in client.get("/api/jobs").json()["jobs"]}
    assert [i["state"] for i in ended[one["job"]]["items"]] == ["done"]
    assert ended[one["job"]]["fraction"] == 1.0
    assert path.with_name("one.csv").exists() and path.with_name("two.csv").exists()


def test_stop_in_jobs_cancels_the_save(client, sweep, monkeypatch):  # noqa: F811
    path, _ = sweep
    gate = threading.Event()
    slow_steps(monkeypatch, gate)
    sid = open_view(client, path, CURVES)
    job = ask(client, [sid], path=str(path.with_name("c.csv")))["job"]
    assert client.post("/api/jobs/stop", json={"job": job}).json() == {"ok": True}
    gate.set()
    # the dialog's own view says what it said before: cancelled, nothing written
    assert client.app.state.lbd.exports.wait(job)["state"] == "cancelled"
    (listed,) = client.get("/api/jobs").json()["jobs"]
    assert listed["state"] == "stopped" and [i["state"] for i in listed["items"]] == ["stopped"]
    assert not path.with_name("c.csv").exists() and not path.with_name("c.csv.part").exists()


def test_the_dialogs_progress_is_as_before(client, sweep, monkeypatch):  # noqa: F811
    path, _ = sweep
    gate = threading.Event()
    slow_steps(monkeypatch, gate)
    sid = open_view(client, path, CURVES)
    out = ask(client, [sid], path=str(path.with_name("d.csv")))
    (shown,) = client.get("/api/exports").json()["jobs"]
    assert set(shown) == {"id", "path", "what", "fraction", "seconds", "need", "free", "paths", "state", "error"}
    assert shown["id"] == out["job"] and shown["state"] == "writing" and shown["what"] == "saving d.csv"
    gate.set()
    assert client.app.state.lbd.exports.wait(out["job"])["state"] == "done"


def test_the_large_file_summary_is_not_a_job(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)
    made = []
    real = summaries.Job.step

    def seen(self, fraction):
        made.append(client.get("/api/jobs").json()["jobs"])     # while the summary is being made
        real(self, fraction)

    monkeypatch.setattr(summaries.Job, "step", seen)
    sid = open_view(client, path, MAP)
    assert client.app.state.lbd.explore.get(sid).summarised
    assert made and all(listed == [] for listed in made)
    assert client.get("/api/jobs").json()["jobs"] == []
