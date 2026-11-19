"""Plan 20 (20.19): summaries of large data are made when a file is opened and gone when it is
closed. One temporary summary per open (file, version, value, axes, slice, complex), shared by
every view of it; deleted when no view shows it, at viewer exit, and leftovers at start. The wait
is explained; Cancel says what happened, with Try again; a full disk is a message."""

import errno
import threading
import time

from lbd_viewer import memory, summaries
from lbd_viewer.memory import GB, Memory, PartCache
from test_large_view import MAP, FakeMemory, big, little_room, picture  # noqa: F401 (fixture)


def files(c=None):
    c = c or summaries.shared()
    return sorted(c.folder.glob("*")) if c.folder.is_dir() else []


def test_open_draws_and_closing_every_view_deletes_the_summary(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)
    a, _, _ = picture(client, path, MAP)
    assert client.app.state.lbd.explore.get(a).summarised and len(files()) == 1
    b, _, _ = picture(client, path, MAP)                         # a second view: the same summary
    assert len(files()) == 1
    client.delete(f"/api/explore/{a}").raise_for_status()
    assert len(files()) == 1                                     # still shown in b
    r = client.post(f"/api/explore/{b}/render", json={"format": "raw"})
    r.raise_for_status()
    client.delete(f"/api/explore/{b}").raise_for_status()
    assert files() == []                                         # nothing kept


def test_another_plot_in_the_same_view_lets_the_old_summary_go(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)
    sid, _, _ = picture(client, path, MAP)
    before = files()
    r = client.post(f"/api/explore/{sid}/spec", json={"spec": {**MAP, "complex": "phase"}})
    r.raise_for_status()
    after = files()
    assert len(after) == 1 and after != before                   # the phase's summary only
    monkeypatch.setitem(memory._shared, "cache", PartCache(Memory(always_whole=0, system=FakeMemory(room=10 * GB))))
    client.post(f"/api/explore/{sid}/spec", json={"spec": {**MAP, "complex": "real"}}).raise_for_status()
    assert files() == []                                         # drawn whole now: no summary


def test_a_view_closed_for_being_unused_lets_it_go(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)
    sid, _, _ = picture(client, path, MAP)
    client.app.state.lbd.explore.close(sid)
    assert files() == []


def test_viewer_start_deletes_leftovers_and_exit_deletes_the_rest(tmp_path):
    folder = tmp_path / "summaries"
    folder.mkdir()
    (folder / "old.h5").write_bytes(b"x" * 100)                  # after a crash, or an older LBD's kept summaries
    (folder / "half.part").write_bytes(b"x")
    c = summaries.SummaryCache(folder)
    c.remove_leftovers()
    assert files(c) == []
    (folder / "open.h5").write_bytes(b"x")
    c.close()                                                    # the viewer stops
    assert files(c) == []


def test_the_server_deletes_leftovers_at_start(cfg, data_dir):
    from lbd_viewer.catalog import catalog_dir
    from lbd_viewer.server import AppState, create_app

    folder = catalog_dir(cfg.dir) / "summaries"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "leftover.h5").write_bytes(b"x")
    state = AppState(cfg, token="t")
    create_app(state)
    assert not (folder / "leftover.h5").exists()
    (folder / "made.h5").write_bytes(b"x")
    state.close()
    assert not (folder / "made.h5").exists()


def test_the_wait_says_why_and_cancel_offers_try_again(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)
    real = summaries.Job.step

    def slow(self, fraction):
        time.sleep(0.2)
        real(self, fraction)

    monkeypatch.setattr(summaries.Job, "step", slow)
    answer = {}
    body = {"path": str(path), "spec": MAP, "width": 400, "height": 300, "dpr": 1}
    t = threading.Thread(target=lambda: answer.update(r=client.post("/api/explore", json=body)))
    t.start()
    deadline = time.monotonic() + 10
    while not client.get("/api/summaries").json()["making"] and time.monotonic() < deadline:
        time.sleep(0.02)
    job = client.get("/api/summaries").json()["making"][0]
    assert job["need"] > job["free"] >= 0                          # the reason, in numbers
    client.post("/api/summaries/cancel", json={"path": str(path)}).raise_for_status()
    t.join(10)
    r = answer["r"]
    assert r.status_code == 400 and r.json()["again"] is True
    assert "not drawn: preparing it for drawing was cancelled" in r.json()["detail"]
    assert files() == []
    monkeypatch.setattr(summaries.Job, "step", real)
    client.post("/api/explore", json=body).raise_for_status()      # Try again: drawn


def test_a_full_disk_is_a_message(client, big, monkeypatch):  # noqa: F811
    path, _ = big
    little_room(monkeypatch)

    def full(self, f, budget, progress):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(summaries.BigMap, "build", full)
    r = client.post("/api/explore", json={"path": str(path), "spec": MAP, "width": 400, "height": 300, "dpr": 1})
    assert r.status_code == 400
    text = r.json()["detail"]
    assert "can't be written" in text and "Free disk space there" in text and "is free on that disk" in text
    assert "bug" not in text and files() == []


def test_the_summary_settings_are_gone(client):
    s = client.get("/api/state").json()["memory"]
    assert "summary_cache_gb" not in s
    r = client.put("/api/settings", json={"memory": {"summary_cache_gb": 5}})
    assert r.status_code == 400 and "unknown memory setting" in r.json()["detail"]
    assert client.post("/api/summaries/empty").status_code in (404, 405)


def test_settings_from_an_older_lbd_with_the_summary_setting_still_load(cfg):
    import json

    cfg.settings_path.write_text(json.dumps({"memory": {"summary_cache_gb": 20.0, "maximum_gb": 4}}), encoding="utf-8")
    m = cfg.settings()["memory"]
    assert m["maximum_gb"] == 4 and "summary_cache_gb" not in m
