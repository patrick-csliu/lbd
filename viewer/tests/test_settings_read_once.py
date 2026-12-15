"""settings.json is read once until it changes (plan 41, A4): what another program writes is seen, a
save is seen at once, a broken file still says what is wrong, and what a caller changes stays its own."""

import json
import os
import time

import pytest

from lbd_viewer import config as config_module
from lbd_viewer.config import Config, ConfigError


@pytest.fixture()
def reads(monkeypatch):
    """The settings files read so far."""
    real, seen = config_module._read_json, []

    def read(path):
        seen.append(path.name)
        return real(path)
    monkeypatch.setattr(config_module, "_read_json", read)
    return seen


def write(cfg, text, age=60.0):
    """settings.json as another program leaves it, `age` seconds ago."""
    cfg.settings_path.write_text(text, encoding="utf-8")
    when = time.time() - age
    os.utime(cfg.settings_path, (when, when))


def test_read_once_until_another_program_changes_it(cfg, reads):
    write(cfg, json.dumps({"theme": "dark", "plugins": {"debug": ["lbd-a"]}}))
    for _ in range(5):
        assert cfg.settings()["theme"] == "dark"
        assert cfg.plugin_settings() == {"debug": ["lbd-a"]} and cfg.plugin_theme() == (None, None)
        assert cfg.plugin_automations() == [] and cfg.plugin_keys() == [] and cfg.plugin_columns() == []
        assert cfg.problems() == []
    assert len(reads) == 1
    write(cfg, json.dumps({"theme": "light"}), age=30)               # another program, another time
    assert cfg.settings()["theme"] == "light" and cfg.plugin_settings() == {"debug": []}
    cfg.settings_path.unlink()
    assert cfg.settings()["theme"] == "light"                        # none: the defaults
    write(cfg, json.dumps({"theme": "dark"}), age=30)
    assert cfg.settings()["theme"] == "dark"


def test_a_file_written_a_moment_ago_is_read_each_time(cfg):
    """Two changes of the same length in one tick of the file system's clock look the same."""
    write(cfg, json.dumps({"theme": "dark"}), age=0)
    st = os.stat(cfg.settings_path)
    assert cfg.settings()["theme"] == "dark"
    cfg.settings_path.write_text(json.dumps({"theme": "auto"}), encoding="utf-8")
    os.utime(cfg.settings_path, ns=(st.st_atime_ns, st.st_mtime_ns))
    with pytest.raises(ConfigError, match="'theme' must be one of"):
        cfg.settings()


def test_a_save_is_seen_at_once_here_and_by_another_config(cfg):
    other = Config(cfg.dir)
    assert other.settings()["theme"] == cfg.settings()["theme"] == "light"
    cfg.set_theme("dark")
    assert cfg.settings()["theme"] == other.settings()["theme"] == "dark"
    other.set_plugin_debug("lbd-a", True)
    assert cfg.plugin_settings() == {"debug": ["lbd-a"]} and cfg.settings()["theme"] == "dark"


def test_a_broken_file_says_so_each_time_until_it_is_right(cfg, reads):
    write(cfg, "{ not json")
    for _ in range(3):
        with pytest.raises(ConfigError, match="not valid JSON"):
            cfg.settings()
        assert cfg.plugin_settings() == {"debug": []}                # said by the whole file's error
    assert len(reads) == 1
    write(cfg, json.dumps({"theme": "blue"}), age=30)
    for _ in range(2):
        with pytest.raises(ConfigError, match="'theme' must be one of"):
            cfg.settings()
    write(cfg, json.dumps({"theme": "dark"}), age=20)
    assert cfg.settings()["theme"] == "dark"


def test_what_a_caller_changes_in_the_answer_stays_its_own(cfg):
    write(cfg, json.dumps({"roots": ["R"], "plugins": {"automations": [
        {"plugin": "lbd-a", "name": "n", "folder": "f", "output": "o", "parameters": {"deep": {"x": 1}}}]}}))
    s = cfg.settings()
    s["roots"].append("S")
    s["library"]["columns"].clear()
    s["explore"]["keep"]["zoom"] = "changed"
    cfg.plugin_automations()[0]["parameters"]["deep"]["x"] = 2
    again = cfg.settings()
    assert again["roots"] == ["R"] and again["library"]["columns"] and again["explore"]["keep"]["zoom"] is False
    assert cfg.plugin_automations()[0]["parameters"] == {"deep": {"x": 1}}
