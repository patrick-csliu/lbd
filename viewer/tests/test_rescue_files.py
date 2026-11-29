"""Plan 28, item 23: a rescue file (name.lbd.rescue, left by a save that failed) is listed by the
Library with a note, shows what it holds, and offers Recover…: it becomes name.lbd again when its
data can make a valid file; beside an existing name.lbd both are kept ("name (rescued).lbd").
Nothing is deleted: the rescue file goes to the Recycle Bin once the new file reads back."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd.io import _rescue
from lbd_viewer import files, scan


def _curve(title: str = "sweep") -> lbd.Dataset:
    d = lbd.Dataset(title=title, description="kept by a failed save")
    d.add_axis("x", np.linspace(0, 1, 20), unit="V")
    d.add_value("y", np.sin(np.linspace(0, 3, 20)), axes="x", unit="A")
    d.meta = {"T_mK": 12}
    d.labels = {"tags": ["kept"]}
    return d


def failed_save(folder: Path) -> Path:
    """The rescue file of a save whose value no longer fits its axis (as lbd writes it)."""
    d = _curve()
    d.values["y"].data = np.ones(5)
    with pytest.raises(lbd.LBDError, match="reads it back, to fix and save"):
        d.save(folder / "failed.lbd")
    return folder / "failed.lbd.rescue"


def fixable(folder: Path, name: str = "fine.lbd") -> Path:
    """A rescue file whose data make a valid file (the rescue written as lbd writes one; such data
    would have saved, so this stands for a rescue whose problem is gone, e.g. read by a newer LBD)."""
    return _rescue(_curve("fine"), folder / name, lbd.LBDError("the disk was full"))


def _row(client, p: Path):
    client.app.state.lbd.library.scan()
    rows = client.get("/api/library/list", params={"limit": 1000}).json()["rows"]
    return next((r for r in rows if os.path.normcase(r["path"]) == os.path.normcase(str(p))), None)


def test_names():
    assert scan.is_rescue("a.lbd.rescue") and scan.is_rescue("a.LBD.2.rescue") and not scan.is_rescue("a.rescue")
    assert scan.rescued_name("a b.lbd.2.rescue") == "a b.lbd" and scan.is_indexed("a.lbd.rescue")


def test_listed_with_its_note_and_what_it_holds(client, data_dir):
    p = failed_save(data_dir)
    row = _row(client, p)
    assert row is not None and not row["error"] and row["title"] == "sweep"
    s = client.get("/api/library/file", params={"path": str(p)}).json()
    assert s["rescue"]["note"].startswith("A save that failed: this is the data that couldn't be saved")
    assert "reads it back, to fix and save" in s["rescue"]["note"] and "not an LBD file" not in str(s)
    assert s["rescue"]["problems"] and s["rescue"]["becomes"] == "failed.lbd"
    assert {v["name"]: v["shape"] for v in s["values"]} == {"y": [5]} and s["axes"][0]["length"] == 20
    assert s["meta"] == {"T_mK": 12}
    # it isn't an .lbd file: Explore, the Figure page and a preview say so, no error a bug
    for r in (client.post("/api/explore", json={"path": str(p), "width": 400, "height": 300}),
              client.post("/api/render", json={"path": str(p)})):
        assert r.status_code == 409 and "rescue file" in r.json()["detail"]
    assert client.get("/api/library/preview", params={"path": str(p)}).json()["state"] == "off"


def test_recover_refuses_data_that_cant_make_a_file_and_changes_nothing(client, data_dir):
    p = failed_save(data_dir)
    before = p.read_bytes()
    r = client.post("/api/file/recover-rescue", json={"path": str(p)})
    assert r.status_code == 409 and "Nothing was changed" in r.json()["detail"], r.text
    assert p.read_bytes() == before and not (data_dir / "failed.lbd").exists()
    assert not list(data_dir.glob("failed.lbd.*.rescue"))          # no second rescue file


def test_recover_makes_the_lbd_file(client, data_dir, monkeypatch):
    p = fixable(data_dir)
    trashed = []
    monkeypatch.setattr(files, "send_to_trash", lambda path: trashed.append(Path(path)))
    r = client.post("/api/file/recover-rescue", json={"path": str(p)})
    assert r.status_code == 200, r.text
    assert Path(r.json()["path"]) == data_dir / "fine.lbd" and not r.json()["beside"]
    d = lbd.load(data_dir / "fine.lbd")
    assert d.title == "fine" and d.values["y"].data.shape == (20,) and d.meta["T_mK"] == 12
    assert d.labels.tags == ["kept"]
    assert trashed == [p]                                           # recycled, never deleted


def test_beside_an_existing_file_both_are_kept(client, data_dir, monkeypatch):
    _curve("the other one").save(data_dir / "fine.lbd")
    p = fixable(data_dir)
    s = client.get("/api/file", params={"path": str(p)}).json()["rescue"]
    assert s["becomes"] == "fine (rescued).lbd" and s["beside"] and not s["problems"]
    monkeypatch.setattr(files, "send_to_trash", lambda path: None)
    r = client.post("/api/file/recover-rescue", json={"path": str(p)})
    assert r.status_code == 200 and Path(r.json()["path"]).name == "fine (rescued).lbd" and r.json()["beside"]
    assert lbd.load(data_dir / "fine.lbd").title == "the other one"
    assert lbd.load(data_dir / "fine (rescued).lbd").title == "fine"


def test_a_rescue_that_cant_be_recycled_stays_and_says_so(client, data_dir, monkeypatch):
    p = fixable(data_dir)

    def no_bin(path):
        raise OSError("no Recycle Bin there")

    monkeypatch.setattr(files, "send_to_trash", no_bin)
    r = client.post("/api/file/recover-rescue", json={"path": str(p)})
    assert r.status_code == 200 and p.exists() and "stays where it is" in r.json()["kept"]
