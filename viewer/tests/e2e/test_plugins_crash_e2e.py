"""Plan 30d step 2b: the crash question (the user's choice B5). When a plugin's process ends, every
browser tab asks "<plugin> stopped working": keep it on or turn it off, with Don't ask again for
this plugin. Turning it off removes its parts; after Don't ask again its crashes are still counted
in its card, where the question is turned on again. LBD's test plugin for failures
(tests/plugins/lbd-crash, its command "End its own process"), loaded as with `--plugin-dev`."""

from pathlib import Path

from pageui import app_menu, open_settings, toast
from playwright.sync_api import Page, expect

CRASH = Path(__file__).resolve().parents[3] / "tests" / "plugins" / "lbd-crash"
NAME = "LBD crash (failures)"


def end_its_process(page: Page):
    """☰ → Tools → LBD crash (failures) → End its own process."""
    app_menu(page, "Tools", NAME).get_by_role("menuitem", name="End its own process").click()


def question(page: Page):
    return page.get_by_role("dialog", name=f"{NAME} stopped working")


def test_keep_it_on_and_dont_ask_again(viewer, new_page):
    viewer.state.plugins.use_options(dev_folders=[CRASH])
    page = new_page("Explore")
    other = new_page("Explore")
    end_its_process(page)
    asked = question(page)
    expect(asked).to_contain_text("stopped working once")
    expect(question(other)).to_be_visible()                             # every browser tab is asked
    expect(toast(page, "stopped unexpectedly")).to_be_visible()        # the failure, named, with Show in Output
    expect(page.locator(".toast", has_text="stopped unexpectedly").get_by_role("button", name="Show in Output")).to_be_visible()
    asked.get_by_label("Don't ask again for this plugin").check()
    asked.get_by_role("button", name="Keep it on").click()
    expect(asked).to_have_count(0)
    expect(question(other)).to_have_count(0)                            # answered here: gone there too

    end_its_process(page)                                               # muted: no question, still counted
    expect(toast(page, "stopped unexpectedly").nth(1)).to_be_visible()
    card = open_settings(page, "Plugins").get_by_role("group", name=NAME)
    expect(card).to_contain_text("Stopped working 2 times.")
    expect(question(page)).to_have_count(0)
    card.get_by_role("button", name="Ask again").click()               # undone in Settings → Plugins
    expect(card.get_by_role("button", name="Ask again")).to_have_count(0)
    page.keyboard.press("Escape")
    end_its_process(page)
    expect(question(page)).to_contain_text("stopped working 3 times")


def test_turn_it_off_removes_its_parts(viewer, new_page):
    viewer.state.plugins.use_options(dev_folders=[CRASH])
    page = new_page("Explore")
    end_its_process(page)
    question(page).get_by_role("button", name="Turn it off").click()
    expect(question(page)).to_have_count(0)
    expect(toast(page, f"{NAME} was turned off.")).to_be_visible()
    tools = app_menu(page, "Tools")
    expect(tools.get_by_role("menuitem", name=NAME)).to_have_count(0)  # off means gone
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    card = open_settings(page, "Plugins").get_by_role("group", name=NAME)
    expect(card.get_by_role("switch", name="On")).not_to_be_checked()
    expect(card).to_contain_text("Stopped working 1 time.")


def test_the_question_s_link_opens_its_page_in_settings(viewer, new_page):
    """Plan 35 §4: the crash question's link opens the plugin's own page in Settings."""
    viewer.state.plugins.use_options(dev_folders=[CRASH])
    page = new_page("Explore")
    end_its_process(page)
    question(page).get_by_role("button", name=f"Settings → {NAME}").click()
    expect(question(page)).to_have_count(0)                             # asked again at its next crash
    own = page.get_by_role("dialog", name="Settings").get_by_role("tabpanel", name=NAME)
    expect(own.get_by_role("group", name=NAME)).to_contain_text("Stopped working 1 time.")
