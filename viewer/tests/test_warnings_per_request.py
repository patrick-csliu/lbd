"""Plan 28, item 25: LBD's warnings are gathered per request, not in a store every thread shares.

Python's `warnings.catch_warnings` is shared by all threads: two pages opening files at once could
get each other's warnings. The viewer gathers each request's own (lbd gives a warning to the
hearing set in the request's context), and `/api/render` and `/api/kinds` read the file inside it.
"""

from __future__ import annotations

import shutil
import sys
import threading
import warnings
from pathlib import Path

import h5py
import pytest

import lbd
from lbd_viewer.server import collect_warnings, leave_out_warnings, quiet_writing

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests" / "crosslang"))
import broken  # noqa: E402  (the broken-file cases of the cross-language tests)


def _case(folder: Path, name: str) -> Path:
    """The broken-file case `name` (broken.CASES) as `folder/name.lbd`."""
    valid = folder / "valid.lbd"
    if not valid.exists():
        broken.base(valid)
    p = folder / f"{name}.lbd"
    shutil.copyfile(valid, p)
    with h5py.File(p, "r+") as f:
        broken.CASES[name].change(f)
    return p


@pytest.fixture()
def two(data_dir):
    """Two files whose headers warn, each differently: an id that isn't a UUID, a created that
    isn't a date."""
    return _case(data_dir, "id_not_uuid"), _case(data_dir, "created_not_iso")


def test_two_threads_at_once_each_get_only_their_own(two):
    """Both are inside their gathering at the same time, and each reads its file there: each
    gets its own file's warning, and only that."""
    both_in, both_read = threading.Barrier(2, timeout=10), threading.Barrier(2, timeout=10)
    got = {}

    def open_one(p: Path) -> None:
        with collect_warnings() as found:
            both_in.wait()                   # the other thread is gathering too
            lbd.info(p)
            both_read.wait()                 # and has read its file
        got[p.name] = found

    threads = [threading.Thread(target=open_one, args=(p,)) for p in two]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert set(got) == {p.name for p in two}
    for p in two:
        assert len(got[p.name]) == 1 and got[p.name][0].startswith(p.name), got


def test_the_routes_at_once_from_two_threads(client, two):
    """Through the routes, many times at once: each answer has its own file's warning only."""
    out, errors = [], []

    def ask(p: Path) -> None:
        try:
            for _ in range(10):
                r = client.get("/api/file", params={"path": str(p)})
                r.raise_for_status()
                out.append((p.name, r.json()["warnings"]))
        except Exception as e:                       # noqa: BLE001 - said by the assert below
            errors.append(e)

    threads = [threading.Thread(target=ask, args=(p,)) for p in two for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not errors and len(out) == 40
    for name, warns in out:
        assert len(warns) == 1 and warns[0].startswith(name), (name, warns)


def test_render_and_kinds_read_inside_the_gathering(client, two):
    """`/api/render` (also with a complete style, which reads no header first) and `/api/kinds`
    say the file's warning (under pytest's rule an unheard one would be an error, a 500)."""
    p = two[0]
    spec = {"kind": "curve", "values": ["S"], "x": "freq"}
    for body in ({"path": str(p), "spec": spec}, {"path": str(p), "spec": spec, "style_complete": True}):
        r = client.post("/api/render", json=body)
        assert r.status_code == 200, r.text
        assert any("is not a UUID" in w for w in r.json()["warnings"]), r.json()["warnings"]
    r = client.post("/api/kinds", json={"path": str(p)})
    assert r.status_code == 200, r.text
    assert any("is not a UUID" in w for w in r.json()["warnings"])


def test_a_block_inside_that_leaves_some_out_is_respected():
    """Inside a gathering, a block that leaves LBD's warnings out with a hearing of its own
    (lbd.io._quiet, leave_out_warnings, quiet_writing) still does; the rest is gathered; nested
    gatherings each keep their own."""
    with collect_warnings() as found:
        with lbd.io._quiet(lbd.LBDWarning):
            lbd.io._warn("left out by lbd")
        with lbd.io._quiet(lbd.LBDWarning, ".*only this"):
            lbd.io._warn("x: only this is left out")
            lbd.io._warn("said through a narrow _quiet")
        with leave_out_warnings():
            lbd.io._warn("left out by the viewer")
        with quiet_writing():
            lbd.io._warn("x.lbd.writing is still being written")
            lbd.io._warn("said through quiet_writing")
        with collect_warnings() as inner:
            lbd.io._warn("the inner one's")
        lbd.io._warn("gathered")
        lbd.io._warn("gathered")
    assert inner == ["the inner one's"]
    assert found == ["said through a narrow _quiet", "said through quiet_writing", "gathered"]


def test_another_threads_filter_takes_none_of_a_requests_warnings():
    """Python's warning filters are shared by every thread: a filter another thread sets for a
    moment to leave its own warnings out (the Library reading a file in the background) took a
    request's warnings at that moment too, and the file's summary said nothing (Linux CI)."""
    go, inside, done = threading.Event(), threading.Event(), threading.Event()

    def other():
        go.wait(10)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", lbd.LBDWarning)
            inside.set()
            done.wait(10)

    t = threading.Thread(target=other)
    t.start()
    try:
        with collect_warnings() as found:
            go.set()                          # the other thread's filter comes while this request runs
            assert inside.wait(10)
            lbd.io._warn("this request's")
    finally:
        done.set()
        t.join()
    assert found == ["this request's"]


def test_outside_a_gathering_warnings_go_to_python():
    with pytest.warns(lbd.LBDWarning, match="not gathered"):
        lbd.io._warn("not gathered")
