"""Figure's style choice (plan 35 §17, §16): every style name is listed once, whatever it is (your
default preset, a plugin's, the file's style_name); two entries of one name only when the style saved
in the file differs from the preset of that name here, each saying where it comes from, with the
View line's words under the list; a preset the file names that isn't here is said. A plugin's preset
shows its title, its name as the tooltip."""

import os

from playwright.sync_api import expect

from pageui import section
from test_histogram_e2e import rendered
from test_style_section_e2e import MM, open_style, ramp

DIFFERS = "'paper' saved in this file differs from 'paper' on this computer"


def choice(fig):
    return section(fig, "Style").get_by_label("Preset or the file's style")


def labels(fig):
    return [t.strip() for t in choice(fig).locator("option").all_inner_texts()]


def saved_with_paper(viewer, cfg, width_mm):
    """ramp.lbd saved with the preset 'paper' (its style whole, `style_base`) of `width_mm`."""
    cfg.store.save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [width_mm * MM, 64 * MM]}})
    os.environ["LBD_CONFIG_DIR"] = str(cfg.dir)
    try:
        return ramp(viewer, style_name="paper", base=True)
    finally:
        del os.environ["LBD_CONFIG_DIR"]


def test_a_file_without_a_saved_style_lists_each_preset_once(viewer, new_page, cfg):
    """The blank entry (no preset chosen) is your default preset, in its place, not beside it."""
    cfg.store.save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [91 * MM, 64 * MM]}})
    ramp(viewer)
    page = new_page("Figure")
    fig, _ = open_style(page)
    expect(choice(fig)).to_have_value("")
    assert labels(fig) == ["default (default)", "paper"]
    answer = rendered(page, lambda: choice(fig).select_option(label="paper"))
    assert answer["size_mm"][0] == 91
    rendered(page, lambda: choice(fig).select_option(label="default (default)"))
    expect(choice(fig)).to_have_value("")
    expect(section(fig, "Style").get_by_role("note")).to_have_count(0)


def test_a_plugins_preset_as_your_default_is_listed_once_by_its_title(demo_viewer, new_page):
    page = new_page("Figure")
    base = demo_viewer.url.split("/?")[0]
    headers = {"X-LBD-Token": "e2e"}
    page.request.get(f"{base}/api/styles", headers=headers)             # the plugins' presets listed, as the Styles page does
    answer = page.request.put(f"{base}/api/settings", data={"default_style": "lbd-demo.print"}, headers=headers)
    assert answer.ok, answer.text()
    ramp(demo_viewer)
    page.reload()
    page.get_by_role("tab", name="Figure", exact=True).click()
    fig, _ = open_style(page)
    shown = labels(fig)
    assert len(shown) == len(set(shown)), shown                       # every name once
    assert shown.count("Demo print (default)") == 1 and "default" in shown
    assert not any("lbd-demo.print" in s for s in shown)               # the title, not the name
    expect(choice(fig)).to_have_value("")
    expect(choice(fig)).to_have_attribute("title", "lbd-demo.print")   # the name, as its tooltip
    expect(choice(fig).locator("option", has_text="Demo print")).to_have_attribute("title", "lbd-demo.print")


def test_a_saved_style_the_same_as_its_preset_is_one_entry(viewer, new_page, cfg):
    saved_with_paper(viewer, cfg, 91)
    page = new_page("Figure")
    fig, _ = open_style(page)
    expect(choice(fig)).to_have_value("")
    assert labels(fig) == ["default (default)", "paper · saved in the file"]
    expect(section(fig, "Style").get_by_role("note")).to_have_count(0)
    expect(fig.get_by_role("group", name="View").get_by_role("button", name=f"⚠ {DIFFERS}")).to_have_count(0)


def test_a_saved_style_that_differs_is_two_entries_saying_where_each_comes_from(viewer, new_page, cfg):
    """Either drawn, the list and its note read the same: the differences are known both ways."""
    saved_with_paper(viewer, cfg, 91)
    cfg.store.save("paper", {"lbd_style": 4, "rcparams": {"figure.figsize": [70 * MM, 64 * MM]}})   # changed here since
    page = new_page("Figure")
    fig, style = open_style(page)
    two = ["default (default)", "paper · saved in the file", "paper · your preset now"]
    assert labels(fig) == two
    expect(choice(fig)).to_have_value("")
    note = style.get_by_role("note")
    expect(note).to_have_text(DIFFERS)                                  # the View line's words
    mark = fig.get_by_role("group", name="View").get_by_role("button", name=f"⚠ {DIFFERS}")
    expect(mark).to_be_visible()
    answer = rendered(page, lambda: choice(fig).select_option(label="paper · your preset now"))
    assert answer["size_mm"][0] == 70 and answer["style_differences"]
    expect(choice(fig)).to_have_value("paper")
    assert labels(fig) == two
    expect(note).to_have_text(DIFFERS)
    expect(mark).to_be_visible()
    mark.click()
    w = page.get_by_role("dialog", name="'paper': saved in the file and on this computer")
    expect(w.locator(".differs-table")).to_contain_text("figure.figsize")   # also with this computer's drawn
    expect(w).not_to_contain_text("the differences show when")


def test_a_saved_style_whose_preset_isnt_here_says_so(viewer, new_page, cfg):
    saved_with_paper(viewer, cfg, 91)
    cfg.store.delete("paper")
    page = new_page("Figure")
    fig, style = open_style(page)
    assert labels(fig) == ["paper · saved in the file", "default (default)"]
    expect(choice(fig)).to_have_value("")
    expect(style.get_by_role("note")).to_have_text("No preset 'paper' here.")
