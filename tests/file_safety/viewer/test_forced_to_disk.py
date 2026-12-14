"""LBD Viewer's own writes are on the disk before they replace anything (plan 24 decision 6, spec
§7.1), through lbd._durable: a copy and swap's copy is forced before its rename and the folder
after it; an in-place edit is forced after closing the file; the label file and the settings go
through `_durable.replace`; Duplicate's copy is forced. A finished file with HDF5's mark is never
edited: the viewer says what lbd says (Repair)."""

import sys
from pathlib import Path

import lbd
import numpy as np
import pytest
from lbd import _crash, _durable, _safe_edit

from lbd_viewer import files, labels
from lbd_viewer.config import Config

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "crosslang"))
import broken  # noqa: E402  (the shared broken-file helpers)


@pytest.fixture()
def spy(monkeypatch):
    """Every file and folder forced, in order: ("file", name) / ("folder", path)."""
    seen = []
    real_force, real_folder = _durable.force, _durable.force_folder

    def force(p):
        seen.append(("file", Path(getattr(p, "name", p)).name if not isinstance(p, (int, Path)) else (p if isinstance(p, int) else p.name)))
        return real_force(p)

    def folder(p):
        seen.append(("folder", str(p)))
        return real_folder(p)
    monkeypatch.setattr(_durable, "force", force)
    monkeypatch.setattr(_durable, "force_folder", folder)
    return seen


def a_file(folder):
    d = lbd.Dataset("forced")
    d.add_axis("x", np.arange(10.0))
    d.add_value("y", np.arange(10.0), axes="x")
    return d.save(folder / "a.lbd")


def test_an_in_place_edit_forces_its_undo_note_before_it_touches_the_file(tmp_path, spy, monkeypatch):
    p = a_file(tmp_path)
    spy.clear()                                            # (the save that made it is forced too)
    closed = []

    def change(f):
        closed.append(spy[:])                              # nothing forced while HDF5 works (in memory)
        f.attrs["title"] = "x"
    steps = []
    monkeypatch.setattr(_crash, "point", lambda name, *files: steps.append((name, len(spy))))
    files.edit_data_file(p, change, "in_place")
    at = dict(steps)
    assert closed == [[]]
    # the note and its folder before the file is touched; the longer file before its old bytes change; then those
    assert at["edit.undo_note"] >= 1 and ("folder", str(_safe_edit.notes_folder())) in spy[:at["edit.undo_note"]]
    assert at["edit.longer"] > at["edit.undo_note"] and at["edit.written"] > at["edit.part"] == at["edit.longer"]


def test_copy_and_swap_forces_the_copy_before_the_swap_and_the_folder_after(tmp_path, spy, monkeypatch):
    p = a_file(tmp_path)
    renames = []
    import os
    real_replace = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (renames.append((Path(a).name, len(spy))), real_replace(a, b)))
    files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "x"), "copy_and_swap")
    [(tmp, forced_before)] = renames
    assert tmp.startswith("~a.lbd.") and tmp.endswith(".tmp") and ("file", tmp) in spy[:forced_before]
    if sys.platform != "win32":
        assert ("folder", str(tmp_path)) in spy[forced_before:]
    assert lbd.info(p).title == "x"


def test_the_label_file_and_the_settings_are_forced_before_their_rename(tmp_path, spy):
    def add(doc):
        e = labels.new_entry(None, "a.lbd", "2026-10-29T10:00:00+08:00")
        doc["files"].append(e)
        labels.apply(e, {"star": True})
    labels.update(tmp_path, add)
    assert any(kind == "file" and str(name).startswith("~.lbd-library.json.") for kind, name in spy)
    spy.clear()
    cfg = Config(tmp_path / "cfg")
    cfg.set_theme("dark")
    assert any(kind == "file" and str(name).startswith("settings.json.tmp-") for kind, name in spy)


def test_a_marked_file_is_refused_with_lbds_words(tmp_path):
    p = broken.marked_finished(tmp_path / "marked.lbd")
    before = p.read_bytes()
    for method in files.EDIT_METHODS:
        with pytest.raises(files.DataEditError) as e:
            files.edit_data_file(p, lambda f: f.attrs.__setitem__("title", "x"), method)
        assert str(e.value) == str(lbd.io._marked_words(p))
        assert "Repair in LBD Viewer" in str(e.value)
    assert p.read_bytes() == before
