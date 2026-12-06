"""Figure-page pictures and exports are drawn in worker processes (plan 23: F-208, F-212, F-213).

- A figure that draws too long is stopped with "This took too long to draw (more than … s)", and
  other requests (another figure, a heartbeat) answer meanwhile.
- The memory rule as in Explore: more than the maximum set is refused, naming the setting; more
  than the free memory asks first, and Try anyway draws it; a part of a large value that fits is
  drawn by part. Kept parts of other files are dropped before a read is refused (F-213).
"""

import threading
import time

import lbd
import numpy as np
import pytest

from lbd_viewer import memory, server, workers
from lbd_viewer.memory import GB, Memory, PartCache

MB = 1 << 20


def slow_draw(path, *args):
    """In place of workers.draw_figure: a file named slow*.lbd takes 120 s to draw."""
    if "slow" in path:
        time.sleep(120)
    return workers.__dict__["_real_draw"](path, *args)


workers._real_draw = workers.draw_figure


def made_up(monkeypatch, available, maximum=None):
    m = Memory(maximum=maximum, system=lambda: (16 * GB, available), always_whole=0)
    monkeypatch.setitem(memory._shared, "cache", PartCache(m))
    return m


def map_file(folder, name="map.lbd"):
    d = lbd.Dataset(title="map")
    d.add_axis("y", np.linspace(0, 1, 600))
    d.add_axis("x", np.linspace(0, 1, 800))
    d.add_value("z", np.random.default_rng(1).normal(size=(600, 800)), axes=["y", "x"])   # 3.7 MB
    return d.save(folder / name)


def test_a_figure_is_drawn_in_a_worker_with_its_notes(client, data_dir):
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "spec": {"values": ["a"]}})
    assert r.status_code == 200, r.text
    assert r.json()["svg"].startswith("<?xml")
    r = client.post("/api/export", json={"path": str(data_dir / "curve.lbd"), "spec": {}, "format": "png"})
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    # a plot that can't be made is refused with its reason, as before
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "spec": {"kind": "heatmap"}})
    assert r.status_code == 400 and "heat" in r.json()["detail"].lower()


def every_worker_ready(pool):
    """Wait until each of the pool's workers has started and warmed up (seconds on a busy computer):
    one short task per worker, all at once (each holds its worker a moment, so each goes to another
    worker), without a time limit. A figure's limit counts from when its worker gets it, so a test
    that times a figure starts it only on a ready worker."""
    done = []
    threads = [threading.Thread(target=lambda: done.append(pool.run(time.sleep, 0.5, limit=None)))
               for _ in range(pool.size)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert len(done) == pool.size, "the workers didn't start within 2 minutes"


def test_a_figure_that_draws_too_long_is_stopped_and_others_answer(client, data_dir, monkeypatch):
    """The limit is 8 s here (60 s in LBD): room for the other figure to be drawn on a busy computer
    while the slow one still draws, which is what is checked (not a time)."""
    monkeypatch.setattr(workers, "draw_figure", slow_draw)
    monkeypatch.setattr(server, "RENDER_LIMIT", 8.0)
    (data_dir / "slow.lbd").write_bytes((data_dir / "curve.lbd").read_bytes())
    pool = workers.shared()
    pool.start()
    every_worker_ready(pool)
    replaced = pool.replaced
    answer = {}

    def slow():
        answer["r"] = client.post("/api/render", json={"path": str(data_dir / "slow.lbd"), "spec": {}})

    t = threading.Thread(target=slow)
    t.start()
    time.sleep(0.5)
    r = client.post("/api/heartbeat")
    assert r.status_code == 200
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "spec": {"values": ["b"]}})
    assert r.status_code == 200, r.text
    assert t.is_alive() and "r" not in answer        # answered while the slow one still drew
    t.join(60)
    r = answer["r"]
    assert r.status_code == 400
    assert r.json()["detail"].startswith("This took too long to draw (more than 8 s): the figure of slow.lbd")
    # the stopped worker was replaced: figures draw again (once the new worker has started)
    assert pool.replaced == replaced + 1
    every_worker_ready(pool)
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "spec": {}})
    assert r.status_code == 200, r.text


def test_a_figure_above_the_maximum_is_refused_naming_the_setting(client, data_dir, monkeypatch):
    p = map_file(data_dir)
    made_up(monkeypatch, available=10 * GB, maximum=1 * MB)
    for route in ("/api/render", "/api/export"):
        r = client.post(route, json={"path": str(p), "spec": {"kind": "heatmap"}, "format": "png"
                                     if route == "/api/export" else "svg"})
        assert r.status_code == 400, r.text
        assert "maximum set for LBD in Settings → Memory" in r.json()["detail"]
        assert "drawing the figure of map.lbd" in r.json()["detail"]


def test_a_figure_above_the_free_memory_asks_first(client, data_dir, monkeypatch):
    p = map_file(data_dir)
    made_up(monkeypatch, available=1 * MB)
    body = {"path": str(p), "spec": {"kind": "heatmap"}}
    r = client.post("/api/render", json=body)
    assert r.status_code == 409, r.text
    assert r.json()["ask"]["need"] >= 3 * MB
    assert r.json()["detail"].startswith("Drawing the figure of map.lbd needs about")
    r = client.post("/api/render", json=body, headers={"X-LBD-Try-Anyway": "1"})
    assert r.status_code == 200, r.text


def test_a_part_that_fits_is_drawn_by_part(client, data_dir, monkeypatch):
    d = lbd.Dataset(title="cube")
    d.add_axis("a", np.arange(20.0))
    d.add_axis("b", np.arange(100.0))
    d.add_axis("c", np.arange(100.0))
    d.add_value("T", np.random.default_rng(2).normal(size=(20, 100, 100)), axes=["a", "b", "c"])   # 1.5 MB
    p = d.save(data_dir / "big cube.lbd")
    made_up(monkeypatch, available=10 * GB, maximum=MB // 2)
    r = client.post("/api/render", json={"path": str(p), "spec": {"kind": "heatmap", "index": {"a": 3}}})
    assert r.status_code == 200, r.text            # one 100 × 100 slice: 80 kB


def test_kept_parts_are_dropped_before_a_read_is_refused():
    """F-213: parts of another file kept in the cache fill the maximum; a new read that fits the
    maximum goes ahead, the old parts dropped."""
    m = Memory(maximum=10 * MB, system=lambda: (16 * GB, 16 * GB), always_whole=0)
    cache = PartCache(m)
    for k in range(4):
        cache.put(("other.lbd", "v", k), np.zeros(2 * MB // 8))
    assert cache.bytes == 8 * MB
    memory.need(6 * MB, "reading the axes of long.lbd whole", m)     # no ExploreError
    assert cache.bytes <= 4 * MB
    with pytest.raises(Exception, match=r"maximum set .* \(10 MB, 10 MB of it unused now\)"):
        memory.need(11 * MB, "reading the axes of long.lbd whole", m)
