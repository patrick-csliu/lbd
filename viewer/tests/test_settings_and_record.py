"""Odd settings files and "running viewer" records (plan 23: F-403, F-404, F-406): said with what
to do, never a 500 or a crash of lbd-view."""

import json

import pytest

from lbd_viewer import cli
from lbd_viewer.config import Config, ConfigError

SECTIONS = ["library", "memory", "measurements", "explore", "updates", "display"]


@pytest.mark.parametrize("section", SECTIONS)
@pytest.mark.parametrize("value", [[1], "x", 3])
def test_a_section_that_isnt_an_object_is_said(tmp_path, section, value):
    cfg = Config(tmp_path / "config")
    cfg.settings_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.settings_path.write_text(json.dumps({"roots": [], section: value}), encoding="utf-8")
    with pytest.raises(ConfigError, match=rf"'{section}' must be an object .*fix or delete the file"):
        cfg.settings()


@pytest.mark.parametrize("section", SECTIONS)
def test_a_broken_section_is_a_400_over_http(client, cfg, section):
    cfg.settings_path.write_text(json.dumps({"roots": [], section: [1]}), encoding="utf-8")
    for r in (client.get("/api/state"), client.get("/api/list", params={"path": "."}),
              client.put("/api/settings", json={"theme": "dark"})):
        assert r.status_code == 400, r.text
        assert f"'{section}' must be an object" in r.json()["detail"]


@pytest.mark.parametrize("content", ["null", "[]", "7", '"text"', '{"port": "abc", "token": "t"}',
                                     '{"port": 99999999, "token": "t"}', '{"port": 1, "token": 5}',
                                     '{"port": true, "token": "t"}', '{"port": 1, "token": "\\u00e9"}',
                                     '{"token": "t"}', "", "{broken"])
def test_an_unusable_record_means_no_viewer_is_running(tmp_path, monkeypatch, content):
    lock = tmp_path / "server.json"
    lock.write_text(content, encoding="utf-8")
    monkeypatch.setattr(cli, "lock_path", lambda: lock)
    assert cli._running_server() is None


def test_a_record_of_another_program_on_the_port(tmp_path, monkeypatch):
    """Something answers on the port, but not as the viewer (here: nothing usable at all)."""
    lock = tmp_path / "server.json"
    monkeypatch.setattr(cli, "lock_path", lambda: lock)
    lock.write_text(json.dumps({"port": 1, "token": "t"}), encoding="utf-8")

    def odd(*a, **k):
        raise RuntimeError("a reply no one expected")
    monkeypatch.setattr(cli, "_api", odd)
    assert cli._running_server() is None
    monkeypatch.setattr(cli, "_api", lambda *a, **k: ["not", "a", "pong"])
    assert cli._running_server() is None
