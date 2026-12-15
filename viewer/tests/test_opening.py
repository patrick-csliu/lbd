"""How the viewer's pages open (plan 40): LBD's own window, a Chrome or Edge window, a browser tab."""

import json
import sys
import threading
import types

import pytest
from fastapi.testclient import TestClient

from lbd_viewer import opening
from lbd_viewer.config import Config, ConfigError
from lbd_viewer.server import AppState, create_app

EDGE = "C:/Edge/msedge.exe"


# -- the rule

def test_the_way_asked_for_is_used_when_this_computer_has_it():
    assert opening.choose("window", None, EDGE) == opening.Choice("window", None, None)
    assert opening.choose("browser-window", "no engine", EDGE) == opening.Choice("browser-window", EDGE, None)
    assert opening.choose("tab", None, EDGE) == opening.Choice("tab", None, None)


def test_without_the_system_engine_a_chrome_or_edge_window_and_why():
    c = opening.choose("window", "WebKitGTK isn't installed", "/usr/bin/chromium")
    assert c.way == "browser-window" and c.browser == "/usr/bin/chromium"
    assert "WebKitGTK isn't installed" in c.note and "Chrome or Edge window instead" in c.note


def test_with_neither_a_browser_tab_and_why():
    c = opening.choose("window", "WebKitGTK isn't installed", None)
    assert c.way == "tab" and "no Chrome or Edge is installed" in c.note and "WebKitGTK" in c.note
    c = opening.choose("browser-window", None, None)
    assert c.way == "tab" and "No Chrome, Edge, Chromium or Brave was found" in c.note


def test_an_unknown_way_is_refused_with_the_known_ones():
    with pytest.raises(ValueError, match="window, browser-window, tab"):
        opening.choose("kiosk", None, None)


# -- finding a Chrome-like browser

def test_windows_takes_the_browser_the_registry_names_if_the_program_is_there(tmp_path):
    chrome = tmp_path / "chrome.exe"
    chrome.write_bytes(b"")
    known = {"msedge.exe": str(tmp_path / "gone" / "msedge.exe"), "chrome.exe": str(chrome)}
    assert opening.find_browser("win32", app_paths=known.get) == str(chrome)   # Edge's entry is stale
    assert opening.find_browser("win32", app_paths=lambda name: None) is None


def test_macos_looks_for_the_apps_in_the_applications_folders(tmp_path):
    (tmp_path / "Microsoft Edge.app").mkdir()
    assert opening.find_browser("darwin", app_folders=[tmp_path / "none", tmp_path]) == str(tmp_path / "Microsoft Edge.app")
    assert opening.find_browser("darwin", app_folders=[tmp_path / "none"]) is None


def test_linux_looks_for_the_commands():
    found = {"chromium": "/usr/bin/chromium"}
    assert opening.find_browser("linux", which=found.get) == "/usr/bin/chromium"
    assert opening.find_browser("linux", which=lambda name: None) is None


def test_the_command_for_an_app_window():
    assert opening.browser_window_command(EDGE, "http://x/", "win32") == [EDGE, "--app=http://x/"]
    assert opening.browser_window_command("/Applications/Google Chrome.app", "http://x/", "darwin") == [
        "open", "-n", "-a", "/Applications/Google Chrome.app", "--args", "--app=http://x/"]


# -- showing pages

class FakeHost:
    def __init__(self, windows=0):
        self.opened, self.windows, self.focused = [], windows, 0

    def open(self, url):
        self.opened.append(url)

    def focus(self):
        self.focused += 1
        return self.windows > 0


def test_lbds_window_comes_forward_instead_of_a_new_one():
    host = FakeHost(windows=1)
    o = opening.Opener(opening.Choice("window", None, None), host)
    assert o.show([], "http://main/") and host.focused == 1 and host.opened == []
    assert o.show(["http://a/"], "http://main/") and host.opened == ["http://a/"]


def test_with_no_window_open_the_main_page_opens_unless_only_forward_was_asked():
    host = FakeHost(windows=0)
    o = opening.Opener(opening.Choice("window", None, None), host)
    assert not o.show([], "http://main/", forward_only=True) and host.opened == []
    assert o.show([], "http://main/") and host.opened == ["http://main/"]


def test_a_browser_tab_can_never_be_brought_forward():
    tabs = []
    o = opening.Opener(opening.Choice("tab", None, None), open_tab=tabs.append)
    assert not o.show([], "http://main/", forward_only=True) and tabs == []
    assert o.show(["http://a/", "http://b/"], "http://main/") and tabs == ["http://a/", "http://b/"]


def test_a_chrome_window_is_started_with_the_page(monkeypatch):
    started = []
    monkeypatch.setattr(opening, "open_in_browser_window", lambda browser, url: started.append((browser, url)))
    o = opening.Opener(opening.Choice("browser-window", EDGE, None))
    assert o.show([], "http://main/") and started == [(EDGE, "http://main/")]


# -- the setting, on this computer only

def test_the_setting_is_kept_beside_the_database_not_in_settings_json(tmp_path):
    cfg = Config(tmp_path / "config")
    assert cfg.open_in() == "window"                          # the default
    cfg.set_open_in("tab")
    assert cfg.open_in() == "tab"
    assert json.loads(cfg.local_path.read_text(encoding="utf-8")) == {"open_in": "tab"}
    assert "open_in" not in cfg.settings_path.read_text(encoding="utf-8") if cfg.settings_path.exists() else True
    with pytest.raises(ConfigError, match="window, browser-window, tab"):
        cfg.set_open_in("kiosk")


def test_a_damaged_local_file_is_said_and_can_be_set_again(tmp_path):
    cfg = Config(tmp_path / "config")
    cfg.local_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.local_path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError, match="this-computer.json is not valid JSON"):
        cfg.open_in()
    cfg.set_open_in("browser-window")
    assert cfg.open_in() == "browser-window"


# -- over HTTP

@pytest.fixture()
def viewer(tmp_path):
    state = AppState(Config(tmp_path / "config"), token="t0k", port=8000)
    c = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    c.headers["X-LBD-Token"] = "t0k"
    yield state, c
    state.close()


def test_a_viewer_that_doesnt_open_pages_itself_says_so(viewer):
    state, c = viewer
    r = c.post("/api/show", json={"urls": []})
    assert r.status_code == 409 and "doesn't open pages itself" in r.json()["detail"]


def test_show_opens_only_the_viewers_own_pages(viewer):
    state, c = viewer
    host = FakeHost(windows=1)
    state.opener = opening.Opener(opening.Choice("window", None, None), host)
    r = c.post("/api/show", json={"urls": ["http://127.0.0.1:8000/?token=t0k&open=a.lbd"]})
    assert r.json() == {"shown": True, "way": "window"} and host.opened == ["http://127.0.0.1:8000/?token=t0k&open=a.lbd"]
    r = c.post("/api/show", json={"urls": ["https://example.com/"]})
    assert r.status_code == 400 and "only the viewer's own pages" in r.json()["detail"]
    assert c.post("/api/show", json={"urls": [], "forward_only": True}).json()["shown"] and host.focused == 1


def test_a_window_asked_of_a_viewer_without_its_windows_loop_is_the_next_way(viewer, monkeypatch):
    state, c = viewer
    tabs = []
    state.opener = opening.Opener(opening.Choice("tab", None, None), open_tab=tabs.append)
    monkeypatch.setattr(opening, "window_problem", lambda platform=None: None)
    monkeypatch.setattr(opening, "find_browser", lambda platform=None: None)
    r = c.post("/api/show", json={"urls": [], "way": "window"})
    assert r.json()["way"] == "tab" and tabs == ["http://127.0.0.1:8000/?token=t0k"]
    assert any("started without its own window" in w for w in c.get("/api/state").json()["warnings"])


def test_the_setting_over_http(viewer, monkeypatch):
    state, c = viewer
    monkeypatch.setattr(opening, "available", lambda platform=None: {"window": None, "browser-window": "none", "tab": None})
    r = c.get("/api/open-in").json()
    assert r == {"open_in": "window", "opened_in": "tab", "available": {"window": None, "browser-window": "none", "tab": None}}
    assert c.put("/api/open-in", json={"open_in": "tab"}).json()["open_in"] == "tab"
    assert c.put("/api/open-in", json={"open_in": "kiosk"}).status_code == 400
    assert c.get("/api/state").json()["opened_in"] == "tab"


# ---- plan 41, A2: the window before the viewer's modules -------------------------------------------

def test_the_light_settings_reader_agrees_with_config(tmp_path, monkeypatch):
    """where.py finds the folders and reads "open in" as Config does, without loading the viewer."""
    from lbd.plot.presets import config_dir as presets_config_dir
    from lbd_viewer import where
    from lbd_viewer.catalog import catalog_dir

    monkeypatch.delenv("LBD_CONFIG_DIR", raising=False)
    assert where.config_dir() == presets_config_dir()
    assert where.local_dir() == catalog_dir(presets_config_dir())
    monkeypatch.setenv("LBD_CONFIG_DIR", str(tmp_path / "settings"))
    assert where.config_dir() == presets_config_dir() == tmp_path / "settings"
    cfg = Config()
    assert where.local_dir() == cfg.local_path.parent
    assert where.open_in(opening.WAYS, opening.DEFAULT) == cfg.open_in() == "window"
    cfg.set_open_in("tab")
    assert where.open_in(opening.WAYS, opening.DEFAULT) == cfg.open_in() == "tab"
    cfg.local_path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        where.open_in(opening.WAYS, opening.DEFAULT)
    cfg.local_path.write_text(json.dumps({"open_in": "kiosk"}), encoding="utf-8")
    with pytest.raises(ValueError, match="must be one of"):
        where.open_in(opening.WAYS, opening.DEFAULT)


class _FakeWindow:
    def __init__(self, url, html):
        self.url, self.html, self.loaded = url, html, []
        self.events = type("Events", (), {})()
        for name in ("resized", "moved", "closing", "closed", "loaded"):
            setattr(self.events, name, _Event())
        self.native = types.SimpleNamespace(Handle=types.SimpleNamespace(ToInt64=lambda: 0))   # (Windows: no real window)
        self.events.shown = threading.Event()
        self.events.shown.set()

    def load_url(self, url):
        self.loaded.append(url)

    def restore(self):
        pass

    def show(self):
        pass


class _Event(list):
    def __iadd__(self, f):
        self.append(f)
        return self

    def fire(self, *a):
        for f in self:
            f(*a)


@pytest.fixture
def fake_webview(monkeypatch):
    made = []
    module = type(sys)("webview")
    module.settings = {}

    def create_window(title, url=None, html=None, **kw):
        made.append(_FakeWindow(url, html))
        return made[-1]

    module.create_window = create_window
    monkeypatch.setitem(sys.modules, "webview", module)
    return made


def _host_with_its_starting_window(made):
    """A host whose loop has begun: its hidden window, then the "Starting" one."""
    from lbd_viewer.window_host import WindowHost

    host = WindowHost()
    host.open_starting()
    assert made == []                                # nothing before the loop: the first window made runs it
    host.webview.start = lambda **kw: host._starting_made.wait(5)
    host.run(should_stop=lambda: False)
    hidden, starting = made                          # the hidden window first (it lives as long as LBD)
    assert "Starting" not in hidden.html
    return host, starting


def test_the_first_page_is_shown_in_the_starting_window(fake_webview):
    host, starting = _host_with_its_starting_window(fake_webview)
    assert "Starting LBD Viewer" in starting.html
    assert not host.ready.is_set()                   # the viewer doesn't load its modules yet ...
    starting.events.loaded.fire()
    assert host.ready.is_set()                       # ... only once the window shows its words
    assert host.focus() is False                     # still starting: nothing to bring forward yet
    host.open("http://127.0.0.1:1/?token=t")
    assert starting.loaded == ["http://127.0.0.1:1/?token=t"] and len(fake_webview) == 2
    assert host.focus() is True
    host.open("http://127.0.0.1:1/?token=t&open=a.lbd")   # a second page: a window of its own
    assert len(fake_webview) == 3 and fake_webview[2].url.endswith("open=a.lbd")


def test_a_starting_window_closed_by_the_user_gets_no_page(fake_webview):
    host, starting = _host_with_its_starting_window(fake_webview)
    starting.events.closed.fire()                    # closed before the viewer answered
    assert host.ready.is_set()                       # (the viewer doesn't wait for it)
    host.open("http://127.0.0.1:1/?token=t")         # the viewer's first page: not shown
    assert len(fake_webview) == 2 and starting.loaded == []
    host.open("http://127.0.0.1:1/?token=t")         # asked for later (LBD started again): a window
    assert len(fake_webview) == 3


def test_listing_files_names_style_files_as_lbd_plot_does():
    """scan.py writes the style files' suffix itself, so listing doesn't load the drawing code."""
    from lbd.plot.style import STYLE_SUFFIX
    from lbd_viewer import scan

    assert scan.STYLE_SUFFIX == STYLE_SUFFIX
