"""Plan 19 (19.15 step 2): an Explore session of a file being measured adds only the new rows
(read from the file being written) instead of opening it anew; the picture is the same as a
session opened afresh on the file as it is now."""

import lbd
import numpy as np
import pytest
from lbd.plot.style import Style

from lbd_viewer.explore import ExploreSession
from lbd_viewer.server import file_version

# a file being measured says so in the viewer's status line, not as this warning
pytestmark = pytest.mark.filterwarnings("ignore:.*is still being written:lbd.io.LBDWarning")


def pixels(s):
    data, meta = s.render(None, None, "max", "raw", False)
    return np.frombuffer(data, dtype=np.uint8), meta


@pytest.mark.parametrize("kind, spec", [("curve", {"kind": "curve", "x": "t", "series": "none"}),
                                        ("map", {"kind": "heatmap", "x": "f", "y": "t"})])
def test_rows_added_are_read_and_drawn_as_a_fresh_session_draws_them(tmp_path, kind, spec):
    w = lbd.Writer(tmp_path / f"{kind}.lbd", title=kind)
    w.add_axis("t", grows=True)
    w.add_axis("f", np.linspace(0, 1, 30))
    w.add_value("v", axes=["t", "f"])
    rng = np.random.default_rng(1)
    try:
        for i in range(5):
            w.write(t=float(i), v=rng.normal(size=30))
        w.flush()
        path = w.writing_path
        s = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        for i in range(5, 40):
            w.write(t=float(i), v=rng.normal(size=30))
            if i % 7 == 0:
                w.flush()
                assert s.extend(file_version(path))                  # done here, no new session
        w.flush()
        assert s.extend(file_version(path))
        fresh = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        assert len(s.flat_data.axes["t"].data) == len(fresh.flat_data.axes["t"].data) == 40
        a, meta_a = pixels(s)
        b, meta_b = pixels(fresh)
        assert meta_a["full"] == meta_b["full"] and np.array_equal(a, b)
        s.close()
        fresh.close()
    finally:
        w.close()


def test_operations_or_a_finished_file_are_opened_anew(tmp_path):
    w = lbd.Writer(tmp_path / "ops.lbd", title="ops")
    w.add_axis("t", grows=True)
    w.add_value("v", axes="t")
    try:
        w.write(t=0.0, v=1.0)
        w.write(t=1.0, v=2.0)
        w.flush()
        s = ExploreSession(w.writing_path, file_version(w.writing_path), {"kind": "curve"}, Style(), 400, 300, 1)
        s.apply({"ops": [{"op": "subtract_mean"}]})
        w.write(t=2.0, v=3.0)
        w.flush()
        assert not s.extend(file_version(w.writing_path))                     # all the data: the page reopens it
        s.close()
    finally:
        w.close()


# -- the cost follows the new rows (20.6) -------------------------------------------------------------

def _no_full_prepare(monkeypatch):
    """Counts set_spec: an update added in place doesn't prepare everything again."""
    calls = []
    real = ExploreSession.set_spec

    def counted(self, spec):
        calls.append(spec)
        return real(self, spec)

    monkeypatch.setattr(ExploreSession, "set_spec", counted)
    return calls


@pytest.mark.parametrize("kind, spec, columns", [
    ("one long curve", {"kind": "curve", "x": "t"}, 1),
    ("traces", {"kind": "curve", "x": "t", "series": "f"}, 30),
    ("map", {"kind": "heatmap", "x": "f", "y": "t"}, 30),
])
def test_rows_added_in_pieces_are_drawn_as_a_full_redraw_without_preparing_all(tmp_path, monkeypatch, kind, spec, columns):
    w = lbd.Writer(tmp_path / "live.lbd", title=kind)
    w.add_axis("t", grows=True)
    if columns > 1:
        w.add_axis("f", np.linspace(0, 1, columns))
    w.add_value("v", axes=["t", "f"] if columns > 1 else "t")
    rng = np.random.default_rng(2)
    per = 1000 if kind != "map" else 20
    try:
        t = 0
        def write(k):
            nonlocal t
            for _ in range(k):
                w.write(t=float(t), v=rng.normal(size=columns) if columns > 1 else float(rng.normal()))
                t += 1
        write(6 * per)
        w.flush()
        path = w.writing_path
        s = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        pixels(s)
        calls = _no_full_prepare(monkeypatch)
        for _ in range(4):
            write(per)
            w.flush()
            assert s.extend(file_version(path))
            pixels(s)
        assert calls == []                                         # added in place every time
        fresh = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        a, meta_a = pixels(s)
        b, meta_b = pixels(fresh)
        assert meta_a["full"] == meta_b["full"] and np.array_equal(a, b)
        if kind != "map":
            assert s.pyramids and fresh.pyramids                   # long curves: from their pyramid
        s.close()
        fresh.close()
    finally:
        w.close()


def test_a_variable_sweep_being_measured_is_prepared_again_and_drawn_the_same(tmp_path):
    """An axis group (a variable sweep) isn't added in place: the session prepares it again
    (or the page opens it anew); the picture is the same as a fresh one."""
    w = lbd.Writer(tmp_path / "sweep.lbd", title="sweep")
    w.add_group("scan")
    w.add_axis("A", group="scan")
    w.add_axis("B", group="scan")
    w.add_value("v", axes=["A", "B"])
    try:
        for a in range(4):
            w.write(A=float(a), B=np.arange(3.0 + a), v=np.arange(3.0 + a) * a)
        w.flush()
        path = w.writing_path
        s = ExploreSession(path, file_version(path), {"kind": "curve"}, Style(), 400, 300, 1)
        for a in range(4, 8):
            w.write(A=float(a), B=np.arange(3.0 + a), v=np.arange(3.0 + a) * a)
        w.flush()
        if not s.extend(file_version(path)):                       # the page opens it again
            s.close()
            s = ExploreSession(path, file_version(path), {"kind": "curve"}, Style(), 400, 300, 1)
        fresh = ExploreSession(path, file_version(path), {"kind": "curve"}, Style(), 400, 300, 1)
        a, meta_a = pixels(s)
        b, meta_b = pixels(fresh)
        assert meta_a["full"] == meta_b["full"] and np.array_equal(a, b)
        s.close()
        fresh.close()
    finally:
        w.close()


# -- F-600: a map with planned axes is filled in place, its rows never grow -----------------------------

@pytest.mark.parametrize("spec", [{"kind": "heatmap", "values": ["v"], "x": "f", "y": "p", "complex": "db"},
                                  {"kind": "curve", "values": ["v"], "x": "f", "series": "p", "complex": "db"}])
def test_a_map_of_planned_size_filled_in_place_shows_the_new_rows(tmp_path, spec):
    """F-600: the value is made at its full planned size (12 × 30) and its rows are filled one
    after the other; only the time log grows. After `extend`, the data and the picture are those
    of a session opened afresh: the rows written since are read again."""
    w = lbd.Writer(tmp_path / "planned.lbd", title="planned")
    w.add_axis("p", np.linspace(-60, 0, 12))
    w.add_axis("f", np.linspace(0, 1, 30))
    w.add_axis("time", grows=True)
    w.add_value("v", axes=["p", "f"], dtype="complex128")
    w.add_value("T", axes="time")
    rng = np.random.default_rng(3)
    try:
        def row(i):
            w.write(p=i, v=rng.normal(size=30) + 1j * rng.normal(size=30))
            w.write(time=float(i), T=float(i))
        for i in range(4):
            row(i)
        w.flush()
        path = w.writing_path
        s = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        pixels(s)
        for i in range(4, 12):
            row(i)
            if i % 3 == 0:
                w.flush()
                assert s.extend(file_version(path))
        w.flush()
        assert s.extend(file_version(path))
        fresh = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        held, read = s.flat_data.values["v"].data, fresh.flat_data.values["v"].data
        assert np.isfinite(held).all() and np.array_equal(held, read)
        a, meta_a = pixels(s)
        b, meta_b = pixels(fresh)
        assert meta_a["full"] == meta_b["full"] and np.array_equal(a, b)
        s.close()
        fresh.close()
    finally:
        w.close()


def test_a_live_curve_opened_at_its_first_point_keeps_the_y_range_of_its_data(tmp_path):
    """F-605: opened when it had a single point (shown ± 0.5 around it), a curve that grows gets
    the y range of its data after each extend, as a session opened afresh shows it, not the
    ± 0.5 of the first point kept for ever."""
    w = lbd.Writer(tmp_path / "log.lbd", title="log")
    w.add_axis("time", grows=True)
    w.add_value("T", axes="time", unit="K")
    try:
        w.write(time=0.0, T=4.0)
        w.flush()
        path = w.writing_path
        spec = {"kind": "curve", "values": ["T"]}
        s = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
        pixels(s)
        for i in range(1, 12):
            w.write(time=float(i), T=3.2 + 0.8 * np.exp(-i / 3))
            w.flush()
            assert s.extend(file_version(path))
            fresh = ExploreSession(path, file_version(path), spec, Style(), 400, 300, 1)
            assert np.allclose(s.full[1], fresh.full[1]), (i, s.full, fresh.full)
            fresh.close()
        s.close()
    finally:
        w.close()
