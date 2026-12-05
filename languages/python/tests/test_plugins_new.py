"""Plan 30g step 1: `lbd plugin new <id>`, a plugin project from LBD's template. The project it
makes passes `lbd plugin check` and its own tests as it is."""

import subprocess
import sys

import pytest

from lbd import cli
from lbd.plugins import checking
from lbd.plugins.discovery import in_development_folder


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    parent = tmp_path_factory.mktemp("new")
    assert cli.main(["plugin", "new", "lbd-peak-area", "--in", str(parent)]) == 0
    return parent / "lbd-peak-area"


def test_the_project_has_its_files_and_lbd_reads_it(project):
    files = sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file())
    assert files == [".gitignore", "README.md", "pyproject.toml", "src/lbd_peak_area/__init__.py",
                     "src/lbd_peak_area/analysis.py", "src/lbd_peak_area/lbd-plugin.toml",
                     "tests/test_lbd_peak_area.py"]
    (found,) = in_development_folder(project)
    assert found.error is None and found.id == "lbd-peak-area" and found.version == "0.1.0"
    assert found.manifest.name == "Peak area"
    assert [f"{k}/{c.name}" for k, c in found.manifest.contributions.items()] == ["analyses/mean"]
    assert "$" not in "".join(p.read_text(encoding="utf-8") for p in project.rglob("*") if p.is_file())


def test_the_project_passes_lbd_plugin_check(project):
    lines = checking.check(project)
    assert [(x.status, x.what) for x in lines] == [
        ("ok", "manifest"), ("ok", "requires_lbd"), ("ok", "package"), ("ok", "packages"),
        ("ok", "import lbd_peak_area.analysis"),
        ("ok", "analyses/mean")]


def test_the_projects_own_tests_pass(project):
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=project,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "3 passed" in r.stdout


def test_a_wrong_id_or_a_folder_in_use_is_refused(tmp_path, capsys):
    assert cli.main(["plugin", "new", "peak-area", "--in", str(tmp_path)]) == 2
    assert "'peak-area' is not a plugin id: 'lbd-' then lowercase letters" in capsys.readouterr().err
    assert cli.main(["plugin", "new", "lbd-viewer", "--in", str(tmp_path)]) == 2
    assert "one of LBD's own names" in capsys.readouterr().err
    (tmp_path / "lbd-taken").mkdir()
    (tmp_path / "lbd-taken" / "notes.txt").write_text("mine", encoding="utf-8")
    assert cli.main(["plugin", "new", "lbd-taken", "--in", str(tmp_path)]) == 1
    assert "exists and isn't empty" in capsys.readouterr().err
    assert (tmp_path / "lbd-taken" / "notes.txt").read_text(encoding="utf-8") == "mine"


def test_the_name_shown_can_be_given(tmp_path, capsys):
    assert cli.main(["plugin", "new", "lbd-fit", "--in", str(tmp_path), "--name", "Fits (quickly)"]) == 0
    (found,) = in_development_folder(tmp_path / "lbd-fit")
    assert found.error is None and found.manifest.name == "Fits (quickly)"
    for name in (r"A\B fit", 'Fits "quickly"', "Two" + chr(10) + "lines"):    # written into TOML as it is: refused
        assert cli.main(["plugin", "new", "lbd-fit-two", "--in", str(tmp_path), "--name", name]) == 2
        assert "the name can't hold" in capsys.readouterr().err
    assert not (tmp_path / "lbd-fit-two").exists()


def test_a_target_that_is_a_file_is_refused(tmp_path, capsys):
    (tmp_path / "lbd-file").write_text("mine", encoding="utf-8")
    assert cli.main(["plugin", "new", "lbd-file", "--in", str(tmp_path)]) == 1
    assert "is a file" in capsys.readouterr().err


def test_the_project_runs_on_the_pythons_lbd_viewer_runs_on(project):
    import re
    from pathlib import Path

    from lbd.plugins import cli as plugin_cli

    viewer = Path(__file__).resolve().parents[3] / "viewer" / "pyproject.toml"
    [said] = re.findall(r'^requires-python = "(.*)"', viewer.read_text(encoding="utf-8"), re.M)
    assert plugin_cli.VIEWER_PYTHON == said
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert f'requires-python = "{said}"' in text


@pytest.mark.parametrize("command", [["plugin", "bundle", "--help"], ["plugin", "new", "--help"]])
def test_the_command_writes_on_a_console_that_cant_show_every_character(command):
    import os

    env = dict(os.environ, PYTHONIOENCODING="ascii")
    r = subprocess.run([sys.executable, "-c", "import sys; from lbd.cli import main; sys.exit(main())", *command],
                       capture_output=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert b"usage" in r.stdout
