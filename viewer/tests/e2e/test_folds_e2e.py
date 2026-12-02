"""Plan 29, item 10b: the sections of Explore's and Figure's controls are one part (ui/Fold, the card
kind): the same heading, mark and body; each remembers whether it is open (each page its own), and
Explore's sections have their help, as Figure's."""

from pageui import open_file, row
from playwright.sync_api import expect

EXPLORE = "main:not([hidden]) .explore-controls"
FIGURE = "main:not([hidden]) .tab-body:not([hidden]) .figure-controls"


def looks(page, where: str) -> list:
    page.locator(f"{where} details.fold-card").first.wait_for()
    return page.locator(f"{where} details.fold-card").evaluate_all(
        """cards => cards.map(c => {
            const s = c.querySelector(':scope > summary'), cs = getComputedStyle(c), ss = getComputedStyle(s);
            return { border: cs.borderTopWidth + ' ' + cs.borderTopStyle, radius: cs.borderTopLeftRadius,
                     head: s.clientHeight, padding: ss.padding,
                     mark: getComputedStyle(s.querySelector('.fold-mark'), '::before').content };
        })"""
    )


def test_explore_and_figure_sections_are_the_same_cards(viewer, new_page):
    page = new_page("Explore")
    row(page, "curve.lbd").dblclick()
    explore = looks(page, EXPLORE)
    page.get_by_role("tab", name="Figure", exact=True).click()
    open_file(page, "curve.lbd")
    figure = looks(page, FIGURE)
    # the same card look on both pages (the mark ▾ open, ▸ folded)
    strip = lambda cards: {(c["border"], c["radius"], c["head"], c["padding"]) for c in cards}
    assert strip(explore) == strip(figure) and len(strip(explore)) == 1, (explore, figure)
    assert {c["mark"] for c in explore + figure} <= {'"▾"', '"▸"'}


def test_explore_sections_have_help_and_are_remembered(viewer, new_page):
    page = new_page("Explore")
    row(page, "curve.lbd").dblclick()
    controls = page.locator(EXPLORE)
    for name in ("Data", "Display", "Processing"):
        card = controls.locator("details.fold-card", has=page.locator("summary", has_text=name))
        expect(card.get_by_role("link", name="Help: ", exact=False)).to_have_count(1)
    processing = controls.locator("details.fold-card[data-fold=processing]")
    processing.locator(":scope > summary").click(position={"x": 30, "y": 10})
    expect(processing).not_to_have_attribute("open", "")
    page.reload()
    row(page, "curve.lbd").dblclick()
    expect(page.locator(f"{EXPLORE} details.fold-card[data-fold=processing]")).not_to_have_attribute("open", "")
    expect(page.locator(f"{EXPLORE} details.fold-card[data-fold=data]")).to_have_attribute("open", "")
