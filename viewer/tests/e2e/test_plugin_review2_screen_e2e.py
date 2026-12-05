"""Review 2 of the plugin screen (planning 30e-review2-screen.md) in a real browser, with LBD's
test plugin (tests/plugins/lbd-demo): the reviewer's browser probes (race_probe.py,
browser_probe.py) made into tests.

- #2: a document the screen loads in its place before its own load event never gets LBD's channel;
- #3: a screen can't load another site in its place (LBD's page frames only its own addresses);
- #7: at most two lbd.call wait for their answers at once;
- #14: a screen's message is always shown as the plugin's;
- #4, #13: an automation's card says how its last file ended; a failed refresh turns Turn on off.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pageui import open_settings, toast
from playwright.sync_api import Page, expect

PAGE = "Demo page"


def open_screen(page: Page):
    page.get_by_role("navigation", name="Settings pages").get_by_role("button", name=PAGE).click()
    frame = page.frame_locator("iframe.plugin-screen")
    expect(frame.get_by_text("LBD Demo: its own page.")).to_be_visible()
    return frame


def screen_frame(page: Page):
    (frame,) = [f for f in page.frames if "/plugin-ui/lbd-demo/" in f.url]
    return frame


def plugin_log(viewer) -> str:
    path = viewer.state.plugins.folder / "lbd-demo" / "plugin.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


RACE_PAGE = """
    [[contributions.pages]]
    name = "race_page"
    title = "Race page"
    ui = "ui/race.html"
    kind = "work"
"""
RACE_FILES = {
    # its first script replaces the document before the frame's load event (race_probe.py)
    "race.html": '<!DOCTYPE html><html><head><script src="race.js"></script>'
                 '<script src="/plugin-ui/lbd-screen.js"></script></head><body><p>Race</p></body></html>',
    "race.js": 'location.replace("second.html");',
    "second.html": '<!DOCTYPE html><html><head><script src="/plugin-ui/lbd-screen.js"></script>'
                   '<script src="second.js"></script></head><body><p>Second</p></body></html>',
    "second.js": 'window.got = "waiting"; lbd.selection().then((s) => { window.got = JSON.stringify(s); });',
}


def test_a_document_loaded_before_the_screen_s_load_event_never_gets_lbd(demo_viewer, new_page, tmp_path):
    """race_probe.py: the screen's first script replaced its document before the frame's load
    event; the new document said hello, got the channel and used `lbd`, and the screen stayed open.
    Now only the opening's own document has the proof LBD wrote into it: the new one is refused,
    the screen closed and the plugin's log has a Warning."""
    from plugin_helpers import make_plugin

    folder = make_plugin(tmp_path / "plugins", "lbd-race", "", RACE_PAGE, name="Race")
    for name, text in RACE_FILES.items():
        (folder / "src" / "lbd_race" / "ui").mkdir(exist_ok=True)
        (folder / "src" / "lbd_race" / "ui" / name).write_text(text, encoding="utf-8")
    demo_viewer.state.plugins.use_options(dev_folders=[*demo_viewer.state.plugins.dev_folders, folder])
    page = new_page("Library")
    page.get_by_role("navigation", name="Settings pages").get_by_role("button", name="Race page").click()
    expect(toast(page, "Race 0.1.0 left its screen")).to_have_count(1)
    expect(page.locator("iframe.plugin-screen")).to_have_count(0)
    log = (demo_viewer.state.plugins.folder / "lbd-race" / "plugin.log").read_text(encoding="utf-8")
    assert "WARNING" in log and "left its screen" in log
    assert not [f for f in page.frames if "second.html" in f.url]          # its document is gone with the frame


def test_a_screen_can_t_load_another_site_in_its_place(demo_viewer, new_page):
    """browser_probe.py "nav remote": LBD's page frames only its own addresses (UI_CSP's frame-src):
    a screen sending what it was shown in an address reaches nothing."""
    seen = []

    class Listener(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Listener)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = new_page("Library")
        open_screen(page)
        port = server.server_address[1]
        screen_frame(page).evaluate(f"() => {{ location.href = 'http://127.0.0.1:{port}/sent?d=shown'; }}")
        expect(page.locator("iframe.plugin-screen")).to_have_count(0)        # its frame left its page: closed
        page.wait_for_timeout(500)
        assert seen == []
    finally:
        server.shutdown()
        server.server_close()


def test_at_most_two_calls_wait_for_their_answers_at_once(demo_viewer, new_page):
    """Review 2 #7: a call waits for a busy plugin up to its time limit, holding one of the
    server's threads; a screen asking without waiting could use them all up."""
    page = new_page("Library")
    open_screen(page)
    out = screen_frame(page).evaluate("""async () => {
        const all = await Promise.allSettled([1, 2, 3].map(() => lbd.call("status_items/status")));
        return all.map((r) => r.status === "fulfilled" ? "answered" : r.reason.message);
    }""")
    assert out[:2] == ["answered", "answered"], out
    assert out[2].startswith("refused: wait for the earlier call"), out
    again = screen_frame(page).evaluate("() => lbd.call('commands/say_hello').then((r) => r.value)")
    assert again == "LBD Demo: command ran"                               # answered: one may wait again


def test_a_screen_s_message_is_shown_as_the_plugin_s(demo_viewer, new_page):
    page = new_page("Library")
    frame = open_screen(page)
    frame.get_by_role("button", name="Toast").click()
    expect(toast(page, "LBD Demo (plugin): hello from the demo page")).to_be_visible()


AUTOMATION = {"plugin": "lbd-demo", "name": "note_new_file", "folder": "C:/data/watched", "output": "C:/data/out",
              "parameters": {}}


def automations_card(page: Page):
    return open_settings(page, "Plugins").get_by_role("group", name="LBD Demo").get_by_role(
        "group", name="Demo note of each new file")


def test_an_automation_s_card_says_skipped_and_warnings(demo_viewer, new_page):
    """Review 2 #4: the card said "done" for a file skipped (a rule that no longer fits) and for a
    call that ended with warnings; the reason was only in the plugin's log."""
    page = new_page("Explore")
    last = {"value": {"file": "C:/data/watched/a.lbd", "state": "skipped",
                      "text": "not acted on: C:/data/watched isn't one of your folders now"}}
    page.route("**/api/plugin-automations", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"automations": [{**AUTOMATION, "last": last["value"]}]})))
    card = automations_card(page)
    expect(card).to_contain_text("Last: a.lbd skipped: C:/data/watched isn't one of your folders now.")
    page.keyboard.press("Escape")
    last["value"] = {"file": "C:/data/watched/b.lbd", "state": "done", "text": "with warnings: it wrote nothing"}
    card = automations_card(page)
    expect(card).to_contain_text("Last: b.lbd done with warnings: it wrote nothing.")


def test_a_failed_refresh_of_the_automations_turns_turn_on_off(demo_viewer, new_page):
    """Review 2 #13: after one good listing, a failed refresh kept the old list with Turn on
    enabled. Now it says so and Turn on waits for a good listing."""
    page = new_page("Explore")
    failing = {"now": False}

    def answer(route):
        if failing["now"]:
            route.fulfill(status=500, content_type="application/json", body='{"detail": "the settings can\'t be read now"}')
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"automations": []}))

    page.route("**/api/plugin-automations", answer)
    demo = open_settings(page, "Plugins").get_by_role("group", name="LBD Demo")
    turn_on = demo.get_by_role("group", name="Demo note of each new file").get_by_role("button", name="Turn on for a folder…")
    expect(turn_on).to_be_enabled()
    failing["now"] = True
    demo_viewer.state.plugins._changed()                    # the plugins changed: the card reads the list again
    expect(demo.get_by_role("alert")).to_contain_text("Couldn't read the automations: the settings can't be read now")
    expect(turn_on).to_be_disabled()
    failing["now"] = False
    demo_viewer.state.plugins._changed()
    expect(turn_on).to_be_enabled()
    expect(demo.get_by_role("alert")).to_have_count(0)
