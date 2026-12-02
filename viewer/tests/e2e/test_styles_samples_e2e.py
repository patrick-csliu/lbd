"""The Styles page's preview draws built-in sample figures (plan 21.4): Curves when no file is open,
the sample made for a group of settings when it is opened, the Figure page's file on its own
button, and the style's real size on Real size."""

import re

from playwright.sync_api import expect

from pageui import row

MM_TO_PX = 96 / 25.4


def styles(page):
    page.locator("nav.pages.secondary").get_by_role("button", name="Styles", exact=True).click()
    expect(page.locator(".styles-page")).to_be_visible()
    return page.locator(".styles-page")


def picks(s):
    return s.get_by_role("group", name="Preview figure")


def group(s, title):
    """The summary of a group of the style form, by its title."""
    return s.locator(".styles-form summary").filter(has_text=re.compile(rf"^[▸▾]?\s*{re.escape(title)}"))


def test_no_file_open_shows_the_curves_sample(viewer, new_page):
    page = new_page("Figure")
    with page.expect_response(lambda r: r.url.endswith("/api/style-preview") and r.request.method == "POST") as answer:
        s = styles(page)
    assert answer.value.request.post_data_json["sample"] == "curves"
    expect(picks(s).get_by_role("button", name="Curves")).to_have_attribute("aria-pressed", "true")
    expect(s.locator(".styles-preview img")).to_be_visible()
    file_button = picks(s).get_by_role("button", name="Open a file on the Figure page")
    expect(file_button).to_be_disabled()


def test_opening_a_group_shows_its_sample_until_one_is_picked_by_hand(viewer, new_page):
    page = new_page("Figure")
    s = styles(page)
    expect(s.locator(".styles-preview img")).to_be_visible()
    group(s, "LBD's own choices (lbd)").click()
    group(s, "Right axis").click()
    expect(picks(s).get_by_role("button", name="Two axes")).to_have_attribute("aria-pressed", "true")
    def asks_for_a_map(r):     # not the first preview asked: the Two axes one may still be on its way
        return r.url.endswith("/api/style-preview") and r.method == "POST" and (r.post_data_json or {}).get("sample") == "map"

    with page.expect_request(asks_for_a_map):
        group(s, "matplotlib settings (rcparams)").click()
        group(s, "image").click()                                      # colour map (and the colour bar)
    expect(picks(s).get_by_role("button", name="Heat map")).to_have_attribute("aria-pressed", "true")
    picks(s).get_by_role("button", name="Scatter").click()               # by hand: it stays
    group(s, "legend").click()
    page.wait_for_timeout(400)
    expect(picks(s).get_by_role("button", name="Scatter")).to_have_attribute("aria-pressed", "true")
    page.reload()                                                       # remembered per browser
    s = styles(page)
    expect(picks(s).get_by_role("button", name="Scatter")).to_have_attribute("aria-pressed", "true")


def test_the_figure_page_file_gets_its_own_button(viewer, new_page):
    page = new_page("Figure")
    row(page, "a.lbd").dblclick()
    expect(page.locator("main:not([hidden]) .figure img")).to_be_visible()
    s = styles(page)
    button = picks(s).get_by_role("button", name="a.lbd")
    expect(button).to_be_enabled()
    with page.expect_response(lambda r: r.url.endswith("/api/render")) as answer:
        button.click()
    assert answer.value.request.post_data_json["path"] == viewer.path("a.lbd")
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(s.locator(".styles-preview img")).to_be_visible()


def test_real_size_draws_the_style_width_in_mm(viewer, new_page, cfg):
    cfg.store.save("wide", {"rcparams": {"figure.figsize": [120 / 25.4, 70 / 25.4]}})
    page = new_page("Figure")
    s = styles(page)
    s.locator(".style-list").get_by_role("button", name=re.compile("^wide")).click()
    expect(s.locator(".style-editor h2")).to_contain_text("wide")
    s.get_by_role("button", name="Real size").click()
    img = s.locator(".styles-preview img")
    expect(img).to_have_css("width", re.compile(r"^45[34]\.\d+px$"))  # 120 mm at 96 dpi = 453.5 px
    width = float(img.evaluate("el => parseFloat(getComputedStyle(el).width)"))
    assert abs(width - 120 * MM_TO_PX) < 1
    s.get_by_role("button", name="Fit").click()
    expect(img).not_to_have_css("width", re.compile(r"^453\.\d+px$"))
