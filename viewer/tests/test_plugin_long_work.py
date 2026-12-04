"""Plan 30e step 12 (lane 3e): a plugin's long work as a job (plugin_jobs.py): one item per file
it was given, each with its result (`ctx.row`: done, skipped, failed), Stop keeping the items
done, and the note after 30 s without progress. Over HTTP with LBD's test plugin
(tests/plugins/lbd-demo, its action "check_files": half a second per file, fixed results)."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from lbd_viewer import jobs as jobs_
from lbd_viewer import plugin_jobs
from lbd_viewer.plugin_host import Progress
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
    client.post("/api/plugins/lbd-demo/on").raise_for_status()
    yield client, state
    state.close()


def check_in_background(client, paths, call):
    answer = {}

    def run():
        answer["r"] = client.post("/api/plugins/lbd-demo/call", json={
            "kind": "actions", "name": "check_files", "args": {"paths": paths}, "call": call})

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, answer


def the_job(client, title="Check the selected files slowly", timeout=30.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for j in client.get("/api/jobs").json()["jobs"]:
            if j["title"] == title:
                return j
        time.sleep(0.05)
    raise AssertionError("the plugin's call wasn't listed in Jobs")


def test_each_file_is_an_item_with_its_result(viewer, data_dir):
    client, state = viewer
    paths = [str(data_dir / "curve.lbd"), str(data_dir / "b.lbd"), str(data_dir / "c.lbd.writing")]
    call = client.post("/api/plugins/call-id").json()["call"]
    t, answer = check_in_background(client, paths, call)
    job = the_job(client)
    assert [i["name"] for i in job["items"]] == ["curve.lbd", "b.lbd", "c.lbd.writing"]
    assert job["owner"] == "lbd-demo" and job["call"] == call
    t.join(60)
    assert answer["r"].status_code == 200, answer["r"].text
    assert answer["r"].json()["result"]["value"] == "LBD Demo: checked 3 files"
    done = state.jobs.wait(job["id"])
    assert done["state"] == "done"
    assert [(i["state"], i.get("text")) for i in done["items"]] == [
        ("done", "looked at"), ("done", "looked at"), ("skipped", "being measured")]


def test_stop_keeps_the_items_done(viewer, data_dir):
    client, state = viewer
    paths = [str(data_dir / f"f{k}.lbd") for k in range(8)]
    call = client.post("/api/plugins/call-id").json()["call"]
    t, answer = check_in_background(client, paths, call)
    job = the_job(client)
    end = time.monotonic() + 30
    while time.monotonic() < end:                       # Stop once two files are done
        items = state.jobs.get(job["id"]).info()["items"]
        if sum(i["state"] == "done" for i in items) >= 2:
            break
        time.sleep(0.05)
    client.post("/api/jobs/stop", json={"job": job["id"]}).raise_for_status()
    t.join(30)
    assert answer["r"].status_code == 409 and answer["r"].json()["failure"] == "stopped"
    ended = state.jobs.wait(job["id"])
    assert ended["state"] == "stopped"
    states = [i["state"] for i in ended["items"]]
    done = states.count("done")
    assert 2 <= done < 8 and states[:done] == ["done"] * done
    assert set(states[done:]) == {"stopped"}                 # the rest as they were: not looked at


class FakePlugins:
    """The viewer's plugins as plugin_jobs sees them: a call that reports what the test gives."""

    def __init__(self, reports, contribution):
        self.reports, self.contribution = reports, contribution

    def get_on(self, plugin_id):
        plugins = self

        class Found:
            class manifest:
                @staticmethod
                def contribution(kind, name):
                    return plugins.contribution

        return Found

    def new_call_id(self):
        return 7

    def call(self, plugin_id, kind, name, args, call_id=None, on_progress=None):
        for r in self.reports:
            on_progress(r)
            time.sleep(0.05)
        return "worked"


class Action:
    title = "An action"
    parameters = {"files": {"x-lbd-kind": "files"}}


def test_the_note_after_30_s_without_progress_is_in_the_job():
    jobs = jobs_.Jobs()
    quiet = Progress(7, 0.0, 0.0, "LBD Demo hasn't reported progress for 30 s", quiet=30.0)
    plugins = FakePlugins([Progress(7, 1, 4, "file 2 of 4"), quiet], Action)
    seen = {}
    old = jobs_.Job.step

    def step(job, fraction=None, text=None):
        old(job, fraction, text)
        seen["text"], seen["fraction"] = job.text, job.fraction

    jobs_.Job.step = step
    try:
        assert plugin_jobs.call(plugins, jobs, "lbd-demo", "actions", "a", {"files": ["/x/a.lbd"]}) == "worked"
    finally:
        jobs_.Job.step = old
    assert seen == {"text": "LBD Demo hasn't reported progress for 30 s", "fraction": 0.25}   # how far stays


def test_a_row_of_a_name_of_its_own_adds_an_item():
    jobs = jobs_.Jobs()
    rows = [Progress(7, 0, 0, "", row={"item": "/x/a.lbd", "status": "done", "text": "ok"}),
            Progress(7, 0, 0, "", row={"item": "the summary", "status": "failed", "text": "no rows"}),
            Progress(7, 0, 0, "", row={"item": "b.lbd", "status": "skipped", "text": "empty"})]
    plugins = FakePlugins(rows, Action)
    plugin_jobs.call(plugins, jobs, "lbd-demo", "actions", "a", {"files": ["/x/a.lbd", "/y/b.lbd"]})
    (job,) = jobs.list()
    job = jobs.wait(job["id"])
    assert [(i["name"], i["state"], i.get("text", ""), i["error"]) for i in job["items"]] == [
        ("a.lbd", "done", "ok", None), ("b.lbd", "skipped", "empty", None),
        ("the summary", "failed", "", "no rows")]
