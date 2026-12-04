"""Files saved with a preset, and updating them to it (plan 20a §11.11, F2)."""

import shutil
import time

import lbd


def saved_with(client, path, name):
    client.put("/api/file/plot", json={"path": str(path), "spec": {"kind": "curve"}, "style_name": name}).raise_for_status()


def wait_listed(client, name, n):
    for _ in range(100):
        files = client.get(f"/api/styles/{name}/files").json()["files"]
        if len(files) == n:
            return files
        time.sleep(0.1)
    raise AssertionError(f"{name}: {files}")


def update(client, name, paths, **body):
    """Update files to preset `name` (POST: a job, plan 30 §3c) and wait for it: {updated, skipped,
    job} as the route answered before it was a job (the job's items done, and failed with why)."""
    r = client.post(f"/api/styles/{name}/files", json={"paths": [str(p) for p in paths], **body})
    r.raise_for_status()
    job_id = r.json()["job"]
    for _ in range(300):
        job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["id"] == job_id)
        if job["state"] != "running":
            return {"updated": [i["name"] for i in job["items"] if i["state"] == "done"],
                    "skipped": [{"path": i["name"], "reason": i["error"]} for i in job["items"] if i["state"] == "failed"],
                    "job": job}
        time.sleep(0.05)
    raise AssertionError(f"the update to {name} didn't end: {job}")


def test_files_saved_with_a_preset_and_updating_them(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 160}}}).raise_for_status()
    a, b = data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd"
    saved_with(client, a, "talk")
    saved_with(client, b, "talk")
    files = wait_listed(client, "talk", 2)
    assert {f["name"] for f in files} == {"curve.lbd", "sweep.lbd"}
    before = lbd.load(a)
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 120}}}).raise_for_status()
    r = update(client, "talk", [a])
    assert len(r["updated"]) == 1 and r["skipped"] == []
    after = lbd.load(a)
    assert after.style_base["rcparams"]["savefig.dpi"] == 120
    assert after.plot == before.plot and after.style == before.style
    assert lbd.load(b).style_base["rcparams"]["savefig.dpi"] == 160          # not chosen: as it was


def test_a_file_with_calls_is_updated_to_a_style_with_another_prefix(client, data_dir):
    """Plan 28a, D1: a call's numbers are the file's (axvline(5e9) is at 5 GHz whatever prefix the
    axis shows), so a preset that fixes MHz no longer moves it: the file is updated (plan 26,
    F-1700's refusal is gone)."""
    import numpy as np

    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    d = lbd.Dataset(title="R04")
    f = np.linspace(4.99e9, 5.01e9, 101)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.5 / (1 + ((f - 5e9) / 1e6) ** 2), axes="freq")
    p = data_dir / "r04.lbd"
    d.save(p)
    lbd.set_plot(p, style_name="talk", spec={"kind": "curve", "calls": [{"method": "axvline", "args": [5e9]}]})
    client.put("/api/styles/talk", json={"preset": {"quantities": {"freq": {"prefix": "M"}}}}).raise_for_status()
    r = update(client, "talk", [p])
    assert r["updated"] == [str(p)] and r["skipped"] == []
    assert lbd.load(p).style_base["quantities"]["freq"]["prefix"] == "M"


def test_a_file_being_measured_is_skipped_with_why(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    p = data_dir / "live.lbd.writing"
    p.write_bytes(b"")
    r = update(client, "talk", [p])
    assert r["updated"] == [] and "measured" in r["skipped"][0]["reason"]


def test_files_are_grouped_by_their_settings_not_only_the_name(client, data_dir):
    """Plan 30 §3c: a file saved with a 'thesis' that has other settings (another computer's, or this
    one's before it changed) is in "other settings", with what updating it changes."""
    client.put("/api/styles/thesis", json={"preset": {"rcparams": {"font.size": 9.0}}}).raise_for_status()
    a, b, c = data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd", data_dir / "copy.lbd"
    shutil.copy(a, c)
    saved_with(client, a, "thesis")                                       # the 9 pt 'thesis'
    client.put("/api/styles/thesis", json={"preset": {"rcparams": {"font.size": 11.0}}}).raise_for_status()
    saved_with(client, b, "thesis")                                       # the 11 pt 'thesis', as now
    saved_with(client, c, "thesis")
    files = {f["name"]: f for f in wait_listed(client, "thesis", 3)}
    assert {n: f["group"] for n, f in files.items()} == {"curve.lbd": "other", "sweep.lbd": "same", "copy.lbd": "same"}
    assert all(f["problem"] is None and f["version"] for f in files.values())
    groups = client.get("/api/styles/thesis/files/differences").json()["groups"]
    assert [(g["group"], sorted(g["paths"]), g["differences"]) for g in groups] == [
        ("same", sorted([str(b), str(c)]), []),
        ("other", [str(a)], [{"setting": "rcparams.font.size", "file": 9.0, "computer": 11.0}])]
    r = update(client, "thesis", [a])
    assert r["updated"] == [str(a)]
    assert {f["group"] for f in client.get("/api/styles/thesis/files").json()["files"]} == {"same"}


def test_the_update_is_a_job_and_stop_keeps_the_files_done(client, data_dir, monkeypatch):
    """Plan 30 §3c item 1: listed in Jobs with progress; after Stop the files done stay updated, the
    rest as they were."""
    import threading

    from lbd_viewer import files

    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 160}}}).raise_for_status()
    paths = [data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd", data_dir / "copy.lbd"]
    shutil.copy(paths[0], paths[2])
    for p in paths:
        saved_with(client, p, "talk")
    wait_listed(client, "talk", 3)
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 120}}}).raise_for_status()
    first_done, go_on = threading.Event(), threading.Event()
    real = files.edit_data_file

    def held(*a, **k):                     # the first file is written, then the job waits here
        out = real(*a, **k)
        first_done.set()
        go_on.wait(10)
        return out
    monkeypatch.setattr(files, "edit_data_file", held)
    job_id = client.post("/api/styles/talk/files", json={"paths": [str(p) for p in paths]}).json()["job"]
    assert first_done.wait(10)
    job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["id"] == job_id)
    assert job["title"] == "Update files to 'talk'" and job["owner"] == "LBD" and job["state"] == "running"
    assert [i["name"] for i in job["items"]] == [str(p) for p in paths]
    client.post("/api/jobs/stop", json={"job": job_id}).raise_for_status()
    go_on.set()
    for _ in range(200):
        job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["id"] == job_id)
        if job["state"] != "running":
            break
        time.sleep(0.05)
    assert job["state"] == "stopped"
    assert [i["state"] for i in job["items"]] == ["done", "stopped", "stopped"]
    assert [lbd.load(p).style_base["rcparams"]["savefig.dpi"] for p in paths] == [120, 160, 160]


def test_a_file_changed_since_it_was_shown_is_skipped(client, data_dir):
    """Plan 30 §3c item 1: the page sends the version it compared; a file changed since is left as it
    is, with why."""
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 160}}}).raise_for_status()
    a, b = data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd"
    saved_with(client, a, "talk")
    saved_with(client, b, "talk")
    shown = {f["path"]: f["version"] for f in wait_listed(client, "talk", 2)}
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 120}}}).raise_for_status()
    lbd.set_labels(a, tags=["script"])                                    # another program, meanwhile
    r = update(client, "talk", [a, b], versions=shown)
    assert r["updated"] == [str(b)] and r["skipped"][0]["path"] == str(a)
    assert "changed since it was shown" in r["skipped"][0]["reason"]
    assert lbd.load(a).style_base["rcparams"]["savefig.dpi"] == 160
