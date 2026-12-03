"""Plan 20 (20.7, 20.9): the one rule for reading something whole that may not fit in memory.

It fits in the free memory → done; more than the free memory and no maximum set → the page asks
first ("Try anyway" sends the request again, permitted); more than the maximum set → refused,
naming the setting; a MemoryError anyway → a message. Used for an axis (always read whole), and
on data shown from a summary for operations, chosen map rows, several values in one curve plot
and an unwrapped phase. Small made-up files, with a made-up memory size."""

import lbd
import numpy as np
import pytest

from lbd_viewer import memory, summaries
from lbd_viewer.explore import AskFirst, ExploreError
from lbd_viewer.memory import GB, Memory, PartCache
from test_low_memory import open_quietly

MB = 1 << 20


class Made:
    """A made-up computer: `available` bytes free, changeable while a test runs."""

    def __init__(self, available: int):
        self.available = available

    def __call__(self):
        return 16 * GB, self.available


def made_up(monkeypatch, tmp_path, available=0, maximum=None):
    """The viewer's memory: `available` bytes free (always-whole off, so small files count as
    large), summaries in `tmp_path`."""
    system = Made(available)
    m = Memory(maximum=maximum, system=system, always_whole=0)
    monkeypatch.setitem(memory._shared, "cache", PartCache(m))
    monkeypatch.setitem(summaries._shared, "cache", summaries.SummaryCache(tmp_path / "summaries"))
    return system, m


def curve_file(tmp_path, n=200_000, values=("v",)):
    d = lbd.Dataset(title="long curve")
    d.add_axis("t", np.arange(float(n)))
    for k, name in enumerate(values):
        d.add_value(name, np.sin(np.arange(n) / 1e3 + k), axes="t")
    return d.save(tmp_path / "curve.lbd", overwrite=True)


def map_file(tmp_path):
    d = lbd.Dataset(title="map")
    d.add_axis("y", np.linspace(0, 1, 600))
    d.add_axis("x", np.linspace(0, 1, 800))
    d.add_value("z", np.random.default_rng(1).normal(size=(600, 800)), axes=["y", "x"])
    return d.save(tmp_path / "map.lbd", overwrite=True)


def complex_curves(tmp_path):
    d = lbd.Dataset(title="phase")
    d.add_axis("r", np.arange(4.0))
    d.add_axis("t", np.arange(100_000.0))
    d.add_value("s", np.exp(1j * np.arange(100_000) / 50)[None, :] * np.ones((4, 1)), axes=["r", "t"])
    return d.save(tmp_path / "phase.lbd", overwrite=True)


# -- the rule itself -------------------------------------------------------------------------------

def test_the_rule_fits_asks_refuses():
    m = Memory(system=lambda: (16 * GB, 8 * GB), always_whole=0)
    memory.need(4 * GB, "reading it", m)                                    # fits: nothing said
    with pytest.raises(AskFirst) as e:
        memory.need(12 * GB, "reading the axis 't' whole", m)
    text = str(e.value)
    assert text.startswith("Reading the axis 't' whole needs about 12 GB; 8.0 GB is free.")
    assert "Your computer may slow down, and a measurement running on it may be disturbed." in text
    assert (e.value.need, e.value.free) == (12 * GB, 8 * GB)
    with memory.permitted():                                                  # Try anyway
        memory.need(12 * GB, "reading it", m)
    with pytest.raises(AskFirst):                                             # for that request only
        memory.need(12 * GB, "reading it", m)


def test_above_the_maximum_is_refused_naming_the_setting_even_when_permitted():
    m = Memory(maximum=2 * GB, system=lambda: (16 * GB, 8 * GB), always_whole=0)
    with memory.permitted(), pytest.raises(ExploreError, match=r"more than the maximum set for LBD in Settings → Memory") as e:
        memory.need(3 * GB, "reading it", m)
    assert not isinstance(e.value, AskFirst)


def test_small_data_always_fits():
    memory.need(10 * MB, "reading it", Memory(system=lambda: (16 * GB, 0)))


def test_running_out_anyway_is_a_message():
    m = Memory(system=lambda: (16 * GB, 8 * GB), always_whole=0)
    with pytest.raises(ExploreError, match="reading it ran out of memory .* Close other programs and try again"):
        with memory.whole(GB, "reading it", m):
            raise MemoryError("Unable to allocate 1 GiB")


# -- an axis (20.7) ----------------------------------------------------------------------------------

def test_an_axis_that_fits_is_drawn(monkeypatch, tmp_path):
    made_up(monkeypatch, tmp_path, available=GB)
    assert open_quietly(curve_file(tmp_path), {"kind": "curve"}).kind == "curve"


def test_an_axis_larger_than_the_free_memory_asks_and_try_anyway_draws(monkeypatch, tmp_path):
    p = curve_file(tmp_path)
    made_up(monkeypatch, tmp_path, available=MB)
    with pytest.raises(AskFirst, match="Reading the axes of curve.lbd whole needs about 3 MB; 1 MB is free"):
        open_quietly(p, {"kind": "curve"})
    with memory.permitted():
        s = open_quietly(p, {"kind": "curve"})
    assert s.kind == "curve" and len(s.data.axes["t"].data) == 200_000


def test_an_axis_above_the_maximum_is_refused(monkeypatch, tmp_path):
    p = curve_file(tmp_path)
    made_up(monkeypatch, tmp_path, available=GB, maximum=MB)
    with pytest.raises(ExploreError, match="the axes of curve.lbd whole needs about 3 MB, more than the maximum set"):
        open_quietly(p, {"kind": "curve"})


def test_an_axis_running_out_of_memory_is_a_message(monkeypatch, tmp_path):
    p = curve_file(tmp_path)
    made_up(monkeypatch, tmp_path, available=GB)

    def short(*a, **k):
        raise MemoryError("Unable to allocate 30 GiB")

    monkeypatch.setattr(lbd, "info", short)
    with pytest.raises(ExploreError, match="reading the axes of curve.lbd whole ran out of memory"):
        open_quietly(p, {"kind": "curve"})


def test_a_preview_never_asks(monkeypatch, tmp_path):
    p = curve_file(tmp_path)
    made_up(monkeypatch, tmp_path, available=MB)
    with pytest.raises(ExploreError, match="too much for a preview; open it in Explore") as e:
        open_quietly(p, saved_view=False, summarise=False, bare=True)
    assert not isinstance(e.value, AskFirst)


# -- the whole of a summarised value (20.9) ----------------------------------------------------------

def opened_summarised(monkeypatch, tmp_path, path, spec, maximum=None):
    """Opened with almost no free memory (the axes fit; the data is summarised)."""
    system, m = made_up(monkeypatch, tmp_path, available=4 * MB, maximum=maximum)
    s = open_quietly(path, spec)
    assert s.summarised
    return system, s


@pytest.mark.parametrize("which", ["curve", "heatmap"])
def test_operations_on_summarised_data(monkeypatch, tmp_path, which):
    path, spec = (curve_file(tmp_path), {"kind": "curve"}) if which == "curve" else (map_file(tmp_path), {"kind": "heatmap"})
    system, s = opened_summarised(monkeypatch, tmp_path, path, spec)
    ops = {"ops": [{"op": "subtract_mean"}]}
    with pytest.raises(AskFirst, match="Operations on data shown from a summary read all of it"):
        s.apply(ops)
    with memory.permitted():                         # Try anyway: done, drawn from memory
        s.apply(ops)
    assert s.ops_result is not None and s.ops_result.applied and not s.summarised
    s.render(None, None, "max", "raw", False)
    s.apply({"ops": []})                             # off again: the summary
    assert s.summarised


def test_operations_on_summarised_data_when_memory_is_free_again(monkeypatch, tmp_path):
    system, s = opened_summarised(monkeypatch, tmp_path, curve_file(tmp_path), {"kind": "curve"})
    system.available = GB                            # other programs closed meanwhile: it fits
    s.apply({"ops": [{"op": "subtract_mean"}]})
    assert s.ops_result.applied


def test_operations_on_summarised_data_above_the_maximum(monkeypatch, tmp_path):
    system, s = opened_summarised(monkeypatch, tmp_path, map_file(tmp_path), {"kind": "heatmap"}, maximum=2 * MB)
    with memory.permitted(), pytest.raises(ExploreError, match="more than the maximum set for LBD in Settings → Memory"):
        s.apply({"ops": [{"op": "subtract_mean"}]})


def test_choosing_rows_of_a_summarised_map(monkeypatch, tmp_path):
    system, s = opened_summarised(monkeypatch, tmp_path, map_file(tmp_path), {"kind": "heatmap"})
    rows = {"select": {"y": [0, 1, 2]}}
    with pytest.raises(AskFirst, match="Choosing rows of this map .* reads all of it, which needs about"):
        s.apply(rows)
    with memory.permitted():
        s.apply(rows)
    data, meta = s.render(None, None, "max", "raw", False)
    assert s.summarised and meta["width"] > 0       # the rows drawn from memory; the summary kept
    s.apply({"select": {}})                         # all rows again: from the summary
    s.render(None, None, "max", "raw", False)
    system.available = 0
    with pytest.raises(AskFirst):
        s.apply(rows)
    system.available = GB
    s.apply(rows)


def test_choosing_rows_of_a_summarised_map_above_the_maximum(monkeypatch, tmp_path):
    system, s = opened_summarised(monkeypatch, tmp_path, map_file(tmp_path), {"kind": "heatmap"}, maximum=2 * MB)
    with memory.permitted(), pytest.raises(ExploreError, match="more than the maximum set"):
        s.apply({"select": {"y": [0]}})


def test_several_values_in_one_curve_plot(monkeypatch, tmp_path):
    p = curve_file(tmp_path, values=("a", "b", "c"))
    system, _ = made_up(monkeypatch, tmp_path, available=4 * MB)
    spec = {"kind": "curve", "values": ["a", "b", "c"]}
    with pytest.raises(AskFirst, match="Several values in one plot reads these curves whole"):
        open_quietly(p, spec)
    with memory.permitted():
        s = open_quietly(p, spec)
    assert not s.summarised and len(s.model.lines) == 3
    s.set_spec({**spec, "index": {}})               # read already: not asked again
    system.available = GB
    assert not open_quietly(p, spec).summarised     # fits: done
    made_up(monkeypatch, tmp_path, available=4 * MB, maximum=4 * MB)
    with memory.permitted(), pytest.raises(ExploreError, match="more than the maximum set"):
        open_quietly(p, spec)


def test_an_unwrapped_phase_of_summarised_curves(monkeypatch, tmp_path):
    p = complex_curves(tmp_path)
    made_up(monkeypatch, tmp_path, available=4 * MB)
    spec = {"kind": "curve", "x": "t", "series": "r", "complex": "phase_unwrap"}
    with pytest.raises(AskFirst, match="An unwrapped phase reads these curves whole"):
        open_quietly(p, spec)
    with memory.permitted():
        s = open_quietly(p, spec)
    y = np.asarray(s.model.lines[0][0])
    assert not s.summarised and y[-1] > 100        # unwrapped: keeps growing
    made_up(monkeypatch, tmp_path, available=4 * MB, maximum=4 * MB)
    with memory.permitted(), pytest.raises(ExploreError, match="more than the maximum set"):
        open_quietly(p, spec)


# -- over HTTP: the question and Try anyway -------------------------------------------------------

def test_the_page_is_asked_and_try_anyway_opens(client, data_dir, monkeypatch, tmp_path):
    p = curve_file(data_dir)
    made_up(monkeypatch, tmp_path, available=MB)
    body = {"path": str(p), "spec": {"kind": "curve"}, "width": 400, "height": 300, "dpr": 1}
    r = client.post("/api/explore", json=body)
    assert r.status_code == 409
    j = r.json()
    assert "needs about 3 MB; 1 MB is free" in j["detail"] and j["ask"]["need"] > j["ask"]["free"]
    r = client.post("/api/explore", json=body, headers={"X-LBD-Try-Anyway": "1"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]
    r = client.post(f"/api/explore/{sid}/render", json={"settings": {"ops": [{"op": "subtract_mean"}]}})
    assert r.status_code == 409 and "Operations on data shown from a summary" in r.json()["detail"]
    r = client.post(f"/api/explore/{sid}/render", json={"settings": {"ops": [{"op": "subtract_mean"}]}},
                    headers={"X-LBD-Try-Anyway": "1"})
    assert r.status_code == 200, r.text
