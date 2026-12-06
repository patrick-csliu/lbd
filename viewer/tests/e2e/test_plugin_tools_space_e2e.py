"""Review p35-install #5: Settings → Plugins says how much space the tools for adding plugins take (a
Python and uv's downloads, which may be deleted), and where; nothing when there are none."""

from playwright.sync_api import expect
from test_app_menu_e2e import app_menu


def test_settings_plugins_says_the_space_the_plugin_tools_take(viewer, new_page):
    page = new_page("Library")
    menu_ = app_menu(page)
    menu_.get_by_role("menuitem", name="Plugins", exact=True).click()
    page.get_by_role("menu", name="Plugins").get_by_role("menuitem", name="Manage plugins…").click()
    settings = page.get_by_role("dialog", name="Settings")
    expect(settings.get_by_role("button", name="Add a plugin…")).to_be_visible()
    line = settings.locator(".plugin-tools-space")
    expect(line).to_have_count(0)                                      # no tools yet: nothing said
    tools = viewer.state.plugins.folder.parent / "plugin-tools" / "uv-cache"
    tools.mkdir(parents=True)
    (tools / "x.whl").write_bytes(b"x" * 3 * 1024 * 1024)
    settings.get_by_role("button", name="Add a plugin…").click()        # read again when the dialog closes
    page.get_by_role("button", name="Cancel", exact=True).last.click()
    expect(line).to_contain_text("take 3.0 MB in ")
    expect(line).to_contain_text("You may delete that folder while LBD is closed")
