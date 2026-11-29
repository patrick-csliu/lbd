"""Repair (plan 24 decision 5, spec §7.1): a finished file HDF5 still marks as open for writing
(a program stopped while changing it) is refused by every reader with lbd's words; POST
/api/file/repair runs lbd.recover on it: a copy, the mark cleared, checked, put in its place.
Refusals (held, changed meanwhile, nothing to repair) come back with lbd's words as they are.
The label writer leaves such a file alone and says Repair."""

import sys
from pathlib import Path

import lbd
import pytest

from lbd_viewer import files

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "crosslang"))
import broken  # noqa: E402  (the shared broken-file helpers)


@pytest.fixture()
def marked(data_dir):
    return broken.marked_finished(data_dir / "marked.lbd")


def test_a_marked_file_is_said_in_lbds_words_then_repaired(client, marked):
    r = client.get("/api/file", params={"path": str(marked)})
    assert r.status_code >= 400 and "Repair in LBD Viewer" in r.json()["detail"]
    r = client.post("/api/file/repair", json={"path": str(marked)})
    assert r.status_code == 200 and r.json() == {"path": str(marked)}
    info = client.get("/api/file", params={"path": str(marked)}).json()
    assert set(info["values"][i]["name"] for i in range(len(info["values"]))) == {"S", "n"}
    assert [p.name for p in marked.parent.glob("marked*")] == ["marked.lbd"]      # no copy left


def test_refusals_come_back_with_lbds_words(client, data_dir, monkeypatch, marked):
    r = client.post("/api/file/repair", json={"path": str(data_dir / "curve.lbd")})   # not marked
    assert r.status_code == 409 and r.json()["detail"]
    words = "marked.lbd is open in another program; close it there, then repair it."
    monkeypatch.setattr(lbd, "recover", lambda *a, **k: (_ for _ in ()).throw(lbd.LBDFileError(words)))
    r = client.post("/api/file/repair", json={"path": str(marked)})
    assert r.status_code == 409 and r.json()["detail"] == words


def test_only_finished_files_in_the_open_folders(client, data_dir, tmp_path):
    w = data_dir / "run.lbd.writing"
    w.write_bytes(b"")
    r = client.post("/api/file/repair", json={"path": str(w)})
    assert r.status_code == 409 and "Recover" in r.json()["detail"]
    r = client.post("/api/file/repair", json={"path": str(tmp_path / "elsewhere.lbd")})
    assert r.status_code == 403


def test_the_label_writer_leaves_a_marked_file_alone_and_says_repair(tmp_path):
    from lbd_viewer import library_labels as ll
    from lbd_viewer.label_writer import WRITE_AFTER, LabelWriter
    from lbd_viewer.library import LibraryIndex

    a = tmp_path / "A"
    a.mkdir()
    w = lbd.Writer(a / "m.lbd", title="measured")
    w.add_axis("x", [0.0, 1.0])
    w.add_value("y", axes="x")
    w.write(x=0, y=1.0)
    w.write(x=1, y=2.0)
    p = str(w.close().resolve())
    ix = LibraryIndex(tmp_path / "db", lambda: [str(a)], lambda: True)
    ix.scan()
    t = [1000.0]
    writer = LabelWriter(ix, lambda: "in_place", clock=lambda: t[0])
    ix.after_apply.append(writer.check)
    ll.set_labels(ix, [p], {"star": True})
    broken.set_superblock_flags(Path(p), 0x01)               # its program stopped while changing it
    before = Path(p).read_bytes()
    t[0] += WRITE_AFTER + 1
    assert writer.run_due() == 0
    assert "Repair in LBD Viewer" in writer.problems[p]
    assert Path(p).read_bytes() == before
    with pytest.raises(files.DataEditError, match="Repair in LBD Viewer"):
        files.edit_data_file(Path(p), lambda f: None)
