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


def test_the_copies_are_the_ones_the_manifests_name(script):
    # no list of languages here: each module that keeps a copy names it (language.toml builtin_style)
    named = [lang.dir / lang.data["builtin_style"] for lang in script.discover() if "builtin_style" in lang.data]
    assert named and script.COPIES == named
    assert all(p.is_file() for p in named)


def test_beside_each_copy_one_quantitys_defaults(script):
    # each quantity of a style file is made complete as Python's complete_style makes it
    from lbd.plot.style import QuantityStyle

    for p in script.COPIES:
        data = json.loads(p.with_name(script.QUANTITY_FILE).read_text(encoding="utf-8"))
        assert set(data) == set(QuantityStyle.model_fields)
        assert QuantityStyle.model_validate(data) == QuantityStyle()


def test_the_copy_is_this_lbds_style_version(script):
    # MATLAB and Julia write the copy (merged with a style file) as /plot style_base: it must carry
    # the style version, or LBD reads it as a style of an older LBD (spec §1.5)
    from lbd.plot.style import STYLE_VERSION

    data = json.loads(script.builtin_style_text())
    assert next(iter(data)) == "lbd_style" and data["lbd_style"] == STYLE_VERSION == 4
