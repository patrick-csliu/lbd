"""Plan 19 (19.7): data too large to show ends with a message that says what happened and what to do,
never a crash, a freeze or "a bug". Small made-up files with the memory made small (no free memory,
data always summarised), so each case runs in a moment."""

import lbd
import numpy as np
import pytest

from lbd import groups
from lbd_viewer import memory
from lbd_viewer.explore import AskFirst, ExploreError
from test_explore import open_view
from test_low_memory import no_free_memory, open_quietly


def big_curve(tmp_path):
    d = lbd.Dataset(title="big curve")
    d.add_axis("t", np.arange(200_000.0))
    d.add_value("v", np.sin(np.arange(200_000.0) / 1e3), axes="t")
    return d.save(tmp_path / "curve.lbd")


def thin_map(tmp_path):
    d = lbd.Dataset(title="thin map")
    d.add_axis("y", np.arange(2.0))
    d.add_axis("x", np.arange(2_000_000.0))
    d.add_value("z", np.zeros((2, 2_000_000)), axes=["y", "x"])
    return d.save(tmp_path / "map.lbd")


def test_a_curve_larger_than_memory_is_summarised_and_says_so(monkeypatch, tmp_path):
    no_free_memory(monkeypatch, tmp_path, always_whole=0)
    s = open_quietly(big_curve(tmp_path), {"kind": "curve"})
    assert s.summarised
    assert any("these curves are shown from a summary" in n for n in s.take_notes())
    with pytest.raises(AskFirst, match="Operations on data shown from a summary read all of it"):
        s.apply({"ops": [{"op": "subtract_mean"}]})          # 20.9: asked first (test_memory_rule.py)


def test_a_long_thin_map_larger_than_memory_says_what_to_do(monkeypatch, tmp_path):
    no_free_memory(monkeypatch, tmp_path, always_whole=0)
    with pytest.raises(ExploreError, match="don't fit in the memory available; free some memory or set a larger maximum"):
        open_quietly(thin_map(tmp_path), {"kind": "heatmap", "x": "x", "y": "y"})


def test_a_variable_sweep_too_large_as_curves_says_so_before_reading(monkeypatch, tmp_path):
    """Curves of a variable sweep lie on a grid of steps × its longest step: one long step among
    short ones made a grid of 30 GB that failed after half a minute (measured)."""
    monkeypatch.setattr(groups, "PADDED_AT_MOST", 10_000)
    d = lbd.Dataset(title="variable sweep")
    d.add_group("scan")
    d.add_axis("A", group="scan")
    d.add_axis("B", group="scan")
    d.add_value("v", axes=["A", "B"])
    for a in range(200):
        n = 2_000 if a == 0 else 5
        d.write(A=float(a), B=np.arange(float(n)), v=np.zeros(n))
    p = d.save(tmp_path / "sweep.lbd")
    with pytest.raises(lbd.LBDError, match="too large to draw this way. Show it as a Map"):
        open_quietly(p, {"kind": "curve"})
    assert open_quietly(p, {"kind": "heatmap"}).kind == "heatmap"          # as a map it opens


def test_running_out_of_memory_anywhere_is_said_not_a_bug(client, data_dir, monkeypatch):
    from lbd_viewer import explore

    def short(*a, **k):
        raise MemoryError("Unable to allocate 29.8 GiB for an array with shape (2000, 2000000)")

    monkeypatch.setattr(explore.ExploreSession, "__init__", short)
    r = client.post("/api/explore", json={"path": str(big_curve(data_dir)), "spec": {}, "width": 400, "height": 300, "dpr": 1})
    assert r.status_code == 400
    text = r.json()["detail"]
    assert "needs more memory than this computer has free" in text and "Close other programs" in text
    assert "bug" not in text
    assert memory.shared() is not None
