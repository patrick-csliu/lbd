"""Plan 36 D: LBD's bars and menus keep their room with many plugins: what fits shows, the rest is in a
menu by plugin, and nothing is past the window's edge."""

import shutil

import pytest
from conftest import DEMO_PLUGIN
from pageui import open_file, plot_type
from playwright.sync_api import expect
from test_plugin_plot_types_e2e import CALL_MS

NAMES = ["Alpha tools", "Beta analysis", "Delta", "Gamma lab kit"]


@pytest.fixture
def five(viewer, tmp_path):
    """The demo plugin and four copies of it under other names."""
    folders = [DEMO_PLUGIN]
    for name in NAMES:
        pid = "lbd-" + name.split()[0].lower()
        copy = tmp_path / pid
        shutil.copytree(DEMO_PLUGIN, copy, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "tests"))
        package = next(copy.glob("src/*/"), None) or next(p.parent for p in copy.rglob("lbd-plugin.toml"))
        module = pid.replace("-", "_")
        for f in [*copy.rglob("*.toml"), *copy.rglob("*.py"), *copy.rglob("*.html"), *copy.rglob("*.js"), *copy.rglob("*.json")]:
            text = f.read_text(encoding="utf-8")
            f.write_text(text.replace("lbd-demo", pid).replace("lbd_demo", module).replace("LBD Demo", name), encoding="utf-8")
        package.rename(package.with_name(module))
        folders.append(copy)
    viewer.state.plugins.use_options(dev_folders=folders)
    return viewer


def outside(page, selector):
    """The texts of the buttons of `selector` that show past the window's edge."""
    return page.evaluate("""s => [...document.querySelector(s).querySelectorAll('button, a')]
        .filter(e => getComputedStyle(e).visibility !== 'hidden' && e.getBoundingClientRect().right > innerWidth + 0.5).map(e => e.innerText)""", selector)


def test_the_top_bar_and_the_status_bar_fit_at_every_width(five, new_page):
    """F-3200: six plugin pages pushed Settings and Help out of the window; F-3208: so did the items."""
    page = new_page("Library")
    page.set_viewport_size({"width": 1440, "height": 800})
    nav = page.get_by_role("navigation", name="Plugin pages").get_by_role("button")
    expect(nav).to_have_count(5, timeout=CALL_MS)
    for width in (1440, 1200, 1000, 821, 700, 500, 420):
        page.set_viewport_size({"width": width, "height": 800})
        page.wait_for_timeout(300)
        assert not outside(page, ".topbar") and not outside(page, ".status-bar"), width
        expect(page.get_by_role("button", name="Settings", exact=True)).to_be_visible()
        assert page.locator(".topbar").evaluate("e => e.scrollWidth <= e.clientWidth"), width
    page.get_by_role("button", name="More pages").click()
    for text in ("Styles", "Help"):
        expect(page.get_by_role("menuitem", name=text)).to_be_visible()
    expect(page.locator(".context-menu").get_by_role("menuitem")).to_have_count(8)      # 2 of LBD, 5 plugins', Help


def test_the_status_items_left_out_are_in_a_list_and_their_box_fits(five, new_page):
    """F-3208, F-3209."""
    page = new_page("Library")
    expect(page.locator(".plugin-status-item").first).to_be_visible(timeout=CALL_MS)
    page.set_viewport_size({"width": 420, "height": 800})
    page.get_by_title("More status items of plugins").click()
    listing = page.get_by_role("dialog", name="More status items")
    listing.locator("button.plugin-status").first.click()
    box = page.locator(".plugin-status-box").bounding_box()
    assert box["x"] >= 8 and box["x"] + box["width"] <= 412


def test_menus_say_whose_each_entry_is(five, new_page):
    """F-3207: "Polar (demo)" five times; F-3221: the plugins' formats took rows above the figure."""
    page = new_page()
    open_file(page, "a.lbd")
    groups = plot_type(page).locator("optgroup")
    expect(groups).to_have_count(5, timeout=CALL_MS)
    assert groups.evaluate_all("g => g.map(x => x.label)") == ["Alpha tools", "Beta analysis", "LBD Demo", "Delta", "Gamma lab kit"] \
        or sorted(groups.evaluate_all("g => g.map(x => x.label)")) == sorted([*NAMES, "LBD Demo"])
    page.get_by_role("button", name="More formats ▾").click()
    formats = page.get_by_role("menu", name="More formats")
    formats.get_by_role("menuitem", name="Delta").click()
    expect(page.get_by_role("menu", name="Delta").get_by_role("menuitem").first).to_be_visible()
