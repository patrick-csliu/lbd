"""Plan 28, item 24: a file being written into which nothing was measured yet says so, in the
reader's words ("nothing was measured yet"), not "being written"; once no measurement writes it,
also that there is nothing to recover and the file can be deleted."""

from __future__ import annotations

import os
import shutil
import warnings

import pytest

import lbd
from lbd_viewer import server

NOTHING = "nothing was measured yet"


@pytest.fixture()
def empty_writer(data_dir):
    """A measurement started on this computer, before its first point."""
    w = lbd.Writer(data_dir / "empty.lbd", title="empty")
    w.add_axis("t", unit="s", grows=True)
    w.add_value("T", axes="t", unit="K")
    w.start()
    yield data_dir / "empty.lbd.writing"
    with warnings.catch_warnings():                  # (finishing it here is not what is tested)
        warnings.simplefilter("ignore", lbd.LBDWarning)
        try:
            w.close(stopped=True)
        except lbd.LBDError:                         # nothing measured: it may refuse to finish
            pass


def test_while_it_is_measured_here_it_says_so_and_opens(client, empty_writer):
    p = str(empty_writer)
    r = client.get("/api/file", params={"path": p})
    assert r.status_code == 200, r.text
    assert any(NOTHING in w and "first point" in w for w in r.json()["warnings"]), r.json()["warnings"]
    e = client.post("/api/explore", json={"path": p, "width": 400, "height": 300})
    assert e.status_code == 200, e.text
    assert any(NOTHING in w for w in e.json()["warnings"])


def test_once_no_measurement_writes_it_it_is_refused_saying_what_to_do(client, data_dir, empty_writer):
    # a copy: no writer on this computer holds it (as a measurement killed before its first point,
    # or one measured on another computer and synced here)
    copy = data_dir / "copied.lbd.writing"
    shutil.copyfile(empty_writer, copy)
    for r in (client.get("/api/file", params={"path": str(copy)}),
              client.post("/api/explore", json={"path": str(copy), "width": 400, "height": 300})):
        assert r.status_code == 400
        assert NOTHING in r.json()["detail"] and "can be deleted" in r.json()["detail"], r.json()
    client.app.state.lbd.library.scan()
    rows = client.get("/api/library/list", params={"limit": 100}).json()["rows"]
    row = next(x for x in rows if os.path.normcase(x["path"]) == os.path.normcase(str(copy)))
    assert NOTHING in row["error"]


def test_a_stopped_one_says_its_measurement_stopped(client, data_dir, empty_writer, monkeypatch):
    copy = data_dir / "stopped.lbd.writing"
    shutil.copyfile(empty_writer, copy)

    class Stopped:
        def status(self, path, value=None):
            return {"state": "stopped"}

    monkeypatch.setattr(server.live, "shared", lambda: Stopped())
    r = client.get("/api/file", params={"path": str(copy)})
    assert r.status_code == 400
    assert NOTHING in r.json()["detail"] and "stopped before its first point" in r.json()["detail"]
