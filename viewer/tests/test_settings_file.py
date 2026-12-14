"""LBD's settings and presets taken to another computer in a file (plan 39 step 8): what changes is said first, a preset of the same
name is kept beside the one here, and what belongs to one computer stays there."""

import json

import pytest

from lbd_viewer import settings_file
from lbd_viewer.config import Config, ConfigError


@pytest.fixture
def two(tmp_path):
    a, b = Config(tmp_path / "a"), Config(tmp_path / "b")
    (tmp_path / "data").mkdir()
    a.add_root(str(tmp_path / "data"), "synced")
    a.set_theme("dark")
    a.set_memory({"maximum_gb": 3})
    a.set_library({"previews": "nearby", "columns": ["name", "date"]})
    a.save_preset("mine", {"rcparams": {"lines.linewidth": 3.0}})
    a.save_preset("both", {"rcparams": {"lines.linewidth": 4.0}})
    b.save_preset("both", {"rcparams": {"lines.linewidth": 5.0}})
    a.set_default_style("both")
    return a, b


def moved(a):
    return settings_file.read(json.dumps(settings_file.write(a, "1.2.3")))


def test_what_would_change_is_said_and_nothing_is_changed(two):
    a, b = two
    before = b.settings()
    what = settings_file.compare(b, moved(a))
    assert {x["key"]: (x["now"], x["new"]) for x in what["settings"]} == {
        "theme": ("light", "dark"), "library.previews": ("all", "nearby"), "library.columns": (["name", "date", "sweep"], ["name", "date"])}
    assert sorted((p["name"], p["as"]) for p in what["presets"]) == [("both", "both 2"), ("mine", "mine")]
    assert what["refused"] == [] and b.settings() == before and "mine" not in b.style_names()


def test_taking_it_keeps_the_presets_here_and_this_computers_own(two):
    a, b = two
    settings_file.take(b, moved(a), settings=True, presets=True)
    s = b.settings()
    assert s["theme"] == "dark" and s["library"]["previews"] == "nearby" and s["roots"] == [] and s["folder_kinds"] == []
    assert s["memory"]["maximum_gb"] is None and s["default_style"] == "both 2"
    width = {n: b.resolve(preset=n).to_rcparams()["lines.linewidth"] for n in ("mine", "both", "both 2")}
    assert width == {"mine": 3.0, "both": 5.0, "both 2": 4.0}
    again = settings_file.compare(b, moved(a))                               # a second time: nothing is added again
    assert again["presets"] == [] and again["settings"] == [] and again["same"] == 2


def test_only_the_presets(two):
    a, b = two
    settings_file.take(b, moved(a), settings=False, presets=True)
    assert b.settings()["theme"] == "light" and "mine" in b.style_names() and b.settings()["default_style"] == "default"


def test_a_value_this_lbd_doesnt_know_is_said_the_others_are_taken(two):
    a, b = two
    given = moved(a)
    given["settings"]["theme"] = "sepia"
    given["settings"]["library.unheard_of"] = 1
    given["presets"]["broken"] = "x"
    what = settings_file.take(b, given, settings=True, presets=True)
    assert len(what["refused"]) == 2 and "sepia" in what["refused"][0] and "broken" in what["refused"][1]
    assert b.settings()["theme"] == "light" and b.settings()["library"]["previews"] == "nearby"


@pytest.mark.parametrize("text,words", [("hello", "isn't a file with LBD's settings"), ("{}", "isn't a file"), ('{"lbd_settings": 9}', "newer LBD"),
                                        ('{"lbd_settings": 1, "presets": []}', "damaged")])
def test_another_file_is_refused_in_words(text, words):
    with pytest.raises(ConfigError, match=words):
        settings_file.read(text)


def test_over_http(client):
    r = client.get("/api/settings/file")
    assert r.status_code == 200 and "LBD settings" in r.headers["content-disposition"]
    given = r.json()
    given["settings"]["theme"] = "dark"
    text = json.dumps(given)
    assert [x["key"] for x in client.post("/api/settings/file", json={"content": text}).json()["settings"]] == ["theme"]
    assert client.get("/api/state").json()["theme"] == "light"
    assert client.post("/api/settings/file", json={"content": text, "settings": True}).status_code == 200
    assert client.get("/api/state").json()["theme"] == "dark"
    assert client.post("/api/settings/file", json={"content": "x"}).status_code == 400
