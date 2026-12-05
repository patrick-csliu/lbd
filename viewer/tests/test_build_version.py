"""Plan 19 (19.1): a development build says the commit it was made from (2.1.0-dev+abc1234); a
release says only its version. Versions are compared with VERSION, never with what is shown."""

import importlib
import sys
import types

import lbd_viewer


def reload_with(monkeypatch, version, commit):
    """lbd_viewer as if it were `version`, with _build.py saying `commit` (None: no _build.py and
    no git)."""
    if commit is None:
        monkeypatch.setitem(sys.modules, "lbd_viewer._build", None)          # import fails
        monkeypatch.setattr("subprocess.run", lambda *a, **k: types.SimpleNamespace(returncode=128, stdout=""))
    else:                                     # a build: its _build.py, not in a git checkout
        monkeypatch.setitem(sys.modules, "lbd_viewer._build", types.SimpleNamespace(COMMIT=commit))
        monkeypatch.setattr("subprocess.run", lambda *a, **k: types.SimpleNamespace(returncode=128, stdout=""))
    source = importlib.util.find_spec("lbd_viewer").origin
    text = open(source, encoding="utf-8").read()
    text = text.replace(f'__version__ = "{lbd_viewer.__version__}"', f'__version__ = "{version}"')
    module = types.ModuleType("lbd_viewer_test")
    module.__file__ = source
    module.__package__ = "lbd_viewer"
    exec(compile(text, source, "exec"), module.__dict__)
    return module


def test_a_development_build_shows_its_commit(monkeypatch):
    m = reload_with(monkeypatch, "2.1.0.dev0", "abc1234")
    assert m.VERSION == "2.1.0-dev" and m.VERSION_SHOWN == "2.1.0-dev+abc1234"


def test_a_release_shows_only_its_version(monkeypatch):
    m = reload_with(monkeypatch, "2.1.0", "abc1234")
    assert m.VERSION_SHOWN == "2.1.0" and m.COMMIT is None


def test_without_a_commit_the_version_alone(monkeypatch):
    m = reload_with(monkeypatch, "2.1.0.dev0", None)
    assert m.VERSION_SHOWN == "2.1.0-dev"


def test_this_checkout_names_its_commit():
    if ".dev" in lbd_viewer.__version__ and lbd_viewer.COMMIT:
        assert lbd_viewer.VERSION_SHOWN == f"{lbd_viewer.VERSION}+{lbd_viewer.COMMIT}"
        assert len(lbd_viewer.COMMIT) >= 7


def test_a_build_with_uncommitted_changes_says_so(monkeypatch):
    """Plan 33 item 4: the stamp of a build made with uncommitted changes, and a source checkout
    with such changes, name the commit with ".modified"."""
    m = reload_with(monkeypatch, "2.1.0.dev0", "abc1234.modified")
    assert m.VERSION_SHOWN == "2.1.0-dev+abc1234.modified"

    answers = {"rev-parse": "abc1234\n", "status": " M viewer/src/x.py\n"}

    def git(args, **kw):
        return types.SimpleNamespace(returncode=0, stdout=answers[args[1]])

    monkeypatch.setitem(sys.modules, "lbd_viewer._build", None)                 # a source checkout
    monkeypatch.setattr("subprocess.run", git)
    source = importlib.util.find_spec("lbd_viewer").origin
    text = open(source, encoding="utf-8").read().replace(
        f'__version__ = "{lbd_viewer.__version__}"', '__version__ = "2.1.0.dev0"')
    module = types.ModuleType("lbd_viewer_test")
    module.__file__ = source
    module.__package__ = "lbd_viewer"
    exec(compile(text, source, "exec"), module.__dict__)
    assert module.VERSION_SHOWN == "2.1.0-dev+abc1234.modified"
    answers["status"] = ""
    exec(compile(text, source, "exec"), module.__dict__)
    assert module.VERSION_SHOWN == "2.1.0-dev+abc1234"


def test_a_checkout_names_its_own_commit_not_an_old_stamp(monkeypatch):
    """Plan 30h, finding 13: a _build.py left in a source checkout by an earlier packaging build
    names an older commit; a checkout asks git, so its log lines and Report name HEAD."""
    answers = {"rev-parse": "ce9b233\n", "status": ""}
    monkeypatch.setitem(sys.modules, "lbd_viewer._build", types.SimpleNamespace(COMMIT="cca00c1"))   # stale
    monkeypatch.setattr("subprocess.run", lambda args, **kw: types.SimpleNamespace(returncode=0, stdout=answers[args[1]]))
    source = importlib.util.find_spec("lbd_viewer").origin
    text = open(source, encoding="utf-8").read().replace(
        f'__version__ = "{lbd_viewer.__version__}"', '__version__ = "2.1.0.dev0"')
    module = types.ModuleType("lbd_viewer_test")
    module.__file__ = source
    module.__package__ = "lbd_viewer"
    exec(compile(text, source, "exec"), module.__dict__)
    assert module.VERSION_SHOWN == "2.1.0-dev+ce9b233"


def _exec_as(monkeypatch, source_file, frozen=False):
    """lbd_viewer's __init__ run as a development version whose file is `source_file`; git, if
    started, fails the test."""
    def no_git(*a, **k):
        raise AssertionError(f"git was started: {a}")

    monkeypatch.setitem(sys.modules, "lbd_viewer._build", types.SimpleNamespace(COMMIT="abc1234"))
    monkeypatch.setattr("subprocess.run", no_git)
    if frozen:
        monkeypatch.setattr(sys, "frozen", True, raising=False)
    source = importlib.util.find_spec("lbd_viewer").origin
    text = open(source, encoding="utf-8").read().replace(
        f'__version__ = "{lbd_viewer.__version__}"', '__version__ = "2.1.0.dev0"')
    module = types.ModuleType("lbd_viewer_test")
    module.__file__ = str(source_file)
    module.__package__ = "lbd_viewer"
    exec(compile(text, str(source_file), "exec"), module.__dict__)
    return module


def test_a_packaged_app_or_an_installed_copy_never_runs_git(monkeypatch, tmp_path):
    """Recheck N4: every process of the app imports lbd_viewer; a packaged app (sys.frozen) and a
    copy outside a git checkout read _build.py and never start git (a console window would flash)."""
    source = importlib.util.find_spec("lbd_viewer").origin
    assert _exec_as(monkeypatch, source, frozen=True).VERSION_SHOWN == "2.1.0-dev+abc1234"
    installed = tmp_path / "site-packages" / "lbd_viewer" / "__init__.py"
    installed.parent.mkdir(parents=True)
    assert _exec_as(monkeypatch, installed).VERSION_SHOWN == "2.1.0-dev+abc1234"


def test_git_starts_without_a_console_window(monkeypatch):
    """Recheck N4: in a checkout git is asked with CREATE_NO_WINDOW on Windows, as elsewhere in LBD."""
    import os
    import subprocess

    seen = []

    def git(args, **kw):
        seen.append(kw.get("creationflags"))
        return types.SimpleNamespace(returncode=0, stdout="abc1234\n" if args[1] == "rev-parse" else "")

    monkeypatch.setattr("subprocess.run", git)
    assert lbd_viewer._git_commit() == "abc1234"
    if os.name == "nt":
        assert seen == [subprocess.CREATE_NO_WINDOW] * 2
