"""Decision 8 (plan 24, A5; spec §7.1): a save back to the file a dataset was loaded from (or last
saved to), when another program changed that file since, keeps both: it saves as `name (2).lbd`,
with the README's warning, and returns that path. "Changed": its size, or its time and its content.
The dataset's own repeated saves, and a file whose time alone was touched, are no change."""

import os
import subprocess
import sys
import textwrap
import time

import numpy as np
import pytest

import lbd
from lbd import LBDWarning


def sweep(title="ours", n=4):
    d = lbd.Dataset(title)
    d.add_axis("x", np.arange(float(n)))
    d.add_value("y", np.arange(float(n)) ** 2, axes="x")
    return d


def words(name, saved_as):
    return (f"{name} changed since it was loaded (by another program, or LBD Viewer), so this was saved as "
            f"{saved_as}. Both are kept; compare them, then delete the one you don't need.")


def another_program(code, path):
    r = subprocess.run([sys.executable, "-c", "import sys, lbd, numpy as np\npath = sys.argv[1]\n" + textwrap.dedent(code),
                        str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def later(path):
    """Let the file's time move on (file systems keep times to a few ms or s)."""
    st = os.stat(path)
    return st.st_mtime_ns + 2_000_000_000


@pytest.mark.parametrize("change", ["a view saved in place", "saved again whole"])
def test_a_save_over_a_file_changed_since_load_keeps_both(tmp_path, change):
    p = sweep("first").save(tmp_path / "m.lbd")
    d = lbd.load(p)
    if change == "a view saved in place":
        another_program("lbd.set_plot(path, spec={'kind': 'curve'})", p)
    else:
        another_program("d = lbd.load(path); d.title = 'theirs'; d.add_value('z', np.ones(4), axes='x'); d.save(path)", p)
    theirs = p.read_bytes()
    d.title = "ours"
    with pytest.warns(LBDWarning) as got:
        out = d.save(p)
    assert [str(w.message) for w in got] == [words("m.lbd", "m (2).lbd")]
    assert out == tmp_path / "m (2).lbd" and d.path == out
    assert p.read_bytes() == theirs and lbd.load(out).title == "ours"


def test_later_saves_to_the_name_go_to_the_copy_without_a_new_warning(tmp_path):
    p = sweep("first").save(tmp_path / "m.lbd")
    d = lbd.load(p)
    another_program("lbd.set_labels(path, tags=['theirs'])", p)
    theirs = p.read_bytes()
    with pytest.warns(LBDWarning, match="changed since it was loaded"):
        d.save(p)
    d.title = "again"
    assert d.save(p) == tmp_path / "m (2).lbd"          # no warning (pytest turns one into an error)
    assert p.read_bytes() == theirs and lbd.load(tmp_path / "m (2).lbd").title == "again"
    assert not (tmp_path / "m (3).lbd").exists()


def test_the_copy_changed_too_gets_its_own_warning(tmp_path):
    p = sweep().save(tmp_path / "m.lbd")
    d = lbd.load(p)
    another_program("lbd.set_labels(path, tags=['theirs'])", p)
    with pytest.warns(LBDWarning):
        copy = d.save(p)
    another_program("lbd.set_labels(path, tags=['theirs too'])", copy)
    with pytest.warns(LBDWarning, match=r"m \(2\)\.lbd changed since it was loaded.*saved as"):
        third = d.save(p)
    assert third not in (p, copy) and "theirs too" in lbd.load(copy).labels.tags


def test_only_the_time_touched_is_no_change(tmp_path):
    p = sweep().save(tmp_path / "m.lbd")
    d = lbd.load(p)
    t = later(p)
    os.utime(p, ns=(t, t))
    assert d.save(p) == p and not (tmp_path / "m (2).lbd").exists()


def test_the_datasets_own_repeated_saves_are_no_change(tmp_path):
    d = sweep()
    p = d.save(tmp_path / "m.lbd")
    for k in range(3):
        d.title = f"save {k}"
        assert d.save(p) == p
    d = lbd.load(p)
    d.title = "after load"
    assert d.save(p) == p and lbd.load(p).title == "after load"
    assert not (tmp_path / "m (2).lbd").exists()


def test_a_file_changed_since_the_datasets_own_last_save(tmp_path):
    d = sweep()
    p = d.save(tmp_path / "m.lbd")
    another_program("lbd.set_labels(path, tags=['theirs'])", p)
    with pytest.warns(LBDWarning, match="changed since it was loaded"):
        assert d.save(p) == tmp_path / "m (2).lbd"
    assert "theirs" in lbd.load(p).labels.tags


def test_saving_over_another_file_with_the_same_data_replaces_it(tmp_path):
    other = sweep("other").save(tmp_path / "other.lbd")
    d = lbd.load(sweep("mine").save(tmp_path / "m.lbd"))
    assert d.save(other) == other and lbd.load(other).title == "mine"
    assert not (tmp_path / "other (2).lbd").exists()


def test_saving_over_another_file_with_other_data_is_refused(tmp_path):
    """Plan 31: another file under the name holds other measured data: refused, it stays as it
    was; overwrite=True replaces it."""
    other = sweep("other", n=5).save(tmp_path / "other.lbd")
    before = other.read_bytes()
    d = lbd.load(sweep("mine").save(tmp_path / "m.lbd"))
    with pytest.raises(lbd.LBDError, match=r"other\.lbd already holds measured data, and this save would change "
                       r"it \(axes/x; values/y\)"):
        d.save(other)
    assert other.read_bytes() == before and not (tmp_path / "other (2).lbd").exists()
    assert d.save(other, overwrite=True) == other and lbd.load(other).title == "mine"
    assert lbd.load(other).edited[0]["changed"] == ["axes/x", "values/y"]


def test_the_next_free_number(tmp_path):
    p = sweep().save(tmp_path / "m.lbd")
    sweep().save(tmp_path / "m (2).lbd")
    d = lbd.load(p)
    another_program("lbd.set_labels(path, tags=['theirs'])", p)
    with pytest.warns(LBDWarning, match=r"saved as m \(3\)\.lbd"):
        assert d.save(p) == tmp_path / "m (3).lbd"


def test_a_file_removed_since_load_is_saved_again(tmp_path):
    p = sweep().save(tmp_path / "m.lbd")
    d = lbd.load(p)
    p.unlink()
    assert d.save(p) == p


def test_the_version_check_costs_little(tmp_path):
    """The checksum is of the whole file (a change anywhere counts): a 64 MiB file adds well under
    a second to load and save."""
    d = lbd.Dataset("big")
    d.add_axis("x", np.arange(1024.0))
    d.add_axis("y", np.arange(8192.0))
    d.add_value("z", np.zeros((1024, 8192)), axes=["x", "y"])
    p = d.save(tmp_path / "big.lbd")
    from lbd import _durable

    t0 = time.perf_counter()
    _durable.file_version(p)
    assert time.perf_counter() - t0 < 1.0
