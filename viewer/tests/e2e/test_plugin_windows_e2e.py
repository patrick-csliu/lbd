"""A plugin's floating windows in a real browser (plan 35 §8): moved and resized by the user (by
mouse and keys), minimised and maximised, a fixed size when the manifest says so, the place kept (for
every browser page) and the windows opened again after a reload (each page's own), copies by key with the `copies` limit (lbd-demo's window
has `copies = 2`), opened by ☰ → Tools, by a command (`OpenWindow`) and by the screen
(`lbd.openWindow`), `lbd.context()` and `lbd.setTitle()`, and a window for a file closing with it."""

import json

from pageui import app_menu, open_file, tab, toast
from playwright.sync_api import Page, expect

WINDOW = "Demo window"


def open_from_tools(page: Page, entry: str = WINDOW):
    app_menu(page, "Tools", "LBD Demo").get_by_role("menuitem", name=entry).click()


def windows(page: Page):
    return page.locator(".plugin-window")


def box(locator) -> dict:
    return locator.bounding_box()


def test_the_window_is_moved_and_resized_and_kept_after_a_reload(demo_viewer, new_page):
    page = new_page("Library")
    open_from_tools(page)
    window = page.get_by_role("dialog", name=WINDOW)
    expect(window).to_be_visible()
    start = box(window)
    assert (round(start["width"]), round(start["height"])) == (460, 380)            # the manifest's size
    # moved by its title bar
    title = window.locator(".floating-title")
    t = box(title)
    page.mouse.move(t["x"] + 60, t["y"] + 10)
    page.mouse.down()
    page.mouse.move(t["x"] - 140, t["y"] + 110, steps=5)
    page.mouse.up()
    moved = box(window)
    assert abs(moved["x"] - (start["x"] - 200)) <= 2 and abs(moved["y"] - (start["y"] + 100)) <= 2
    # resized by its corner, never below the smallest size (240 × 160)
    corner = window.locator(".floating-se")
    c = box(corner)
    page.mouse.move(c["x"] + 4, c["y"] + 4)
    page.mouse.down()
    page.mouse.move(c["x"] - 600, c["y"] - 600, steps=5)
    page.mouse.up()
    small = box(window)
    assert (round(small["width"]), round(small["height"])) == (240, 160)
    # after a reload the window is open again, where it was
    page.reload()
    window = page.get_by_role("dialog", name=WINDOW)
    expect(window).to_be_visible()
    again = box(window)
    assert (round(again["x"]), round(again["y"]), round(again["width"]), round(again["height"])) == \
        (round(small["x"]), round(small["y"]), 240, 160)
    # closed and opened again: at its kept place
    window.get_by_role("button", name=f"Close {WINDOW}").click()
    expect(windows(page)).to_have_count(0)
    page.reload()
    expect(page.get_by_role("button", name="App menu")).to_be_visible()
    expect(windows(page)).to_have_count(0)                                           # closed stays closed
    open_from_tools(page)
    expect(page.get_by_role("dialog", name=WINDOW)).to_be_visible()
    kept = box(page.get_by_role("dialog", name=WINDOW))
    assert (round(kept["x"]), round(kept["width"])) == (round(small["x"]), 240)
    # another browser page: the open windows are each page's own, the places kept are the browser's
    other = new_page("Library")
    expect(other.get_by_role("button", name="App menu")).to_be_visible()
    expect(windows(other)).to_have_count(0)
    open_from_tools(other)
    there = box(other.get_by_role("dialog", name=WINDOW))
    assert (round(there["x"]), round(there["y"]), round(there["width"]), round(there["height"])) == \
        (round(small["x"]), round(small["y"]), 240, 160)


def test_the_keyboard_moves_and_resizes_and_esc_doesnt_close(demo_viewer, new_page):
    page = new_page("Library")
    open_from_tools(page)
    window = page.get_by_role("dialog", name=WINDOW)
    title = window.locator(".floating-title")
    expect(title).to_be_focused()                                                  # opened by the user: its title bar
    start = box(window)
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowDown")
    after = box(window)
    assert (after["x"], after["y"]) == (start["x"] - 20, start["y"] + 20)
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowUp")
    sized = box(window)
    assert (sized["width"], sized["height"]) == (start["width"] + 20, start["height"] - 20)
    page.keyboard.press("Escape")                                                  # Esc belongs to the page
    expect(window).to_be_visible()


def test_minimise_maximise_and_restore(demo_viewer, new_page):
    page = new_page("Library")
    open_from_tools(page)
    window = page.get_by_role("dialog", name=WINDOW)
    frame = window.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Say hello").click()
    expect(frame.locator("#answer")).to_have_text("LBD Demo: command ran")
    normal = box(window)
    window.get_by_role("button", name=f"Minimise {WINDOW}").click()
    expect(window.locator("iframe.plugin-screen")).to_be_hidden()
    assert box(window)["height"] < 60                                               # its title bar only
    window.get_by_role("button", name=f"Restore {WINDOW}").click()
    expect(window.locator("iframe.plugin-screen")).to_be_visible()
    expect(frame.locator("#answer")).to_have_text("LBD Demo: command ran")         # the same screen, not opened anew
    window.get_by_role("button", name=f"Maximise {WINDOW}").click()
    big = box(window)
    view = page.viewport_size
    assert big["width"] >= view["width"] - 20 and big["height"] >= view["height"] - 20
    window.get_by_role("button", name=f"Restore {WINDOW}").click()
    assert box(window) == normal


def test_a_fixed_size_window_is_moved_only(demo_viewer, new_page):
    """`resizable = false` and `size` (the manifest, here changed in the list the page reads)."""
    page = new_page("Library")

    def fixed(route):
        r = route.fetch()
        data = r.json()
        for p in data["plugins"]:
            for w in (p.get("manifest") or {}).get("contributions", {}).get("pages", []):
                if w["name"] == "demo_window":
                    w.update(resizable=False, size=[300, 200])
        route.fulfill(response=r, body=json.dumps(data))

    page.route("**/api/plugins", fixed)
    page.reload()
    open_from_tools(page)
    window = page.get_by_role("dialog", name=WINDOW)
    expect(window).to_be_visible()
    b = box(window)
    assert (round(b["width"]), round(b["height"])) == (300, 200)
    expect(window.locator(".floating-se")).to_have_count(0)                          # no edges to drag
    expect(window.get_by_role("button", name=f"Maximise {WINDOW}")).to_have_count(0)
    page.keyboard.press("Shift+ArrowRight")
    assert round(box(window)["width"]) == 300
    page.keyboard.press("ArrowLeft")                                                # still moved
    assert box(window)["x"] == b["x"] - 20


def test_copies_by_key_and_the_copies_limit(demo_viewer, new_page):
    page = new_page("Library")
    # a command returning OpenWindow("demo_window", key="A", title="A"); again: the same copy
    open_from_tools(page, "Show A in a window")
    a = page.get_by_role("dialog", name=f"{WINDOW} · A")
    expect(a).to_be_visible()
    expect(toast(page, "is done")).to_have_count(0)                                 # the window says it
    open_from_tools(page, "Show A in a window")
    expect(windows(page)).to_have_count(1)
    # the screen opens another, for B; again: the same copy
    frame = a.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Context").click()
    expect(frame.locator("#answer")).to_have_text("page: demo_window; for: A; title: A")
    frame.get_by_role("button", name="Open for B").click()
    expect(frame.locator("#answer")).to_have_text("window: new")
    b = page.get_by_role("dialog", name=f"{WINDOW} · B")
    expect(b).to_be_visible()
    z = lambda w: int(w.evaluate("e => e.style.zIndex"))                             # noqa: E731
    assert z(b) > z(a)
    # B opened over A, a little down and left; a click on A's title bar brings A to the front
    a.locator(".floating-title").click(position={"x": 200, "y": 8})
    assert z(a) > z(b)
    frame.get_by_role("button", name="Open for B").click()
    expect(frame.locator("#answer")).to_have_text("window: front")
    assert z(b) > z(a)
    expect(windows(page)).to_have_count(2)
    # copies = 2: a third is refused, the oldest (A) comes to the front, and it is said
    open_from_tools(page)
    expect(toast(page, "at most 2 “Demo window” windows can be open at once")).to_be_visible()
    expect(windows(page)).to_have_count(2)
    assert z(a) > z(b)
    # the screen's own words in its title bar
    frame.get_by_role("button", name="Rename").click()
    expect(page.get_by_role("dialog", name=f"{WINDOW} · renamed")).to_be_visible()
    # after a reload both copies are open again, with their keys and titles
    page.reload()
    expect(windows(page)).to_have_count(2)
    renamed = page.get_by_role("dialog", name=f"{WINDOW} · renamed")
    expect(renamed).to_be_visible()
    renamed.locator(".floating-title").click(position={"x": 200, "y": 8})
    f = renamed.frame_locator("iframe.plugin-screen")
    f.get_by_role("button", name="Context").click()
    expect(f.locator("#answer")).to_have_text("page: demo_window; for: A; title: renamed")


def test_a_page_has_no_window_title(demo_viewer, new_page):
    page = new_page("Library")
    page.get_by_role("navigation", name="Plugin pages").get_by_role("button", name="Demo page").click()
    frame = page.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Rename").click()
    expect(frame.locator("#answer")).to_contain_text("failed: refused: only a window has a title of its own")
    frame.get_by_role("button", name="Context").click()
    expect(frame.locator("#answer")).to_have_text("page: demo_page; for: nothing; title: none")


def test_a_window_for_a_file_closes_with_it(demo_viewer, new_page):
    page = new_page("Figure")
    open_file(page, "curve.lbd")
    open_from_tools(page)                                                           # for the open file
    window = page.get_by_role("dialog", name=WINDOW)
    frame = window.frame_locator("iframe.plugin-screen")
    frame.get_by_role("button", name="Context").click()
    expect(frame.locator("#answer")).to_contain_text("curve.lbd")
    open_from_tools(page)                                                           # the same file: the same copy
    expect(windows(page)).to_have_count(1)
    tab(page, "curve.lbd").get_by_role("button", name="Close curve.lbd").click()
    expect(windows(page)).to_have_count(0)


def test_a_press_anywhere_in_a_window_brings_it_to_the_front(demo_viewer, new_page):
    """Plan 36: only the title bar did; the plugin's own page kept the press. The press still does its work."""
    page = new_page("Library")
    open_from_tools(page)
    open_from_tools(page)
    expect(windows(page)).to_have_count(2)
    for i in (0, 1):                                       # their pages tell LBD of a press: loaded first
        expect(windows(page).nth(i).frame_locator("iframe").get_by_role("button", name="Context")).to_be_visible()
    def z(i):
        return int(windows(page).nth(i).evaluate("e => getComputedStyle(e).zIndex"))
    for i in (0, 1, 0, 1):                                 # from one window's page straight to the other's
        screen = windows(page).nth(i).frame_locator("iframe")
        b = box(windows(page).nth(i).locator("iframe"))
        other = box(windows(page).nth(1 - i))
        # a place of this window's page that the other window doesn't cover (a corner of it)
        corners = [(b["x"] + dx, b["y"] + dy) for dx in (6, b["width"] - 6) for dy in (b["height"] - 10, 10)]
        x, y = next(((cx, cy) for cx, cy in corners
                     if not (other["x"] <= cx <= other["x"] + other["width"] and other["y"] <= cy <= other["y"] + other["height"])),
                    (None, None))
        assert x is not None, (b, other)                   # the other covers it all: the windows didn't cascade
        page.mouse.click(x, y)
        page.wait_for_function("([i]) => { const w = [...document.querySelectorAll('.plugin-window')].map(e => +getComputedStyle(e).zIndex);"
                               " return w[i] > w[1 - i] }", arg=[i])
        assert z(i) > z(1 - i)
    screen.get_by_role("button", name="Context").click()
    expect(screen.locator("#answer")).to_contain_text("page: demo_window")
