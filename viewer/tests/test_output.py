"""/api/output (plan 30 §3d.3): the log's views (filters by cause), new lines after an id, a long
poll; the page's shown messages written; Report it for a file's message, without its data."""

import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
from lbd.io import LBD_BUG, THE_COMPUTER, YOUR_ACTION, YOUR_FILE
from lbd_viewer import log
from lbd_viewer.server import AppState, create_app

# numbers no message would hold by chance: none of them may reach a log line or a report
KNOWN = [123.456789, 987.654321, 31415.9265]


@pytest.fixture()
def app(cfg, data_dir):
    client = TestClient(create_app(AppState(cfg, token="t")), base_url="http://127.0.0.1:8000",
                        raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    return client


def _texts(client, view, after=None):
    r = client.get("/api/output", params={"view": view, **({"after": after} if after else {})})
    r.raise_for_status()
    return r.json()


def test_each_view_shows_only_its_causes(app):
    for cause in (YOUR_ACTION, YOUR_FILE, THE_COMPUTER, LBD_BUG):
        app.post("/api/output", json={"cause": cause, "text": f"about {cause}", "where": "Explore · x.lbd"}).raise_for_status()
    files = _texts(app, "files")
    causes = {line["cause"] for line in files["lines"]}
    assert causes <= {YOUR_ACTION, YOUR_FILE, THE_COMPUTER} and {YOUR_ACTION, YOUR_FILE, THE_COMPUTER} <= causes
    lbd_view = _texts(app, "lbd")
    assert {line["cause"] for line in lbd_view["lines"]} <= {log.PROGRAM, LBD_BUG}
    assert any(line["text"].startswith("LBD Viewer") and "started" in line["text"] for line in lbd_view["lines"])
    everything = _texts(app, "all")
    assert len(everything["lines"]) == len(files["lines"]) + len(lbd_view["lines"])
    ids = [line["id"] for line in everything["lines"]]
    assert ids == sorted(ids, key=log._key)                        # time order
    assert [v["id"] for v in everything["views"]] == ["files", "lbd", "all"]
    assert everything["version"] and everything["file"].endswith("viewer.log")
    assert "Explore · x.lbd: about your file" in [line["text"] for line in files["lines"]]


def test_after_gives_only_new_lines(app):
    last = _texts(app, "all")["lines"][-1]["id"]
    app.post("/api/output", json={"cause": YOUR_FILE, "text": "a new one"})
    assert [line["text"] for line in _texts(app, "all", after=last)["lines"]] == ["a new one"]


def test_a_long_poll_answers_when_a_line_is_written(app):
    last = _texts(app, "all")["lines"][-1]["id"]
    threading.Timer(0.5, lambda: log.write("Warning", "late", cause=YOUR_ACTION)).start()
    t0 = time.monotonic()
    r = app.get("/api/output", params={"view": "all", "after": last, "wait": 10}).json()
    assert [line["text"] for line in r["lines"]] == ["late"] and time.monotonic() - t0 < 8


def test_an_unknown_view_or_cause_is_refused(app):
    assert app.get("/api/output", params={"view": "nope"}).status_code == 400
    assert app.post("/api/output", json={"cause": "the weather", "text": "x"}).status_code == 400


def test_never_a_data_value_in_a_line_or_a_report(app, data_dir):
    d = lbd.Dataset(title="known")
    d.add_axis("t", np.array(KNOWN), unit="s")
    d.add_value("v", np.array(KNOWN) * 2, axes="t", unit="V")
    d.meta["note"] = "a private note"
    p = data_dir / "known.lbd"
    d.save(p)
    app.get("/api/file", params={"path": str(p)})
    app.post("/api/render", json={"path": str(p), "spec": {"kind": "no such kind"}})
    app.post("/api/render", json={"path": str(p), "spec": {"axes": {"xlim": [1, "x"]}}})
    report = app.post("/api/output/report", json={"path": str(p), "message": "its id is not a UUID"}).json()["text"]
    text = "\n".join(f"{line['text']}\n{line['detail']}" for line in _texts(app, "all")["lines"]) + report
    for x in [*KNOWN, *(2 * np.array(KNOWN))]:
        assert f"{x:g}"[:6] not in text and str(x)[:6] not in text
    assert "a private note" not in report and "known" not in report.replace("known.lbd", "")
    assert "Message: its id is not a UUID" in report and "known.lbd" in report and "v: float64 (3,)" in report
    assert "LBD Viewer" in report


def test_report_of_a_file_outside_the_folders_is_refused(app, tmp_path):
    assert app.post("/api/output/report", json={"path": str(tmp_path / "x.lbd"), "message": "m"}).status_code == 403
