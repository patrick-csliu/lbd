"""Plan 30 step 1c: a plugin's settings (<config>/plugins/<id>.json), checked against its manifest;
operations and analyses never get them (05-A5)."""

import json
import sys
from pathlib import Path

import pytest

import lbd.plugins
from lbd_viewer.plugin_state import PluginRefused, PluginSettings

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "languages" / "python" / "tests"))
from plugins_helpers import DEMO_MANIFEST  # noqa: E402


@pytest.fixture(scope="module")
def demo():
    return lbd.plugins.read_manifest(DEMO_MANIFEST)


def test_the_defaults_without_a_file(tmp_path, demo):
    s = PluginSettings(tmp_path)
    assert s.read(demo) == {"values": {"decimals": 4, "start_from": "cursors", "notify": True}, "notes": []}


def test_saved_and_read_again(tmp_path, demo):
    s = PluginSettings(tmp_path)
    assert s.write(demo, {"decimals": 6})["values"]["decimals"] == 6
    s.write(demo, {"notify": False})                         # the others keep theirs
    assert PluginSettings(tmp_path).read(demo)["values"] == {"decimals": 6, "start_from": "cursors", "notify": False}
    assert json.loads((tmp_path / "lbd-demo.json").read_text(encoding="utf-8"))["decimals"] == 6


def test_a_wrong_value_is_refused_with_its_name(tmp_path, demo):
    s = PluginSettings(tmp_path)
    with pytest.raises(PluginRefused) as e:
        s.write(demo, {"decimals": 40, "start_from": "never", "colour": "red"})
    text = str(e.value)
    assert "decimals = 40 is above the maximum 12" in text
    assert "start_from should be one of 'cursors', 'view', 'all'" in text
    assert "'colour' isn't a setting of LBD Demo (every place)" in text
    assert len(e.value.problems) == 3 and e.value.cause == "your action"
    assert not (tmp_path / "lbd-demo.json").exists()        # nothing saved


def test_a_stored_value_that_no_longer_fits_gives_the_default_and_says_so(tmp_path, demo):
    (tmp_path / "lbd-demo.json").write_text(json.dumps({"decimals": "many", "old": 1, "notify": False}), encoding="utf-8")
    got = PluginSettings(tmp_path).read(demo)
    assert got["values"] == {"decimals": 4, "start_from": "cursors", "notify": False}
    assert any("decimals should be integer" in n and "default 4" in n for n in got["notes"])
    assert any("'old' is no longer a setting" in n for n in got["notes"])


def test_a_broken_file_gives_the_defaults_and_says_so(tmp_path, demo):
    (tmp_path / "lbd-demo.json").write_text("{broken", encoding="utf-8")
    got = PluginSettings(tmp_path).read(demo)
    assert got["values"]["decimals"] == 4 and "can't be read" in got["notes"][0]


def test_operations_and_analyses_never_get_settings(tmp_path, demo):
    s = PluginSettings(tmp_path)
    s.write(demo, {"decimals": 7})
    assert s.for_call(demo, "analyses") == {} and s.for_call(demo, "operations") == {}
    assert s.for_call(demo, "commands")["decimals"] == 7


def test_only_values_that_differ_from_their_default_are_written(tmp_path, demo):
    """A later version's new default applies to a setting the user never changed."""
    s = PluginSettings(tmp_path)
    s.write(demo, {"decimals": 6})
    assert json.loads((tmp_path / "lbd-demo.json").read_text(encoding="utf-8")) == {"decimals": 6}
    s.write(demo, {"decimals": 4, "notify": False})               # back to its default: left out
    assert json.loads((tmp_path / "lbd-demo.json").read_text(encoding="utf-8")) == {"notify": False}
    assert s.read(demo)["values"] == {"decimals": 4, "start_from": "cursors", "notify": False}
