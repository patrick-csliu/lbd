"""Plan 30e step 14 (lane 3e): a plugin's commands, file actions and actions on several files,
called as the page calls them (POST /api/plugins/{id}/call), with fixed results from LBD's test
plugin; an action on several files is a job over them from its start; a summary file the plugin
asks for (`ctx.save_summary`) is written by LBD, never over another file."""

import hashlib
import shutil
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"


@pytest.fixture()
def viewer(cfg, data_dir, tmp_path):
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO, *(tmp_path / "plugins").glob("*")])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


def call(client, kind, name, args=None, plugin="lbd-demo"):
    return client.post(f"/api/plugins/{plugin}/call", json={"kind": kind, "name": name, "args": args or {}})


def test_fixed_results_of_each_kind(viewer, data_dir):
    client, _ = viewer
    curve = str(data_dir / "curve.lbd")
    assert call(client, "commands", "say_hello").json()["result"]["value"] == "LBD Demo: command ran"
    assert call(client, "file_actions", "fit_file", {"path": curve, "model": "line"}).json()["result"]["value"] == \
        "LBD Demo: file action ran on curve.lbd (line)"
    assert call(client, "actions", "count_files", {"paths": [curve, curve]}).json()["result"]["value"] == "LBD Demo: 2 files"


def test_an_action_on_files_is_a_job_from_its_start(viewer, data_dir):
    """Even a quick one: listed with one item per file (done), so its result per file is seen."""
    client, state = viewer
    paths = [str(data_dir / "curve.lbd"), str(data_dir / "sub" / "x.lbd")]
    assert call(client, "actions", "count_files", {"paths": paths}).status_code == 200
    (job,) = [j for j in client.get("/api/jobs").json()["jobs"] if j["title"] == "Count the selected files"]
    job = state.jobs.wait(job["id"])
    assert job["state"] == "done" and [(i["name"], i["state"]) for i in job["items"]] == [("curve.lbd", "done"), ("x.lbd", "done")]


def digests(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.lbd")}


def test_a_summary_file_written_by_lbd(viewer, data_dir):
    client, _ = viewer
    shutil.copy(data_dir / "curve.lbd", data_dir / "sub" / "deeper" / "curve.lbd")      # the same name twice
    paths = [str(data_dir / "curve.lbd"), str(data_dir / "sub" / "deeper" / "curve.lbd")]
    before = digests(data_dir)
    r = call(client, "actions", "summarize", {"paths": paths})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert result["value"] == "LBD Demo: a summary of 2 files"
    assert result["saved"] == [str(data_dir / "Demo summary.lbd")] and "summaries" not in result
    d = lbd.load(data_dir / "Demo summary.lbd")
    assert d.axes["file"].elements == ["curve.lbd", "curve.lbd (2)"]
    assert np.array_equal(d.values["letters"].data, [9, 9])
    assert np.array_equal(d.values["place"].data, [1, 2]) and np.array_equal(d.values["place_error"].data, [0.5, 0.5])
    note = d.meta["derived_from"]             # the one layout of every file LBD writes for a plugin
    assert (note["layout"], note["plugin"], note["contribution"]) == (1, "lbd-demo", "actions/summarize")
    assert note["parameters"] == "{}"          # the files LBD filled in are its sources, by name only
    assert note["files"] == ["curve.lbd", "curve.lbd"] and "paths" not in note
    assert note["ids"] == [lbd.info(p).id for p in paths]
    assert note["errors"] == {"place": "place_error"} and "seed" not in note
    # never over another file: the second summary has a name of its own; the data files unchanged
    r = call(client, "actions", "summarize", {"paths": paths})
    assert r.json()["result"]["saved"] == [str(data_dir / "Demo summary (2).lbd")]
    after = digests(data_dir)
    assert {k: v for k, v in after.items() if not k.startswith("Demo summary")} == before


ODD = """
    def other(paths, ctx=None):
        ctx.save_summary([{"file": "C:/elsewhere/z.lbd", "n": 1}], "odd")

    def in_analysis(grid=None, ctx=None):
        ctx.save_summary([{"file": "a.lbd", "n": 1}], "odd")

    def bad_row(paths, ctx=None):
        ctx.save_summary([{"file": paths[0], "n": "many"}], "odd")
"""


@pytest.fixture()
def odd(tmp_path):
    make_plugin(tmp_path / "plugins", "lbd-odd", ODD, """
        [[contributions.actions]]
        name = "other"
        title = "Other"
        function = "PACKAGE.calls:other"
          [contributions.actions.parameters.paths]
          x-lbd-kind = "files"
          title = "Files"

        [[contributions.actions]]
        name = "bad_row"
        title = "Bad row"
        function = "PACKAGE.calls:bad_row"
          [contributions.actions.parameters.paths]
          x-lbd-kind = "files"
          title = "Files"

        [[contributions.analyses]]
        name = "in_analysis"
        title = "In an analysis"
        function = "PACKAGE.calls:in_analysis"
        """, name="Odd")


def test_a_summary_of_a_file_not_given_is_refused(odd, viewer, data_dir):
    client, _ = viewer
    names = sorted(p.name for p in data_dir.iterdir())
    r = call(client, "actions", "other", {"paths": [str(data_dir / "curve.lbd")]}, plugin="lbd-odd")
    assert r.status_code == 400 and "a file it wasn't given" in r.json()["detail"], r.text
    assert sorted(p.name for p in data_dir.iterdir()) == names


def test_a_summary_row_that_isnt_numbers_is_the_plugin_s_fault(odd, viewer, data_dir):
    client, _ = viewer
    r = call(client, "actions", "bad_row", {"paths": [str(data_dir / "curve.lbd")]}, plugin="lbd-odd")
    assert r.status_code == 400 and "give a number" in r.json()["detail"] and r.json()["cause"] == "a plugin", r.text


def test_no_summary_from_an_analysis(odd, viewer):
    client, state = viewer
    import lbd.plugins as lp

    host = state.plugins.host
    grid = lp.Grid(a=np.zeros((1, 3)), x=np.arange(3.0), value=lp.Quantity("v"), xq=lp.Quantity("x"))
    with pytest.raises(Exception) as e:
        host.call("lbd-odd", "analyses/in_analysis", {}, {"grid": grid})
    assert "only for commands, file actions" in str(e.value)
    time.sleep(0)
