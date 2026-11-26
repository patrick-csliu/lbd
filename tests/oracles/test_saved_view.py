"""Rule 4, "never lose what the user didn't remove": saving keeps every part of a file it didn't
change, also the parts this LBD doesn't know (written by a newer one).

Class C12.3 of check 2, and rule 4 for metadata (F-1000).
"""

from __future__ import annotations

import numpy as np
import pytest

import fixtures
import lbd
from helpers import cases, copy_to, flat, plot_group, saved_view

SAVED = fixtures.ids("saved_view")


def save_view(viewer, path, spec):
    """Save view as the Figure page sends it: the plot settings shown (the style is the file's)."""
    return viewer.put("/api/file/plot", json={"path": str(path), "spec": spec})


@pytest.mark.parametrize("fid", cases(SAVED, {"R16": "F-1003"}))
def test_save_view_keeps_what_it_did_not_change(viewer, files, scratch, fid):
    """C12.3: Save view with a new title keeps every other `/plot` setting and attribute: the
    file's own style and its complete style, unknown settings and attributes from a newer LBD.
    Calibrated on R16: Save view was refused for a file whose style has a section from a newer LBD
    (F-1003, "unknown style setting(s) 'future_section'"); without that section (R16s) it passed."""
    path = copy_to(files[fid], scratch)
    before = flat(plot_group(path))
    spec = dict(saved_view(path), title="A new title")
    r = save_view(viewer, path, spec)
    assert r.status_code == 200, f"Save view refused: {r.status_code} {r.text}"
    after = flat(plot_group(path))
    lost = sorted(k for k in before if k not in after and k != "spec.title")
    changed = sorted(k for k in before if k in after and k != "spec.title" and before[k] != after[k])
    assert not lost and not changed, f"lost {lost}; changed {[(k, before[k], after[k]) for k in changed]}"
    assert after["spec.title"] == "A new title"


BIG = np.arange(100_000, dtype=np.float64)          # 800 KB: over HDF5's 64 KB for an attribute


@pytest.mark.xfail(strict=True, reason="F-1000, plan 26")
def test_metadata_is_kept_or_refused_at_once(tmp_path):
    """Rule 4 (F-1000, S1): a metadata entry is either refused when it is set, with a plain
    message, or saved and read back whole. Today Python takes an 800 KB array, then leaves it out
    at save with a warning that claims `/extra/not_saved` holds it (it holds a 190-character text).
    The decision (2026-11-25): refuse when set."""
    d = lbd.Dataset(title="big metadata")
    d.add_axis("x", np.linspace(0, 1, 11), unit="s")
    d.add_value("y", np.linspace(0, 1, 11), axes="x", unit="V")
    try:
        d.meta = {"big_array": BIG, "ok": 1}
    except lbd.LBDError as e:                       # refused when set: says what to do
        assert "big_array" in str(e) and "value" in str(e)
        return
    d.save(tmp_path / "big.lbd")
    np.testing.assert_array_equal(lbd.load(tmp_path / "big.lbd").meta["big_array"], BIG)
