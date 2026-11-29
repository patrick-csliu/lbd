"""Plan 27 §3c and §6: every special file of the mock data opens in the viewer as its row says.

The mock data is made once (make_mock_data.make, small) with its own config folder (the presets the
files name). Then every row (mock_cases.MockCase) is opened through the viewer's routes, as the page
does: the file summary, the Library row, Explore for a readable file, and the Figure page's render
for a file with a saved view. Each is checked against the row's `expect`:
- no answer, for any file, is a server error ("This is a bug");
- refuse: the refusal holds the row's `message` words;
- warn: the warning shows, and never twice in one answer;
- read: it draws, with no warning;
- repair / recover: the summary offers Repair (a finished file HDF5 marks as open for writing) or
  Recover (a file being written that stopped, or that its writer left marked; a rescue file of a
  save that failed: its note, with the row's words).
Then a coverage check: every plot type, each of the three ways to set a style, S1-S18 and each
Broken/ folder have rows. MOCK-INDEX.md (mock_index.py) is checked here too.

The checks are tried on hand-made rows of each kind first (test_the_checks_*), so they are known to
work before the other writers' rows exist.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pytest
from fastapi.testclient import TestClient

import lbd
import mock_index
from lbd.plot import render as rnd
from mock_cases import MockCase, stamp

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests" / "crosslang"))   # broken.py: the broken-file cases

# Coverage of the mock data as a whole. Strict once plan 27's lanes are merged: set to True, so a
# missing kind fails instead of being reported as expected to fail.
COVERAGE_STRICT = True

SET_WITH = ("Style section", "All style settings", "JSON only")      # mock.style.set_with
STYLE_CASES = [f"S{i}" for i in range(1, 19)]
BROKEN_FOLDERS = ("format", "saved-views", "while-measuring", "limits")
# lbd's words for a finished file left marked "open for writing" (as the page's repair.tsx tests)
NEEDS_REPAIR = re.compile(r"still marks it as open for writing", re.I)


def _make_mock_data():
    spec = importlib.util.spec_from_file_location("make_mock_data", REPO / "scripts" / "make_mock_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)                                   # type: ignore[union-attr]
    return module


# ---- the viewer on a folder, in this process (as conftest.py's `client`) ----------------------


def _viewer(folder: Path, config: Path):
    from lbd_viewer.config import Config
    from lbd_viewer.server import AppState, create_app

    state = AppState(Config(config), token="t0k")
    state.preview_processes = False
    # a server error is an answer to check (500, "This is a bug"), not an exception in the test
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000", raise_server_exceptions=False)
    c.headers["X-LBD-Token"] = "t0k"
    c.post("/api/roots", json={"path": str(folder)}).raise_for_status()
    scan(state.library)
    return c, state


def quiet_index(mp: pytest.MonkeyPatch) -> None:
    """The Library indexes a file with a reading warning as the viewer does: the warning is the
    file summary's to show, not an error in its row (pytest's rule makes an LBDWarning one). Set
    before the index starts, so its own thread reads files this way too."""
    from lbd_viewer.library import LibraryIndex

    summary = LibraryIndex._summary

    def quiet(self, path):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", lbd.LBDWarning)
            return summary(self, path)

    mp.setattr(LibraryIndex, "_summary", quiet)


def scan(library) -> None:
    """Index the open folders now, and wait for the index's own thread to finish its first check."""
    library.scan()
    end = time.monotonic() + 60
    while (library.status["indexing"] or library.status["scans"] < 2) and time.monotonic() < end:
        time.sleep(0.05)


def library_rows(c: TestClient) -> Dict[str, Dict[str, Any]]:
    """Every row the Library lists, by its path (case-folded as the file system compares)."""
    rows: Dict[str, Dict[str, Any]] = {}
    while True:
        page = c.get("/api/library/list", params={"limit": 1000, "offset": len(rows), "sort": "name"}).json()
        rows.update({os.path.normcase(r["path"]): r for r in page["rows"]})
        if not page["rows"] or len(rows) >= page["total"]:
            return rows


# ---- one row: open it as the page does, and say what isn't as the row says -----------------


def _holds(text: Optional[str], words: List[str]) -> bool:
    return text is not None and all(w.lower() in text.lower() for w in words)


def check(c: TestClient, case: MockCase, row: Optional[Dict[str, Any]], top: Path) -> List[str]:
    """What isn't as `case` says when its file is opened (empty: all is right). A warning is checked
    where the page shows it, in the answers' `warnings`; one a route reads again without gathering it
    is not an error (outside pytest's rule, the viewer prints it)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", lbd.LBDWarning)
        return _check(c, case, row, top)


def _check(c: TestClient, case: MockCase, row: Optional[Dict[str, Any]], top: Path) -> List[str]:
    where = Path(os.path.relpath(case.path, top)).as_posix()
    out: List[str] = []
    warned: Dict[str, List[str]] = {}            # each answer's warnings
    shown: List[str] = []                        # what the page shows another way, in words

    def ask(what: str, method: str, url: str, **kw):
        r = c.request(method, url, **kw)
        if r.status_code >= 500 or "This is a bug" in r.text:
            out.append(f"{where}: {what} is a server error ({r.status_code}): {r.text[:300]}")
        return r

    def answer(r) -> Dict[str, Any]:
        try:
            body = r.json()
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    path = str(case.path)
    writing = case.path.name.endswith(".writing")
    rescue = case.path.name.endswith(".rescue")                    # a save that failed (item 23)
    r = ask("the file summary", "GET", "/api/file", params={"path": path})
    summary = answer(r)
    error = summary.get("detail") if r.status_code != 200 else None
    if r.status_code == 200:
        warned["the file summary"] = list(summary.get("warnings") or [])

    if row is None:
        out.append(f"{where}: the Library doesn't list it")
    row_error = (row or {}).get("error")

    if case.expect == "refuse":
        if error is None:
            out.append(f"{where}: should be refused, but its summary was read")
        elif not _holds(error, case.message):
            out.append(f"{where}: the refusal doesn't say {case.message}: {error!r}")
        if row is not None and not _holds(row_error, case.message):
            out.append(f"{where}: the Library row's error doesn't say {case.message}: {row_error!r}")
    elif case.expect == "repair":
        if writing or not (error and NEEDS_REPAIR.search(error)):
            out.append(f"{where}: Repair isn't offered (it is for a finished file HDF5 marks as open "
                       f"for writing): {error!r}")
        elif not _holds(error, case.message):
            out.append(f"{where}: the summary doesn't say {case.message}: {error!r}")
    elif case.expect == "recover" and rescue:
        # listed, read, and offered back: its note says what it is and how to read it back
        note = (summary.get("rescue") or {}).get("note")
        if error is not None or not note:
            out.append(f"{where}: Recover isn't offered (a rescue file): {error!r}")
        elif not _holds(note, case.message):
            out.append(f"{where}: its note doesn't say {case.message}: {note!r}")
        if row is not None and row_error:
            out.append(f"{where}: the Library row has an error: {row_error!r}")
    elif case.expect == "recover":
        live = answer(ask("its measuring state", "GET", "/api/live", params={"path": path})) if writing else {}
        # MeasuringStatus offers Recover once it stopped, or no sign came from the computer measuring
        # it for a while; before that, a file from another computer shows as measuring there
        # ("elsewhere"), whose time runs out by the clock
        stopped = live.get("state") in ("stopped", "silent", "elsewhere")
        if not writing or not (stopped or "recover" in (error or "").lower()):
            out.append(f"{where}: Recover isn't offered (a stopped file being written): state "
                       f"{live.get('state')!r}, {error!r}")
    elif error is not None:                                           # read, warn
        out.append(f"{where}: should be read, but is refused: {error!r}")
    elif row_error:
        out.append(f"{where}: the Library row has an error: {row_error!r}")

    if error is None and r.status_code == 200 and not rescue:         # readable: Explore draws it
        e = ask("Explore", "POST", "/api/explore", json={"path": path, "width": 400, "height": 300})
        if e.status_code == 200:
            warned["Explore"] = list(answer(e).get("warnings") or [])
            picture = ask("Explore's picture", "POST", f"/api/explore/{answer(e)['session']}/render",
                          json={"format": "png"})
            if picture.status_code != 200 or not picture.content:
                out.append(f"{where}: Explore doesn't draw it ({picture.status_code}): {picture.text[:200]}")
        elif case.expect == "warn" and 400 <= e.status_code < 500 and answer(e).get("detail"):
            # a file read with a warning that Explore can't draw: refused in plain words (an axis
            # with NaN: "the map's vertical axis is not sorted …"), never a server error
            shown.append(str(answer(e)["detail"]))
        elif not (all(not v["shape"] for v in summary.get("values") or [])     # single numbers only
                  or _nothing_to_draw(c, path, explore=True)):
            out.append(f"{where}: Explore refuses it ({e.status_code}): {answer(e).get('detail')!r}")
        saved = any(summary.get(k) for k in ("plot", "style", "style_name", "style_base"))
        if saved and not writing:                                    # a saved view or style: the Figure page
            f = ask("the Figure page", "POST", "/api/render", json={"path": path})
            if f.status_code == 200 and answer(f).get("svg", "").lstrip().startswith(("<?xml", "<svg")):
                warned["the Figure page"] = list(answer(f).get("warnings") or [])
                # a style saved with an older version of its preset: drawn as saved, with no warning;
                # the page lists how it differs from that preset here (the row's words are lbd.plot's)
                differs = answer(f).get("style_differences")
                if case.kind == "style" and case.expect == "read" and case.message and not differs:
                    out.append(f"{where}: the Figure page lists no difference from its preset ({case.message})")
                if differs:              # lbd.plot says this as a note; the page as its list
                    shown.append(f"the style differs from '{answer(f).get('preset')}' on this computer")
            elif not (f.status_code == 400 and _nothing_to_draw(c, path)):   # single numbers: said, not drawn
                out.append(f"{where}: the Figure page doesn't draw it ({f.status_code}): {answer(f).get('detail')!r}")
        if case.kind in ("look", "style"):
            mock = (summary.get("meta") or {}).get("mock") or {}
            if mock.get("case") != case.case:
                out.append(f"{where}: its metadata `mock` doesn't name case {case.case}: {mock!r}")
            elif case.style and not mock.get("style"):
                out.append(f"{where}: its metadata `mock` has no `style`")

    for what, notes in warned.items():
        twice = sorted({n for n in notes if notes.count(n) > 1})
        if twice:
            out.append(f"{where}: {what} says a warning twice: {twice}")
    if case.expect == "read":
        for what, notes in warned.items():
            # a saved view of Broken/saved-views/ may draw with notes (a view that draws loudly, numbers
            # that don't fit): "read" is about reading it there; its drawing notes are its README's
            if notes and not (what == "the Figure page" and case.kind == "saved-view"):
                out.append(f"{where}: should be read with no warning, but {what} says {notes}")
    elif case.expect == "warn":
        # A row's words may come from reading and from drawing (a saved view's notes): each word is
        # said by a warning of one of the answers. "Once" is the check above: no answer repeats one.
        said = [n for notes in warned.values() for n in notes] + shown
        unsaid = [w for w in case.message if not any(_holds(n, [w]) for n in said)]
        if not said or unsaid:
            out.append(f"{where}: no warning says {unsaid or 'anything'}: {warned}")
    return out


def _nothing_to_draw(c: TestClient, path: str, explore: bool = False) -> bool:
    """No plot type (`explore`: none Explore shows) can draw the file, e.g. single numbers only:
    then a refusal that says so is right."""
    kinds = c.post("/api/kinds", json={"path": path})
    return kinds.status_code == 200 and all(k["why"] for k in kinds.json()["kinds"] if k["explore"] or not explore)


# ---- the mock data, made once -----------------------------------------------------------------


@pytest.fixture(scope="module")
def mock(tmp_path_factory):
    """The mock data (small) and the viewer on it: (folder, rows, client)."""
    folder = tmp_path_factory.mktemp("mock") / "data"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("LBD_RUNTIME_DIR", str(tmp_path_factory.mktemp("runtime")))
        quiet_index(mp)
        made = _make_mock_data().make(folder, small=True)
        c, state = _viewer(folder, Path(made["config"]))
        try:
            yield folder, list(made["cases"]), c
        finally:
            state.close()


# Files whose row says what LBD's reader does, where the viewer doesn't do it yet: gaps plan 27's
# mock data found (planning/notes.md, "Found by plan 27's mock data"). Strict, as the check-2
# oracles' marks: each must still fail, and once fixed the test fails until it leaves this list.
KNOWN: Dict[str, str] = {}             # (plan 28 items 22-24 fixed the four plan 27 found)


def test_every_special_file_opens_as_its_row_says(mock):
    folder, cases, c = mock
    started = time.monotonic()
    rows = library_rows(c)
    problems = [p for case in cases for p in check(c, case, rows.get(os.path.normcase(str(case.path))), folder)]
    known = {k for k in KNOWN if any(p.startswith(k + ":") for p in problems)}
    fixed = sorted(set(KNOWN) - known)
    assert not fixed, f"fixed, so take them out of KNOWN: {fixed}"
    problems = [p for p in problems if p.split(":", 1)[0] not in KNOWN]
    assert not problems, f"{len(problems)} of {len(cases)} special files aren't as their rows say:\n" + "\n".join(problems)
    print(f"\n{len(cases)} special files opened in {time.monotonic() - started:.1f} s")


def test_the_index_lists_every_special_file(mock):
    folder, cases, _ = mock
    page = (folder / mock_index.NAME).read_text("utf-8")
    missing = [c.case for c in cases if f"`{Path(os.path.relpath(c.path, folder)).as_posix()}`" not in page]
    assert not missing, f"MOCK-INDEX.md doesn't list {missing}"


def test_the_mock_data_covers_every_kind(mock):
    folder, cases, _ = mock
    missing = coverage(folder, cases)
    if missing:
        # strict once plan 27's lanes are merged (COVERAGE_STRICT = True)
        if COVERAGE_STRICT:
            pytest.fail("the mock data has no rows for: " + "; ".join(missing))
        pytest.xfail("the mock data has no rows yet for: " + "; ".join(missing))


def coverage(folder: Path, cases: List[MockCase]) -> List[str]:
    """What the rows don't cover yet, in words: plot types with a saved view, the three ways to set
    a style, S1-S18, the Broken/ folders."""
    kinds = set()
    for c in cases:
        if c.kind in ("look", "style") and c.path.suffix == ".lbd":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                kinds.add((lbd.info(c.path).plot or {}).get("kind"))
    ways = {str((c.style or {}).get("set_with", "")).lower() for c in cases}
    ids = {c.case for c in cases}
    folders = {Path(os.path.relpath(c.path, folder)).parts[:2] for c in cases}
    missing = [f"a saved view of type {k.title}" for k in rnd.kinds.KINDS.values() if k.name not in kinds]
    missing += [f"a style set with {w}" for w in SET_WITH if w.lower() not in ways]
    missing += [f"style combination {s}" for s in STYLE_CASES if s not in ids]
    missing += [f"Broken/{f}/" for f in BROKEN_FOLDERS if ("Broken", f) not in folders]
    return missing


# ---- the checks themselves, on hand-made rows ---------------------------------------------------


def _samples(top: Path) -> List[MockCase]:
    """A file and its row for each `expect`, made as the writers make theirs."""
    import broken
    import h5py
    import mock_live
    import shutil

    top.mkdir(parents=True, exist_ok=True)
    d = lbd.Dataset(title="sweep")
    d.add_axis("x", np.linspace(0, 1, 20), unit="V")
    d.add_value("y", np.sin(np.linspace(0, 3, 20)), axes="x", unit="A")
    d.plot = {"kind": "curve", "axes": {"title": "As saved"}}
    look = MockCase(d.save(top / "a curve with its view.lbd"), "look-curve-1", "a curve with its view",
                    "A saved curve view.", "read", "look",
                    style={"name": "none", "set_with": "Style section", "own": ["font size 12 pt"]}, view="curve")
    stamp(look)
    valid = broken.base(top / "valid.lbd")
    made = []
    for name, words in (("future_major", "a newer major version"), ("newer_minor_3_1", "a newer minor version")):
        p = top / f"{words}.lbd"
        shutil.copyfile(valid, p)
        with h5py.File(p, "r+") as f:
            broken.CASES[name].change(f)
        made.append((p, name, words))
    valid.unlink()
    (refused, c1, w1), (newer, c2, w2) = made
    return [
        look,
        MockCase(refused, c1, w1, "A file of a newer major format.", "refuse", "format",
                 broken.CASES[c1].words),
        MockCase(newer, c2, w2, "A file of a newer minor format.", "warn", "format", broken.CASES[c2].words),
        MockCase(broken.marked_finished(top / "killed while it was changed.lbd"), "marked", "killed while changed",
                 "A finished file a program stopped while changing it.", "repair", "while-measuring",
                 ["open for writing"]),
        MockCase(mock_live.stopped(top), "stopped", "stopped sweep", "A measurement that stopped before finishing.",
                 "recover", "while-measuring"),
    ]


def test_the_checks_pass_on_rows_that_are_right(client, data_dir, monkeypatch):
    quiet_index(monkeypatch)
    cases = _samples(data_dir / "samples")
    scan(client.app.state.lbd.library)
    rows = library_rows(client)
    problems = [p for case in cases for p in check(client, case, rows.get(os.path.normcase(str(case.path))), data_dir)]
    assert problems == []


def test_the_checks_find_rows_that_are_wrong(client, data_dir, monkeypatch):
    quiet_index(monkeypatch)
    look, refused, newer, marked, stopped = _samples(data_dir / "samples")
    scan(client.app.state.lbd.library)
    rows = library_rows(client)
    wrong = [
        MockCase(refused.path, "x", "x", "x", "refuse", "format", ["other words"]),   # not what it says
        MockCase(newer.path, "x", "x", "x", "read", "format"),                       # it warns
        MockCase(look.path, "x", "x", "x", "warn", "look", ["a warning"]),           # it doesn't warn
        MockCase(look.path, "S5", "x", "x", "read", "look"),                         # its mock group names another case
        MockCase(stopped.path, "x", "x", "x", "repair", "while-measuring"),               # Recover, not Repair
        MockCase(marked.path, "x", "x", "x", "recover", "while-measuring"),          # Repair, not Recover
        MockCase(refused.path, "x", "x", "x", "read", "format"),                     # refused
    ]
    for case in wrong:
        assert check(client, case, rows.get(os.path.normcase(str(case.path))), data_dir), case


def test_the_coverage_names_what_is_missing(tmp_path):
    rows = [MockCase(tmp_path / "Broken" / "format" / "a.lbd", "a", "a", "a", "refuse", "format"),
            MockCase(tmp_path / "S1.lbd", "S1", "S1", "S1", "read", "style", style={"set_with": "JSON only"})]
    (tmp_path / "S1.lbd").parent.mkdir(exist_ok=True)
    d = lbd.Dataset(title="t")
    d.add_axis("x", np.arange(3.0))
    d.add_value("y", np.arange(3.0), axes="x")
    d.plot = {"kind": "scatter"}
    d.save(tmp_path / "S1.lbd")
    missing = coverage(tmp_path, rows)
    assert "a saved view of type Curves" in missing and "a saved view of type Scatter" not in missing
    assert "a style set with Style section" in missing and "a style set with JSON only" not in missing
    assert "style combination S2" in missing and "style combination S1" not in missing
    assert "Broken/limits/" in missing and "Broken/format/" not in missing


# ---- MOCK-INDEX.md ------------------------------------------------------------------------------


def test_the_index_has_a_table_per_kind(tmp_path):
    for name in ("a.lbd", "b.lbd", "S5.lbd"):
        (tmp_path / "Broken" / "format").mkdir(parents=True, exist_ok=True)
        (tmp_path / "Broken" / "format" / name).write_bytes(b"")
    f = tmp_path / "Broken" / "format"
    cases = [MockCase(f / "a.lbd", "future_major", "a newer major version", "A newer major format.", "refuse",
                      "format", ["4.0", "update"]),
             MockCase(f / "b.lbd", "id_not_uuid", "an id that isn't a UUID", "An id | not a UUID.", "warn",
                      "format", ["id"]),
             MockCase(f / "S5.lbd", "S5", "preset changed since the save", "A view saved with an older lab.", "read",
                      "style", style={"name": "lab", "base": "lab, version 1 of 3", "own": ["font size 12 pt", "open frame"],
                                      "set_with": "JSON only"}, view="bars, 2 marks with labels")]
    page = mock_index.write(tmp_path, cases).read_text("utf-8")
    assert page.count("\n## ") == 2 and "## Broken files: format" in page and "## Style combinations" in page
    assert "| `Broken/format/a.lbd` | future_major | A newer major format. | refuse it, saying \"4.0\", \"update\" |" in page
    assert "An id \\| not a UUID." in page and 'warn ("id"), then read and draw it' in page
    assert ("name: lab · base: lab, version 1 of 3 · own: font size 12 pt, open frame · set with: JSON only · "
            "view: bars, 2 marks with labels") in page
    format_table = page.split("## Broken files: format")[1].split("##")[0]
    assert "Look" not in format_table                       # only the groups with looks have the column


def test_the_index_refuses_rows_it_cant_list(tmp_path):
    (tmp_path / "a.lbd").write_bytes(b"")
    row = MockCase(tmp_path / "a.lbd", "a", "a", "a", "read", "format")
    with pytest.raises(ValueError, match="has two rows"):
        mock_index.write(tmp_path, [row, row])
    with pytest.raises(ValueError, match="doesn't exist"):
        mock_index.write(tmp_path, [MockCase(tmp_path / "gone.lbd", "g", "g", "g", "read", "format")])
    assert not (tmp_path / mock_index.NAME).exists()
