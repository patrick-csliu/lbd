"""Plan 35 §8: a plugin's "open window" answer. A command, file action or action returning
`lbd.plugins.OpenWindow` (alone or in a list) answers with `windows` beside its result, its value
without them; a display part returning one, or one naming a page that isn't a window page of the
plugin, is refused as the plugin's failure, said with its name and written in its log."""

import pytest
from fastapi.testclient import TestClient

from lbd_viewer.server import AppState, create_app

from plugin_helpers import TEST_PLUGINS, make_plugin

CODE = """
from lbd.plugins import OpenWindow

def one(ctx=None):
    return OpenWindow("values", key="S21", title="S21")

def several(ctx=None):
    return ["done", OpenWindow("values", key="S11"), OpenWindow("values")]

def not_a_window(ctx=None):
    return OpenWindow("work")

def unknown(ctx=None):
    return OpenWindow("nowhere")

def from_a_view(ctx=None):
    return OpenWindow("values")
"""

CONTRIBUTIONS = """
[[contributions.pages]]
name = "values"
title = "Values"
ui = "ui/index.html"
opens = "window"
copies = 3

[[contributions.pages]]
name = "work"
title = "Work"
ui = "ui/index.html"
""" + "".join(f'\n[[contributions.commands]]\nname = "{n}"\ntitle = "{n}"\nfunction = "PACKAGE.calls:{n}"\n'
              for n in ("one", "several", "not_a_window", "unknown")) + """
[[contributions.views]]
name = "from_a_view"
title = "From a view"
function = "PACKAGE.calls:from_a_view"
"""


@pytest.fixture()
def viewer(cfg, tmp_path):
    folder = make_plugin(tmp_path / "plugins", "lbd-wintest", CODE, CONTRIBUTIONS, name="Win test")
    (folder / "src" / "lbd_wintest" / "ui").mkdir()
    (folder / "src" / "lbd_wintest" / "ui" / "index.html").write_text("<!DOCTYPE html><p>x</p>", encoding="utf-8")
    state = AppState(cfg, token="t")
    state.plugins.use_options(dev_folders=[folder, TEST_PLUGINS / "lbd-demo"])
    client = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    client.headers["X-LBD-Token"] = "t"
    yield client, state
    state.close()


def call(client, kind, name, plugin="lbd-wintest"):
    return client.post(f"/api/plugins/{plugin}/call", json={"kind": kind, "name": name, "args": {}})


def test_a_command_opens_a_window(viewer):
    client, _ = viewer
    r = call(client, "commands", "one")
    assert r.status_code == 200, r.text
    assert r.json()["windows"] == [{"page": "values", "key": "S21", "title": "S21"}]
    assert r.json()["result"]["value"] is None


def test_windows_in_a_list_with_other_values(viewer):
    client, _ = viewer
    r = call(client, "commands", "several").json()
    assert r["windows"] == [{"page": "values", "key": "S11", "title": ""}, {"page": "values", "key": None, "title": ""}]
    assert r["result"]["value"] == ["done"]


def test_a_plain_answer_has_no_windows(viewer):
    client, _ = viewer
    r = call(client, "commands", "say_hello", plugin="lbd-demo").json()
    assert "windows" not in r and r["result"]["value"] == "LBD Demo: command ran"


def test_the_demo_command_opens_its_window(viewer):
    client, _ = viewer
    r = call(client, "commands", "open_window", plugin="lbd-demo").json()
    assert r["windows"] == [{"page": "demo_window", "key": "A", "title": "A"}]


@pytest.mark.parametrize("name, words", [
    ("not_a_window", "asked to open the window 'work', which isn't one of its window pages (opens = \"window\": values)"),
    ("unknown", "asked to open the window 'nowhere', which isn't one of its window pages"),
])
def test_a_page_that_isnt_a_window_page_is_refused(viewer, name, words):
    client, state = viewer
    r = call(client, "commands", name)
    assert r.status_code == 400, r.text
    assert words in r.json()["detail"] and "Win test 0.1.0" in r.json()["detail"]
    assert r.json()["cause"] == "a plugin"
    log = (state.plugins.folder / "lbd-wintest" / "plugin.log").read_text(encoding="utf-8")
    assert words in log


def test_only_what_the_user_starts_opens_windows(viewer):
    client, _ = viewer
    r = call(client, "views", "from_a_view")
    assert r.status_code == 400, r.text
    assert "asked to open a window; only commands, file actions and actions can" in r.json()["detail"]
