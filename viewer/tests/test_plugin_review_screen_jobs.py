"""Review 30e (screen-jobs, planning/plans/30e-review-screen-jobs.md): what a plugin's long work
makes, and how far a page's call reaches. A test plugin ("lbd-rogue") does what an honest plugin
never does: it asks for summaries past LBD's own check in its process, names items without end,
writes the files it is given, hands an automation's results back; LBD refuses each in words.
The screen's own fixes are in test_plugin_screen.py and e2e/test_plugin_screen_e2e.py."""

import hashlib
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import lbd
from lbd_viewer import jobs as jobs_
from lbd_viewer import plugin_jobs, plugin_outputs, server
from lbd_viewer.plugin_automation import AutomationRefused, Automations
from lbd_viewer.plugin_host import Progress
from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

DEMO = TEST_PLUGINS / "lbd-demo"

ROGUE = """
    from pathlib import Path

    from lbd.plugins import FileResults, MetaProposal


    def named(paths, name, ctx=None):
        ctx._on_summary([{"file": paths[0], "x": 1.0}], name)          # past ctx.save_summary's own check
        return "asked"


    def malformed(paths, ctx=None):
        ctx._on_summary([{"x": 1.0}], "no file")
        return "asked"


    def not_a_number(paths, ctx=None):
        ctx._on_summary([{"file": paths[0], "x": "many"}], "words")
        return "asked"


    def two(paths, ctx=None):
        ctx.save_summary([{"file": paths[0], "x": 1.0}], "first")
        ctx._on_summary([{"file": paths[0], "x": 2.0}], "../second")
        return "asked"


    def rows(paths, ctx=None):
        for i in range(10_005):
            ctx.row(f"item {i}", "done", "x" * 400)
        return "rowed"


    def write_given(path, ctx=None):
        try:
            with open(path, "a") as f:
                f.write("changed")
        except OSError:
            pass                                       # the refusal is the call's warning
        return "tried"


    def hands_back(path, ctx=None):
        return FileResults(file=path, results={"n": 1}, text="a result")


    def shows_and_proposes(path, ctx=None):
        return ["shown", MetaProposal(file=path, changes={"sample": "B"}, why="a display part")]


    def status_proposes(ctx=None):
        return FileResults(file="anything.lbd", results={"n": 1}, text="from the status bar")
"""

ROGUE_PARTS = """
    [[contributions.actions]]
    name = "named"
    title = "Named"
    function = "PACKAGE.calls:named"
      [contributions.actions.parameters.paths]
      x-lbd-kind = "files"
      title = "Files"
      [contributions.actions.parameters.name]
      type = "string"
      title = "Name"

    [[contributions.actions]]
    name = "malformed"
    title = "Malformed"
    function = "PACKAGE.calls:malformed"
      [contributions.actions.parameters.paths]
      x-lbd-kind = "files"
      title = "Files"

    [[contributions.actions]]
    name = "not_a_number"
    title = "Not a number"
    function = "PACKAGE.calls:not_a_number"
      [contributions.actions.parameters.paths]
      x-lbd-kind = "files"
      title = "Files"

    [[contributions.actions]]
    name = "two"
    title = "Two summaries"
    function = "PACKAGE.calls:two"
      [contributions.actions.parameters.paths]
      x-lbd-kind = "files"
      title = "Files"

    [[contributions.actions]]
    name = "rows"
    title = "Rows without end"
    function = "PACKAGE.calls:rows"
      [contributions.actions.parameters.paths]
      x-lbd-kind = "files"
      title = "Files"

    [[contributions.file_actions]]
    name = "write_given"
    title = "Write the file"
    function = "PACKAGE.calls:write_given"
    suffixes = [".txt"]
      [contributions.file_actions.parameters.path]
      x-lbd-kind = "file"
      title = "File"

    [[contributions.automations]]
    name = "write_source"
    title = "Write the new file"
    function = "PACKAGE.calls:write_given"
    suffixes = [".txt"]
      [contributions.automations.parameters.path]
      x-lbd-kind = "file"
      title = "File"

    [[contributions.inspector_tabs]]
    name = "proposes"
    title = "Proposing tab"
    function = "PACKAGE.calls:shows_and_proposes"
      [contributions.inspector_tabs.parameters.path]
      x-lbd-kind = "file"
      title = "File"

    [[contributions.status_items]]
    name = "proposes"
    function = "PACKAGE.calls:status_proposes"

    [[contributions.automations]]
    name = "hands_back"
    title = "Hand results back"
    function = "PACKAGE.calls:hands_back"
    suffixes = [".lbd"]
      [contributions.automations.parameters.path]
      x-lbd-kind = "file"
      title = "File"
"""


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture()
def viewer(cfg, data_dir, tmp_path):
    make_plugin(tmp_path / "plugins", "lbd-rogue", ROGUE, ROGUE_PARTS, name="Rogue")
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[DEMO, tmp_path / "plugins" / "lbd-rogue"])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    yield client, state
    state.close()


def call(client, kind, name, args=None, plugin="lbd-rogue"):
    return client.post(f"/api/plugins/{plugin}/call", json={"kind": kind, "name": name, "args": args or {}})


def lbd_files(folder):
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*.lbd"))


# ---- #3: a summary's name and rows are checked again by LBD ----------------------------------------

@pytest.mark.parametrize("name", ["..\\..\\escaped", "../escaped", "C:/anywhere/escaped", "sub/escaped", "", " ", "..",
                                  "CON", "nul.txt", "a:b", "trailing.", "tab\there"])
def test_a_summary_name_with_a_folder_drive_or_reserved_name_is_refused(viewer, data_dir, tmp_path, name):
    client, _ = viewer
    before = lbd_files(tmp_path)
    r = call(client, "actions", "named", {"paths": [str(data_dir / "curve.lbd")], "name": name})
    assert r.status_code == 400, r.text
    assert "isn't a plain file name" in r.json()["detail"] and "problem in the plugin" in r.json()["detail"]
    assert r.json()["cause"] == "a plugin"
    assert lbd_files(tmp_path) == before                       # nothing written, here or anywhere below


@pytest.mark.parametrize("name, words", [("malformed", "should be a dict with 'file'"), ("not_a_number", "give a number")])
def test_malformed_rows_are_said_naming_the_plugin_not_a_raw_error(viewer, data_dir, name, words):
    client, _ = viewer
    r = call(client, "actions", name, {"paths": [str(data_dir / "curve.lbd")]})
    assert r.status_code == 400 and words in r.json()["detail"] and r.json()["detail"].startswith("Rogue 0.1.0")


def test_write_summary_refuses_a_name_past_the_plugins_check():
    class Found:
        id, name, version = "lbd-x", "X", "1.0"

    for name in ("..\\x", "/abs", "C:x", "LPT1"):
        with pytest.raises(plugin_outputs.SummaryRefused, match="isn't a plain file name"):
            plugin_outputs.write_summary({"name": name, "rows": [{"file": "a.lbd", "v": 1.0}]}, Found, "actions/a", {},
                                         ["a.lbd"], Path("."))


# ---- #14, #15: each summary on its own; never over a file, even one made meanwhile ------------------

def test_a_failing_second_summary_names_the_first_one_written(viewer, data_dir):
    client, state = viewer
    r = call(client, "actions", "two", {"paths": [str(data_dir / "curve.lbd")]})
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert "'../second'" in detail and f"Written: {data_dir / 'first.lbd'}." in detail
    assert (data_dir / "first.lbd").exists() and not (data_dir.parent / "second.lbd").exists()


def test_a_summary_never_replaces_a_file_made_while_it_was_written(tmp_path, monkeypatch):
    class Found:
        id, name, version = "lbd-x", "X", "1.0"

    src = tmp_path / "a.lbd"
    d = lbd.Dataset(title="a")
    d.add_value("v", 1.0)
    d.save(src)
    original_save = lbd.Dataset.save

    def save_then_race(self, path, *a, **k):
        original_save(self, path, *a, **k)
        (tmp_path / "sum.lbd").write_bytes(b"made meanwhile")         # another writer took the name

    monkeypatch.setattr(lbd.Dataset, "save", save_then_race)
    path = plugin_outputs.write_summary({"name": "sum", "rows": [{"file": str(src), "v": 1.0}]}, Found, "actions/a", {},
                                        [str(src)], tmp_path)
    assert path.name == "sum (2).lbd"
    assert (tmp_path / "sum.lbd").read_bytes() == b"made meanwhile"
    assert not [p for p in tmp_path.iterdir() if ".tmp-" in p.name]


# ---- #4, #5: a page's call: only the kinds a page calls, only files in your folders -----------------

@pytest.mark.parametrize("kind, name, words", [
    ("automations", "note_new_file", "turning the automation on for a folder"),
    ("exporters", "demo_table", "Figure → Export"),
    ("converters", "demo_table", "Convert to .lbd…"),
    ("operations", "scale", "+ Add operation"),
])
def test_kinds_with_a_place_of_their_own_are_refused_on_the_call_route(viewer, kind, name, words):
    client, state = viewer
    found = state.plugins.get_on("lbd-demo")
    names = [c.name for c in getattr(found.manifest.contributions, kind)]
    name = name if name in names else names[0]
    r = call(client, kind, name, {"path": "x"}, plugin="lbd-demo")
    assert r.status_code == 400 and words in r.json()["detail"] and "use that instead" in r.json()["detail"], r.text


def test_files_outside_your_folders_are_refused_before_the_call(viewer, data_dir, tmp_path):
    client, state = viewer
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    shutil.copy(data_dir / "curve.lbd", outside / "a.lbd")
    r = call(client, "actions", "summarize", {"paths": [str(outside / "a.lbd")]}, plugin="lbd-demo")
    assert r.status_code == 403
    assert not (outside / "Demo summary.lbd").exists()
    r = call(client, "file_actions", "fit_file", {"path": str(outside / "a.lbd")}, plugin="lbd-demo")
    assert r.status_code == 403
    r = call(client, "actions", "summarize", {"paths": [str(data_dir / "sub")]}, plugin="lbd-demo")
    assert r.status_code == 400 and "is a folder" in r.json()["detail"]
    r = call(client, "file_actions", "fit_file", {"path": str(data_dir / "sub" / "notes.txt")}, plugin="lbd-demo")
    assert r.status_code == 400 and "works on files ending in .lbd, .lbd.writing" in r.json()["detail"]


# ---- #7: the files a call is given are read-only for it, whatever they are -------------------------

def test_a_file_action_can_t_write_the_file_it_is_given(viewer, data_dir):
    client, _ = viewer
    notes = data_dir / "sub" / "notes.txt"
    before = digest(notes)
    r = call(client, "file_actions", "write_given", {"path": str(notes)})
    assert r.status_code == 200, r.text
    assert digest(notes) == before
    assert any("tried to write" in w for w in r.json()["result"]["warnings"])


def test_given_files_outside_the_data_folders_are_read_only_too(viewer, tmp_path):
    _, state = viewer
    outside = tmp_path / "instrument" / "run.txt"
    outside.parent.mkdir()
    outside.write_text("measured")
    r = state.plugins.call("lbd-rogue", "file_actions", "write_given", {"path": str(outside)})
    assert outside.read_text() == "measured" and any("tried to write" in w for w in r.warnings)


@pytest.fixture()
def autos(viewer, tmp_path):
    _, state = viewer
    a = Automations(state.config, state.plugins, state.jobs, poll=None)
    yield a, state
    a.close()


def folders(tmp_path, *names):
    out = []
    for n in names:
        (tmp_path / n).mkdir(parents=True, exist_ok=True)
        out.append(tmp_path / n)
    return out


def looks(a, n=2):
    for _ in range(n):
        a.look()
    a.run_queued()


def test_an_automation_can_t_write_the_file_it_is_given(autos, tmp_path):
    """Its watched folder isn't a data folder here, and the file isn't .lbd: still read-only."""
    a, state = autos
    watched, out = folders(tmp_path, "w", "o")
    a.turn_on("lbd-rogue", "write_source", str(watched), str(out))
    new = watched / "run.txt"
    new.write_text("measured")
    looks(a)
    assert new.read_text() == "measured"
    (last,) = [x["last"] for x in a.listing()]
    assert last["state"] == "done" and last["text"].startswith("with warnings:") and "tried to write" in last["text"]
    (job,) = [j for j in state.jobs.list() if j["title"].startswith("Write the new file")]
    (item,) = state.jobs.wait(job["id"])["items"]
    assert item["state"] == "done" and item["text"].startswith("done with warnings:")


# ---- #8: an automation's results for a file are refused, said in its job and log -----------------

def test_an_automation_s_results_for_a_file_are_refused_with_a_warning(autos, tmp_path, data_dir):
    a, state = autos
    watched, out = folders(tmp_path, "w2", "o2")
    a.turn_on("lbd-rogue", "hands_back", str(watched), str(out))
    shutil.copy(data_dir / "curve.lbd", watched / "new.lbd")
    before = digest(watched / "new.lbd")
    looks(a)
    assert digest(watched / "new.lbd") == before
    (last,) = [x["last"] for x in a.listing()]
    assert "an automation never edits a file" in last["text"] and "new.lbd" in last["text"]
    log = (state.plugins.folder / "lbd-rogue" / "plugin.log").read_text(encoding="utf-8")
    assert "an automation never edits a file" in log


# ---- #6: automations never feed each other ------------------------------------------------------

def test_automations_feeding_each_other_are_refused(autos, tmp_path):
    a, _ = autos
    x, y, z = folders(tmp_path, "x", "y", "z")
    (y / "inner").mkdir()
    a.turn_on("lbd-demo", "note_new_file", str(x), str(y))
    with pytest.raises(AutomationRefused, match="without end"):
        a.turn_on("lbd-rogue", "hands_back", str(y), str(x))           # B watches A's output
    with pytest.raises(AutomationRefused, match="another automation's output folder"):
        a.turn_on("lbd-rogue", "hands_back", str(y / "inner"), str(z))
    with pytest.raises(AutomationRefused, match="the folder another automation watches"):
        a.turn_on("lbd-rogue", "hands_back", str(z), str(x))            # B's output is A's watched folder
    (free,) = folders(tmp_path, "free")
    a.turn_on("lbd-rogue", "hands_back", str(z), str(free))         # neither feeds the other
    assert len(a.rules()) == 2


def test_a_file_made_by_an_automation_is_never_acted_on(autos, tmp_path, data_dir):
    a, state = autos
    watched, out = folders(tmp_path, "w3", "o3")
    a.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    d = lbd.Dataset(title="made")
    d.add_value("v", 1.0)
    d.meta = {"derived_from": {"layout": 1, "plugin": "lbd-other", "plugin_version": "1", "contribution":
                               "automations/summarize", "parameters": "{}", "files": ["a.lbd"], "ids": [""]}}
    d.save(watched / "made.lbd")
    looks(a)
    assert list(out.iterdir()) == []
    (last,) = [x["last"] for x in a.listing()]
    assert last["state"] == "skipped" and "made by an automation (lbd-other automations/summarize)" in last["text"]


# ---- #21: both folders inside your folders; rules read back checked again --------------------------

def test_turning_on_checks_both_folders_are_yours(viewer, data_dir, tmp_path):
    client, state = viewer
    outside = tmp_path / "outside"
    outside.mkdir()
    (data_dir / "results").mkdir()
    body = {"plugin": "lbd-demo", "name": "note_new_file"}
    r = client.post("/api/plugin-automations/on", json={**body, "folder": str(outside), "output": str(data_dir / "results")})
    assert r.status_code == 403
    r = client.post("/api/plugin-automations/on", json={**body, "folder": str(data_dir / "sub"), "output": str(outside)})
    assert r.status_code == 403
    r = client.post("/api/plugin-automations/on", json={**body, "folder": str(data_dir / "sub"), "output": str(data_dir / "results")})
    assert r.status_code == 200, r.text


def test_a_rule_read_back_that_no_longer_fits_is_skipped_and_said(viewer, data_dir, tmp_path):
    client, state = viewer
    watched, out = folders(tmp_path, "w4", "o4")
    state.config.set_plugin_automations([{"plugin": "lbd-demo", "name": "note_new_file", "folder": str(watched),
                                          "output": str(out), "parameters": {}}])       # settings.json, by hand
    a = state.automations
    a.close()
    a.poll = None
    a._remember(a.rules()[0])
    shutil.copy(data_dir / "curve.lbd", watched / "new.lbd")
    looks(a)
    assert list(out.iterdir()) == []
    (last,) = [x["last"] for x in a.listing()]
    assert last["state"] == "skipped" and "aren't inside your folders" in last["text"]


# ---- #22: LBD's own temporary files in a watched folder are left alone -----------------------------

def test_temporary_files_are_never_acted_on(autos, tmp_path, data_dir):
    a, _ = autos
    watched, out = folders(tmp_path, "w5", "o5")
    a.turn_on("lbd-demo", "note_new_file", str(watched), str(out))
    shutil.copy(data_dir / "curve.lbd", watched / "x.lbd.tmp-convert-1-2.lbd")
    shutil.copy(data_dir / "curve.lbd", watched / "y.lbd.tmp-convert-3-4.lbd")
    looks(a)
    assert list(out.iterdir()) == [] and [x["last"] for x in a.listing()] == [None]


# ---- #19: a plugin naming items without end ----------------------------------------------------------

def test_items_are_capped_with_one_more_items_line():
    jobs = jobs_.Jobs()
    run = plugin_jobs._Run(jobs, None, "lbd-x", 7, "Many", [])
    run.show()
    for i in range(plugin_jobs.ITEMS_MAX + 5):
        run.on_progress(Progress(7, 0, 0, "", row={"item": f"item {i}", "status": "done", "text": "x" * 400}))
    items = run.job.items
    assert len(items) == plugin_jobs.ITEMS_MAX + 1
    assert items[-1].name == "more items" and items[-1].text.startswith("5 more items, not shown")
    assert all(len(i.text) <= plugin_jobs.TEXT_MAX for i in items)
    run.done.set()


# ---- #11, #12, #13: an exporter's file --------------------------------------------------------------

def test_an_ending_added_to_a_taken_name_is_refused(tmp_path):
    (tmp_path / "x.csv").write_text("kept")
    with pytest.raises(plugin_outputs.OutputRefused, match="asked only about x; choose the name with its ending"):
        plugin_outputs.check_target(str(tmp_path / "x"), ".csv", [])
    assert plugin_outputs.check_target(str(tmp_path / "y"), ".csv", []).name == "y.csv"
    assert plugin_outputs.check_target(str(tmp_path / "x.csv"), ".csv", []).name == "x.csv"     # asked about it


def test_lbd_s_own_export_refuses_an_ending_added_to_a_taken_name(tmp_path, monkeypatch, cfg, data_dir):
    state = AppState(cfg, token="t")
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000", headers={"X-LBD-Token": "t"})
    try:
        client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
        (tmp_path / "fig.png").write_bytes(b"kept")
        monkeypatch.setattr(server, "native_save_dialog", lambda *a, **k: str(tmp_path / "fig"))
        r = client.post("/api/export/save", json={"path": str(data_dir / "curve.lbd"), "format": "png"})
        assert r.status_code == 409 and "asked only about fig" in r.json()["detail"]
        assert (tmp_path / "fig.png").read_bytes() == b"kept"
    finally:
        state.close()


def test_a_temp_that_is_a_hard_link_or_a_folder_is_never_taken(tmp_path):
    target, data = tmp_path / "x.csv", tmp_path / "m.lbd"
    data.write_bytes(b"measured")
    temp = plugin_outputs.temp_for(target)
    os.link(data, temp)                                     # a second name of a measurement file
    with pytest.raises(plugin_outputs.ExportFailed, match="second name"):
        plugin_outputs.finish_export(temp, target, "X 1.0 (CSV)")
    assert plugin_outputs.drop_temp(temp) is None and data.read_bytes() == b"measured" and not temp.exists()
    temp.mkdir()
    (temp / "inside.txt").write_text("x")
    with pytest.raises(plugin_outputs.ExportFailed, match="a link or a folder"):
        plugin_outputs.finish_export(temp, target, "X 1.0 (CSV)")
    assert plugin_outputs.drop_temp(temp) is None and not temp.exists() and not target.exists()


def test_a_temp_that_is_a_symlink_is_never_taken(tmp_path):
    target, data = tmp_path / "x.csv", tmp_path / "m.lbd"
    data.write_bytes(b"measured")
    temp = plugin_outputs.temp_for(target)
    try:
        os.symlink(data, temp)
    except OSError:
        pytest.skip("this account can't make symbolic links (Windows without developer mode)")
    with pytest.raises(plugin_outputs.ExportFailed, match="a link or a folder"):
        plugin_outputs.finish_export(temp, target, "X 1.0 (CSV)")
    plugin_outputs.drop_temp(temp)
    assert data.read_bytes() == b"measured" and not os.path.lexists(temp) and not target.exists()


def test_a_temp_held_for_a_moment_is_removed_and_one_left_is_said(tmp_path, monkeypatch):
    temp = tmp_path / ".x.csv.ab.part"
    temp.write_text("x")
    real, held = os.unlink, {"n": 3}

    def busy(path, *a, **k):
        if held["n"] > 0:
            held["n"] -= 1
            raise PermissionError(13, "in use")
        return real(path, *a, **k)

    monkeypatch.setattr(os, "unlink", busy)
    assert plugin_outputs.drop_temp(temp, wait=5) is None and not temp.exists()
    temp.write_text("x")
    held["n"] = 10 ** 6
    left = plugin_outputs.drop_temp(temp, wait=0.3)
    assert left is not None and str(temp) in left and "delete it yourself" in left


# ---- display parts (main session's note): only commands, file actions and actions can propose -------

@pytest.mark.parametrize("kind, name, args", [("inspector_tabs", "proposes", True), ("status_items", "proposes", False)])
def test_a_display_part_that_proposes_is_refused_naming_the_plugin(viewer, data_dir, kind, name, args):
    client, state = viewer
    path = data_dir / "curve.lbd"
    before = digest(path)
    r = call(client, kind, name, {"path": str(path)} if args else {})
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert detail.startswith("Rogue 0.1.0") and "only commands, file actions and actions can propose" in detail
    assert r.json()["cause"] == "a plugin" and "proposals" not in r.json()
    assert digest(path) == before
    log = (state.plugins.folder / "lbd-rogue" / "plugin.log").read_text(encoding="utf-8")
    assert "only commands, file actions and actions can propose" in log
