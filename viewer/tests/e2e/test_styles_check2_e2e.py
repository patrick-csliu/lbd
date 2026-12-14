"""The Styles page's and the Settings dialog's fixes from check 2 (plan 26, lane S), in a real browser."""

import json
import os
import re
from pathlib import Path

from pageui import open_settings
from playwright.sync_api import expect

from test_styles_page_e2e import confirm_dialog, open_styles

# pictures to look at, only when asked for: LBD_E2E_SHOTS=<folder>
SHOTS = Path(os.environ["LBD_E2E_SHOTS"]) if os.environ.get("LBD_E2E_SHOTS") else None


def shot(page, name: str) -> None:
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"))


SECTION_TITLES = ("General", "Display", "Library", "Files sidebar", "Explore", "Memory", "Measurements", "Plugins", "About")


def shown_settings(d) -> list:
    """Every setting row of every section: (section, id, name)."""
    rows = []
    for section in SECTION_TITLES:
        d.get_by_role("tab", name=re.compile(rf"^{section}")).click()
        expect(d.get_by_role("tabpanel")).to_have_attribute("aria-label", section)
        rows += [(section, *r) for r in d.locator(".setting-row[data-setting]").evaluate_all(
            # the name without an example in brackets ("Slow axes (e.g. 23 of 90)")
            "rows => rows.map(r => [r.dataset.setting, r.querySelector('.setting-name').textContent.replace(/\\s*\\(.*\\)$/, '').trim()])")]
    return rows


def test_find_a_setting_knows_every_setting(new_page):
    """F-1706: "panels", "grid", "kept" found nothing: 14 settings were missing from Find."""
    page = new_page()
    d = open_settings(page, "General")
    rows = shown_settings(d)
    assert len(rows) > 30
    missing = []
    for section, sid, name in rows:
        d.get_by_label("Find a setting").fill(name)
        found = d.locator(f".settings-found [data-found='{sid}']")
        if found.count() == 0:
            missing.append(f"{section}: {name} ({sid})")
    assert not missing, missing
    for word in ("panels", "grid", "kept"):
        d.get_by_label("Find a setting").fill(word)
        expect(d.locator(".settings-found [data-found]").first).to_be_visible()


def test_duplicate_keeps_the_settings_kept_from_a_newer_lbd(cfg, viewer, new_page):
    """F-1701: Duplicate of a preset from a newer LBD: the copy keeps them, with the form's unsaved change."""
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "newer.lbd.json").write_text(json.dumps({"lbd_style": 5, "rcparams": {"font.size": 9, "future.knob": 3},
                                                       "future_section": {"a": 1}}), encoding="utf-8")
    page = new_page()
    open_styles(page, "newer")
    page.get_by_label("Description", exact=True).fill("unsaved here")
    page.get_by_label("Description", exact=True).press("Enter")   # applies (plan 29 item 9a)
    page.get_by_role("button", name="Duplicate").click()
    dialog = confirm_dialog(page)
    dialog.get_by_role("textbox").fill("newer dup")
    dialog.get_by_role("button", name="OK").click()
    expect(page.locator(".style-editor h2")).to_contain_text("newer dup")
    expect(page.locator(".kept-settings")).to_contain_text("future.knob")
    assert cfg.store.kept("newer dup") == cfg.store.kept("newer") == {"rcparams": {"future.knob": 3}, "future_section": {"a": 1}}
    assert cfg.preset("newer dup")["description"] == "unsaved here"
    assert "description" not in cfg.preset("newer")


def test_the_differs_window_shows_its_three_columns(viewer, new_page, cfg):
    """F-1711: a list of colours made the table 884 px wide: "On this computer" was off the window."""
    from test_style_section_e2e import open_style, ramp

    cfg.store.save("paper", {"rcparams": {"font.size": 9}})
    os.environ["LBD_CONFIG_DIR"] = str(cfg.dir)
    try:
        ramp(viewer, style_name="paper", base=True)
    finally:
        del os.environ["LBD_CONFIG_DIR"]
    cfg.store.save("paper", {"rcparams": {"font.size": 11, "axes.prop_cycle": "cycler('color', ['#111111', '#222222', "
                                                                    "'#333333', '#444444', '#555555', '#666666'])"}})
    page = new_page("Figure")
    page.set_viewport_size({"width": 1440, "height": 900})
    fig, _ = open_style(page)
    w = page.get_by_role("dialog", name="'paper': saved in the file and on this computer")
    for width in (1440, 960):
        page.set_viewport_size({"width": width, "height": 900})
        fig.get_by_role("group", name="View").get_by_role("button", name="⚠ 'paper' saved in this file differs from 'paper' on this computer").click()
        expect(w).to_contain_text("axes.prop_cycle")
        box = w.bounding_box()
        for head in w.locator(".differs-table th").all():
            b = head.bounding_box()
            assert box["x"] <= b["x"] and b["x"] + b["width"] <= box["x"] + box["width"] + 0.5, (width, head.text_content())
        table = w.locator(".differs-table")
        assert table.evaluate("t => t.scrollWidth <= t.parentElement.clientWidth + 1"), width
        assert 0 <= box["x"] and box["x"] + box["width"] <= width, width     # the window itself on the page
        shot(page, f"f1711-differs-{width}")
        w.get_by_role("button", name=re.compile("Close")).first.click()
        expect(w).to_have_count(0)


SECTION_IDS = {"General": "general", "Display": "display", "Library": "library", "Files sidebar": "sidebar",
               "Explore": "explore", "Memory": "memory", "Measurements": "measurements", "Plugins": "plugins"}
# rows that are not a setting kept in settings.json, or kept under another name
NOT_RESET = {"general.settings_file": None, "folder_kinds": None,   # an answer about each folder, not a choice with a default
             "library.cache": None, "library.rebuild": None, "display.calibration": "display.screens"}   # rebuild: a button


def test_every_setting_shown_in_a_section_is_in_its_list(new_page):
    """F-1705: Show dates in had no dot and no reset: library.date_zone wasn't in SETTINGS_SECTIONS."""
    from lbd_viewer.config import SETTINGS_SECTIONS

    page = new_page()
    rows = shown_settings(open_settings(page, "General"))
    missing = []
    for section, sid, name in rows:
        if section == "About" or (sid in NOT_RESET and NOT_RESET[sid] is None):
            continue
        sid = NOT_RESET.get(sid) or sid
        keys = SETTINGS_SECTIONS[SECTION_IDS[section]]
        if not any(sid == k or sid.startswith(k + ".") for k in keys):
            missing.append(f"{section}: {name} ({sid})")
    assert not missing, missing


def test_show_dates_in_gets_the_dot_and_reset(new_page):
    """F-1705: Settings → Library → Show dates in → UTC: the section's dot; Reset puts it back."""
    page = new_page()
    d = open_settings(page, "Library")
    library = d.get_by_role("tab", name=re.compile("^Library"))
    expect(library).not_to_contain_text("●")
    d.get_by_label("Show dates in").select_option("other")
    d.get_by_label("Time zone").select_option("UTC")
    expect(library).to_contain_text("●")
    d.get_by_role("button", name="Reset this section…").click()
    page.locator("dialog.confirm-dialog").get_by_role("button", name="Reset").click()
    expect(library).not_to_contain_text("●")
    expect(d.get_by_label("Show dates in")).to_have_value("local")


def test_a_preset_name_with_a_slash_gets_the_rule(cfg, viewer, new_page):
    """F-1707: + New → "a/b" → OK: a red "Method Not Allowed", the question closed."""
    page = new_page()
    open_styles(page)
    page.get_by_role("button", name="+ New").first.click()
    dialog = confirm_dialog(page)
    for bad in ("a/b", "con", "x" * 65, "ends."):
        dialog.get_by_role("textbox").fill(bad)
        expect(dialog.locator(".dialog-error")).to_contain_text("letters, digits", ignore_case=True) if bad != "con" \
            else expect(dialog.locator(".dialog-error")).to_contain_text("reserved")
        expect(dialog.get_by_role("button", name="OK")).to_be_disabled()
    dialog.get_by_role("textbox").fill("a-b")
    dialog.get_by_role("button", name="OK").click()
    expect(page.locator(".style-editor h2")).to_contain_text("a-b")
    expect(page.locator(".toast.error")).to_have_count(0)


def test_the_preset_json_window_holds_only_settings(cfg, viewer, new_page):
    """F-1708: the window showed "lbd_style": 3; Apply of {} marked the preset changed; an empty
    fixed-scale name was taken."""
    from pageui import type_json

    cfg.save_preset("empty", {})
    page = new_page()
    open_styles(page, "empty")
    page.get_by_role("button", name="Edit as JSON…").click()
    w = page.locator(".floating")
    expect(w.locator(".cm-content")).to_have_text("{}")
    type_json(w, "{}")
    w.get_by_role("button", name="Apply").click()
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    type_json(w, '{"quantities": {"": {"vmin": 0}}}')
    w.get_by_role("button", name="Apply").click()
    expect(w).to_contain_text("a fixed scale needs a value name")
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    type_json(w, '{"description": "set by JSON"}')
    w.get_by_role("button", name="Apply").click()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("empty")["description"] == "set by JSON"
    assert json.loads((cfg.store.dir / "empty.lbd.json").read_text(encoding="utf-8"))["lbd_style"] == 4


def test_a_refused_matplotlib_setting_says_why_and_which_setting(cfg, viewer, new_page):
    """F-1710 (1), (2), on style version 4: a refused rcParam is shown with its reason and has no
    input; given in JSON it is refused there, naming it."""
    from pageui import type_json

    page = new_page()
    open_styles(page)
    page.get_by_role("button", name="+ New").first.click()   # a fresh preset to change
    confirm_dialog(page).get_by_role("textbox").fill("rc")
    with page.expect_response(lambda r: r.request.method == "GET" and r.url.split("?")[0].endswith("/api/styles/rc")):
        confirm_dialog(page).get_by_role("button", name="OK").click()   # its settings arrive: a search before is redrawn away
    expect(page.locator(".style-editor h2")).to_contain_text("rc")
    form = page.locator(".styles-form")
    usetex = form.locator(".style-field[data-rcparam='text.usetex']")
    # On GitHub's Linux machines the search typed right after + New was sometimes empty again (not
    # seen elsewhere, cause not found yet); typed once more then.
    for _ in range(3):
        form.get_by_role("searchbox", name="Find a setting").fill("usetex")
        try:
            usetex.wait_for(timeout=3000)
            break
        except Exception:
            continue
    expect(usetex).to_contain_text("not allowed")
    expect(usetex).to_contain_text("it runs LaTeX")
    expect(usetex.locator("input, select")).to_have_count(0)
    page.get_by_role("button", name="Edit as JSON…").click()
    w = page.locator(".floating")
    type_json(w, '{"rcparams": {"text.usetex": true}}')
    w.get_by_role("button", name="Apply").click()
    expect(w.get_by_role("alert")).to_contain_text("text.usetex")
    assert w.locator(".cm-lintRange-error").inner_text() == '"text.usetex"'      # marked at matplotlib's name
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()


def test_import_as_preset_asks_the_name_in_lbd_s_dialog(cfg, viewer, new_page):
    """F-1710 (3): Open a .lbd.json → Import as preset asked with the browser's window.prompt."""
    from pageui import row

    (viewer.data / "talk.lbd.json").write_text(json.dumps({"lbd_style": 4, "rcparams": {"font.size": 12}}), encoding="utf-8")
    page = new_page()
    row(page, "talk.lbd.json").dblclick()
    page.get_by_role("button", name="Import as preset").click()
    dialog = confirm_dialog(page)
    expect(dialog.get_by_role("textbox")).to_have_value("talk")
    dialog.get_by_role("textbox").fill("default")
    expect(dialog.locator(".dialog-error")).to_contain_text("already exists")
    dialog.get_by_role("textbox").fill("a/b")
    expect(dialog.locator(".dialog-error")).to_contain_text("letters, digits", ignore_case=True)
    dialog.get_by_role("textbox").fill("talk")
    dialog.get_by_role("button", name="Import").click()
    expect(page.locator(".toast").filter(has_text='Imported "talk"')).to_be_visible()
    assert cfg.preset("talk")["rcparams"] == {"font.size": 12}


def test_the_quantities_table_shows_whole_names_and_auto(cfg, viewer, new_page):
    """F-1713: at 1440 px the Name cells read "S21.dt", "tempe"; placeholders "auton", "autc"."""
    cfg.save_preset("r20", {"quantities": {"signal.db": {"vmin": -60, "vmax": 0}, "temperature": {"scale": "log"}}})
    page = new_page()
    for width in (1440, 960):
        page.set_viewport_size({"width": width, "height": 900})
        open_styles(page, "r20") if width == 1440 else None
        form = page.locator(".styles-form")
        form.locator("details").evaluate_all("ds => ds.forEach(d => d.open = true)")
        table = form.locator(".quantities")
        expect(table).to_be_visible()
        table.scroll_into_view_if_needed()
        for name in ("signal.db", "temperature"):
            cell = table.get_by_role("textbox", name="Quantity name").and_(table.locator(f"[title='{name}']"))
            expect(cell).to_have_value(name)
            assert cell.evaluate("i => i.scrollWidth <= i.clientWidth"), (width, name)
        # every placeholder and choice is read whole
        cut = table.locator("input, select").evaluate_all("""els => els.filter(e => {
            const text = e.tagName === 'SELECT' ? e.options[e.selectedIndex].text : (e.value || e.placeholder);
            const c = document.createElement('canvas').getContext('2d');
            const s = getComputedStyle(e);
            c.font = `${s.fontSize} ${s.fontFamily}`;
            const room = e.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - (e.tagName === 'SELECT' ? 18 : 0);
            return c.measureText(text).width > room + 1;
        }).map(e => e.getAttribute('aria-label') || e.title)""")
        assert not cut, (width, cut)
        shot(page, f"f1713-quantities-{width}")


def test_files_using_it_writes_dates_as_the_library_does(viewer, new_page, cfg):
    """F-1808: Modified read "2026/11/24" (the browser's format), not "2026-11-23 20:10" in the zone
    of Show dates in."""
    from datetime import datetime, timezone

    from test_style_users_e2e import saved_with

    cfg.store.save("paper", {"rcparams": {"font.size": 9}})
    saved_with(viewer, "paper", cfg, "one")
    mtime = (viewer.data / "one.lbd").stat().st_mtime
    page = new_page("Library")
    expect(page.get_by_role("gridcell", name="one")).to_be_visible()     # indexed
    d = open_settings(page, "Library")
    d.get_by_label("Show dates in").select_option("other")
    d.get_by_label("Time zone").select_option("UTC")
    page.keyboard.press("Escape")
    open_styles(page, "paper")
    page.get_by_role("button", name="Files using it…").click()
    w = page.get_by_role("dialog", name="Files saved with 'paper'")
    utc = datetime.fromtimestamp(mtime, timezone.utc).strftime("%Y-%m-%d %H:%M")
    expect(w.get_by_role("row", name=re.compile("one.lbd"))).to_contain_text(utc)


def rename_in_another_page(cfg, new_page):
    """Page b shows "lab" with an unsaved description; page a renames "lab" to "group"."""
    cfg.save_preset("lab", {"rcparams": {"font.size": 9}})
    a, b = new_page(), new_page()
    open_styles(a, "lab")
    open_styles(b, "lab")
    b.get_by_label("Description", exact=True).fill("mine, unsaved")
    b.get_by_label("Description", exact=True).press("Enter")   # applies (plan 29 item 9a)
    a.get_by_role("button", name="Rename…").click()
    confirm_dialog(a).get_by_role("textbox").fill("group")
    confirm_dialog(a).get_by_role("button", name="OK").click()
    return b


def test_a_rename_in_another_page_names_the_new_name(cfg, viewer, new_page):
    """F-1702: page b's bar said "was deleted"; Save it again made "lab" again beside "group"."""
    b = rename_in_another_page(cfg, new_page)
    bar = b.locator(".styles-notice.msg-warning")
    expect(bar).to_contain_text('"lab" was renamed to "group" in another tab or program')
    expect(bar.get_by_role("button", name="Save it again")).to_have_count(0)
    # Save as group (yours): page b's settings go into "group"; no "lab" is made again
    bar.get_by_role("button", name="Save as group (yours)").click()
    expect(b.locator(".style-editor h2")).to_contain_text("group")
    expect(b.get_by_label("Description", exact=True)).to_have_value("mine, unsaved")
    expect(b.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    assert cfg.preset("group")["description"] == "mine, unsaved"
    assert "lab" not in cfg.style_names()


def test_show_the_new_name_after_a_rename_elsewhere(cfg, viewer, new_page):
    """F-1702: Show group drops the unsaved change and opens the renamed preset."""
    b = rename_in_another_page(cfg, new_page)
    b.locator(".styles-notice.msg-warning").get_by_role("button", name="Show group").click()
    expect(b.locator(".style-editor h2")).to_contain_text("group")
    expect(b.get_by_label("Description", exact=True)).not_to_have_value("mine, unsaved")
    expect(b.locator(".styles-notice.msg-warning")).to_have_count(0)
    # nothing is unsaved now: another preset opens without a question
    b.locator(".style-list").get_by_role("button", name=re.compile("^default")).click()
    expect(b.locator(".style-editor h2")).to_contain_text("default")
    expect(confirm_dialog(b)).to_have_count(0)


def test_older_presets_are_listed_as_older_and_only_deleted(cfg, viewer, new_page):
    """Plan 28a §6, D3: a preset file of an older LBD (style version 3) is listed apart
    under "Can't be used" (plan 36), is never read or drawn, and can be deleted; nothing is converted."""
    folder = cfg.store.dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "thesis.lbd.json").write_text(json.dumps({"lbd_style": 3, "figure": {"width_mm": 120}}), encoding="utf-8")
    page = new_page()
    open_styles(page)
    group = page.locator(".style-list .older-styles")
    item = group.locator("li", has_text="thesis")
    expect(group.locator("summary")).to_contain_text("Can't be used (1)")
    expect(item).not_to_be_visible()                                # folded, and no tag as a source's
    expect(page.locator(".style-list .badge", has_text="older")).to_have_count(0)
    group.locator("summary").click()
    expect(group).to_contain_text("Made by an older LBD; this one doesn't read them")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/styles/thesis" in r.url else None)
    item.get_by_role("button").click()
    older = page.get_by_role("status", name="Made by an older LBD")
    expect(older).to_contain_text("made by an older LBD and is not used")         # the server's words
    expect(page.get_by_role("button", name="Save", exact=True)).to_have_count(0)
    expect(page.locator(".styles-preview img")).to_have_count(0)
    assert not asked                                               # never read
    page.get_by_role("button", name="Delete").click()
    confirm_dialog(page).get_by_role("button", name="Delete").click()
    expect(page.locator(".style-list li", has_text="thesis")).to_have_count(0)
    assert not (folder / "thesis.lbd.json").exists()
