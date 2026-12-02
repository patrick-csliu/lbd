"""Save view while the page goes on (plan 26): a change made while the save is still writing is kept
(F-1400); a preset deleted or renamed in another page (F-2000)."""

import time

from playwright.sync_api import expect

import lbd
from pageui import section, toast
from test_figure_view_e2e import open_figure, view_line
from test_histogram_e2e import rendered


def slow_saves(monkeypatch, seconds=1.5):
    """Every Save view takes `seconds` longer in the viewer (a large file, a slow drive)."""
    from lbd_viewer import server

    edit = server.files.edit_data_file

    def slowly(*a, **k):
        time.sleep(seconds)
        return edit(*a, **k)
    monkeypatch.setattr(server.files, "edit_data_file", slowly)


def test_a_change_made_while_saving_is_kept(viewer, new_page, monkeypatch):
    page, fig, path, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    rendered(page, lambda: (title.fill("First"), title.press("Enter")))
    slow_saves(monkeypatch)
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(view_line(fig)).to_contain_text("saving…")
    title = section(fig, "Axes").get_by_label("Title")
    title.fill("Second")
    title.press("Enter")
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    assert lbd.load(path).plot["axes"]["title"] == "First"
    expect(section(fig, "Axes").get_by_label("Title")).to_have_value("Second")
    expect(view_line(fig)).to_contain_text("saved in the file · changed")


def test_ctrl_s_saves_the_view_also_from_a_field(viewer, new_page):
    """F-1217: Ctrl+S (⌘S) is Save view; what was typed applies first."""
    page, fig, path, _ = open_figure(viewer, new_page)
    title = section(fig, "Axes").get_by_label("Title")
    title.fill("By key")
    title.press("ControlOrMeta+s")
    expect(toast(page, "Saved this view into the file")).to_be_visible()
    assert lbd.load(path).plot["axes"]["title"] == "By key"
    fig.locator(".figure").click()
    page.keyboard.press("ControlOrMeta+s")
    expect(toast(page, "Nothing to save")).to_be_visible()


def styles_call(viewer, method, url, **kw):
    import httpx

    r = httpx.request(method, f"http://127.0.0.1:{viewer.port}{url}", headers={"X-LBD-Token": viewer.state.token}, timeout=15, **kw)
    r.raise_for_status()


def pick_preset(page, fig, name):
    choice = section(fig, "Style").get_by_label("Preset or the file's style")
    rendered(page, lambda: choice.select_option(name))
    return choice


def test_a_preset_deleted_in_another_page_falls_back_with_a_note(viewer, new_page, cfg):
    """F-2000: the next change draws, and Save view works."""
    cfg.store.save("lab", {"lbd_style": 4, "rcparams": {"figure.figsize": [80 / 25.4, 64 / 25.4]}})
    page, fig, path, _ = open_figure(viewer, new_page)
    choice = pick_preset(page, fig, "lab")
    answer = rendered(page, lambda: styles_call(viewer, "DELETE", "/api/styles/lab"))
    assert answer["preset"] != "lab"                                     # drawn without the gone preset
    expect(fig.get_by_role("list", name="Notes about this plot")).to_contain_text("The preset 'lab' was deleted")
    expect(choice).to_have_value("")
    title = section(fig, "Axes").get_by_label("Title")
    answer = rendered(page, lambda: (title.fill("After"), title.press("Enter")))
    assert answer["spec"]["axes"]["title"] == "After"
    expect(fig.locator(".msg-problem")).to_have_count(0)
    view_line(fig).get_by_role("button", name="Save view").click()
    expect(toast(page, "Saved this view into the file")).to_be_visible()


def test_a_preset_renamed_in_another_page_is_followed(viewer, new_page, cfg):
    cfg.store.save("lab", {"lbd_style": 4, "rcparams": {"figure.figsize": [80 / 25.4, 64 / 25.4]}})
    page, fig, _, _ = open_figure(viewer, new_page)
    choice = pick_preset(page, fig, "lab")
    answer = rendered(page, lambda: styles_call(viewer, "POST", "/api/styles/lab/rename", json={"name": "group"}))
    assert answer["preset"] == "group"
    expect(choice).to_have_value("group")
    expect(fig.get_by_role("list", name="Notes about this plot")).to_contain_text("renamed to 'group'")
