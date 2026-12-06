"""Plan 30 §3b, §3d.3: the status bar's ≣ Output counts new warnings and errors (red for a new
error) and opens the Output panel (☰ → Output too); the panel's views, level and text filters show
the right lines; Clear hides them until Show them again; it follows new lines; it lies over the
Inspector at the bottom and closes.

Plan 35 §6, §7: no cause menu; the count is warnings and errors only, seen only once shown; only
opening the closed panel changes the choices, and only to show new warnings or errors (scrolled to
the first, marked a moment); with nothing new it opens as left; while open, "↓ N new"."""

import re

from lbd.io import LBD_BUG, YOUR_ACTION, YOUR_FILE
from lbd_viewer import log
from pageui import app_menu, open_file, settles
from playwright.sync_api import expect


def at_the_end(page, body):
    """The list is scrolled to its end (once the page has laid out the new lines)."""
    settles(page, lambda: _assert(body.evaluate("e => e.scrollHeight - e.scrollTop - e.clientHeight") < 10))


def _assert(ok, what=None):
    assert ok, what


def frames(page, n: int = 2):
    """Wait until the page has drawn `n` more frames (what a change brings is laid out by then)."""
    page.evaluate("n => new Promise(r => { const f = k => k ? requestAnimationFrame(() => f(k - 1)) : r(); f(n); })", n)


def reaches_the_page(page, text, write, timeout_ms: int = 30_000):
    """Do `write` (it writes a log line with `text`) and wait until the page's long poll of the log
    has brought that line, and a frame was drawn after it: a line the page doesn't show (or the
    Output panel closed) has arrived even though nothing on the page tells."""
    answers = []
    listen = lambda r: answers.append(r) if "/api/output?" in r.url and r.request.method == "GET" else None  # noqa: E731
    page.on("response", listen)
    try:
        write()
        checked, waited = 0, 0
        while waited < timeout_ms:
            for r in answers[checked:]:
                if any(text in line.get("text", "") for line in r.json().get("lines", [])):
                    frames(page)
                    return
            checked = len(answers)
            page.wait_for_timeout(50)
            waited += 50
        raise AssertionError(f"the page's log poll never brought {text!r}")
    finally:
        page.remove_listener("response", listen)


def output(page):
    return page.get_by_role("region", name="Output")


def lines(page):
    return output(page).locator(".output-line")


def button(page):
    return page.locator(".status-bar .output-button")


def test_the_count_rises_resets_on_looking_and_is_red_for_an_error(viewer, new_page):
    page = new_page()
    expect(button(page)).to_have_text(re.compile(r"^\s*≣\s*Output\s*$"))          # what was there: not new
    log.write("Info", "an info line isn't counted", cause=YOUR_FILE)                # plan 35 §7.2
    log.write("Warning", "a warning for the count", cause=YOUR_FILE)
    expect(button(page)).to_contain_text("⚠ 1", timeout=30_000)                  # the long poll brings it
    expect(button(page)).not_to_contain_text("2")
    expect(button(page)).not_to_have_class(re.compile("has-errors"))
    log.write("Error", "an error for the count", cause=LBD_BUG)
    expect(button(page)).to_contain_text("⊗ 1", timeout=30_000)
    expect(button(page)).to_have_class(re.compile("has-errors"))
    button(page).click()                                                         # looked at
    expect(output(page)).to_be_visible()
    expect(button(page)).not_to_contain_text("⚠")
    expect(button(page)).not_to_have_class(re.compile("has-errors"))
    output(page).get_by_role("button", name="Close the Output panel").click()
    expect(output(page)).to_have_count(0)
    button(page).click()
    expect(output(page)).to_be_visible()
    button(page).click()                                                         # open: a click closes it
    expect(output(page)).to_have_count(0)


def test_help_output_in_the_menu_opens_it(viewer, new_page):
    page = new_page()
    app_menu(page).get_by_role("menuitem", name=re.compile("^Output")).click()
    expect(output(page)).to_be_visible()


def test_views_levels_and_text_filter_the_lines(viewer, new_page):
    log.write("Warning", "fv one about a file", cause=YOUR_FILE)
    log.write("Info", "fv two about an action", cause=YOUR_ACTION)
    log.write("Error", "fv three a bug", cause=LBD_BUG)
    page = new_page()
    button(page).click()
    view = output(page).get_by_label("View")
    texts = lambda: [t for t in lines(page).locator(".output-text").all_inner_texts() if t.startswith("fv ")]  # noqa: E731
    expect(view).to_have_value("files")                                            # Your files and actions first
    expect(lines(page).filter(has_text="fv one")).to_have_count(1)
    assert texts() == ["fv one about a file", "fv two about an action"]
    view.select_option(label="LBD")
    expect(lines(page).filter(has_text="fv three")).to_have_count(1)
    assert texts() == ["fv three a bug"]
    view.select_option(label="All")
    expect(lines(page).filter(has_text="fv ")).to_have_count(3)
    # the text filter: words, and !words to leave out
    box = output(page).get_by_role("searchbox", name="Find in the lines")
    box.fill("fv, !bug")
    expect(lines(page)).to_have_count(2)
    box.fill("")
    # one menu, the views: no cause menu (plan 35 §6); each line still says its cause
    expect(output(page).get_by_label("Cause")).to_have_count(0)
    expect(lines(page).filter(has_text="fv one").locator(".output-channel")).to_have_text("[your file]")
    # levels: Info hidden
    output(page).get_by_role("button", name=re.compile("^Levels")).click()
    output(page).get_by_role("checkbox", name="Info").uncheck()
    expect(output(page).get_by_role("button", name=re.compile(r"^Levels \(3 hidden\)"))).to_be_visible()
    expect(lines(page).filter(has_text="fv two")).to_have_count(0)
    expect(lines(page).filter(has_text="fv one")).to_have_count(1)
    # the Levels box closes as other pop-ups do (plan 30h, finding 9): Escape, a click elsewhere
    levels = output(page).locator(".output-level-menu")
    expect(levels).to_be_visible()
    page.keyboard.press("Escape")
    expect(levels).to_have_count(0)
    expect(output(page)).to_be_visible()                                # the Escape closed only the box
    output(page).get_by_role("button", name=re.compile("^Levels")).click()
    expect(levels).to_be_visible()
    box.click()
    expect(levels).to_have_count(0)


def test_clear_and_show_them_again_and_follow(viewer, new_page):
    log.write("Warning", "before the clear", cause=YOUR_FILE)
    page = new_page()
    button(page).click()
    expect(lines(page).filter(has_text="before the clear")).to_have_count(1)
    output(page).get_by_role("button", name="Clear").click()
    expect(lines(page)).to_have_count(0)
    expect(output(page)).to_contain_text("the log keeps them")
    log.write("Warning", "after the clear", cause=YOUR_FILE)
    expect(lines(page).filter(has_text="after the clear")).to_have_count(1, timeout=30_000)   # new lines arrive
    expect(lines(page).filter(has_text="before the clear")).to_have_count(0)
    output(page).get_by_role("button", name="Show them again").click()
    expect(lines(page).filter(has_text="before the clear")).to_have_count(1)
    # follow: at the end as lines come
    for i in range(60):
        log.write("Warning", f"many {i}", cause=YOUR_FILE)
    expect(lines(page).filter(has_text="many 59")).to_have_count(1, timeout=30_000)
    at_the_end(page, output(page).locator(".output-body"))


def test_it_covers_the_inspector_at_the_bottom_and_closes(viewer, new_page):
    page = new_page()
    open_file(page, "curve.lbd")
    page.set_viewport_size({"width": 820, "height": 700})                         # narrow: the Inspector at the bottom
    panel = page.locator("main:not([hidden]) .tab-body:not([hidden]) .side-panel").first
    expect(panel).to_be_visible()
    button(page).click()
    out = output(page)
    p, o = panel.bounding_box(), out.bounding_box()
    assert o["y"] < p["y"] + p["height"] and o["y"] + o["height"] > p["y"]       # over it
    hit = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y)?.closest('.output-panel')",
                        [p["x"] + p["width"] / 2, p["y"] + p["height"] - 4])
    assert hit                                                                    # on top of it
    out.get_by_role("button", name="Close the Output panel").click()
    expect(out).to_have_count(0)


def ready(page):
    """The page has read the log (lines written from now on are new): a warning comes, is looked at."""
    log.write("Warning", "the page reads the log", cause=YOUR_FILE)
    expect(button(page)).to_contain_text("⚠", timeout=30_000)
    button(page).click()
    expect(button(page)).not_to_contain_text("⚠")
    button(page).click()
    expect(output(page)).to_have_count(0)


def levels_button(page):
    return output(page).get_by_role("button", name=re.compile("^Levels"))


def test_a_warning_hidden_by_the_view_stays_counted_and_the_next_opening_shows_it(viewer, new_page):
    page = new_page()
    ready(page)
    button(page).click()
    out = output(page)
    out.get_by_label("View").select_option(label="LBD")
    box = out.get_by_role("searchbox", name="Find in the lines")
    box.fill("nothing such")
    levels_button(page).click()
    out.get_by_role("checkbox", name="Warning").uncheck()
    page.keyboard.press("Escape")
    log.write("Warning", "hidden by the view", cause=YOUR_FILE)
    expect(button(page)).to_contain_text("⚠ 1", timeout=30_000)                 # not shown: still new
    log.write("Info", "nothing such: a line the view shows", cause=LBD_BUG)      # after it: shown, and drawn
    expect(lines(page).filter(has_text="a line the view shows")).to_have_count(1, timeout=30_000)
    frames(page)
    expect(button(page)).to_contain_text("⚠ 1")                                 # the hidden one still counted
    expect(out.get_by_label("View")).to_have_value("lbd")                     # open: nothing changes
    expect(box).to_have_value("nothing such")
    button(page).click()                                                        # closes
    expect(out).to_have_count(0)
    button(page).click()                                                        # opening: shows it
    expect(out.get_by_label("View")).to_have_value("files")
    expect(box).to_have_value("")
    expect(levels_button(page)).to_have_text(re.compile(r"^Levels \(2 hidden\)"))  # Warning on again
    line = lines(page).filter(has_text="hidden by the view")
    expect(line).to_have_count(1)
    expect(line).to_have_class(re.compile("output-new"))                       # marked a moment
    expect(button(page)).not_to_contain_text("⚠")                              # shown: seen
    expect(line).not_to_have_class(re.compile("output-new"), timeout=10_000)


def test_opening_with_nothing_new_keeps_the_choices(viewer, new_page):
    page = new_page()
    ready(page)
    button(page).click()
    out = output(page)
    out.get_by_label("View").select_option(label="LBD")
    out.get_by_role("searchbox", name="Find in the lines").fill("abc")
    button(page).click()
    expect(out).to_have_count(0)
    reaches_the_page(page, "an info line, not new for the count",               # the page has it, closed
                     lambda: log.write("Info", "an info line, not new for the count", cause=YOUR_FILE))
    button(page).click()
    expect(out.get_by_label("View")).to_have_value("lbd")
    expect(out.get_by_role("searchbox", name="Find in the lines")).to_have_value("abc")


def test_opening_scrolls_to_the_first_new_warning_and_new_lines_wait_below(viewer, new_page):
    page = new_page()
    ready(page)
    for i in range(5):
        log.write("Info", f"early {i}", cause=YOUR_FILE)
    log.write("Warning", "the first new warning", cause=YOUR_FILE)
    for i in range(80):
        log.write("Info", f"later {i}", cause=YOUR_FILE)
    log.write("Warning", "the second new warning", cause=YOUR_FILE)
    expect(button(page)).to_contain_text("⚠ 2", timeout=30_000)
    button(page).click()
    out = output(page)
    body = out.locator(".output-body")
    first = lines(page).filter(has_text="the first new warning")
    expect(first).to_be_visible()

    def at_the_top():
        b, f = body.bounding_box(), first.bounding_box()
        assert b["y"] <= f["y"] < b["y"] + b["height"] / 3, (b, f)              # at the top of the list
        return b, f
    settles(page, at_the_top)
    frames(page)
    b, f = at_the_top()                                                         # and stays: measured from here
    follow = out.get_by_role("button", name="Follow new lines")
    expect(follow).to_have_attribute("aria-pressed", "false")                  # not the end
    expect(button(page)).not_to_contain_text("⚠")
    for i in range(3):
        log.write("Info", f"come while reading {i}", cause=YOUR_FILE)
    more = out.get_by_role("button", name="↓ 3 new")
    expect(more).to_be_visible(timeout=30_000)
    expect(lines(page).filter(has_text="come while reading 2")).to_have_count(1)   # they are in the list
    frames(page)
    assert abs(body.bounding_box()["y"] - b["y"]) < 1 and abs(first.bounding_box()["y"] - f["y"]) < 1   # nothing moved
    more.click()
    expect(follow).to_have_attribute("aria-pressed", "true")
    expect(more).to_have_count(0)
    at_the_end(page, body)
