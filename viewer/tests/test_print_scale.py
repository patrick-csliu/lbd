"""'100% (print size)' (plan 22.11), the server's side: the screens' calibrations in the viewer's
settings (`display.screens`, physical pixels per mm per screen) and `GET /api/screen`, the
system's size of the screen offered as a first guess; a failing system query answers null."""

import logging

import pytest

from lbd_viewer import screen
from lbd_viewer.config import ConfigError


def test_calibrations_are_kept_per_screen_and_merged(cfg):
    assert cfg.settings()["display"] == {"screens": {}, "tab_names": "title", "files_view": "beside"}
    cfg.set_display({"screens": {"1920x1080": 4.2}})
    cfg.set_display({"screens": {"2560x1440": 6.0}})           # another screen: both kept
    assert cfg.settings()["display"]["screens"] == {"1920x1080": 4.2, "2560x1440": 6.0}
    cfg.set_display({"screens": {"1920x1080": None}})          # forgotten: that screen only
    assert cfg.settings()["display"]["screens"] == {"2560x1440": 6.0}


@pytest.mark.parametrize("screens", [{"wide": 4.0}, {"1920x1080": 0}, {"1920x1080": 1000}, {"1920x1080": "4"},
                                     {"1920x1080": True}, {"1920x1080": float("nan")}])
def test_a_calibration_outside_what_screens_have_is_refused(cfg, screens):
    with pytest.raises(ConfigError):
        cfg.set_display({"screens": screens})
    assert cfg.settings()["display"]["screens"] == {}


def test_an_automatic_approximate_calibration_is_kept_with_its_mark(cfg):
    """28.19: the page keeps 96 dpi at the pixel ratio it first saw a screen at, marked approximate;
    a calibration of that screen replaces it."""
    auto = {"px_per_mm": 96 / 25.4 * 1.5, "physical": "2880x1620", "approximate": True}
    cfg.set_display({"screens": {"1920x1080": auto}})
    assert cfg.settings()["display"]["screens"] == {"1920x1080": auto}
    cfg.set_display({"screens": {"1920x1080": {"px_per_mm": 5.0, "physical": "2880x1620"}}})
    assert cfg.settings()["display"]["screens"] == {"1920x1080": {"px_per_mm": 5.0, "physical": "2880x1620"}}
    # "approximate": false is a calibration (not stored as a mark)
    cfg.set_display({"screens": {"1920x1080": {"px_per_mm": 5.0, "physical": "2880x1620", "approximate": False}}})
    assert cfg.settings()["display"]["screens"] == {"1920x1080": {"px_per_mm": 5.0, "physical": "2880x1620"}}


@pytest.mark.parametrize("value", [{"px_per_mm": 4.0, "physical": "1920x1080", "approximate": "yes"},
                                   {"px_per_mm": 4.0, "physical": "1920x1080", "guess": True}])
def test_a_wrong_approximate_mark_is_refused(cfg, value):
    with pytest.raises(ConfigError, match="1920x1080"):
        cfg.set_display({"screens": {"1920x1080": value}})
    assert cfg.settings()["display"]["screens"] == {}


def test_unknown_display_settings_are_refused(cfg):
    with pytest.raises(ConfigError, match="unknown display setting"):
        cfg.set_display({"zoom": 2})


def test_reset_of_the_display_section_forgets_every_calibration(cfg):
    cfg.set_display({"screens": {"1920x1080": 4.2}})
    cfg.reset_section("display")
    assert cfg.settings()["display"]["screens"] == {}


def test_a_broken_display_setting_in_the_file_says_where(cfg):
    cfg.settings_path.write_text('{"display": {"screens": {"1920x1080": -3}}}', encoding="utf-8")
    with pytest.raises(ConfigError, match="settings.json.*fix or delete"):
        cfg.settings()


def test_settings_over_http(client):
    s = client.put("/api/settings", json={"display": {"screens": {"1920x1080": 4.5}}})
    assert s.status_code == 200 and s.json()["display"] == {"screens": {"1920x1080": 4.5}, "tab_names": "title", "files_view": "beside"}
    assert client.get("/api/state").json()["defaults"]["display"] == {"display.screens": {}, "display.tab_names": "title", "display.files_view": "beside"}
    bad = client.put("/api/settings", json={"display": {"screens": {"1920x1080": 0}}})
    assert bad.status_code == 400 and "pixels per mm" in bad.json()["detail"]


# ---- the file tabs' names (28.27), also a display setting

def test_tab_names_are_titles_by_default_and_kept_beside_the_calibrations(cfg):
    assert cfg.settings()["display"]["tab_names"] == "title"
    cfg.set_display({"screens": {"1920x1080": 4.2}})
    cfg.set_display({"tab_names": "file_name"})
    assert cfg.settings()["display"] == {"screens": {"1920x1080": 4.2}, "tab_names": "file_name", "files_view": "beside"}
    cfg.set_display({"screens": {"2560x1440": 6.0}})                  # a calibration keeps the choice
    assert cfg.settings()["display"]["tab_names"] == "file_name"
    cfg.reset_section("display")
    assert cfg.settings()["display"] == {"screens": {}, "tab_names": "title", "files_view": "beside"}


@pytest.mark.parametrize("value", ["path", "", None, 1, ["title"]])
def test_other_tab_names_are_refused(cfg, value):
    with pytest.raises(ConfigError, match="tab_names.*title, file_name"):
        cfg.set_display({"tab_names": value})
    assert cfg.settings()["display"]["tab_names"] == "title"


def test_a_settings_file_from_before_tab_names_reads_as_titles(cfg):
    cfg.settings_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.settings_path.write_text('{"display": {"screens": {"1920x1080": 4.0}}}', encoding="utf-8")
    assert cfg.settings()["display"] == {"screens": {"1920x1080": 4.0}, "tab_names": "title", "files_view": "beside"}
    cfg.settings_path.write_text('{"display": {"screens": {}, "tab_names": "name"}}', encoding="utf-8")
    with pytest.raises(ConfigError, match="settings.json.*tab_names.*fix or delete"):
        cfg.settings()


def test_tab_names_over_http(client):
    r = client.put("/api/settings", json={"display": {"tab_names": "file_name"}})
    assert r.status_code == 200 and r.json()["display"]["tab_names"] == "file_name"
    assert client.get("/api/state").json()["display"]["tab_names"] == "file_name"
    bad = client.put("/api/settings", json={"display": {"tab_names": "path"}})
    assert bad.status_code == 400 and "tab_names" in bad.json()["detail"]


# ---- where the work pages' Files view sits (plan 30d, 2c), also a display setting

def test_files_view_is_beside_by_default_over_on_request_and_reset(cfg):
    assert cfg.settings()["display"]["files_view"] == "beside"
    cfg.set_display({"files_view": "over"})
    cfg.set_display({"tab_names": "file_name"})                       # another setting keeps it
    assert cfg.settings()["display"]["files_view"] == "over"
    cfg.reset_section("display")
    assert cfg.settings()["display"]["files_view"] == "beside"


@pytest.mark.parametrize("value", ["float", "", None, True])
def test_other_files_views_are_refused(cfg, value):
    with pytest.raises(ConfigError, match="files_view.*beside, over"):
        cfg.set_display({"files_view": value})
    assert cfg.settings()["display"]["files_view"] == "beside"


def test_files_view_over_http(client):
    r = client.put("/api/settings", json={"display": {"files_view": "over"}})
    assert r.status_code == 200 and r.json()["display"]["files_view"] == "over"
    assert client.get("/api/state").json()["display"]["files_view"] == "over"


def test_the_screen_answers_a_size_or_null(client):
    r = client.get("/api/screen")
    assert r.status_code == 200
    size = r.json()
    assert size is None or (size["source"] == "system" and size["width_mm"] > 0 and size["height_mm"] > 0)


def test_a_failing_system_query_answers_null_and_is_logged(client, monkeypatch, caplog):
    def broken():
        raise OSError("no display")

    monkeypatch.setattr(screen, "_query", lambda: broken)
    with caplog.at_level(logging.WARNING, logger="lbd_viewer.screen"):
        r = client.get("/api/screen")
    assert r.status_code == 200 and r.json() is None
    assert "no display" in caplog.text


def test_a_placeholder_size_is_not_offered(monkeypatch):
    monkeypatch.setattr(screen, "_query", lambda: lambda: (0.0, 0.0))
    assert screen.screen_size() is None
    monkeypatch.setattr(screen, "_query", lambda: lambda: (527.0, 296.0))
    assert screen.screen_size() == {"width_mm": 527.0, "height_mm": 296.0, "source": "system"}


def test_xrandr_output_gives_the_primary_screen():
    text = """Screen 0: minimum 320 x 200, current 4480 x 1440, maximum 16384 x 16384
HDMI-1 connected 1920x1080+2560+0 (normal left inverted right x axis y axis) 527mm x 296mm
   1920x1080     60.00*+
DP-1 connected primary 2560x1440+0+0 (normal left inverted right x axis y axis) 597mm x 336mm
   2560x1440     59.95*+
DP-2 disconnected (normal left inverted right x axis y axis)
"""
    assert screen.parse_xrandr(text) == (597.0, 336.0)
    assert screen.parse_xrandr(text.replace(" primary", "")) == (527.0, 296.0)
    assert screen.parse_xrandr("Screen 0: minimum 320 x 200\nVirtual-1 connected 1024x768+0+0 0mm x 0mm\n") == (0.0, 0.0)
    assert screen.parse_xrandr("") is None


# ---- plan 23: F-705 (a calibration kept with the screen's physical size), F-710 ------------------


def test_a_calibration_keeps_the_physical_size_it_was_made_on(cfg):
    """F-705: {px_per_mm, physical}; the old shape (a number) still works."""
    cfg.set_display({"screens": {"2048x1152": {"px_per_mm": 4.3, "physical": "2560x1440"}, "1920x1080": 4.2}})
    assert cfg.settings()["display"]["screens"] == {"2048x1152": {"px_per_mm": 4.3, "physical": "2560x1440"},
                                                    "1920x1080": 4.2}


@pytest.mark.parametrize("value", [{"px_per_mm": 4.3}, {"px_per_mm": 4.3, "physical": "wide"},
                                   {"px_per_mm": 0, "physical": "2560x1440"},
                                   {"px_per_mm": 4.3, "physical": "2560x1440", "zoom": 1}])
def test_a_broken_calibration_with_its_size_is_refused(cfg, value):
    with pytest.raises(ConfigError):
        cfg.set_display({"screens": {"2048x1152": value}})


def test_the_system_also_says_the_screens_pixels(monkeypatch):
    """F-710: the page offers the system's size only for the screen it is about."""
    monkeypatch.setattr(screen, "_query", lambda: lambda: (597.0, 336.0, 2560, 1440))
    assert screen.screen_size() == {"width_mm": 597.0, "height_mm": 336.0, "source": "system",
                                    "width_px": 2560, "height_px": 1440}


def test_xrandr_gives_the_primary_screens_pixels_too():
    text = "DP-1 connected primary 2560x1440+0+0 (normal left) 597mm x 336mm\n"
    assert screen.parse_xrandr(text, pixels=True) == (597.0, 336.0, 2560, 1440)
