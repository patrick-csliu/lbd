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
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 160}}}).raise_for_status()
    a, b = data_dir / "curve.lbd", data_dir / "sub" / "sweep.lbd"
    saved_with(client, a, "talk")
    saved_with(client, b, "talk")
    files = wait_listed(client, "talk", 2)
    assert {f["name"] for f in files} == {"curve.lbd", "sweep.lbd"}
    before = lbd.load(a)
    client.put("/api/styles/talk", json={"preset": {"rcparams": {"savefig.dpi": 120}}}).raise_for_status()
    r = client.post("/api/styles/talk/files", json={"paths": [str(a)]}).json()
    assert len(r["updated"]) == 1 and r["skipped"] == []
    after = lbd.load(a)
    assert after.style_base["rcparams"]["savefig.dpi"] == 120
    assert after.plot == before.plot and after.style == before.style
    assert lbd.load(b).style_base["rcparams"]["savefig.dpi"] == 160          # not chosen: as it was


def test_a_file_whose_calls_the_new_prefix_would_move_is_skipped_with_why(client, data_dir):
    """Plan 26, F-1700: an axvline(5.0) written for GHz would sit at 5 MHz after a preset fixes MHz."""
    import numpy as np

    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    d = lbd.Dataset(title="R04")
    f = np.linspace(4.99e9, 5.01e9, 101)
    d.add_axis("freq", f, unit="Hz", label="Frequency")
    d.add_value("S21", 1 - 0.5 / (1 + ((f - 5e9) / 1e6) ** 2), axes="freq")
    p = data_dir / "r04.lbd"
    d.save(p)
    client.put("/api/file/plot", json={"path": str(p), "style_name": "talk", "spec": {
        "kind": "curve", "annotations": [{"mark": "vline", "x": 5e9}, {"method": "axvline", "args": [5.0]}]}}).raise_for_status()
    before = lbd.load(p).style_base
    client.put("/api/styles/talk", json={"preset": {"quantities": {"freq": {"prefix": "M"}}}}).raise_for_status()
    r = client.post("/api/styles/talk/files", json={"paths": [str(p)]}).json()
    assert r["updated"] == []
    assert r["skipped"][0]["reason"].startswith("its annotations[1] (axvline) is written for the horizontal axis in GHz; "
                                                "with this style it shows MHz")
    assert lbd.load(p).style_base == before


def test_a_file_being_measured_is_skipped_with_why(client, data_dir):
    client.put("/api/styles/talk", json={"preset": {}}).raise_for_status()
    p = data_dir / "live.lbd.writing"
    p.write_bytes(b"")
    r = client.post("/api/styles/talk/files", json={"paths": [str(p)]}).json()
    assert r["updated"] == [] and "measured" in r["skipped"][0]["reason"]
