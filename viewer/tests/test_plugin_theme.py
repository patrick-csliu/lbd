"""A plugin's colour theme (plan 30, 3c): its own setting `display.plugin_theme`, read from the
plugin's manifest (no code of it runs); a theme that can't be used means LBD's own colours with a
one-line note, and settings.json is never refused for it. Without plugins nothing changes."""

import json

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS

DEMO = TEST_PLUGINS / "lbd-demo"


def make_client(cfg, dev: bool):
    state = AppState(cfg, token="t")
    if dev:
        state.plugins.use_options(dev_folders=[DEMO])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    return client, state


@pytest.fixture()
def demo(cfg):
    client, state = make_client(cfg, dev=True)
    yield client
    state.close()


def test_without_plugins_nothing_to_choose_and_no_note(cfg):
    client, state = make_client(cfg, dev=False)
    try:
        s = client.get("/api/state").json()
        assert s["plugin_theme"] == {"chosen": None, "theme": None, "themes": [], "note": None}
        assert "plugin_theme" not in json.dumps(cfg.settings())        # nothing written for it
    finally:
        state.close()


def test_the_demos_theme_is_offered_chosen_and_given_with_its_colours(demo, cfg):
    s = demo.get("/api/state").json()["plugin_theme"]
    assert {"id": "lbd-demo/sunset", "title": "Demo sunset", "plugin": "lbd-demo"} in \
        [{**t, "plugin": "lbd-demo"} for t in s["themes"]]
    r = demo.put("/api/settings", json={"plugin_theme": "lbd-demo/sunset"})
    r.raise_for_status()
    theme = r.json()["plugin_theme"]["theme"]
    assert theme["id"] == "lbd-demo/sunset" and theme["colors"]["accent"] == "#c2571a"
    assert theme["dark_colors"] == {}                       # none given: LBD's own dark colours
    assert cfg.plugin_theme() == ("lbd-demo/sunset", None)
    # "" is LBD's own colours again
    assert demo.put("/api/settings", json={"plugin_theme": ""}).json()["plugin_theme"]["theme"] is None
    assert cfg.plugin_theme() == (None, None)


def test_a_theme_whose_plugin_is_turned_off_falls_back_with_a_note(demo, cfg):
    demo.put("/api/settings", json={"plugin_theme": "lbd-demo/sunset"}).raise_for_status()
    demo.post("/api/plugins/lbd-demo/off").raise_for_status()
    s = demo.get("/api/state").json()
    assert s["plugin_theme"]["theme"] is None and s["plugin_theme"]["chosen"] == "lbd-demo/sunset"
    note = ("The theme 'sunset' of LBD Demo isn't used: the plugin is turned off: LBD's Light colours are used. "
            "Choose another in Settings → General.")
    assert s["plugin_theme"]["note"] == note
    assert cfg.plugin_theme() == ("lbd-demo/sunset", None)      # kept: turned on again, it is used again
    demo.post("/api/plugins/lbd-demo/on").raise_for_status()
    assert demo.get("/api/state").json()["plugin_theme"]["theme"]["id"] == "lbd-demo/sunset"


def test_a_theme_the_plugin_doesnt_have_falls_back_with_a_note(demo, cfg):
    cfg.set_plugin_theme("lbd-demo/autumn")
    s = demo.get("/api/state").json()["plugin_theme"]
    assert s["theme"] is None and "the plugin has no theme 'autumn'" in s["note"]


def test_a_wrong_stored_value_never_refuses_settings_json(demo, cfg):
    cfg.set_theme("dark")
    data = json.loads(cfg.settings_path.read_text(encoding="utf-8"))
    data.setdefault("display", {})["plugin_theme"] = 42
    cfg.settings_path.write_text(json.dumps(data), encoding="utf-8")
    assert cfg.settings()["theme"] == "dark"                       # the rest of the settings as they are
    value, note = cfg.plugin_theme()
    assert value is None and "plugin_theme" in note and "LBD's own colours are used" in note
    s = demo.get("/api/state").json()
    assert s["theme"] == "dark" and s["plugin_theme"]["theme"] is None and s["plugin_theme"]["note"] == note


def test_a_wrong_value_sent_is_refused_and_reset_general_takes_it_away(demo, cfg):
    assert demo.put("/api/settings", json={"plugin_theme": "sunset"}).status_code == 400
    demo.put("/api/settings", json={"plugin_theme": "lbd-demo/sunset"}).raise_for_status()
    demo.post("/api/settings/reset", json={"section": "general"}).raise_for_status()
    assert cfg.plugin_theme() == (None, None)
