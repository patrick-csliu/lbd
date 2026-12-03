"""Under each Common field of the Styles page, what it stores, in one form (plan 32, item 2):
"matplotlib: axes.prop_cycle", "LBD's call: kwargs.scatter.s", "LBD: lbd.legend.show"; each name
a link to its row in LBD's own Help (offline, a new tab). "Colours" is now "Property cycle"."""

import re

from playwright.sync_api import expect

from test_styles_page_e2e import open_styles


def field(page, name):
    label = page.locator(".style-field-name", has_text=re.compile(f"^{re.escape(name)}$"))
    return page.locator(".style-field").filter(has=label).first


def test_every_common_field_names_what_it_stores_and_links_to_its_help_row(viewer, new_page):
    page = new_page()
    page.set_viewport_size({"width": 1440, "height": 900})
    open_styles(page)
    expect(page.locator(".style-field-name", has_text=re.compile("^Colours$"))).to_have_count(0)

    cases = {
        "Property cycle": ("matplotlib: axes.prop_cycle", "/docs/styles/rcparams.html#rc-axes.prop_cycle"),
        "Ticks": ("matplotlib: xtick.direction, ytick.direction", "/docs/styles/rcparams.html#rc-xtick.direction"),
        "Point size (pt)": ("LBD's call: kwargs.scatter.s", "/docs/styles/settings.html#kw-scatter"),
        "Show": ("LBD: lbd.legend.show", "/docs/styles/settings.html#lbd-legend-show"),
    }
    for name, (words, href) in cases.items():
        line = field(page, name).locator(".style-field-target")
        expect(line).to_have_text(words)
        link = line.get_by_role("link").first
        assert link.get_attribute("href") == href, (name, link.get_attribute("href"))
        assert link.get_attribute("target") == "_blank"

    # every Common field has the line, and none says its setting twice in the help above it
    common = page.locator("[data-common]")
    assert common.count() >= 15
    for i in range(common.count()):
        f = common.nth(i)
        expect(f.locator(".style-field-target")).to_have_count(1)
        target = f.locator(".style-field-target").inner_text()
        help_ = f.locator(".style-field-help").all_inner_texts()
        for name in re.findall(r"[a-z0-9_]+\.[a-z0-9_.]+", target):
            assert not any(f"matplotlib's {name}" in h for h in help_), (name, help_)
