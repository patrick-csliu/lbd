"""A plugin on the Styles page (plan 30, 3c; choice A20): its style preset is listed with the plugin's
name where "built-in" shows (changed: "<plugin>, changed"; Reset goes back to the plugin's), and Show
every part lists its drawing addition and plot options, each with a target line linking to Help;
ticked, the preview is drawn with it (in the plugin's drawing worker), never the style. Without
plugins, Show every part lists LBD's parts only."""

import json
import re

from playwright.sync_api import expect

from test_styles_page_e2e import open_styles

LBD_PARTS = 8          # Grid, Minor ticks, … Colour bar (test_show_every_part_e2e.PARTS)


def preview_request(page, action, has: str):
    """The body of the preview's /api/style-preview request after `action` that sends `has`, and
    its answer (a picture asked for before may still be on its way)."""
    def drawn(r):
        return (r.request.method == "POST" and r.url.split("?")[0].endswith("/api/style-preview")
                and has in (r.request.post_data or ""))

    with page.expect_response(drawn, timeout=60_000) as resp:      # the first starts its drawing worker
        action()
    return json.loads(resp.value.request.post_data), resp.value.json()


def test_without_plugins_show_every_part_lists_lbds_parts_only(viewer, new_page):
    page = new_page()
    open_styles(page, "default")
    box = page.get_by_role("region", name="Show every part")
    expect(box.locator("li")).to_have_count(LBD_PARTS)
    expect(page.locator(".style-list")).not_to_contain_text("lbd-demo")


def test_the_demos_preset_is_labelled_with_the_plugin(demo_viewer, new_page, cfg):
    page = new_page()
    open_styles(page, "lbd-demo.print", shown="Demo print")
    # its title, the name views and scripts use as the tooltip (plan 35 §16)
    entry = page.locator(".style-list").get_by_role("button", name=re.compile(r"^Demo print"))
    expect(entry).to_have_attribute("title", "lbd-demo.print")
    expect(entry.locator(".badge")).to_have_text("LBD Demo")
    expect(page.locator(".style-list").get_by_role("button", name=re.compile(r"^default")).locator(".badge", has_text="built-in")).to_have_count(1)
    expect(page.get_by_role("button", name="Rename…")).to_have_count(0)            # given, as a built-in one
    expect(page.get_by_role("button", name="Delete", exact=True)).to_have_count(0)

    cfg.save_preset("lbd-demo.print", {"rcparams": {"font.size": 9}})              # changed here
    page.reload()
    open_styles(page, "lbd-demo.print", shown="Demo print")
    expect(entry.locator(".badge")).to_have_text("LBD Demo, changed")
    page.get_by_role("button", name="Reset", exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text('Back to the LBD Demo plugin\'s settings of "lbd-demo.print"?')
    dialog.get_by_role("button", name="Reset", exact=True).click()
    expect(entry.locator(".badge")).to_have_text("LBD Demo")
    assert cfg.preset("lbd-demo.print")["rcparams"]["font.size"] == 7


def test_show_every_part_lists_the_demos_drawing_with_a_target_line(demo_viewer, new_page):
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page, "default")
    box = page.get_by_role("region", name="Show every part")
    expect(box.locator("li")).to_have_count(LBD_PARTS + 2)
    mean = box.locator("li", has_text="Mean line (demo)")
    expect(mean.locator(".style-field-target")).to_have_text("plugin: lbd-demo:mean_line")
    expect(mean.locator(".style-field-target a")).to_have_attribute("href", re.compile(r"viewer/plugins\.html#plot-types-and-drawing-from-plugins$"))
    baseline = box.locator("li", has_text="Baseline (demo)")
    expect(baseline.locator(".style-field-target")).to_have_text("plugin: lbd-demo:baseline")

    sent, answer = preview_request(page, lambda: mean.get_by_role("checkbox").check(), "lbd-demo:mean_line")
    assert sent["view"] == {"drawings": [{"type": "lbd-demo:mean_line", "options": {}}]}
    assert 'id="lbd-demo-mean' in answer["svg"]
    assert "drawings" not in json.dumps(sent["style"])                          # never the style
    sent, answer = preview_request(page, lambda: baseline.get_by_role("checkbox").check(), "lbd-demo:baseline")
    assert sent["view"]["lbd"] == {"curve": {"plugins": {"lbd-demo:baseline": {}}}}
    assert 'id="lbd-demo-baseline' in answer["svg"]
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
