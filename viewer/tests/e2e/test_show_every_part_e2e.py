"""Show every part under the Styles page's preview (plan 32, item 5): a box per part a style can turn
off (grid, minor ticks …), all off when the page opens; a ticked part is drawn in the preview even
where the style turns it off, by settings set on top of the style sent for the picture only: the
style itself is never changed. A note says so."""

import json

from playwright.sync_api import expect

from test_styles_description_e2e import save_cream
from test_styles_page_e2e import open_styles

PARTS = ["Grid", "Minor ticks", "Ticks top and right", "Every frame side", "Legend", "Legend frame", "Markers", "Colour bar"]


def preview_style(page, action):
    """The style the preview is drawn with after `action` (the body of /api/style-preview)."""
    with page.expect_request(lambda r: r.method == "POST" and r.url.split("?")[0].endswith("/api/style-preview")) as req:
        action()
    return json.loads(req.value.post_data)["style"]


def test_every_part_can_be_shown_in_the_preview_without_changing_the_style(cfg, viewer, new_page):
    cfg.save_preset("plain", {"rcparams": {"axes.grid": False, "lines.marker": "None", "grid.color": "#ff0000"}})
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page, "plain")
    box = page.get_by_role("region", name="Show every part")
    expect(box).to_contain_text("Preview only, never the style")
    for part in PARTS:
        expect(box.get_by_role("checkbox", name=part, exact=True)).not_to_be_checked()   # off at first
    expect(box.locator(".style-field-target")).to_have_count(len(PARTS))                   # each names what it overrides
    expect(box.locator("li", has_text="Grid").locator(".style-field-target")).to_have_text("matplotlib: axes.grid")

    style = preview_style(page, lambda: box.get_by_role("checkbox", name="Grid", exact=True).check())
    assert style["rcparams"]["axes.grid"] is True and style["rcparams"]["grid.color"] == "#ff0000"   # its look: the style's
    style = preview_style(page, lambda: box.get_by_role("checkbox", name="Markers", exact=True).check())
    assert style["rcparams"]["lines.marker"] == "o"
    # the style as edited is unchanged: nothing to save, and the stored preset says what it said
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("plain").get("rcparams", {}).get("axes.grid") in (False, None)   # (equal to the built-in: not stored)
    assert cfg.preset("plain")["rcparams"].get("lines.marker") in ("None", None)

    # all: every part on; again: none
    everything = box.get_by_role("checkbox", name="all", exact=True)
    style = preview_style(page, lambda: everything.check())
    assert style["lbd"]["legend"]["show"] == "on" and style["lbd"]["colorbar"]["visible"] is True
    assert all(style["rcparams"][k] is True for k in ("xtick.minor.visible", "ytick.right", "axes.spines.top", "legend.frameon"))
    for part in PARTS:
        expect(box.get_by_role("checkbox", name=part, exact=True)).to_be_checked()
    everything.uncheck()
    for part in PARTS:
        expect(box.get_by_role("checkbox", name=part, exact=True)).not_to_be_checked()

    # not remembered: the page opened again starts with every box off
    box.get_by_role("checkbox", name="Grid", exact=True).check()
    page.reload()
    open_styles(page, "plain")
    expect(page.get_by_role("region", name="Show every part").get_by_role("checkbox", name="Grid", exact=True)).not_to_be_checked()


def cells(box):
    """Each part's cell: its left edge, height, and whether its target line is cut."""
    return box.locator("li").evaluate_all("""ls => ls.map(l => {
        const r = l.getBoundingClientRect(), t = l.querySelector('.style-field-target');
        return [Math.round(r.x), Math.round(r.height), t.scrollWidth > t.clientWidth];
    })""")


def test_the_parts_are_an_even_grid_that_uses_the_width(viewer, new_page):
    """Plan 33 item 1c: every cell one height, each target on one line (a family by one name, every
    name in its tooltip), as many columns as the width takes; "all" in the heading ticks every box
    without folding the section."""
    page = new_page()
    page.set_viewport_size({"width": 1920, "height": 1000})
    open_styles(page, "default")
    box = page.get_by_role("region", name="Show every part")
    wide = cells(box)
    assert len({h for _, h, _ in wide}) == 1, wide                     # one height
    assert not any(cut for *_, cut in wide), wide                      # no target cut or wrapped
    spines = box.locator("li", has_text="Every frame side").locator(".style-field-target")
    expect(spines).to_have_text("matplotlib: axes.spines.*")
    expect(spines).to_have_attribute("title", "axes.spines.top, axes.spines.right, axes.spines.bottom, axes.spines.left")
    page.set_viewport_size({"width": 1440, "height": 900})
    narrower = cells(box)
    assert len({x for x, *_ in wide}) > len({x for x, *_ in narrower}) >= 2, (wide, narrower)
    assert len({h for _, h, _ in narrower}) == 1 and not any(cut for *_, cut in narrower), narrower

    box.get_by_text("all", exact=True).click()                          # in the heading
    for part in PARTS:
        expect(box.get_by_role("checkbox", name=part, exact=True)).to_be_checked()
    expect(box.locator("summary")).to_contain_text("8 of 8")
    expect(box.get_by_role("checkbox", name="Grid", exact=True)).to_be_visible()   # still open


def test_a_marker_the_style_has_is_kept(cfg, viewer, new_page):
    save_cream(cfg)
    cfg.save_preset("diamonds", {"rcparams": {"lines.marker": "D"}})
    page = new_page()
    open_styles(page, "diamonds")
    box = page.get_by_role("region", name="Show every part")
    style = preview_style(page, lambda: box.get_by_role("checkbox", name="Markers", exact=True).check())
    assert style["rcparams"]["lines.marker"] == "D"


def test_on_a_narrow_page_it_starts_folded_so_the_preview_keeps_its_room(viewer, new_page):
    """The narrow page has the preview on top, sticky: the section is one line there until opened."""
    page = new_page()
    page.set_viewport_size({"width": 600, "height": 760})
    page.get_by_role("button", name="More pages").click()
    page.get_by_role("menuitem", name="Styles").click()
    box = page.get_by_role("region", name="Show every part")
    expect(box.get_by_role("checkbox", name="Grid", exact=True)).to_be_hidden()
    box.locator("summary").click()
    expect(box.get_by_role("checkbox", name="Grid", exact=True)).to_be_visible()
