"""Plan 30e step 18 (lane 3e): a plugin's own screen in a real browser, with LBD's test plugin
(tests/plugins/lbd-demo, `demo_viewer`). Its "Demo page" shows its screen (ui/index.html) in an
<iframe sandbox="allow-scripts"> from /plugin-ui/lbd-demo/; the screen calls one of its plugin's
contributions through `lbd.call` and shows the answer. It runs in a unique origin: what any
plugin's script could try is run inside the frame here (Playwright's `frame.evaluate`), and it
can't read LBD's token, its storage or cookies, or LBD's page, and a fetch to /api/... is refused.
Its "Demo window" is the same screen in a floating window (☰ → Tools)."""

from playwright.sync_api import Page, expect

from conftest import TOKEN

PAGE = "Demo page"


def open_screen(page: Page):
    page.get_by_role("navigation", name="Settings pages").get_by_role("button", name=PAGE).click()
    frame = page.frame_locator("iframe.plugin-screen")
    expect(frame.get_by_text("LBD Demo: its own page.")).to_be_visible()
    return frame


def screen_frame(page: Page):
    (frame,) = [f for f in page.frames if "/plugin-ui/lbd-demo/" in f.url]
    return frame


def test_the_screen_calls_its_plugin_and_shows_the_answer(demo_viewer, new_page):
    page = new_page("Library")
    frame = open_screen(page)
    iframe = page.locator("iframe.plugin-screen")
    expect(iframe).to_have_attribute("sandbox", "allow-scripts")
    frame.get_by_role("button", name="Say hello").click()
    expect(frame.locator("#answer")).to_have_text("LBD Demo: command ran")
    frame.get_by_role("button", name="Selection").click()
    expect(frame.locator("#answer")).to_have_text("file: none; selected: 0")
    frame.get_by_role("button", name="Toast").click()
    expect(page.get_by_text("LBD Demo (plugin): hello from the demo page")).to_be_visible()
    # the theme: LBD's colours, and a change reaches the screen
    expect(frame.locator("body")).to_have_attribute("data-scheme", "light")
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    expect(frame.locator("body")).to_have_attribute("data-scheme", "dark")


def test_a_proposal_from_the_screen_is_asked_in_lbds_dialog(demo_viewer, new_page):
    """The screen calls a contribution that proposes metadata: LBD asks in its own dialog, as from
    a menu, and writes only what is ticked; nothing is written before."""
    import h5py
    from pageui import toast
    from test_library_e2e import every_file, lib_row, shows

    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    path = next(demo_viewer.data.rglob("c.lbd"))
    lib_row(page, "c.lbd").click()                                    # the Library's selection
    frame = open_screen(page)
    before = path.read_bytes()
    frame.get_by_role("button", name="Propose metadata").click()
    dialog = page.get_by_role("dialog", name="LBD Demo: change the metadata of c.lbd?")
    expect(dialog).to_contain_text("the number of values, counted by LBD Demo", timeout=40_000)
    # asked by the screen, not by a menu action: the dialog says so (review 30h #10)
    expect(dialog).to_contain_text("Asked by LBD Demo's own screen, not by an action you chose in LBD's menus.")
    expect(frame.locator("#answer")).to_have_text("LBD asks before writing")
    assert path.read_bytes() == before                                # nothing written before the answer
    dialog.get_by_role("checkbox", name="Write demo/checked").uncheck()
    dialog.get_by_role("button", name="Write ticked").click()
    expect(toast(page, "LBD Demo: 1 metadata change written into c.lbd.")).to_be_visible()
    with h5py.File(path, "r") as f:
        assert "value_count" in f["meta"].attrs and "demo" not in f["meta"]


def test_the_screen_can_t_reach_the_token_storage_cookies_or_lbd_s_page(demo_viewer, new_page):
    page = new_page("Library")
    open_screen(page)
    assert page.evaluate("sessionStorage.getItem('lbd-token')") == TOKEN       # LBD's page has it
    frame = screen_frame(page)
    seen = frame.evaluate("""() => {
        const tryIt = (f) => { try { return String(f()); } catch (e) { return "refused: " + e.name; } };
        return {
            origin: window.origin,
            cookie: tryIt(() => document.cookie),
            session: tryIt(() => sessionStorage.getItem("lbd-token")),
            local: tryIt(() => localStorage.length),
            parentDoc: tryIt(() => window.parent.document.title),
            parentStorage: tryIt(() => window.parent.sessionStorage.getItem("lbd-token")),
            parentUrl: tryIt(() => window.parent.location.href),
            topDoc: tryIt(() => window.top.document.body.innerHTML.length),
            referrer: document.referrer,
            html: document.documentElement.outerHTML,
        };
    }""")
    assert seen["origin"] == "null"                                            # a unique origin
    for key in ("cookie", "session", "local", "parentDoc", "parentStorage", "parentUrl", "topDoc"):
        assert seen[key].startswith("refused: "), (key, seen[key])
    assert TOKEN not in seen["referrer"] and TOKEN not in seen["html"]


def test_a_fetch_to_the_api_from_the_screen_is_refused(demo_viewer, new_page):
    page = new_page("Library")
    open_screen(page)
    frame = screen_frame(page)
    answers = frame.evaluate("""async () => {
        const out = [];
        for (const [url, init] of [["/api/plugins", {}], ["/api/plugins", {headers: {"X-LBD-Token": "guess"}}],
                                   [location.origin + "/api/roots", {}], ["/api/stop", {method: "POST"}]]) {
            try { const r = await fetch(url, init); out.push("answered " + r.status); }
            catch (e) { out.push("refused: " + e.name); }
        }
        return out;
    }""")
    assert all(a.startswith("refused: ") for a in answers), answers                # the CSP: connect-src 'none'
    # an inline script written into the screen doesn't run either (scripts only from its files)
    ran = frame.evaluate("""() => new Promise((resolve) => {
        window.__ran = false;
        const s = document.createElement("script");
        s.textContent = "window.__ran = true";
        document.head.appendChild(s);
        setTimeout(() => resolve(window.__ran), 200);
    })""")
    assert ran is False


def test_messages_from_elsewhere_are_not_answered(demo_viewer, new_page):
    """Only the screen's own frame is answered: a message from LBD's page itself (or any other
    window) asking for a call is ignored."""
    page = new_page("Library")
    open_screen(page)
    answered = page.evaluate("""() => new Promise((resolve) => {
        let got = false;
        window.addEventListener("message", (e) => { if (e.data && e.data.lbd === 1 && "result" in e.data) got = true; });
        window.postMessage({lbd: 1, id: 1, method: "selection", params: {}}, "*");
        setTimeout(() => resolve(got), 300);
    })""")
    assert answered is False


def test_the_demo_window_floats(demo_viewer, new_page):
    page = new_page("Library")
    page.get_by_role("button", name="App menu").click()
    app_menu = page.get_by_role("menu", name="App menu")
    app_menu.get_by_role("menuitem", name="LBD Demo").first.click()
    app_menu.get_by_role("menuitem", name="Demo window").click()
    window = page.get_by_role("dialog", name="Demo window")
    expect(window).to_be_visible()
    frame = window.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Say hello").click()
    expect(frame.locator("#answer")).to_have_text("LBD Demo: command ran")
    window.get_by_role("button", name="Close Demo window").click()
    expect(window).to_have_count(0)


# ---- review 30e (screen-jobs) #2: a screen that leaves its own document is closed

def _plugin_log(viewer) -> str:
    path = viewer.state.plugins.folder / "lbd-demo" / "plugin.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_a_screen_that_loads_another_page_in_its_place_is_closed_and_said_once(demo_viewer, new_page):
    """A screen's script can always navigate its own frame (and so send what it saw in the address).
    LBD notices the frame's second load: the frame is removed, the user is told once (with Show in
    Output), and the plugin's log has a Warning. The page that loaded never gets LBD's channel."""
    from pageui import toast

    page = new_page("Library")
    open_screen(page)
    screen_frame(page).evaluate("() => { location.href = 'about:blank'; }")
    note = toast(page, "LBD Demo 0.1.0 left its screen")
    expect(note).to_have_count(1)
    expect(note).to_contain_text("LBD closed the screen")
    expect(note.get_by_role("button", name="Show in Output")).to_be_visible()
    expect(page.locator("iframe.plugin-screen")).to_have_count(0)
    expect(page.get_by_text("LBD Demo left its own screen")).to_be_visible()
    assert "WARNING" in _plugin_log(demo_viewer) and "left its screen" in _plugin_log(demo_viewer)
    # Open again: a new frame with a channel of its own, working as before
    page.get_by_role("button", name="Open again").click()
    frame = page.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Say hello").click()
    expect(frame.locator("#answer")).to_have_text("LBD Demo: command ran")


def test_requests_outside_the_screen_s_channel_are_not_answered(demo_viewer, new_page):
    """LBD answers only through the port it handed the screen's document: a request posted to LBD's
    window, even from the screen's own frame, gets no answer; a second "hello" (another document)
    closes the screen."""
    page = new_page("Library")
    open_screen(page)
    frame = screen_frame(page)
    answered = frame.evaluate("""() => new Promise((resolve) => {
        let got = false;
        window.addEventListener("message", (e) => { if (e.data && e.data.lbd === 1 && "result" in e.data) got = true; });
        window.parent.postMessage({lbd: 1, id: 99, method: "selection", params: {}}, "*");
        setTimeout(() => resolve(got), 300);
    })""")
    assert answered is False
    expect(page.locator("iframe.plugin-screen")).to_have_count(1)            # not a reason to close it
    frame.evaluate("""() => window.parent.postMessage({lbd: 1, method: "hello"}, "*")""")
    expect(page.locator("iframe.plugin-screen")).to_have_count(0)


def test_a_screen_asking_too_often_is_refused_and_told_once(demo_viewer, new_page):
    from pageui import toast

    page = new_page("Library")
    open_screen(page)
    refused = screen_frame(page).evaluate("""async () => {
        const out = await Promise.allSettled(Array.from({length: 12}, (_, i) => lbd.toast("note " + i)));
        return out.filter((r) => r.status === "rejected").length;
    }""")
    assert refused >= 12 - 2 * 5                     # at most RATE a second (the burst may span two seconds)
    expect(toast(page, "screen asks too often")).to_have_count(1)
