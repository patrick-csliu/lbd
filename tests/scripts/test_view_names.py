"""scripts/write_view_names.py: every language module's copy of the names of a saved view."""

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def script(load_module):
    return load_module("scripts/write_view_names.py")


def spec_view_names():
    """The names the spec lists in §1.5 ("The names of a view."), in its order."""
    text = (REPO / "spec" / "LBD-v1.md").read_text(encoding="utf-8")
    m = re.search(r"\*\*The names of a view\.\*\*(.*?)\n\n", text, re.S)
    assert m, "spec §1.5 has no paragraph 'The names of a view.'"
    return re.findall(r"`([^`]+)`", m.group(1))


def test_the_copies_equal_pythons_view(script, capsys):
    # a name added to lbd.plot.view fails here until the copies are written again
    assert script.main(["--check"]) == 0, capsys.readouterr().err


def test_every_module_has_a_copy_named_by_its_manifest(script):
    # each module refuses a view with a name it doesn't have, with the same words: each needs the list
    langs = script.discover()
    missing = [lang.id for lang in langs if not lang.data.get("view_names")]
    assert not missing, f"these language.toml name no view_names: {missing}"
    named = [lang.dir / lang.data["view_names"] for lang in langs]
    assert script.COPIES == named and all(p.is_file() for p in named)


def test_every_copys_names_are_the_specs(script):
    spec = spec_view_names()
    assert spec[0] == "lbd_view" and len(spec) == len(set(spec))
    from lbd.io import PLOT_SPEC_KEYS

    assert set(spec) == PLOT_SPEC_KEYS
    for p in script.COPIES:
        assert json.loads(p.read_text(encoding="utf-8"))["names"] == spec, p


def test_the_paths_are_inside_the_groups(script):
    data = script.view_names()
    groups = set(data["names"])
    for path in data["paths"]:
        group, _, name = path.partition(".")
        assert group in groups and name, path


def test_check_names_a_changed_copy_and_the_fix(script, tmp_path, monkeypatch, capsys):
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(script.view_names_text(), encoding="utf-8")
    bad.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(script, "COPIES", [good, bad, tmp_path / "missing.json"])
    monkeypatch.setattr(script, "REPO", tmp_path)
    assert script.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "bad.json" in err and "missing.json" in err and "good.json" not in err
    assert "write_view_names.py" in err
    assert script.main([]) == 0                         # writes them
    assert script.main(["--check"]) == 0
