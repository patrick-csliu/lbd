"""Plan 30 §3d.2: every error and warning LBD raises carries its cause (your action, your file, the
computer, a bug in LBD), set where it is raised; a *your file* message names the rule of the file
format it breaks; the viewer answers a refused request with the cause and writes it in its log."""

import ast
import sys
import warnings
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import lbd
import lbd.plot.render  # noqa: F401 - its warning categories
from lbd.io import CAUSES, LBD_BUG, THE_COMPUTER, YOUR_ACTION, YOUR_FILE, cause_of
from lbd_viewer import log
from lbd_viewer.server import AppState, create_app

REPO = Path(__file__).resolve().parents[2]
SOURCES = sorted([*(REPO / "languages/python/src/lbd").rglob("*.py"), *(REPO / "viewer/src/lbd_viewer").rglob("*.py")])

# The general errors, whose cause depends on the place: each call says it (cause=…).
GENERAL = {"LBDError", "LBDFileError"}
# The errors and warnings whose class says the cause; a call may still say another one.
FIXED_FILE = {"LBDVersionError", "NothingMeasured"}           # your file: the call names the rule
# Exceptions never shown to anyone (caught where they are raised), or LBD Viewer's own start-up.
INTERNAL = {"_Changed", "_NotACycle", "_TooLong", "_Values", "NothingToShrink", "Cancelled", "PortInUse", "_StopAsked"}


def _calls(name_set):
    for path in SOURCES:
        src = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Call):
                f = node.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                if name in name_set:
                    yield path, node, src


def _kw(node, key):
    return next((k.value for k in node.keywords if k.arg == key), None)


def _names_rule(node, src):
    """rule= given, or the message's own text names a section of the format (§…)."""
    return _kw(node, "rule") is not None or (node.args and "§" in (ast.get_source_segment(src, node.args[0]) or ""))


def _says_your_file(node):
    cause = _kw(node, "cause")
    return cause is not None and ast.unparse(cause).endswith("YOUR_FILE")


def test_every_general_error_says_its_cause():
    missing = [f"{p.relative_to(REPO)}:{n.lineno}" for p, n, _ in _calls(GENERAL) if _kw(n, "cause") is None]
    assert not missing, f"LBDError / LBDFileError without cause=: {missing}"


def test_every_warning_says_its_cause():
    """`_warn(text)` and `_warn(text, LBDWarning)` must say the cause; RenderWarning, StyleWarning
    and UnitWarning say 'your action' unless the call says another one."""
    missing = []
    for p, n, src in _calls({"_warn"}):
        category = ast.unparse(n.args[1]) if len(n.args) > 1 else "LBDWarning"
        if _kw(n, "cause") is None and category.split(".")[-1] in ("LBDWarning", "category"):
            if p.name == "io.py" and category == "category":         # _warn's own definition passes it on
                continue
            missing.append(f"{p.relative_to(REPO)}:{n.lineno}")
    assert not missing, f"warnings without cause=: {missing}"


def test_every_your_file_message_names_its_rule():
    missing = [f"{p.relative_to(REPO)}:{n.lineno}"
               for p, n, src in _calls(GENERAL | FIXED_FILE | {"_warn"})
               if (_says_your_file(n) or (isinstance(n.func, ast.Name) and n.func.id in FIXED_FILE)
                   or (isinstance(n.func, ast.Attribute) and n.func.attr in FIXED_FILE))
               and not _names_rule(n, src)]
    assert not missing, f"'your file' without the rule it breaks (rule=…): {missing}"


def test_every_error_class_has_a_cause():
    """Each error and warning class of LBD and LBD Viewer has a cause of its own, except LBDError,
    LBDFileError and LBDWarning (each call says) and those never shown."""
    import importlib

    lacking, checked = [], 0
    for path in SOURCES:
        base = REPO / ("languages/python/src" if "languages" in path.parts else "viewer/src")
        name = ".".join(path.relative_to(base).with_suffix("").parts).replace(".__init__", "")
        module = None
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.ClassDef) or node.name in INTERNAL | GENERAL | {"LBDWarning"}:
                continue
            module = module or importlib.import_module(name)
            cls = getattr(module, node.name)
            if isinstance(cls, type) and issubclass(cls, BaseException):
                checked += 1
                if getattr(cls, "cause", None) not in CAUSES:
                    lacking.append(f"{name}.{node.name}")
    assert checked > 30 and not lacking, f"error classes without a cause: {lacking}"


def test_a_cause_travels_with_the_error_and_the_warning():
    import pickle

    e = lbd.LBDFileError("x.lbd is damaged", cause=YOUR_FILE, rule="1")
    assert str(e) == "x.lbd is damaged (the file format's rule: §1)" and e.cause == YOUR_FILE and e.rule == "1"
    again = pickle.loads(pickle.dumps(e))                # a worker process sends it back
    assert str(again) == str(e) and again.cause == YOUR_FILE and isinstance(again, OSError)
    category = lbd.io.caused(lbd.plot.render.RenderWarning, YOUR_FILE)
    assert issubclass(category, lbd.plot.render.RenderWarning) and category.cause == YOUR_FILE
    assert pickle.loads(pickle.dumps(category)) is category
    assert cause_of(lbd.plot.render.RenderWarning) == YOUR_ACTION
    assert cause_of(ValueError("not one of LBD's")) == LBD_BUG


# ---- the broken files of the mock data (tests/crosslang/broken.py) ------------------------------


@pytest.fixture(scope="module")
def broken_files(tmp_path_factory):
    sys.path.insert(0, str(REPO / "tests" / "crosslang"))
    import broken

    out = tmp_path_factory.mktemp("broken")
    return out, broken.make_all(out)


def test_broken_files_say_your_file_and_name_their_rule(broken_files):
    out, table = broken_files
    seen = 0
    for name, entry in table.items():
        path = out / name
        if entry["expect"] == "read" or path.suffix != ".lbd":
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                lbd.load(path)
                refused = None
            except lbd.LBDError as e:
                refused = e
        if entry["expect"] == "refuse":
            assert refused is not None, name
            if cause_of(refused) == THE_COMPUTER:              # held by another program, not the file
                continue
            assert cause_of(refused) == YOUR_FILE, (name, str(refused))
            assert "§" in str(refused), (name, str(refused))
            seen += 1
        elif entry["expect"] == "warn":
            mine = [w for w in caught if issubclass(w.category, lbd.LBDWarning)]
            assert any(w.category.cause == YOUR_FILE for w in mine), (name, [str(w.message) for w in mine])
            for w in mine:
                if w.category.cause == YOUR_FILE:
                    assert "§" in str(w.message), (name, str(w.message))
                    seen += 1
    assert seen > 20


def test_a_valid_file_passes_every_rule(broken_files):
    """The valid file every broken one is made from is read without a word (each refusing rule
    lets a valid file through; the cross-language matrix checks every language's)."""
    out, _ = broken_files
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        lbd.load(out / "valid.lbd")


# ---- the viewer: the cause in the answer and in the log -----------------------------------------


@pytest.fixture()
def app(cfg, data_dir):
    client = TestClient(create_app(AppState(cfg, token="t")), base_url="http://127.0.0.1:8000",
                        raise_server_exceptions=False)
    client.headers["X-LBD-Token"] = "t"
    client.post("/api/roots", json={"path": str(data_dir)}).raise_for_status()
    return client, log.path_of(cfg.dir)


def test_a_damaged_file_is_your_file_in_the_answer_and_the_log(app, data_dir):
    client, logfile = app
    bad = data_dir / "cut.lbd"
    bad.write_bytes((data_dir / "curve.lbd").read_bytes()[:3000])
    r = client.get("/api/file", params={"path": str(bad)})
    assert r.status_code == 400 and r.json()["cause"] == YOUR_FILE and "§" in r.json()["detail"]
    line = [x for x in log.read(logfile) if "cut.lbd" in x["text"]][-1]
    assert line["cause"] == YOUR_FILE and line["level"] == "Warning" and line["text"].startswith("cut.lbd")


def test_an_unexpected_error_is_a_bug_in_lbd(app, data_dir, monkeypatch):
    from lbd_viewer import server

    client, logfile = app

    def broken(*a, **k):
        raise ZeroDivisionError("a test")

    monkeypatch.setattr(server, "file_version", broken)
    r = client.get("/api/file", params={"path": str(data_dir / "curve.lbd")})
    assert r.status_code == 500 and r.json()["cause"] == LBD_BUG and "This is a bug" in r.json()["detail"]
    line = [x for x in log.read(logfile) if x["cause"] == LBD_BUG][-1]
    assert line["level"] == "Error" and "ZeroDivisionError: a test" in line["detail"]
    assert line["text"].endswith("unexpected error on GET /api/file") and "curve.lbd" in line["text"]


def test_a_refused_setting_is_your_action(app, data_dir):
    client, logfile = app
    r = client.post("/api/render", json={"path": str(data_dir / "curve.lbd"), "spec": {"kind": "no such kind"}})
    assert r.status_code == 400 and r.json()["cause"] == YOUR_ACTION
    assert log.read(logfile)[-1]["cause"] == YOUR_ACTION
