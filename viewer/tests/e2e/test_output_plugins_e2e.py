"""Plan 30c step 1d: the Output panel's view per plugin (its own plugin.log), a plugin's lines with
who wrote them and their call, and a click on a call showing only that call's lines (what Show in
Output does after a plugin's failure). Plugins loaded as with `lbd-view --plugin-dev`."""

from pathlib import Path

from playwright.sync_api import expect

REPO = Path(__file__).resolve().parents[3]
HELLO = REPO / "examples" / "plugins" / "lbd-hello"
CRASH = REPO / "tests" / "plugins" / "lbd-crash"


def output(page):
    return page.get_by_role("region", name="Output")


def test_a_plugins_lines_in_its_own_view_and_a_calls_lines_alone(viewer, new_page):
    viewer.state.plugins.use_options(dev_folders=[HELLO, CRASH])
    page = new_page()
    headers = {"X-LBD-Token": "e2e"}
    base = viewer.url.split("/?")[0]
    hello = page.request.post(f"{base}/api/plugins/lbd-hello/call", headers=headers,
                              data={"kind": "commands", "name": "hello"})
    assert hello.ok and hello.json()["result"]["value"] == "Hello, world!"
    crash = page.request.post(f"{base}/api/plugins/lbd-crash/call", headers=headers,
                              data={"kind": "commands", "name": "crash"})
    failed = crash.json()
    assert crash.status == 400 and failed["plugin"] == "lbd-crash" and failed["call"]

    page.locator(".status-bar .output-button").click()
    panel = output(page)
    view = panel.get_by_label("View")
    view.select_option(label="Hello")
    lines = panel.locator(".output-line")
    said = lines.filter(has_text="said hello to world")
    expect(said).to_have_count(1, timeout=30_000)
    expect(said.locator(".output-channel")).to_have_text("[lbd-hello 0.1.0] [plugin]")
    expect(lines.filter(has_text="crash on purpose")).to_have_count(0)        # never another plugin's

    view.select_option(label="LBD crash (failures)")
    failure = lines.filter(has_text="crash on purpose")
    expect(failure).to_have_count(1)
    failure.get_by_role("button", name=f"[call {failed['call']}]").click()     # only this call
    expect(panel).to_contain_text(f"Only the lines of call {failed['call']} of LBD crash (failures).")
    expect(lines.filter(has_text="loaded for development")).to_have_count(0)
    expect(lines.filter(has_text="asked: commands/crash")).to_have_count(1)
    failure.get_by_role("button", name="details").click()
    expect(failure.locator(".output-detail")).to_contain_text("ValueError: crash on purpose")
    panel.get_by_role("button", name="Show every call").click()
    expect(lines.filter(has_text="loaded for development")).to_have_count(1)

    view.select_option(label="All")                                            # all mixes them
    expect(lines.filter(has_text="said hello to world")).to_have_count(1)
    expect(lines.filter(has_text="crash on purpose")).to_have_count(1)        # once: in its log, not also LBD's (30h F6)
