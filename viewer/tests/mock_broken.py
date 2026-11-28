"""Broken/ of the mock data (plan 27 §3): every kind of failed or odd file LBD knows, each with what
LBD should do with it. A README.txt in each folder lists its files.

- `format/`: the broken-file cases of `tests/crosslang/broken.py` (`CASES`), one file each, named
  in words ("a newer major version.lbd"). Made by its own `make_all`, never a copy of its code.
- `saved-views/`: the files of the check-2 oracles (`tests/oracles/fixtures.py`, `write_all`),
  under their own names, which the oracles use.
- `while-measuring/` and `limits/`: `mock_broken_live.py`.

Every file says what it tests and what LBD should do in its row (`MockCase`); a readable file also
carries the row inside it (title, description, metadata `mock`). Each file is checked as it is
made: it must do what its row says (refuse, warn or read, with the row's words), or the writer
stops, naming the file.

    uv run python viewer/tests/mock_broken.py FOLDER
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import h5py

from mock_cases import MockCase, stamp

REPO = Path(__file__).resolve().parents[2]
# the two tables this module reuses, imported as their own tests import them
sys.path.insert(0, str(REPO / "tests" / "crosslang"))
sys.path.insert(0, str(REPO / "tests" / "oracles"))
import broken  # noqa: E402
import fixtures  # noqa: E402

VSTR = h5py.string_dtype("utf-8")

# ---- Broken/format/ -------------------------------------------------------------------------

# Each case of broken.CASES in words: its file name and its title (one name per case, all
# distinct). A case added to broken.py needs a line here; write_all says so.
FORMAT_NAMES: Dict[str, str] = {
    "no_format": "no format mark",
    "wrong_format": "a format mark that isn't LBD",
    "future_major": "a newer major version",
    "newer_minor_3_1": "a newer minor version of format 3",
    "newer_minor_2_3": "a newer minor version of format 2",
    "group_in_1x": "an axis group in a version 1 file",
    "bad_version_text": "a version that isn't a number",
    "id_not_uuid": "an id that isn't a UUID",
    "created_not_iso": "a creation time that isn't ISO 8601",
    "no_values_group": "no values group",
    "no_axes_group": "no axes group",
    "no_meta_group": "no metadata group",
    "axis_2d": "a two-dimensional axis",
    "axis_strings": "an axis with text in it",
    "axis_complex": "an axis of complex numbers",
    "axis_nan": "an axis with NaN in it",
    "elements_count": "an axis with the wrong number of element names",
    "axis_missing": "a value on an axis that doesn't exist",
    "shape_mismatch": "a value whose shape doesn't match its axes",
    "too_many_dims": "a value with more dimensions than axes",
    "string_value": "a value of text",
    "no_unit_on_value": "a value without a unit",
    "no_axes_attr": "a value that doesn't name its axes",
    "bool_flag_on_float": "a true-or-false mark on decimal numbers",
    "complex_wrong_members": "complex numbers with wrong part names",
    "complex_swapped_members": "complex numbers with their parts swapped",
    "categories_ints": "categories that are numbers, not texts",
    "categories_value_out": "a value outside its categories",
    "point_shape_mismatch": "a data point shape that doesn't match the value",
    "point_elements_bad_json": "data point element names that aren't valid JSON",
    "value_named_like_axis": "a value with the same name as an axis",
    "bad_value_name": "a value name with a space in it",
    "unicode_value_name": "a value name with a letter outside ASCII",
    "zero_d_with_axes": "a single number that names axes",
    "value_is_group": "a value that is a group, not a dataset",
    "group_no_order": "an axis group without its order",
    "group_order_missing_axis": "an axis group whose order names a missing axis",
    "parent_out_of_range": "parent positions past the end of the level above",
    "parent_negative": "a negative parent position",
    "parent_length": "too few parent positions",
    "parent_float": "parent positions that are decimal numbers",
    "group_axis_nan": "an axis group level with NaN in it",
    "group_duplicate_points": "an axis group with the same point twice",
    "inner_axis_alone": "a value on an inner group axis alone",
    "mask_wrong_shape": "a measured mask of the wrong shape",
    "mask_on_float": "a measured mask on decimal numbers",
    "labels_users_not_json": "a users label that isn't valid JSON",
    "labels_star_text": "a star label that is text",
    "plot_spec_bad_json": "a saved view that isn't valid JSON",
    "meta_null_attr": "a metadata entry without a value",
    "meta_dataset": "a metadata entry stored as a dataset",
}

# The spec leaves these open ("read-or-warn"): what the Python reader does with each today, and
# the words of its warning. Checked as the file is made, so a change in the reader shows here.
READ_OR_WARN: Dict[str, Tuple[str, List[str]]] = {
    "group_in_1x": ("read", []),
    "no_unit_on_value": ("read", []),
    "categories_value_out": ("warn", ["categories"]),
    "mask_on_float": ("read", []),
}

# Where a readable case can't hold the `mock` metadata group without losing what it tests.
NO_MOCK_META = {"no_meta_group": "it has no /meta group, which is what it tests"}

SAY = {"refuse": "refuse it", "warn": "read it with a warning", "read": "read it"}


def _outcome(path: Path) -> Tuple[Optional[str], List[str]]:
    """What lbd.load does with the file: (the error's message or None, the warnings' messages)."""
    import lbd

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            lbd.load(path)
            error = None
        except lbd.LBDError as e:
            error = str(e)
    return error, [str(w.message) for w in caught]


def _check(path: Path, row: MockCase) -> Tuple[Optional[str], List[str]]:
    """The file does what its row says, or stop: raise, naming the file."""
    error, said = _outcome(path)
    wrong = broken.judge(path.name, {"expect": row.expect, "words": row.message}, error, said)
    if wrong:
        raise RuntimeError(f"{path}: case {row.case} should {row.expect} but lbd {wrong}")
    return error, said


def _format_row(path: Path, case: str, c: "broken.Case") -> MockCase:
    words = FORMAT_NAMES[case]
    expect, message = (READ_OR_WARN[case] if c.expect == "read-or-warn" else (c.expect, list(c.words)))
    tests = f"An LBD file broken one way: {words}."      # the README's "what is wrong"
    if c.why:
        tests += f" ({c.why})"
    return MockCase(path, case, words, tests, expect, "format", message)


def _stamp_broken(path: Path, row: MockCase) -> None:
    """Stamp a broken but readable file. `stamp` loads and saves, and a save would mend what the
    case breaks; so a valid copy (broken.base) is stamped instead, and its title, description and
    metadata `mock` are put into the broken file with h5py. The case's damage stays as it was."""
    with tempfile.TemporaryDirectory() as work:
        clean = broken.base(Path(work) / path.name)
        with h5py.File(clean, "r+") as f:
            f.attrs["title"] = ""                 # so stamp's title is "<case> · <words>"
        stamp(MockCase(clean, row.case, row.words, row.tests, row.expect, row.kind, row.message))
        with h5py.File(clean, "r") as src, h5py.File(path, "r+") as dst:
            for key in ("title", "description"):
                if key in dst.attrs:
                    del dst.attrs[key]
                dst.attrs.create(key, src.attrs[key], dtype=VSTR)
            if row.case not in NO_MOCK_META:
                src.copy(src["meta/mock"], dst["meta"], name="mock")


def write_format(folder: Path) -> List[MockCase]:
    """Broken/format/ in `folder` (Broken/): every case of broken.CASES; their rows."""
    missing = [c for c in broken.CASES if c not in FORMAT_NAMES]
    if missing:
        raise RuntimeError(f"broken.CASES has cases without a name in words: {missing}; add them to FORMAT_NAMES "
                           "in viewer/tests/mock_broken.py")
    open_ = [c for c, case in broken.CASES.items() if case.expect == "read-or-warn" and c not in READ_OR_WARN]
    if open_:
        raise RuntimeError(f"broken.CASES has read-or-warn cases {open_}: say in READ_OR_WARN "
                           "(viewer/tests/mock_broken.py) whether the Python reader reads or warns")
    out = folder / "format"
    out.mkdir(parents=True, exist_ok=True)
    rows: List[MockCase] = []
    with tempfile.TemporaryDirectory() as work:
        broken.make_all(Path(work))               # every case's file, as the cross-language tests make them
        for case, c in broken.CASES.items():
            path = out / f"{FORMAT_NAMES[case]}.lbd"
            shutil.copyfile(Path(work) / f"{case}.lbd", path)
            row = _format_row(path, case, c)
            before = _check(path, row)
            if row.expect != "refuse":            # a refused file can't hold words: its name and README do
                _stamp_broken(path, row)
                if _check(path, row) != before:
                    raise RuntimeError(f"{path}: stamping changed what lbd does with case {case}")
            rows.append(row)
    _readme(out, "format", rows, (
        "LBD files broken one way at a time: the cases of tests/crosslang/broken.py, which every\n"
        "language module's tests run. Each file is named in words; the case id is below. A file\n"
        "LBD reads also says this in its title, description and metadata `mock`; a refused one\n"
        "can't, so this list is where its words are."))
    return rows


# ---- Broken/saved-views/ --------------------------------------------------------------------

TAG_WORDS = {
    "saved_view": "a saved view", "calls": "matplotlib calls", "ticks": "ticks, some with their texts",
    "curve_looks": "curve looks", "own_choices": "a plot type's own choices",
    "newer": "keys only a newer LBD writes", "older": "a view and styles an older LBD wrote", "metadata": "metadata groups", "odd_units": "odd units",
    "numbers": "single numbers", "edge": "an edge case of the data",
    "loud": "a loud saved view, easy to see where it must not be",
}

# What LBD says on reading (r) or drawing (d) each oracle file: the words of its warning or note.
# The other files read and draw with nothing to say. Reading is checked as the file is made,
# drawing by test_mock_broken.py.
SAVED_VIEW_NOTES: Dict[str, Dict[str, List[str]]] = {
    "R18": {"r": ["its saved view was made by an older LBD", "own style changes (/plot style) were made by an older LBD",
                  "complete style (/plot style_base) was made by an older LBD"]},
    "R16": {"r": ["future_key"], "d": ["can't use (a newer LBD may have written them)", "future_section"]},
    "R16s": {"r": ["future_key"]},
    "R16b": {"r": ["3.1"]},
    "R23": {"d": ["wider than the figure"]},
}
# Files with nothing to draw: shown as numbers, never a figure.
NOTHING_TO_DRAW = {"R24": "only single numbers"}


def _saved_view_row(path: Path, f: "fixtures.Fixture") -> MockCase:
    words = f.name[len(f.id) + 1:-len(".lbd")].replace("-", " ")
    tags = ", ".join(TAG_WORDS.get(t, t) for t in sorted(f.tags))
    tests = f"Check-2 oracle file {f.id} ({tags})."
    doc = " ".join((f.make.__doc__ or "").split())
    if doc:
        tests += f" {doc}"
    if f.id in NOTHING_TO_DRAW:
        tests += f" It has {NOTHING_TO_DRAW[f.id]}: shown as numbers, with nothing to draw."
    notes = SAVED_VIEW_NOTES.get(f.id, {})
    message = notes.get("r", []) + notes.get("d", [])
    return MockCase(path, f.id, words, tests, "warn" if message else "read", "saved-view", message)


def _plot_attrs(path: Path) -> Tuple[str, Dict[str, object]]:
    """The file's version and its /plot attributes (JSON read as JSON), to see that a stamp kept them."""
    import json

    with h5py.File(path, "r") as f:
        attrs: Dict[str, object] = {}
        for k, v in (f["plot"].attrs.items() if "plot" in f else []):
            text = v.decode() if isinstance(v, bytes) else v
            try:
                attrs[k] = json.loads(text) if isinstance(text, str) else str(text)
            except ValueError:
                attrs[k] = text
        return str(f.attrs["lbd_version"]), attrs


def write_saved_views(folder: Path) -> List[MockCase]:
    """Broken/saved-views/ in `folder` (Broken/): every file of fixtures.FILES; their rows."""
    out = folder / "saved-views"
    paths = fixtures.write_all(out)
    rows: List[MockCase] = []
    for fid, path in paths.items():
        f = fixtures.FILES[fid]
        row = _saved_view_row(path, f)
        reading = MockCase(path, fid, row.words, row.tests, "warn" if SAVED_VIEW_NOTES.get(fid, {}).get("r") else "read",
                           row.kind, SAVED_VIEW_NOTES.get(fid, {}).get("r", []))
        before, plot = _check(path, reading), _plot_attrs(path)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")      # its warnings were checked just now
            stamp(row)
        f.after(path)                             # what a newer LBD wrote, which the save put right
        if _check(path, reading) != before or _plot_attrs(path) != plot:
            raise RuntimeError(f"{path}: stamping changed its saved view or what lbd says on reading it")
        rows.append(row)
    _readme(out, "saved-views", rows, (
        "The files of the check-2 oracles (tests/oracles/fixtures.py), under the names the oracles\n"
        "use: saved views (view version 2, style version 4) with every group, matplotlib calls in\n"
        "the file's numbers, curve looks, ticks with and without texts, keys only a newer LBD\n"
        "writes, a view and styles an older LBD wrote, odd units, metadata groups and views that\n"
        "draw loudly. The oracle tests write their own copies; these are to open and look at."))
    return rows


# ---- the READMEs and the whole of Broken/ ----------------------------------------------------


def _readme(out: Path, name: str, rows: List[MockCase], about: str) -> None:
    lines = [f"Broken/{name}/: {len(rows)} files", "", about, ""]
    for r in rows:
        lines.append(r.path.name)
        lines.append(f"    case: {r.case}")
        lines.append(f"    {'what is wrong' if r.kind == 'format' else 'what it covers'}: {r.tests}")
        say = SAY.get(r.expect, r.expect)
        if r.message:
            say += ", with the words " + ", ".join(f'"{m}"' for m in r.message)
        lines.append(f"    LBD should: {say}")
        lines.append("")
    (out / "README.txt").write_text("\n".join(lines), encoding="utf-8")


def write_all(folder: Path) -> List[MockCase]:
    """Write Broken/ into `folder` (the mock data's top folder); its rows."""
    top = Path(folder) / "Broken"
    rows = write_format(top) + write_saved_views(top)
    # mock_broken_live.py (while-measuring/ and limits/) is written by another lane of plan 27 at
    # the same time; until it is merged, only its absence is let through, never an error inside it.
    try:
        import mock_broken_live
    except ModuleNotFoundError as e:
        if e.name != "mock_broken_live":
            raise
    else:
        rows += mock_broken_live.write_all(folder)
    return rows


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(len(write_all(Path(sys.argv[1]))), "files in", Path(sys.argv[1]) / "Broken")
