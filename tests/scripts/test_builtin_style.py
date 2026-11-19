"""scripts/write_builtin_style.py: the MATLAB and Julia copies of LBD's built-in style."""

import json

import pytest


@pytest.fixture(scope="module")
def script(load_module):
    return load_module("scripts/write_builtin_style.py")


def test_the_copies_equal_the_style_model(script, capsys):
    # A change to lbd.plot.style.Style fails here until the copies are written again.
    assert script.main(["--check"]) == 0, capsys.readouterr().err


def test_check_names_a_changed_copy_and_the_fix(script, tmp_path, monkeypatch, capsys):
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(script.builtin_style_text(), encoding="utf-8")
    bad.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(script, "COPIES", [good, bad, tmp_path / "missing.json"])
    monkeypatch.setattr(script, "REPO", tmp_path)
    assert script.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "bad.json" in err and "missing.json" in err and "good.json" not in err
    assert "write_builtin_style.py" in err
    assert script.main([]) == 0                         # writes them
    assert script.main(["--check"]) == 0


def test_the_copy_is_the_complete_style_without_its_name(script):
    from lbd.plot.style import Style

    data = json.loads(script.builtin_style_text())
    assert "name" not in data
    assert Style.model_validate(data) == Style()
