"""Files saved with a preset, and updating them to it (plan 20a §11.11, F2)."""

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


def test_files_saved_with_a_preset_and_updating_them(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 160}}}).raise_for_status()
    a, b = data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd"
    saved_with(client, a, "talk")
    saved_with(client, b, "talk")
    files = wait_listed(client, "talk", 2)
    assert {f["name"] for f in files} == {"curve.lbd", "sweep.lbd"}
    before = lbd.load(a)
    client.put("/api/styles/talk", json={"preset": {"figure": {"width_mm": 120}}}).raise_for_status()
    r = client.post("/api/styles/talk/files", json={"paths": [str(a)]}).json()
    assert len(r["updated"]) == 1 and r["skipped"] == []
    after = lbd.load(a)
    assert after.style_base["figure"]["width_mm"] == 120
    assert after.plot == before.plot and after.style == before.style
    assert lbd.load(b).style_base["figure"]["width_mm"] == 160          # not chosen: as it was


def test_a_file_being_measured_is_skipped_with_why(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    p = data_dir / "live.lbd.writing"
    p.write_bytes(b"")
    r = client.post("/api/styles/talk/files", json={"paths": [str(p)]}).json()
    assert r["updated"] == [] and "measured" in r["skipped"][0]["reason"]
