"""Plan 29, item 10a: one file head (ui/FileHead) on every page that shows one file. Explore, Figure,
a picture and a style file have the same bar: the same height, the title in the same place and
size, the page's buttons at the bar's right end."""

import json

from PIL import Image
from pageui import open_file, row
from playwright.sync_api import expect

HEAD = "main:not([hidden]) .tab-body:not([hidden]) .file-head-bar"


def measure(page) -> dict:
    head = page.locator(HEAD)
    expect(head).to_be_visible()
    expect(head.locator("h1")).not_to_have_text("")
    return head.evaluate(
        """bar => {
            const b = bar.getBoundingClientRect(), h1 = bar.querySelector('h1');
            const buttons = [...bar.querySelectorAll('.file-head-actions > *')];
            const last = buttons[buttons.length - 1].getBoundingClientRect();
            return {
                height: Math.round(b.height),
                titleLeft: Math.round(h1.getBoundingClientRect().left - b.left),
                titleSize: getComputedStyle(h1).fontSize,
                lastRight: Math.round(b.right - last.right),
                folder: !!bar.querySelector('[aria-label="Show in folder"]'),
                path: bar.querySelector('.path-line') !== null,
            };
        }"""
    )


def test_the_heads_of_explore_figure_a_picture_and_a_style_file_are_the_same(viewer, new_page):
    Image.new("RGB", (40, 30)).save(viewer.data / "photo.png")
    (viewer.data / "paper.lbd.json").write_text(json.dumps({"lbd_style": 4, "name": "paper"}))
    page = new_page("Explore")
    row(page, "curve.lbd").dblclick()
    explore = measure(page)
    page.get_by_role("tab", name="Figure", exact=True).click()
    open_file(page, "curve.lbd")
    figure = measure(page)
    open_file(page, "photo.png")
    picture = measure(page)
    open_file(page, "paper.lbd.json")
    style = measure(page)
    for other in (figure, picture, style):
        assert other == explore, (explore, other)
    assert explore["height"] == 43 and explore["titleSize"] == "15px"
    # the page's own action is a text button before the icons
    for name, button in (("Open in Explore", "curve.lbd"), ("Import as preset", "paper.lbd.json")):
        open_file(page, button)
        expect(page.locator(HEAD).get_by_role("button", name=name)).to_be_visible()
