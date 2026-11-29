"""Plan 27, lane B2: Broken/while-measuring/ and Broken/limits/ of the mock data. Each file is in
the state its row says (mock_broken_live.py), and --healthy writes none of them."""

import importlib.util
import os
import shutil
import stat
from pathlib import Path

import h5py
import numpy as np
import pytest

import lbd
import mock_broken_live as mbl
from lbd_viewer.live import LiveWatch, ALIVE_MIN

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    root = tmp_path_factory.mktemp("mock")
    cases = mbl.write_all(root)
    yield root, {c.case: c for c in cases}
    for c in cases:                                   # so the folder can be removed
        if c.path.exists():
            os.chmod(c.path, stat.S_IREAD | stat.S_IWRITE)


def copy(c, to):
    """The case's file (and its heartbeat) copied into `to`, to recover or repair it there."""
    to.mkdir()
    for f in c.path.parent.iterdir():
        if f.name == c.path.name or (c.path.name.endswith(".writing") and f.name == c.path.name[:-8] + ".live"):
            shutil.copyfile(f, to / f.name)
    return to / c.path.name


def test_every_file_is_made_with_its_row_and_a_readme(made):
    root, cases = made
    assert sorted(cases) == sorted([f"W{i}" for i in range(1, 11)] + [f"L{i}" for i in range(1, 6)])
    for c in cases.values():
        assert c.path.is_file(), c.path
        assert c.kind == ("limits" if c.case.startswith("L") else "while-measuring")
        assert c.path.parent.parent == root / "Broken"
        readme = (c.path.parent / "README.txt").read_text(encoding="utf-8")
        assert f"{c.path.name}  [{c.case}]" in readme
        if c.path.suffix == ".lbd" and c.case != "W3":   # readable: stamped
            d = lbd.load(c.path)
            assert d.title.startswith(f"{c.case} · ") and d.meta["mock"]["case"] == c.case, c.path


@pytest.mark.parametrize("cid", ["W1", "W2", "W8", "W9", "W10"])
def test_the_writing_files_are_stopped(made, cid):
    assert lbd.writing_status(made[1][cid].path) == "stopped"


def test_a_stopped_measurement_is_recovered_with_its_row(made, tmp_path):
    c = made[1]["W1"]
    d = lbd.load(lbd.recover(copy(c, tmp_path / "w1")))
    assert d.title == "W1 · stopped before finishing" and d.meta["mock"]["expect"] == "recover"
    y = d.values["y"].data
    assert y.shape == (12,) and np.isfinite(y[:6]).all() and np.isnan(y[6:]).all()


def test_killed_while_finishing_says_so_and_recovers(made, tmp_path):
    c = made[1]["W2"]
    with pytest.warns(lbd.LBDWarning, match="its writer stopped before finishing"), \
            pytest.raises(lbd.LBDError, match=c.message[0]):         # the warning said first, then refused
        lbd.load(c.path)
    d = lbd.load(lbd.recover(copy(c, tmp_path / "w2")))
    assert d.description == c.description() and len(d.values["y"].data) == 8


def test_the_file_marked_open_for_writing_needs_repair(made, tmp_path):
    c = made[1]["W3"]
    assert c.expect == "repair" and lbd.writer.marked(c.path)
    with pytest.raises(lbd.LBDError) as e:
        lbd.load(c.path)
    assert all(m in str(e.value) for m in c.message)
    p = copy(c, tmp_path / "w3")
    assert lbd.recover(p) == p                        # repaired in place
    d = lbd.load(p)
    assert d.title.startswith("W3 · ") and len(d.values["y"].data) == 8


def test_the_rescue_file_reads_back(made):
    c = made[1]["W4"]
    r = lbd.recover(c.path)
    assert r["title"] == "W4 · the rescue file of a failed save" and "y" in r["values"] and r["error"]


def test_a_save_over_a_changed_file_is_beside_its_original(made):
    w5, w6 = made[1]["W5"], made[1]["W6"]
    assert w6.path.name == "changed while open (2).lbd" and w6.path.parent == w5.path.parent
    original, saved = lbd.load(w5.path), lbd.load(w6.path)
    assert "changed by another program" in original.labels.tags
    assert "changed by another program" not in saved.labels.tags
    assert saved.id == original.id                    # one measurement in two files: compare, keep one


def test_a_read_only_file_reads_and_refuses_a_change(made):
    c = made[1]["W7"]
    before = c.path.read_bytes()
    assert not os.access(c.path, os.W_OK) and lbd.load(c.path).title.startswith("W7 · ")
    with pytest.raises(lbd.LBDError) as e:
        lbd.set_labels(c.path, star=True)
    assert c.message[0] in " ".join(str(e.value).split())
    assert c.path.read_bytes() == before


def test_another_computers_old_heartbeat_reads_no_sign(made, tmp_path):
    c = made[1]["W8"]
    now = [1000.0]
    watch = LiveWatch(clock=lambda: now[0], wall=lambda: 1.0e9 + now[0], computer="THIS-PC")
    first = watch.status(str(c.path))
    assert (first["state"], first["computer"]) == ("elsewhere", mbl.OTHER_COMPUTER)   # "Measuring on OTHER-PC"
    now[0] += ALIVE_MIN + 1                            # the heartbeat hasn't changed since
    later = watch.status(str(c.path))
    assert (later["state"], later["computer"]) == ("silent", mbl.OTHER_COMPUTER)
    page = (REPO / "viewer" / "web" / "src" / "MeasuringStatus.tsx").read_text(encoding="utf-8")
    assert "No sign from ${st.computer" in page and c.message[0].startswith("No sign from")
    p = copy(c, tmp_path / "w8")
    with pytest.warns(lbd.LBDWarning, match=c.message[1]):
        made_copy = lbd.recover(p)
    assert Path(made_copy).name == "from another computer (recovered).lbd" and p.exists()   # both kept


def test_an_empty_writing_file_has_nothing_to_recover(made, tmp_path):
    c = made[1]["W9"]
    with pytest.raises(lbd.LBDError, match=c.message[0]):
        lbd.recover(copy(c, tmp_path / "w9"))


def test_a_variable_sweep_stopped_in_the_middle_of_a_row(made, tmp_path):
    d = lbd.load(lbd.recover(copy(made[1]["W10"], tmp_path / "w10")))
    assert list(d.groups) == ["scan"] and len(d.axes["power"].data) == 4
    assert len(d.axes["freq"].data) == 10 + 12 + 14 + 8            # the fourth row half written
    q = d.values["Q"].data
    assert np.isfinite(q[:3]).all() and np.isnan(q[3])             # its fit never written


def test_a_large_old_metadata_entry_survives_load_and_save(made, tmp_path):
    c = made[1]["L1"]
    d = lbd.load(c.path)                              # it was stamped: loaded and saved once already
    np.testing.assert_array_equal(d.meta[mbl.BIG_KEY], mbl.BIG)
    d.title = "saved again"
    d.save(tmp_path / "again.lbd")
    np.testing.assert_array_equal(lbd.load(tmp_path / "again.lbd").meta[mbl.BIG_KEY], mbl.BIG)


def test_the_recovered_file_names_its_recoverer(made):
    with h5py.File(made[1]["L2"].path, "r") as f:
        assert str(f.attrs["recovered_by"]).startswith("python lbd")


def test_the_valid_3_0_file_reads_without_a_warning(made):
    d = lbd.load(made[1]["L3"].path)                  # pytest turns any LBDWarning into an error
    assert d.lbd_version == "3.0" and d.values["called"].categories == ["ground", "excited"]
    assert d.axes["state"].elements == ["ground", "excited"] and d.values["cov"].data.shape == (6, 2, 2)


def test_what_a_save_left_out_is_kept_in_not_saved(made):
    with h5py.File(made[1]["L4"].path, "r") as f:
        assert str(f["extra/not_saved"].attrs["meta.vec"]).count("0.25") == 9999


def test_metadata_just_under_64_kb_reads(made):
    np.testing.assert_array_equal(lbd.load(made[1]["L5"].path).meta[mbl.BIG_KEY], mbl.UNDER)


def test_healthy_mock_data_writes_none_of_them(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("make_mock_data", REPO / "scripts" / "make_mock_data.py")
    make = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(make)
    called = []
    monkeypatch.setattr(mbl, "write_all", lambda folder: called.append(folder) or [])
    made = make.make(tmp_path / "mock", files=5, small=True, healthy=True)
    assert not called and not (tmp_path / "mock" / "Broken").exists()
    assert not [c for c in made["cases"] if c.kind in ("while-measuring", "limits")]
