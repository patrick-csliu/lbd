"""The Figure page's controls show the state the user has made (plan 21.5a, F-005, F-017): two
quick clicks both count, and a change the figure can't draw doesn't stay under every later change."""

import re

import numpy as np
from playwright.sync_api import expect

import lbd
from pageui import row, section
from test_histogram_e2e import rendered


def make(viewer):
    """Four values in one unit against one axis."""
    d = lbd.Dataset("four")
    t = np.linspace(0, 1, 30)
    d.add_axis("t", t, unit="s", label="Time")
    for i, name in enumerate(("a", "b", "c", "d")):
        d.add_value(name, np.sin(6 * t + i), axes="t", unit="V", label=f"Value {name}")
    d.plot = {"kind": "curve", "values": ["a"]}
    d.save(viewer.data / "four.lbd")


def open_figure(viewer, new_page):
    make(viewer)
    page = new_page("Figure")
    rendered(page, lambda: row(page, "four.lbd").dblclick())
    return page, page.locator("main:not([hidden]) .tab-body:not([hidden])")


def value_box(fig, label):
    return fig.locator("fieldset.field label.check").filter(has_text=re.compile(rf"^{re.escape(label)}\b")).locator("input")


def test_two_quick_clicks_both_count(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    answer = rendered(page, lambda: (value_box(fig, "Value b").click(), value_box(fig, "Value c").click()))
    assert answer["spec"]["values"] == ["a", "b", "c"]
    expect(value_box(fig, "Value b")).to_be_checked()
    expect(value_box(fig, "Value c")).to_be_checked()


def test_a_box_shows_the_click_before_the_figure_comes(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    page.route("**/api/render", lambda route: (page.wait_for_timeout(600), route.continue_()))
    value_box(fig, "Value b").click()
    expect(value_box(fig, "Value b")).to_be_checked()                 # at once, not after the answer
    page.unroute("**/api/render")


def refuse_next_render(page):
    """The server refuses the next figure (as it does a setting it can't draw), once."""
    page.route("**/api/render", lambda route: route.fulfill(
        status=400, content_type="application/json", body='{"detail": "refused for the test"}'), times=1)


def test_a_refused_change_doesnt_stay_under_the_next_one(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    refuse_next_render(page)
    with page.expect_response(lambda r: r.url.endswith("/api/render") and r.status == 400):
        value_box(fig, "Value c").click()
    error = fig.locator(".msg-problem")
    expect(error).to_contain_text("This change can't be drawn: refused for the test")
    expect(value_box(fig, "Value c")).not_to_be_checked()             # the controls show the figure drawn
    answer = rendered(page, lambda: value_box(fig, "Value b").click())  # the next change draws again
    assert answer["spec"]["values"] == ["a", "b"]                     # from the last figure drawn
    expect(error).to_have_count(0)
    expect(value_box(fig, "Value c")).not_to_be_checked()


def test_undo_it_takes_the_refused_change_back(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    refuse_next_render(page)
    with page.expect_response(lambda r: r.url.endswith("/api/render") and r.status == 400):
        value_box(fig, "Value c").click()
    answer = rendered(page, lambda: fig.locator(".msg-problem").get_by_role("button", name="Undo it").click())
    assert answer["spec"]["values"] == ["a"]
    expect(fig.locator(".msg-problem")).to_have_count(0)
    expect(value_box(fig, "Value c")).not_to_be_checked()


def test_one_figure_is_drawn_at_a_time(viewer, new_page):
    """Fast changes cancel the figure still being drawn for an older one (plan 21.5b, F-012)."""
    page, fig = open_figure(viewer, new_page)
    running, most = [0], [0]

    def started(r):
        if r.url.endswith("/api/render"):
            running[0] += 1
            most[0] = max(most[0], running[0])

    def ended(r):
        if r.url.endswith("/api/render"):
            running[0] -= 1

    page.on("request", started)
    page.on("requestfinished", ended)
    page.on("requestfailed", ended)
    for name in ("Value b", "Value c", "Value d", "Value b", "Value c"):
        value_box(fig, name).click()
        page.wait_for_timeout(150)                                     # past the wait before each figure
    answer = rendered(page, lambda: value_box(fig, "Value d").click())
    assert most[0] == 1
    assert answer["spec"]["values"] == ["a"]


def save_button(fig):
    return fig.get_by_role("group", name="View").get_by_role("button", name="Save view")


def test_save_view_waits_while_a_change_cant_be_drawn(viewer, new_page):
    """Save view saves what the controls say, so not while the figure shown is an older one (F-004)."""
    page, fig = open_figure(viewer, new_page)
    refuse_next_render(page)
    with page.expect_response(lambda r: r.url.endswith("/api/render") and r.status == 400):
        value_box(fig, "Value c").click()
    expect(save_button(fig)).to_be_disabled()
    expect(save_button(fig)).to_have_attribute("title", re.compile("can't be drawn"))
    rendered(page, lambda: value_box(fig, "Value b").click())
    expect(save_button(fig)).to_be_enabled()


def test_a_double_click_on_save_view_saves_once(viewer, new_page):
    page, fig = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("Once"), title.press("Enter")))
    saves = []
    page.on("request", lambda r: saves.append(r) if r.url.endswith("/api/file/plot") and r.method == "PUT" else None)
    expect(save_button(fig)).to_be_enabled()
    save_button(fig).dblclick()
    expect(fig.get_by_role("group", name="View")).not_to_contain_text("changed")
    page.wait_for_timeout(500)
    assert len(saves) == 1
    assert lbd.load(viewer.data / "four.lbd").plot["axes"]["title"] == "Once"
