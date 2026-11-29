"""Plan 27 §3b.1–3 (mock_looks.py): saved views, styles and annotations on files the mock data
already has. Every plot type and each of the three ways a style is set is covered; every file with a
look draws with lbd.plot.plot, with no note it shouldn't have, and says what it shows (mock.style,
mock.view)."""

import contextlib
import importlib.util
import io
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import pytest

import lbd
import lbd.plot
import mock_library
import mock_looks
import mock_values

REPO = Path(__file__).resolve().parents[2]


def write_mock(folder: Path, files: int) -> Path:
    """The parts of the mock data the looks go on: Lab library/, Panels/ (small), Examples/."""
    mock_library.write_library(folder / "Lab library", files, healthy=True)
    mock_values.write_all(folder / "Panels", small=True)
    spec = importlib.util.spec_from_file_location("make_examples", REPO / "examples" / "make_examples.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with contextlib.redirect_stdout(io.StringIO()):
        module.main(folder / "Examples")
    return folder


@pytest.fixture(scope="module")
def looks(tmp_path_factory):
    folder = write_mock(tmp_path_factory.mktemp("looks"), 300)
    return mock_looks.apply(folder)


def covered(rows):
    types = {mock_looks.PLOT_TYPES[r.kind] for r in rows}
    ways = {r.set_with for r in rows}
    return types, ways


def test_every_plot_type_and_each_way_is_covered():
    types, ways = covered(mock_looks.LOOKS)
    assert types == set(mock_looks.PLOT_TYPES.values())
    assert ways == set(mock_looks.WAYS)
    # the files that are always written (Panels/, Examples/) cover them alone, so a small Library
    # (--files) only has fewer looks
    core = [r for r in mock_looks.LOOKS if not r.path.startswith("Lab library/")]
    assert covered(core) == (types, ways)
    assert 35 <= len(mock_looks.LOOKS) <= 45                          # about 40, not every file
    assert len({r.path for r in mock_looks.LOOKS}) == len(mock_looks.LOOKS)   # one look per file


def test_the_cases_of_a_plot_type_are_covered():
    specs = [r.spec or {} for r in mock_looks.LOOKS]
    assert {"abs", "db", "phase", "iq"} <= {s.get("complex") for s in specs}
    assert any("right" in s for s in specs)                                     # a right-hand axis
    scales = {(s.get("axes", {}).get("xscale"), s.get("axes", {}).get("yscale"), s.get("right_axes", {}).get("yscale"))
              for s in specs}
    assert any("log" in each for each in scales)
    assert any("index" in s and s["kind"] in ("heatmap", "curve") for s in specs)   # a slice
    assert any(s.get("x") in ("f0", "I") for s in specs)                       # a value as x
    calls = [a for s in specs for a in s.get("calls", [])]
    assert {"axhline", "axvline", "axvspan", "axhspan", "annotate", "text", "plot"} <= {a["method"] for a in calls}
    assert not [s for s in specs if "annotations" in s or "curves" in s or "options" in s]   # view version 2 only
    fractions = [a for a in calls if "axes fraction" in str(a.get("kwargs"))]
    labelled = [a for a in calls if "label" in a.get("kwargs", {})]
    assert fractions and labelled


def test_each_row_says_how_its_style_was_set():
    for r in mock_looks.LOOKS:
        mock_looks.check_way(r)                           # set_with agrees with the keys it changes
    keys = mock_looks.settings(next(r for r in mock_looks.LOOKS if r.case == "look-curves-1"))
    assert keys == ["rcparams.xtick.major.pad", "rcparams.ytick.major.pad", "plot.axes.xmargin"]
    bad = mock_looks.Look("x.lbd", "look-x", "x", "x", {"kind": "curve"}, {"rcparams": {"figure.figsize": [3, 2]}},
                          mock_looks.ALL_SETTINGS, "", "")
    with pytest.raises(ValueError, match="every setting is in the Style section"):
        mock_looks.check_way(bad)
    page = mock_looks.Look("x.lbd", "look-x", "x", "x", {"kind": "curve", "axes": {"xlim": [0, 1]}}, {},
                           mock_looks.JSON_ONLY, "", "")
    with pytest.raises(ValueError, match="no view setting in it needs JSON"):
        mock_looks.check_way(page)                        # limits have a Figure page field


def test_each_file_with_a_look_draws_and_says_what_it_shows(looks):
    assert len(looks) == len(mock_looks.LOOKS)            # the default Library has every file
    by_case = {r.case: r for r in mock_looks.LOOKS}
    for c in looks:
        row = by_case[c.case]
        d = lbd.load(c.path)
        assert d.meta["mock"]["case"] == c.case and d.title.startswith(f"{c.case} · ")
        assert d.meta["mock"]["style"]["set_with"] == row.set_with and d.meta["mock"]["view"] == c.view
        assert d.meta["mock"]["style"]["settings"] == mock_looks.settings(row)
        assert d.style == {"lbd_style": 4, **row.style} and d.style_name is None and d.style_base is None
        assert d.plot["kind"] == row.spec["kind"]
        with warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always")
            fig = lbd.plot.plot(c.path)
        plt.close(getattr(fig, "figure", fig))
        said = [str(n.message) for n in notes if issubclass(n.category, lbd.LBDWarning)]
        if c.expect == "warn":
            assert len(said) == 1 and all(m in said[0] for m in c.message), (c.case, said)
        else:
            assert c.expect == "read" and not said, (c.case, said)


def test_a_small_library_gets_fewer_looks(tmp_path):
    """--files 30: the Lab library rows whose files weren't written (or have no id) are left out;
    the Panels/ and Examples/ rows are all there."""
    rows = mock_looks.apply(write_mock(tmp_path, 30))
    core = {r.case for r in mock_looks.LOOKS if not r.path.startswith("Lab library/")}
    assert core <= {c.case for c in rows} and len(rows) < len(mock_looks.LOOKS)


def test_a_missing_panels_file_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="6 rabi.lbd"):
        mock_looks.apply(tmp_path)
