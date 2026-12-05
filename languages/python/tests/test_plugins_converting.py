"""Plan 30e step 4 (lane p30-3b): converting in this Python (`lbd convert`, lbd.plugins.converting).
LBD's test plugin (tests/plugins/lbd-demo, as a development folder) converts its demo table; LBD
writes the file under a temporary name, reads it back, renames it, never over another file, with
the note of where it came from; a file converted before is skipped unless asked."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

import lbd
from lbd import cli
from lbd.plugins import Output
from lbd.plugins import converting as cv
from lbd.plugins.discovery import in_development_folder

from plugins_helpers import DEMO

TABLE = "# demo-table 1\n0 1.5\n1 2.5\n2 4.0\n"


@pytest.fixture(autouse=True)
def forget(monkeypatch):
    """The demo's code runs in this process here: its modules and folder are forgotten after each
    test (other tests check that nothing imports it), and `lbd convert`'s name too."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    before = set(sys.modules)
    yield
    for name in set(sys.modules) - before:
        if name.startswith("lbd_demo"):
            del sys.modules[name]
    lbd.io.set_program_note("")


def demo_match(path: Path) -> cv.Match:
    (m,) = cv.matching(in_development_folder(DEMO), path, "converters")
    return m


def table(folder: Path, name: str = "run.demo.txt", text: str = TABLE) -> Path:
    p = folder / name
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def test_endings_and_signatures(tmp_path):
    assert cv.suffix_of("Run.DEMO.TXT", [".txt", ".demo.txt"]) == ".demo.txt"
    assert cv.suffix_of(".demo.txt", [".demo.txt"]) is None              # nothing before the ending
    sig = lambda **kw: type("S", (), {"starts_with": None, "hdf5_has": [], **kw})()   # noqa: E731
    good, bad = table(tmp_path), table(tmp_path, "b.demo.txt", "# demo-table 2\n")
    assert cv.signature_fits(good, sig(starts_with="# demo-table 1"))
    assert not cv.signature_fits(bad, sig(starts_with="# demo-table 1"))
    assert cv.signature_fits(bad, None)
    import h5py

    with h5py.File(tmp_path / "x.h5", "w") as f:
        f.create_group("Data").create_dataset("Data", data=[1])
    assert cv.signature_fits(tmp_path / "x.h5", sig(hdf5_has=["Data/Data"]))
    assert not cv.signature_fits(tmp_path / "x.h5", sig(hdf5_has=["Step list"]))
    assert not cv.signature_fits(good, sig(hdf5_has=["Data"]))           # not an HDF5 file: doesn't fit
    # a file whose start doesn't fit isn't taken
    assert [m.ref for m in cv.matching(in_development_folder(DEMO), good)] == ["lbd-demo:demo_table"]
    assert cv.matching(in_development_folder(DEMO), bad) == []


def test_the_signature_check_never_locks_an_hdf5_file(tmp_path, monkeypatch):
    """Review 30e #6: the Library checks files while another program may be writing them, in
    open/append/close cycles. While the check has the file open, that program can still open it for
    writing: the check takes no HDF5 file lock."""
    import subprocess

    import h5py

    path = tmp_path / "other.h5"
    with h5py.File(path, "w") as f:
        f.create_group("Data").create_dataset("Data", data=[1])
    sig = type("S", (), {"starts_with": None, "hdf5_has": ["Data/Data"]})()
    writer = f"import h5py; h5py.File({str(path)!r}, 'a').close(); print('written')"
    real, heard = h5py.File, []

    def opened_by_the_check(*a, **kw):
        f = real(*a, **kw)                           # the check has it open now: another program writes
        r = subprocess.run([sys.executable, "-c", writer], capture_output=True, text=True, timeout=60)
        heard.append(r.stdout.strip() or r.stderr.strip().splitlines()[-1])
        return f

    monkeypatch.setattr(h5py, "File", opened_by_the_check)
    assert cv.signature_fits(path, sig)
    assert heard == ["written"]


def test_convert_here_writes_a_new_file_with_its_note(tmp_path):
    src = table(tmp_path)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    done = cv.convert_here(src, demo_match(src))
    assert done.paths == [tmp_path / "run.lbd"] and done.skipped is None
    assert "didn't say when the data of run.demo.txt was made" in done.notes[0]
    d = lbd.load(tmp_path / "run.lbd")
    np.testing.assert_array_equal(d["signal"].data, [1.5, 2.5, 4.0])
    note = d.meta["derived_from"]
    assert (note["files"], list(note["size"]), note["sha256"], note["ids"]) == (["run.demo.txt"], [len(TABLE)], [digest], [""])
    assert (note["layout"], note["plugin"], note["contribution"]) == (1, "lbd-demo", "converters/demo_table")
    assert d.created == note["modified"][0] and d.parent_id is None
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.demo.txt", "run.lbd"]


def test_converted_before_is_skipped_unless_asked_and_never_overwritten(tmp_path):
    src = table(tmp_path)
    m = demo_match(src)
    cv.convert_here(src, m)
    first = (tmp_path / "run.lbd").read_bytes()
    again = cv.convert_here(src, m)
    assert again.paths == [] and "was converted before, as 'run.lbd'" in again.skipped
    asked = cv.convert_here(src, m, again=True)
    assert asked.paths == [tmp_path / "run (2).lbd"] and (tmp_path / "run.lbd").read_bytes() == first
    # an unrelated file with the name: kept, the new file beside it
    other = tmp_path / "other"
    other.mkdir()
    (other / "run.lbd").write_bytes(b"not mine")
    assert cv.convert_here(src, m, to=other).paths == [other / "run (2).lbd"]
    assert (other / "run.lbd").read_bytes() == b"not mine"


def test_a_changed_source_is_an_earlier_version(tmp_path):
    src = table(tmp_path)
    m = demo_match(src)
    cv.convert_here(src, m)
    src.write_text(TABLE + "3 5\n", encoding="utf-8")
    skipped = cv.convert_here(src, m).skipped
    assert "from an earlier version of this file (it has changed since)" in skipped


def test_place_never_replaces_a_file_that_appears_meanwhile(tmp_path):
    tmp = tmp_path / "x.lbd.tmp-convert-1-1.lbd"
    tmp.write_bytes(b"new")
    (tmp_path / "x.lbd").write_bytes(b"old")
    assert cv.place(tmp, tmp_path, "x") == tmp_path / "x (2).lbd"
    assert (tmp_path / "x.lbd").read_bytes() == b"old" and (tmp_path / "x (2).lbd").read_bytes() == b"new"


def test_what_a_converter_hands_back_is_checked():
    d = lbd.Dataset(title="t")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    assert cv.outputs_of(d, "p") == [(d, None)]
    assert cv.outputs_of(Output(d, name="run 2"), "p") == [(d, "run 2")]
    assert cv.outputs_of(iter([d, Output(d)]), "p") == [(d, None), (d, None)]
    with pytest.raises(cv.ConvertFailed, match="handed back a dict"):
        cv.outputs_of({"axes": 1}, "p")
    with pytest.raises(cv.ConvertFailed, match="handed back nothing"):
        cv.outputs_of(None, "p")
    d.meta["derived_from"] = {"file": "mine"}
    with pytest.raises(cv.ConvertFailed, match="its metadata has 'derived_from'"):
        cv.check_dataset(d, "p")
    e = lbd.Dataset()
    e.new_id()
    with pytest.raises(cv.ConvertFailed, match="it has an id of its own"):
        cv.check_dataset(e, "p")


def test_write_outputs_reads_back_and_keeps_nothing_that_failed(tmp_path, monkeypatch):
    src = table(tmp_path)
    note = cv.converted_note(cv.source_record(src), "lbd-demo:demo_table", "0.1.0", {})
    d = lbd.Dataset(title="t", created="2026-01-01T00:00:00+00:00")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")

    def unreadable(path, *a, **kw):
        raise lbd.LBDError("it doesn't read back")

    monkeypatch.setattr(lbd, "load", unreadable)
    with pytest.raises(cv.ConvertFailed, match="couldn't be written as .lbd .it doesn't read back.; nothing of it was kept"):
        cv.write_outputs([(d, None)], source=src, folder=tmp_path, suffix=".demo.txt", note=note, who="p")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.demo.txt"]


def test_lbd_convert_command(tmp_path, capsys):
    src = table(tmp_path)
    args = ["convert", str(src), "--plugin-dev", str(DEMO)]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "run.demo.txt -> run.lbd (lbd-demo:demo_table 0.1.0)" in out
    assert lbd.load(tmp_path / "run.lbd").writer.endswith("(lbd convert)")
    assert cli.main(args) == 0
    assert "skipped: run.demo.txt was converted before" in capsys.readouterr().out
    assert cli.main(args + ["--again", "--to", str(tmp_path)]) == 0
    assert (tmp_path / "run (2).lbd").exists()
    # a file no converter takes, a wrong converter, a wrong parameter: said, exit status 1
    plain = table(tmp_path, "notes.txt", "hello")
    assert cli.main(["convert", str(plain), "--plugin-dev", str(DEMO)]) == 1
    assert "no converter of an installed plugin takes this file" in capsys.readouterr().err
    assert cli.main(args + ["--with", "lbd-demo:other"]) == 1
    assert "lbd-demo:other doesn't take this file (converters that do: lbd-demo:demo_table)" in capsys.readouterr().err
    assert cli.main(args + ["--again", "--set", "scale=2"]) == 1
    assert "'scale' isn't a parameter of Demo text table (it takes none)" in capsys.readouterr().err


def test_lbd_convert_refuses_when_plugins_are_off(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LBD_NO_PLUGINS", "1")
    assert cli.main(["convert", str(table(tmp_path)), "--plugin-dev", str(DEMO)]) == 1
    assert "plugins are turned off here" in capsys.readouterr().err
    assert not (tmp_path / "run.lbd").exists()


def test_save_new_never_replaces_a_file(tmp_path):
    """Review 30e #9: a new file is written under a temporary name and renamed without replacing:
    an equal file saved there meanwhile is kept, and nothing of the second save is left behind."""
    d = lbd.Dataset(title="t")
    d.add_axis("x", [1.0, 2.0])
    d.add_value("y", [1.0, 2.0], axes="x")
    target = tmp_path / "result.lbd"
    assert cv.save_new(d, target)
    first = target.read_bytes()
    e = lbd.Dataset(title="t")
    e.add_axis("x", [1.0, 2.0])
    e.add_value("y", [1.0, 2.0], axes="x")
    assert not cv.save_new(e, target)
    assert target.read_bytes() == first and sorted(p.name for p in tmp_path.iterdir()) == ["result.lbd"]


def test_lbd_convert_reads_each_folder_once(tmp_path, monkeypatch):
    """Review 30e #17: `lbd convert` of many files into one folder reads its files' notes once."""
    sources = [table(tmp_path, f"r{k}.demo.txt", TABLE + f"9 {k}.0\n") for k in range(3)]
    (tmp_path / "other.lbd").write_bytes(b"")
    reads = []
    real = cv.note_of
    monkeypatch.setattr(cv, "note_of", lambda p: reads.append(Path(p).name) or real(p))
    assert cli.main(["convert", *map(str, sources), "--plugin-dev", str(DEMO)]) == 0
    assert reads.count("other.lbd") == 1 and sorted(p.name for p in tmp_path.glob("r*.lbd")) == ["r0.lbd", "r1.lbd", "r2.lbd"]


def test_a_plugins_folder_goes_after_lbds_own_packages_on_the_path(tmp_path, monkeypatch):
    """Review 30e-install #16: as in the plugin's own process, its folder never comes first, so a
    module it holds can't take the place of one of LBD's."""
    (tmp_path / "lbd_path_probe.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "lbd_path_probe", raising=False)

    class Found:
        path_entry = tmp_path

    assert cv._import(Found(), "lbd_path_probe:f")() == 1
    assert sys.path[-1] == str(tmp_path) and sys.path.index(str(tmp_path)) > 0
    sys.modules.pop("lbd_path_probe", None)
