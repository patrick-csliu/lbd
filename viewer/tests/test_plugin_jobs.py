"""Plan 30d step 2c: a plugin's long call listed in the status bar's Jobs (plugin_jobs.py), over
HTTP with LBD's test plugin (tests/plugins/lbd-demo) loaded for development. Its `count_slowly`
command reports progress for 4 s; a quick command is never listed."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture()
def viewer(cfg, data_dir):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


def call_in_background(client, name: str, call: int):
    """POST the call in a thread (it answers when the command ends); its answer in `answer`."""
    answer = {}

    def run():
        answer["r"] = client.post("/api/plugins/lbd-demo/call", json={"kind": "commands", "name": name, "call": call})

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, answer


def the_job(client, timeout: float = 30.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        jobs = client.get("/api/jobs").json()["jobs"]
        if jobs and jobs[0]["text"]:
            return jobs[0]
        time.sleep(0.05)
    raise AssertionError("the plugin's call wasn't listed in Jobs")


def test_a_quick_call_is_not_a_job(viewer):
    client, _ = viewer
    # the first call starts the process for long work, which may take seconds on a busy computer
    # (then it is listed); the next is quick
    client.post("/api/plugins/lbd-demo/call", json={"kind": "commands", "name": "summary"}).raise_for_status()
    time.sleep(0.2)
    before = client.get("/api/jobs").json()["jobs"]
    r = client.post("/api/plugins/lbd-demo/call", json={"kind": "commands", "name": "summary"})
    assert r.status_code == 200
    time.sleep(0.2)
    assert client.get("/api/jobs").json()["jobs"] == before


def test_a_long_call_is_listed_with_its_progress_and_ends_done(viewer):
    client, state = viewer
    call = client.post("/api/plugins/call-id").json()["call"]
    t, answer = call_in_background(client, "count_slowly", call)
    job = the_job(client)
    assert job["title"] == "Count slowly" and job["owner"] == "lbd-demo" and job["call"] == call
    assert job["state"] == "running" and job["text"].startswith("step ") and 0 <= job["fraction"] < 1
    t.join(30)
    assert answer["r"].status_code == 200 and answer["r"].json()["result"]["value"] == "LBD Demo: counted to 20"
    done = state.jobs.wait(job["id"])
    assert done["state"] == "done" and done["fraction"] == 1.0 and done["error"] is None


def test_stop_in_jobs_stops_the_call(viewer):
    client, state = viewer
    call = client.post("/api/plugins/call-id").json()["call"]
    t, answer = call_in_background(client, "count_slowly", call)
    job = the_job(client)
    client.post("/api/jobs/stop", json={"job": job["id"]}).raise_for_status()
    t.join(30)
    r = answer["r"]
    assert r.status_code == 409 and r.json()["failure"] == "stopped"      # the page that asked hears it
    assert state.jobs.wait(job["id"])["state"] == "stopped"
