"""Plan 30e steps 3d.10–11 in a real browser, with LBD's test plugin (tests/plugins/lbd-demo): a file
action's results are kept in the file only after Keep, the file's details list them with Remove;
a metadata proposal shows each key old → new with a tick box and writes only the ticked ones.
Cancel writes nothing. (The server's side, with checksums: viewer/tests/test_plugin_results.py.)"""

import h5py
from pageui import toast
from playwright.sync_api import Page, expect
from test_library_e2e import every_file, lib_row, shows

DEMO = "LBD Demo"
CALL_MS = 40_000   # a plugin's first call starts its process (seconds on a busy Windows machine)


def run(page: Page, file: str, action: str):
    lib_row(page, file).click(button="right")
    page.locator(".context-menu").get_by_role("menuitem", name=action).click()


def test_results_are_kept_after_keep_and_removed_from_the_details(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    path = next(demo_viewer.data.rglob("b.lbd"))
    before = path.read_bytes()

    run(page, "b.lbd", "Keep demo results in this file…")
    dialog = page.get_by_role("dialog", name=f"{DEMO}: keep its results in b.lbd?")
    expect(dialog).to_be_visible(timeout=CALL_MS)
    dialog.get_by_role("button", name="Cancel").click()                    # Cancel: nothing written
    expect(dialog).to_have_count(0)
    assert path.read_bytes() == before

    run(page, "b.lbd", "Keep demo results in this file…")
    dialog = page.get_by_role("dialog", name=f"{DEMO}: keep its results in b.lbd?")
    expect(dialog).to_contain_text("/plugins/lbd-demo", timeout=CALL_MS)
    dialog.get_by_role("button", name="Keep").click()
    expect(toast(page, f"{DEMO}: its results are kept in b.lbd.")).to_be_visible()
    with h5py.File(path, "r") as f:
        assert f["plugins/lbd-demo"].attrs["plugin"] == "lbd-demo"

    lib_row(page, "b.lbd").click()                                         # the file's details list them
    detail = page.locator(".library-detail")
    part = detail.locator(".plugin-part")
    expect(part).to_contain_text(f"{DEMO} 0.1.0")
    part.get_by_role("button", name="Remove").click()
    confirm = page.get_by_role("dialog", name=f"Remove the results of {DEMO}?")
    confirm.get_by_role("button", name="Remove").click()
    expect(toast(page, f"The results of {DEMO} were removed from b.lbd.")).to_be_visible()
    expect(detail.locator(".plugin-part")).to_have_count(0)
    with h5py.File(path, "r") as f:
        assert "plugins" not in f


def test_a_metadata_proposal_writes_only_the_ticked_keys(demo_viewer, new_page):
    page = new_page("Library")
    shows(page, every_file(demo_viewer))
    path = next(demo_viewer.data.rglob("c.lbd"))

    run(page, "c.lbd", "Propose demo metadata…")
    dialog = page.get_by_role("dialog", name=f"{DEMO}: change the metadata of c.lbd?")
    expect(dialog).to_contain_text("the number of values, counted by LBD Demo", timeout=CALL_MS)
    expect(dialog.get_by_role("checkbox")).to_have_count(2)
    dialog.get_by_role("checkbox", name="Write demo/checked").uncheck()
    dialog.get_by_role("button", name="Write ticked").click()
    expect(toast(page, f"{DEMO}: 1 metadata change written into c.lbd.")).to_be_visible()
    with h5py.File(path, "r") as f:
        assert "value_count" in f["meta"].attrs and "demo" not in f["meta"]
