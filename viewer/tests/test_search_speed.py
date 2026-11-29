"""The search's speed (plan 22): 20 000 indexed files, a search with 6 parts and one `meta.`
comparison with a unit. The aim is under ~100 ms; the test's limit is generous (a busy computer)
and the times are printed, like the Explore benchmark's."""

import random
import time

import pytest

from lbd_viewer.library import LibraryIndex

N = 20_000
PROJECTS = ["Qubit A", "Qubit B", "Chip 3"]


def _summary(path):
    """A file's summary as server.file_summary gives it, made up from its number (the files are empty)."""
    k = int(path.stem.split("_")[1])
    rng = random.Random(k)
    kind = ["sweep", "decay", "log"][k % 3]
    return {
        "title": f"{kind} {k}", "description": f"{kind} run, {rng.choice(['first', 'repeat', 'check'])}",
        "created": f"20{24 + k % 3}-{1 + k % 12:02d}-{1 + k % 28:02d}T10:00:00+01:00", "id": None, "parent_id": None,
        "writer": "test", "lbd_version": "1.2", "labels": None, "plot": {"kind": "curve"} if k % 7 == 0 else None,
        "axes": [{"name": "x", "unit": "s", "label": "Time", "length": 10 + k % 200, "group": None},
                 {"name": "y", "unit": "V", "label": "Bias", "length": 1 + k % 5, "group": None}],
        "values": [{"name": f"signal_{k % 10}", "unit": "V", "label": "Signal", "axes": ["x", "y"]},
                   {"name": "phase", "unit": "", "label": "", "axes": ["x"]}],
        "meta": {"sample": f"A{k % 40}", "operator": rng.choice(["Ann", "Ben", "Cy"]),
                 "fridge": {"T_mxc": f"{rng.uniform(8, 60):.1f} mK", "stage": rng.randint(1, 4)},
                 "settings": {"averages": rng.choice([1, 4, 16]), "power": f"{rng.randint(-60, 0)} dBm"}},
    }


@pytest.mark.serial
def test_twenty_thousand_files_search_fast(tmp_path):
    root = tmp_path / "data"
    for d in range(20):
        (root / f"d{d}").mkdir(parents=True)
    for k in range(N):
        (root / f"d{k % 20}" / f"file_{k}.lbd").write_bytes(b"")
    ix = LibraryIndex(tmp_path / "db", lambda: [str(root)], lambda: True, summarize=_summary)
    t0 = time.perf_counter()
    ix.scan()
    print(f"\n{N} files indexed in {time.perf_counter() - t0:.0f} s")
    assert ix.list(limit=1)["total"] == N
    query = 'sweep -check date:>=2024-03 points:>100 value:signal has:view meta.fridge.T_mxc:<20mK'
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        out = ix.list(q=query)
        times.append(time.perf_counter() - t0)
    assert 0 < out["total"] < N and not out["problems"]
    best = min(times)
    print(f"search with 6 parts and a meta. comparison: {best * 1000:.0f} ms (best of 5), "
          f"{max(times) * 1000:.0f} ms (worst); {out['total']} files found")
    t0 = time.perf_counter()
    ix.facets(q=query)
    facets = time.perf_counter() - t0
    print(f"facets for it: {facets * 1000:.0f} ms")
    t0 = time.perf_counter()
    ix.suggest("meta.fri", 8)
    ix.suggest("value:sig", 9)
    print(f"two suggestions: {(time.perf_counter() - t0) * 1000:.0f} ms")
    assert best < 0.5          # the aim is ~0.1 s; generous for a computer busy with other work
    assert facets < 2.0
